"""Compare the full AAS inventory against Market for manual review. Read-only."""
from __future__ import annotations

import argparse
import base64
from collections import Counter, defaultdict
import json
import re
import subprocess
from pathlib import Path
from urllib.parse import unquote, urlsplit

REPO = 'sickn33/agentic-awesome-skills'
ROOT = Path(__file__).resolve().parents[2]
SLUG = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')
SHA = re.compile(r'[0-9a-f]{40}')


def api(path: str) -> dict:
    raw = subprocess.check_output(
        ['gh', 'api', '--hostname', 'github.com', f'repos/{REPO}/{path}'], timeout=90)
    return json.loads(raw)


def tree(ref: str, recursive: bool = False) -> list[dict]:
    if not SHA.fullmatch(ref):
        raise ValueError('Expected a full Git object ID')
    data = api(f'git/trees/{ref}' + ('?recursive=1' if recursive else ''))
    if data.get('truncated') is not False:
        raise ValueError('Incomplete Git tree. No shortlist generated.')
    return data['tree']


def index_json(node: dict):
    """Read only the two data files at the revision selected by the Git tree."""
    if (node['type'] != 'blob' or node['mode'] != '100644' or not SHA.fullmatch(node['sha'])
            or not 0 < node['size'] <= 16 * 1024 * 1024):
        raise ValueError('Unexpected AAS metadata file')
    blob = api('git/blobs/' + node['sha'])
    if blob['encoding'] != 'base64' or blob['sha'] != node['sha'] or blob.get('truncated'):
        raise ValueError('Invalid AAS metadata response')
    raw = base64.b64decode(''.join(blob['content'].split()), validate=True)
    if len(raw) != node['size']:
        raise ValueError('Incomplete AAS metadata')
    return json.loads(raw)


def normalized(value):
    return re.sub('[^a-z0-9]', '', value.casefold())


def origin(value):
    url = urlsplit(value or '')
    if url.hostname != 'github.com' or url.scheme != 'https':
        return '', ''
    parts = unquote(url.path).strip('/').split('/')
    if len(parts) < 2:
        return '', ''
    repo = '/'.join(parts[:2]).lower().removesuffix('.git')
    path = '/'.join(parts[4:]) if len(parts) >= 5 and parts[2] in ('tree', 'blob') else ''
    return repo, path.removesuffix('/SKILL.md')


def market_index(root):
    ids, labels, paths, repos = (defaultdict(set) for _ in range(4))
    for folder in sorted((root / 'skills').iterdir()):
        pointer = folder / 'entry.json'
        if not folder.is_dir():
            continue
        entry = json.loads(pointer.read_text(encoding='utf-8')) if pointer.exists() else {}
        metadata = folder / 'catalog-metadata.v1.json'
        if metadata.is_file():
            presentation = json.loads(metadata.read_text(encoding='utf-8'))['presentation']
            label = presentation['i18n'].get('en-US', {}).get('name')
            if label and normalized(label):
                labels[normalized(label)].add(folder.name)
        source = entry.get('source', {})
        repo = origin(source.get('repoUrl'))[0]
        for item in [entry, *entry.get('children', [])]:
            name = folder.name if item is entry else item['id']
            key = folder.name if item is entry else f'{folder.name}/{name}'
            ids[name.casefold()].add(key)
            for label in (name, item.get('name'), item.get('i18n', {}).get('en-US', {}).get('name')):
                if label and normalized(label):
                    labels[normalized(label)].add(key)
            if repo:
                repos[repo].add(folder.name)
                path = ((source if item is entry else item).get('path') or '').strip('/')
                if path or not entry.get('children'):
                    paths[repo, path].add(key)
                    if path:
                        labels[normalized(path.split('/')[-1])].add(key)
    return ids, labels, paths, repos


def classify(root, source_repo, entries, aliases, files):
    ids, labels, paths, repos = market_index(root)
    by_path = {x['path']: x for x in entries}
    if (not entries or len(by_path) != len(entries) or len({x['id'] for x in entries}) != len(entries)
            or set(by_path) != {k[:-9] for k in files if k.endswith('/SKILL.md')}):
        raise ValueError('AAS index and skill tree disagree')
    renamed = defaultdict(set)
    for alias, target in aliases.items():
        renamed['skills/' + target].update(ids.get(alias.casefold(), ()))
        renamed['skills/' + target].update(labels.get(normalized(alias), ()))
    counts = Counter(normalized(x['id']) for x in entries)
    hashes = Counter(files[x['path'] + '/SKILL.md']['sha'] for x in entries)
    seen = Counter()
    # Flag linked, executable or oversized content anywhere below a skill.
    unsafe = set()
    for filename, node in files.items():
        if node['type'] == 'tree':
            continue
        if node['mode'] != '100644' or node['type'] != 'blob' or not 0 < node['size'] <= 1024 * 1024:
            unsafe.update(str(parent) for parent in Path(filename).parents)
    results = []
    for path, item in sorted(by_path.items()):
        name = item['id']
        if (not re.fullmatch(r'skills/[a-zA-Z0-9._/-]+', path) or
                any(part in ('', '.', '..') for part in path.split('/')) or name != path.split('/')[-1]):
            raise ValueError('Invalid skill path or identity')
        key = normalized(name)
        repo, sub = origin(item.get('source'))
        declared = (item.get('source_repo') or '').casefold().removesuffix('.git')
        repo = repo or declared
        info = files[path + '/SKILL.md']
        reason, match = 'candidate', set()
        if (source_repo.casefold(), path) in paths:
            reason, match = 'registered', paths[source_repo.casefold(), path]
        elif sub and (repo, sub) in paths:
            reason, match = 'source-path', paths[repo, sub]
        elif name.casefold() in ids:
            reason, match = 'occupied-id', ids[name.casefold()]
        elif renamed[path] or labels.get(key) or labels.get(normalized(item.get('name') or '')):
            reason = 'alias-or-name'
            match = renamed[path] | labels[key] | labels[normalized(item.get('name') or '')]
        elif repo in repos or declared in repos:
            reason, match = 'shared-origin', repos.get(repo, set()) | repos.get(declared, set())
        elif counts[key] > 1 or hashes[info['sha']] > 1:
            reason = 'source-collision'
        elif not SLUG.fullmatch(name) or path in unsafe:
            reason = 'manual-check'
        elif item.get('risk') not in ('safe', 'none'):
            reason = 'risk-review'
        seen[reason] += 1
        results.append(dict(id=name, path=path, reason=reason, market=sorted(match),
                            licenseFile=path + '/LICENSE' in files))
    return results, dict(seen)


def discover(root: Path, ref: str, keyword: str) -> dict:
    dirs = {n['path']: n['sha'] for n in tree(ref) if n['type'] == 'tree'}
    nodes = tree(dirs['skills'], recursive=True)
    files = {'skills/' + n['path']: n for n in nodes}
    data = {n['path']: n for n in tree(dirs['data'])}
    entries = index_json(data['skills_index.json'])
    aliases = index_json(data['aliases.json'])['aliases']
    rows, counts = classify(root, REPO, entries, aliases, files)
    report = dict(repository=REPO, ref=ref, reviewRequired=True, scanned=len(rows),
                  counts=counts, candidates=[], excluded=[])
    for row in rows:
        if keyword.casefold() not in row['id'].casefold():
            continue
        if row['reason'] == 'candidate':
            row['url'] = f"https://github.com/{REPO}/tree/{ref}/{row['path']}"
            report['candidates'].append(row)
        else:
            report['excluded'].append(row)
    return report


def daily_report(report: dict, directory: Path) -> str:
    """Only a successful scheduled workflow may promote this output to baseline."""
    previous = directory / 'previous.json'
    current = {item['id']: item['path'] for item in report['candidates']}
    lines = ['## AAS 候选技能 / Skill discovery', '',
             f"上游 / Upstream [{report['ref'][:12]}](https://github.com/{REPO}/tree/{report['ref']}/skills)",
             f"扫描总数 / Scanned: {report['scanned']}",
             f'候选总数 / Candidates: {len(current)}']
    if previous.exists():
        old = json.loads(previous.read_text(encoding='utf-8'))
        if (old.get('repository') != REPO or not SHA.fullmatch(old['ref'])
                or not isinstance(old['candidates'], list)):
            raise ValueError('Invalid discovery baseline')
        prior = {item['id'] for item in old['candidates']}
        added, removed = sorted(current.keys() - prior), sorted(prior - current.keys())
        report['comparison'] = dict(previousRef=old['ref'], added=added, removed=removed)
        lines += [f'新入选 / Added: {len(added)} · 不再入选 / Removed: {len(removed)}', '']
        for name in added[:20]:
            lines.append(f"- [{name}](https://github.com/{REPO}/tree/{report['ref']}/{current[name]})")
    else:
        report['comparison'] = None
        lines.append('缺少历史基线，不统计新增。 / No prior baseline. No delta calculated.')
    lines += ['', '完整名单见 aas-candidates，需人工审核。 / Full list in aas-candidates. Manual review required.']
    (directory / 'aas-candidates.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    return '\n'.join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ref', help='Full commit SHA. Defaults to the current main commit.')
    parser.add_argument('--filter', default='', help='Filter by skill ID substring.')
    parser.add_argument('--daily', type=Path, help='Write an unfiltered report and print a Markdown summary.')
    args = parser.parse_args()
    if args.daily and (args.filter or args.ref):
        parser.error('--daily requires the full current upstream scan')
    if args.ref is not None and not SHA.fullmatch(args.ref):
        parser.error('--ref requires a full lowercase commit SHA')
    try:
        ref = api('commits/' + (args.ref or 'main'))['sha']
        if args.ref and ref != args.ref:
            raise ValueError('Commit does not match requested revision')
        report = discover(ROOT, ref, args.filter)
        if args.daily:
            args.daily.mkdir(parents=True, exist_ok=True)
            print(daily_report(report, args.daily))
            return
    except (KeyError, ValueError, OSError, subprocess.SubprocessError) as error:
        parser.exit(1, f'Discovery failed: {error}\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
