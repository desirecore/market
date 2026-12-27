#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6.0"]
# ///
"""自动核验上游候选并提交 PR；不能确认的事项保留为有明确原因的草稿。"""
from __future__ import annotations

import argparse
import copy
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

from audit_skill_update import audit_update, AuditBlocked
from frontmatter_sync import try_recover_frontmatter_update
from tracked_updates import check_identity, EMAIL
from update_groups import MAX_ITEMS, group_branch, members, single_id, source_key

ROOT = Path(__file__).resolve().parents[2]
SHA = re.compile(r"[0-9a-f]{40}")
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def candidate(entry: dict, metadata: dict, result: dict) -> tuple[dict, dict] | None:
    """只接受检查时与当前目录仍一致、没有路径/可用性错误的 Skill。"""
    source = entry.get("source", {})
    statuses = {issue["status"] for issue in result.get("issues", [])}
    if (result.get("kind") != "skill" or not SLUG.fullmatch(result.get("id", ""))
            or entry.get("id") != result["id"] or source.get("kind") != "git"
            or source.get("repoUrl") != result.get("url")
            or source.get("ref") != result.get("ref")
            or not SHA.fullmatch(result.get("ref") or "")
            or not SHA.fullmatch(result.get("head") or "")
            or result["ref"] == result["head"]
            or "outdated" not in statuses or statuses - {"outdated", "new-skill"}):
        return None
    content = metadata.get("provenance", {}).get("content", {})
    if (content.get("kind") != "git" or content.get("url") != source["repoUrl"]
            or content.get("ref") != source["ref"]):
        return None
    updated, sidecar = copy.deepcopy(entry), copy.deepcopy(metadata)
    updated["source"]["ref"] = result["head"]
    sidecar["provenance"]["content"]["ref"] = result["head"]
    # 候选基线不猜测版本、许可或审核成功；只有真实自动核验通过后才补写机器记录。
    # 自动核验受阻时保留旧审核回执，既有 installable-evidence 校验会阻止发布。
    return updated, sidecar



class FailureReason(str):
    def __new__(cls, error):
        from update_diagnostics import render_findings
        findings = getattr(error, 'findings', [])
        value = str(error) + ('\n\n' + render_findings(findings) if findings else '')
        obj = super().__new__(cls, value)
        obj.findings = findings
        return obj


def prepare_proposal(entry: dict, metadata: dict, result: dict, candidate_view=None):
    proposed = candidate(entry, metadata, result)
    if proposed is None:
        return None, None, '不符合固定来源候选条件'
    try:
        review_path = ROOT / "skills" / entry["id"] / "special-review.v1.json"
        special_review = json.loads(review_path.read_text()) if review_path.is_file() else None
        updated, sidecar, audit = audit_update(entry, metadata, result, special_review=special_review, candidate_view=candidate_view)
        return (updated, sidecar), audit, None
    except (AuditBlocked, OSError, ValueError, TypeError, KeyError, AttributeError, RuntimeError, subprocess.SubprocessError) as error:
        if candidate_view is None:
            recovered = _recover_frontmatter_proposal(entry, metadata, result, error)
            if recovered is not None:
                return recovered
        # 保留旧审核证据；失败必须可见，不能改成机器审核已通过。
        if not hasattr(error, 'findings'):
            error.findings = [dict(id=entry['id'], path=entry.get('source', {}).get('path') or '.', oldRef=result['ref'], newRef=result['head'], gate='source-static-audit', state='blocked', origin='unknown', reason=type(error).__name__ + ': ' + str(error), repair='读取精确来源并重跑实际失败审核；不能推断未执行阶段已通过。 / Read exact source objects and rerun the failed audit; unexecuted stages are not passes.')]
        if hasattr(error, 'findings'):
            error.findings.append(dict(id=entry['id'], path='.', oldRef=result['ref'], newRef=result['head'],
                gate='proposal-repository-validation', state='not_checked', origin='unknown',
                reason='审核已阻断，本提案器没有运行其后的目录/本地化/合集生成校验。 / Audit blocked; this proposer did not run subsequent catalog, localization or collection-generation validators.',
                repair='先修复审核门槛，再实际运行并记录每条校验；不得把未运行说成通过。 / Fix audit gates, then execute and record each validator; unrun checks are not passes.'))
        return proposed, None, FailureReason(error)


def _load_child_overrides(item_id: str) -> dict | None:
    path = ROOT / "skills" / item_id / "collection-child-overrides.json"
    if not path.is_file():
        return None
    data = json.loads(path.read_text())
    return data if isinstance(data, dict) else None


def _recover_frontmatter_proposal(entry: dict, metadata: dict, result: dict, error: BaseException):
    """If the only blocker is a name/description/frontmatter change, sync listing copy and re-audit."""
    if not isinstance(error, AuditBlocked):
        return None
    review_path = ROOT / "skills" / entry["id"] / "special-review.v1.json"
    try:
        special_review = json.loads(review_path.read_text()) if review_path.is_file() else None
    except (OSError, ValueError):
        return None
    recovered = try_recover_frontmatter_update(
        entry, metadata, result, special_review, error, overrides=_load_child_overrides(entry["id"]),
    )
    if recovered is None:
        return None
    updated, sidecar, audit, _review, files = recovered
    audit = dict(audit)
    audit["_files"] = files
    return (updated, sidecar), audit, None


def _proposal_extra_files(audit: dict | None) -> dict:
    if not isinstance(audit, dict):
        return {}
    extra = audit.pop("_files", None)
    return extra if isinstance(extra, dict) else {}


def coverage(results: list[dict], root: Path = ROOT) -> list[dict]:
    checked = {item['id']: item for item in results if item.get('kind') == 'skill'}
    rows = []
    for folder in sorted((root / 'skills').iterdir()):
        pointer = folder / 'entry.json'
        if pointer.is_file():
            entry = json.loads(pointer.read_text())
            kind = entry.get('source', {}).get('kind', 'unknown')
            result = checked.get(entry['id'])
            if (folder / 'upstream-health-hold.json').exists():
                status, reason = 'held', '保留已登记的 hold 决策，需解除 hold 后再推进来源'
            elif kind != 'git':
                sidecar_path = folder / 'catalog-metadata.v1.json'
                governance = json.loads(sidecar_path.read_text()).get('governance', {}) if sidecar_path.is_file() else {}
                if governance.get('availability') != 'installable':
                    status, reason = 'governance-blocked', '当前仅收录或缺少准入证据；不能自动提升为可安装'
                else:
                    status, reason = 'requires-version-feed', 'ZIP/Web 需要可验证的新版发现地址及旧快照；不猜版本或审核成功'
            elif result is None:
                status, reason = 'not-checked', '本轮未包含此来源检查'
            else:
                statuses = {item['status'] for item in result['issues']}
                if statuses == {'ok'}:
                    status, reason = 'current', '检查的固定来源没有待处理变化'
                elif statuses <= {'outdated', 'new-skill'} and 'outdated' in statuses:
                    status, reason = 'queued', '等待有界自动审核预算'
                else:
                    status, reason = 'manual-review-required', ', '.join(sorted(statuses))
            rows.append({'id': entry['id'], 'sourceKind': kind, 'status': status, 'reason': reason, 'oldRef': (result or {}).get('ref'), 'newRef': (result or {}).get('head')})
            for child in entry.get('children', []):
                rows.append({'id': entry['id'] + '/' + child['id'], 'parentId': entry['id'], 'sourceKind': 'collection-child', 'status': status, 'reason': reason})
        elif (folder / 'SKILL.md').is_file():
            rows.append({'id': folder.name, 'sourceKind': 'market-content', 'status': 'market-release',
                         'reason': '内容随市场主仓发布；不另外复制或推测第三方最新来源'})
    return rows


def run(*args: str, cwd: Path = ROOT) -> str:
    return subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()



def remote_branch_tip(branch: str, cwd: Path) -> str | None:
    """Return an exact remote tip; only ls-remote's no-match status means absent."""
    ref = f"refs/heads/{branch}"
    try:
        raw = run("git", "ls-remote", "--exit-code", "--refs", "origin", ref, cwd=cwd)
    except subprocess.CalledProcessError as error:
        if error.returncode == 2:
            return None
        raise
    head, sep, reported_ref = raw.partition("\t")
    if not sep or reported_ref != ref or not SHA.fullmatch(head):
        raise ValueError("unexpected exact remote ref response")
    return head


def push_new_branch(branch: str, cwd: Path) -> None:
    # An empty expected value means the ref must not exist. This guards the
    # lookup/push race even if an existing branch could be fast-forwarded.
    ref = f"refs/heads/{branch}"
    run("git", "push", f"--force-with-lease={ref}:", "origin", f"HEAD:{ref}", cwd=cwd)


def read_existing_candidate(repository, item_id, pr):
    """Static data only. Never check out, import or execute the candidate."""
    head = pr.get('headRefOid', '')
    if not SHA.fullmatch(head) or not isinstance(pr.get('number'), int):
        return None
    view = {'head':head, 'number':pr['number'], 'isDraft':pr.get('isDraft')}
    for key, filename in [('entry','entry.json'),('metadata','catalog-metadata.v1.json'),('audit','upstream-audit.v1.json')]:
        try:
            data = run('gh','api','-H','Accept: application/vnd.github.raw+json',
                       f'repos/{repository}/contents/skills/{item_id}/{filename}?ref={head}')
            if len(data) > 1024*1024:
                raise ValueError('candidate metadata exceeds budget')
            view[key] = json.loads(data)
            if not isinstance(view[key], dict):
                raise ValueError('candidate metadata must be an object')
        except subprocess.CalledProcessError as error:
            err_text = f"{error.stdout or ''}\n{error.stderr or ''}"
            if key == 'audit' and pr.get('isDraft') and (
                'HTTP 404' in err_text or '"status": "404"' in err_text or 'Not Found' in err_text
            ):
                # Blocked Draft PRs for skills without a prior upstream-audit.v1.json on main
                # legitimately have no receipt file yet; candidate_consistency handles audit=None.
                view[key] = None
                continue
            # A refused/failed read is unknown, never proof of a missing or stale receipt.
            raise
    checks = json.loads(run('gh','api',f'repos/{repository}/commits/{head}/check-runs?per_page=100'))
    view['checks'] = [{k: c.get(k) for k in ('name','status','conclusion','details_url')} for c in checks.get('check_runs', [])]
    if checks.get('total_count', 0) > len(view['checks']):
        view['checks'].append({'name':'remaining checks beyond page budget / 超出读取预算的检查','status':'not_checked','conclusion':None})
    return view

def write_coverage(rows, destination):
    if destination is None:
        return
    parents = {row['id']: row for row in rows if not row.get('parentId')}
    for row in rows:
        if row.get('parentId'):
            parent = parents[row['parentId']]
            row.update(status=parent['status'], reason='随父合集核验 / See parent audit: ' + parent['reason'].split('\n')[0])
    destination.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n")
    summary = ["| Skill | 来源 | 更新状态 | 说明 |", "|---|---|---|---|"]
    summary.extend(f"| {row['id']} | {row['sourceKind']} | {row['status']} | {row['reason'].replace('|', '/').replace(chr(10), ' ')} |" for row in rows)
    destination.with_suffix('.md').write_text("\n".join(summary) + "\n")


MAX_PR_BODY_CHARS = 60000


def _format_pr_body(
    item_id: str,
    old_ref: str,
    new_ref: str,
    paths: list[str],
    audit: dict | None,
    reason: str = "",
    *,
    promoted: bool = False,
) -> str:
    file_list = "、".join(f"`{p}`" for p in paths)
    if audit:
        summary = (
            f"将 `{item_id}` 上游快照从 `{old_ref}` 更新至 `{new_ref}`（已有草稿 PR 按最新 `main` 规则重审通过并转为 Ready）。"
            if promoted else
            f"将 `{item_id}` 上游快照从 `{old_ref}` 更新至 `{new_ref}`。"
        )
        after_line = f"- 上游 pin：`{new_ref}`（自动来源、许可与结构化元数据核验通过，已生成机器审计回执 `upstream-audit.v1.json`）。"
        impact_line = (
            f"- **影响范围**：`skills/{item_id}` 目录元数据与固定上游快照（涉及文件：{file_list}）。\n"
            "- **未改变项 / 边界**：不执行上游代码，不代表软件安全认证或真实运行验收，不自动合并；非结构化依赖和行为变化仍需结合 PR 差异复核。"
        )
        verify_block = (
            "- 自动静态核验：通过（`automated:source-license-metadata-v1`）。\n"
            "- 仓库校验：`validate_catalog_metadata.py --require-complete`、`validate-i18n.py`、`translate.py --check`（及合集校验，如适用）通过。\n"
            "- 未执行项：未运行上游代码或客户端实装（Automated source/license/metadata verification, not a security certification or runtime acceptance. No auto-merge.）。\n\n"
            "```json\n" + json.dumps(audit, ensure_ascii=False, indent=2) + "\n```\n"
        )
    else:
        summary = f"提议将 `{item_id}` 上游快照从 `{old_ref}` 更新至 `{new_ref}`（自动核验未通过，保持草稿）。"
        after_line = f"- 候选 pin：`{new_ref}`（自动核验阻断，保留旧审核回执与草稿，不能据此发布新版）。"
        impact_line = (
            f"- **影响范围**：仅草稿候选（涉及文件：{file_list}），未更新审核通过回执。\n"
            "- **未改变项 / 边界**：保留原可信 `main` 审核回执，不执行上游代码，不自动合并。"
        )
        verify_block = (
            "- 自动静态核验：未通过（Automated source/license/metadata verification blocked; kept as draft. No auto-merge.）。\n\n"
            + str(reason) + "\n"
        )
    return _truncate_pr_body(
        f"## 改了什么 / What Changed\n{summary}\n\n"
        f"## 修改前 / Before\n- 上游 pin：`{old_ref}`\n\n"
        f"## 修改后 / After\n{after_line}\n\n"
        f"## 影响了什么 / Impact\n{impact_line}\n\n"
        f"## 怎么验证 / Verification\n{verify_block}"
    )


def _truncate_pr_body(text: str, limit: int = MAX_PR_BODY_CHARS) -> str:
    """Keep PR body safely below GitHub's 65,536-character API limit."""
    if len(text) <= limit:
        return text
    notice = (
        "\n\n---\n"
        "> 审核详情过长已截断（超过 GitHub PR 正文字符上限）；完整逐项结果请见本次 Workflow 的 `audit-results` artifact。\n"
        "> Truncated to stay within GitHub's PR body character limit; see the workflow `audit-results` artifact for complete per-item findings.\n"
    )
    return text[: max(0, limit - len(notice))].rstrip() + notice


def _is_automated_draft_only(item_id: str, pr_details: dict) -> bool:
    """Return True only if every commit and file on the Draft PR is from the automated proposer."""
    allowed_headlines = {
        f"chore(market): 提议更新 {item_id} 上游快照",
        f"chore(market): 重审通过并更新 {item_id} 上游快照",
    }
    commits = pr_details.get("commits") or []
    if not commits:
        return False
    for commit in commits:
        headline = (commit.get("messageHeadline") or "").strip()
        if headline in allowed_headlines:
            continue
        if headline.startswith(("Merge branch 'main'", "Merge remote-tracking branch")):
            continue
        if re.fullmatch(r"Merge commit '[0-9a-f]{40}' into HEAD", headline):
            continue
        return False
    allowed_files = {
        f"skills/{item_id}/entry.json",
        f"skills/{item_id}/catalog-metadata.v1.json",
        f"skills/{item_id}/upstream-audit.v1.json",
        f"skills/{item_id}/special-review.v1.json",
        f"skills/{item_id}/collection-child-overrides.json",
    }
    review_prefix = f"docs/update-reviews/{item_id}-"
    files = pr_details.get("files") or []
    for item in files:
        path = item.get("path") or ""
        if path in allowed_files:
            continue
        if path.startswith(review_prefix) and path.endswith(".json"):
            continue
        return False
    return True


def promote_verified_draft_pr(
    repository: str,
    actor: str,
    item_id: str,
    pr: dict,
    branch: str,
    entry_path: Path,
    metadata_path: Path,
    proposed: tuple[dict, dict],
    audit: dict,
    result: dict,
) -> tuple[bool, str]:
    """Safely sync a bot-authored Draft PR with main and mark Ready when re-audit passes.

    Never touches non-draft PRs, PRs for a different target SHA, or PRs with manual
    human commits/files. Uses a normal merge of main (no rebase, no force-push) and
    re-runs all repository validators before pushing and calling `gh pr ready`.
    """
    pr_number = pr.get("number")
    if not pr.get("isDraft") or not pr_number or pr.get("headRefName") != branch:
        return False, ""
    pr_details = json.loads(
        run("gh", "pr", "view", str(pr_number), "--repo", repository, "--json", "commits,files")
    )
    if not _is_automated_draft_only(item_id, pr_details):
        return False, "已有草稿包含人工修改，保留原样由维护者处理 / Existing draft has manual edits; left untouched"

    main_sha = run("git", "rev-parse", "HEAD")
    with tempfile.TemporaryDirectory() as tmp:
        checkout = Path(tmp) / "repo"
        if run("git", "rev-parse", "--is-shallow-repository") == "true":
            run("git", "fetch", "--unshallow", "origin", "main")
        run("git", "fetch", "origin", branch)
        run("git", "worktree", "add", "--detach", str(checkout), "FETCH_HEAD")
        try:
            branch_tip_before = run("git", "rev-parse", "HEAD", cwd=checkout)
            try:
                run("git", "-c", f"user.name={actor}", "-c", f"user.email={EMAIL}",
                    "merge", "--no-edit", main_sha, cwd=checkout)
            except subprocess.CalledProcessError:
                return False, "同步 main 时存在冲突，保持草稿由人工处理 / Merge with main conflicted; kept as draft"

            paths = []
            extra_files = _proposal_extra_files(audit)
            for path, data in zip((entry_path, metadata_path), proposed):
                rel = path.relative_to(ROOT)
                (checkout / rel).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
                paths.append(str(rel))
            audit_path = f"skills/{item_id}/upstream-audit.v1.json"
            (checkout / audit_path).write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n")
            paths.append(audit_path)
            for rel, text in extra_files.items():
                destination = checkout / rel
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_text(text)
                paths.append(rel)

            # Remove any stale blocked review JSON for this item if present on the draft branch
            review_dir = checkout / "docs/update-reviews"
            if review_dir.is_dir():
                for stale in sorted(review_dir.glob(f"{item_id}-*.json")):
                    rel_stale = str(stale.relative_to(checkout))
                    stale.unlink()
                    paths.append(rel_stale)

            try:
                run("uv", "run", "--quiet", "scripts/catalog/validate_catalog_metadata.py", "--require-complete", cwd=checkout)
                run("uv", "run", "--quiet", "scripts/i18n/validate-i18n.py", f"skills/{item_id}", cwd=checkout)
                run("uv", "run", "--quiet", "scripts/i18n/translate.py", "--check", f"skills/{item_id}", cwd=checkout)
                if proposed[0].get("children"):
                    run("uv", "run", "--quiet", "scripts/gen-collection-children.py", "--check", item_id, cwd=checkout)
            except subprocess.CalledProcessError as error:
                detail = str(error.stdout or error.stderr or "目录校验失败")[-2000:]
                return False, f"重审后目录或本地化校验未通过，保持草稿 / Re-audit catalog/i18n validation failed; kept as draft: {detail}"

            run("git", "add", "-A", "--", *paths, cwd=checkout)
            committed = False
            if run("git", "status", "--porcelain", cwd=checkout):
                run("git", "-c", f"user.name={actor}", "-c", f"user.email={EMAIL}",
                    "commit", "-m", f"chore(market): 重审通过并更新 {item_id} 上游快照", cwd=checkout)
                committed = True
            if committed or run("git", "rev-parse", "HEAD", cwd=checkout) != branch_tip_before:
                run("git", "push", "origin", f"HEAD:refs/heads/{branch}", cwd=checkout)

            body = Path(tmp) / "body.md"
            body.write_text(
                _format_pr_body(item_id, result["ref"], result["head"], paths, audit, promoted=True),
                encoding="utf-8",
            )
            run("gh", "api", "--method", "PATCH", f"repos/{repository}/pulls/{pr_number}",
                "-F", f"body=@{body}", cwd=checkout)
            run("gh", "pr", "ready", str(pr_number), "--repo", repository, cwd=checkout)
            return True, "已有草稿 PR 按最新 main 规则重审通过，已同步主干并转为 Ready / Existing draft PR passed re-audit under latest main; synced with main and marked ready"
        finally:
            run("git", "worktree", "remove", "--force", str(checkout))


def _non_installable_availability(metadata: dict) -> str | None:
    """Return availability string when explicitly set to a non-installable state (e.g. listing-only)."""
    availability = (metadata.get("governance") or {}).get("availability")
    if isinstance(availability, str) and availability and availability != "installable":
        return availability
    return None


def rotate_stale_automated_draft_pr(repository: str, item_id: str, pr: dict, new_head: str) -> tuple[bool, str]:
    """Close a stale bot-authored Draft PR when upstream moved to a newer commit that passes audit.

    Never touches non-draft PRs or Draft PRs containing manual human edits.
    """
    pr_number = pr.get("number")
    if not pr.get("isDraft") or not pr_number:
        return False, ""
    pr_details = json.loads(
        run("gh", "pr", "view", str(pr_number), "--repo", repository, "--json", "commits,files")
    )
    if not _is_automated_draft_only(item_id, pr_details):
        return False, "旧草稿包含人工修改，保留原样由维护者处理 / Stale draft has manual edits; left untouched"
    run(
        "gh", "pr", "close", str(pr_number), "--repo", repository,
        "--comment",
        f"上游已推进至新快照 `{new_head[:12]}` 且新快照已通过最新 `main` 自动核验，关闭旧自动草稿并由新 PR 替代。"
        f" / Upstream advanced to `{new_head[:12]}` and passed automated re-audit under latest `main`; closing stale automated draft in favor of a fresh PR.",
    )
    return True, f"已关闭过期自动草稿 #{pr_number}，改为提交新快照 PR"


def _parse_id_filter(raw: str | None) -> set[str] | None:
    if not raw or not raw.strip():
        return None
    ids: set[str] = set()
    for token in raw.split(","):
        item = token.strip()
        if not item:
            continue
        if not SLUG.fullmatch(item):
            raise ValueError(f"无效的技能 ID：{item}")
        ids.add(item)
    return ids or None


def _catalog_updated_sort_key(root: Path, item_id: str) -> tuple[str, str]:
    metadata_path = root / "skills" / item_id / "catalog-metadata.v1.json"
    timestamp = ""
    if metadata_path.is_file():
        try:
            data = json.loads(metadata_path.read_text())
            timestamps = data.get("timestamps") or {}
            for field in ("catalogUpdatedAt", "reviewedAt"):
                entry = timestamps.get(field)
                if isinstance(entry, dict) and isinstance(entry.get("value"), str) and entry["value"]:
                    timestamp = entry["value"]
                    break
        except (OSError, ValueError):
            pass
    return (timestamp, item_id)


def order_results(results: list[dict], root: Path, order: str) -> list[dict]:
    if order == "alphabetical":
        return list(results)
    return sorted(results, key=lambda r: _catalog_updated_sort_key(root, str(r.get("id", ""))))


def batch_index(results, by_id, id_filter, excluded):
    buckets = {}
    for result in results:
        name = result.get('id', '')
        if (result.get('kind') != 'skill' or not SLUG.fullmatch(name) or name in excluded
                or (id_filter is not None and name not in id_filter)
                or by_id.get(name, {}).get('status') != 'queued'):
            continue
        folder = ROOT / 'skills' / name
        if not (folder / 'catalog-metadata.v1.json').is_file():
            continue
        key = source_key(folder)
        if key:
            url, branch, path = key
            buckets.setdefault((url, branch, result.get('head')), {})[name] = (result, path)
    batches = {}
    for bucket in buckets.values():
        items = list(bucket.values())
        for offset in range(0, len(items), MAX_ITEMS):
            chunk = items[offset:offset + MAX_ITEMS]
            if len(chunk) > 1 and len({path for _, path in chunk}) == len(chunk):
                batches[chunk[0][0]['id']] = [r for r, _ in chunk]
    return batches


def prepare_batch(batch, repository, publish, prepared):
    ready = {}
    for result in batch:
        name = result['id']
        folder = ROOT / 'skills' / name
        entry, meta = (json.loads((folder / file).read_text())
                       for file in ('entry.json', 'catalog-metadata.v1.json'))
        if not candidate(entry, meta, result):
            continue
        single = f"updates/{name}-{result['head'][:12]}"
        if publish and (prior_pr(repository, single) or remote_branch_tip(single, ROOT) is not None):
            continue
        prepared[name] = prepare_proposal(entry, meta, result)
        proposed, audit, _ = prepared[name]
        if proposed and audit:
            ready[name] = (result, proposed, audit)
    return ready


def prior_pr(repository, branch):
    return json.loads(run("gh", "pr", "list", "--repo", repository, "--state", "all",
                          "--head", branch, "--json", "number"))


def validate_skill(checkout, name, entry):
    run("uv", "run", "--quiet", "scripts/i18n/validate-i18n.py", f"skills/{name}", cwd=checkout)
    run("uv", "run", "--quiet", "scripts/i18n/translate.py", "--check", f"skills/{name}", cwd=checkout)
    if entry.get('children'):
        run("uv", "run", "--quiet", "scripts/gen-collection-children.py", "--check", name, cwd=checkout)


def publish_batch(repository, actor, branch, ready):
    """Fall back to single-item handling only before any remote write."""
    with tempfile.TemporaryDirectory(prefix='market-group-') as tmp:
        checkout = Path(tmp) / 'checkout'
        run('git', 'worktree', 'add', '--detach', str(checkout), 'HEAD')
        try:
            paths, pins = [], []
            for name, (result, proposed, audit) in ready.items():
                pins.append(f"| {name} | {result['ref']} | {result['head']} |")
                extra_files = _proposal_extra_files(audit)
                for file, value in zip(('entry.json', 'catalog-metadata.v1.json', 'upstream-audit.v1.json'),
                                       (*proposed, audit)):
                    path = f'skills/{name}/{file}'
                    (checkout / path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
                    paths.append(path)
                for path, text in extra_files.items():
                    destination = checkout / path
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    destination.write_text(text)
                    paths.append(path)
            try:
                run('uv', 'run', '--quiet', 'scripts/catalog/validate_catalog_metadata.py', '--require-complete', cwd=checkout)
                for name, (_, proposed, _) in ready.items():
                    validate_skill(checkout, name, proposed[0])
            except subprocess.CalledProcessError:
                return False
            title = 'chore(market): 更新同源技能 ' + ', '.join(sorted(ready))
            body = Path(tmp) / 'body.md'
            body.write_text('## 改了什么 / What Changed\n\n合并同源技能快照更新。 / Group related Git pins.\n\n'
                            '## 修改前 / Before\n\n各技能固定在下表的旧提交。 / Each skill used the previous pin below.\n\n'
                            '## 修改后 / After\n\n| 技能 / Skill | 旧 / Before | 新 / After |\n|---|---|---|\n'
                            + '\n'.join(pins) + '\n\n## 影响了什么 / Impact\n\n仅更新以下文件。 / Changed files only\n\n'
                            + '\n'.join('- ' + path for path in paths) +
                            '\n\n## 怎么验证 / Verification\n\n逐项静态审核、目录及翻译检查通过。未安装或运行上游代码。'
                            ' / Per-skill audits, catalog and translation checks passed. No installation or runtime tests.\n')
            run('git', 'add', '--', *paths, cwd=checkout)
            run('git', '-c', f'user.name={actor}', '-c', f'user.email={EMAIL}', 'commit', '-m', title, cwd=checkout)
            push_new_branch(branch, checkout)
            run('gh', 'pr', 'create', '--repo', repository, '--base', 'main', '--head', branch,
                '--title', title, '--body-file', str(body), cwd=checkout)
            return True
        finally:
            run('git', 'worktree', 'remove', '--force', str(checkout))


def propose_collection_drafts(results, rows, id_filter, open_heads, repository, actor, publish, budget):
    """Share the ordinary proposer's reviewer, ordering, draft budget and failure handling."""
    from sync_collection_drift import is_drift, prepare_draft, read_collection

    for result in results:
        if budget <= 0:
            break
        name = result.get("id")
        if (not is_drift(result) or name not in rows or (id_filter is not None and name not in id_filter)
                or rows[name]["status"] != "manual-review-required"):
            continue
        branch = f"collection-sync/{name}-{result['head'][:12]}"
        phase = "snapshot"
        try:
            if not read_collection(ROOT / "skills" / name, result):
                continue
            if publish:
                phase = "existing-pr"
                if any(name in members(head) or (
                    head.startswith(("updates/", "collection-sync/")) and single_id(head) == name
                ) for head in open_heads):
                    rows[name].update(status="already-open", reason="已有更新草稿或 PR，保留原提交")
                    continue
                if prior_pr(repository, branch) or prior_pr(repository, f"updates/{name}-{result['head'][:12]}"):
                    rows[name].update(status="already-proposed", reason="同一快照已有 PR 记录")
                    continue
                if remote_branch_tip(branch, ROOT) is not None:
                    raise ValueError("existing branch without matching PR")
            phase = "generate-and-validate"
            with tempfile.TemporaryDirectory(prefix="market-collection-") as tmp:
                checkout = Path(tmp) / "checkout"
                run("git", "worktree", "add", "--detach", str(checkout), "HEAD")
                try:
                    paths, body = prepare_draft(checkout, result)
                    if publish:
                        phase = "base-check"
                        if (os.environ.get("GITHUB_REF") != "refs/heads/main"
                                or run("git", "rev-parse", "HEAD", cwd=checkout) != remote_branch_tip("main", ROOT)):
                            raise ValueError("publish requires current trusted main")
                        phase = "commit"
                        title = f"chore(market): 同步 {name} 上游合集子技能清单（草稿）"
                        body_path = Path(tmp) / "body.md"
                        body_path.write_text(body, encoding="utf-8")
                        run("git", "add", "--", *paths, cwd=checkout)
                        run("git", "-c", f"user.name={actor}", "-c", f"user.email={EMAIL}",
                            "commit", "-m", title, cwd=checkout)
                        phase = "push"
                        push_new_branch(branch, checkout)
                        phase = "create-pr"
                        run("gh", "pr", "create", "--repo", repository, "--base", "main", "--head", branch,
                            "--draft", "--title", title, "--body-file", str(body_path), cwd=checkout)
                        open_heads.add(branch)
                    budget -= 1
                    outcome = "已创建草稿" if publish else "只读预演，未创建草稿"
                    rows[name].update(reason=f"upstream-path-change · {outcome} · {branch} · 保留旧审核，须人工复核")
                    print(name, rows[name]["reason"])
                finally:
                    run("git", "worktree", "remove", "--force", str(checkout))
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as error:
            # Never forward arbitrary upstream filenames or subprocess output into the public report.
            status = "publish-failed" if publish else "not-checked"
            rows[name].update(status=status, reason=f"合集草稿处理失败 / {phase} ({type(error).__name__})")
            print(name, rows[name]["reason"])
            return False
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    parser.add_argument("--publish", action="store_true", help="显式创建 PR；默认只做来源核验并输出结果")
    parser.add_argument("--limit", type=int, default=0, help="本轮最多新开正式 PR 数；0 表示不限")
    parser.add_argument("--draft-limit", type=int, default=-1, help="本轮最多新开草稿 PR 数；0 表示不限，-1 表示与 --limit 一致")
    parser.add_argument("--sync-collections", action="store_true", help="剩余草稿额度内最多生成五个合集路径迁移草稿")
    parser.add_argument("--only-ready", action="store_true", help="仅发布静态核验通过的正式 PR，不新开阻断草稿 PR")
    parser.add_argument("--ids", default="", help="可选：逗号分隔的技能 ID 筛选列表（留空表示全部）")
    parser.add_argument("--order", choices=("oldest-updated", "alphabetical"), default="oldest-updated",
                        help="候选排序策略：oldest-updated（默认，最久未更新优先）或 alphabetical")
    parser.add_argument("--coverage-file", type=Path, help="输出所有 Skill 的更新覆盖与阻碍")
    args = parser.parse_args()
    repository = os.environ.get("GITHUB_REPOSITORY", "desirecore/market")
    actor = os.environ.get("MARKET_MAINTAINER_LOGIN", "mashagua")
    if args.publish and (repository != "desirecore/market" or actor != "mashagua"):
        parser.error("发布仅限官方仓库，且必须有触发用户身份")
    if args.limit < 0:
        parser.error("limit 不能为负数")
    if args.draft_limit < -1:
        parser.error("draft-limit 不能小于 -1")
    try:
        id_filter = _parse_id_filter(args.ids)
    except ValueError as error:
        parser.error(str(error))
    if args.publish:
        check_identity()
    results = order_results(json.loads(args.results.read_text()), ROOT, args.order)
    rows = coverage(results, ROOT)
    by_id = {row["id"]: row for row in rows}
    publish_incomplete = False
    ready_cap: int | None = None if args.limit == 0 else args.limit
    separate_draft_quota = args.draft_limit >= 0
    if args.only_ready:
        draft_cap: int | None = 0
    elif args.draft_limit == 0:
        draft_cap = None
    elif args.draft_limit > 0:
        draft_cap = args.draft_limit
    else:
        draft_cap = ready_cap
    try:
        open_prs = []
        if args.publish:
            open_prs = json.loads(run("gh", "pr", "list", "--repo", repository, "--state", "open", "--limit", "1000", "--json", "number,headRefOid,isDraft,isCrossRepository,headRefName"))
            open_prs = [pr for pr in open_prs if not pr.get("isCrossRepository")]
        open_heads = {pr['headRefName'] for pr in open_prs}
        grouped = {name: head for head in open_heads for name in members(head)}
        singles = {single_id(head) for head in open_heads if head.startswith('updates/')}
        closed = set()
        if args.publish and any(row['status'] == 'queued' for row in rows):
            history = json.loads(run("gh", "pr", "list", "--repo", repository, "--state", "closed",
                                     "--limit", "1000", "--json", "isCrossRepository,headRefName"))
            closed = {(pr['headRefName'][-12:], name) for pr in history
                      if not pr.get('isCrossRepository') for name in members(pr['headRefName'])}
        suppressed = {r['id'] for r in results if r.get('kind') == 'skill'
                      and ((r.get('head') or '')[:12], r['id']) in closed}
        batches = batch_index(results, by_id, id_filter, singles | set(grouped) | suppressed)
        prepared, handled = {}, set()
        ready_count = 0
        draft_count = 0
        existing_rechecks = 0
        recheck_budget: int | None = None if ready_cap is None else max(ready_cap * 4, 25)
        for result in results:
            item_id = result.get("id", "")
            if result.get("kind") != "skill" or not SLUG.fullmatch(item_id):
                continue
            if id_filter is not None and item_id not in id_filter:
                if item_id in by_id and by_id[item_id]["status"] == "queued":
                    by_id[item_id].update(status="not-checked", reason="未在本次 --ids 筛选范围内 / Excluded by --ids filter")
                continue
            if item_id in handled:
                continue
            folder = ROOT / "skills" / item_id
            entry_path, metadata_path = folder / "entry.json", folder / "catalog-metadata.v1.json"
            if not entry_path.is_file() or not metadata_path.is_file():
                if item_id in by_id:
                    by_id[item_id].update(status="manual-review-required", reason="缺少来源或 sidecar 契约")
                continue
            if (folder / "upstream-health-hold.json").exists():
                continue
            sidecar_data = json.loads(metadata_path.read_text())
            non_installable = _non_installable_availability(sidecar_data)
            special_review_path = folder / "special-review.v1.json"
            deferred_media_listing = False
            if non_installable == "listing-only" and special_review_path.is_file():
                try:
                    sr_data = json.loads(special_review_path.read_text())
                    comp_data = (sidecar_data.get("governance") or {}).get("compliance") or {}
                    deferred_media_listing = (
                        isinstance(sr_data, dict)
                        and sr_data.get("allowDeferredStaticMediaAudit") is True
                        and bool(comp_data.get("reviewedRef"))
                    )
                except (OSError, ValueError):
                    deferred_media_listing = False
            if non_installable is not None and not deferred_media_listing:
                if item_id in by_id:
                    by_id[item_id].update(
                        status="governance-blocked",
                        reason=f"条目当前为 {non_installable}（非 installable），不自动创建草稿 PR；需人工准入后再纳入自动更新",
                    )
                continue
            proposed = candidate(json.loads(entry_path.read_text()), sidecar_data, result)
            if proposed is None:
                if item_id in by_id and by_id[item_id]['status'] == 'queued':
                    by_id[item_id].update(status="manual-review-required", reason="来源或 provenance 与检查快照不一致")
                continue
            branch = f"updates/{item_id}-{result['head'][:12]}"
            # 保留审核者已编辑的候选；已关闭候选也不在下一轮重新创建。
            if item_id in grouped:
                by_id[item_id].update(status="already-open", reason="已有同源 PR，保留原提交 / " + grouped[item_id])
                continue
            if item_id in suppressed and item_id not in singles:
                by_id[item_id].update(status="already-proposed", reason="同一快照已有合并提案 / Already proposed in a group")
                continue
            if item_id in singles:
                if recheck_budget is None or existing_rechecks < recheck_budget:
                    existing_rechecks += 1
                    pr = next(pr for pr in open_prs if pr['headRefName'].startswith("updates/") and single_id(pr['headRefName']) == item_id)
                    base_entry = json.loads(entry_path.read_text())
                    view_error = None
                    try:
                        view = read_existing_candidate(repository, item_id, pr)
                    except (OSError, ValueError, subprocess.SubprocessError) as error:
                        view = None
                        view_error = str(error)
                    rotated = False
                    promoted, promote_note = False, ""
                    if args.publish and pr.get("isDraft") and not view_error:
                        trusted_proposed, trusted_audit, _ = prepare_proposal(base_entry, sidecar_data, result)
                        if trusted_audit and trusted_proposed:
                            if pr.get("headRefName") == branch:
                                try:
                                    promoted, promote_note = promote_verified_draft_pr(
                                        repository, actor, item_id, pr, branch,
                                        entry_path, metadata_path, trusted_proposed, trusted_audit, result,
                                    )
                                except (OSError, ValueError, subprocess.SubprocessError) as error:
                                    promote_note = f"自动转 Ready 失败，保留原草稿 / Auto-promote failed, kept as draft: {error}"
                            elif not (ready_cap is not None and ready_count >= ready_cap):
                                try:
                                    rotated, promote_note = rotate_stale_automated_draft_pr(
                                        repository, item_id, pr, result["head"],
                                    )
                                except (OSError, ValueError, subprocess.SubprocessError) as error:
                                    promote_note = f"轮换过期草稿失败，保留原草稿 / Stale draft rotation failed: {error}"
                                if rotated:
                                    prepared[item_id] = (trusted_proposed, trusted_audit, None)
                    if rotated:
                        singles.discard(item_id)
                        open_heads.discard(pr["headRefName"])
                    elif promoted:
                        by_id[item_id].update(
                            status="audit-passed",
                            reason=promote_note,
                            oldRef=result["ref"],
                            newRef=result["head"],
                            findings=[],
                        )
                        continue
                    else:
                        fresh_proposed, fresh_audit, fresh_reason = prepare_proposal(
                            base_entry, sidecar_data, result, candidate_view=view,
                        )
                        default_ok_reason = promote_note or (
                            "已有 PR 对应main来源本轮重新静态核验通过；候选证据另列，不修改PR / "
                            "Trusted-main source re-audited; candidate evidence is separate; PR untouched"
                        )
                        combined_reason = (
                            (f"{promote_note}；" if promote_note else "")
                            + "对可信main旧登记重放；当前PR证据另列 / Trusted-main baseline replay; current candidate evidence is separate: "
                            + fresh_reason
                        ) if fresh_reason else default_ok_reason
                        effective_ok = bool(fresh_audit) and not promote_note
                        by_id[item_id].update(
                            status="audit-passed" if effective_ok else "manual-review-required",
                            reason=combined_reason,
                            oldRef=result["ref"],
                            newRef=result["head"],
                            findings=getattr(fresh_reason, "findings", []),
                        )
                        if view_error:
                            by_id[item_id]['findings'].append(dict(id=item_id,path='PR#'+str(pr.get('number')),oldRef=result['ref'],newRef=result['head'],gate='candidate-evidence-read',state='not_checked',origin='unknown',reason='当前 PR 元数据或检查未读取完成 / Candidate metadata/check read incomplete: '+view_error,repair='恢复标准 GitHub 读取后重试；main 重放不代表当前 PR 检查通过。 / Retry standard GitHub reads; main replay is not a candidate validation pass.'))
                            by_id[item_id].update(status='manual-review-required')
                        continue
                else:
                    by_id[item_id].update(status="not-checked", reason="已有 PR，本轮复核预算未覆盖；未修改 / Existing PR exceeds re-audit budget; untouched")
                    continue
            if not separate_draft_quota and ready_cap is not None and (ready_count + draft_count) >= ready_cap:
                continue
            ready_full = ready_cap is not None and ready_count >= ready_cap
            draft_full = draft_cap is not None and draft_count >= draft_cap
            if ready_full and draft_full:
                continue
            if item_id in batches and not ready_full:
                batch = batches[item_id]
                try:
                    ready = prepare_batch(batch, repository, args.publish, prepared)
                    combined = group_branch(ready, result['head'])
                    if members(combined):
                        if args.publish and prior_pr(repository, combined):
                            for name in ready:
                                by_id[name].update(status='already-proposed', reason='同一组快照已有 PR / Already proposed')
                            handled.update(ready)
                        elif args.publish and remote_branch_tip(combined, ROOT) is not None:
                            raise ValueError('Existing grouped branch without a matching PR')
                        elif not args.publish or publish_batch(repository, actor, combined, ready):
                            for name in ready:
                                by_id[name].update(status='audit-passed', reason='逐项核验通过 / Group: ' + combined)
                            handled.update(ready)
                            ready_count += 1
                except (ValueError, OSError, subprocess.SubprocessError) as error:
                    publish_incomplete = True
                    stage = ' '.join(error.cmd[:2]) if isinstance(error, subprocess.CalledProcessError) else type(error).__name__
                    for member in batch:
                        handled.add(member['id'])
                        by_id[member['id']].update(status='publish-failed', reason=f'同源提案未确认 / Group publication unconfirmed ({stage})')
                if item_id in handled:
                    continue
                ready_full = ready_cap is not None and ready_count >= ready_cap
                if ready_full and (draft_full or not separate_draft_quota):
                    continue
            if args.publish and prior_pr(repository, branch):
                by_id[item_id].update(status="already-proposed", reason="同一快照已有 PR 记录，不重复提交")
                continue
            proposed, audit, reason = prepared.get(item_id) or prepare_proposal(json.loads(entry_path.read_text()), sidecar_data, result)
            if proposed is None:
                by_id[item_id].update(status="manual-review-required", reason=reason)
                continue
            by_id[item_id].update(status="audit-passed" if audit else "manual-review-required", reason=reason or "来源、许可与结构化元数据核验通过；不代表运行或安全认证", oldRef=result["ref"], newRef=result["head"], findings=getattr(reason, "findings", []))
            print(f"{item_id}: {by_id[item_id]['status']}: {by_id[item_id]['reason']}")
            if audit:
                if ready_full:
                    continue
                if not args.publish:
                    ready_count += 1
                    continue
            else:
                if args.only_ready:
                    by_id[item_id]["reason"] = f"{by_id[item_id]['reason']}（已按 --only-ready 跳过创建草稿 PR / skipped draft PR creation）"
                    continue
                if draft_full:
                    continue
                if not args.publish:
                    draft_count += 1
                    continue
            if args.publish:
                try:
                    remote_head = remote_branch_tip(branch, ROOT)
                except (OSError, ValueError, subprocess.SubprocessError):
                    by_id[item_id].update(
                        status="publish-failed",
                        reason="远端分支状态未知，未写入 / Remote ref lookup failed; no write attempted",
                    )
                    publish_incomplete = True
                    continue
                if remote_head is not None:
                    by_id[item_id].update(
                        status="publish-failed",
                        reason=f"既有分支 {branch} @ {remote_head} 无匹配 PR；保留现状待核对 / "
                               f"Existing branch {branch} @ {remote_head} has no matching PR; preserved for reconciliation",
                    )
                    publish_incomplete = True
                    continue
            with tempfile.TemporaryDirectory(prefix="market-update-") as tmp:
                checkout = Path(tmp) / "checkout"
                run("git", "worktree", "add", "--detach", str(checkout), "HEAD")
                phase = "local-prepare"
                try:
                    run("git", "switch", "-c", branch, cwd=checkout)
                    for path, data in zip((entry_path, metadata_path), proposed):
                        (checkout / path.relative_to(ROOT)).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
                    paths = [f"skills/{item_id}/entry.json", f"skills/{item_id}/catalog-metadata.v1.json"]
                    extra_files = _proposal_extra_files(audit) if audit else {}
                    extra_baselines = {
                        rel: ((checkout / rel).read_bytes() if (checkout / rel).exists() else None)
                        for rel in extra_files
                    }
                    if audit:
                        audit_path = f"skills/{item_id}/upstream-audit.v1.json"
                        baseline_audit = (checkout / audit_path).read_bytes() if (checkout / audit_path).exists() else None
                        (checkout / audit_path).write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n")
                        for rel, text in extra_files.items():
                            destination = checkout / rel
                            destination.parent.mkdir(parents=True, exist_ok=True)
                            destination.write_text(text)
                            paths.append(rel)
                        try:
                            # 只运行受审仓库自己的元数据校验，不运行上游代码。
                            run("uv", "run", "--quiet", "scripts/catalog/validate_catalog_metadata.py", "--require-complete", cwd=checkout)
                            validate_skill(checkout, item_id, proposed[0])
                        except subprocess.CalledProcessError as error:
                            print(error.stdout or error.stderr or '目录校验失败')
                            audit, reason = None, '目录或本地化元数据校验未通过；保持草稿，不能发布。 / Catalog/localization validation failed: ' + str(error.cmd) + '\n' + str(error.stdout or error.stderr or '')[-6000:]
                            by_id[item_id].update(status="manual-review-required", reason=reason)
                            fallback = candidate(json.loads(entry_path.read_text()), json.loads(metadata_path.read_text()), result)
                            for path, data in zip((entry_path, metadata_path), fallback):
                                (checkout / path.relative_to(ROOT)).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
                            for rel, content in extra_baselines.items():
                                target = checkout / rel
                                if content is None:
                                    if target.exists():
                                        target.unlink()
                                else:
                                    target.write_bytes(content)
                                if rel in paths:
                                    paths.remove(rel)
                            # Preserve an actual old receipt; failures are separate evidence,
                            # never a replacement or a forged successful new receipt.
                            if baseline_audit is None:
                                (checkout / audit_path).unlink()
                            else:
                                (checkout / audit_path).write_bytes(baseline_audit)
                            blocked_path = f"docs/update-reviews/{item_id}-{result['head'][:12]}.json"
                            (checkout / blocked_path).parent.mkdir(parents=True, exist_ok=True)
                            (checkout / blocked_path).write_text(json.dumps({'schemaVersion': 1, 'status': 'blocked', 'oldRef': result['ref'], 'newRef': result['head'], 'reason': reason}, ensure_ascii=False, indent=2) + "\n")
                            paths.append(blocked_path)
                        if (checkout / audit_path).is_file():
                            paths.append(audit_path)

                    if not audit and (args.only_ready or (draft_cap is not None and draft_count >= draft_cap)):
                        continue
                    run("git", "add", "--", *paths, cwd=checkout)
                    run("git", "-c", f"user.name={actor}", "-c", f"user.email={EMAIL}",
                        "commit", "-m", f"chore(market): 提议更新 {item_id} 上游快照", cwd=checkout)
                    phase = "push"
                    push_new_branch(branch, checkout)
                    phase = "prepare-pr"
                    body = Path(tmp) / "body.md"
                    body.write_text(
                        _format_pr_body(item_id, result["ref"], result["head"], paths, audit, str(reason or "")),
                        encoding="utf-8",
                    )
                    command = ["gh", "pr", "create", "--repo", repository, "--base", "main", "--head", branch,
                               "--title", f"chore(market): 更新 {item_id} 上游快照", "--body-file", str(body)]
                    if not audit:
                        command.append("--draft")
                    phase = "create-pr"
                    run(*command, cwd=checkout)
                    open_heads.add(branch)
                    if audit:
                        ready_count += 1
                    else:
                        draft_count += 1

                except subprocess.CalledProcessError:
                    by_id[item_id].update(
                        status="publish-failed",
                        reason=f"发布阶段 {phase} 失败，未确认 PR / Publication failed at {phase}; PR not confirmed",
                    )
                    if phase not in ("push", "create-pr"):
                        raise
                    publish_incomplete = True
                finally:
                    run("git", "worktree", "remove", "--force", str(checkout))
        if args.sync_collections and not args.only_ready and not publish_incomplete:
            remaining = 5 if draft_cap is None else min(5, draft_cap - draft_count)
            if not separate_draft_quota and ready_cap is not None:
                remaining = min(remaining, ready_cap - ready_count - draft_count)
            publish_incomplete = not propose_collection_drafts(
                results, by_id, id_filter, open_heads, repository, actor, args.publish, remaining,
            )
    finally:
        write_coverage(rows, args.coverage_file)
    if publish_incomplete:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
