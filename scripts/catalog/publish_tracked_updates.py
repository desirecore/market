#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6.0"]
# ///
"""Discover configured ZIP/Web/local updates; default is read-only planning."""
import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path
from local_watches import watch_local_sources
from tracked_updates import (AuditBlocked, CONFIG, LOGIN, EMAIL, check_publisher_identity as check_identity, discover_target,
                             digest, encoded, gh, load_config, plan)

ROOT = Path(__file__).resolve().parents[2]


class Publication(str):
    def __new__(cls, url, reason=None, *, created=True):
        obj = super().__new__(cls, url)
        obj.blocked_reason = reason
        obj.created = created
        return obj


MAX_VALIDATOR_DIAGNOSTIC = 6000
VALIDATOR_TOTALS = re.compile(r"^\d+ error\(s\), \d+ warning\(s\)\.")


def validator_diagnostic(output: bytes) -> str:
    """Keep flagged errors before the warning tail in blocked review evidence."""
    decoded = output.decode('utf-8', errors='replace')
    lines = [line.strip() for line in decoded.splitlines() if line.strip()]
    errors = [line for line in lines if line.startswith(('[ERROR]', 'ERROR:', '::error::'))]
    totals = next((line for line in reversed(lines) if VALIDATOR_TOTALS.match(line)), '')
    if not errors:
        # For subprocess failures without structured output, retain the original
        # diagnostic tail (e.g. a traceback), not a claim of validator success.
        return decoded[-MAX_VALIDATOR_DIAGNOSTIC:]
    suffix = '\n' + totals[:500] if totals else ''
    detail = '\n'.join(errors)
    remaining = MAX_VALIDATOR_DIAGNOSTIC - len(suffix)
    if len(detail) > remaining:
        marker = '\n[additional validator error text omitted]'
        detail = detail[:remaining - len(marker)] + marker
    return detail + suffix


def publish(root, item_id, target, changes, reason=None, *, allow_draft):
    branch = f'tracked-updates/{item_id}-{digest(encoded(target))[:12]}'
    open_heads = json.loads(gh('pr', 'list', '--repo', 'desirecore/market', '--state', 'open', '--limit', '1000', '--json', 'headRefName'))
    if any(p['headRefName'].startswith(f'tracked-updates/{item_id}-') for p in open_heads):
        return 'already-open'
    if json.loads(gh('pr', 'list', '--repo', 'desirecore/market', '--state', 'all', '--head', branch, '--json', 'number')):
        return 'already-proposed'
    check_identity()
    with tempfile.TemporaryDirectory(prefix='market-tracked-proposal-') as tmp:
        checkout = Path(tmp) / 'worktree'
        subprocess.run(['git', 'worktree', 'add', '--detach', str(checkout), 'HEAD'], cwd=root, check=True, capture_output=True)
        try:
            original = {relative: (checkout/relative).read_bytes() if (checkout/relative).exists() else None for relative in changes}
            for relative, data in changes.items():
                p = checkout / relative
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(data)
            if reason is None:
                commands = [
                    ['uv','run','scripts/catalog/validate_catalog_metadata.py','--require-complete'],
                    ['uv','run','scripts/i18n/validate-i18n.py',f'skills/{item_id}'],
                    ['uv','run','scripts/i18n/translate.py','--check',f'skills/{item_id}'],
                ]
                for cmd in commands:
                    result = subprocess.run(cmd, cwd=checkout, capture_output=True)
                    if result.returncode:
                        # Restore only our own disposable files; never publish a failed admission.
                        for relative, baseline in original.items():
                            p = checkout / relative
                            if baseline is None:
                                p.unlink(missing_ok=True)
                            else:
                                p.write_bytes(baseline)
                        reason = '目录/本地化失败，保留旧准入；失败后其余校验未完成。 / Repository/i18n validation failed; old admission retained and later validators did not complete. Command: ' + ' '.join(cmd) + '\n' + validator_diagnostic(result.stdout + b'\n' + result.stderr)
                        if not allow_draft:
                            return Publication('draft-suppressed', reason, created=False)
                        path = f'docs/update-reviews/{item_id}.json'
                        changes = {path: encoded({'schemaVersion':1,'status':'blocked','id':item_id,'candidate':target,'reason':reason})}
                        p = checkout / path
                        p.parent.mkdir(parents=True, exist_ok=True)
                        p.write_bytes(changes[path])
                        break
            subprocess.run(['git','add','--',*changes], cwd=checkout, check=True)
            subprocess.run(['git','-c',f'user.name={LOGIN}','-c',f'user.email={EMAIL}',
                            'commit','-m',f'chore(market): review tracked {item_id} update'], cwd=checkout, check=True, capture_output=True)
            subprocess.run(['git','push','origin',f'HEAD:refs/heads/{branch}'], cwd=checkout, check=True, capture_output=True)
            body = Path(tmp) / 'body.md'
            target_desc = target.get('ref') or target.get('sha256') or json.dumps(target, ensure_ascii=False)
            changed_list = '、'.join(f'`{p}`' for p in sorted(changes))
            if reason:
                body.write_text(
                    f'## 改了什么 / What Changed\n'
                    f'配置来源 `{item_id}` 跟踪更新检查受阻，保留旧准入并记录草稿审查证据（涉及文件：{changed_list}）。\n\n'
                    f'## 修改前 / Before\n- 保持当前 `main` 已准入版本与审核回执不变。\n\n'
                    f'## 修改后 / After\n- 候选目标：`{target_desc}`（自动校验未通过，未替换已准入载荷，保持草稿）。\n\n'
                    f'## 影响了什么 / Impact\n'
                    f'- **影响范围**：仅写入草稿审查记录（{changed_list}），不影响线上已安装技能。\n'
                    f'- **未改变项 / 边界**：Market wrappers and patches are preserved; old admission retained.\n\n'
                    f'## 怎么验证 / Verification\nBlocked: {reason}\n',
                    encoding='utf-8',
                )
            else:
                body.write_text(
                    f'## 改了什么 / What Changed\n'
                    f'更新配置跟踪来源 `{item_id}` 至候选快照 `{target_desc}`（涉及文件：{changed_list}）。\n\n'
                    f'## 修改前 / Before\n- 当前 `main` 登记的旧跟踪快照。\n\n'
                    f'## 修改后 / After\n- 新跟踪快照：`{target_desc}`（保留市场封装与补丁）。\n\n'
                    f'## 影响了什么 / Impact\n'
                    f'- **影响范围**：`skills/{item_id}` 及 `config/verified-updates.v1.json`。\n'
                    f'- **未改变项 / 边界**：Market wrappers and patches are preserved. Content-changing updates require an exact-head human maintainer no-expansion review; identical installed payloads need no additional behavioral clearance. The separate trusted gate always reaudits bytes and checks.\n\n'
                    f'## 怎么验证 / Verification\n'
                    f'- Pinned old/new payloads passed the existing license, prerequisite and metadata delta audit.\n'
                    f'- 本地目录、i18n 与翻译新鲜度校验通过（`validate_catalog_metadata.py --require-complete`、`validate-i18n.py`、`translate.py --check`）。\n'
                    f'- 未执行项：This is not runtime/security certification.\n',
                    encoding='utf-8',
                )
            args = ['pr','create','--repo','desirecore/market','--base','main','--head',branch,
                    '--title',f'chore(market): review {item_id} tracked upstream','--body-file',str(body)]
            if reason:
                args += ['--draft']
            return Publication(gh(*args), reason)
        finally:
            # Remove only the disposable worktree created above, never a user's checkout.
            subprocess.run(['git','worktree','remove','--force',str(checkout)], cwd=root, check=True)


def _parse_id_filter(raw: str | None) -> set[str] | None:
    if not raw or not raw.strip():
        return None
    ids = set()
    for token in raw.split(','):
        item = token.strip()
        if not item:
            continue
        if not re.fullmatch(r'[a-z0-9][a-z0-9-]*', item):
            raise ValueError(f'invalid skill id: {item}')
        ids.add(item)
    return ids or None


def _catalog_updated_sort_key(root: Path, item_id: str) -> tuple[str, str]:
    metadata_path = root / 'skills' / item_id / 'catalog-metadata.v1.json'
    timestamp = ''
    if metadata_path.is_file():
        try:
            data = json.loads(metadata_path.read_text())
            timestamps = data.get('timestamps') or {}
            for field in ('catalogUpdatedAt', 'reviewedAt'):
                entry = timestamps.get(field)
                if isinstance(entry, dict) and isinstance(entry.get('value'), str) and entry['value']:
                    timestamp = entry['value']
                    break
        except (OSError, ValueError):
            pass
    return (timestamp, item_id)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--publish', action='store_true')
    parser.add_argument('--limit', type=int, default=0, help='Max ready PRs per run; 0 = unlimited')
    parser.add_argument('--draft-limit', type=int, default=-1, help='Max new blocked Draft PRs per run; 0 = unlimited, -1 = same as --limit')
    parser.add_argument('--only-ready', action='store_true', help='Skip creating blocked Draft PRs while still recording full report')
    parser.add_argument('--ids', default='', help='Optional comma-separated skill IDs to process')
    parser.add_argument('--order', choices=('oldest-updated', 'alphabetical'), default='oldest-updated')
    parser.add_argument('--report-file', type=Path, help='Exact outcomes, including blocked and not-checked entries')
    args=parser.parse_args()
    if args.limit < 0:
        parser.error('--limit must be >= 0')
    if args.draft_limit < -1:
        parser.error('--draft-limit must be >= -1')
    try:
        id_filter = _parse_id_filter(args.ids)
    except ValueError as error:
        parser.error(str(error))
    if args.publish:
        check_identity()
    cfg=load_config(ROOT)
    ready_cap = None if args.limit == 0 else args.limit
    separate_draft_quota = args.draft_limit >= 0
    if args.only_ready:
        draft_cap = 0
    elif args.draft_limit == 0:
        draft_cap = None
    elif args.draft_limit > 0:
        draft_cap = args.draft_limit
    else:
        draft_cap = ready_cap
    ready_count=0
    draft_count=0
    rows=watch_local_sources(ROOT, cfg, id_filter)
    tracking_items = list(cfg['tracking'].items())
    if args.order == 'oldest-updated':
        tracking_items.sort(key=lambda kv: _catalog_updated_sort_key(ROOT, kv[0]))
    try:
        for item_id, track in tracking_items:
            row={'id':item_id,'status':'not-checked','reason':'预算未覆盖，未检查 / Not checked within budget','oldRef':track.get('ref','未读取 / not read'),'newRef':'未读取 / not read'}
            rows.append(row)
            if id_filter is not None and item_id not in id_filter:
                row.update(status='not-checked', reason='未在本次 --ids 筛选范围内 / Excluded by --ids filter')
                continue
            if not separate_draft_quota and ready_cap is not None and (ready_count + draft_count) >= ready_cap:
                continue
            ready_full = ready_cap is not None and ready_count >= ready_cap
            draft_full = draft_cap is not None and draft_count >= draft_cap
            if ready_full and draft_full:
                continue
            target=None
            publication_attempted=False
            try:
                if (ROOT/'skills'/item_id/'upstream-health-hold.json').exists():
                    row.update(status='held',reason='保留已审核暂缓决定 / Reviewed hold retained')
                    print(item_id, 'held; not advancing')
                    continue
                target=discover_target(ROOT,item_id,track)
                row['newRef']=target.get('ref') or target.get('sha256') or '尚未取得不可变 pin / immutable pin not obtained'
                metadata=json.loads((ROOT/'skills'/item_id/'catalog-metadata.v1.json').read_text())
                origin=metadata.get('provenance',{}).get('content',{})
                row['oldRef']=origin.get('ref') or origin.get('sha256') or row['oldRef']
                if track['adapter']=='local-git' and target['ref']==track['ref']:
                    row.update(status='current',reason='已配置来源无待处理更新 / Configured source is current')
                    print(item_id,'current')
                    continue
                result=plan(ROOT,item_id,cfg,target)
                if result is None:
                    row.update(status='current',reason='已配置来源无待处理更新 / Configured source is current')
                    print(item_id,'current')
                    continue
                changes,report=result
                row.update(status='audit-passed',reason='静态核验通过，不代表运行或安全认证 / Static verification passed, not runtime/security acceptance',newRef=report['source']['ref'])
                print(item_id,'audited',report['source']['ref'])
                if ready_full:
                    continue
                if args.publish:
                    publication_attempted=True
                    publication=publish(ROOT,item_id,target,changes,allow_draft=not draft_full)
                    if getattr(publication,'blocked_reason',None):
                        row.update(status='manual-review-required',reason=publication.blocked_reason)
                        if publication.created:
                            draft_count+=1
                    elif publication not in ('already-open', 'already-proposed'):
                        ready_count+=1
                    print(publication)
                else:
                    ready_count+=1
            except (AuditBlocked, ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
                reason=str(exc) if isinstance(exc,AuditBlocked) else 'discovery/fetch/validation failed: '+type(exc).__name__
                row.update(status='manual-review-required',reason='人工待审，保留旧准入 / Manual review; old admission retained: '+reason,findings=getattr(exc,'findings',[]))
                print(item_id,'BLOCKED:',reason)
                if args.publish and target is not None and not publication_attempted:
                    if args.only_ready or (draft_cap is not None and draft_count >= draft_cap):
                        continue
                    path=f'docs/update-reviews/{item_id}.json'
                    changes={path:encoded({'schemaVersion':1,'status':'blocked','id':item_id,'candidate':target,'reason':reason})}
                    publication=publish(ROOT,item_id,target,changes,reason,allow_draft=True)
                    if publication not in ('already-open', 'already-proposed'):
                        draft_count+=1
                    print(publication)
                elif not args.publish and not args.only_ready:
                    draft_count+=1
    finally:
        if args.report_file:
            args.report_file.write_text(json.dumps(rows,ensure_ascii=False,indent=2)+"\n")


if __name__=='__main__':
    main()
