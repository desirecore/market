"""Prepare a disposable clone for the offline audit or build an equivalent-ref repair.

Only the trusted main workflow can publish a repair. This script never pushes,
executes Skill files, modifies a working tree or reads Git credentials.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path

from audit_local_builtin_review import (
    CANONICAL_URL, SIDECAR, AuditError, LocalGit, audit, collect_skills,
    equivalent_review, inspect_skill,
)


def prepare(repo, base, candidate=None):
    """Fetch only missing base claims, by exact ID from Market, never PR URLs."""
    git = LocalGit(repo)
    before = collect_skills(git, git.commit(base))
    after = collect_skills(git, git.commit(candidate)) if candidate else {}
    missing = set()
    for skill, tree in before.items():
        if candidate and (skill not in after or tree.root == after[skill].root):
            continue
        record = inspect_skill(git, base, skill, tree)
        if record.get("referenceIssue") == "missing":
            missing.add(record["reviewedRef"])
    for ref in sorted(missing)[:12]:
        try:
            subprocess.run(["git", "fetch", "--quiet", "--no-tags", "--no-recurse-submodules",
                            "--no-write-fetch-head", CANONICAL_URL, ref], cwd=repo,
                           env={**git.env, "GIT_ALLOW_PROTOCOL": "https"}, timeout=30,
                           check=True, capture_output=True)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            print(f"::warning::Could not retrieve review {ref}. No automatic repair.")
    if len(missing) > 12:
        print("::warning::Review fetch budget reached. Remaining missing objects require inspection.")


def build_repair(repo, base):
    """Build a local commit using a private index. Reaudit the actual resulting tree."""
    git = LocalGit(repo)
    trees = collect_skills(git, git.commit(base))
    replacements = {}
    for skill, tree in trees.items():
        old = inspect_skill(git, base, skill, tree)
        if not equivalent_review(old):
            if old.get("referenceIssue") or old["state"] == "drift":
                print(f"Manual review required: {skill}")
            continue
        node = tree.nodes[SIDECAR]
        raw = git.run("cat-file", "blob", node.oid)
        previous = old["reviewedRef"].encode("ascii")
        # Require an unambiguous two-field edit. The second audit compares parsed JSON too.
        if raw.count(previous) != 2:
            raise AuditError(f"ambiguous reference edit for {skill}")
        replacements[skill] = (node.mode, raw.replace(previous, base.encode("ascii")))
    if not replacements:
        return None

    with tempfile.TemporaryDirectory() as tmp:
        def write(*args, data=None):
            return subprocess.run(["git", "-c", "core.hooksPath=/dev/null", *args], cwd=repo,
                                  env={**git.env, "GIT_INDEX_FILE": str(Path(tmp) / "index")},
                                  input=data, check=True, capture_output=True, timeout=30).stdout.decode().strip()
        write("read-tree", base)
        for skill, (mode, raw) in replacements.items():
            blob = write("hash-object", "-w", "--stdin", data=raw)
            write("update-index", "--add", "--cacheinfo", mode, blob, f"skills/{skill}/{SIDECAR}")
        commit = write("-c", "user.name=mashagua", "-c", "user.email=993498039@qq.com",
                       "commit-tree", write("write-tree"), "-p", base,
                       "-m", "fix(catalog): 修正内容未变的内置技能审核引用")
    result = audit(repo, base, commit, changes_only=True)
    if (result["unresolvedSnapshotCount"] or result["newReviewRequiredCount"]
            or set(result["repairedBaseReferences"]) != set(replacements)):
        raise AuditError("generated review bindings failed independent verification")
    return commit, sorted(replacements)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--base", required=True)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--candidate", help="prepare only, for a read-only CI comparison")
    action.add_argument("--build", action="store_true", help="build a local repair from main")
    args = parser.parse_args()
    prepare(args.repo, args.base, args.candidate)
    if args.build:
        repair = build_repair(args.repo, args.base)
        if repair:
            commit, skills = repair
            print(json.dumps({"commit": commit, "repaired": skills}))
            if "GITHUB_OUTPUT" in os.environ:
                with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
                    print(f"commit={commit}", file=out)


if __name__ == "__main__":
    main()
