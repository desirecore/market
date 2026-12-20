"""Shared, deterministic identity for multi-skill Git update PRs."""
import json
import re

PREFIX = 'updates/group/'
MAX_ITEMS = 8


def group_branch(ids, head):
    return PREFIX + '+'.join(sorted(ids)) + '-' + head[:12]


def members(branch):
    if not branch.startswith(PREFIX):
        return ()
    names, _, pin = branch[len(PREFIX):].rpartition('-')
    ids = tuple(names.split('+'))
    if (not 2 <= len(ids) <= MAX_ITEMS or sorted(set(ids)) != list(ids)
            or len(branch) > 240 or not re.fullmatch('[a-f0-9]{12}', pin)
            or any(not re.fullmatch('[a-z0-9]+(-[a-z0-9]+)*', i) for i in ids)):
        return ()
    return ids


def single_id(branch):
    name, _, pin = branch.partition('/')[2].rpartition('-')
    return name if pin else ''


def source_key(folder):
    if (folder / 'upstream-health-hold.json').exists():
        return None
    entry = json.loads((folder / 'entry.json').read_text())
    meta = json.loads((folder / 'catalog-metadata.v1.json').read_text())
    source = entry.get('source', {})
    if (entry.get('id') != folder.name or source.get('kind') != 'git'
            or not source.get('repoUrl') or not source.get('path') or entry.get('children')
            or meta.get('governance', {}).get('availability') != 'installable'):
        return None
    return source['repoUrl'], source.get('repoBranch'), source['path']
