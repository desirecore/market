"""Independent bounded static findings, never upstream execution or admission receipts.

A finding is evidence about exact Git objects, not proof of a completed pipeline.
License-delivery checks intentionally fail closed on unrecognized grants.
"""
from __future__ import annotations
import hashlib
import json
import re
from pathlib import PurePosixPath

STATE = {'blocked': '阻断 / blocked', 'manual_review': '人工待审 / manual review',
         'not_checked': '未检查 / not checked', 'info': '说明 / information',
         'passed': '静态通过 / static pass'}
ORIGIN = {'pre_existing': '历史遗留 / pre-existing', 'introduced': '本次引入 / introduced',
          'changed': '本次变化 / changed', 'unchanged': '未变化 / unchanged',
          'unknown': '未确认 / unknown', 'derived': '未签新回执的派生错误 / derived from unsigned target'}


def mit_grant(data):
    text = ' '.join(data.decode('utf-8', errors='replace').lower().split())
    return all(part in text for part in (
        'copyright', 'permission is hereby granted, free of charge',
        'to deal in the software without restriction',
        'the above copyright notice and this permission notice',
        'shall be included in all copies', 'the software is provided "as is"'))


def normalized(data):
    return re.sub(rb'\s+', b' ', data).strip()


def inspect_snapshots(repo, entry, metadata, result, special_review=None):
    # Lazy import avoids a circular module import; helpers only read bounded blobs.
    from audit_skill_update import (
        git, blob, safe_path, GENERATOR, MAX_FILE_BYTES, MAX_FILES,
        accept_client_attached_notices, accept_data_only_license_exception,
        CLIENT_STANDALONE_DUAL_NOTICE_RELEASES, is_root_notice_filename,
        accept_description_and_locales, accept_behavioral_security_review,
        _has_locale_copy, _previous_markdown_path, AuditBlocked,
    )
    old, new = result['ref'], result['head']
    review = special_review or {}
    rows = []
    def add(path, gate, state, origin, reason, repair, evidence=None):
        rows.append(dict(id=entry['id'], path=path or '.', oldRef=old, newRef=new,
                         gate=gate, state=state, origin=origin, reason=reason,
                         repair=repair, evidence=evidence or {},
                         sourceUrl=entry['source']['repoUrl'].removesuffix('.git') + '/compare/' + old + '...' + new))
    # A single-path install only reads its own subtree, root-level files and a
    # few named evidence paths; listing an unrelated monorepo would exhaust the
    # budget without adding evidence. Whole-tree and collection installs still
    # list the complete tree because their scopes or discovery span it.
    walk_scope = '' if entry.get('children') else safe_path(entry['source'].get('path', ''))
    previous_path = _previous_markdown_path(review, old, new)
    if previous_path and (not walk_scope or review['acceptedMarkdownMove']['toPath'] != walk_scope):
        raise AuditBlocked('Markdown move does not match the candidate path')
    walk_gov = metadata.get('governance', {})
    walk_extras = sorted({safe_path(p) for p in (
        (walk_gov.get('license') or {}).get('evidencePath'),
        walk_gov.get('compliance', {}).get('licenseEvidencePath'),
        walk_gov.get('compliance', {}).get('noticePath'),
        '.claude-plugin/plugin.json', '.codex-plugin/plugin.json') if p})
    def files(ref):
        found = {}
        def collect(*args, skip_trees=False):
            for record in git(repo, 'ls-tree', '-z', *args).split(b'\0'):
                if record:
                    meta, path = record.split(b'\t', 1)
                    mode, kind, oid = meta.decode().split()
                    if not (skip_trees and kind == 'tree'):
                        found[path.decode()] = (mode, kind, oid)
        if walk_scope:
            collect(ref, skip_trees=True)
            subtree = previous_path if previous_path and ref == old else walk_scope
            collect('-r', ref, '--', subtree, *walk_extras)
        else:
            collect('-r', ref)
        if len(found) > 20000:
            raise ValueError('独立诊断仓库文件数超预算 / diagnostic tree exceeds budget')
        return found
    trees = {ref: files(ref) for ref in (old, new)}
    def read(ref, path):
        record = trees[ref].get(path)
        if not record or record[0] not in ('100644', '100755') or record[1] != 'blob':
            return b''
        if int(git(repo, 'cat-file', '-s', record[2])) > MAX_FILE_BYTES:
            return b''
        return blob(repo, ref, path)
    scopes = [safe_path(c['path']) for c in entry.get('children', [])]
    if not scopes:
        scopes = [safe_path(entry['source'].get('path', ''))]
    declared_scopes = set(scopes)
    discovered_children = GENERATOR.discover_children(repo, new) if entry.get('children') else []
    # Keep retired paths in the change report. A new installation, however,
    # cannot receive a notice in a removed directory. Only switch the notice
    # scope after an exact review of the complete new inventory.
    notice_scopes = scopes
    if discovered_children:
        discovered_paths = {safe_path(c['path']) for c in discovered_children}
        scopes = sorted(declared_scopes | discovered_paths)
        accepted = review.get('acceptedCollectionPaths')
        if isinstance(accepted, list) and sorted(accepted) == sorted(discovered_paths):
            notice_scopes = sorted(discovered_paths)
        else:
            notice_scopes = scopes
    gov = metadata.get('governance', {})
    license_info = gov.get('license', {})
    evidence_path = safe_path(license_info.get('evidencePath') or gov.get('compliance', {}).get('licenseEvidencePath') or '')
    license_value = license_info.get('value')
    grants = {ref: read(ref, evidence_path) for ref in (old, new)}
    data_only_exception_ok = False
    if license_value == 'MIT' and not mit_grant(grants[new]):
        if review.get('acceptedDataOnlyLicenseException'):
            def _in_scopes(path):
                return any(not s or path == s or path.startswith(s + '/') for s in scopes)
            scoped_old = {p: v for p, v in trees[old].items() if _in_scopes(p)}
            scoped_new = {p: v for p, v in trees[new].items() if _in_scopes(p)}
            try:
                data_only_exception_ok = accept_data_only_license_exception(
                    review, repo, old, new, scoped_old, scoped_new)
                add(evidence_path, 'pin-bound-license-exception', 'info', 'unchanged',
                    '已通过纯数据白名单与 JSON 结构核验，仅允许白名单数据文件变化且许可证据逐字节未变，沿用已审定的目录专用例外。 / Passed audited data-only allowlist and JSON structure check with unchanged license evidence; carrying forward catalog-specific exception.',
                    '如任何脚本、SKILL.md、依赖、JSON 顶层结构或证据文件变化，将自动阻断并退回人工重审。 / Any change to scripts, SKILL.md, dependencies, JSON top-level keys, or evidence bytes automatically blocks for human review.',
                    {'declaredLicense': license_value, 'evidencePath': evidence_path,
                     'evidenceSha256': hashlib.sha256(grants[new]).hexdigest(),
                     'allowedDataPaths': review['acceptedDataOnlyLicenseException'].get('allowedDataPaths')})
            except AuditBlocked as error:
                add(evidence_path, 'pin-bound-license-exception', 'blocked', 'introduced',
                    '纯数据更新许可例外核验未通过，需人工重审。 / Audited data-only license exception check failed; human review required.',
                    '仅在白名单数据文件按预期更新时放行；其他文件或结构变化须人工审核。 / Only allowlisted data-file updates with unchanged structure may pass; other changes need human review.',
                    {'detail': str(error), 'declaredLicense': license_value, 'evidencePath': evidence_path})
        else:
            add(evidence_path, 'pin-bound-license-exception', 'manual_review',
                'pre_existing' if not mit_grant(grants[old]) else 'introduced',
                'MIT 声明不是完整版权及许可通知；旧 pin 人工例外不得因字节未变而扩展到新 pin。 / An MIT declaration is not the full notice; an old-pin exception does not authorize a new pin even when bytes match.',
                '取得完整主许可通知，或由维护者明确审核并授权精确新 pin；不得由更新器改写 reviewedRef 冒充授权。 / Obtain the complete project notice or explicit human authorization for the exact new pin; never manufacture authorization by rebinding reviewedRef.',
                {'declaredLicense': license_value, 'evidencePath': evidence_path,
                 'oldSha256': hashlib.sha256(grants[old]).hexdigest(), 'newSha256': hashlib.sha256(grants[new]).hexdigest()})
    attached_scopes = set()
    if review.get('acceptedClientAttachedNotices'):
        try:
            attached_scopes = accept_client_attached_notices(
                review, repo, new, notice_scopes, grants[new], license_value, is_collection=bool(entry.get('children')), old=old)
        except AuditBlocked as error:
            add('.', 'client-attached-notice', 'blocked', 'introduced',
                '专项复核的客户端附加通知证据无效或未绑定当前 pin。 / Client-attached notice special review is invalid or not bound to this pin.',
                '按已核验客户端实现、当前上游 pin、根通知哈希和全部安装范围的真实安装回读补全证据；不要把「将会附加」写成已交付，也不要把旧回执延伸到新 pin。 / Complete evidence bound to a verified client implementation, the current pin, the root notice hash, and install-copy readback for every install scope; do not record future attachment as delivery or extend an old receipt to a new pin.',
                {'detail': str(error)})
    locale_accepted_scopes = set()
    if review.get('acceptedDescriptionAndLocales'):
        try:
            locale_accepted_scopes = accept_description_and_locales(
                review, entry, metadata, repo, old, new, scopes)
        except AuditBlocked as error:
            add('.', 'description-and-locales-review', 'blocked', 'introduced',
                '专项复核的简介与双语证据无效或未绑定当前 pin。 / Description-and-locales special review is invalid or not bound to this pin.',
                '按当前旧/新 pin、变化路径、新 frontmatter 哈希和已更新并匹配上游新简介的条目/catalog 简介补全证据；不要把未更新文案或旧回执延伸到新 pin。 / Complete evidence bound to the current pins, changed paths, the new frontmatter hash, and updated entry/catalog summaries that match the new upstream description; do not extend stale copy or an old receipt to a new pin.',
                {'detail': str(error)})
    for scope in notice_scopes:
        def delivered(ref):
            delivery_scope = previous_path if previous_path and ref == old else scope
            grant = grants[ref]
            if not grant:
                return False, []
            # Only direct scope notice/readme/skill files qualify automatically.
            # A third-party vendor LICENSE cannot stand in for the main grant.
            candidates = []
            for path in trees[ref]:
                parent = str(PurePosixPath(path).parent)
                parent = '' if parent == '.' else parent
                name = PurePosixPath(path).name.upper()
                if parent == delivery_scope and (name.startswith(('LICENSE', 'COPYING', 'README', 'NOTICE')) or name == 'SKILL.MD'):
                    candidates.append(path)
            if len(candidates) > MAX_FILES:
                raise ValueError('许可候选超预算 / notice candidates exceed budget')
            exact = [p for p in candidates if normalized(grant) in normalized(read(ref, p))]
            return bool(exact) and (license_value != 'MIT' or mit_grant(grant)), exact
        old_ok, old_paths = delivered(old)
        new_ok, new_paths = delivered(new)
        if not new_ok and scope in attached_scopes:
            accepted = review.get('acceptedClientAttachedNotices') or {}
            add(scope, 'installed-project-notice', 'info', 'pre_existing' if not old_ok else 'changed',
                '源子目录仍无完整通知；已按绑定当前 pin 与已核验客户端实现的安装回读，证明安装副本携带了完整根通知。 / The source child directory still lacks a complete notice; install-copy readback bound to this pin and a verified client implementation proves the staged copy carries the complete root notice.',
                '该接受仅绑定本专项复核中的上游 pin 与客户端提交；不得自动延伸到新 pin，也不是许可例外。 / This acceptance is bound to the source pin and client commit in the special review; it does not automatically extend to a later pin and is not a license exception.',
                {'declaredLicense': license_value, 'requiredNoticePath': evidence_path,
                 'requiredNoticeSha256': hashlib.sha256(grants[new]).hexdigest(),
                 'requiredNoticeInsideScope': not scope or evidence_path.startswith(scope + '/'),
                 'oldDeliveredPaths': old_paths, 'newDeliveredPaths': new_paths,
                 'clientCommit': accepted.get('clientCommit'),
                 'noticeRootPath': accepted.get('noticeRootPath'),
                 'proof': 'client attach install-copy readback bound to pin, client commit, and root notice hash'})
        elif not new_ok and data_only_exception_ok and (not scope or evidence_path.startswith(scope + '/')):
            add(scope, 'installed-project-notice', 'info', 'pre_existing' if not old_ok else 'changed',
                '许可证据位于安装范围内，且本次更新已通过纯数据白名单与 JSON 结构核验。 / License evidence remains inside the install scope and this delta passed the audited data-only allowlist and JSON structure check.',
                '如超出数据白名单或证据文件变化，将自动阻断并退回人工重审。 / Any delta outside the data allowlist or changing evidence bytes automatically blocks for human review.',
                {'declaredLicense': license_value, 'requiredNoticePath': evidence_path,
                 'requiredNoticeSha256': hashlib.sha256(grants[new]).hexdigest(),
                 'requiredNoticeInsideScope': True,
                 'proof': 'audited data-only allowlist + unchanged license evidence inside install scope'})
        elif (not new_ok and gov.get('availability') == 'listing-only'
              and review.get('allowDeferredStaticMediaAudit') is True
              and grants[new] and (license_value != 'MIT' or mit_grant(grants[new]))):
            add(scope, 'installed-project-notice', 'info', 'pre_existing' if not old_ok else 'changed',
                '条目保持 listing-only（不预拉取静态素材缓存，用户按需从上游固定快照获取），主项目根许可通知已在固定快照核验完整。 / Entry remains listing-only (no static-asset cache prefetch; fetched on demand from the pinned upstream snapshot) and the root project notice is verified intact.',
                '如转为 installable 走客户端内置子目录缓存安装，仍须补齐真实安装副本通知回读。 / Promoting to installable still requires verified client install-copy notice readback.',
                {'declaredLicense': license_value, 'requiredNoticePath': evidence_path,
                 'requiredNoticeSha256': hashlib.sha256(grants[new]).hexdigest(),
                 'requiredNoticeInsideScope': not scope or evidence_path.startswith(scope + '/'),
                 'proof': 'deferred static-media listing-only audit; root notice verified at pinned commit'})
        elif not new_ok:
            add(scope, 'installed-project-notice', 'blocked', 'pre_existing' if not old_ok else 'introduced',
                '未证明所选安装目录携带主项目完整通知；仓库根证据或 vendor 许可不等于安装交付。 / Complete project notice delivery is unverified in the selected directory; root evidence or a vendor license is not installed delivery.',
                '在不改变资源/选择/交付方式的前提下，由上游在原目录携带通知，或另行批准客户端确定性携带、摘要及锁记录方案并真实安装回读。嵌套或非标准等效通知可人工复核；不要伪造 LICENSE。 / Preserve scope/resources/delivery; upstream may include notices in-place, or separately authorize deterministic client notice staging with digest/lock and installation readback. Nonstandard or nested equivalents need human review; do not invent a LICENSE.',
                {'declaredLicense': license_value, 'requiredNoticePath': evidence_path,
                 'requiredNoticeSha256': hashlib.sha256(grants[new]).hexdigest(),
                 'requiredNoticeInsideScope': not scope or evidence_path.startswith(scope + '/'),
                 'oldDeliveredPaths': old_paths, 'newDeliveredPaths': new_paths,
                 'proof': 'bounded static scan of direct notice/README/SKILL files; not runtime acceptance'})
    declared_notice = gov.get('compliance', {}).get('noticePath')
    accepted = review.get('acceptedClientAttachedNotices') or {}
    floor = entry.get('requiredClientVersion')
    dual_notice_release = (CLIENT_STANDALONE_DUAL_NOTICE_RELEASES.get(accepted.get('clientCommit'))
                           if attached_scopes else None)
    dual_notice_floor = (dual_notice_release is not None and accepted.get('clientReleaseTag') == dual_notice_release[1]
                         and (accepted.get('sourceRef') == new or bool(accepted.get('allowCarryForwardWhenUnchanged')))
                         and floor == dual_notice_release[1].removeprefix('v')
                         and floor == (metadata.get('compatibility') or {}).get('requiredClientVersion'))
    def install_readback(scope):
        return next((item['attached'] for item in accepted.get('scopes', []) if item['path'] == scope), [])

    notice_paths = {p for p in trees[new] if '/' not in p and PurePosixPath(p).name.upper().startswith('NOTICE')}
    if declared_notice:
        notice_paths.add(safe_path(declared_notice))
    for notice in sorted(notice_paths):
        for scope in notice_scopes:
            def notice_delivered(ref):
                delivery_scope = previous_path if previous_path and ref == old else scope
                required = read(ref, notice)
                if not required:
                    return False
                # A notice file that itself lies inside the install scope is copied with it.
                if not delivery_scope or notice.startswith(delivery_scope + '/'):
                    return True
                for path in trees[ref]:
                    parent = str(PurePosixPath(path).parent)
                    parent = '' if parent == '.' else parent
                    name = PurePosixPath(path).name.upper()
                    if parent == delivery_scope and (name.startswith(('LICENSE','COPYING','NOTICE','README')) or name == 'SKILL.MD'):
                        if normalized(required) in normalized(read(ref, path)):
                            return True
                return False
            attached_notice = None
            if scope in attached_scopes:
                readback = install_readback(scope)
                if entry.get('children'):
                    # Preserve existing collection-child attachment behavior.
                    digest = hashlib.sha256(read(new, notice)).hexdigest()
                    if any(a['sourceName'] == notice and a['sha256'] == digest for a in readback):
                        attached_notice = digest
                elif (dual_notice_floor and notice == declared_notice and notice != evidence_path
                      and license_info.get('state') == 'known' and license_info.get('evidencePath') == evidence_path
                      and accepted.get('noticeRootPath') == evidence_path
                      and is_root_notice_filename(notice)):
                    # Require a regular root file and the installed/source names
                    # to match both declarations exactly. read() is budgeted.
                    mode, kind, _ = trees[new].get(notice, (None, None, None))
                    raw_notice = read(new, notice) if kind == 'blob' and mode in ('100644', '100755') else b''
                    if raw_notice:
                        digest = hashlib.sha256(raw_notice).hexdigest()
                        delivered = {(a['name'], a['sourceName'], a['sha256']) for a in readback}
                        required = {(evidence_path, evidence_path, accepted['noticeSha256']), (notice, notice, digest)}
                        if required <= delivered:
                            attached_notice = digest
            if attached_notice:
                add(scope, 'installed-notice-delivery', 'info', 'pre_existing' if not notice_delivered(old) else 'changed',
                    '源子目录未携带该 NOTICE；已按绑定当前 pin 的客户端安装回读，证明安装副本附带了相同哈希的根 NOTICE。 / The child directory lacks this NOTICE; client install readback bound to this pin proves the staged copy carries the same root NOTICE bytes.',
                    '该接受不跨 pin 继承；NOTICE 字节或安装范围变化需重新回读。 / Does not carry to a later pin; any NOTICE byte or scope change needs a new readback.',
                    {'requiredNoticePath': notice, 'requiredNoticeSha256': attached_notice,
                     'declaredByCompliance': notice == declared_notice,
                     'clientCommit': (review.get('acceptedClientAttachedNotices') or {}).get('clientCommit')})
            elif (not notice_delivered(new) and gov.get('availability') == 'listing-only'
                  and review.get('allowDeferredStaticMediaAudit') is True and read(new, notice)):
                add(scope, 'installed-notice-delivery', 'info', 'pre_existing' if not notice_delivered(old) else 'changed',
                    '条目保持 listing-only 按需获取模式，根 NOTICE 已在固定快照核验完整。 / Entry remains listing-only on-demand mode and the root NOTICE is verified intact at the pinned snapshot.',
                    '如转为 installable 走客户端内置子目录缓存安装，仍须补齐真实安装副本通知回读。 / Promoting to installable still requires verified client install-copy notice readback.',
                    {'requiredNoticePath': notice, 'requiredNoticeSha256': hashlib.sha256(read(new, notice)).hexdigest(),
                     'declaredByCompliance': notice == declared_notice})
            elif not notice_delivered(new):
                repair = ('确认适用范围并保留完整通知；不能以根文件存在替代真实安装副本携带。 / '
                          'Establish applicability and preserve complete notices; root-file existence is not installed delivery.')
                if not entry.get('children') and notice == declared_notice and is_root_notice_filename(notice):
                    repair += (' 独立技能如依赖客户端附带根 NOTICE，两份目录元数据须有与已核验正式包一致的版本门槛（当前支持 10.0.220），'
                               '并提供精确 pin 的实装回读。 / Standalone attachment needs matching stable client floors '
                               'matching the verified release (currently 10.0.220) and exact-pin install readback.')
                add(scope, 'installed-notice-delivery', 'blocked' if notice == declared_notice else 'manual_review',
                    'pre_existing' if not notice_delivered(old) else 'introduced',
                    '声明的 NOTICE 或仓库根 NOTICE 未证明随所选目录交付；未声明的根 NOTICE 适用性需保守人工确认。 / A declared or root NOTICE is not proven delivered with the selected directory; applicability of an undeclared root NOTICE requires conservative human review.',
                    repair,
                    {'requiredNoticePath':notice,'requiredNoticeSha256':hashlib.sha256(read(new,notice)).hexdigest(),
                     'declaredByCompliance':notice == declared_notice})
    # Use the exact parser used by collection discovery, not a hand-written YAML substitute.
    def fm_at(ref, path):
        try:
            raw = read(ref, path)
            fm = GENERATOR.parse_frontmatter_text(raw.decode('utf-8')) if raw else None
            return fm if isinstance(fm, dict) and fm else None
        except (ValueError, RuntimeError, OSError):
            return None
    markers = {ref: {p for p in trees[ref] if p.endswith('/SKILL.md') or p == 'SKILL.md'} for ref in (old, new)}
    if entry.get('children'):
        if len(markers[new]) > MAX_FILES:
            raise ValueError('SKILL 数量超预算 / SKILL marker budget exceeded')
        parsed = {ref: {p for p in markers[ref] if fm_at(ref, p)} for ref in (old, new)}
        discovered = {c['path'] for c in discovered_children}
        declared = declared_scopes
        accepted_members = set(review.get('acceptedCollectionPaths') or []) == discovered
        physical_added, physical_removed = sorted(markers[new] - markers[old]), sorted(markers[old] - markers[new])
        rediscovered = sorted((parsed[new] - parsed[old]) & markers[old])
        add('.', 'collection-inventory', 'info', 'changed' if physical_added or physical_removed or rediscovered else 'unchanged',
            f'市场登记 {len(declared)}；新 pin 可发现 {len(discovered)}；物理 SKILL {len(markers[old])}→{len(markers[new])}，新增 {len(physical_added)}、删除 {len(physical_removed)}。同路径恢复解析：{rediscovered}。不把恢复解析称为新增文件；未推断移动。 / Declared {len(declared)}; discoverable {len(discovered)}; physical SKILL files {len(markers[old])}→{len(markers[new])}, added {len(physical_added)}, removed {len(physical_removed)}. Rediscovered at existing paths: {rediscovered}. Rediscovery is not a new physical file; moves are not inferred.',
            '核对精确子项及双语派生目录；保留旧失败回执。 / Review exact children and bilingual derived metadata; preserve failed evidence.',
            {'physicalAdded': physical_added, 'physicalRemoved': physical_removed, 'rediscovered': rediscovered,
             'undeclared': sorted(discovered-declared), 'missing': sorted(declared-discovered)})
        for path in sorted(discovered ^ declared):
            marker = path + '/SKILL.md'
            add(path, 'collection-members', 'info' if accepted_members else 'blocked', 'pre_existing' if marker in markers[old] else 'introduced',
                '登记与解析集合不一致；文件原已存在。 / Declared/discovered mismatch; file already existed.' if marker in markers[old] else '登记与解析集合不一致；本次新增物理文件。 / Declared/discovered mismatch; physical file is newly added.',
                '逐项审核后同步 children 及两种语言，不把缺项自动准入。 / Review each item and synchronize children and both locales; never auto-admit missing members.')
        member_scopes = discovered | declared
        for path in sorted(markers[new]):
            if fm_at(new, path) is None:
                pre_existing = fm_at(old, path) is None and path in markers[old]
                # A historically unparseable SKILL.md outside every member scope
                # (for example a deliberately malformed test fixture) is never
                # installed and cannot hide a member; a new or in-scope one can.
                outside = not any(not scope or path.startswith(scope + '/') for scope in member_scopes)
                add(path, 'frontmatter-parse', 'info' if pre_existing and outside else 'blocked',
                    'pre_existing' if pre_existing else 'introduced',
                    'SKILL frontmatter 无法可靠解析。 / SKILL frontmatter cannot be parsed reliably.',
                    '修正 YAML 后重新发现；这不证明技能是新增加的。 / Fix YAML and rediscover; this does not prove a new skill was added.',
                    {'insideMemberScope': not outside})
    # Descriptions are semantic, not automatic translations. Unchanged historical
    # English fallbacks are visible but not newly invented failures.
    for scope in scopes:
        marker = (scope + '/' if scope else '') + 'SKILL.md'
        old_marker = previous_path + '/SKILL.md' if previous_path else marker
        before, after = fm_at(old, old_marker), fm_at(new, marker)
        if before and after and before.get('description') != after.get('description'):
            from audit_skill_update import frontmatter_identity
            accepted = review.get('acceptedFrontmatterSha256', {}).get(scope) == frontmatter_identity(after)
            has_locale_copy = _has_locale_copy(entry, scope)
            locale_ok = scope in locale_accepted_scopes
            add(marker, 'description-and-locales', 'info' if locale_ok else ('manual_review' if has_locale_copy or not accepted else 'info'), 'changed',
                '上游简介变化；旧双语及派生简介不得默认为仍然准确。 / Upstream description changed; old bilingual and derived summaries require review.',
                '人工复核中英文及 entry/catalog 镜像；不能自动翻译或仅改 pin。 / Review both locales and entry/catalog mirrors; do not merely bump the pin or invent translations.',
                {'oldDescription': before.get('description'), 'newDescription': after.get('description')})
    children = {c['id']: c for c in entry.get('children', [])}
    for child in metadata.get('spec', {}).get('collection', {}).get('children', []):
        item = children.get(child.get('identity', {}).get('id'))
        if not item:
            continue
        for locale, text in item.get('i18n', {}).items():
            mirror = child.get('presentation', {}).get('i18n', {}).get(locale, {})
            if text.get('shortDesc') is not None and text['shortDesc'] != mirror.get('summary'):
                add(item['path'], 'derived-locales', 'blocked', 'pre_existing',
                    f'{locale} 的 entry 与 catalog 简介不一致。 / {locale} entry/catalog summaries differ.',
                    '同步实际审核后的派生文案。 / Synchronize reviewed derived copy.')
    for item in children.values():
        locales = item.get('i18n', {})
        zh = locales.get('zh-CN', {}).get('shortDesc')
        en = locales.get('en-US', {}).get('shortDesc')
        if zh and en and zh == en:
            add(item['path'], 'translation-fallback', 'info', 'pre_existing',
                '中英简介相同，属于已有英文回退，未声称已翻译。 / Identical summaries are an existing English fallback, not a claimed translation.',
                '需要时人工翻译；不要把历史回退误报成本次新增。 / Translate when needed; do not mislabel historical fallback as newly introduced.')
    # A plugin's explicit version is authoritative only for that plugin, not for
    # every unrelated number or every child skill version.
    for path in ('.claude-plugin/plugin.json', '.codex-plugin/plugin.json'):
        if path not in trees[new]:
            continue
        try:
            before = json.loads(read(old, path) or b'{}').get('version')
            after = json.loads(read(new, path)).get('version')
        except (ValueError, AttributeError):
            add(path, 'declared-version', 'manual_review', 'unknown', '插件清单无法可靠解析。 / Plugin manifest is not reliably parseable.', '人工核实版本来源。 / Verify the version source manually.')
            continue
        if not isinstance(after, str) or not re.fullmatch(r'\d+\.\d+\.\d+', after):
            continue
        # A root plugin version does not define the version of a selected subtree.
        root_fm = fm_at(new, 'SKILL.md') or {}
        root_metadata = root_fm.get('metadata') if isinstance(root_fm.get('metadata'), dict) else {}
        canonical_skill_version = GENERATOR.normalize_version(root_fm.get('version') or root_metadata.get('version'))
        if canonical_skill_version != after and not entry.get('children') and not entry['source'].get('path') and entry.get('latestVersion') and entry['latestVersion'] != after:
            add(path, 'declared-version', 'manual_review', 'changed' if before != after else 'pre_existing',
                f'登记版本 {entry["latestVersion"]} 与插件明确版本 {after} 不一致。 / Registered version {entry["latestVersion"]} differs from explicit plugin version {after}.',
                '审核并同步 entry/release，不以任意数字猜版本。 / Review and synchronize entry/release; never infer versions from arbitrary numbers.')
        if before and before != after:
            for container_name, container in (('entry', entry), ('catalog', metadata)):
                def walk(value, keys=()):
                    if isinstance(value, dict):
                        for key, child in value.items():
                            yield from walk(child, (*keys, key))
                    elif isinstance(value, list):
                        for index, child in enumerate(value):
                            yield from walk(child, (*keys, str(index)))
                    elif isinstance(value, str) and any(k in keys for k in ('description', 'shortDesc', 'summary')):
                        yield keys, value
                for keys, text in walk(container):
                    if re.search(r'(?<![\d.])v?' + re.escape(str(before)) + r'(?![\d.])', text):
                        add(container_name + '/' + '/'.join(keys), 'version-copy', 'manual_review', 'changed',
                            f'文案仍含明确旧插件版本 {before}，目标为 {after}；语义需人工确认。 / Copy still mentions explicit old plugin version {before}; target is {after}; semantic review is required.',
                            '核实其确为版本叙述后同步双语；不替换普通数字。 / Update both locales only after confirming this is a version claim; do not replace arbitrary numbers.',
                            {'versionSource':path,'oldVersion':before,'newVersion':after})
    # Complete Git-object manifests, not GitHub's capped comparison file list.
    def installed(ref):
        selected = [previous_path] if previous_path and ref == old else scopes
        return {p: record for p, record in trees[ref].items()
                if any(not scope or p == scope or p.startswith(scope + '/') for scope in selected)}
    old_installed, new_installed = installed(old), installed(new)
    changed_paths = sorted(p for p in old_installed.keys() | new_installed.keys()
                           if old_installed.get(p) != new_installed.get(p))
    if changed_paths:
        sensitive = [p for p in changed_paths if re.search(r'(auth|cookie|permission|credential|secret|env|config|http|network)', PurePosixPath(p).name, re.I)
                     and (PurePosixPath(p).suffix.lower() in ('.py','.js','.ts','.sh','.json') or PurePosixPath(p).name.startswith('.env'))]
        add('.', 'installed-content-delta', 'info', 'changed',
            f'直接比较完整 Git 对象：安装范围 {len(changed_paths)} 个路径变化；不是 GitHub 截断的 compare 列表，也不是行为审核通过。 / Complete Git-object comparison: {len(changed_paths)} installed paths changed; not a truncated GitHub compare list or a behavioral approval.',
            '按最终 SHA 复审实际指令/代码差异；现有自动合并行为审核门禁保持不变。 / Review actual instructions/code at the final SHA; existing behavioral merge clearance is unchanged.',
            {'changedPaths':changed_paths, 'physicalAdded':sorted(new_installed.keys()-old_installed.keys()),
             'physicalRemoved':sorted(old_installed.keys()-new_installed.keys()),
             'modeChanges':[p for p in changed_paths if p in old_installed and p in new_installed and old_installed[p][0]!=new_installed[p][0]],
             'comparisonComplete':True})
        behavior_reviewed = set()
        behavior_error = None
        if sensitive and review.get('acceptedBehavioralSecurityReview'):
            try:
                if accept_behavioral_security_review(review, old, new):
                    behavior_reviewed = set(review['acceptedBehavioralSecurityReview']['reviewedPaths'])
            except AuditBlocked as error:
                behavior_error = str(error)
        if sensitive and set(sensitive) <= behavior_reviewed:
            add('.', 'authorization-config-network-review', 'info', 'changed',
                '授权/凭据/配置/网络相关命名的实现文件发生变化；已由绑定当前旧/新 pin 的只读行为专项复核逐项覆盖。不是安全认证。 / Authorization, credential, configuration or networking paths changed and are each covered by a read-only behavioral review bound to these exact pins. Not a security certification.',
                '该复核不跨 pin 继承；后续 pin 的同类变化需重新复核。 / The review does not carry to later pins.',
                {'changedPaths': sensitive,
                 'reviewDoc': review['acceptedBehavioralSecurityReview'].get('reviewDoc')})
        elif sensitive:
            add('.', 'authorization-config-network-review', 'manual_review', 'changed',
                '授权/凭据/配置/网络相关命名的实现文件发生变化；依赖哈希或普通元数据校验不能确认行为边界。这是保守人工复核提示，不是已证实漏洞。 / Implementation paths related by name to authorization, credentials, configuration or networking changed. Dependency hashes or metadata checks cannot establish behavioral bounds. This is a conservative review requirement, not a confirmed vulnerability.',
                '逐项检查凭据来源/保存、用户同意、网络端点与授权降级；另行记录真实最终 SHA 行为审核，不以依赖专项说明代替。 / Review credential access/storage, user consent, endpoints and authorization fallback; record genuine final-SHA behavioral review, not a dependency-only exception.',
                {'changedPaths':sensitive,
                 'unreviewedPaths':sorted(set(sensitive) - behavior_reviewed),
                 **({'behavioralReviewError': behavior_error} if behavior_error else {})})
    # Root tooling is reported separately from installed runtime dependencies.
    old_package, new_package = read(old, 'package.json'), read(new, 'package.json')
    if old_package != new_package and new_package:
        try:
            a, b = json.loads(old_package or b'{}'), json.loads(new_package)
            for category in ('dependencies', 'devDependencies', 'optionalDependencies', 'peerDependencies'):
                if a.get(category, {}) != b.get(category, {}):
                    add('package.json#' + category, 'dependency-context', 'info', 'changed',
                        f'根清单 {category} 变化；不据此推断所选技能的运行时需求。 / Root manifest {category} changed; this alone does not establish installed-skill runtime requirements.',
                        '依赖门禁仍按精确对象审核；区分开发工具和实际运行依赖。 / Retain exact-object dependency review; distinguish development tools from runtime requirements.',
                        {'old': a.get(category, {}), 'new': b.get(category, {}), 'rootInsideSelectedScope': '' in scopes})
        except (ValueError, AttributeError):
            pass  # The core dependency parser blocks malformed manifests.
    deduplicated = {}
    for row in rows:
        key = (row['id'], row['path'], row['gate'], row['state'], row['reason'])
        if key not in deduplicated:
            deduplicated[key] = row
        elif row.get('evidence') != deduplicated[key].get('evidence'):
            deduplicated[key].setdefault('additionalEvidence', []).append(row['evidence'])
    return list(deduplicated.values())



def candidate_consistency(entry, metadata, result, view):
    """Read-only candidate metadata checks, never permission to issue a receipt."""
    rows = []
    target = result['head']
    candidate = view.get('entry', {})
    sidecar = view.get('metadata', {})
    receipt = view.get('audit') or {}
    source = candidate.get('source', {})
    def add(path, gate, state, reason, evidence):
        rows.append(dict(id=entry['id'], path=path, oldRef=result['ref'], newRef=target,
            gate=gate, state=state, origin='derived' if gate in ('candidate-reviewed-ref','candidate-receipt-ref','candidate-receipt-scope') else 'unknown', basis='existing-pr-candidate@'+view['head'],
            reason=reason, evidence=evidence,
            repair='先解决主通知交付/真实审核阻碍，再重跑生成真实目标回执；不能只改 reviewedRef 或复制 source/scope 字段凑通过。 / Resolve primary notice-delivery and actual review blockers, then generate a genuine target receipt; never merely rebind reviewedRef or copy source/scope fields.'))
    valid = (candidate.get('id') == entry['id'] and source.get('kind') == 'git'
             and source.get('repoUrl') == entry['source']['repoUrl'] and source.get('ref') == target)
    if not valid:
        add('entry.json', 'candidate-source', 'blocked',
            '当前 PR 来源与可信 main 的待审来源不一致，不能用本次对象证明它。 / Candidate source differs from the trusted-main audit target; these objects cannot prove that candidate.', {'candidateSource':source})
        return rows, False
    reviewed = sidecar.get('governance', {}).get('compliance', {}).get('reviewedRef')
    if reviewed != target:
        add('catalog-metadata.v1.json#governance.compliance.reviewedRef', 'candidate-reviewed-ref', 'blocked',
            '目标已提升但人工/机器 reviewedRef 仍不对应目标；这是未签新回执的派生一致性错误。 / The target advanced but reviewedRef does not bind it; this is a derived consistency error while the target remains unsigned.',
            {'reviewedRef':reviewed,'requiredRef':target})
    receipt_source = receipt.get('source', {})
    if receipt_source.get('ref') != target:
        add('upstream-audit.v1.json#source.ref', 'candidate-receipt-ref', 'blocked',
            '保留的旧回执 source 不对应新目标，不能称为新 pin 审核通过。 / The retained old receipt source does not bind the new target; it is not a passing new-pin receipt.',
            {'receiptRef':receipt_source.get('ref'),'requiredRef':target})
    required_scope = sorted(c['path'] for c in candidate.get('children', [])) or [source.get('path', '')]
    actual_scope = sorted(receipt_source.get('paths') or [])
    if actual_scope != required_scope:
        add('upstream-audit.v1.json#source.paths', 'candidate-receipt-scope', 'blocked',
            f'旧回执范围 {len(actual_scope)} 不覆盖当前登记 {len(required_scope)}；不能靠扩写 scope 假造复审。 / Receipt scope {len(actual_scope)} does not cover current declared scope {len(required_scope)}; editing scope is not a genuine re-audit.',
            {'receiptPaths':actual_scope,'requiredPaths':required_scope})
    for check in view.get('checks', []):
        if check.get('conclusion') not in ('success', 'skipped', 'neutral') or check.get('status') != 'completed':
            add('PR#'+str(view.get('number'))+'/'+check.get('name','?'), 'candidate-live-check',
                'blocked' if check.get('status') == 'completed' else 'not_checked',
                '当前 PR 精确 head 的实时检查结果；不是 main 重放结果，也不由本报告认定其余检查通过。 / Live check result for the exact candidate head, not a trusted-main replay or proof that other checks passed.', check)
    return rows, True

def render_findings(rows):
    def cell(value):
        return str(value).replace('|', '\\|').replace('\n', '<br>')
    out = ['| 技能/路径 / Skill/path | 精确旧→新 pin / Exact pins | 门槛 / Gate | 状态/来源 / State/origin | 原因及证据 / Reason/evidence | 修法 / Repair |', '|---|---|---|---|---|---|']
    for row in rows:
        evidence = json.dumps(row.get('evidence', {}), ensure_ascii=False, sort_keys=True)
        out.append('| ' + ' | '.join(cell(v) for v in (
            ('[' + row['id'] + '/' + row['path'] + '](' + row['sourceUrl'] + ')') if row.get('sourceUrl') else row['id'] + '/' + row['path'], row['oldRef'] + ' → ' + row['newRef'], row['gate'],
            STATE.get(row['state'], row['state']) + '; ' + ORIGIN.get(row['origin'], row['origin']) + '; ' + row.get('basis','trusted-main-replay / 对可信main重放'),
            row['reason'] + (' ' + evidence if evidence != '{}' else ''), row['repair'])) + ' |')
    return '\n'.join(out)
