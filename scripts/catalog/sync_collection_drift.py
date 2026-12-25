#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6.0"]
# ///
"""Generate Draft sync PRs when a collection's upstream paths or members drift.

Reads `results.json` produced by `scripts/catalog/check_upstream_health.py` and
finds git collection entries (`entry.json` with non-empty `children`) whose
issues include `upstream-path-change` (or `new-skill` paired with `outdated`).

For each drifting collection it discovers the upstream child inventory via
`scripts/gen-collection-children.py`, computes the exact added / removed / moved
diff, and (only with `--publish`) opens a Draft PR containing the synced
inventory and comparison table. It never auto-merges and never modifies the
default branch directly.
"""

from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
SKILLS_DIR = ROOT / "skills"
GENERATOR_PATH = ROOT / "scripts" / "gen-collection-children.py"
SHA = re.compile(r"^[0-9a-f]{40}$")
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]*$")
MAINTAINER_EMAIL = "993498039@qq.com"


def _load_generator():
    spec = importlib.util.spec_from_file_location("market_collection_generator", GENERATOR_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {GENERATOR_PATH}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def run(*args: str, cwd: Path | None = None) -> str:
    return subprocess.run(
        args,
        cwd=cwd,
        check=True,
        text=True,
        capture_output=True,
    ).stdout.strip()


def find_collection_drift_targets(
    results: list[dict[str, Any]],
    skills_dir: Path = SKILLS_DIR,
) -> list[dict[str, Any]]:
    """Select git collections with `upstream-path-change` (not held or broken)."""
    targets: list[dict[str, Any]] = []
    for result in results:
        if result.get("kind") != "skill":
            continue
        item_id = result.get("id", "")
        if not SLUG.fullmatch(item_id):
            continue
        statuses = {issue.get("status") for issue in result.get("issues", [])}
        if "upstream-path-change" not in statuses:
            continue
        if statuses & {"bad-repo", "bad-branch", "bad-ref", "bad-path", "unreachable", "stale-hold"}:
            continue
        ref = result.get("ref") or ""
        head = result.get("head") or ""
        if not (SHA.fullmatch(ref) and SHA.fullmatch(head)) or ref == head:
            continue
        entry_path = skills_dir / item_id / "entry.json"
        if not entry_path.is_file():
            continue
        entry = json.loads(entry_path.read_text(encoding="utf-8"))
        source = entry.get("source") or {}
        if source.get("kind") != "git" or source.get("repoUrl") != result.get("url"):
            continue
        if source.get("ref") != ref:
            continue
        if not entry.get("children"):
            continue
        targets.append({
            "id": item_id,
            "url": source["repoUrl"],
            "ref": ref,
            "head": head,
            "statuses": sorted(s for s in statuses if isinstance(s, str)),
        })
    return targets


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


def apply_collection_sync(
    entry: dict[str, Any],
    metadata: dict[str, Any],
    discovered: list[dict[str, Any]],
    new_ref: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return updated (entry, metadata) preserving existing i18n and release fields."""
    updated_entry = copy.deepcopy(entry)
    updated_meta = copy.deepcopy(metadata)
    item_id = updated_entry["id"]

    old_i18n = {c["id"]: c.get("i18n") for c in entry.get("children", []) if c.get("i18n")}
    synced_children: list[dict[str, Any]] = []
    for child in discovered:
        item = copy.deepcopy(child)
        cid = item["id"]
        if cid in old_i18n:
            item["i18n"] = copy.deepcopy(old_i18n[cid])
        synced_children.append(item)

    updated_entry["source"]["ref"] = new_ref
    updated_entry["children"] = synced_children

    updated_meta["provenance"]["content"]["ref"] = new_ref

    old_meta_children = {
        c["identity"]["id"]: c
        for c in metadata.get("spec", {}).get("collection", {}).get("children", [])
    }
    new_meta_children: list[dict[str, Any]] = []
    for child in synced_children:
        cid = child["id"]
        version = child.get("version")
        if version is not None:
            release = {"state": "known", "version": version, "versionScheme": "semver"}
        else:
            release = {"state": "unknown"}

        if cid in old_meta_children:
            mc = copy.deepcopy(old_meta_children[cid])
            mc["path"] = child["path"]
            mc["release"] = release
            if "i18n" in child:
                en = child["i18n"].get("en-US", {}).get("shortDesc")
                zh = child["i18n"].get("zh-CN", {}).get("shortDesc")
                if en:
                    mc["presentation"]["i18n"]["en-US"]["summary"] = en
                if zh:
                    mc["presentation"]["i18n"]["zh-CN"]["summary"] = zh
            new_meta_children.append(mc)
        else:
            en = (child.get("i18n") or {}).get("en-US", {}).get("shortDesc", f"Upstream skill {cid}.")
            zh = (child.get("i18n") or {}).get("zh-CN", {}).get("shortDesc", f"上游新增子技能：{cid}（待人工翻译与复核）。")
            new_meta_children.append({
                "identity": {"kind": "skill", "id": cid, "parentId": item_id},
                "path": child["path"],
                "presentation": {
                    "defaultLocale": "en-US",
                    "i18n": {
                        "en-US": {"name": cid, "summary": en},
                        "zh-CN": {"name": cid, "summary": zh},
                    },
                    "tags": [],
                },
                "release": release,
            })

    updated_meta["spec"]["collection"]["children"] = new_meta_children
    updated_meta["spec"]["collection"]["childCount"] = len(new_meta_children)
    return updated_entry, updated_meta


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
        f"- 变动统计：新增 **{len(diff['added'])}** / 移除 **{len(diff['removed'])}** / 迁移 **{len(diff['moved'])}** / 未变 **{diff['unchanged']}**",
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
        f"- 仅影响草稿分支的 `skills/{item_id}/entry.json` 与 `skills/{item_id}/catalog-metadata.v1.json`，不自动合并。",
        "",
        "## 怎么验证 / Verification",
        "- 已由 `scripts/gen-collection-children.py` 自动生成清单。",
        "- 转正前请人工复核新增子技能指令/代码安全性、补齐双语摘要并确认 CI（`validate` / `translate`）全绿。",
    ]
    return "\n".join(lines) + "\n"


def has_open_pr(repository: str, branch: str, item_id: str) -> bool:
    prs = json.loads(run(
        "gh", "pr", "list", "--repo", repository, "--state", "open", "--limit", "500",
        "--json", "headRefName",
    ))
    for pr in prs:
        head = pr.get("headRefName", "")
        if head == branch or head.startswith(f"updates/{item_id}-") or head.startswith(f"collection-sync/{item_id}-"):
            return True
    return False


def publish_drift_pr(
    target: dict[str, Any],
    repository: str,
    actor: str,
    generator: Any,
) -> str:
    """Create a Draft PR with synced collection children. Returns outcome string."""
    item_id = target["id"]
    branch = f"collection-sync/{item_id}-{target['head'][:12]}"
    if has_open_pr(repository, branch, item_id):
        return f"skipped {item_id}: open PR already exists"

    with tempfile.TemporaryDirectory(prefix=f"col-sync-{item_id}-") as tmp:
        upstream_dir = Path(tmp) / "upstream"
        worktree_dir = Path(tmp) / "market"
        generator.clone_pinned(target["url"], target["head"], upstream_dir)
        discovered = generator.discover_children(upstream_dir, target["head"])

        entry_path = ROOT / "skills" / item_id / "entry.json"
        meta_path = ROOT / "skills" / item_id / "catalog-metadata.v1.json"
        old_entry = json.loads(entry_path.read_text(encoding="utf-8"))
        old_meta = json.loads(meta_path.read_text(encoding="utf-8"))

        diff = compute_child_diff(old_entry.get("children", []), discovered)
        if not (diff["added"] or diff["removed"] or diff["moved"]):
            return f"skipped {item_id}: no child inventory diff at {target['head'][:12]}"

        updated_entry, updated_meta = apply_collection_sync(old_entry, old_meta, discovered, target["head"])
        run("git", "worktree", "add", "-B", branch, str(worktree_dir), "HEAD", cwd=ROOT)
        try:
            wt_entry = worktree_dir / "skills" / item_id / "entry.json"
            wt_meta = worktree_dir / "skills" / item_id / "catalog-metadata.v1.json"
            wt_entry.write_text(json.dumps(updated_entry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            wt_meta.write_text(json.dumps(updated_meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            run("git", "add", "--", f"skills/{item_id}/entry.json", f"skills/{item_id}/catalog-metadata.v1.json", cwd=worktree_dir)
            run(
                "git", "-c", f"user.name={actor}", "-c", f"user.email={MAINTAINER_EMAIL}",
                "commit", "-m", f"chore(market): 同步 {item_id} 上游合集子技能清单（草稿）",
                cwd=worktree_dir,
            )
            run("git", "push", "--force-with-lease", "-u", "origin", branch, cwd=worktree_dir)
            body_path = Path(tmp) / "pr-body.md"
            body_path.write_text(render_pr_body(target, diff), encoding="utf-8")
            pr_url = run(
                "gh", "pr", "create", "--repo", repository, "--draft",
                "--base", "main", "--head", branch,
                "--title", f"chore(market): 同步 {item_id} 上游合集子技能清单（草稿）",
                "--body-file", str(body_path),
            )
            return f"opened draft PR for {item_id}: {pr_url}"
        finally:
            subprocess.run(["git", "worktree", "remove", "--force", str(worktree_dir)], cwd=ROOT, capture_output=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path, help="Path to results.json from check_upstream_health.py")
    parser.add_argument("--publish", action="store_true", help="Open Draft PRs for drifting collections")
    parser.add_argument("--limit", type=int, default=5, help="Max Draft PRs to open per run (0 = unlimited)")
    args = parser.parse_args(argv)

    repository = os.environ.get("GITHUB_REPOSITORY", "desirecore/market")
    actor = os.environ.get("MARKET_MAINTAINER_LOGIN", "mashagua")
    results = json.loads(args.results.read_text(encoding="utf-8"))
    targets = find_collection_drift_targets(results)
    if not targets:
        print("No collection upstream-path-change drift targets found.")
        return 0

    print(f"Found {len(targets)} drifting collection(s): {', '.join(t['id'] for t in targets)}")
    if not args.publish:
        for t in targets:
            print(f"  [dry-run] {t['id']}: {t['ref'][:12]} -> {t['head'][:12]} ({', '.join(t['statuses'])})")
        return 0

    generator = _load_generator()
    selected = targets if args.limit == 0 else targets[: args.limit]
    for target in selected:
        try:
            print(" ", publish_drift_pr(target, repository, actor, generator))
        except Exception as exc:  # keep one failing collection from aborting the others
            print(f"  [error] {target['id']}: {exc}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
