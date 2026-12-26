"""Prepare blocked collection drafts for propose_upstream_updates.py --sync-collections.

Only paths missing at the checked branch head are handled here. Ordinary
outdated/new-skill findings stay with the existing bounded audit. Never copy
upstream prose into the marketplace or advance a review receipt.
"""

from __future__ import annotations

import copy
import importlib.util
import io
import json
import os
import re
import subprocess
import tempfile
from contextlib import redirect_stderr
from pathlib import Path
from typing import Any

from audit_skill_update import MAX_CONTENT_BYTES, MAX_FILE_BYTES, MAX_FILES
from check_upstream_health import SHA
from tracked_updates import SLUG, safe_path

SIDECAR = "catalog-metadata.v1.json"
OVERRIDES = "collection-child-overrides.json"
PATH_CHANGE = "upstream-path-change"
ALLOWED_ISSUES = {PATH_CHANGE, "outdated", "new-skill"}


def is_drift(result: dict) -> bool:
    statuses = {issue.get("status") for issue in result.get("issues", [])}
    return bool(
        result.get("kind") == "skill" and SLUG.fullmatch(result.get("id", ""))
        and PATH_CHANGE in statuses and statuses <= ALLOWED_ISSUES
        and SHA.fullmatch(result.get("ref") or "") and SHA.fullmatch(result.get("head") or "")
        and result["ref"] != result["head"]
    )


def read_collection(folder: Path, result: dict) -> tuple[dict, dict] | None:
    """Bind the checked snapshot to both records in the trusted base."""
    if not is_drift(result) or folder.name != result["id"] or (folder / "upstream-health-hold.json").exists():
        return None
    entry = json.loads((folder / "entry.json").read_text(encoding="utf-8"))
    if not entry.get("children"):
        return None  # single-skill path changes require a different review
    metadata = json.loads((folder / SIDECAR).read_text(encoding="utf-8"))
    source = entry["source"]
    content = metadata["provenance"]["content"]
    governance = metadata["governance"]
    if governance["availability"] != "installable":
        return None
    if (entry["id"] != folder.name or metadata["identity"] != {"kind": "skill", "id": folder.name}
            or source.get("kind") != "git" or source.get("path") or content.get("path")
            or content.get("kind") != "git"
            or source.get("repoUrl") != result["url"] or content.get("url") != result["url"]
            or source.get("ref") != result["ref"] or content.get("ref") != result["ref"]
            or governance.get("compliance", {}).get("reviewedRef") != result["ref"]):
        raise ValueError("collection does not match the reviewed snapshot")
    return entry, metadata


def fetch_snapshot(repo: Path, source: dict, head: str) -> None:
    """Read only a public GitHub branch, without checkout or maintainer credentials."""
    url, branch = source["repoUrl"], source.get("repoBranch") or "main"
    if (not re.fullmatch(r"https://github\.com/[\w-]+/[\w.-]+", url, re.ASCII)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]*", branch) or not SHA.fullmatch(head)):
        raise ValueError("unsupported collection source")
    env = {"PATH": os.environ["PATH"], "GIT_TERMINAL_PROMPT": "0",
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_ALLOW_PROTOCOL": "https"}

    def git(*args: str) -> str:
        return subprocess.run(["git", "-c", "core.hooksPath=/dev/null", *args], cwd=repo, env=env,
                              text=True, check=True, capture_output=True, timeout=180).stdout.strip()

    git("init", "--quiet")
    git("fetch", "--quiet", "--depth=1", "--no-tags", url, f"refs/heads/{branch}")
    if git("rev-parse", "FETCH_HEAD^{commit}") != head:
        raise ValueError("upstream branch advanced after health check")


def discover_inventory(repo: Path, head: str, generator) -> list[dict]:
    # Reject ambiguous inventories instead of proposing deletions after a skipped
    # duplicate or invalid path. Keep upstream filenames out of workflow logs.
    paths = generator.skill_paths(repo, head)
    if not paths or len(paths) > MAX_FILES:
        raise ValueError("empty or excessive upstream inventory")
    sizes = subprocess.run(
        ["git", "cat-file", "--batch-check=%(objectsize)"],
        cwd=repo, input="".join(f"{head}:{safe_path(p)}\n" for p in paths),
        check=True, capture_output=True, text=True, timeout=180,
    )
    lengths = [int(size) for size in sizes.stdout.splitlines()]
    if len(lengths) != len(paths) or max(lengths) > MAX_FILE_BYTES or sum(lengths) > MAX_CONTENT_BYTES:
        raise ValueError("upstream inventory exceeds review budget")
    with redirect_stderr(io.StringIO()) as warnings:
        children = generator.discover_children(repo, head)
    if not children or warnings.getvalue():
        raise ValueError("incomplete upstream inventory")
    return children


def apply_collection_sync(entry: dict, metadata: dict, discovered: list[dict], new_ref: str) -> tuple[dict, dict]:
    """Synchronize source facts while retaining old evidence and reviewed copy."""
    previous = {c["id"]: c for c in entry["children"]}
    updated_entry, updated_meta = copy.deepcopy(entry), copy.deepcopy(metadata)
    collection = updated_meta["spec"]["collection"]
    old_meta = {c["identity"]["id"]: c for c in collection["children"]}
    updated_entry["source"]["ref"] = updated_meta["provenance"]["content"]["ref"] = new_ref
    updated_entry["children"], collection["children"] = [], []
    for raw in discovered:
        cid, path = raw["id"], safe_path(raw["path"])
        if (not SLUG.fullmatch(cid) or len(cid) > 64 or path.split("/")[-1] != cid
                or not re.fullmatch(r"[A-Za-z0-9_./-]{1,256}", path)):
            raise ValueError("unsupported inventory path")
        child = {"id": cid, "path": path}
        if "name" in raw:
            # The generator's display_name cannot be overridden by an i18n override.
            if raw["name"] != previous.get(cid, {}).get("name"):
                raise ValueError("new upstream display name needs manual review")
            child["name"] = raw["name"]
        if "version" in raw:
            if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", raw["version"]):
                raise ValueError("unsupported release")
            child["version"] = raw["version"]
        child["i18n"] = copy.deepcopy(previous.get(cid, {}).get("i18n")) or {
            "en-US": {"shortDesc": f"Review and translation pending for {cid}."},
            "zh-CN": {"shortDesc": f"子技能 {cid} 待审核和翻译。"},
        }
        updated_entry["children"].append(child)
        side = old_meta.get(cid) or {
            "identity": {"kind": "skill", "id": cid, "parentId": entry["id"]},
            "presentation": {"defaultLocale": "en-US", "i18n": {}, "tags": []},
        }
        side["path"] = path
        side["release"] = ({"state": "known", "version": child["version"], "versionScheme": "semver"}
                           if "version" in child else {"state": "unknown"})
        for locale, payload in child["i18n"].items():
            display = side["presentation"]["i18n"].setdefault(locale, {"name": child.get("name", cid)})
            display["summary"] = payload["shortDesc"]
        collection["children"].append(side)
    collection["childCount"] = len(discovered)
    return updated_entry, updated_meta


def compute_child_diff(
    old_children: list[dict[str, Any]],
    new_children: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compare declared children with upstream-discovered children."""
    old_by_id = {c["id"]: c for c in old_children}
    new_by_id = {c["id"]: c for c in new_children}

    added = [new_by_id[cid] for cid in sorted(new_by_id.keys() - old_by_id.keys())]
    removed = [old_by_id[cid] for cid in sorted(old_by_id.keys() - new_by_id.keys())]
    moved = []
    unchanged = 0
    for cid in sorted(old_by_id.keys() & new_by_id.keys()):
        old_path = old_by_id[cid].get("path")
        new_path = new_by_id[cid].get("path")
        if old_path != new_path:
            moved.append({"id": cid, "oldPath": old_path, "newPath": new_path})
        else:
            unchanged += 1
    return {
        "added": added,
        "removed": removed,
        "moved": moved,
        "unchanged": unchanged,
    }


def render_pr_body(
    target: dict[str, Any],
    diff: dict[str, Any],
) -> str:
    """Format standard 5-section desirecore/* Draft PR description."""
    item_id = target["id"]
    old_ref = target["ref"][:12]
    new_ref = target["head"][:12]
    lines = [
        "## 改了什么 / What Changed",
        f"自动检测到合集 `{item_id}` 上游目录发生变更（`upstream-path-change`），使用 `scripts/gen-collection-children.py` 生成 `{old_ref}` → `{new_ref}` 的子技能同步草稿 PR。",
        "",
        "## 修改前 / Before",
        f"- 上游 pin：`{target['ref']}`",
        "",
        "## 修改后 / After",
        f"- 候选 pin：`{target['head']}`（草稿，需人工复核新增/移除子技能及翻译后再转正）",
        f"- 变动统计：新增 **{len(diff['added'])}** / 移除 **{len(diff['removed'])}** / 迁移 **{len(diff['moved'])}** / 路径不变 **{diff['unchanged']}**",
    ]
    if diff["moved"]:
        lines += ["", "### 迁移路径 / Moved", "| 子技能 ID | 旧路径 | 新路径 |", "|---|---|---|"]
        for m in diff["moved"]:
            lines.append(f"| `{m['id']}` | `{m['oldPath']}` | `{m['newPath']}` |")
    if diff["added"]:
        lines += ["", "### 新增子技能（待人工复核与翻译）/ Added", "| 子技能 ID | 路径 |", "|---|---|"]
        for a in diff["added"]:
            lines.append(f"| `{a['id']}` | `{a['path']}` |")
    if diff["removed"]:
        lines += ["", "### 移除子技能 / Removed", "| 子技能 ID | 原路径 |", "|---|---|"]
        for r in diff["removed"]:
            lines.append(f"| `{r['id']}` | `{r['path']}` |")
    lines += [
        "",
        "## 影响了什么 / Impact",
        f"- 仅同步草稿分支的 `skills/{item_id}/` 下条目、sidecar 与必要的双语覆盖文件。保留旧审核，不自动合并。",
        "",
        "## 怎么验证 / Verification",
        "- 按固定提交生成并回读子技能清单，已检查翻译新鲜度。未执行上游代码或客户端安装。",
        "- 严格目录和 i18n 校验均受阻。旧 `compliance.reviewedRef` 和已有机器回执只适用于旧快照。",
        "- 请复核全部候选内容、许可、依赖、集合数量及双语描述，替换新增项占位文案并同步 overrides。",
        "- 完成真实审核并更新相应证据后，重跑目录、翻译和合集校验。所有必需检查通过后方可转正。",
    ]
    body = "\n".join(lines) + "\n"
    if len(body) > 60000:
        raise ValueError("inventory diff exceeds PR size budget")
    return body


# These checks must genuinely block admission. Never edit or simulate a successful receipt.
OLD_REF_ERROR = ("installable-evidence", "compliance.reviewedRef must match the immutable content ref/digest")
OLD_RECEIPT_ERRORS = {
    ("automated-review-evidence", "回执来源必须与当前 provenance 完全一致"),
    ("automated-review-evidence", "回执必须绑定当前 Skill 或合集成员的内容路径"),
}


def validate_draft(checkout: Path, item_id: str) -> None:
    for cmd in (["scripts/catalog/validate_catalog_metadata.py", "--require-complete"],
                ["scripts/i18n/validate-i18n.py"]):
        result = subprocess.run(["uv", "run", "--quiet", *cmd, "--json"], cwd=checkout,
                                text=True, capture_output=True, timeout=300)
        if result.returncode != 1:
            raise ValueError(f"{cmd[0]} did not report a blocked candidate")
        report = json.loads(result.stdout)
        issues = report["issues"] if isinstance(report, dict) else report
        errors = {(issue["path"], issue["rule"], issue["message"]) for issue in issues
                  if issue["severity"] != "warning"}
        rel = f"skills/{item_id}/{SIDECAR}"
        allowed = {(rel, *error) for error in OLD_RECEIPT_ERRORS | {OLD_REF_ERROR}}
        if (rel, *OLD_REF_ERROR) not in errors or errors - allowed:
            raise ValueError(f"{cmd[0]} reported unexpected errors")
    subprocess.run(["uv", "run", "--quiet", "scripts/i18n/translate.py", "--check"], cwd=checkout,
                   capture_output=True, check=True, timeout=300)


def prepare_draft(checkout: Path, result: dict) -> tuple[list[str], str]:
    """Generate and validate only in the proposer's detached trusted worktree."""
    folder = checkout / "skills" / result["id"]
    snapshot = read_collection(folder, result)
    if not snapshot:
        raise ValueError("base collection no longer matches report")
    entry, metadata = snapshot
    # Load the trusted base's generator so it resolves overrides in this checkout.
    spec = importlib.util.spec_from_file_location("collection_generator", checkout / "scripts/gen-collection-children.py")
    generator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generator)
    with tempfile.TemporaryDirectory(prefix="collection-inventory-") as tmp:
        repo = Path(tmp)
        fetch_snapshot(repo, entry["source"], result["head"])
        discovered = discover_inventory(repo, result["head"], generator)
    candidate, sidecar = apply_collection_sync(entry, metadata, discovered, result["head"])
    children = candidate["children"]
    diff = compute_child_diff(entry["children"], children)
    if not (diff["removed"] or diff["moved"]):
        raise ValueError("reported path change not reproduced")

    override_path = folder / OVERRIDES
    previous = json.loads(override_path.read_text(encoding="utf-8")) if override_path.exists() else {}
    overrides = {
        child["id"]: {"i18n": child["i18n"]} for raw, child in zip(discovered, children)
        if child["id"] in previous or child["i18n"] != raw.get("i18n")
    }
    changes = {"entry.json": candidate, SIDECAR: sidecar}
    if overrides != previous:
        changes[OVERRIDES] = overrides
    paths = []
    for filename, data in changes.items():
        path = folder / filename
        if path.is_symlink() or path.resolve().parent != checkout.resolve() / "skills" / result["id"]:
            raise ValueError("unexpected catalog destination")
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        paths.append(path.relative_to(checkout).as_posix())
    if generator.apply_presentation_overrides(result["id"], discovered) != children:
        raise ValueError("inventory is not reproducible from pinned source and overrides")
    validate_draft(checkout, result["id"])
    return paths, render_pr_body(result, diff)
