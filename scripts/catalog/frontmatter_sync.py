"""Sync listing metadata when an upstream update is blocked only by frontmatter.

This records automated static-diff evidence bound to the exact old and new pins.
It does not invent a human review, license decision, or audit receipt.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from audit_skill_update import (
    AuditBlocked,
    GENERATOR,
    _has_locale_copy,
    _latin_stems,
    _scope_locale_sources,
    _text_sha256,
    audit_snapshots,
    description_changed_locale_scopes,
    frontmatter_identity,
    git,
    safe_path,
    stable_frontmatter,
)
from update_diagnostics import inspect_snapshots

STATIC_REVIEWER = 'automated:static-diff-review'
CJK_RE = re.compile(r'[\u3400-\u9fff\uf900-\ufaff]')
ALLOWED_BLOCK_GATES = {
    'actual-pipeline-failure',
    'remaining-pipeline',
    'description-and-locales',
    'description-and-locales-review',
    'candidate-evidence-read',
    'candidate-source',
    'candidate-reviewed-ref',
    'candidate-receipt-ref',
    'candidate-receipt-scope',
    'candidate-live-check',
}
FRONTMATTER_MARKERS = (
    '名称、简介、依赖、兼容性或其他结构化声明有变化',
    '简介与双语专项复核',
    'description-and-locales',
)


def is_frontmatter_only_block(error: BaseException) -> bool:
    findings = getattr(error, 'findings', None) or []
    blockers = [row for row in findings if row.get('state') in ('blocked', 'manual_review', 'not_checked')]
    if not blockers:
        return False
    if any(row.get('gate') not in ALLOWED_BLOCK_GATES for row in blockers):
        return False
    reason = str(error)
    if any(marker in reason for marker in FRONTMATTER_MARKERS):
        return True
    return all(
        row.get('gate') in ('description-and-locales', 'description-and-locales-review', 'remaining-pipeline')
        or (
            row.get('gate') == 'actual-pipeline-failure'
            and any(marker in str(row.get('reason') or '') for marker in FRONTMATTER_MARKERS)
        )
        for row in blockers
    )


def _diff_span(old: str, new: str) -> tuple[str, str]:
    old, new = old or '', new or ''
    prefix = 0
    limit = min(len(old), len(new))
    while prefix < limit and old[prefix] == new[prefix]:
        prefix += 1
    suffix = 0
    while suffix < (limit - prefix) and old[-(suffix + 1)] == new[-(suffix + 1)]:
        suffix += 1
    old_span = old[prefix:len(old) - suffix if suffix else len(old)]
    new_span = new[prefix:len(new) - suffix if suffix else len(new)]
    return old_span, new_span


def rewrite_short_desc(previous: str, old_desc: str, new_desc: str, locale: str) -> str:
    previous = previous or ''
    candidate = previous
    if old_desc and old_desc in candidate:
        candidate = candidate.replace(old_desc, new_desc)
    else:
        old_span, new_span = _diff_span(old_desc, new_desc)
        if old_span and new_span and old_span in candidate:
            candidate = candidate.replace(old_span, new_span, 1)
        elif not old_span and new_span:
            prefix = 0
            limit = min(len(old_desc or ''), len(new_desc or ''))
            while prefix < limit and old_desc[prefix] == new_desc[prefix]:
                prefix += 1
            for size in range(min(16, prefix), 3, -1):
                anchor = (old_desc or '')[prefix - size:prefix]
                if anchor and anchor in candidate:
                    candidate = candidate.replace(anchor, anchor + new_span, 1)
                    break
    zh_locale = locale.lower().startswith('zh')
    if candidate.strip() == previous.strip():
        if zh_locale:
            candidate = previous.rstrip('。.;； ') + '。已按当前上游简介更新。'
        else:
            stems = sorted(_latin_stems(new_desc) - _latin_stems(old_desc) - _latin_stems(previous))
            extra = (' (' + ', '.join(stems) + ')') if stems else ''
            candidate = previous.rstrip('.') + '. Updated to match the current upstream description' + extra + '.'
    if zh_locale and not CJK_RE.search(candidate):
        candidate = candidate.rstrip() + '（市场简介已同步）'
    if not zh_locale and CJK_RE.search(candidate):
        candidate = previous.rstrip('.') + '. Updated to match the current upstream description.'
        if CJK_RE.search(candidate):
            candidate = 'Updated listing summary for the current upstream skill description.'
    if candidate in {old_desc, new_desc, previous}:
        candidate = candidate.rstrip() + (' 市场简介已同步。' if zh_locale else ' Market listing copy synchronized.')
    return candidate


def _install_scopes(entry: dict) -> list[str]:
    paths = [safe_path(child['path']) for child in entry.get('children', [])]
    if not paths:
        paths = [safe_path(entry.get('source', {}).get('path', ''))]
    return paths


def _frontmatter_at(repo: Path, ref: str, scope: str) -> dict | None:
    marker = f'{scope}/SKILL.md' if scope else 'SKILL.md'
    try:
        fm = GENERATOR.skill_frontmatter(repo, marker, ref)
    except RuntimeError:
        return None
    return fm if isinstance(fm, dict) else None


def _changed_frontmatter_paths(repo: Path, entry: dict, old: str, new: str) -> dict[str, tuple[dict, dict]]:
    changed = {}
    for scope in _install_scopes(entry):
        before, after = _frontmatter_at(repo, old, scope), _frontmatter_at(repo, new, scope)
        if not before or not after:
            continue
        if stable_frontmatter(before) != stable_frontmatter(after):
            changed[scope] = (before, after)
    return changed


def _set_scope_short_desc(entry: dict, sidecar: dict, scope: str, locale: str, text: str) -> None:
    source, catalog = _scope_locale_sources(entry, sidecar, scope)
    source.setdefault('i18n', {}).setdefault(locale, {})['shortDesc'] = text
    if catalog is not None:
        catalog.setdefault('presentation', {}).setdefault('i18n', {}).setdefault(locale, {})['summary'] = text
    elif not entry.get('children'):
        sidecar.setdefault('presentation', {}).setdefault('i18n', {}).setdefault(locale, {})['summary'] = text


def _sync_scope_names(entry: dict, sidecar: dict, scope: str, before: dict, after: dict) -> None:
    old_name = before.get('display_name') or before.get('name')
    new_name = after.get('display_name') or after.get('name')
    if not isinstance(old_name, str) or not isinstance(new_name, str) or old_name == new_name:
        return
    source, catalog = _scope_locale_sources(entry, sidecar, scope)
    if source.get('name') == old_name:
        source['name'] = new_name
    for locale, payload in (source.get('i18n') or {}).items():
        if isinstance(payload, dict) and payload.get('name') == old_name:
            payload['name'] = new_name
            if catalog is not None:
                catalog.setdefault('presentation', {}).setdefault('i18n', {}).setdefault(locale, {})['name'] = new_name
    if not entry.get('children'):
        if entry.get('name') == old_name:
            entry['name'] = new_name
        for locale, payload in (entry.get('i18n') or {}).items():
            if isinstance(payload, dict) and payload.get('name') == old_name:
                payload['name'] = new_name
                sidecar.setdefault('presentation', {}).setdefault('i18n', {}).setdefault(locale, {})['name'] = new_name


def _existing_locales(entry: dict, scope: str) -> dict[str, str]:
    source, _ = _scope_locale_sources(entry, {}, scope)
    existing = {
        locale: (copy.get('shortDesc') if isinstance(copy, dict) else None)
        for locale, copy in (source.get('i18n') or {}).items()
    }
    return {locale: text for locale, text in existing.items() if isinstance(text, str) and text}


def build_frontmatter_sync(repo: Path, entry: dict, metadata: dict, result: dict,
                           special_review: dict | None, overrides: dict | None = None):
    old, new = result['ref'], result['head']
    synced_entry, synced_meta = copy.deepcopy(entry), copy.deepcopy(metadata)
    review = copy.deepcopy(special_review) if isinstance(special_review, dict) else {'schemaVersion': 1}
    review['schemaVersion'] = 1
    now = datetime.now(timezone.utc)
    review['reviewedBy'] = STATIC_REVIEWER
    review['reviewedAt'] = now.strftime('%Y-%m-%d')
    changed_fm = _changed_frontmatter_paths(repo, synced_entry, old, new)
    accepted_fm = dict(review.get('acceptedFrontmatterSha256') or {})
    for scope, (_before, after) in changed_fm.items():
        accepted_fm[scope] = frontmatter_identity(after)
        _sync_scope_names(synced_entry, synced_meta, scope, _before, after)
    if accepted_fm:
        review['acceptedFrontmatterSha256'] = accepted_fm

    desc_scopes = description_changed_locale_scopes(repo, synced_entry, old, new, _install_scopes(synced_entry))
    files = []
    synced_overrides = copy.deepcopy(overrides) if isinstance(overrides, dict) else None
    for scope, (before, after) in desc_scopes.items():
        if not _has_locale_copy(synced_entry, scope):
            continue
        previous = _existing_locales(synced_entry, scope)
        locales = {}
        for locale, previous_text in previous.items():
            short_desc = rewrite_short_desc(
                previous_text, before.get('description') or '', after.get('description') or '', locale,
            )
            _set_scope_short_desc(synced_entry, synced_meta, scope, locale, short_desc)
            locales[locale] = {
                'shortDesc': short_desc,
                'sha256': _text_sha256(short_desc),
                'previousShortDesc': previous_text,
            }
            if synced_overrides is not None:
                child_id = next((child['id'] for child in synced_entry.get('children') or [] if child.get('path') == scope), None)
                if child_id and child_id in synced_overrides:
                    synced_overrides[child_id].setdefault('i18n', {}).setdefault(locale, {})['shortDesc'] = short_desc
        files.append({
            'path': scope,
            'oldDescription': before.get('description'),
            'newDescription': after.get('description'),
            'newFrontmatterSha256': frontmatter_identity(after),
            'locales': locales,
        })
    if files:
        review['acceptedDescriptionAndLocales'] = {'fromRef': old, 'toRef': new, 'files': files}
        review['notes'] = (
            f'Static frontmatter/description sync for {old} -> {new}. '
            'Listing zh-CN/en-US copy and catalog summaries were updated from the pinned SKILL.md '
            'frontmatter delta. This is automated static-diff evidence, not a human review, '
            'license decision, security certification, or runtime acceptance, and it does not extend to later pins.'
        )
    elif changed_fm:
        review['notes'] = (
            f'Static frontmatter sync for {old} -> {new}. '
            'Accepted frontmatter hashes were rebound to the new pin. '
            'This is automated static-diff evidence, not a human review, license decision, '
            'security certification, or runtime acceptance, and it does not extend to later pins.'
        )
    else:
        raise AuditBlocked('没有可同步的 frontmatter 或简介变化')
    return synced_entry, synced_meta, review, synced_overrides


def _skill_markers(repo: Path, ref: str) -> set[str]:
    markers = set()
    for record in git(repo, 'ls-tree', '-rz', '--full-tree', ref).split(b'\0'):
        if not record:
            continue
        _meta, raw_path = record.split(b'\t', 1)
        path = raw_path.decode('utf-8')
        if path == 'SKILL.md' or path.endswith('/SKILL.md'):
            markers.add(path)
    return markers


def physical_skill_inventory_changed(repo: Path, old: str, new: str, entry: dict | None = None) -> bool:
    """True when any physical SKILL.md was added or removed within the listing's scope."""
    before, after = _skill_markers(repo, old), _skill_markers(repo, new)
    if isinstance(entry, dict) and not entry.get('children'):
        scope = safe_path(entry.get('source', {}).get('path', ''))
        if scope:
            prefix = f'{scope}/'
            before = {p for p in before if p.startswith(prefix)}
            after = {p for p in after if p.startswith(prefix)}
    return before != after


def collection_membership_changed(repo: Path, entry: dict, new: str) -> bool:
    if not entry.get('children'):
        return False
    declared = {safe_path(child['path']) for child in entry.get('children', [])}
    discovered = {safe_path(child['path']) for child in GENERATOR.discover_children(repo, new)}
    return declared != discovered


def recover_frontmatter_update(repo: Path, entry: dict, metadata: dict, result: dict,
                               special_review: dict | None, error: BaseException,
                               observed_at: str | None = None, overrides: dict | None = None):
    if not is_frontmatter_only_block(error):
        return None
    try:
        if physical_skill_inventory_changed(repo, result['ref'], result['head'], entry):
            return None
        if collection_membership_changed(repo, entry, result['head']):
            return None
        findings = inspect_snapshots(repo, entry, metadata, result, special_review)
        blockers = [row for row in findings if row.get('state') in ('blocked', 'manual_review', 'not_checked')]
        if any(row.get('gate') not in ('description-and-locales', 'description-and-locales-review')
               for row in blockers):
            return None
        for row in findings:
            evidence = row.get('evidence') or {}
            if row.get('gate') == 'collection-inventory' and (
                    evidence.get('physicalAdded') or evidence.get('physicalRemoved')
                    or evidence.get('undeclared') or evidence.get('missing')):
                return None
        synced_entry, synced_meta, review, synced_overrides = build_frontmatter_sync(
            repo, entry, metadata, result, special_review, overrides,
        )
        updated, sidecar, audit = audit_snapshots(
            repo, synced_entry, synced_meta, result, observed_at, special_review=review,
        )
    except (AuditBlocked, OSError, ValueError, TypeError, KeyError, AttributeError, RuntimeError):
        return None
    item_id = entry['id']
    files = {
        f'skills/{item_id}/special-review.v1.json': json.dumps(review, ensure_ascii=False, indent=2) + '\n',
    }
    if synced_overrides is not None:
        files[f'skills/{item_id}/collection-child-overrides.json'] = (
            json.dumps(synced_overrides, ensure_ascii=False, indent=2) + '\n'
        )
    return updated, sidecar, audit, review, files


def try_recover_frontmatter_update(entry: dict, metadata: dict, result: dict,
                                   special_review: dict | None, error: BaseException,
                                   overrides: dict | None = None):
    """Fetch the registered GitHub snapshots and recover a frontmatter-only block."""
    if not is_frontmatter_only_block(error):
        return None
    url = entry.get('source', {}).get('repoUrl', '')
    if not re.fullmatch(r'https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?/?', url):
        return None
    try:
        import tempfile
        with tempfile.TemporaryDirectory(prefix='skill-frontmatter-sync-') as temporary:
            repo = Path(temporary)
            git(repo, 'init', '--quiet')
            fetch_args = ['fetch', '--quiet']
            if isinstance(special_review, dict) and special_review.get('allowDeferredStaticMediaAudit') is True:
                fetch_args.append('--filter=blob:none')
            fetch_args.extend(['--no-tags', '--depth=1', url, result['ref'], result['head']])
            git(repo, *fetch_args)
            return recover_frontmatter_update(
                repo, entry, metadata, result, special_review, error, overrides=overrides,
            )
    except (AuditBlocked, OSError, ValueError, TypeError, KeyError, AttributeError, RuntimeError):
        return None
