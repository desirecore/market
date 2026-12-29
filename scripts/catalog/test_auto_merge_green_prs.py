from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import auto_merge_green_prs as am


def _check(name: str, status: str = 'completed', conclusion: str | None = 'success', app: str = 'github-actions', cid: int = 1):
    return {
        'id': cid,
        'name': name,
        'status': status,
        'conclusion': conclusion,
        'app': {'slug': app},
    }


def _green_checks(include_pending_copilot: bool = True) -> list[dict[str, Any]]:
    runs = [
        _check('validate', cid=1),
        _check('translate', cid=2),
        _check('CodeQL', app='github-advanced-security', cid=3),
        _check('Analyze (python)', cid=4),
        _check('Analyze (actions)', cid=5),
    ]
    if include_pending_copilot:
        runs.append(_check('wait-for-copilot-review', status='in_progress', conclusion=None, cid=6))
    return runs


def _pr(
    number: int,
    sha: str,
    *,
    draft: bool = False,
    head_repo: str = am.REPO,
    head_ref: str | None = None,
    mergeable: bool | None = True,
    mergeable_state: str = 'unstable',
    labels: list[str] | None = None,
) -> dict[str, Any]:
    return {
        'number': number,
        'title': f'PR #{number}',
        'state': 'open',
        'draft': draft,
        'merged': False,
        'mergeable': mergeable,
        'mergeable_state': mergeable_state,
        'labels': [{'name': lbl} for lbl in (labels or [])],
        'base': {'ref': 'main', 'repo': {'full_name': am.REPO}},
        'head': {'ref': head_ref or f'branch-{number}', 'sha': sha, 'repo': {'full_name': head_repo}},
    }


class FakeGitHubClient:
    def __init__(self, *, login: str = 'mashagua', main_sha: str = 'm0'):
        self.repo = am.REPO
        self.login = login
        self.main_sha = main_sha
        self.prs: dict[int, dict[str, Any]] = {}
        self.reviews: dict[int, list[dict[str, Any]]] = {}
        self.checks: dict[str, list[dict[str, Any]]] = {}
        self.statuses: dict[str, list[dict[str, Any]]] = {}
        self.behind_map: dict[tuple[str, str], int] = {}
        self.update_branch_calls: list[tuple[int, str]] = []
        self.merge_calls: list[tuple[int, str]] = []
        self.deleted_branches: list[str] = []
        self.on_update_branch: dict[int, tuple[str, list[dict[str, Any]]]] = {}

    def api(self, path: str, *, method: str = 'GET', fields: dict[str, str] | None = None) -> Any:
        if path == 'user':
            return {'login': self.login}
        if path == f'repos/{self.repo}/branches/main':
            return {'commit': {'sha': self.main_sha}}
        if path.startswith(f'repos/{self.repo}/compare/'):
            spec = path.split('/compare/', 1)[1]
            base_sha, head_sha = spec.split('...', 1)
            return {'behind_by': self.behind_map.get((base_sha, head_sha), 0)}
        if path.startswith(f'repos/{self.repo}/pulls/') and path.endswith('/update-branch') and method == 'PUT':
            num = int(path.split('/pulls/')[1].split('/')[0])
            old_sha = (fields or {}).get('expected_head_sha', '')
            self.update_branch_calls.append((num, old_sha))
            new_sha, new_checks = self.on_update_branch[num]
            self.prs[num]['head']['sha'] = new_sha
            self.prs[num]['mergeable'] = True
            self.prs[num]['mergeable_state'] = 'unstable'
            self.behind_map[(self.main_sha, new_sha)] = 0
            self.checks[new_sha] = new_checks
            return {'message': 'Updating pull request branch.'}
        if path.startswith(f'repos/{self.repo}/pulls/') and path.endswith('/merge') and method == 'PUT':
            num = int(path.split('/pulls/')[1].split('/')[0])
            sha = (fields or {}).get('sha', '')
            self.merge_calls.append((num, sha))
            self.prs[num]['state'] = 'closed'
            self.prs[num]['merged'] = True
            self.main_sha = f'merged-{num}'
            # Remaining open PRs become behind the new main SHA.
            for other_num, other_pr in self.prs.items():
                if other_num != num and other_pr.get('state') == 'open':
                    self.behind_map[(self.main_sha, other_pr['head']['sha'])] = 1
                    other_pr['mergeable_state'] = 'behind'
            return {'merged': True, 'sha': f'{self.main_sha}1234567'}
        if path.startswith(f'repos/{self.repo}/pulls/'):
            num = int(path.split('/pulls/')[1])
            return dict(self.prs[num])
        raise AssertionError(f'unexpected api call: {method} {path}')

    def pages(self, path: str, field: str | None = None) -> list[dict[str, Any]]:
        if path.startswith(f'repos/{self.repo}/pulls?state=open'):
            return [dict(p) for p in self.prs.values() if p.get('state') == 'open']
        if '/reviews' in path:
            num = int(path.split('/pulls/')[1].split('/')[0])
            return list(self.reviews.get(num, []))
        if '/check-runs' in path:
            sha = path.split('/commits/')[1].split('/')[0]
            return list(self.checks.get(sha, []))
        if '/statuses' in path:
            sha = path.split('/commits/')[1].split('/')[0]
            return list(self.statuses.get(sha, []))
        raise AssertionError(f'unexpected pages call: {path}')

    def delete_branch(self, branch: str) -> None:
        self.deleted_branches.append(branch)


def test_evaluate_checks_allows_pending_copilot_wait():
    state, _ = am.evaluate_checks(_green_checks(include_pending_copilot=True), [])
    assert state == 'passed'


def test_evaluate_checks_blocks_failed_copilot_wait():
    runs = _green_checks(include_pending_copilot=False)
    runs.append(_check('wait-for-copilot-review', status='completed', conclusion='failure', cid=9))
    state, reason = am.evaluate_checks(runs, [])
    assert state == 'failed' and 'wait-for-copilot-review' in reason


def test_evaluate_checks_blocks_spoofed_codeql_app():
    runs = _green_checks(include_pending_copilot=False)
    runs[2] = _check('CodeQL', app='evil-app', cid=3)
    state, reason = am.evaluate_checks(runs, [])
    assert state == 'failed' and 'CodeQL' in reason


def test_evaluate_checks_waits_for_non_optional_in_progress_check():
    runs = _green_checks(include_pending_copilot=True)
    runs[3] = _check('Analyze (python)', status='in_progress', conclusion=None, cid=4)
    state, reason = am.evaluate_checks(runs, [])
    assert state == 'pending' and 'Analyze (python)' in reason


UPDATE_REFS = [
    ('review-repairs/builtin-demo', 'manual builtin review'),
    ('updates/group/sample+sample-zh-0123456789ab', 'verified group audit'),
    ('updates/sample-0123456789ab', 'verified upstream audit'),
    ('tracked-updates/sample-0123456789ab', 'verified upstream audit'),
]


@pytest.mark.parametrize('head_ref,audit', UPDATE_REFS)
@pytest.mark.parametrize('behind', [False, True])
def test_green_upstream_updates_cannot_bypass_verified_audit(head_ref, audit, behind):
    client = FakeGitHubClient()
    client.prs[10] = _pr(10, 'sha10', head_ref=head_ref,
                         mergeable_state='behind' if behind else 'unstable')
    client.checks['sha10'] = _green_checks()
    if behind:
        client.behind_map[('m0', 'sha10')] = 1
        client.on_update_branch[10] = ('sha10-updated', _green_checks())

    results = am.process_queue(client, do_merge=True, update_grace_seconds=0,
                               sleep_fn=lambda _: None)
    assert results[0].outcome == 'held'
    assert results[0].detail == f'requires {audit}'
    assert client.update_branch_calls == ([(10, 'sha10')] if behind else [])
    assert client.merge_calls == []
    assert client.deleted_branches == []


@pytest.mark.parametrize('behind', [False, True])
def test_pending_upstream_review_never_stalls_daily_queue(behind):
    client = FakeGitHubClient()
    client.prs[10] = _pr(10, 'sha10', head_ref='tracked-updates/sample', mergeable_state='behind' if behind else 'unstable')
    client.checks['sha10'] = _green_checks()
    client.statuses['sha10'] = [{'id':1,'context':'market/upstream-review','state':'pending'}]
    if behind:
        client.on_update_branch[10] = ('sha10-new', [])
    result = am.process_queue(client, do_merge=True, sleep_fn=lambda _: pytest.fail('waited for approval'))
    assert result[0].outcome == 'held' and not client.merge_calls
    assert len(client.update_branch_calls) == int(behind)


@pytest.mark.parametrize('head_ref,audit', UPDATE_REFS + [('fix/sample', None)])
def test_behind_dry_run_preserves_update_route(head_ref, audit):
    client = FakeGitHubClient()
    client.prs[10] = _pr(10, 'sha10', head_ref=head_ref, mergeable_state='behind')
    client.checks['sha10'] = _green_checks()
    client.behind_map[('m0', 'sha10')] = 1

    results = am.process_queue(client, do_merge=False, sleep_fn=lambda _: None)
    assert results[0].outcome == 'dry-run'
    action = f'await {audit}' if audit else 'merge'
    assert f'would update-branch and {action}' in results[0].detail
    assert client.update_branch_calls == []
    assert client.merge_calls == []
    assert client.deleted_branches == []


def test_final_head_ref_change_is_held_even_with_same_sha():
    class RefDriftClient(FakeGitHubClient):
        reads = 0

        def api(self, path, *, method='GET', fields=None):
            data = super().api(path, method=method, fields=fields)
            if method == 'GET' and path == f'repos/{self.repo}/pulls/10':
                self.reads += 1
                if self.reads >= 2:
                    data = {**data, 'head': {**data['head'], 'ref': 'updates/sample-0123456789ab'}}
            return data

    client = RefDriftClient()
    client.prs[10] = _pr(10, 'sha10', head_ref='fix/sample')
    client.checks['sha10'] = _green_checks()

    results = am.process_queue(client, do_merge=True, sleep_fn=lambda _: None)
    assert results[0].outcome == 'held'
    assert 'head or main moved' in results[0].detail
    assert client.merge_calls == []
    assert client.deleted_branches == []


def test_process_queue_drains_multiple_same_repo_prs_with_update_branch():
    client = FakeGitHubClient()
    client.prs[10] = _pr(10, 'sha10')
    client.prs[11] = _pr(11, 'sha11')
    client.prs[12] = _pr(12, 'sha12', head_repo='external/market')  # fork PR: must be skipped
    client.prs[13] = _pr(13, 'sha13', draft=True)                   # draft: must be skipped
    client.prs[14] = _pr(14, 'sha14', labels=['do-not-merge'])      # hold label: must be skipped
    client.checks['sha10'] = _green_checks()
    client.checks['sha11'] = _green_checks()
    client.on_update_branch[11] = ('sha11-rebased', _green_checks())

    results = am.process_queue(
        client,
        do_merge=True,
        max_merges=10,
        wait_seconds=30,
        poll_interval=1,
        update_grace_seconds=0,
        sleep_fn=lambda _: None,
    )
    by_num = {r.number: r for r in results}
    assert by_num[10].outcome == 'merged'
    assert by_num[11].outcome == 'merged'
    assert by_num[12].outcome == 'skipped' and 'fork' in by_num[12].detail
    assert by_num[13].outcome == 'skipped' and 'draft' in by_num[13].detail
    assert by_num[14].outcome == 'skipped' and 'do-not-merge' in by_num[14].detail
    assert client.update_branch_calls == [(11, 'sha11')]
    assert client.merge_calls == [(10, 'sha10'), (11, 'sha11-rebased')]
    assert client.deleted_branches == ['branch-10', 'branch-11']


def test_process_queue_skips_changes_requested_and_failed_ci_without_updating():
    client = FakeGitHubClient()
    client.prs[20] = _pr(20, 'sha20')
    client.reviews[20] = [{'id': 1, 'user': {'login': 'reviewer'}, 'state': 'CHANGES_REQUESTED'}]
    client.checks['sha20'] = _green_checks()

    client.prs[21] = _pr(21, 'sha21', mergeable_state='behind')
    client.behind_map[('m0', 'sha21')] = 2
    bad_checks = _green_checks(include_pending_copilot=False)
    bad_checks[0] = _check('validate', conclusion='failure', cid=1)
    client.checks['sha21'] = bad_checks

    results = am.process_queue(client, do_merge=True, sleep_fn=lambda _: None)
    by_num = {r.number: r for r in results}
    assert by_num[20].outcome == 'skipped' and 'CHANGES_REQUESTED' in by_num[20].detail
    assert by_num[21].outcome == 'skipped' and 'validate' in by_num[21].detail
    assert client.update_branch_calls == []
    assert client.merge_calls == []


def test_process_queue_refuses_non_mashagua_actor():
    client = FakeGitHubClient(login='someone-else')
    with pytest.raises(am.MergeBlocked, match='expected'):
        am.process_queue(client, do_merge=True, sleep_fn=lambda _: None)


def test_process_queue_dry_run_never_mutates():
    client = FakeGitHubClient(login='github-actions[bot]')
    client.prs[30] = _pr(30, 'sha30')
    client.checks['sha30'] = _green_checks()
    results = am.process_queue(client, do_merge=False, sleep_fn=lambda _: None)
    assert len(results) == 1 and results[0].outcome == 'dry-run'
    assert client.merge_calls == [] and client.update_branch_calls == []


def test_evaluate_checks_treats_transient_codeql_neutral_as_pending():
    runs = _green_checks(include_pending_copilot=True)
    runs[2] = _check('CodeQL', status='completed', conclusion='neutral', app='github-advanced-security', cid=3)
    runs[3] = _check('Analyze (python)', status='in_progress', conclusion=None, cid=4)
    state, reason = am.evaluate_checks(runs, [])
    assert state == 'pending' and 'CodeQL' in reason and 'neutral' in reason


def test_evaluate_checks_blocks_spoofed_neutral_codeql_and_non_codeql_neutral():
    spoofed = _green_checks(include_pending_copilot=False)
    spoofed[2] = _check('CodeQL', status='completed', conclusion='neutral', app='evil-app', cid=3)
    state, reason = am.evaluate_checks(spoofed, [])
    assert state == 'failed' and 'CodeQL' in reason

    neutral_validate = _green_checks(include_pending_copilot=False)
    neutral_validate[0] = _check('validate', status='completed', conclusion='neutral', cid=1)
    state, reason = am.evaluate_checks(neutral_validate, [])
    assert state == 'failed' and 'validate' in reason

    action_req = _green_checks(include_pending_copilot=False)
    action_req[2] = _check('CodeQL', status='completed', conclusion='action_required', app='github-advanced-security', cid=3)
    state, reason = am.evaluate_checks(action_req, [])
    assert state == 'failed' and 'CodeQL' in reason


def test_process_queue_waits_through_transient_codeql_neutral_after_update_branch():
    class FlappingCodeQLClient(FakeGitHubClient):
        def __init__(self):
            super().__init__()
            self.rebased_polls = 0

        def pages(self, path: str, field: str | None = None) -> list[dict[str, Any]]:
            if '/commits/sha40-rebased/check-runs' in path:
                self.rebased_polls += 1
                if self.rebased_polls == 1:
                    runs = _green_checks(include_pending_copilot=True)
                    runs[2] = _check('CodeQL', status='completed', conclusion='neutral', app='github-advanced-security', cid=3)
                    runs[3] = _check('Analyze (python)', status='in_progress', conclusion=None, cid=4)
                    return runs
                return _green_checks(include_pending_copilot=True)
            return super().pages(path, field)

    client = FlappingCodeQLClient()
    client.prs[40] = _pr(40, 'sha40', mergeable_state='behind')
    client.behind_map[('m0', 'sha40')] = 1
    client.checks['sha40'] = _green_checks()
    client.on_update_branch[40] = ('sha40-rebased', _green_checks())

    results = am.process_queue(
        client,
        do_merge=True,
        wait_seconds=30,
        poll_interval=1,
        update_grace_seconds=0,
        sleep_fn=lambda _: None,
    )
    assert len(results) == 1
    assert results[0].outcome == 'merged'
    assert client.rebased_polls == 2
    assert client.merge_calls == [(40, 'sha40-rebased')]
