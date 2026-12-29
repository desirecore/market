#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6.0"]
# ///
"""Trusted-base, fail-closed exact-head update merge gate. Labels/receipts are NOT authority.

Never checkout/import/run PR files. Recompute proposals from main plus independently
fetched upstream bytes, then compare the entire proposed diff. No admin bypass.
"""
from __future__ import annotations
import argparse
import base64
import copy
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
from audit_skill_update import AuditBlocked, audit_update, git, tree
from automated_review import validate_record
from update_groups import members, single_id, source_key, group_branch
from tracked_updates import CONFIG, LOGIN, check_identity, discover_target, gh, load_config, plan, version_only_change

ROOT = Path(__file__).resolve().parents[2]
REPO = 'desirecore/market'
REVIEW_STATUS = 'market/upstream-review'
QUOTA_MESSAGE = ('Copilot was unable to review this pull request because the user who requested '
                 'the review has insufficient remaining quota.')
COPILOT_ID = 175728472
COPILOT_LOGIN = 'copilot-pull-request-reviewer[bot]'
SUBMITTED_AT = r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z'
SHA = r'[a-f0-9]{40}'
REQUEST_WORKFLOW = (275445627, '.github/workflows/auto-request-copilot-review.yml', 'pull_request')
CODEQL_WORKFLOW = (374080789, 'dynamic/github-code-scanning/codeql', 'dynamic')
ACTIONS_APP = ('github-actions', 15368)
CODEQL_APP = ('github-advanced-security', 57789)


def api(path):
    return json.loads(gh('api',path))


def pages(path, field=None):
    result=json.loads(gh('api','--paginate','--slurp',path))
    return [item for page in result for item in (page[field] if field else page)]


def read_json(ref,path):
    obj=api(f'repos/{REPO}/contents/{path}?ref={ref}')
    if obj.get('encoding')!='base64':
        raise AuditBlocked('candidate metadata is not a bounded file')
    return json.loads(base64.b64decode(obj['content']))


def canonical(value):
    result=copy.deepcopy(value)
    if not isinstance(result,dict):
        return result
    if 'reviewedAt' in result:
        result['reviewedAt']='<audit-time>'
    if 'governance' in result:
        result['governance']['compliance']['reviewedAt']='<audit-day>'
    for key in ('reviewedAt','catalogUpdatedAt','upstreamObservedAt'):
        field=result.get('timestamps',{}).get(key)
        if isinstance(field,dict) and 'value' in field:
            field['value']='<audit-time>'
    return result


def checks_pass(checks, statuses, required):
    for name in required:
        if name == REVIEW_STATUS:  # Commit status, not an Actions job.
            if not any(s.get('context') == name for s in statuses):
                return False
            continue
        expected_app = CODEQL_APP if name == 'CodeQL' else ACTIONS_APP
        if not any(c.get('name') == name
                   and ((c.get('app') or {}).get('slug'), (c.get('app') or {}).get('id')) == expected_app
                   for c in checks):
            return False
    latest_statuses={}
    for status in sorted(statuses,key=lambda s:s.get('id',0)):
        latest_statuses[status.get('context','')]=status
    # The API is already filter=latest. Do not collapse same-name results
    # from different check suites/apps and hide a real failure behind green.
    return (bool(checks) and all(c.get('status')=='completed' and c.get('conclusion')=='success' for c in checks)
            and all(s.get('state')=='success' for s in latest_statuses.values()))

def workflow_runs_pass(runs):
    latest={}
    for run in sorted(runs,key=lambda r:r.get('id',0)):
        latest[run.get('workflow_id',run.get('name'))]=run
    return bool(latest) and all(r.get('status')=='completed' and r.get('conclusion')=='success' for r in latest.values())


def positive_id(value):
    return type(value) is int and value > 0


def exact_workflow_run(runs, spec, head):
    workflow_id, path, event = spec
    metadata = api(f'repos/{REPO}/actions/workflows/{workflow_id}')
    if (metadata.get('id') != workflow_id or metadata.get('path') != path
            or metadata.get('state') != 'active'):
        raise AuditBlocked(f'expected official workflow is not active/verified: {path}')
    matches = [run for run in runs if run.get('workflow_id') == workflow_id]
    if not matches or any(not positive_id(run.get('id')) for run in matches):
        raise AuditBlocked(f'missing exact-head official workflow run: {path}')
    run = max(matches, key=lambda item:item['id'])
    if (run.get('path') != path or run.get('event') != event or run.get('head_sha') != head
            or (run.get('repository') or {}).get('full_name') != REPO
            or (run.get('head_repository') or {}).get('full_name') != REPO
            or run.get('status') != 'completed' or run.get('conclusion') != 'success'
            or not positive_id(run.get('run_attempt')) or not positive_id(run.get('check_suite_id'))):
        raise AuditBlocked(f'official current-head workflow evidence incomplete: {path}')
    return run


def trusted_completed_check(check, head, app, suite=None):
    identity = check.get('app') or {}
    actual_suite = (check.get('check_suite') or {}).get('id')
    return (positive_id(check.get('id')) and check.get('head_sha') == head
            and (identity.get('slug'), identity.get('id')) == app
            and check.get('status') == 'completed' and check.get('conclusion') == 'success'
            and positive_id(actual_suite) and (suite is None or actual_suite == suite))


def exact_named_check(checks, name, head, app, suite=None):
    candidates = [check for check in checks if check.get('name') == name]
    if not candidates or any(not positive_id(check.get('id')) for check in candidates):
        raise AuditBlocked(f'missing exact-head required check: {name}')
    check = max(candidates,key=lambda item:item['id'])
    if not trusted_completed_check(check,head,app,suite):
        raise AuditBlocked(f'unverified official current-head check: {name}')
    return check


def exact_run_jobs(run):
    run_id, attempt = run['id'], run['run_attempt']
    responses = json.loads(gh('api','--paginate','--slurp',
        f'repos/{REPO}/actions/runs/{run_id}/attempts/{attempt}/jobs?per_page=100'))
    if not isinstance(responses,list) or not responses or any(
            not isinstance(page,dict) or not isinstance(page.get('jobs'),list)
            or not positive_id(page.get('total_count')) for page in responses):
        raise AuditBlocked('official workflow selected job inventory unavailable')
    total = responses[0]['total_count']
    jobs = [job for page in responses for job in page['jobs']]
    if (any(page['total_count'] != total for page in responses) or len(jobs) != total
            or any(not isinstance(job,dict) or not positive_id(job.get('id')) for job in jobs)
            or len({job['id'] for job in jobs}) != total):
        raise AuditBlocked('official workflow selected job inventory incomplete')
    return jobs


def require_expected_workflows(checks,runs,head):
    """Future upstream requests are intentionally scheduled for every head.
    The active Market CodeQL setup chooses applicable languages server-side;
    the complete real run and its actual selected jobs, not a fixed language list
    or missing API rows, establish that inventory. No failure is exempted.
    """
    request = exact_workflow_run(runs,REQUEST_WORKFLOW,head)
    request_check = exact_named_check(checks,'request',head,ACTIONS_APP,request['check_suite_id'])
    if request_check.get('details_url') != f"https://github.com/{REPO}/actions/runs/{request['id']}/job/{request_check['id']}":
        raise AuditBlocked('request check is not linked to the official current-head workflow')
    # The workflow run ID and suite survive a rerun. A green check from an
    # older attempt cannot substitute for the actual current request job.
    request_jobs = exact_run_jobs(request)
    if len(request_jobs) != 1:
        raise AuditBlocked('official request current-attempt job inventory is not the expected singleton')
    job = request_jobs[0]
    if (job.get('name') != 'request' or job['id'] != request_check['id']
            or job.get('run_id') != request['id'] or job.get('run_attempt') != request['run_attempt']
            or job.get('head_sha') != head or job.get('status') != 'completed' or job.get('conclusion') != 'success'
            or job.get('check_run_url') != f"https://api.github.com/repos/{REPO}/check-runs/{request_check['id']}"):
        raise AuditBlocked('official current-attempt request job/check missing, failed or stale')
    codeql = exact_workflow_run(runs,CODEQL_WORKFLOW,head)
    # The Advanced Security aggregate has its own suite, distinct from the
    # Actions suite that owns individual selected Analyze jobs.
    exact_named_check(checks,'CodeQL',head,CODEQL_APP)
    jobs = exact_run_jobs(codeql)
    if not jobs or not any(isinstance(job.get('name'),str) and job['name'].startswith('Analyze (') for job in jobs):
        raise AuditBlocked('official CodeQL analysis selection unavailable; do not infer nonapplicability')
    by_id = {check.get('id'):check for check in checks}
    for job in jobs:
        check = by_id.get(job['id'])
        if (job.get('run_id') != codeql['id'] or job.get('run_attempt') != codeql['run_attempt']
                or job.get('head_sha') != head or job.get('status') != 'completed' or job.get('conclusion') != 'success'
                or job.get('check_run_url') != f"https://api.github.com/repos/{REPO}/check-runs/{job['id']}"
                or not check or job.get('name') != check.get('name')
                or not trusted_completed_check(check,head,ACTIONS_APP,codeql['check_suite_id'])):
            raise AuditBlocked('official CodeQL selected job/check missing, failed or unverified')


def actions_author(user):
    return (user.get('login') == 'github-actions[bot]' and user.get('type') == 'Bot'
            and positive_id(user.get('id')) and user['id'] == 41898282)


def trusted_pr(pr):
    if any(label.get('name', '').strip().lower() in {'hold', 'wip', 'do-not-merge'}
           for label in pr.get('labels', [])):
        return False
    return (pr.get('state')=='open' and not pr.get('draft') and not pr.get('merged')
            and (pr.get('user',{}).get('login')==LOGIN or actions_author(pr.get('user',{})))
            and pr.get('base',{}).get('ref')=='main'
            and pr.get('base',{}).get('repo',{}).get('full_name')==REPO
            and pr.get('head',{}).get('repo',{}).get('full_name')==REPO)


def git_plan(root,item_id,head,reviewed=False):
    folder=root/'skills'/item_id
    entry=json.loads((folder/'entry.json').read_text())
    metadata=json.loads((folder/'catalog-metadata.v1.json').read_text())
    source=entry['source']
    remote=subprocess.run(['git','ls-remote',source['repoUrl'],('refs/heads/'+source['repoBranch']) if source.get('repoBranch') else 'HEAD'],check=True,capture_output=True,text=True).stdout.split()
    if not remote or remote[0]!=head:
        raise AuditBlocked('upstream HEAD moved; a fresh proposal/audit is required')
    review_path=folder/'special-review.v1.json'
    review=json.loads(review_path.read_text()) if review_path.exists() else None
    if review and (review.get('excludePaths') or any(k.startswith('accepted') for k in review)):
        raise AuditBlocked('special exceptions require human review, not automatic merge')
    updated,sidecar,report=audit_update(entry,metadata,{'ref':source['ref'],'head':head},special_review=review)
    # Do not infer unchanged payload from the PR's own JSON. Read actual pinned trees.
    with tempfile.TemporaryDirectory(prefix='market-merge-delta-') as tmp:
        repo=Path(tmp)
        git(repo,'init','--quiet')
        git(repo,'fetch','--quiet','--no-tags','--depth=1',source['repoUrl'],source['ref'],head)
        paths=[c['path'] for c in entry.get('children',[])] or [source.get('path','')]
        budgets=(review or {}).get('budgetExemptPaths',[])
        for path in paths:
            before,after=tree(repo,source['ref'],path,[],budgets),tree(repo,head,path,[],budgets)
            if set(before)!=set(after) or any(before[p][0]!=after[p][0] for p in before):
                raise AuditBlocked('installed file scope or permissions changed; explicit policy review required')
            if before!=after and not reviewed:
                for name in before:
                    if before[name] == after[name]:
                        continue
                    old_bytes = git(repo, 'show', source['ref'] + ':' + name)
                    new_bytes = git(repo, 'show', head + ':' + name)
                    if not version_only_change(old_bytes, new_bytes, name):
                        raise AuditBlocked('behavioral payload changed: exact-head maintainer no-expansion review required')
    return {f'skills/{item_id}/entry.json':updated,f'skills/{item_id}/catalog-metadata.v1.json':sidecar,
            f'skills/{item_id}/upstream-audit.v1.json':report}


def assess(root,pr,cfg,reviewed=False):
    if not trusted_pr(pr):
        raise AuditBlocked('not a trusted same-repository update PR')
    branch=pr['head']['ref']
    prefix='tracked-updates/' if branch.startswith('tracked-updates/') else 'updates/'
    if not branch.startswith(prefix):
        raise AuditBlocked('not an update branch')
    # Bind id against trusted main's real IDs; never derive arbitrary filesystem paths.
    ids=[p.name for p in (root/'skills').iterdir() if p.is_dir()]
    group = members(branch)
    names = group or (single_id(branch),)
    if not set(names) <= set(ids):
        raise AuditBlocked('ambiguous/unregistered update id')
    if any((root/'skills'/name/'upstream-health-hold.json').exists() for name in names):
        raise AuditBlocked('held update')
    for name in names:
        review_path = root/'skills'/name/'special-review.v1.json'
        review = json.loads(review_path.read_text()) if review_path.exists() else None
        if review is not None and (not isinstance(review, dict) or review.get('excludePaths')
                                   or any(k.startswith('accepted') for k in review)):
            raise AuditBlocked('special exceptions require human review, not automatic merge')
    item_id = names[0]
    if group:
        keys = [source_key(root/'skills'/name) for name in names]
        if (None in keys or len({k[:2] for k in keys}) != 1
                or len({k[2] for k in keys}) != len(names)):
            raise AuditBlocked('incompatible group sources')
    if prefix=='tracked-updates/':
        target=discover_target(root,item_id,cfg['tracking'][item_id])
        result=plan(root,item_id,cfg,target)
        if result is None or (not (result[1].get('identicalInstalledPayload') is True or result[1].get('versionOnlyInstalledPayload') is True) and not reviewed):
            raise AuditBlocked('installed payload changed or proposal stale; manual review required')
        expected={p:json.loads(b) if p.endswith('.json') else b for p,b in result[0].items()}
    else:
        expected = {}
        target = None
        for name in names:
            ref = read_json(pr['head']['sha'], f'skills/{name}/entry.json')['source']['ref']
            if group and (not re.fullmatch('[a-f0-9]{40}', ref) or group_branch(group, ref) != branch
                          or (target is not None and target != ref)):
                raise AuditBlocked('inconsistent group pin')
            target = ref
            expected.update(git_plan(root, name, ref, reviewed=reviewed))
    files=pages(f"repos/{REPO}/pulls/{pr['number']}/files?per_page=100")
    if len(files)!=len(expected) or {f['filename'] for f in files}!=set(expected) or any(f['status'] in ('removed','renamed') for f in files):
        raise AuditBlocked('candidate diff differs from independently regenerated scope')
    for path,value in expected.items():
        if canonical(read_json(pr['head']['sha'],path))!=canonical(value):
            raise AuditBlocked('candidate content differs from fresh trusted-base audit')
    for item_id in names:
        metadata=read_json(pr['head']['sha'],f'skills/{item_id}/catalog-metadata.v1.json')
        report=read_json(pr['head']['sha'],f'skills/{item_id}/upstream-audit.v1.json')
        if validate_record(metadata,report):
            raise AuditBlocked('candidate receipt binding is invalid')
    return True


def submitted_approval(review, head):
    return (review.get('state') == 'APPROVED' and review.get('commit_id') == head
            and isinstance(review.get('submitted_at'), str)
            and re.fullmatch(SUBMITTED_AT, review['submitted_at']) is not None)


def current_copilot_review(reviews, head):
    """Only the latest authentic submission can open either review route."""
    if not isinstance(head, str) or not re.fullmatch(SHA, head) or not isinstance(reviews, list) or any(
            not isinstance(r, dict) or not isinstance(r.get('user'), dict) for r in reviews):
        return None
    bot = [r for r in reviews if r['user'].get('id') == COPILOT_ID
           and r['user'].get('login') == COPILOT_LOGIN and r['user'].get('type') == 'Bot']
    if not bot or any(not positive_id(r.get('id')) for r in bot):
        return None
    latest = max(bot, key=lambda r:r['id'])
    if (latest.get('commit_id') != head or not isinstance(latest.get('submitted_at'), str)
            or not re.fullmatch(SUBMITTED_AT, latest['submitted_at'])):
        return None
    return latest


def human_clearance(pr, base, reviews, quota=None):
    """Exact head AND current base, approved by a different real maintainer.
    The explicit base marker is necessary because the review API has commit_id
    (head) but no audited base field. An additional existing no-expansion marker
    is needed for a substantive installed-content change; audits cannot be waived.
    Returns (approved, no_expansion). A request, comment or label is not approval.
    """
    head = pr['head']['sha']
    author = pr.get('user') or {}
    if (not isinstance(head, str) or not isinstance(base, str)
            or not re.fullmatch(SHA, head) or not re.fullmatch(SHA, base)
            or pr.get('base', {}).get('sha') != base
            or not (actions_author(author) or (author.get('type') == 'User'
                    and author.get('login') == LOGIN and positive_id(author.get('id'))))):
        return False, False
    if not isinstance(reviews, list) or any(not isinstance(r, dict) or not isinstance(r.get('user'), dict) for r in reviews):
        return False, False
    latest, identities, logins = {}, {}, {}
    for review in reviews:
        user = review['user']
        if (not positive_id(review.get('id')) or not positive_id(user.get('id'))
                or not isinstance(user.get('login'), str) or not user['login']
                or user.get('type') not in ('User','Bot')
                or review.get('state') not in ('APPROVED','CHANGES_REQUESTED','DISMISSED','PENDING','COMMENTED')):
            return False, False
        key, login = user['id'], user['login'].casefold()
        identity = (login,user['type'])
        # Review IDs for the same user survive a rename; ambiguous identity
        # observations or conflicting login mappings cannot authorize anything.
        if (key in identities and identities[key] != identity
                or login in logins and logins[login] != key):
            return False, False
        if (key == author['id']) != (login == author['login'].casefold()):
            return False, False
        identities[key], logins[login] = identity, key
        if review['state'] != 'COMMENTED':  # A comment creates no decision or clearance.
            if key not in latest or latest[key]['id'] < review['id']:
                latest[key] = review
    if any(r['state'] == 'CHANGES_REQUESTED' for r in latest.values()):
        return False, False
    marker = 'market-reviewed-update: ' + head + ' ' + base
    no_expansion_marker = 'market-reviewed-no-expansion: ' + head
    fallback_marker = (f"market-reviewed-quota-fallback: {head} {base} {quota['id']}" if quota else None)
    approved = no_expansion = False
    for review in latest.values():
        user = review['user']
        login = user['login']
        body = review.get('body')
        if (login.casefold() == author['login'].casefold() or user['id'] == author['id']
                or user.get('type') != 'User' or not re.fullmatch(r'[A-Za-z0-9-]+',login)
                or not submitted_approval(review, head)
                or not isinstance(body, str)):
            continue
        if actions_author(author) and (login != LOGIN or user['id'] != 15317403):
            continue
        lines = body.splitlines()
        if marker not in lines:
            continue
        # A regular approval must not silently turn into a quota override.
        if quota and (fallback_marker not in lines or review['submitted_at'] <= quota['submitted_at']):
            continue
        permission = api(f'repos/{REPO}/collaborators/{login}/permission')
        if not isinstance(permission,dict) or not isinstance(permission.get('user'),dict):
            return False, False
        permission_user = permission['user']
        if (not positive_id(permission_user.get('id')) or permission_user.get('id') != user['id'] or permission_user.get('type') != 'User'
                or not isinstance(permission_user.get('login'),str)
                or permission_user['login'].casefold() != login.casefold()):
            return False, False
        if permission.get('permission') in ('admin','maintain','write'):
            approved = True
            no_expansion |= no_expansion_marker in lines
    return approved, no_expansion


def reviewed_no_expansion(pr, reviews, base):
    return human_clearance(pr, base, reviews)[1]


def quota_exhausted(bot):
    return (bot is not None and bot.get('state') == 'COMMENTED'
            and bot.get('body') in (QUOTA_MESSAGE, QUOTA_MESSAGE + ' Try requesting a review at a lower effort level.'))


def require_review_evidence(pr, base, reviews):
    bot = current_copilot_review(reviews, pr['head']['sha'])
    quota = bot if quota_exhausted(bot) else None
    if not quota and (not bot or bot.get('state') != 'APPROVED'):
        raise AuditBlocked('Copilot approval unavailable for current head; waiting for review')
    approved, no_expansion = human_clearance(pr, base, reviews, quota)
    if not approved:
        if quota:
            raise AuditBlocked(f"Copilot quota #{quota['id']}: independent approval with quota fallback required")
        raise AuditBlocked('explicit independent human exact-head/base approval missing, withdrawn or stale')
    return no_expansion


def refresh_review_status(pr, base):
    """Publish only changed review decisions. Never use status alone to authorize merging."""
    number, head = pr['number'], pr['head']['sha']
    reviews = pages(f'repos/{REPO}/pulls/{number}/reviews?per_page=100')
    try:
        require_review_evidence(pr, base, reviews)
        state, reason = 'success', 'Review requirements met for current head and base'
    except AuditBlocked as exc:
        state, reason = 'pending', str(exc)
    # Only numeric IDs and validated SHAs enter the summary, never review prose.
    summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary and positive_id(number) and re.fullmatch(SHA, base) and re.fullmatch(SHA, head):
        bot = current_copilot_review(reviews, head)
        with open(summary, 'a', encoding='utf-8') as out:
            print(f'### [#{number}](https://github.com/{REPO}/pull/{number}) · {state} — {reason}\n', file=out)
            if state == 'pending' and bot and (quota_exhausted(bot) or bot.get('state') == 'APPROVED'):
                reviewer = LOGIN if actions_author(pr['user']) else '一名非作者维护者'
                print(f'请由 {reviewer} 独立复核后在 Approve 中填写以下内容。'
                      '如涉及行为变化，仍须另行确认范围未扩大。\n', file=out)
                print(f'```text\nmarket-reviewed-update: {head} {base}', file=out)
                if quota_exhausted(bot):
                    print(f"market-reviewed-quota-fallback: {head} {base} {bot['id']}", file=out)
                print('```\n', file=out)
    statuses = pages(f'repos/{REPO}/commits/{head}/statuses?per_page=100')
    latest = max((s for s in statuses if s.get('context') == REVIEW_STATUS),
                 key=lambda s:s['id'], default={})
    if (latest.get('state'), latest.get('description')) != (state, reason):
        gh('api', '--method', 'POST', f'repos/{REPO}/statuses/{head}',
           '-f', 'context='+REVIEW_STATUS, '-f', 'state='+state, '-f', 'description='+reason,
           '-f', f'target_url=https://github.com/{REPO}/blob/{base}/docs/verified-update-automation.md#review-recovery')
    report_decision(number, 'reviewed' if state == 'success' else 'held', head, base, reason)


def report_decision(number, decision, head, base, reason, merged_sha=None):
    result = {'number':number,'decision':decision,'head':head,'base':base,'reason':reason}
    if merged_sha is not None:
        result['mergedSha'] = merged_sha
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


def strict_updates_required(rules):
    for rule in rules:
        params = rule.get('parameters') or {}
        names = {c.get('context') for c in params.get('required_status_checks', [])}
        if (rule.get('type') == 'required_status_checks'
                and params.get('strict_required_status_checks_policy') is True
                and {'validate', 'translate'} <= names):
            return True
    return False


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--merge',action='store_true')
    mode.add_argument('--refresh-reviews',action='store_true')
    args=parser.parse_args()
    if args.merge:
        check_identity()
    cfg=load_config(ROOT)
    if not {'validate','translate',REVIEW_STATUS,'request','CodeQL'} <= set(cfg['requiredChecks']):
        raise AuditBlocked('trusted update configuration omits an expected check')
    base=api(f'repos/{REPO}/branches/main')['commit']['sha']
    local=subprocess.run(['git','rev-parse','HEAD'],cwd=ROOT,check=True,capture_output=True,text=True).stdout.strip()
    if local!=base:
        raise AuditBlocked('trusted checkout is not current main; rerun on fresh main')
    refresh_failed = False
    for summary in pages(f'repos/{REPO}/pulls?state=open&base=main&per_page=100'):
        if not summary.get('head',{}).get('ref','').startswith(('updates/','tracked-updates/')):
            continue
        number=summary['number']
        head=summary.get('head', {}).get('sha')
        try:
            pr=api(f'repos/{REPO}/pulls/{number}')
            head=pr['head']['sha']
            if not trusted_pr(pr) or not isinstance(head, str) or not re.fullmatch(SHA, head):
                raise AuditBlocked('not a trusted same-repository update PR or invalid head')
            if (pr.get('base', {}).get('sha') != base
                    or pr['head']['ref'] != summary['head']['ref']):
                raise AuditBlocked('candidate base or branch moved')
            if args.refresh_reviews:
                refresh_review_status(pr, base)
                continue
            if pr.get('mergeable') is not True or pr.get('mergeable_state')!='clean':
                raise AuditBlocked('not clean/up-to-date; protection/review/checks may block')
            comparison=api(f"repos/{REPO}/compare/{base}...{head}")
            if comparison.get('behind_by')!=0 or comparison.get('merge_base_commit',{}).get('sha')!=base:
                raise AuditBlocked('behind main; normal branch update and fresh checks required')
            reviews=pages(f'repos/{REPO}/pulls/{number}/reviews?per_page=100')
            reviewed=require_review_evidence(pr,base,reviews)
            assess(ROOT,pr,cfg,reviewed=reviewed)
            checks=pages(f"repos/{REPO}/commits/{head}/check-runs?filter=latest&per_page=100",'check_runs')
            statuses=pages(f"repos/{REPO}/commits/{head}/statuses?per_page=100")
            runs=pages(f"repos/{REPO}/actions/runs?head_sha={head}&per_page=100",'workflow_runs')
            if not workflow_runs_pass(runs):
                raise AuditBlocked('exact-head workflow runs are unfinished/not successful')
            if not checks_pass(checks,statuses,cfg['requiredChecks']):
                raise AuditBlocked('exact-head checks are incomplete/not successful')
            require_expected_workflows(checks,runs,head)
            fresh=api(f'repos/{REPO}/pulls/{number}')
            if (not trusted_pr(fresh) or fresh.get('mergeable') is not True or fresh.get('mergeable_state')!='clean'
                    or fresh['head']['sha']!=head or fresh['base']['sha']!=base
                    or api(f'repos/{REPO}/branches/main')['commit']['sha']!=base):
                raise AuditBlocked('head/base moved; rerun audit for the new SHA')
            # Review/CI can regress while an independent audit or permission read is in progress.
            checks=pages(f"repos/{REPO}/commits/{head}/check-runs?filter=latest&per_page=100",'check_runs')
            statuses=pages(f"repos/{REPO}/commits/{head}/statuses?per_page=100")
            runs=pages(f"repos/{REPO}/actions/runs?head_sha={head}&per_page=100",'workflow_runs')
            if not workflow_runs_pass(runs) or not checks_pass(checks,statuses,cfg['requiredChecks']):
                raise AuditBlocked('exact-head checks or workflow runs regressed during review')
            require_expected_workflows(checks,runs,head)
            final=api(f'repos/{REPO}/pulls/{number}')
            if (not trusted_pr(final) or final.get('mergeable') is not True or final.get('mergeable_state')!='clean'
                    or final['head']['sha']!=head or final['base']['sha']!=base
                    or api(f'repos/{REPO}/branches/main')['commit']['sha']!=base):
                raise AuditBlocked('head/base moved during final review; rerun')
            reviews=pages(f'repos/{REPO}/pulls/{number}/reviews?per_page=100')
            final_reviewed=require_review_evidence(final,base,reviews)
            if reviewed and not final_reviewed:
                raise AuditBlocked('exact-head maintainer behavioral clearance was withdrawn or became stale')
            # GitHub must atomically reject a behind-base merge if main moves after the final read.
            if not strict_updates_required(api(f'repos/{REPO}/rules/branches/main')):
                raise AuditBlocked('strict server-side up-to-date/check rules required; no bypass')
            if args.merge:
                check_identity()
                result=json.loads(gh('api','--method','PUT',f'repos/{REPO}/pulls/{number}/merge',
                    '-f','merge_method=squash','-f','sha='+pr['head']['sha']))
                if not result.get('merged'):
                    raise AuditBlocked('GitHub protection rejected merge; no bypass')
                report_decision(number,'eligible',head,base,'independently audited exact candidate merged',result['sha'])
                break  # main moved. Next run must recompute every remaining candidate.
            report_decision(number,'eligible',head,base,'independently audited exact candidate; verification-only')
        except (AuditBlocked,KeyError,ValueError,OSError,subprocess.SubprocessError) as exc:
            report_decision(number,'held',head,base,str(exc) if isinstance(exc,AuditBlocked) else type(exc).__name__)
            if args.refresh_reviews and not isinstance(exc, AuditBlocked):
                refresh_failed = True
    if refresh_failed:
        raise AuditBlocked('review refresh incomplete; retry on the next event or scheduled scan')


if __name__=='__main__':
    main()
