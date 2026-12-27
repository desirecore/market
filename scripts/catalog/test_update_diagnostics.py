"""Real local Git fixtures; no upstream execution, network, or live issue writes."""
import copy
import json
from unittest.mock import patch
import pytest
from audit_skill_update import audit_snapshots, AuditBlocked
from update_diagnostics import inspect_snapshots, mit_grant, render_findings
from unhealthy_report import managed_body, sync_plan, render, START, END
from check_upstream_health import render_markdown


@pytest.fixture
def case():
    from test_audit_skill_update import AuditTests
    item = AuditTests()
    item.setUp()
    yield item
    item.tearDown()


def baseline(c):
    c.old = c.commit()
    c.entry['source']['ref'] = c.old
    c.metadata['provenance']['content']['ref'] = c.old
    c.metadata['governance']['compliance']['reviewedRef'] = c.old


def findings(c):
    new = c.commit()
    return inspect_snapshots(c.repo,c.entry,c.metadata,{'ref':c.old,'head':new})


def test_full_mit_is_recognized_across_wrapping(case):
    assert mit_grant(case.mit.encode())
    assert not mit_grant(b'license: MIT\n')


def test_root_notice_does_not_prove_selected_delivery(case):
    (case.repo/'skills/sample/LICENSE').unlink()
    baseline(case)
    case.write('skills/sample/scripts/tool.py','new')
    with pytest.raises(AuditBlocked) as blocked:
        case.audit()
    row=next(r for r in blocked.value.findings if r['gate']=='installed-project-notice')
    assert row['origin']=='pre_existing'
    assert not row['evidence']['requiredNoticeInsideScope']
    assert row['oldRef']==case.old
    assert row['newRef']!=case.old


def test_vendor_license_cannot_replace_project_notice(case):
    (case.repo/'skills/sample/LICENSE').unlink()
    case.write('skills/sample/vendor/LICENSE',case.mit.replace('DesireCore','Different Holder'))
    baseline(case)
    case.write('skills/sample/scripts/tool.py','new')
    assert any(r['gate']=='installed-project-notice' for r in findings(case))


def test_full_readme_notice_is_valid_without_license_filename(case):
    (case.repo/'skills/sample/LICENSE').unlink()
    case.write('skills/sample/README.md','# Instructions\n\n'+case.mit)
    baseline(case)
    case.write('skills/sample/scripts/tool.py','new')
    _,_,receipt=case.audit()
    assert receipt['source']['ref']!=case.old


def test_spdx_frontmatter_is_not_full_mit_notice(case):
    (case.repo/'skills/sample/LICENSE').unlink()
    path='skills/sample/SKILL.md'
    case.write(path,(case.repo/path).read_text().replace('version:','license: MIT\nversion:'))
    baseline(case)
    case.write('skills/sample/scripts/tool.py','new')
    assert any(r['gate']=='installed-project-notice' for r in findings(case))


def test_unchanged_weak_readme_exception_is_not_inherited(case):
    case.write('README.md','License: MIT; manually accepted only at old pin\n')
    case.metadata['governance']['license']['evidencePath']='README.md'
    case.metadata['governance']['compliance']['licenseEvidencePath']='README.md'
    baseline(case)
    case.write('skills/sample/scripts/tool.py','new')
    row=next(r for r in findings(case) if r['gate']=='pin-bound-license-exception')
    assert row['state']=='manual_review'
    assert row['evidence']['oldSha256']==row['evidence']['newSha256']


def test_data_only_new_pin_still_cannot_expand_license_exception(case):
    case.write('README.md','MIT')
    case.metadata['governance']['license']['evidencePath']='README.md'
    case.metadata['governance']['compliance']['licenseEvidencePath']='README.md'
    baseline(case)
    case.write('skills/sample/feed.json','{"data":"only"}')
    with pytest.raises(AuditBlocked,match='pin-bound-license-exception'):
        case.audit()


def test_notice_delivery_regression_is_introduced_not_historical(case):
    (case.repo/'skills/sample/LICENSE').unlink()
    row=next(r for r in findings(case) if r['gate']=='installed-project-notice')
    assert row['origin']=='introduced'


def test_rediscovery_is_not_new_physical_skill_and_failfast_is_explicit(case):
    case.entry['children']=[{'id':'sample','path':'skills/sample'}]
    marker='skills/in-progress/software-factory/SKILL.md'
    case.write(marker,'---\nname: software-factory\ndescription: Invalid: YAML\n---\nUnchanged body\n')
    baseline(case)
    case.write(marker,'---\nname: software-factory\ndescription: "Invalid: YAML"\n---\nUnchanged body\n')
    case.write('skills/sample/SKILL.md','---\nname: sample\ndescription: Delegate with fresh context\n---\nBody\n')
    case.write('package.json',json.dumps({'devDependencies':{'yaml':'^2.9.1'}}))
    with pytest.raises(AuditBlocked,match='合集成员') as blocked:
        case.audit()
    rows=blocked.value.findings
    inventory=next(r for r in rows if r['gate']=='collection-inventory')
    assert inventory['evidence']['physicalAdded']==[]
    assert inventory['evidence']['physicalRemoved']==[]
    assert inventory['evidence']['rediscovered']==[marker]
    assert next(r for r in rows if r['gate']=='collection-members')['origin']=='pre_existing'
    assert any(r['gate']=='description-and-locales' for r in rows)
    assert any(r['gate']=='remaining-pipeline' and r['state']=='not_checked' for r in rows)
    dependency=next(r for r in rows if r['gate']=='dependency-context')
    assert dependency['path']=='package.json#devDependencies'
    assert dependency['evidence']['rootInsideSelectedScope'] is False


def test_version_prose_only_flags_proven_old_plugin_version(case):
    case.write('.claude-plugin/plugin.json','{"version":"0.6.17"}')
    case.entry['i18n']={'zh-CN':{'shortDesc':'插件 v0.6.17，2026 年，26 个技能'},'en-US':{'shortDesc':'26 skills in 2026'}}
    baseline(case)
    case.write('.claude-plugin/plugin.json','{"version":"0.6.18"}')
    rows=findings(case)
    copies=[r for r in rows if r['gate']=='version-copy']
    assert len(copies)==1
    assert 'zh-CN' in copies[0]['path']
    assert copies[0]['state']=='manual_review'


def test_arbitrary_numbers_are_not_version_sources(case):
    case.entry['i18n']={'en-US':{'shortDesc':'26 skills in 2026; Python 3.12'}}
    case.write('skills/sample/scripts/tool.py','new')
    assert not any(r['gate'].startswith('version') for r in findings(case))


def test_derived_locale_mismatch_is_precise(case):
    case.entry['children']=[{'id':'sample','path':'skills/sample','i18n':{'zh-CN':{'shortDesc':'已审核中文'}}}]
    case.metadata['spec']={'collection':{'children':[{'identity':{'id':'sample'},'presentation':{'i18n':{'zh-CN':{'summary':'旧中文'}}}}]}}
    case.write('skills/sample/scripts/tool.py','new')
    row=next(r for r in findings(case) if r['gate']=='derived-locales')
    assert row['path']=='skills/sample'
    assert row['origin']=='pre_existing'


def test_identical_bilingual_fallback_is_info_not_new_failure(case):
    case.entry['children']=[{'id':'sample','path':'skills/sample','i18n':{'zh-CN':{'shortDesc':'Fixture'},'en-US':{'shortDesc':'Fixture'}}}]
    case.write('skills/sample/scripts/tool.py','new')
    row=next(r for r in findings(case) if r['gate']=='translation-fallback')
    assert row['state']=='info' and row['origin']=='pre_existing'


@pytest.mark.parametrize('error_type',[ValueError,TypeError,KeyError,AttributeError])
def test_unparseable_diagnostics_fail_closed_not_passed(case,error_type):
    case.write('skills/sample/scripts/tool.py','new')
    with patch('update_diagnostics.inspect_snapshots',side_effect=error_type('unavailable')):
        with pytest.raises(AuditBlocked) as blocked:
            case.audit()
    assert blocked.value.findings[0]['state']=='not_checked'


def test_bilingual_table_preserves_refs_and_escapes_untrusted_cells(case):
    (case.repo/'skills/sample/LICENSE').unlink()
    rows=findings(case)
    rows[0]['reason']='中文 | English\nline'
    text=render_findings(rows)
    assert '精确旧→新 pin / Exact pins' in text
    assert case.old in text and rows[0]['newRef'] in text
    assert '\\|' in text and '<br>' in text


@pytest.mark.parametrize('actionable,complete,initial,expected',[
    (True,True,'closed','open'),(False,True,'open','closed'),
    (False,False,'open',None),(True,True,'open',None)])
def test_issue_lifecycle_no_comment_operations(actionable,complete,initial,expected):
    report='当前 / Current'
    issue={'state':initial,'body':managed_body('',report)}
    result=sync_plan(issue,report,actionable,complete)
    assert result.get('state')==expected
    assert 'body' not in result
    assert 'comment' not in result


def test_first_issue_adoption_preserves_manual_bilingual_content_and_markers():
    previous='_Updated by [Upstream Health](https://example.invalid/run)._\n\n手动中文 / Manual English\n<!-- existing -->'
    merged=managed_body(previous,'新报告 / New report')
    assert previous in merged
    assert '历史快照，非当前结果 / Previous snapshot' in merged
    assert merged.count(START)==1 and merged.count(END)==1
    assert managed_body(merged,'新报告 / New report')==merged


def test_managed_issue_edit_preserves_human_prefix_suffix():
    previous='维护者说明 / Maintainer note\n'+START+'\nold\n'+END+'\n<!-- keep -->'
    result=managed_body(previous,'新 / New')
    assert result.startswith('维护者说明 / Maintainer note\n')
    assert result.endswith('\n<!-- keep -->')
    assert 'old' not in result


def test_no_timestamp_churn_and_incomplete_report_never_resolves():
    health=[{'id':'x','kind':'skill','url':'https://github.com/example/x','ref':'a'*40,'head':'a'*40,'issues':[{'status':'ok','detail':'ok'}]}]
    text,active=render(health,[],[],True)
    assert active is False
    assert render(health,[],[],True)==(text,active)
    assert render(health,[],[],False)[1] is True
    assert '状态 / State' in text


def test_health_reason_and_action_are_bilingual_without_changing_data():
    data=[{'id':'sample','kind':'skill','url':'https://github.com/example/x','ref':'a'*40,'head':'b'*40,'issues':[{'status':'upstream-path-change','detail':"source.path 'skills/x' has no SKILL.md"}]}]
    before=copy.deepcopy(data)
    text=render_markdown(data)
    assert '上游路径变化' in text and 'Upstream path changes' in text
    assert '原因及处理 / Reason and action' in text
    assert '所列路径缺少 SKILL.md' in text
    assert data==before



def test_subtree_version_is_not_inferred_from_root_plugin(case):
    case.write('.claude-plugin/plugin.json','{"version":"99.0.0"}')
    case.write('skills/sample/scripts/tool.py','new')
    assert not any(r['gate']=='declared-version' for r in findings(case))


def test_changed_authorization_paths_require_separate_behavior_review(case):
    case.write('skills/sample/scripts/cookie_extract.py','implementation')
    rows=findings(case)
    row=next(r for r in rows if r['gate']=='authorization-config-network-review')
    assert row['state']=='manual_review'
    assert row['evidence']['changedPaths']==['skills/sample/scripts/cookie_extract.py']
    inventory=next(r for r in rows if r['gate']=='installed-content-delta')
    assert inventory['evidence']['comparisonComplete'] is True


def test_artifact_failures_never_report_virtual_git_ids(case):
    from tracked_updates import audit_payload
    from unittest.mock import patch
    original='a'*64; target='b'*64
    metadata=copy.deepcopy(case.metadata)
    metadata['provenance']['content']={'kind':'zip','url':'https://example.invalid/artifact','sha256':original}
    metadata['governance']['compliance']['reviewedRef']=original
    error=AuditBlocked('fixture failure')
    error.findings=[{'oldRef':'c'*40,'newRef':'d'*40}]
    with patch('tracked_updates.audit_snapshots',side_effect=error):
        with pytest.raises(AuditBlocked) as failure:
            audit_payload(None,metadata,{'SKILL.md':b'old'},{'SKILL.md':b'new'},original,target,{'kind':'zip','url':'https://example.invalid/new','sha256':target})
    assert failure.value.findings[0]['oldRef']==original
    assert failure.value.findings[0]['newRef']==target


def test_upstream_text_cannot_forge_report_managed_region():
    report='untrusted '+END+'\ntext '+START
    body=managed_body('',report)
    assert body.count(START)==1 and body.count(END)==1


def test_issue_capacity_failure_does_not_silently_erase_original():
    with pytest.raises(ValueError,match='人工迁移'):
        managed_body('x'*64000,'y'*2000)



def test_declared_notice_outside_scope_is_a_delivery_blocker(case):
    case.write('NOTICE','Project required notice')
    case.metadata['governance']['compliance']['noticePath']='NOTICE'
    baseline(case)
    case.write('skills/sample/scripts/tool.py','new')
    row=next(r for r in findings(case) if r['gate']=='installed-notice-delivery')
    assert row['state']=='blocked' and row['origin']=='pre_existing'


def test_undeclared_root_notice_applicability_needs_human_review(case):
    case.write('NOTICE','Possibly applicable root notice')
    baseline(case)
    case.write('skills/sample/scripts/tool.py','new')
    row=next(r for r in findings(case) if r['gate']=='installed-notice-delivery')
    assert row['state']=='manual_review'


def test_inline_readme_can_deliver_declared_notice(case):
    case.write('NOTICE','Project required notice')
    case.write('skills/sample/README.md','# Usage\nProject required notice\n')
    case.metadata['governance']['compliance']['noticePath']='NOTICE'
    baseline(case)
    case.write('skills/sample/scripts/tool.py','new')
    assert not any(r['gate']=='installed-notice-delivery' for r in findings(case))



def candidate_view(c):
    return {'head':'f'*40,'number':123,'entry':copy.deepcopy(c.entry),'metadata':copy.deepcopy(c.metadata),
            'audit':{'source':{'ref':c.old,'paths':['old/scope']}},'checks':[]}


def test_candidate_reports_three_receipt_errors_as_derived_not_new_license_changes(case):
    from update_diagnostics import candidate_consistency
    result={'ref':case.old,'head':'b'*40}
    view=candidate_view(case);view['entry']['source']['ref']=result['head']
    rows,valid=candidate_consistency(case.entry,case.metadata,result,view)
    assert valid
    assert {r['gate'] for r in rows}=={'candidate-reviewed-ref','candidate-receipt-ref','candidate-receipt-scope'}
    assert all(r['origin']=='derived' for r in rows)
    assert all(r['basis']=='existing-pr-candidate@'+'f'*40 for r in rows)
    assert rows[0]['evidence']['reviewedRef']==case.old


def test_correct_candidate_receipt_is_not_reported_as_old_main_error(case):
    from update_diagnostics import candidate_consistency
    result={'ref':case.old,'head':'b'*40}
    view=candidate_view(case);view['entry']['source']['ref']=result['head']
    view['metadata']['governance']['compliance']['reviewedRef']=result['head']
    view['audit']['source']={'ref':result['head'],'paths':['skills/sample']}
    assert candidate_consistency(case.entry,case.metadata,result,view)==([],True)


def test_candidate_cannot_repoint_static_proof_to_untrusted_source(case):
    from update_diagnostics import candidate_consistency
    result={'ref':case.old,'head':'b'*40}
    view=candidate_view(case);view['entry']['source'].update(ref=result['head'],repoUrl='https://github.com/other/source.git')
    rows,valid=candidate_consistency(case.entry,case.metadata,result,view)
    assert not valid and rows[0]['gate']=='candidate-source'


def test_live_check_failure_is_not_misclassified_as_receipt_derivative(case):
    from update_diagnostics import candidate_consistency
    result={'ref':case.old,'head':'b'*40}
    view=candidate_view(case);view['entry']['source']['ref']=result['head']
    view['checks']=[{'name':'validate','status':'completed','conclusion':'failure','details_url':'https://github.com/example/check'}]
    rows,_=candidate_consistency(case.entry,case.metadata,result,view)
    check=next(r for r in rows if r['gate']=='candidate-live-check')
    assert check['origin']=='unknown'
    assert check['evidence']['conclusion']=='failure'


def _client_attach_review(case, new, scopes, notice_sha):
    return {
        'schemaVersion': 1,
        'reviewedBy': 'mashagua',
        'reviewedAt': '2026-11-27',
        'notes': 'Install-copy readback of verified client root-notice attach for this pin.',
        'acceptedClientAttachedNotices': {
            'sourceRef': new,
            'clientCommit': '85fba4abf4c60c5704557b2c76568a3da3323967',
            'clientTree': '4e38063a01a6d8b9e7b7fc549bbc2716b7d45a81',
            'observedAt': '2026-11-26T16:04:23Z',
            'noticeRootPath': 'LICENSE',
            'noticeSha256': notice_sha,
            'scopes': [
                {'path': path, 'attached': [
                    {'name': 'LICENSE', 'sourceName': 'LICENSE', 'sha256': notice_sha},
                ]}
                for path in scopes
            ],
        },
    }


def test_client_attached_notice_readback_is_info_not_blocked(case):
    import hashlib
    (case.repo/'skills/sample/LICENSE').unlink()
    baseline(case)
    case.write('skills/sample/scripts/tool.py','new')
    new = case.commit()
    notice_sha = hashlib.sha256((case.repo/'LICENSE').read_bytes()).hexdigest()
    review = _client_attach_review(case, new, ['skills/sample'], notice_sha)
    rows = inspect_snapshots(case.repo, case.entry, case.metadata, {'ref': case.old, 'head': new}, review)
    row = next(r for r in rows if r['gate']=='installed-project-notice')
    assert row['state']=='info'
    assert row['evidence']['clientCommit']=='85fba4abf4c60c5704557b2c76568a3da3323967'
    assert not any(r['gate']=='installed-project-notice' and r['state']=='blocked' for r in rows)
    _,_,receipt = audit_snapshots(case.repo, case.entry, case.metadata, {'ref': case.old, 'head': new},
                                  '2026-10-31T01:02:03Z', special_review=review)
    assert receipt['source']['ref']==new


def test_collection_client_cannot_attest_standalone_notice(case):
    import hashlib
    (case.repo/'skills/sample/LICENSE').unlink()
    baseline(case)
    case.write('skills/sample/scripts/tool.py', 'new')
    new = case.commit()
    notice_sha = hashlib.sha256((case.repo/'LICENSE').read_bytes()).hexdigest()
    review = _client_attach_review(case, new, ['skills/sample'], notice_sha)
    review['acceptedClientAttachedNotices'].update(
        clientCommit='28128a15b3abd76e1529b983ca8a921bdfe9ff30',
        clientTree='e8c1321e6a098eb905f4646b2027bc7b2259ca6b')
    rows = inspect_snapshots(case.repo, case.entry, case.metadata, {'ref': case.old, 'head': new}, review)
    assert any(r['gate']=='client-attached-notice' and r['state']=='blocked' for r in rows)
    assert any(r['gate']=='installed-project-notice' and r['state']=='blocked' for r in rows)


def test_wrong_pin_client_attach_review_does_not_deliver(case):
    import hashlib
    (case.repo/'skills/sample/LICENSE').unlink()
    baseline(case)
    case.write('skills/sample/scripts/tool.py','new')
    new = case.commit()
    notice_sha = hashlib.sha256((case.repo/'LICENSE').read_bytes()).hexdigest()
    review = _client_attach_review(case, case.old, ['skills/sample'], notice_sha)
    rows = inspect_snapshots(case.repo, case.entry, case.metadata, {'ref': case.old, 'head': new}, review)
    assert any(r['gate']=='client-attached-notice' and r['state']=='blocked' for r in rows)
    assert any(r['gate']=='installed-project-notice' and r['state']=='blocked' for r in rows)
    with pytest.raises(AuditBlocked):
        audit_snapshots(case.repo, case.entry, case.metadata, {'ref': case.old, 'head': new},
                        '2026-10-31T01:02:03Z', special_review=review)


def _updated_short_descs():
    return {
        'en-US': 'Delegates work to fresh-context background subagents and records dated knowledge in an agreed wiki for later sessions.',
        'zh-CN': '将工作委派给新上下文后台子 Agent，并把有日期的知识写入约定 wiki，供后续会话续接。',
    }


def _description_locale_case(case, short_descs):
    from audit_skill_update import GENERATOR, frontmatter_identity, _text_sha256
    old_en = 'Acts as a chief of staff in one long session, co-ordinating subagents toward a long-running goal.'
    old_zh = '旧的中文简介：在单个长会话中统筹子 Agent。'
    case.entry = {
        'id': 'collection',
        'latestVersion': '1.0.0',
        'source': {'kind': 'git', 'repoUrl': 'https://github.com/example/sample.git', 'ref': case.old},
        'children': [{'id': 'sample', 'path': 'skills/sample', 'version': '1.0.0', 'i18n': {
            'zh-CN': {'shortDesc': old_zh},
            'en-US': {'shortDesc': old_en},
        }}],
    }
    case.metadata['identity'] = {'kind': 'skill', 'id': 'collection'}
    case.metadata['provenance']['content'] = {'kind': 'git', 'url': case.entry['source']['repoUrl'], 'ref': case.old}
    case.metadata['spec'] = {'collection': {'children': [{
        'identity': {'kind': 'skill', 'id': 'sample', 'parentId': 'collection'},
        'path': 'skills/sample',
        'presentation': {'defaultLocale': 'en-US', 'i18n': {
            'en-US': {'name': 'sample', 'summary': old_en},
            'zh-CN': {'name': 'sample', 'summary': old_zh},
        }, 'tags': []},
        'release': {'state': 'unknown'},
    }]}}
    case.entry['source']['ref'] = case.old
    case.metadata['provenance']['content']['ref'] = case.old
    case.metadata['governance']['compliance']['reviewedRef'] = case.old
    new_description = 'Delegate the work to fresh subagents and remember what it taught you in a dated wiki, so the next session picks up the thread.'
    case.write('skills/sample/SKILL.md', (case.repo/'skills/sample/SKILL.md').read_text().replace('description: Fixture', f'description: {new_description}'))
    case.entry['children'][0]['i18n']['en-US']['shortDesc'] = short_descs['en-US']
    case.entry['children'][0]['i18n']['zh-CN']['shortDesc'] = short_descs['zh-CN']
    i18n = case.metadata['spec']['collection']['children'][0]['presentation']['i18n']
    i18n['en-US']['summary'] = short_descs['en-US']
    i18n['zh-CN']['summary'] = short_descs['zh-CN']
    new = case.commit()
    fm = GENERATOR.skill_frontmatter(case.repo, 'skills/sample/SKILL.md', new)
    review = {
        'schemaVersion': 1,
        'reviewedBy': 'mashagua',
        'reviewedAt': '2026-11-27',
        'notes': 'Reviewed bilingual listing copy against the new upstream description for this pin.',
        'acceptedFrontmatterSha256': {'skills/sample': frontmatter_identity(fm)},
        'acceptedDescriptionAndLocales': {
            'fromRef': case.old,
            'toRef': new,
            'files': [{
                'path': 'skills/sample',
                'oldDescription': 'Fixture',
                'newDescription': fm['description'],
                'newFrontmatterSha256': frontmatter_identity(fm),
                'locales': {
                    locale: {
                        'shortDesc': text,
                        'sha256': _text_sha256(text),
                        'previousShortDesc': {'en-US': old_en, 'zh-CN': old_zh}[locale],
                    }
                    for locale, text in short_descs.items()
                },
            }],
        },
    }
    return new, fm, review


def test_description_locale_review_is_info_not_manual(case):
    new, fm, review = _description_locale_case(case, _updated_short_descs())
    rows = inspect_snapshots(case.repo, case.entry, case.metadata, {'ref': case.old, 'head': new}, review)
    row = next(r for r in rows if r['gate']=='description-and-locales')
    assert row['state']=='info'
    assert not any(r['gate']=='description-and-locales-review' and r['state']=='blocked' for r in rows)
    _,_,receipt = audit_snapshots(case.repo, case.entry, case.metadata, {'ref': case.old, 'head': new},
                                  '2026-10-31T01:02:03Z', special_review=review)
    assert receipt['source']['ref']==new


def test_wrong_pin_description_locale_review_does_not_pass(case):
    new, fm, review = _description_locale_case(case, _updated_short_descs())
    review['acceptedDescriptionAndLocales']['toRef'] = case.old
    rows = inspect_snapshots(case.repo, case.entry, case.metadata, {'ref': case.old, 'head': new}, review)
    assert any(r['gate']=='description-and-locales-review' and r['state']=='blocked' for r in rows)
    assert any(r['gate']=='description-and-locales' and r['state']=='manual_review' for r in rows)
    with pytest.raises(AuditBlocked):
        audit_snapshots(case.repo, case.entry, case.metadata, {'ref': case.old, 'head': new},
                        '2026-10-31T01:02:03Z', special_review=review)


def test_stale_short_desc_description_locale_review_does_not_pass(case):
    stale = {
        'en-US': 'Acts as a chief of staff in one long session, co-ordinating subagents toward a long-running goal.',
        'zh-CN': '将工作委派给新上下文后台子 Agent，并把有日期的知识写入约定 wiki，供后续会话续接。',
    }
    new, fm, review = _description_locale_case(case, stale)
    rows = inspect_snapshots(case.repo, case.entry, case.metadata, {'ref': case.old, 'head': new}, review)
    assert any(r['gate']=='description-and-locales-review' and r['state']=='blocked' for r in rows)
    assert any(r['gate']=='description-and-locales' and r['state']=='manual_review' for r in rows)
    with pytest.raises(AuditBlocked):
        audit_snapshots(case.repo, case.entry, case.metadata, {'ref': case.old, 'head': new},
                        '2026-10-31T01:02:03Z', special_review=review)


def test_single_path_install_ignores_unrelated_monorepo_files(case):
    # Many files outside the selected path must not exhaust the diagnostic budget.
    unrelated = case.repo/'packages/huge'
    unrelated.mkdir(parents=True)
    for index in range(20001):
        (unrelated/f'f{index}.txt').write_text('')
    baseline(case)
    case.write('skills/sample/scripts/tool.py','new')
    rows=findings(case)
    assert not any(r['gate']=='independent-static-diagnostics' for r in rows)
    delta=next(r for r in rows if r['gate']=='installed-content-delta')
    assert delta['evidence']['changedPaths']==['skills/sample/scripts/tool.py']


def test_single_path_install_still_reads_root_and_plugin_evidence(case):
    case.write('NOTICE','Possibly applicable root notice')
    baseline(case)
    case.write('skills/sample/scripts/tool.py','new')
    row=next(r for r in findings(case) if r['gate']=='installed-notice-delivery')
    assert row['state']=='manual_review'


def _malformed_fixture(case, marker):
    case.entry['children']=[{'id':'sample','path':'skills/sample'}]
    case.write(marker,'---\nname: broken\ndescription: Invalid: YAML\n---\nBody\n')


def test_preexisting_malformed_fixture_outside_members_is_info(case):
    marker='tools/format-check/tests/bad-skill/SKILL.md'
    _malformed_fixture(case, marker)
    baseline(case)
    case.write('skills/sample/scripts/tool.py','new')
    row=next(r for r in findings(case) if r['gate']=='frontmatter-parse')
    assert row['state']=='info' and row['origin']=='pre_existing'
    assert row['evidence']['insideMemberScope'] is False


def test_new_malformed_skill_outside_members_still_blocks(case):
    case.entry['children']=[{'id':'sample','path':'skills/sample'}]
    case.write('tools/format-check/tests/bad-skill/SKILL.md','---\nname: broken\ndescription: Invalid: YAML\n---\nBody\n')
    row=next(r for r in findings(case) if r['gate']=='frontmatter-parse')
    assert row['state']=='blocked' and row['origin']=='introduced'


def test_preexisting_malformed_skill_inside_member_still_blocks(case):
    marker='skills/sample/nested/SKILL.md'
    _malformed_fixture(case, marker)
    baseline(case)
    case.write('skills/sample/scripts/tool.py','new')
    row=next(r for r in findings(case) if r['gate']=='frontmatter-parse')
    assert row['state']=='blocked'
    assert row['evidence']['insideMemberScope'] is True


def _behavior_review(old, new, paths):
    return {'schemaVersion': 1, 'reviewedBy': 'mashagua', 'reviewedAt': '2026-12-05',
            'notes': 'Read-only behavioral review of the exact delta.',
            'acceptedBehavioralSecurityReview': {
                'fromRef': old, 'toRef': new,
                'reviewDoc': 'docs/reviews/sample-behavior.md', 'reviewedPaths': paths}}


def test_bound_behavior_review_covering_all_sensitive_paths_is_info(case):
    case.write('skills/sample/scripts/cookie_extract.py','implementation')
    new=case.commit()
    review=_behavior_review(case.old, new, ['skills/sample/scripts/cookie_extract.py'])
    rows=inspect_snapshots(case.repo,case.entry,case.metadata,{'ref':case.old,'head':new},review)
    row=next(r for r in rows if r['gate']=='authorization-config-network-review')
    assert row['state']=='info'
    assert row['evidence']['reviewDoc']=='docs/reviews/sample-behavior.md'


def test_behavior_review_missing_a_sensitive_path_stays_manual(case):
    case.write('skills/sample/scripts/cookie_extract.py','implementation')
    case.write('skills/sample/scripts/auth_safety.py','implementation')
    new=case.commit()
    review=_behavior_review(case.old, new, ['skills/sample/scripts/cookie_extract.py'])
    rows=inspect_snapshots(case.repo,case.entry,case.metadata,{'ref':case.old,'head':new},review)
    row=next(r for r in rows if r['gate']=='authorization-config-network-review')
    assert row['state']=='manual_review'
    assert row['evidence']['unreviewedPaths']==['skills/sample/scripts/auth_safety.py']


def test_behavior_review_for_another_pin_stays_manual(case):
    case.write('skills/sample/scripts/cookie_extract.py','implementation')
    new=case.commit()
    review=_behavior_review(case.old, case.old, ['skills/sample/scripts/cookie_extract.py'])
    rows=inspect_snapshots(case.repo,case.entry,case.metadata,{'ref':case.old,'head':new},review)
    row=next(r for r in rows if r['gate']=='authorization-config-network-review')
    assert row['state']=='manual_review'
    assert '不可跨版本继承' in row['evidence']['behavioralReviewError']


def _collection_notice_case(case):
    import hashlib
    (case.repo/'skills/sample/LICENSE').unlink()
    case.write('NOTICE','Project required notice\n')
    case.entry['children']=[{'id':'sample','path':'skills/sample'}]
    case.metadata['governance']['compliance']['noticePath']='NOTICE'
    baseline(case)
    case.write('skills/sample/scripts/tool.py','new')
    new=case.commit()
    license_sha=hashlib.sha256((case.repo/'LICENSE').read_bytes()).hexdigest()
    notice_sha=hashlib.sha256((case.repo/'NOTICE').read_bytes()).hexdigest()
    review=_client_attach_review(case, new, ['skills/sample'], license_sha)
    review['acceptedClientAttachedNotices'].update(
        clientCommit='28128a15b3abd76e1529b983ca8a921bdfe9ff30',
        clientTree='e8c1321e6a098eb905f4646b2027bc7b2259ca6b')
    return new, review, notice_sha


def test_collection_readback_of_root_notice_delivers_it(case):
    new, review, notice_sha = _collection_notice_case(case)
    review['acceptedClientAttachedNotices']['scopes'][0]['attached'].append(
        {'name':'NOTICE','sourceName':'NOTICE','sha256':notice_sha})
    rows=inspect_snapshots(case.repo,case.entry,case.metadata,{'ref':case.old,'head':new},review)
    row=next(r for r in rows if r['gate']=='installed-notice-delivery')
    assert row['state']=='info'
    assert row['evidence']['requiredNoticeSha256']==notice_sha
    assert row['evidence']['clientCommit']=='28128a15b3abd76e1529b983ca8a921bdfe9ff30'


def test_collection_readback_without_notice_still_blocks(case):
    new, review, _ = _collection_notice_case(case)
    rows=inspect_snapshots(case.repo,case.entry,case.metadata,{'ref':case.old,'head':new},review)
    row=next(r for r in rows if r['gate']=='installed-notice-delivery')
    assert row['state']=='blocked'


def test_collection_readback_with_stale_notice_hash_still_blocks(case):
    new, review, _ = _collection_notice_case(case)
    review['acceptedClientAttachedNotices']['scopes'][0]['attached'].append(
        {'name':'NOTICE','sourceName':'NOTICE','sha256':'0'*64})
    rows=inspect_snapshots(case.repo,case.entry,case.metadata,{'ref':case.old,'head':new},review)
    row=next(r for r in rows if r['gate']=='installed-notice-delivery')
    assert row['state']=='blocked'


def test_standalone_readback_cannot_claim_root_notice_delivery(case):
    import hashlib
    (case.repo/'skills/sample/LICENSE').unlink()
    case.write('NOTICE','Project required notice\n')
    case.metadata['governance']['compliance']['noticePath']='NOTICE'
    baseline(case)
    case.write('skills/sample/scripts/tool.py','new')
    new=case.commit()
    license_sha=hashlib.sha256((case.repo/'LICENSE').read_bytes()).hexdigest()
    notice_sha=hashlib.sha256((case.repo/'NOTICE').read_bytes()).hexdigest()
    review=_client_attach_review(case, new, ['skills/sample'], license_sha)
    review['acceptedClientAttachedNotices']['scopes'][0]['attached'].append(
        {'name':'NOTICE','sourceName':'NOTICE','sha256':notice_sha})
    rows=inspect_snapshots(case.repo,case.entry,case.metadata,{'ref':case.old,'head':new},review)
    row=next(r for r in rows if r['gate']=='installed-notice-delivery')
    assert row['state']=='blocked'


@pytest.mark.parametrize('variant', [
    'exact', 'carry-forward', 'carry-forward-changed-notice', 'carry-forward-colliding-notice',
    'carry-forward-missing-floor', 'old-client', 'wrong-client-tree', 'wrong-release',
    'missing-notice', 'wrong-notice-hash', 'wrong-license-hash', 'wrong-pin',
    'wrong-scope', 'wrong-name', 'undeclared', 'different-declaration',
    'missing-floor', 'old-floor', 'unverified-floor', 'mismatched-floor', 'prerelease-floor',
])
def test_standalone_dual_attached_notices_require_exact_readback(case, variant):
    import hashlib

    (case.repo/'skills/sample/LICENSE').unlink()
    case.write('NOTICE', 'Project NOTICE')
    case.write('NOTICE.other', 'Other root notice')
    if variant != 'different-declaration':
        (case.repo/'NOTICE.other').unlink()
    if variant != 'undeclared':
        case.metadata['governance']['compliance']['noticePath'] = (
            'NOTICE.other' if variant == 'different-declaration' else 'NOTICE'
        )
    if variant not in ('missing-floor', 'carry-forward-missing-floor'):
        case.entry['requiredClientVersion'] = {
            'old-floor': '10.0.219', 'unverified-floor': '10.0.221', 'prerelease-floor': '10.0.220-rc.1',
        }.get(variant, '10.0.220')
        case.metadata.setdefault('compatibility', {})['requiredClientVersion'] = (
            '10.0.219' if variant == 'mismatched-floor' else case.entry['requiredClientVersion']
        )
    baseline(case)
    old_notice_sha = hashlib.sha256((case.repo/'NOTICE').read_bytes()).hexdigest()
    case.write('skills/sample/scripts/tool.py', 'new')
    if variant == 'carry-forward-changed-notice':
        case.write('NOTICE', 'Updated root NOTICE text')
    if variant == 'carry-forward-colliding-notice':
        case.write('skills/sample/NOTICE', 'Colliding child NOTICE')
    result = {'ref': case.old, 'head': case.commit()}
    license_sha = hashlib.sha256((case.repo/'LICENSE').read_bytes()).hexdigest()
    notice_sha = hashlib.sha256((case.repo/'NOTICE').read_bytes()).hexdigest()
    review = _client_attach_review(case, result['head'], ['skills/sample'], license_sha)
    review.update(reviewedBy='fixture-reviewer', notes='Synthetic installed notice fixture; not release evidence.')
    proof = review['acceptedClientAttachedNotices']
    if variant != 'old-client':
        proof.update(
            clientCommit='109679f985346a1b01837a48cb3ee930a76c9d71',
            clientTree='f23ce58f991b00e9c294f733642640fdc8b5d990',
            clientReleaseTag='v10.0.220',
        )
    attached = proof['scopes'][0]['attached']
    if variant != 'missing-notice':
        attached.append({
            'name': 'NOTICE' if variant != 'wrong-name' else 'NOTICE.extra',
            'sourceName': 'NOTICE',
            'sha256': (
                old_notice_sha if variant == 'carry-forward-changed-notice'
                else (notice_sha if variant != 'wrong-notice-hash' else 'a'*64)
            ),
        })
    if variant == 'wrong-license-hash':
        attached[0]['sha256'] = 'a'*64
    if variant == 'wrong-release':
        proof['clientReleaseTag'] = 'v10.0.219'
    if variant == 'wrong-client-tree':
        proof['clientTree'] = 'a'*40
    if variant == 'wrong-scope':
        proof['scopes'][0]['path'] = 'skills/other'
    if variant == 'wrong-pin':
        proof['sourceRef'] = case.old
    if variant.startswith('carry-forward'):
        proof.update(sourceRef=case.old, allowCarryForwardWhenUnchanged=True)
    rows = inspect_snapshots(case.repo, case.entry, case.metadata, result, review)
    if variant == 'carry-forward-colliding-notice':
        assert any(r['gate'] == 'client-attached-notice' and r['state'] == 'blocked' for r in rows)
        with pytest.raises(AuditBlocked):
            audit_snapshots(case.repo, case.entry, case.metadata, result,
                            '2026-12-09T00:00:00Z', special_review=review)
        return
    separate_notice = next(row for row in rows if row['gate'] == 'installed-notice-delivery'
                           and row['evidence']['requiredNoticePath'] ==
                           case.metadata['governance']['compliance'].get('noticePath', 'NOTICE'))
    if variant in ('exact', 'carry-forward'):
        assert separate_notice['state'] == 'info'
        assert separate_notice['evidence']['requiredNoticeSha256'] == notice_sha
        assert any(r['gate'] == 'installed-project-notice' and r['state'] == 'info' for r in rows)
        _, _, receipt = audit_snapshots(case.repo, case.entry, case.metadata, result,
                                        '2026-12-09T00:00:00Z', special_review=review)
        assert receipt['source']['ref'] == result['head']
        assert receipt['licenseEvidenceSha256']['LICENSE'] == license_sha
        assert receipt['licenseEvidenceSha256']['NOTICE'] == notice_sha
    else:
        assert separate_notice['state'] == ('manual_review' if variant == 'undeclared' else 'blocked')
        with pytest.raises(AuditBlocked):
            audit_snapshots(case.repo, case.entry, case.metadata, result,
                            '2026-12-09T00:00:00Z', special_review=review)


def test_declared_notice_inside_whole_tree_install_is_delivered(case):
    case.entry['source'].pop('path')
    case.metadata['provenance']['content'].pop('path', None)
    case.write('UPSTREAM.md','Upstream provenance and attribution\n')
    case.metadata['governance']['compliance']['noticePath']='UPSTREAM.md'
    baseline(case)
    case.write('skills/sample/scripts/tool.py','new')
    assert not any(r['gate']=='installed-notice-delivery' for r in findings(case))


def test_declared_root_notice_outside_selected_path_still_blocks(case):
    case.write('UPSTREAM.md','Upstream provenance and attribution\n')
    case.metadata['governance']['compliance']['noticePath']='UPSTREAM.md'
    baseline(case)
    case.write('skills/sample/scripts/tool.py','new')
    row=next(r for r in findings(case) if r['gate']=='installed-notice-delivery')
    assert row['state']=='blocked'


def test_historical_description_and_locales_review_does_not_block_clean_next_update(case):
    new1, _, review = _description_locale_case(case, _updated_short_descs())
    prev = case.old
    case.old = new1
    case.entry['source']['ref'] = new1
    case.metadata['provenance']['content']['ref'] = new1
    case.metadata['governance']['compliance']['reviewedRef'] = new1
    case.write('skills/sample/scripts/tool.py', 'clean body update')
    new2 = case.commit()
    rows = inspect_snapshots(case.repo, case.entry, case.metadata, {'ref': new1, 'head': new2}, review)
    assert not any(r['state'] in ('blocked', 'manual_review') for r in rows)
    _, _, receipt = audit_snapshots(case.repo, case.entry, case.metadata, {'ref': new1, 'head': new2},
                                    '2026-12-12T00:00:00Z', special_review=review)
    assert receipt['source']['previousRef'] == new1 and receipt['source']['ref'] == new2
    assert review['acceptedDescriptionAndLocales']['fromRef'] == prev
    assert not any('上游简介如有变化' in line for line in receipt['limitations'])


def test_historical_description_and_locales_review_still_blocks_new_description_change(case):
    new1, _, review = _description_locale_case(case, _updated_short_descs())
    case.old = new1
    case.entry['source']['ref'] = new1
    case.metadata['provenance']['content']['ref'] = new1
    case.metadata['governance']['compliance']['reviewedRef'] = new1
    case.write('skills/sample/SKILL.md', '---\nname: sample\ndescription: Another new description in next hop.\n---\n')
    new2 = case.commit()
    rows = inspect_snapshots(case.repo, case.entry, case.metadata, {'ref': new1, 'head': new2}, review)
    assert any(r['gate'] == 'description-and-locales' and r['state'] == 'manual_review' for r in rows)
    with pytest.raises(AuditBlocked):
        audit_snapshots(case.repo, case.entry, case.metadata, {'ref': new1, 'head': new2},
                        '2026-12-12T00:00:00Z', special_review=review)


def test_historical_behavioral_security_review_does_not_block_clean_next_update(case):
    prev = case.old
    case.write('skills/sample/scripts/auth.py', 'def check(): return True\n')
    mid = case.commit()
    case.old = mid
    case.entry['source']['ref'] = mid
    case.metadata['provenance']['content']['ref'] = mid
    case.metadata['governance']['compliance']['reviewedRef'] = mid
    case.write('skills/sample/scripts/tool.py', 'clean body update\n')
    new = case.commit()
    review = {
        'schemaVersion': 1,
        'reviewedBy': 'fixture-reviewer',
        'reviewedAt': '2026-12-10',
        'notes': 'Prior hop behavioral review bound to prev -> mid.',
        'acceptedBehavioralSecurityReview': {
            'fromRef': prev,
            'toRef': mid,
            'reviewDoc': 'docs/reviews/sample-mid.md',
            'reviewedPaths': ['skills/sample/scripts/auth.py'],
        },
    }
    rows = inspect_snapshots(case.repo, case.entry, case.metadata, {'ref': mid, 'head': new}, review)
    assert not any(r['state'] in ('blocked', 'manual_review') for r in rows)
    _, _, receipt = audit_snapshots(case.repo, case.entry, case.metadata, {'ref': mid, 'head': new},
                                    '2026-12-12T00:00:00Z', special_review=review)
    assert receipt['source']['ref'] == new
    # If the new hop DOES touch a sensitive path, historical review must NOT satisfy it.
    case.write('skills/sample/scripts/auth.py', 'def check(): return False\n')
    new_sensitive = case.commit()
    rows_sensitive = inspect_snapshots(case.repo, case.entry, case.metadata, {'ref': mid, 'head': new_sensitive}, review)
    assert any(r['gate'] == 'authorization-config-network-review' and r['state'] == 'manual_review' for r in rows_sensitive)


def test_standalone_single_license_v10_0_220_carry_forward_passes(case):
    import hashlib
    (case.repo / 'skills/sample/LICENSE').unlink()
    baseline(case)
    license_sha = hashlib.sha256((case.repo / 'LICENSE').read_bytes()).hexdigest()
    case.write('skills/sample/scripts/tool.py', 'new')
    new = case.commit()
    review = _client_attach_review(case, case.old, ['skills/sample'], license_sha)
    review['acceptedClientAttachedNotices'].update(
        clientCommit='109679f985346a1b01837a48cb3ee930a76c9d71',
        clientTree='f23ce58f991b00e9c294f733642640fdc8b5d990',
        clientReleaseTag='v10.0.220',
        allowCarryForwardWhenUnchanged=True,
    )
    rows = inspect_snapshots(case.repo, case.entry, case.metadata, {'ref': case.old, 'head': new}, review)
    assert not any(r['state'] in ('blocked', 'manual_review') for r in rows)
    _, _, receipt = audit_snapshots(case.repo, case.entry, case.metadata, {'ref': case.old, 'head': new},
                                    '2026-12-12T00:00:00Z', special_review=review)
    assert receipt['source']['ref'] == new
    assert receipt['licenseEvidenceSha256']['LICENSE'] == license_sha


def test_reviewed_collection_removal_checks_delivery_only_to_new_inventory(case):
    new, review, notice_sha = _collection_notice_case(case)
    case.entry['children'].append({'id': 'retired', 'path': 'skills/retired'})
    case.run_git('checkout', '--quiet', case.old)
    case.write('skills/retired/SKILL.md', '---\nname: retired\ndescription: old\n---\n')
    baseline(case)
    review['acceptedClientAttachedNotices']['scopes'][0]['attached'].append(
        {'name': 'NOTICE', 'sourceName': 'NOTICE', 'sha256': notice_sha})
    refs = {'ref': case.old, 'head': new}

    def blocked():
        rows = inspect_snapshots(case.repo, case.entry, case.metadata, refs, review)
        return {r['gate'] for r in rows if r['state'] == 'blocked'}

    assert 'collection-members' in blocked()
    assert 'client-attached-notice' in blocked()
    review['acceptedCollectionPaths'] = ['skills/sample']
    assert not blocked()
    rows = inspect_snapshots(case.repo, case.entry, case.metadata, refs, review)
    delta = next(r for r in rows if r['gate'] == 'installed-content-delta')
    assert 'skills/retired/SKILL.md' in delta['evidence']['physicalRemoved']
    review['acceptedClientAttachedNotices']['scopes'][0]['attached'].pop()
    assert 'installed-notice-delivery' in blocked()


def test_multi_hop_historical_reviews_do_not_block_clean_update_but_still_guard_regressions(case):
    new1, _, review = _description_locale_case(case, _updated_short_descs())
    hop0 = case.old
    review['acceptedBehavioralSecurityReview'] = {
        'fromRef': hop0,
        'toRef': new1,
        'reviewDoc': 'docs/reviews/sample-hop1.md',
        'reviewedPaths': ['skills/sample/scripts/auth.py'],
    }
    # Advance through hop 1 (new1 -> new2) and then hop 2 (new2 -> new3).
    case.old = new1
    case.entry['source']['ref'] = new1
    case.metadata['provenance']['content']['ref'] = new1
    case.metadata['governance']['compliance']['reviewedRef'] = new1
    case.write('skills/sample/scripts/tool.py', 'hop 2 clean change\n')
    new2 = case.commit()

    case.old = new2
    case.entry['source']['ref'] = new2
    case.metadata['provenance']['content']['ref'] = new2
    case.metadata['governance']['compliance']['reviewedRef'] = new2
    case.write('skills/sample/scripts/tool.py', 'hop 3 clean change\n')
    new3 = case.commit()

    rows = inspect_snapshots(case.repo, case.entry, case.metadata, {'ref': new2, 'head': new3}, review)
    assert not any(r['state'] in ('blocked', 'manual_review') for r in rows)
    _, _, receipt = audit_snapshots(case.repo, case.entry, case.metadata, {'ref': new2, 'head': new3},
                                    '2026-12-27T00:00:00Z', special_review=review)
    assert receipt['source']['previousRef'] == new2 and receipt['source']['ref'] == new3
    assert not any('上游简介如有变化' in line for line in receipt['limitations'])

    # Wrong-origin review targeting current new3 must still fail closed.
    wrong_origin = copy.deepcopy(review)
    wrong_origin['acceptedDescriptionAndLocales']['toRef'] = new3
    with pytest.raises(AuditBlocked, match='未绑定当前固定快照'):
        audit_snapshots(case.repo, case.entry, case.metadata, {'ref': new2, 'head': new3},
                        '2026-12-27T00:00:00Z', special_review=wrong_origin)


def test_collection_carry_forward_allows_unchanged_non_colliding_license_txt_only(case):
    import hashlib
    case.entry['children'] = [{'id': 'sample', 'path': 'skills/sample'}]
    (case.repo / 'skills/sample/LICENSE').unlink()
    case.write('skills/sample/LICENSE.txt', 'Third-party icon asset notice\n')
    baseline(case)
    license_sha = hashlib.sha256((case.repo / 'LICENSE').read_bytes()).hexdigest()
    case.write('skills/sample/scripts/tool.py', 'clean update\n')
    new = case.commit()
    review = _client_attach_review(case, 'a' * 40, ['skills/sample'], license_sha)
    review['acceptedClientAttachedNotices'].update(
        clientCommit='28128a15b3abd76e1529b983ca8a921bdfe9ff30',
        clientTree='e8c1321e6a098eb905f4646b2027bc7b2259ca6b',
        clientReleaseTag='v10.0.220',
        allowCarryForwardWhenUnchanged=True,
    )
    rows = inspect_snapshots(case.repo, case.entry, case.metadata, {'ref': case.old, 'head': new}, review)
    assert not any(r['state'] in ('blocked', 'manual_review') for r in rows)
    _, _, receipt = audit_snapshots(case.repo, case.entry, case.metadata, {'ref': case.old, 'head': new},
                                    '2026-12-27T00:00:00Z', special_review=review)
    assert receipt['source']['ref'] == new

    # Modifying LICENSE.txt or introducing a colliding LICENSE must still block.
    case.write('skills/sample/LICENSE.txt', 'Edited notice\n')
    edited = case.commit()
    with pytest.raises(AuditBlocked):
        audit_snapshots(case.repo, case.entry, case.metadata, {'ref': case.old, 'head': edited},
                        '2026-12-27T00:00:00Z', special_review=review)


def test_candidate_view_honors_trusted_main_special_review(case):
    import hashlib
    (case.repo / 'skills/sample/LICENSE').unlink()
    baseline(case)
    license_sha = hashlib.sha256((case.repo / 'LICENSE').read_bytes()).hexdigest()
    case.write('skills/sample/scripts/tool.py', 'clean update\n')
    new = case.commit()
    review = _client_attach_review(case, 'a' * 40, ['skills/sample'], license_sha)
    review['acceptedClientAttachedNotices'].update(
        clientCommit='109679f985346a1b01837a48cb3ee930a76c9d71',
        clientTree='f23ce58f991b00e9c294f733642640fdc8b5d990',
        clientReleaseTag='v10.0.220',
        allowCarryForwardWhenUnchanged=True,
    )
    view = candidate_view(case)
    view['entry']['source']['ref'] = new
    view['metadata']['provenance']['content']['ref'] = new
    view['metadata']['governance']['compliance']['reviewedRef'] = new
    view['audit'] = {'source': {'ref': new, 'paths': ['skills/sample']}}
    view['checks'] = [{'name': 'validate', 'status': 'completed', 'conclusion': 'success', 'details_url': 'https://example.test/ok'}]
    _, _, receipt = audit_snapshots(case.repo, case.entry, case.metadata, {'ref': case.old, 'head': new},
                                    '2026-12-27T00:00:00Z', special_review=review, candidate_view=view)
    assert receipt['source']['ref'] == new
