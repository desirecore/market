"""Offline security/contract tests. Network and publication never run in this suite."""
import copy
import io
import json
import stat
import subprocess
import zipfile
from pathlib import Path
from unittest.mock import patch
import pytest
import tracked_updates as t
import publish_tracked_updates as publisher
from publish_tracked_updates import validator_diagnostic, MAX_VALIDATOR_DIAGNOSTIC
import merge_verified_updates as m
from audit_skill_update import git
from automated_review import validate_record


def archive(files):
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w') as z:
        for path,data in files:
            z.writestr(path,data)
    return out.getvalue()


def unz(data,**kw):
    return t.unpack({'kind':'zip','sha256':t.digest(data),**kw},data)


@pytest.mark.parametrize('url',[
    'http://clawhub.ai/x','https://127.0.0.1/x','https://clawhub.ai.evil.invalid/x',
    'https://user:password@clawhub.ai/x','https://clawhub.ai:8080/x','file:///tmp/x',
    'https://clawhub.ai/x#fragment',
])
def test_untrusted_urls_rejected(url):
    with pytest.raises(t.AuditBlocked): t.allowed_url(url)


@pytest.mark.parametrize('path',['../x','/x','a/../x','a\\b','.git/config','.github/workflows/x.yml','a//x','C:/escape','folder/NUL.txt','folder/end.','folder/end '])
def test_zip_paths_rejected(path):
    with pytest.raises(t.AuditBlocked):unz(archive([('SKILL.md','x'),(path,'x')]))


def test_zip_layout_hash_and_missing_marker():
    data=archive([('pkg/SKILL.md','body'),('pkg/LICENSE','MIT fixture')])
    assert set(unz(data,path='pkg'))=={'SKILL.md','LICENSE'}
    with pytest.raises(t.AuditBlocked): unz(data)
    with pytest.raises(t.AuditBlocked): t.unpack({'kind':'zip','sha256':'0'*64},data)


def test_duplicate_and_case_collision_blocked():
    with pytest.raises(t.AuditBlocked):unz(archive([('SKILL.md','x'),('skill.md','y')]))


def test_zip_symlink_and_executable_rejected():
    for mode in (stat.S_IFLNK|0o777,stat.S_IFREG|0o755):
        item=zipfile.ZipInfo('SKILL.md');item.external_attr=mode<<16
        out=io.BytesIO()
        with zipfile.ZipFile(out,'w') as z:z.writestr(item,'body')
        with pytest.raises(t.AuditBlocked):unz(out.getvalue())


def test_oversized_zip_rejected():
    with pytest.raises(t.AuditBlocked):unz(archive([('SKILL.md',b'x'*(t.MAX_FILE+1))]))


def test_registry_version_and_owner_are_verified_not_license_inferred():
    track={'adapter':'clawhub','slug':'sample','owner':'owner'}
    meta={'skill':{'slug':'sample'},'owner':{'handle':'owner'},'latestVersion':{'version':'1.2.3'},'license':'MIT-0'}
    with patch.object(t,'json_url',return_value=meta):
        result=t.discover(track,{'kind':'zip'})
    assert 'version=1.2.3' in result['repoUrl']
    assert 'license' not in result
    meta['owner']['handle']='different'
    with patch.object(t,'json_url',return_value=meta),pytest.raises(t.AuditBlocked):t.discover(track,{})


def test_github_file_uses_resolved_commit_not_branch_url():
    track={'adapter':'github-file','repo':'example/project','branch':'main','path':'SKILL.md'}
    with patch.object(t,'json_url',return_value={'sha':'a'*40}):result=t.discover(track,{'kind':'web'})
    assert '/'+('a'*40)+'/' in result['repoUrl']
    with patch.object(t,'json_url',return_value={'sha':'main'}),pytest.raises(t.AuditBlocked):t.discover(track,{})


def test_release_requires_unique_asset():
    track={'adapter':'github-release','repo':'example/project','asset':'skill.zip'}
    meta={'tag_name':'v1.0.0','assets':[{'name':'other.zip','browser_download_url':'https://example.invalid/x'}]}
    with patch.object(t,'json_url',return_value=meta),pytest.raises(t.AuditBlocked):t.discover(track,{})


def metadata(ref='a'*64,kind='zip'):
    content={'kind':kind,'url':'https://github.com/example/project/releases/download/v1/skill.zip',
             ('ref' if kind=='git' else 'sha256'):ref}
    return {'identity':{'kind':'skill','id':'sample'},'provenance':{'content':content},
            'governance':{'availability':'installable','license':{'state':'known','value':'MIT','evidencePath':'LICENSE'},
                          'compliance':{'licenseEvidencePath':'LICENSE','reviewedRef':ref,'reviewedBy':'previous-human','reviewedAt':'2026-11-01'}}}


def payload():
    return {'SKILL.md':b'---\nname: sample\ndescription: Sample fixture\n---\nInstructions\n',
            'LICENSE':(Path(__file__).resolve().parents[2]/'LICENSE').read_bytes(),'scripts/tool.py':b'print("fixture")\n'}


def test_artifact_receipt_binds_real_digest_and_fresh_audit():
    before=payload();after={**before,'scripts/tool.py':b'print("changed")\n'}
    new={'kind':'zip','url':'https://github.com/example/project/releases/download/v2/skill.zip','sha256':'b'*64}
    updated,record=t.audit_payload(None,metadata(),before,after,'a'*64,'b'*64,new)
    assert not record['identicalInstalledPayload']
    assert record['source']['ref']=='b'*64
    assert updated['governance']['compliance']['reviewedRef']=='b'*64
    assert validate_record(updated,record)==[]
    broken=copy.deepcopy(record);broken['source']['previousRef']='a'*40
    assert validate_record(updated,broken)
    broken=copy.deepcopy(record);broken['checks']['licenseAndNoticeUnchanged']=False
    assert validate_record(updated,broken)


@pytest.mark.parametrize('change',[{'LICENSE':b'new terms'},{'NOTICE':b'new obligation'},
                                   {'requirements.txt':b'new-package==1.0\n'},
                                   {'SKILL.md':b'---\nname: sample\ndescription: new API required\n---\n'}])
def test_artifact_delta_cannot_invent_admission(change):
    before=payload();after={**before,**change}
    with pytest.raises(t.AuditBlocked):t.audit_payload(None,metadata(),before,after,'a'*64,'b'*64,
        {'kind':'zip','url':'https://clawhub.ai/download?v=2','sha256':'b'*64})


def test_listing_only_not_promoted():
    meta=metadata();meta['governance']['availability']='listing-only'
    with pytest.raises(t.AuditBlocked):t.audit_payload(None,meta,payload(),payload(),'a'*64,'b'*64,
        {'kind':'zip','url':'https://clawhub.ai/download?v=2','sha256':'b'*64})


def check(name,state='success',status='completed'):
    return {'id':1,'name':name,'status':status,'conclusion':state,
            'app':{'slug':'github-advanced-security' if name=='CodeQL' else 'github-actions',
                   'id':57789 if name=='CodeQL' else 15368}}


def test_merge_requires_all_exact_head_checks_and_trusted_apps():
    good=[check('validate'),check('translate'),check('CodeQL')]
    required=['validate','translate','CodeQL']
    assert m.checks_pass(good,[],required)
    assert not m.checks_pass(good[:2],[],required)
    assert not m.checks_pass(good+[check('Analyze (python)','failure')],[],required)
    assert not m.checks_pass(good+[check('Copilot',None,'in_progress')],[],required)
    assert not m.checks_pass(good,[{'state':'pending'}],required)
    bad=copy.deepcopy(good);bad[0]['app']['slug']='another-app'
    assert not m.checks_pass(bad,[],required)

    foreign_failure = {**check('validate','failure'), 'id':2, 'app':{'slug':'another-app','id':55}}
    # A same-name successful result from the expected app cannot erase failure.
    assert not m.checks_pass([foreign_failure]+good,[],required)
    assert not m.checks_pass(good+[foreign_failure],[],required)
    wrong_id=copy.deepcopy(good);wrong_id[0]['app']['id']=55
    assert not m.checks_pass(wrong_id,[],required)

def test_labels_do_not_authorize_merge():
    fake={'state':'open','draft':False,'labels':[{'name':'automerge'}],
          'user':{'login':'other'},'base':{'ref':'main','repo':{'full_name':m.REPO}},
          'head':{'repo':{'full_name':m.REPO}}}
    assert not m.trusted_pr(fake)
    fake['user']['login']='mashagua';assert m.trusted_pr(fake)
    fake['head']['repo']['full_name']='someone/fork';assert not m.trusted_pr(fake)


def test_receipt_or_unsafe_patch_cannot_authorize_merge(tmp_path):
    (tmp_path/'skills'/'sample').mkdir(parents=True)
    pr={'state':'open','draft':False,'user':{'login':'mashagua'},'number':1,
        'base':{'ref':'main','repo':{'full_name':m.REPO}},
        'head':{'ref':'tracked-updates/sample-123','sha':'a'*40,'repo':{'full_name':m.REPO}}}
    with patch.object(m,'discover_target',return_value={}),patch.object(m,'plan',return_value=({}, {'identicalInstalledPayload':False})),pytest.raises(t.AuditBlocked):
        m.assess(tmp_path,pr,{'tracking':{'sample':{}}})
    with patch.object(m,'discover_target',return_value={}),patch.object(m,'plan',return_value=({}, {'identicalInstalledPayload':True})),patch.object(m,'pages',return_value=[{'filename':'.github/workflows/evil.yml','status':'added'}]),pytest.raises(t.AuditBlocked):
        m.assess(tmp_path,pr,{'tracking':{'sample':{}}})


def test_publisher_requires_actual_human_not_environment_name():
    with patch.object(t,'gh',return_value='github-actions[bot]'),pytest.raises(t.AuditBlocked):t.check_identity()
    with patch.object(t,'gh',return_value='mashagua'):t.check_identity()


def test_workflow_privileged_path_never_checks_out_candidate():
    root=Path(__file__).resolve().parents[2]
    workflow=(root/'.github/workflows/merge-verified-updates.yml').read_text()
    assert 'ref: main' in workflow and 'persist-credentials: false' in workflow
    assert 'pull_request_target:' not in workflow and 'head_sha' not in workflow
    code=(root/'scripts/catalog/merge_verified_updates.py').read_text()
    assert "'sha='+pr['head']['sha']" in code and '--admin' not in code


def test_server_must_enforce_up_to_date_exact_base():
    assert not m.strict_updates_required([])
    rule={'type':'required_status_checks','parameters':{'strict_required_status_checks_policy':True,
        'required_status_checks':[{'context':'validate'},{'context':'translate'}]}}
    assert m.strict_updates_required([rule])
    rule['parameters']['strict_required_status_checks_policy']=False
    assert not m.strict_updates_required([rule])


def local_fixture(tmp_path, version=None):
    source=tmp_path/'source';source.mkdir();git(source,'init','--quiet')
    files=payload()
    if version is not None:
        files['SKILL.md'] = files['SKILL.md'].replace(
            b'description: Sample fixture\n',
            f'description: Sample fixture\nversion: "{version}"\n'.encode(),
        )

    for p,b in files.items():
        f=source/p;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b)
    def commit():
        git(source,'add','--all')
        git(source,'-c','user.name=fixture','-c','user.email=fixture@example.invalid',
            '-c','commit.gpgsign=false','commit','--quiet','--allow-empty','-m','fixture')
        return git(source,'rev-parse','HEAD').decode().strip()
    old=commit()
    root=tmp_path/'market';folder=root/'skills'/'sample';folder.mkdir(parents=True)
    mapping={}
    for p,b in files.items():
        f=folder/p;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b)
        mapping[p]={'upstream':p,'upstreamSha256':t.digest(b),'installedSha256':t.digest(b),'installedMode':'100644'}
    meta=metadata(old,'git');meta['provenance']['content']['url']='https://github.com/example/project.git'
    (folder/'catalog-metadata.v1.json').write_text(json.dumps(meta))
    track={'adapter':'local-git','repoUrl':meta['provenance']['content']['url'],'ref':old,'branch':'main','files':mapping}
    def fetch_local(repo,*args):
        if args[0]=='fetch':args=(*args[:4],str(source),*args[5:])
        return git(repo,*args)
    return source,root,track,meta,commit,fetch_local


def test_local_upstream_change_preserves_unmodified_market_wrapper(tmp_path):
    source,root,track,meta,commit,fetch_local=local_fixture(tmp_path)
    folder=root/'skills'/'sample';wrapper=folder/'wrapper.md';wrapper.write_text('market-only wrapper')
    track['files']['wrapper.md']={'installedSha256':t.digest(wrapper.read_bytes()),'installedMode':'100644'}
    (source/'scripts/tool.py').write_text('print("new upstream")\n');head=commit()
    with patch.object(t,'git',side_effect=fetch_local):
        changes,updated,report,next_track=t.local_plan(root,'sample',track,meta,{'ref':head})
    assert 'skills/sample/scripts/tool.py' in changes
    assert 'skills/sample/wrapper.md' not in changes
    assert wrapper.read_text()=='market-only wrapper'
    assert next_track['ref']==head and updated['governance']['compliance']['reviewedRef']==head
    assert not report['identicalInstalledPayload']



def test_local_data_only_update_preserves_unchanged_literal_calver(tmp_path):
    source,root,track,meta,commit,fetch_local=local_fixture(tmp_path, '2026.12.01')
    meta['release'] = {'state':'known','version':'2026.12.01','versionScheme':'calver'}
    published = {'state':'known','value':'2026-12-01','precision':'day'}
    meta['timestamps'] = {'releasePublishedAt': published}
    (source/'data').mkdir()
    (source/'data/ignored.json').write_text('{}')
    head=commit()
    with patch.object(t,'git',side_effect=fetch_local):
        changes,updated,report,_=t.local_plan(root,'sample',track,meta,{'ref':head})
    assert changes == {}
    assert updated['release'] == meta['release']
    assert updated['timestamps']['releasePublishedAt'] == published
    assert report['observedVersions'][''] == '2026.12.1'
    assert report['identicalInstalledPayload']
    assert validate_record(updated, report) == []


def test_local_actual_version_change_is_not_masked_as_unchanged(tmp_path):
    source,root,track,meta,commit,fetch_local=local_fixture(tmp_path, '2026.12.01')
    meta['release'] = {'state':'known','version':'2026.12.01','versionScheme':'calver'}
    skill = source/'SKILL.md'
    skill.write_bytes(skill.read_bytes().replace(b'2026.12.01', b'2026.12.02'))
    head=commit()
    with patch.object(t,'git',side_effect=fetch_local):
        changes,updated,report,_=t.local_plan(root,'sample',track,meta,{'ref':head})
    assert b'2026.12.02' in changes['skills/sample/SKILL.md']
    assert updated['release'] != meta['release']
    assert report['observedVersions'][''] == '2026.12.2'
    assert not report['identicalInstalledPayload']


def test_validator_diagnostic_keeps_errors_before_long_warning_tail():
    output = ('[ERROR] release.version mismatch\n[ERROR] release.versionScheme mismatch\n'
              + '[WARN ] unrelated warning\n' * 1200 + '\n2 error(s), 1200 warning(s).\n')
    result = validator_diagnostic(output.encode())
    assert '[ERROR] release.version mismatch' in result
    assert '[ERROR] release.versionScheme mismatch' in result
    assert '2 error(s), 1200 warning(s).' in result
    assert '[WARN ]' not in result


def test_validator_diagnostic_is_bounded_with_and_without_structured_errors():
    structured = '[ERROR] ' + '核' * 5000 + '\n[ERROR] ' + '验' * 6000 + '\n2 error(s), 1 warning(s).'
    result = validator_diagnostic(structured.encode())
    assert len(result) <= MAX_VALIDATOR_DIAGNOSTIC
    assert '[additional validator error text omitted]' in result
    assert result.endswith('2 error(s), 1 warning(s).')
    other = 'x' * 10000 + '\nTraceback fallback'
    assert validator_diagnostic(other.encode()).endswith('Traceback fallback')
    assert len(validator_diagnostic(other.encode())) <= MAX_VALIDATOR_DIAGNOSTIC


def test_local_patch_conflict_blocks_without_overwrite(tmp_path):
    source,root,track,meta,commit,fetch_local=local_fixture(tmp_path)
    file=root/'skills/sample/scripts/tool.py';file.write_text('market patch')
    track['files']['scripts/tool.py']['installedSha256']=t.digest(file.read_bytes())
    (source/'scripts/tool.py').write_text('upstream also changed');head=commit()
    with patch.object(t,'git',side_effect=fetch_local),pytest.raises(t.AuditBlocked,match='patched file'):
        t.local_plan(root,'sample',track,meta,{'ref':head})
    assert file.read_text()=='market patch'


def test_new_upstream_notice_outside_mapping_is_not_ignored(tmp_path):
    source,root,track,meta,commit,fetch_local=local_fixture(tmp_path)
    (source/'NOTICE').write_text('new obligation');head=commit()
    with patch.object(t,'git',side_effect=fetch_local),pytest.raises(t.AuditBlocked,match='root license/notice'):
        t.local_plan(root,'sample',track,meta,{'ref':head})


def test_local_unmapped_file_blocks(tmp_path):
    source,root,track,meta,commit,fetch_local=local_fixture(tmp_path)
    (root/'skills/sample/new-wrapper.md').write_text('unmapped')
    head=commit()
    with pytest.raises(t.AuditBlocked,match='inventory'):
        t.local_plan(root,'sample',track,meta,{'ref':head})


def test_artifact_old_provenance_cannot_be_rebound():
    meta=metadata();meta['provenance']['content']['sha256']='c'*64
    with pytest.raises(t.AuditBlocked,match='old provenance'):
        t.audit_payload(None,meta,payload(),payload(),'a'*64,'b'*64,
            {'kind':'zip','url':'https://clawhub.ai/download?v=2','sha256':'b'*64})


def test_candidate_cannot_self_authorize_with_same_path_json(tmp_path):
    (tmp_path/'skills'/'sample').mkdir(parents=True)
    pr={'state':'open','draft':False,'user':{'login':'mashagua'},'number':1,
        'base':{'ref':'main','repo':{'full_name':m.REPO}},
        'head':{'ref':'tracked-updates/sample-123','sha':'a'*40,'repo':{'full_name':m.REPO}}}
    expected={'skills/sample/upstream-audit.v1.json':t.encoded({'checks':{'licenseAndNoticeUnchanged':False}})}
    with patch.object(m,'discover_target',return_value={}),patch.object(m,'plan',return_value=(expected,{'identicalInstalledPayload':True})),patch.object(m,'pages',return_value=[{'filename':next(iter(expected)),'status':'modified'}]),patch.object(m,'read_json',return_value={'checks':{'licenseAndNoticeUnchanged':True}}),pytest.raises(t.AuditBlocked,match='differs from fresh'):
        m.assess(tmp_path,pr,{'tracking':{'sample':{}}})


def test_unicode_aliases_in_zip_are_not_silently_overwritten():
    with pytest.raises(t.AuditBlocked):
        unz(archive([('SKILL.md','body'),('é.md','one'),('e\u0301.md','two')]))


@pytest.mark.parametrize('branch,expected',[(None,'HEAD'),('master','refs/heads/master')])
def test_git_merge_gate_tracks_default_head_when_branch_not_declared(tmp_path,branch,expected):
    folder=tmp_path/'skills/sample';folder.mkdir(parents=True)
    source={'kind':'git','repoUrl':'https://github.com/example/project.git','ref':'a'*40}
    if branch:source['repoBranch']=branch
    (folder/'entry.json').write_text(json.dumps({'id':'sample','source':source}))
    (folder/'catalog-metadata.v1.json').write_text(json.dumps(metadata('a'*40,'git')))
    class Result:stdout='b'*40+'\tHEAD\n'
    with patch.object(m.subprocess,'run',return_value=Result()) as run, \
         patch.object(m,'audit_update',side_effect=t.AuditBlocked('stop after branch resolution')), \
         pytest.raises(t.AuditBlocked,match='branch resolution'):
        m.git_plan(tmp_path,'sample','b'*40)
    assert run.call_args.args[0][-1]==expected


def review_fixture():
    head, base = 'b'*40, 'a'*40
    pr={'user':{'login':'mashagua','id':1,'type':'User'},'head':{'sha':head},'base':{'sha':base}}
    review={'id':2,'user':{'login':'maintainer','id':2,'type':'User'},'state':'APPROVED','commit_id':head,
            'submitted_at':'2026-12-27T01:00:00Z',
            'body':'Inspected installed delta; no licensing, permission, dependency or scope expansion.\n'
                   + 'market-reviewed-update: '+head+' '+base+'\nmarket-reviewed-no-expansion: '+head}
    return pr,review


def copilot_fixture(pr):
    # Structured approval is synthetic. Actual COMMENTED quota/positive prose
    # cannot provide this API state.
    return {'id':100,'user':{'login':m.COPILOT_LOGIN,'id':m.COPILOT_ID,'type':'Bot'},
            'state':'APPROVED','commit_id':pr['head']['sha'],'submitted_at':'2026-12-27T01:00:00Z'}


def test_changed_payload_requires_real_exact_head_base_maintainer_attestation():
    pr,review=review_fixture()
    base=pr['base']['sha']
    with patch.object(m,'api',return_value={'permission':'write','user':review['user']}):
        assert m.reviewed_no_expansion(pr,[review],base)
        assert m.require_review_evidence(pr,base,[review,copilot_fixture(pr)])
    with patch.object(m,'api',return_value={'permission':'read','user':review['user']}):
        assert not m.reviewed_no_expansion(pr,[review],base)
    with patch.object(m,'api',return_value={'permission':'write','user':review['user']}):
        review['body']='market-reviewed-update: '+pr['head']['sha']+' '+base
        assert m.human_clearance(pr,base,[review]) == (True,False)
        assert m.require_review_evidence(pr,base,[review,copilot_fixture(pr)]) is False


@pytest.mark.parametrize('field,value',[
    ('commit_id','a'*40),('body','market-reviewed-no-expansion: '+'a'*40),
    ('state','COMMENTED'),('state','PENDING'),('submitted_at',None),
    ('user',{'login':'mashagua','id':1,'type':'User'}),
    ('user',{'login':'maintainer','id':2,'type':'Bot'}),
])
def test_stale_fake_bot_or_self_review_cannot_authorize(field,value):
    pr,review=review_fixture();review[field]=value
    with patch.object(m,'api') as api:
        assert not m.reviewed_no_expansion(pr,[review],pr['base']['sha']);api.assert_not_called()


def test_base_movement_and_newer_dismissal_or_requested_changes_invalidate_clearance():
    pr,review=review_fixture()
    base=pr['base']['sha']
    with patch.object(m,'api') as api:
        pr['base']['sha']='c'*40
        assert not m.reviewed_no_expansion(pr,[review],pr['base']['sha']);api.assert_not_called()
    pr['base']['sha']=base
    for state in ('DISMISSED','CHANGES_REQUESTED','PENDING'):
        with patch.object(m,'api') as api:
            assert not m.reviewed_no_expansion(pr,[{**review,'id':3,'state':state},review],base);api.assert_not_called()


@pytest.mark.parametrize('state,body',[
    ('COMMENTED','Insufficient quota'),
    ('COMMENTED','### Approval recommended\n**No open issues**'),
    ('CHANGES_REQUESTED','No expansion'),('PENDING',''),('DISMISSED',''),
])
def test_copilot_reply_text_state_or_unavailable_is_not_structured_approval(state,body):
    pr,review=review_fixture()
    bad={**copilot_fixture(pr),'state':state,'body':body}
    with patch.object(m,'api',return_value={'permission':'write','user':review['user']}) as api:
        with pytest.raises(t.AuditBlocked,match='Copilot approval unavailable'):
            m.require_review_evidence(pr,pr['base']['sha'],[review,bad])
        api.assert_not_called()


def test_human_permission_must_belong_to_same_positive_numeric_reviewer_identity():
    pr,review=review_fixture()
    base=pr['base']['sha']
    for permission_user in (None,{'login':'maintainer','id':99,'type':'User'},
                            {'login':'different-login','id':2,'type':'User'},
                            {'login':'maintainer','id':2,'type':'Bot'},
                            {'login':'maintainer','id':True,'type':'User'}):
        payload={'permission':'write'}
        if permission_user is not None:payload['user']=permission_user
        with patch.object(m,'api',return_value=payload):
            assert m.human_clearance(pr,base,[review]) == (False,False)
    with patch.object(m,'api',return_value={'permission':'maintain','user':review['user']}):
        assert m.human_clearance(pr,base,[review]) == (True,True)


def test_latest_review_groups_numeric_identity_and_ambiguous_login_cannot_restore_old_approval():
    pr,review=review_fixture();base=pr['base']['sha']
    for state in ('DISMISSED','PENDING','CHANGES_REQUESTED'):
        for login in ('maintainer','renamed-maintainer'):
            newer={**review,'id':20,'state':state,'user':{**review['user'],'login':login}}
            with patch.object(m,'api') as api:
                assert m.human_clearance(pr,base,[newer,review]) == (False,False)
                api.assert_not_called()
    for ambiguous in ({**review,'id':20,'user':{**review['user'],'id':99}},
                      {**review,'id':20,'user':{**review['user'],'type':'Bot'}}):
        with patch.object(m,'api') as api:
            assert m.human_clearance(pr,base,[review,ambiguous]) == (False,False)
            api.assert_not_called()
    newer={**review,'id':20,'user':{**review['user'],'login':'Maintainer'}}
    with patch.object(m,'api',return_value={'permission':'write','user':review['user']}):
        assert m.human_clearance(pr,base,[newer,review]) == (True,True)


def test_missing_stale_forged_or_withdrawn_copilot_blocks_even_with_human_review():
    pr,review=review_fixture();good=copilot_fixture(pr)
    for data in ([review],[review,{**good,'commit_id':'a'*40}],[review,{**good,'user':{**good['user'],'id':1}}],
                 [review,{**good,'submitted_at':None}],
                 [review,good,{**good,'id':101,'state':'COMMENTED'}]):
        with patch.object(m,'api') as api:
            with pytest.raises(t.AuditBlocked,match='Copilot approval unavailable'):
                m.require_review_evidence(pr,pr['base']['sha'],data)
            api.assert_not_called()
    with patch.object(m,'api') as api:
        with pytest.raises(t.AuditBlocked,match='human exact-head/base approval'):
            m.require_review_evidence(pr,pr['base']['sha'],[good])
        api.assert_not_called()


def test_special_tracked_exceptions_remain_manual_even_with_human_marker(tmp_path):
    folder=tmp_path/'skills'/'sample';folder.mkdir(parents=True)
    (folder/'special-review.v1.json').write_text(json.dumps({'acceptedExactPinLicenseException':{'fromRef':'a'*40,'toRef':'b'*40}}))
    pr={'state':'open','draft':False,'user':{'login':'mashagua'},'number':1,
        'base':{'ref':'main','repo':{'full_name':m.REPO}},
        'head':{'ref':'tracked-updates/sample-123','sha':'a'*40,'repo':{'full_name':m.REPO}}}
    with patch.object(m,'discover_target') as discover:
        with pytest.raises(t.AuditBlocked,match='special exceptions require human review'):
            m.assess(tmp_path,pr,{'tracking':{'sample':{}}},reviewed=True)
        discover.assert_not_called()

def workflow_metadata(path):
    for spec in (m.REQUEST_WORKFLOW,m.CODEQL_WORKFLOW):
        if path.endswith('/'+str(spec[0])):
            return {'id':spec[0],'path':spec[1],'state':'active'}
    raise AssertionError(path)


def workflow_evidence_fixture(head,languages=('actions','python','javascript-typescript')):
    def run(spec,run_id,suite):
        return {'workflow_id':spec[0],'path':spec[1],'event':spec[2],'id':run_id,'run_attempt':1,
                'check_suite_id':suite,'status':'completed','conclusion':'success','head_sha':head,
                'repository':{'full_name':m.REPO},'head_repository':{'full_name':m.REPO}}
    request,codeql=run(m.REQUEST_WORKFLOW,201,301),run(m.CODEQL_WORKFLOW,202,302)
    def c(name,id_,app,suite,details=''):
        return {'name':name,'id':id_,'status':'completed','conclusion':'success','head_sha':head,
                'app':{'slug':app[0],'id':app[1]},'check_suite':{'id':suite},'details_url':details}
    checks=[c('request',401,m.ACTIONS_APP,301,f'https://github.com/{m.REPO}/actions/runs/201/job/401'),
            c('CodeQL',402,m.CODEQL_APP,303)]
    jobs=[]
    for index,language in enumerate(languages):
        id_=410+index
        name=f'Analyze ({language})'
        jobs.append({'id':id_,'name':name,'run_id':202,'run_attempt':1,'head_sha':head,
                     'status':'completed','conclusion':'success','check_run_url':f'https://api.github.com/repos/{m.REPO}/check-runs/{id_}'})
        checks.append(c(name,id_,m.ACTIONS_APP,302))
    request_jobs=[{'id':401,'name':'request','run_id':201,'run_attempt':1,'head_sha':head,
                  'status':'completed','conclusion':'success','check_run_url':f'https://api.github.com/repos/{m.REPO}/check-runs/401'}]
    return checks,[request,codeql],request_jobs,jobs


def job_page_fixture(request_pages,codeql_pages):
    def get(*args):
        path=args[-1]
        if '/runs/201/attempts/' in path:
            return json.dumps(request_pages)
        if '/runs/202/attempts/' in path:
            return json.dumps(codeql_pages)
        raise AssertionError(path)
    return get


def test_expected_official_request_codeql_and_actually_selected_languages_required():
    head='b'*40
    checks,runs,request_jobs,jobs=workflow_evidence_fixture(head,('actions',))
    # Positive: the provider's complete successful dynamic run selected only
    # Actions. Python/JS are absent from the official job inventory; their
    # check names are not hard-required or inferred from a partial check list.
    pages=[{'total_count':1,'jobs':jobs}]
    request_pages=[{'total_count':1,'jobs':request_jobs}]
    with patch.object(m,'api',side_effect=workflow_metadata),patch.object(m,'gh',side_effect=job_page_fixture(request_pages,pages)):
        m.require_expected_workflows(checks,runs,head)
    cases=[
        (checks,runs[1:],pages), (checks,runs[:1],pages),
        (checks[1:],runs,pages), ([check for check in checks if check['name']!='CodeQL'],runs,pages),
        ([{**checks[0],'check_suite':{'id':999}},*checks[1:]],runs,pages),
        ([checks[0],{**checks[1],'app':{'slug':'github-actions','id':15368}},*checks[2:]],runs,pages),
        ([checks[0],{**checks[1],'head_sha':'a'*40},*checks[2:]],runs,pages),
        (checks,[{**runs[0],'path':'.github/workflows/forged.yml'},runs[1]],pages),
        (checks[:2],runs,pages),
        (checks,runs,[{'total_count':2,'jobs':jobs}]),
        (checks,runs,[{'total_count':0,'jobs':[]}]),
        (checks,runs,[{'total_count':1,'jobs':[{**jobs[0],'conclusion':'failure'}]}]),
    ]
    for candidate_checks,candidate_runs,candidate_pages in cases:
        with patch.object(m,'api',side_effect=workflow_metadata),patch.object(m,'gh',side_effect=job_page_fixture(request_pages,candidate_pages)):
            with pytest.raises(t.AuditBlocked):
                m.require_expected_workflows(candidate_checks,candidate_runs,head)


def test_request_success_check_must_belong_to_actual_current_attempt_job():
    head='b'*40
    checks,runs,old_jobs,codeql_jobs=workflow_evidence_fixture(head,('actions',))
    runs[0]['run_attempt']=2  # The run ID and check suite did not change.
    new_check={**checks[0],'id':403,'details_url':f'https://github.com/{m.REPO}/actions/runs/201/job/403'}
    new_checks=[new_check,*checks[1:]]
    fresh={**old_jobs[0],'id':403,'run_attempt':2,'check_run_url':f'https://api.github.com/repos/{m.REPO}/check-runs/403'}
    codeql_pages=[{'total_count':1,'jobs':codeql_jobs}]
    def gate(candidate_checks,job_pages):
        # Exercise the real API argument and complete pagination parser.
        getter=job_page_fixture(job_pages,codeql_pages)
        def gh(*args):
            if '/runs/201/' in args[-1]:
                assert args[-1].endswith('/runs/201/attempts/2/jobs?per_page=100')
            return getter(*args)
        with patch.object(m,'api',side_effect=workflow_metadata),patch.object(m,'gh',side_effect=gh):
            m.require_expected_workflows(candidate_checks,runs,head)
    gate(new_checks,[{'total_count':1,'jobs':[fresh]}])
    cases=[
        (checks,[{'total_count':1,'jobs':old_jobs}]),  # Both green but from the old attempt.
        (checks,[{'total_count':1,'jobs':[fresh]}]),  # Fresh job, stale check.
        (new_checks,[{'total_count':1,'jobs':old_jobs}]),  # Fresh check, stale job.
        (new_checks,[{'total_count':0,'jobs':[]}]),
        (new_checks,[{'total_count':2,'jobs':[fresh]}]),
    ]
    for field,value in [('run_id',999),('run_attempt',1),('head_sha','a'*40),
                        ('name','wrong'),('check_run_url','https://api.github.com/other'),
                        ('conclusion','failure'),('status','in_progress')]:
        cases.append((new_checks,[{'total_count':1,'jobs':[{**fresh,field:value}]}]))
    for candidate_checks,candidate_pages in cases:
        with pytest.raises(t.AuditBlocked):
            gate(candidate_checks,candidate_pages)


@pytest.mark.parametrize('scenario,expected', [
    ('quota','eligible'),('quota_withdrawn','held'),('pending','held'),('missing_status','held'),
    ('exact','eligible'),('no_review','held'),('withdrawn','held'),('base_moved','held'),('failed_check','held'),
    ('missing_request','held'),('missing_codeql','held'),
])
def test_verified_main_reports_exact_candidate_and_rechecks_review_base_and_ci(scenario,expected,capsys):
    from types import SimpleNamespace
    import sys
    pr,human=review_fixture()
    head,base=pr['head']['sha'],pr['base']['sha']
    pr.update({'number':321,'state':'open','draft':False,'merged':False,'mergeable':True,'mergeable_state':'clean','labels':[]})
    pr['base'].update({'ref':'main','repo':{'full_name':m.REPO}})
    pr['head'].update({'ref':'updates/demo-'+head[:12],'repo':{'full_name':m.REPO}})
    human['user']['login']='independent-maintainer'
    good=[human,copilot_fixture(pr)]
    if scenario.startswith('quota'):
        good = list(quota_fixture(pr,human))
    expected_checks,expected_runs,request_jobs,selected_jobs=workflow_evidence_fixture(head)
    counters={'reviews':0,'pull':0,'checks':0}
    def api(path):
        if path == f'repos/{m.REPO}/branches/main':
            return {'commit':{'sha':base}}
        if path.endswith('/pulls/321'):
            counters['pull']+=1
            result=copy.deepcopy(pr)
            if scenario=='base_moved' and counters['pull']>=3:
                result['base']['sha']='c'*40
            return result
        if '/compare/' in path:
            return {'behind_by':0,'merge_base_commit':{'sha':base}}
        if path.endswith('/collaborators/independent-maintainer/permission'):
            return {'permission':'write','user':human['user']}
        if '/actions/workflows/' in path:
            return workflow_metadata(path)
        if path.endswith('/rules/branches/main'):
            return [{'type':'required_status_checks','parameters':{'strict_required_status_checks_policy':True,
                'required_status_checks':[{'context':'validate'},{'context':'translate'}]}}]
        raise AssertionError(path)
    def pages(path,field=None):
        if '/pulls?state=open' in path:return [pr]
        if '/reviews?' in path:
            counters['reviews']+=1
            if scenario=='no_review':return []
            if scenario=='quota_withdrawn' and counters['reviews']>=2:return [good[0],human]
            if scenario=='withdrawn' and counters['reviews']>=2:return [human,{**good[1],'id':101,'state':'DISMISSED'}]
            return good
        if '/check-runs?' in path:
            counters['checks']+=1
            checks=[check(name) for name in ('validate','translate')]+copy.deepcopy(expected_checks)
            if scenario=='failed_check' and counters['checks']>=2:
                checks.append({**check('Analyze (python)','failure'),'id':999})
            return checks
        if '/statuses?' in path:
            if scenario=='missing_status':return []
            return [{'context':m.REVIEW_STATUS,'id':1,'state':'pending' if scenario=='pending' else 'success'}]
        if '/actions/runs?' in path:
            if scenario=='missing_request':return expected_runs[1:]
            if scenario=='missing_codeql':return expected_runs[:1]
            return expected_runs
        raise AssertionError(path)
    with patch.object(sys,'argv',['merge_verified_updates.py']),patch.object(m,'load_config',return_value={
            'requiredChecks':t.load_config(m.ROOT)['requiredChecks']}),patch.object(m.subprocess,'run',return_value=SimpleNamespace(stdout=base+'\n')),\
            patch.object(m,'api',side_effect=api),patch.object(m,'pages',side_effect=pages),patch.object(m,'assess') as assess,\
            patch.object(m,'exact_run_jobs',side_effect=lambda run:request_jobs if run['id']==201 else selected_jobs),patch.object(m,'gh') as gh:
        m.main()
        gh.assert_not_called()
        if scenario=='no_review':assess.assert_not_called()
    record=json.loads(capsys.readouterr().out.strip())
    assert (record['decision'],record['head'],record['base'])==(expected,head,base)
    if scenario=='withdrawn':assert 'Copilot' in record['reason']
    if scenario=='base_moved':assert 'moved' in record['reason']
    if scenario=='failed_check':assert 'regressed' in record['reason']
    if scenario in ('missing_request','missing_codeql'):assert 'missing exact-head official workflow run' in record['reason']


def test_status_reruns_use_latest_context_not_obsolete_failure():
    statuses=[{'id':2,'context':'external-ci','state':'success'},
              {'id':1,'context':'external-ci','state':'failure'}]
    assert m.checks_pass([check('validate')],statuses,['validate'])
    statuses.append({'id':3,'context':'external-ci','state':'pending'})
    assert not m.checks_pass([check('validate')],statuses,['validate'])


def test_workflow_rerun_replaces_obsolete_cancelled_run_only():
    runs=[{'id':1,'workflow_id':9,'status':'completed','conclusion':'cancelled'},
          {'id':2,'workflow_id':9,'status':'completed','conclusion':'success'}]
    assert m.workflow_runs_pass(runs)
    assert not m.workflow_runs_pass(runs+[{'id':3,'workflow_id':9,'status':'queued','conclusion':None}])
    assert not m.workflow_runs_pass(runs+[{'id':4,'workflow_id':10,'status':'completed','conclusion':'failure'}])
    assert not m.workflow_runs_pass([])


@pytest.mark.parametrize('path,before,after,expected', [
    ('SKILL.md', b'---\nname: demo\nversion: 1.0.0\n---\nKeep instructions.\n', b'---\nname: demo\nversion: 1.0.1\n---\nKeep instructions.\n', True),
    ('skills/demo/SKILL.md', b'---\nversion: "1.0.0"\n---\nBody\n', b'---\nversion: "1.0.1"\n---\nBody\n', True),
    ('SKILL.md', b'---\nversion: 1.0.0\n---\nOld', b'---\nversion: 1.0.1\n---\nNew', False),
    ('SKILL.md', b'---\nversion: 1.0.0\nrequiredClientVersion: 2.0.0\n---\nBody', b'---\nversion: 1.0.1\nrequiredClientVersion: 3.0.0\n---\nBody', False),
    ('SKILL.md', b'---\nversion: 1.0.0\nversion: 1.0.0\n---\nBody', b'---\nversion: 1.0.1\nversion: 1.0.0\n---\nBody', False),
    ('SKILL.md', b'---\nversion: unknown\n---\nBody', b'---\nversion: latest\n---\nBody', False),
    ('script.py', b'version: 1.0.0', b'version: 1.0.1', False),
    ('README.md', b'---\nversion: 1.0.0\n---\nBody', b'---\nversion: 1.0.1\n---\nBody', False),
])
def test_only_proven_top_level_skill_version_change_is_automatic(path, before, after, expected):
    assert t.version_only_change(before, after, path) is expected


def test_absent_inapplicable_language_jobs_do_not_block_but_present_failures_do():
    # Registry-only pointer diffs may never schedule CodeQL or all language jobs.
    mandatory=['validate','translate','request']
    baseline=[check(name) for name in mandatory]
    assert m.checks_pass(baseline, [], mandatory)
    assert not m.checks_pass(baseline + [{**check('CodeQL'), 'conclusion':'failure'}], [], mandatory)
    assert not m.checks_pass(baseline + [{**check('Analyze (python)'), 'conclusion':'failure'}], [], mandatory)
    assert not m.checks_pass(baseline + [{**check('CodeQL'), 'status':'in_progress'}], [], mandatory)


def test_audit_only_publisher_is_bounded_and_never_writes(tmp_path):
    ids = ('first', 'second', 'third')
    cfg = {'tracking': {item: {'adapter': 'local-git', 'ref': 'a' * 40} for item in ids}}
    for item in ids:
        folder = tmp_path / 'skills' / item
        folder.mkdir(parents=True)
        (folder / 'catalog-metadata.v1.json').write_text('{}')
    report = tmp_path / 'tracked-results.json'
    with patch.object(publisher, 'ROOT', tmp_path), \
         patch.object(publisher, 'load_config', return_value=cfg), \
         patch.object(publisher, 'discover_target', return_value={'ref': 'b' * 40}) as discover, \
         patch.object(publisher, 'plan', return_value=({}, {'source': {'ref': 'b' * 40}})) as plan, \
         patch.object(publisher, 'publish') as publish, \
         patch.object(publisher, 'check_identity') as identity, \
         patch('sys.argv', ['publisher', '--limit', '2', '--report-file', str(report)]):
        publisher.main()
    publish.assert_not_called()
    identity.assert_not_called()
    assert discover.call_count == plan.call_count == 2
    rows = json.loads(report.read_text())
    assert [(row['id'], row['status']) for row in rows] == [
        ('first', 'audit-passed'), ('second', 'audit-passed'), ('third', 'not-checked')]


@pytest.mark.parametrize(('cli_flags', 'expected_drafts'), [
    (['--only-ready'], 0),
    (['--draft-limit', '1'], 1),
    (['--draft-limit', '0'], 2),
])
def test_tracked_late_validation_failure_respects_draft_policy(tmp_path, cli_flags, expected_drafts):
    ids = ('first', 'second')
    cfg = {'tracking': {item: {'adapter': 'local-git', 'ref': 'a' * 40} for item in ids}}
    for item in ids:
        folder = tmp_path / 'skills' / item
        folder.mkdir(parents=True)
        (folder / 'catalog-metadata.v1.json').write_text('{}')
    report = tmp_path / 'tracked-results.json'
    staged = []
    pushed = []
    opened = []
    removed = []
    candidate = []

    def fake_run(cmd, **kwargs):
        if cmd[:3] == ['git', 'worktree', 'add']:
            checkout = Path(cmd[4])
            checkout.mkdir()
            (checkout / 'existing.json').write_bytes(b'old admission')
        elif cmd[:2] == ['uv', 'run']:
            checkout = kwargs['cwd']
            assert (checkout / 'existing.json').read_bytes() == b'failed candidate'
            assert (checkout / 'new-receipt.json').read_bytes() == b'failed receipt'
            candidate.append(checkout)
            return subprocess.CompletedProcess(cmd, 1, b'[ERROR] mock catalog failure', b'')
        elif cmd[:2] == ['git', 'add']:
            assert len(cmd[3:]) == 1 and cmd[3].startswith('docs/update-reviews/')
            staged.append(json.loads((kwargs['cwd'] / cmd[3]).read_bytes()))
        elif cmd[:2] == ['git', 'push']:
            pushed.append(cmd)
        elif cmd[:3] == ['git', 'worktree', 'remove']:
            checkout = Path(cmd[4])
            assert (checkout / 'existing.json').read_bytes() == b'old admission'
            assert not (checkout / 'new-receipt.json').exists()
            removed.append(checkout)
        else:
            assert cmd[0] == 'git' and 'commit' in cmd
        return subprocess.CompletedProcess(cmd, 0, b'', b'')

    def fake_gh(*args):
        if args[:2] == ('pr', 'list'):
            return '[]'
        assert args[:2] == ('pr', 'create') and '--draft' in args
        opened.append(args)
        return 'https://example.test/pull/1'

    with patch.object(publisher, 'ROOT', tmp_path), \
         patch.object(publisher, 'load_config', return_value=cfg), \
         patch.object(publisher, 'discover_target', return_value={'ref': 'b' * 40}), \
         patch.object(publisher, 'plan', return_value=(
             {'existing.json': b'failed candidate', 'new-receipt.json': b'failed receipt'},
             {'source': {'ref': 'b' * 40}},
         )), \
         patch.object(publisher, 'check_identity'), \
         patch.object(publisher, 'gh', side_effect=fake_gh), \
         patch.object(publisher.subprocess, 'run', side_effect=fake_run), \
         patch('sys.argv', ['publisher', '--publish', *cli_flags, '--report-file', str(report)]):
        publisher.main()

    assert len(candidate) == len(removed) == 2
    assert len(staged) == len(pushed) == len(opened) == expected_drafts
    assert all(row['status'] == 'blocked' for row in staged)
    rows = json.loads(report.read_text())
    assert [row['status'] for row in rows] == ['manual-review-required'] * 2
    assert all('mock catalog failure' in row['reason'] for row in rows)


def test_local_watches_share_fetch_scope_changes_and_keep_observations_separate(tmp_path):
    import local_watches as w
    from unhealthy_report import render
    for name in ('docx', 'pdf'):
        folder = tmp_path / 'skills' / name
        folder.mkdir(parents=True)
        (folder / 'SKILL.md').write_text('local edits')
    group = dict(observedRef='a'*40, paths={'docx':'skills/docx', 'pdf':'skills/pdf'})
    cfg = dict(tracking={}, localWatches=[group])
    before = {b'skills/docx/SKILL.md': b'100644 blob a', b'skills/pdf/SKILL.md': b'100644 blob b'}
    after = {**before, b'skills/pdf/helper': b'100644 blob c'}
    with patch.object(w, 'snapshots', return_value='b'*40) as fetch, \
            patch.object(w, 'inventory', side_effect=[before, after]):
        rows = w.watch_local_sources(tmp_path, cfg)
        fetch.assert_called_once()
    assert [r['status'] for r in rows] == ['watch-unchanged', 'manual-review-required']
    assert all(r['baseline'] == 'observed' for r in rows)
    assert (folder / 'SKILL.md').read_text() == 'local edits'
    assert not render([], [], rows[:1])[1]
    assert render([], [], rows)[1]
    with patch.object(w, 'snapshots', return_value='b'*40), \
            patch.object(w, 'inventory', side_effect=[before, {**before, b'NOTICE': b'100644 blob d'}]):
        assert all(r['status'] == 'manual-review-required' for r in w.watch_local_sources(tmp_path, cfg))
    with patch.object(w, 'snapshots', side_effect=t.AuditBlocked('offline')):
        rows = w.watch_local_sources(tmp_path, cfg, {'pdf'})
        assert [(r['id'], r['status']) for r in rows] == [('pdf', 'not-checked')]
    with pytest.raises(t.AuditBlocked):
        w.scoped({b'skills/pdf/SKILL.md':b'120000 blob a'}, 'skills/pdf')


def test_watch_pinned_source_requires_matching_provenance(tmp_path):
    import local_watches as w
    folder = tmp_path / 'skills' / 'sample'
    folder.mkdir(parents=True)
    (folder / 'SKILL.md').write_text('local')
    (folder / 'catalog-metadata.v1.json').write_text(json.dumps({'provenance':{'content':{'ref':'b'*40}}}))
    group = dict(pinnedRef='a'*40, repoUrl='https://github.com/example/foo.git', paths={'sample':''})
    with patch.object(w, 'snapshots') as fetch:
        assert w.watch_local_sources(tmp_path, dict(tracking={}, localWatches=[group]))[0]['status'] == 'not-checked'
        fetch.assert_not_called()


def test_group_gate_checks_every_source_pin_file_and_receipt(tmp_path):
    from update_groups import group_branch, members
    names = ['sample', 'sample-zh']
    ref = 'b'*40
    branch = group_branch(names, ref)
    assert not members(branch.replace('sample-zh', 'sample'))
    assert not members('updates/group/../sample+sample-zh-' + ref[:12])
    pr = {'state':'open','draft':False,'user':{'login':'mashagua'},'number':1,
          'base':{'ref':'main','repo':{'full_name':m.REPO}},
          'head':{'ref':branch,'sha':'a'*40,'repo':{'full_name':m.REPO}}}
    assert not m.trusted_pr(dict(pr, labels=[{'name':'do-not-merge'}]))
    payload = {}
    for name in names:
        folder = tmp_path / 'skills' / name
        folder.mkdir(parents=True)
        entry = dict(id=name, source=dict(kind='git', repoUrl='https://github.com/example/foo.git',
                                          path='skills/'+name, ref='a'*40))
        meta = dict(governance=dict(availability='installable', compliance={'reviewedRef':ref}))
        (folder / 'entry.json').write_text(json.dumps(entry))
        (folder / 'catalog-metadata.v1.json').write_text(json.dumps(meta))
        payload[f'skills/{name}/entry.json'] = {'source':{'ref':ref}}
        payload[f'skills/{name}/catalog-metadata.v1.json'] = meta
        payload[f'skills/{name}/upstream-audit.v1.json'] = dict(id=name)
    files = [dict(filename=k,status='modified') for k in payload]
    def plan(root, name, head, reviewed):
        assert head == ref and not reviewed
        return {k:v for k,v in payload.items() if k.split('/')[1] == name}
    with patch.object(m,'git_plan',side_effect=plan), patch.object(m,'pages',return_value=files), \
            patch.object(m,'read_json',side_effect=lambda sha, path:payload[path]), \
            patch.object(m,'validate_record',return_value=[]) as check:
        assert m.assess(tmp_path, pr, {})
        assert check.call_count == 2
        check.side_effect = [[], ['bad receipt']]
        with pytest.raises(t.AuditBlocked, match='receipt'):
            m.assess(tmp_path, pr, {})
        files.append(dict(filename='extra',status='added'))
        with pytest.raises(t.AuditBlocked, match='scope'):
            m.assess(tmp_path, pr, {})
        payload['skills/sample-zh/entry.json']['source']['ref'] = ref[:12] + 'c'*28
        with pytest.raises(t.AuditBlocked, match='pin'):
            m.assess(tmp_path, pr, {})
        entry['source']['repoBranch'] = 'other'
        (folder / 'entry.json').write_text(json.dumps(entry))
        with pytest.raises(t.AuditBlocked, match='sources'):
            m.assess(tmp_path, pr, {})


def quota_fixture(pr, primary):
    head, base = pr['head']['sha'], pr['base']['sha']
    bot = {**copilot_fixture(pr), 'state':'COMMENTED',
           'body':m.QUOTA_MESSAGE + ' Try requesting a review at a lower effort level.'}
    substitute = {**primary, 'id':101, 'submitted_at':'2026-12-27T01:02:00Z',
                  'body':primary['body'] + f'\nmarket-reviewed-quota-fallback: {head} {base} 100'}
    return bot, substitute


def test_quota_requires_explicit_independent_approval_and_preserves_behavioral_scope():
    pr, primary = review_fixture()
    base = pr['base']['sha']
    bot, substitute = quota_fixture(pr,primary)
    with patch.object(m,'api',return_value={'user':primary['user'],'permission':'write'}) as api:
        with pytest.raises(t.AuditBlocked, match='quota'):
            m.require_review_evidence(pr,base,[primary,bot])
        api.assert_not_called()
        assert m.require_review_evidence(pr,base,[bot,substitute])
        substitute['body'] = '\n'.join(line for line in substitute['body'].splitlines()
                                       if 'no-expansion' not in line)
        assert not m.require_review_evidence(pr,base,[bot,substitute])


@pytest.mark.parametrize('case', [
    'author','bot','read','spoof','stale-head','stale-base','before-quota','other-quota',
    'missing','comment','changes','dismissed','expired','wrong-bot','stale-bot','forged-text','timeout',
])
def test_quota_fallback_fails_closed(case):
    pr, primary = review_fixture()
    base = pr['base']['sha']
    bot, substitute = quota_fixture(pr,primary)
    reviews = [bot,substitute]
    if case=='author': substitute['user']=pr['user']
    if case=='bot': substitute['user']['type']='Bot'
    if case=='stale-head': substitute['commit_id']='a'*40
    if case=='stale-base': substitute['body']=substitute['body'].replace(base,'c'*40)
    if case=='before-quota': substitute['submitted_at']='2026-12-27T00:59:00Z'
    if case=='other-quota': substitute['body']+='1'
    if case=='missing': substitute['body']=''
    if case=='comment': substitute['state']='COMMENTED'
    if case=='changes': reviews.append({**primary,'id':102,'state':'CHANGES_REQUESTED'})
    if case=='dismissed': reviews.append({**substitute,'id':102,'state':'DISMISSED'})
    if case=='expired': reviews.append({**bot,'id':102,'body':'No findings'})
    if case=='wrong-bot': bot['user']['id']=99
    if case=='stale-bot': bot['commit_id']='a'*40
    if case=='forged-text': bot['body']+=' Other findings'
    if case=='timeout': reviews.remove(bot)
    permission = {'permission':'read' if case=='read' else 'write',
                  'user':pr['user'] if case=='spoof' else substitute['user']}
    with patch.object(m,'api',return_value=permission), pytest.raises(t.AuditBlocked):
        m.require_review_evidence(pr,base,reviews)


def test_refresh_wait_late_approval_and_withdrawal_without_merge_or_duplicate_writes(monkeypatch):
    monkeypatch.delenv('GITHUB_STEP_SUMMARY',raising=False)
    pr, human = review_fixture()
    pr['number'] = 123
    base, head = pr['base']['sha'], pr['head']['sha']
    reviews, statuses = [], []
    def pages(path):
        return reviews if '/reviews?' in path else statuses
    def post(*args):
        assert args[:4] == ('api','--method','POST',f'repos/{m.REPO}/statuses/{head}')
        fields = dict(arg.split('=',1) for arg in args[4:] if arg!='-f')
        assert fields['context']==m.REVIEW_STATUS
        statuses.append({'id':len(statuses)+1,**fields})
    with patch.object(m,'api',return_value={'permission':'write','user':human['user']}), \
         patch.object(m,'pages',side_effect=pages), patch.object(m,'gh',side_effect=post):
        m.refresh_review_status(pr,base)
        m.refresh_review_status(pr,base)
        assert [s['state'] for s in statuses]==['pending']
        reviews.extend([human,copilot_fixture(pr)])
        m.refresh_review_status(pr,base)
        reviews.append({**human,'id':102,'state':'DISMISSED'})
        m.refresh_review_status(pr,base)
        assert [s['state'] for s in statuses]==['pending','success','pending']
        assert not m.checks_pass([check('validate')],statuses,[m.REVIEW_STATUS])


def test_refresh_before_clean_check_is_status_only_and_provides_quota_instructions(tmp_path,monkeypatch):
    from types import SimpleNamespace
    import sys
    pr,human=review_fixture()
    base,head=pr['base']['sha'],pr['head']['sha']
    pr.update(number=77,state='open',draft=False,mergeable_state='unstable')
    pr['base'].update(ref='main',repo={'full_name':m.REPO})
    pr['head'].update(ref='updates/sample',repo={'full_name':m.REPO})
    quota,approval=quota_fixture(pr,human)
    summary=tmp_path/'summary.md'
    monkeypatch.setenv('GITHUB_STEP_SUMMARY',str(summary))
    def pages(path):
        if '/pulls?' in path: return [pr]
        if '/reviews?' in path: return [quota,{**human,'body':'irrelevant text'}]
        if '/statuses?' in path: return []
        raise AssertionError(path)
    with patch.object(sys,'argv',['gate','--refresh-reviews']), \
         patch.object(m.subprocess,'run',return_value=SimpleNamespace(stdout=base)), \
         patch.object(m,'api',side_effect=[{'commit':{'sha':base}},pr]), \
         patch.object(m,'pages',side_effect=pages), patch.object(m,'gh') as gh:
        m.main()
        gh.assert_called_once()
        assert gh.call_args.args[:4]==('api','--method','POST',f'repos/{m.REPO}/statuses/{head}')
        assert 'state=pending' in gh.call_args.args
    body=summary.read_text()
    assert approval['body'].splitlines()[-1] in body
    assert f'market-reviewed-update: {head} {base}' in body and 'irrelevant text' not in body


@pytest.mark.parametrize('draft',[True,False])
@pytest.mark.parametrize('publisher_kind',['git','tracked'])
def test_only_creation_uses_bot_and_requests_human_on_ready(publisher_kind,draft):
    import os
    import propose_upstream_updates as propose
    args = ['pr','create','--repo',m.REPO,'--head','updates/sample']
    if draft:
        args.append('--draft')
    with patch.dict(os.environ, {'GITHUB_REPOSITORY':m.REPO,'GITHUB_REF':'refs/heads/main',
                                 'MARKET_PR_TOKEN':'bot','GH_TOKEN':'maintainer'},clear=True), \
         patch.object(t.subprocess,'run') as run:
        if publisher_kind=='git':
            propose.run('gh',*args)
        else:
            publisher.gh(*args)
        call = run.call_args
        assert call.kwargs['env']['GH_TOKEN']=='bot'
        assert ('--reviewer' in call.args[0]) == (not draft)
        if not draft:
            assert call.args[0][-2:]==('--reviewer','mashagua')
        assert os.environ['GH_TOKEN']=='maintainer'
        propose.run('git','push','origin','branch')
        assert run.call_args.kwargs['env'] is None
        t.gh('api','user')
        assert run.call_args.kwargs['env'] is None


@pytest.mark.parametrize('token,ref',[('', 'main'),('maintainer','main'),('bot','feature')])
def test_no_maintainer_fallback_or_push_without_separate_bot(token,ref):
    import os
    with patch.dict(os.environ, {'GITHUB_REPOSITORY':m.REPO,'GITHUB_REF':'refs/heads/'+ref,
                                 'MARKET_PR_TOKEN':token,'GH_TOKEN':'maintainer'},clear=True), \
         patch.object(t,'check_identity'), patch.object(t.subprocess,'run') as run:
        with pytest.raises(t.AuditBlocked):
            t.check_publisher_identity()
        with pytest.raises(t.AuditBlocked):
            t.gh('pr','create')
        run.assert_not_called()


def test_bot_created_update_allows_designated_reviewer_with_or_without_quota():
    pr,human = review_fixture()
    pr['user'] = {'login':'github-actions[bot]','id':41898282,'type':'Bot'}
    pr.update(state='open',draft=False)
    pr['head']['repo']={'full_name':m.REPO}
    pr['base'].update(ref='main',repo={'full_name':m.REPO})
    assert m.trusted_pr(pr)
    human['user'] = {'login':'mashagua','id':15317403,'type':'User'}
    base=pr['base']['sha']
    with patch.object(m,'api',return_value={'permission':'write','user':human['user']}):
        assert m.require_review_evidence(pr,base,[copilot_fixture(pr),human])
        assert m.require_review_evidence(pr,base,list(quota_fixture(pr,human)))
    with patch.object(m,'api') as permission:
        for field,value in [('id',99),('login','other[bot]'),('type','User')]:
            spoof=dict(pr,user={**pr['user'],field:value})
            assert not m.trusted_pr(spoof)
            assert not m.human_clearance(spoof,base,[human])[0]
        for user in (pr['user'],dict(human['user'],id=99),dict(human['user'],login='other')):
            assert not m.human_clearance(pr,base,[dict(human,user=user)])[0]
        permission.assert_not_called()
