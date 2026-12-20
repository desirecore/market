"""Find two-file AAS directories with a LICENSE file for manual review. Read-only."""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path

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


def registered(root: Path) -> set[str]:
    """Include local IDs, collection members and already listed AAS paths."""
    known = set()
    for folder in (root / 'skills').iterdir():
        if not folder.is_dir():
            continue
        known.add(folder.name.casefold())
        pointer = folder / 'entry.json'
        if not pointer.is_file():
            continue
        entry = json.loads(pointer.read_text(encoding='utf-8'))
        source = entry['source']
        children = entry.get('children', [])
        known.update(child['id'].casefold() for child in children)
        url = (source.get('repoUrl') or '').rstrip('/').removesuffix('.git')
        if url.casefold() == f'https://github.com/{REPO}'.casefold():
            for item in [source, *children]:
                path = (item.get('path') or '').strip('/')
                if path.startswith('skills/'):
                    known.add(path.split('/')[1].casefold())
    return known


def shortlist(nodes: list[dict], known: set[str]) -> list[str]:
    folders = {}
    for node in nodes:
        name, _, path = node['path'].partition('/')
        if not path or name in known or not SLUG.fullmatch(name):
            continue
        folders.setdefault(name, {})[path] = node
    # A license filename is a lead only. Exclude extras, executable files,
    # submodules and symlinks even when their file names appear to match.
    return sorted(name for name, files in folders.items()
                  if files.keys() == {'SKILL.md', 'LICENSE'}
                  and all(f['type'] == 'blob' and f['mode'] == '100644'
                          and 0 < f['size'] <= 1024 * 1024 for f in files.values()))


def discover(root: Path, ref: str, keyword: str) -> dict:
    skills = next((n for n in tree(ref) if n['path'] == 'skills' and n['type'] == 'tree'), None)
    if not skills:
        raise ValueError('Missing skills tree')
    ids = shortlist(tree(skills['sha'], recursive=True), registered(root))
    return {
        'repository': REPO, 'ref': ref, 'reviewRequired': True,
        'candidates': [{'id': name, 'path': f'skills/{name}',
                        'url': f'https://github.com/{REPO}/tree/{ref}/skills/{name}'}
                       for name in ids if keyword.casefold() in name],
    }


def daily_report(report: dict, directory: Path) -> str:
    """Only a successful scheduled workflow may promote this output to baseline."""
    previous = directory / 'previous.json'
    current = {item['id'] for item in report['candidates']}
    lines = ['## AAS 候选技能 / Skill discovery', '',
             f"上游 / Upstream [{report['ref'][:12]}](https://github.com/{REPO}/tree/{report['ref']}/skills)",
             f'候选总数 / Candidates: {len(current)}']
    if previous.exists():
        old = json.loads(previous.read_text(encoding='utf-8'))
        if (old.get('repository') != REPO or not SHA.fullmatch(old['ref'])
                or not isinstance(old['candidates'], list)):
            raise ValueError('Invalid discovery baseline')
        prior = {item['id'] for item in old['candidates']}
        added, removed = sorted(current - prior), sorted(prior - current)
        report['comparison'] = dict(previousRef=old['ref'], added=added, removed=removed)
        lines += [f'新入选 / Added: {len(added)} · 不再入选 / Removed: {len(removed)}', '']
        for name in added[:20]:
            lines.append(f"- [{name}](https://github.com/{REPO}/tree/{report['ref']}/skills/{name})")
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
