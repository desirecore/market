"""Observe upstream trees without replacing local adaptations or issuing receipts."""
import json
import re
import subprocess
import tempfile
from pathlib import Path

from audit_skill_update import AuditBlocked, git


def snapshots(repo, group, base):
    url, branch = group['repoUrl'], group['branch']
    if not (re.fullmatch(r'https://github\.com/[\w.-]+/[\w.-]+\.git', url)
            and re.fullmatch(r'[a-zA-Z0-9][\w./-]*', branch)
            and re.fullmatch('[0-9a-f]{40}', base)):
        raise AuditBlocked('Invalid watch source')
    git(repo, 'init', '--quiet')
    git(repo, '-c', 'credential.helper=', 'fetch', '--quiet', '--no-tags', '--depth=1',
        '--filter=blob:none', url, 'refs/heads/' + branch + ':refs/remotes/watch/latest', base)
    return git(repo, 'rev-parse', 'refs/remotes/watch/latest').decode().strip()


def inventory(repo, ref):
    # Compare modes and Git object IDs. Never materialize upstream files.
    records = git(repo, 'ls-tree', '-rz', '--full-tree', ref).split(b'\0')
    return {path: info for info, path in (record.split(b'\t', 1) for record in records if record)}


def scoped(tree, path):
    prefix = (path + '/' if path else '').encode()
    if not tree.get(prefix + b'SKILL.md', b'').startswith((b'100644 blob ', b'100755 blob ')):
        raise AuditBlocked('Missing regular SKILL.md in upstream snapshot')
    return {p: v for p, v in tree.items() if p.startswith(prefix) or
            (b'/' not in p and p.upper().startswith((b'LICENSE', b'NOTICE', b'THIRD_PARTY', b'COPYING')))}


def watch_local_sources(root, cfg, id_filter=None):
    rows = []
    seen = set(cfg['tracking'])
    for group in cfg.get('localWatches', []):
        pinned = 'pinnedRef' in group
        if pinned == ('observedRef' in group):
            raise AuditBlocked('Choose exactly one baseline type')
        base = group['pinnedRef' if pinned else 'observedRef']
        pending = []
        for name, path in group['paths'].items():
            if name in seen or not re.fullmatch('[a-z0-9]+(-[a-z0-9]+)*', name):
                raise AuditBlocked('Invalid or duplicate local watch')
            seen.add(name)
            if id_filter is not None and name not in id_filter:
                continue
            folder = root / 'skills' / name
            row = dict(id=name, status='not-checked', oldRef=base, newRef='—',
                       baseline='pinned' if pinned else 'observed', reason='本地技能或来源记录不一致 / Check local provenance')
            rows.append(row)
            if (folder / 'upstream-health-hold.json').exists():
                row.update(status='held', reason='已暂缓 / Held')
                continue
            if not (folder / 'SKILL.md').is_file():
                continue
            if pinned:
                try:
                    content = json.loads((folder / 'catalog-metadata.v1.json').read_text())['provenance']['content']
                except (OSError, ValueError, KeyError, TypeError):
                    continue
                if (content.get('kind'), content.get('url'), content.get('ref')) != ('git', group['repoUrl'], base):
                    continue
            pending.append((row, path))
        if not pending:
            continue
        try:
            with tempfile.TemporaryDirectory(prefix='market-watch-') as tmp:
                repo = Path(tmp)
                head = snapshots(repo, group, base)
                before = inventory(repo, base)
                after = before if base == head else inventory(repo, head)
        except (AuditBlocked, OSError, subprocess.TimeoutExpired):
            for row, _ in pending:
                row.update(reason='无法读取上游快照 / Snapshot unavailable')
            continue
        for row, path in pending:
            row['newRef'] = head
            label = '固定版本 / Pinned' if pinned else '观察起点，非安装版本 / Observation baseline only'
            try:
                changed = scoped(before, path) != scoped(after, path)
            except AuditBlocked:
                row.update(status='manual-review-required', reason=label + ' · 请核对上游路径 / Check path')
                continue
            if changed:
                row.update(status='manual-review-required', reason=label + ' · 来源变化，需人工比对本地改动 / Review local adaptations')
            else:
                row.update(status='watch-unchanged', reason=label + ' · 跟踪范围未变 / No scoped changes')
    return rows
