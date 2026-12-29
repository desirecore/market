#!/usr/bin/env python3
"""Report reviewed local Market Skill payload drift using committed Git trees only.

This auditor does not validate legal permission, execute Skill content, fetch
objects or modify a checkout. CI prepares its disposable clone separately.
Only the exact in-repository Market Skill source is compared to a Market commit.
External pointers and external-source adaptations have different review owners.
Use a controlled, nonconcurrently-modified, ordinary full SHA-1 checkout.
This is a local governance check, not a sandbox for hostile Git repositories.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

CANONICAL_URL = "https://github.com/desirecore/market.git"
SIDECAR = "catalog-metadata.v1.json"
OID = re.compile(r"[0-9a-f]{40}\Z")
# The official Market repository currently uses SHA-1. Do not silently treat
# a SHA-256 ID or a full-length-looking ref name as a Market object.
TREE_MODE_KIND = {
    "040000": "tree", "100644": "blob", "100755": "blob",
    "120000": "blob", "160000": "commit",
}
BATCH_SIZE = 512
MAX_METADATA_PATHS = 100_000
SAFE_CORE_KEYS = {
    "core.repositoryformatversion", "core.filemode", "core.bare",
    "core.logallrefupdates", "core.ignorecase", "core.precomposeunicode",
    "core.autocrlf", "core.eol", "core.safecrlf", "core.commitgraph",
    "core.symlinks", "core.longpaths",
}
SAFE_CONFIG = re.compile(r"(?:remote\.[^.]+\.(?:url|fetch)|branch\.[^.]+\.(?:remote|merge|rebase)|user\.(?:name|email)|gc\.auto)\Z")
# Catalog identity slug: schemas/catalog-metadata.v1.schema.json, $defs.slug
# (1..160, ASCII lower-case/digits/hyphens, no trailing or consecutive hyphens).
SKILL_ID = re.compile(r"(?!.*--)[a-z0-9](?:[a-z0-9-]{0,158}[a-z0-9])?\Z")
REGULAR_MODES = {"100644", "100755"}
MAX_GIT_OUTPUT = 16 * 1024 * 1024
MAX_SIDECAR_BYTES = 256 * 1024
GIT_TIMEOUT = 20
PROBLEM_STATES = {"drift", "unverifiable"}


class AuditError(ValueError):
    """An inability to establish a local review fact, not an approval."""


@dataclass(frozen=True)
class Node:
    mode: str
    kind: str
    oid: str

    @property
    def regular(self) -> bool:
        return self.kind == "blob" and self.mode in REGULAR_MODES

    def fact(self) -> dict[str, str]:
        return {"mode": self.mode, "kind": self.kind, "oid": self.oid}


def safe_git_path(path: str) -> bool:
    return (bool(path) and not path.startswith("/") and "\\" not in path
            and all(part not in {"", ".", ".."} and part.lower() != ".git" for part in path.split("/"))
            and not any(ord(ch) < 32 or 127 <= ord(ch) <= 159 for ch in path))


def stable_hash(value: object) -> str:
    # This is a private report fingerprint, not a source/archive SHA-256.
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def payload_facts(nodes: dict[str, Node]) -> dict[str, dict[str, str]]:
    # Exact root sidecar only. Nested files with the same name are payload.
    parents = {name.rsplit("/", 1)[0] for name in nodes if "/" in name}
    return {name: node.fact() for name, node in nodes.items()
            if name != SIDECAR and not (node.kind == "tree" and name in parents
                                        and name not in {"SKILL.md", "entry.json"})}


class LocalGit:
    """Only local, object-reading Git commands; never fetch or use inferred refs."""

    def __init__(self, repo: Path):
        self.repo = repo.resolve(strict=True)
        self.env = {
            "PATH": os.environ.get("PATH", os.defpath),
            "HOME": str(self.repo),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_SYSTEM": os.devnull,
            "GIT_NO_REPLACE_OBJECTS": "1",
            "GIT_NO_LAZY_FETCH": "1",
            "GIT_OPTIONAL_LOCKS": "0",
            "GIT_ALLOW_PROTOCOL": "",
            "GIT_TERMINAL_PROMPT": "0",
        }
        self.commits: set[str] = set()
        self.blobs: set[str] = set()
        self.trees: dict[tuple[str, str], dict[str, Node]] = {}
        self.review_sidecars: dict[str, dict] = {}
        self.git_dir = self.repo / ".git"
        # Do not allow Git to discover an external repository or evaluate its
        # configuration before our own local metadata checks. Linked worktrees,
        # gitfiles and externally shared object databases are intentionally
        # outside the supported, controlled full-checkout contract.
        self.check_layout()
        self.check_config()
        root = self.path_output(self.run("rev-parse", "--show-toplevel"))
        directory = self.path_output(self.run("rev-parse", "--absolute-git-dir"))
        common = self.path_output(self.run("rev-parse", "--path-format=absolute", "--git-common-dir"))
        grafts = self.path_output(self.run("rev-parse", "--path-format=absolute", "--git-path", "info/grafts"))
        if (root != self.repo or directory != self.git_dir or common != self.git_dir
                or grafts != self.git_dir / "info" / "grafts"):
            raise AuditError("only a conventional checkout with its own local Git directory is supported")
        self.require_absent(grafts)
        if self.run("rev-parse", "--show-object-format=storage") != b"sha1\n":
            raise AuditError("only the official Market SHA-1 object format is supported")

    @staticmethod
    def path_output(raw: bytes) -> Path:
        if not raw.endswith(b"\n") or raw.count(b"\n") != 1 or b"\0" in raw:
            raise AuditError("invalid local Git path response")
        value = raw[:-1].decode("utf-8")
        path = Path(value)
        if not path.is_absolute() or ".." in path.parts or str(path) != value:
            raise AuditError("invalid absolute Git path response")
        return path

    @staticmethod
    def mode(path: Path) -> int | None:
        try:
            return path.lstat().st_mode
        except FileNotFoundError:
            return None

    @classmethod
    def require_absent(cls, path: Path):
        # lstat also rejects dangling links; never open a graft/alternate file.
        if cls.mode(path) is not None:
            raise AuditError("unsupported Git graft, alternate, shallow or external metadata")

    @classmethod
    def require_safe_directory(cls, path: Path, required: bool = True):
        mode = cls.mode(path)
        if mode is None and not required:
            return
        if mode is None or not stat.S_ISDIR(mode):
            raise AuditError("Git metadata directory must be a real local directory")

    @classmethod
    def require_safe_file(cls, path: Path, required: bool = True):
        mode = cls.mode(path)
        if mode is None and not required:
            return
        if mode is None or not stat.S_ISREG(mode):
            raise AuditError("Git metadata file must be a regular local file")

    def check_layout(self):
        self.require_safe_directory(self.git_dir)
        # These names are resolved only after validating their existing parents.
        for name in ("commondir", "gitdir", "config.worktree", "shallow"):
            self.require_absent(self.git_dir / name)
        for name in ("config", "HEAD"):
            self.require_safe_file(self.git_dir / name)
        self.require_safe_file(self.git_dir / "packed-refs", required=False)
        info = self.git_dir / "info"
        self.require_safe_directory(info, required=False)
        self.require_absent(info / "grafts")
        objects = self.git_dir / "objects"
        self.require_safe_directory(objects)
        self.require_safe_directory(objects / "info", required=False)
        for name in ("alternates", "http-alternates"):
            self.require_absent(objects / "info" / name)
        pack = objects / "pack"
        self.require_safe_directory(pack, required=False)
        # Reject links/nonregular files in the object/ref database, including
        # a .promisor marker. Check only metadata, not object contents.
        count = 0
        for root in (objects, self.git_dir / "refs"):
            self.require_safe_directory(root, required=False)
            pending = [root] if self.mode(root) is not None else []
            while pending:
                directory = pending.pop()
                for child in directory.iterdir():
                    count += 1
                    if count > MAX_METADATA_PATHS:
                        raise AuditError("local Git metadata exceeds the supported checkout budget")
                    mode = self.mode(child)
                    if child.suffix == ".promisor":
                        raise AuditError("partial/promisor checkout is unsupported")
                    if mode is not None and stat.S_ISDIR(mode):
                        pending.append(child)
                    elif mode is None or not stat.S_ISREG(mode):
                        raise AuditError("nonregular or symlink Git metadata is unsupported")

    def check_config(self):
        # Explicit file, no includes, names only, outside any checkout. No
        # remote URLs, credentials or arbitrary values are returned/read by us.
        raw = self.command(("config", "--file", str(self.git_dir / "config"),
                            "--no-includes", "--name-only", "-z", "--list"), cwd=Path("/")).stdout
        if raw and not raw.endswith(b"\0"):
            raise AuditError("invalid local Git configuration key response")
        for raw_key in raw.split(b"\0"):
            if not raw_key:
                continue
            key = raw_key.decode("utf-8").lower()
            if key not in SAFE_CORE_KEYS and not SAFE_CONFIG.fullmatch(key):
                # Includes, promisor/partial configuration, extensions and
                # unfamiliar hooks/configuration fail closed without printing keys.
                raise AuditError("unsupported local Git configuration; use a controlled ordinary full checkout")

    def command(self, args, *, allow=(0,), data: bytes | None = None,
                cwd: Path | None = None) -> subprocess.CompletedProcess:
        try:
            # Controlled checkout parse budget, not a streaming memory sandbox.
            result = subprocess.run(
                ["git", "--no-optional-locks", "-c", f"core.hooksPath={os.devnull}",
                 "-c", "core.fsmonitor=", "-c", "core.commitGraph=false", *args],
                cwd=cwd or self.repo, env=self.env, input=data, capture_output=True,
                timeout=GIT_TIMEOUT, check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise AuditError("unable to read local Git objects within the audit budget") from exc
        if result.returncode not in allow or len(result.stdout) > MAX_GIT_OUTPUT:
            raise AuditError("local Git object unavailable, invalid, or over the audit parse budget")
        return result

    def call(self, *args: str, allow: tuple[int, ...] = (0,)) -> subprocess.CompletedProcess:
        return self.command(args, allow=allow)

    def run(self, *args: str) -> bytes:
        return self.call(*args).stdout

    def check_objects(self, oids, kind: str):
        expected = sorted(set(oids))
        if any(not isinstance(oid, str) or not OID.fullmatch(oid) for oid in expected):
            raise AuditError("object ID must use the repository's full SHA-1 format")
        for start in range(0, len(expected), BATCH_SIZE):
            batch = expected[start:start + BATCH_SIZE]
            raw = self.command(("cat-file", "--batch-check=%(objectname) %(objecttype)"),
                               data=("\n".join(batch) + "\n").encode("ascii")).stdout
            lines = raw.splitlines()
            wanted = [f"{oid} {kind}".encode("ascii") for oid in batch]
            if lines != wanted:
                raise AuditError("local object missing, wrong type or not the exact requested ID")

    def commit(self, oid: str) -> str:
        if not isinstance(oid, str) or not OID.fullmatch(oid):
            raise AuditError("review/base/candidate must be a full lowercase SHA-1 object ID")
        if oid not in self.commits:
            self.check_objects([oid], "commit")
            self.commits.add(oid)
        return oid

    def is_ancestor(self, old: str, new: str) -> bool:
        # Recheck the common-dir path discovered above before using ancestry.
        # This supports controlled, nonconcurrently-modified local repositories,
        # not a race against a hostile writer of .git metadata.
        self.require_safe_directory(self.git_dir / "info", required=False)
        self.require_absent(self.git_dir / "info" / "grafts")
        reachable = self.call("merge-base", "--is-ancestor", self.commit(old),
                              self.commit(new), allow=(0, 1)).returncode == 0
        self.require_safe_directory(self.git_dir / "info", required=False)
        self.require_absent(self.git_dir / "info" / "grafts")
        return reachable

    def inventory(self, commit: str, prefix: str) -> dict[str, Node]:
        self.commit(commit)
        if not safe_git_path(prefix) or not (
            prefix == "skills"
            or (prefix.startswith("skills/") and SKILL_ID.fullmatch(prefix[7:]))
        ):
            raise AuditError("inventory scope must be skills or a fixed skills/<id>")
        key = (commit, prefix)
        if key in self.trees:
            return self.trees[key]
        data = self.run("ls-tree", "-rtz", "--full-tree", commit, "--", prefix)
        if data and not data.endswith(b"\0"):
            raise AuditError("incomplete local tree response")
        result: dict[str, Node] = {}
        for record in data.split(b"\0"):
            if not record:
                continue
            try:
                fields, raw_name = record.split(b"\t", 1)
                mode, kind, oid = fields.decode("ascii").split()
                name = raw_name.decode("utf-8")
            except (UnicodeError, ValueError) as exc:
                raise AuditError("unexpected Git tree record") from exc
            if prefix != "skills" and name == "skills":
                if kind != "tree" or mode != "040000" or not OID.fullmatch(oid):
                    raise AuditError("unexpected parent Git tree record")
                continue
            if (not safe_git_path(name) or not (name == prefix or name.startswith(prefix + "/"))
                    or name in result or not OID.fullmatch(oid)
                    or TREE_MODE_KIND.get(mode) != kind):
                raise AuditError("unexpected or unsafe Git tree path/object")
            result[name] = Node(mode, kind, oid)
        # The tree's OID alone does not establish that all referenced local
        # payload blobs exist or have the claimed type. No blob body is read.
        missing = {node.oid for node in result.values() if node.kind == "blob"} - self.blobs
        self.check_objects(missing, "blob")
        self.blobs.update(missing)
        self.trees[key] = result
        return result

    def read_json_blob(self, node: Node) -> dict:
        if not node.regular:
            raise AuditError("sidecar must be a regular Git blob")
        if node.oid in self.review_sidecars:
            return self.review_sidecars[node.oid]
        if node.oid not in self.blobs:
            self.check_objects([node.oid], "blob")
            self.blobs.add(node.oid)
        length = self.run("cat-file", "-s", node.oid).strip()
        try:
            size = int(length)
        except ValueError as exc:
            raise AuditError("invalid sidecar object size") from exc
        if not 0 < size <= MAX_SIDECAR_BYTES:
            raise AuditError("sidecar exceeds the audit size budget")
        raw = self.run("cat-file", "blob", node.oid)
        if len(raw) != size:
            raise AuditError("sidecar object size mismatch")

        def unique_pairs(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise AuditError("duplicate sidecar JSON field")
                result[key] = value
            return result

        try:
            result = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_pairs)
        except (UnicodeError, ValueError, RecursionError) as exc:
            raise AuditError("unable to parse a unique UTF-8 sidecar object") from exc
        if not isinstance(result, dict):
            raise AuditError("sidecar must be a JSON object")
        self.review_sidecars[node.oid] = result
        return result


@dataclass(frozen=True)
class SkillTree:
    root: Node
    nodes: dict[str, Node]


def collect_skills(git: LocalGit, commit: str) -> dict[str, SkillTree]:
    roots: dict[str, Node] = {}
    groups: dict[str, dict[str, Node]] = {}
    for path, node in git.inventory(commit, "skills").items():
        parts = path.split("/")
        if len(parts) == 1:
            if node.kind != "tree":
                raise AuditError("skills root must be a directory")
            continue
        if len(parts) == 2:
            roots[parts[1]] = node
        else:
            groups.setdefault(parts[1], {})["/".join(parts[2:])] = node
    if not groups.keys() <= roots.keys():
        raise AuditError("Skill tree descendant has no root entry")
    return {skill: SkillTree(node, groups.get(skill, {})) for skill, node in roots.items()}


def entry_ids(trees: dict[str, SkillTree]) -> set[str]:
    return {skill for skill, tree in trees.items()
            if {"SKILL.md", "entry.json", SIDECAR} & tree.nodes.keys()}


def bootstrap_shape_issue(tree: SkillTree | None) -> str | None:
    # Existing external-source adaptations remain out of scope for local review
    # identity. Bootstrap membership nevertheless means a real builtin layout,
    # not a listing pointer (even when both entries exist).
    if tree is None:
        return "directory-missing"
    if tree.root.kind != "tree" or tree.root.mode != "040000":
        return "root-not-directory"
    if "entry.json" in tree.nodes:
        return "pointer-entry-present"
    marker = tree.nodes.get("SKILL.md")
    if marker is None:
        return "skill-marker-missing"
    if not marker.regular:
        return "skill-marker-not-regular"
    return None


def object_dict(value) -> dict:
    return value if isinstance(value, dict) else {}


def resembles_local_url(url) -> bool:
    if not isinstance(url, str):
        return False
    try:
        parsed = urlsplit(url)
        return (parsed.hostname == "github.com"
                and parsed.path.lower().rstrip("/") in {
                    "/desirecore/market", "/desirecore/market.git"
                })
    except ValueError:
        return False


def review_claim(sidecar: dict) -> tuple[dict, dict, dict, dict]:
    source = object_dict(object_dict(sidecar.get("provenance")).get("content"))
    governance = object_dict(sidecar.get("governance"))
    compliance = object_dict(governance.get("compliance"))
    reviewed_at = object_dict(object_dict(sidecar.get("timestamps")).get("reviewedAt"))
    return source, governance, compliance, reviewed_at


def compare_payload(reviewed: dict[str, dict], actual: dict[str, dict]) -> list[dict]:
    return [
        {"path": name, "reviewed": reviewed.get(name), "current": actual.get(name)}
        for name in sorted(set(reviewed) | set(actual))
        if reviewed.get(name) != actual.get(name)
    ]


def inspect_skill(git: LocalGit, commit: str, skill: str,
                  tree: SkillTree | None) -> dict:
    if tree is None:
        return {"state": "absent"}
    if tree.root.kind != "tree" or tree.root.mode != "040000":
        return {"state": "unverifiable", "reason": "tracked Skill root is not a directory",
                "root": tree.root.fact()}
    nodes = tree.nodes
    actual = payload_facts(nodes)
    result = {"state": "not-applicable", "payloadFingerprint": stable_hash(actual)}
    if "SKILL.md" in nodes and "entry.json" in nodes:
        return {**result, "state": "unverifiable",
                "reason": "ambiguous builtin Skill and pointer layout"}
    if "SKILL.md" not in nodes:
        if "entry.json" in nodes:
            return {**result, "reason": "not a builtin Skill"}
        return {**result, "state": "unverifiable",
                "reason": "tracked Skill directory has no builtin or pointer entry"}
    result["builtin"] = True
    if not nodes["SKILL.md"].regular:
        return {**result, "state": "unverifiable",
                "reason": "builtin SKILL.md must be a regular Git blob"}
    sidecar_node = nodes.get(SIDECAR)
    if sidecar_node is None:
        return {**result, "reason": "no local review claim"}
    try:
        sidecar = git.read_json_blob(sidecar_node)
    except AuditError as exc:
        return {**result, "state": "unverifiable", "reason": str(exc),
                "claimFingerprint": stable_hash(sidecar_node.fact())}
    source, governance, compliance, reviewed_at = review_claim(sidecar)
    url = source.get("url")
    # External upstream refs (including tracked local integrations) are not
    # Market-repository commit claims. The normal catalog checks still own them.
    if not resembles_local_url(url):
        return {**result, "reason": "external source or no local review claim"}
    result["localClaim"] = True
    result["claimFingerprint"] = stable_hash({
        "source": source, "compliance": compliance, "reviewedAt": reviewed_at,
        "license": governance.get("license"), "availability": governance.get("availability"),
        "redistribution": governance.get("redistribution"),
        "stewardship": governance.get("stewardship"),
    })
    result["reviewedRef"] = compliance.get("reviewedRef")
    try:
        if "entry.json" in nodes or not nodes["SKILL.md"].regular:
            raise AuditError("local builtin must have a regular SKILL.md and no pointer entry")
        if (source.get("kind"), url, source.get("path")) != (
            "git", CANONICAL_URL, f"skills/{skill}"
        ):
            raise AuditError("local review must name the exact canonical Market URL and Skill path")
        identity = object_dict(sidecar.get("identity"))
        if (identity.get("kind"), identity.get("id")) != ("skill", skill):
            raise AuditError("local review identity does not match the Skill directory")
        ref = compliance.get("reviewedRef")
        if ref != source.get("ref"):
            raise AuditError("local reviewedRef must name the same full Market commit as provenance")
        if (reviewed_at.get("state") != "known"
                or not isinstance(compliance.get("reviewedAt"), str)
                or reviewed_at.get("value") != compliance.get("reviewedAt")
                or not isinstance(compliance.get("reviewedBy"), str)
                or not compliance.get("reviewedBy", "").strip()):
            raise AuditError("local review identity/time must bind the declared review")
        if not isinstance(ref, str) or not OID.fullmatch(ref):
            raise AuditError("expected a full review commit ID")
        if git.command(("cat-file", "--batch-check=%(objectname) %(objecttype)"),
                       data=(ref + "\n").encode("ascii")).stdout == (ref + " missing\n").encode("ascii"):
            return {**result, "state": "unverifiable", "referenceIssue": "missing",
                    "reason": "local review object unavailable"}
        reachable = git.is_ancestor(ref, commit)
        prefix = f"skills/{skill}/"
        reviewed_tree = git.inventory(ref, prefix[:-1])
        reviewed_root = reviewed_tree.get(prefix[:-1])
        reviewed_nodes = {path[len(prefix):]: node for path, node in reviewed_tree.items()
                          if path.startswith(prefix)}
        if (reviewed_root is None or reviewed_root.kind != "tree"
                or "entry.json" in reviewed_nodes
                or not reviewed_nodes.get("SKILL.md", Node("", "", "")).regular
                or (SIDECAR in reviewed_nodes and not reviewed_nodes[SIDECAR].regular)):
            raise AuditError("reviewed snapshot does not contain this regular builtin Skill")
        reviewed = payload_facts(reviewed_nodes)
        result["reviewedPayloadFingerprint"] = stable_hash(reviewed)
        changes = compare_payload(reviewed, actual)
        result["differences"] = changes
        bad_nodes = sorted(
            name for name in set(reviewed) | set(actual)
            if any(name in view and (view[name]["mode"] not in REGULAR_MODES
                                     or view[name]["kind"] != "blob")
                   for view in (reviewed, actual))
        )
        if bad_nodes:
            result["nonregularPaths"] = bad_nodes
            raise AuditError("local review payload contains a symlink, gitlink, or nonregular entry")
        if not reachable:
            # Off-branch evidence can justify a new binding, never a valid current claim.
            return {**result, "state": "unverifiable", "referenceIssue": "unreachable",
                    "reason": "local review commit is not reachable from this snapshot"}
        return {**result, "state": "drift" if changes else "verified"}
    except AuditError as exc:
        return {**result, "state": "unverifiable", "reason": str(exc)}


def equivalent_review(record):
    return (record.get("referenceIssue") == "unreachable"
            and record.get("differences") == []
            and record.get("reviewedPayloadFingerprint") == record["payloadFingerprint"])


def verified_rebinding(git, base, old, new, before, after):
    """Only an independently compared payload can inherit an unreachable review."""
    if (not equivalent_review(old) or new["state"] != "verified"
            or old["payloadFingerprint"] != new["payloadFingerprint"]
            or not git.is_ancestor(new["reviewedRef"], base)):
        return False
    previous, target = old["reviewedRef"], new["reviewedRef"]
    original, replacement = before.nodes[SIDECAR], after.nodes[SIDECAR]
    expected = copy.deepcopy(git.read_json_blob(original))
    source, _, compliance, _ = review_claim(expected)
    if source.get("ref") != previous or original.mode != replacement.mode:
        return False
    source["ref"] = compliance["reviewedRef"] = target
    return expected == git.read_json_blob(replacement)


def fresh_review(git, base, old, new, before, after):
    """A fresh declaration can replace broken evidence, never inherit it."""
    if (not old.get("referenceIssue") or new["state"] != "verified"
            or old["reviewedRef"] == new["reviewedRef"]
            or not git.is_ancestor(base, new["reviewedRef"])):
        return False

    def reviewed_time(tree):
        _, _, compliance, _ = review_claim(git.read_json_blob(tree.nodes[SIDECAR]))
        # Catalog timestamps are UTC ("Z") or day precision.
        return datetime.fromisoformat(compliance["reviewedAt"].removesuffix("Z"))

    try:
        return reviewed_time(after) > reviewed_time(before)
    except (TypeError, ValueError):
        return False


def classify(base: dict, current: dict, *, removal_allowed: bool) -> tuple[str, bool]:
    before_problem = base["state"] in PROBLEM_STATES
    current_problem = current["state"] in PROBLEM_STATES
    if current["state"] == "absent":
        return ("removed", False) if removal_allowed else ("bootstrap-skill-missing", True)
    if base.get("localClaim") and not current.get("localClaim"):
        return "local-review-scope-changed", True
    if current_problem:
        # Sidecar presentation-only edits do not change either fingerprint.
        # Old unresolved differences are reported, not disguised as clean.
        same_identity = all(base.get(key) == current.get(key) for key in (
            "claimFingerprint", "reviewedPayloadFingerprint",
        ))
        if base["state"] == current["state"] == "drift" and same_identity:
            old_differences = {item["path"]: item for item in base["differences"]}
            new_differences = current["differences"]
            if all(old_differences.get(item["path"]) == item for item in new_differences):
                classification = ("preexisting-drift" if len(old_differences) == len(new_differences)
                                  else "partially-resolved-drift")
                return classification, False
        return "new-or-changed-drift", True
    if current["state"] == "verified":
        return ("resolved-drift" if before_problem else "verified"), False
    return "not-applicable", False


def bootstrap_skills(git: LocalGit, commit: str) -> set[str] | None:
    """Read the fixed bootstrap manifest, separately from the catalog builtin shape."""
    raw = git.run("ls-tree", "-z", "--full-tree", git.commit(commit), "--", "builtin-skills.json")
    records = [record for record in raw.split(b"\0") if record]
    if not records:
        return None
    if len(records) != 1:
        raise AuditError("ambiguous builtin bootstrap manifest")
    try:
        fields, name = records[0].split(b"\t", 1)
        mode, kind, oid = fields.decode("ascii").split()
    except (UnicodeError, ValueError) as exc:
        raise AuditError("invalid bootstrap tree record") from exc
    if name != b"builtin-skills.json" or not OID.fullmatch(oid):
        raise AuditError("invalid bootstrap tree path or object")
    manifest = git.read_json_blob(Node(mode, kind, oid))
    skills = manifest.get("skills")
    if (not isinstance(skills, list)
            or any(not isinstance(skill, str) or not SKILL_ID.fullmatch(skill) for skill in skills)
            or len(set(skills)) != len(skills)):
        raise AuditError("bootstrap manifest must contain unique canonical Skill IDs")
    return set(skills)


def audit(repo: Path, base: str, candidate: str, *, changes_only=False) -> dict:
    git = LocalGit(repo)
    git.commit(base)
    git.commit(candidate)
    if not git.is_ancestor(base, candidate):
        raise AuditError("base must be reachable from the candidate commit")
    before, after = collect_skills(git, base), collect_skills(git, candidate)
    before_manifest, after_manifest = bootstrap_skills(git, base), bootstrap_skills(git, candidate)
    before_bootstrap, after_bootstrap = before_manifest or set(), after_manifest or set()
    manifest_removed = before_manifest is not None and after_manifest is None
    tracked = entry_ids(before) | entry_ids(after) | before_bootstrap | after_bootstrap
    if any(not SKILL_ID.fullmatch(skill) for skill in tracked):
        raise AuditError("catalog tree contains a noncanonical Skill ID")
    rows = []
    repaired_refs = []
    fresh_reviews = []
    historical_refs = []
    bootstrap_shape_issues = []
    summary: dict[str, int] = {}
    for skill in sorted(tracked):
        old = inspect_skill(git, base, skill, before.get(skill))
        new = inspect_skill(git, candidate, skill, after.get(skill))
        new_bootstrap_only_absent = (old["state"] == new["state"] == "absent"
                                     and skill in after_bootstrap - before_bootstrap)
        if new_bootstrap_only_absent:
            # Preserve the separate bootstrap-addition report; it still blocks.
            classification, blocking = "not-applicable", False
        else:
            removal_allowed = skill not in after_bootstrap and not (
                manifest_removed and skill in before_bootstrap)
            classification, blocking = classify(old, new, removal_allowed=removal_allowed)
        old_member, new_member = skill in before_bootstrap, skill in after_bootstrap
        if verified_rebinding(git, base, old, new, before.get(skill), after.get(skill)):
            repaired_refs.append(skill)
            classification = "verified-reference-repair"
        elif fresh_review(git, base, old, new, before.get(skill), after.get(skill)):
            fresh_reviews.append(skill)
            classification = "new-review-replaces-broken-reference"
        elif (changes_only and old_member == new_member and old.get("referenceIssue")
              and old == new and before[skill].root == after[skill].root):
            # The root tree includes every file, its mode and the whole sidecar.
            historical_refs.append(skill)
            classification, blocking = "preexisting-reference-issue", False
        old_shape = bootstrap_shape_issue(before.get(skill)) if old_member else None
        new_shape = bootstrap_shape_issue(after.get(skill)) if new_member else None
        if old_shape is not None or new_shape is not None:
            bootstrap_shape_issues.append({
                "skillId": skill,
                "baseMember": old_member, "candidateMember": new_member,
                "baseIssue": old_shape, "candidateIssue": new_shape,
            })
        if old_member and new_member and new_shape is not None and not blocking:
            # Unlike new additions (which must have verified local review), an
            # unchanged external adaptation needs only valid builtin shape.
            # A retained pointer or missing/nonregular marker is not that shape.
            classification, blocking = "retained-bootstrap-shape-invalid", True
        summary[classification] = summary.get(classification, 0) + 1
        rows.append({"skillId": skill, "base": old, "candidate": new,
                     "classification": classification, "newReviewRequired": blocking})
    by_skill = {row["skillId"]: row for row in rows}
    bootstrap_unclosed = [
        {"skillId": skill, "state": by_skill.get(skill, {}).get("candidate", {}).get("state", "absent")}
        for skill in sorted(after_bootstrap - before_bootstrap)
        if by_skill.get(skill, {}).get("candidate", {}).get("state") != "verified"
    ]
    unverifiable = sum(
        row[side]["state"] == "unverifiable" for row in rows for side in ("base", "candidate")
    )
    return {
        "schemaVersion": 1,
        "scope": "committed-tree-only",
        "policy": "local-market-builtin-review-ref-v1",
        "baseCommit": base,
        "candidateCommit": candidate,
        "summary": summary,
        "newReviewRequiredCount": sum(row["newReviewRequired"] for row in rows),
        "unverifiableSnapshotCount": unverifiable,
        "repairedBaseReferences": repaired_refs,
        "freshReviews": fresh_reviews,
        "unchangedReferenceIssues": historical_refs,
        "unresolvedSnapshotCount": unverifiable - len(repaired_refs) - len(fresh_reviews) - 2 * len(historical_refs),
        "bootstrapAdditionsWithoutVerifiedLocalReview": bootstrap_unclosed,
        "bootstrapManifestRemoved": manifest_removed,
        "bootstrapShapeIssues": bootstrap_shape_issues,
        "entries": rows,
        "limits": [
            "Checks local commit-tree identity, not legal authority or runtime safety.",
            "No worktree/index bytes, external sources, Git fetch, or Skill execution.",
            "Only a controlled, ordinary full local SHA-1 checkout is supported. Git output limits are parse budgets, not streaming memory sandbox guarantees; no concurrent Git metadata modification.",
            "Only the exact root catalog-metadata.v1.json is excluded from local payload identity.",
            "Preexisting drift remains reported. A review scope change requires explicit investigation.",
            "Retained bootstrap membership requires real builtin layout (regular root SKILL.md and no entry.json); external review identity remains out of scope. Base/candidate shape issues are reported separately.",
            "Exit 0: no new drift or unresolved snapshot, historical failures still reported; exit 1: new drift/scope loss/unclosed bootstrap change; exit 2: unverifiable input or snapshot.",
        ],
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--changes-only", action="store_true", help="Report unchanged historical reference issues without blocking unrelated changes")
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--base", required=True, help="full base commit object ID")
    parser.add_argument("--candidate", required=True, help="full candidate commit object ID")
    args = parser.parse_args(argv)
    try:
        result = audit(args.repo, args.base, args.candidate, changes_only=args.changes_only)
    except (AuditError, OSError, UnicodeError) as exc:
        print(json.dumps({"error": str(exc), "scope": "committed-tree-only"},
                         ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    if result["unresolvedSnapshotCount"]:
        return 2
    return int(result["newReviewRequiredCount"] > 0
               or bool(result["bootstrapAdditionsWithoutVerifiedLocalReview"])
               or result["bootstrapManifestRemoved"])


if __name__ == "__main__":
    sys.exit(main())
