#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# ///
"""Daily scheduled auto-merge for green same-repository PRs under mashagua identity.

Fail-closed guarantees:
- Only inspects open, non-draft, same-repo PRs targeting `main` (never fork PRs).
- Skips PRs with `do-not-merge` / `hold` / `wip` labels or any `CHANGES_REQUESTED` review.
- Verifies required checks (`validate`, `translate`, `CodeQL`) from genuine GitHub apps
  and ensures zero failed/cancelled checks or commit statuses on the exact head SHA;
  allows `wait-for-copilot-review` to remain pending without blocking.
- Sequentially drains up to `--max-merges` PRs: after merging a PR, updates the next
  behind PR's branch via GitHub's update-branch API and waits for CI to turn green.
- Updates under `updates/` and `tracked-updates/` may refresh normally, but only
  the dedicated verified-upstream workflow may merge them.
- Never uses `--admin` or bypasses branch protection; requires `MARKET_MAINTAINER_TOKEN`
  authenticated as `mashagua` before mutating anything.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

REPO = 'desirecore/market'
EXPECTED_LOGIN = 'mashagua'
REQUIRED_CHECKS: dict[str, str] = {
    'validate': 'github-actions',
    'translate': 'github-actions',
    'CodeQL': 'github-advanced-security',
}
OPTIONAL_PENDING_CHECKS = frozenset({'wait-for-copilot-review'})
# GitHub Advanced Security emits a transient completed/neutral CodeQL check-run
# while Analyze (*) jobs are still running or uploading SARIF, then updates it to
# success/failure once analysis finishes. Treat it as pending so polling waits
# instead of aborting early, while still refusing to merge until CodeQL is success.
TRANSIENT_NEUTRAL_REQUIRED_CHECKS = frozenset({'CodeQL'})
HOLD_LABELS = frozenset({'do-not-merge', 'hold', 'wip'})
GOOD_NON_REQUIRED_CONCLUSIONS = frozenset({'success', 'skipped', 'neutral'})


class MergeBlocked(RuntimeError):
    """Raised when a PR or run precondition fails closed."""


@dataclass
class RunResult:
    number: int
    title: str
    outcome: str
    detail: str


class GitHubClient:
    """Thin `gh api` wrapper so all HTTP calls can be mocked cleanly in tests."""

    def __init__(self, repo: str = REPO):
        self.repo = repo

    def _run(self, *args: str) -> str:
        proc = subprocess.run(['gh', *args], capture_output=True, text=True)
        if proc.returncode != 0:
            msg = (proc.stderr or proc.stdout or 'gh command failed').strip()
            raise MergeBlocked(msg)
        return proc.stdout

    def api(self, path: str, *, method: str = 'GET', fields: dict[str, str] | None = None) -> Any:
        cmd = ['api']
        if method != 'GET':
            cmd.extend(['--method', method])
        cmd.append(path)
        for key, value in (fields or {}).items():
            cmd.extend(['-f', f'{key}={value}'])
        raw = self._run(*cmd)
        return json.loads(raw) if raw.strip() else {}

    def pages(self, path: str, field: str | None = None) -> list[dict[str, Any]]:
        raw = self._run('api', '--paginate', '--slurp', path)
        data = json.loads(raw) if raw.strip() else []
        items: list[dict[str, Any]] = []
        for page in data:
            if field:
                items.extend(page.get(field) or [])
            elif isinstance(page, list):
                items.extend(page)
        return items

    def delete_branch(self, branch: str) -> None:
        encoded = urllib.parse.quote(branch, safe='/')
        proc = subprocess.run(
            ['gh', 'api', '--method', 'DELETE', f'repos/{self.repo}/git/refs/heads/{encoded}'],
            capture_output=True,
            text=True,
        )
        # Ignore 404/422 if the branch was already auto-deleted by GitHub.
        if proc.returncode != 0 and '404' not in proc.stderr and '422' not in proc.stderr:
            print(f'warning: could not delete branch {branch}: {proc.stderr.strip()}', file=sys.stderr)


def verify_maintainer_identity(client: GitHubClient, expected_login: str = EXPECTED_LOGIN) -> str:
    user = client.api('user')
    login = user.get('login') if isinstance(user, dict) else None
    if login != expected_login:
        raise MergeBlocked(f'authenticated actor is {login!r}, expected {expected_login!r}')
    return login


def is_eligible_same_repo_pr(pr: dict[str, Any], repo: str = REPO) -> tuple[bool, str]:
    if pr.get('state') != 'open':
        return False, 'not open'
    if pr.get('draft'):
        return False, 'draft PR'
    if pr.get('merged'):
        return False, 'already merged'
    base = pr.get('base') or {}
    head = pr.get('head') or {}
    if base.get('ref') != 'main' or (base.get('repo') or {}).get('full_name') != repo:
        return False, 'base is not main in target repo'
    head_repo = (head.get('repo') or {}).get('full_name')
    if head_repo != repo:
        return False, f'external fork PR ({head_repo or "unknown"})'
    labels = {(lbl.get('name') or '').strip().lower() for lbl in (pr.get('labels') or []) if isinstance(lbl, dict)}
    held = sorted(labels & HOLD_LABELS)
    if held:
        return False, f'hold label present ({", ".join(held)})'
    return True, 'ok'


def has_blocking_review(reviews: list[dict[str, Any]]) -> tuple[bool, str]:
    latest: dict[str, str] = {}
    for review in sorted(reviews, key=lambda r: r.get('id', 0)):
        state = review.get('state')
        login = (review.get('user') or {}).get('login')
        if login and state in ('APPROVED', 'CHANGES_REQUESTED', 'DISMISSED'):
            latest[login] = state
    blockers = sorted(login for login, state in latest.items() if state == 'CHANGES_REQUESTED')
    if blockers:
        return True, f'CHANGES_REQUESTED by {", ".join(blockers)}'
    return False, 'ok'


def evaluate_checks(
    check_runs: list[dict[str, Any]],
    statuses: list[dict[str, Any]],
    required_checks: dict[str, str] = REQUIRED_CHECKS,
    optional_pending: frozenset[str] = OPTIONAL_PENDING_CHECKS,
) -> tuple[str, str]:
    """Return ('passed' | 'pending' | 'failed', reason)."""
    latest_runs: dict[str, dict[str, Any]] = {}
    for run in sorted(check_runs, key=lambda c: c.get('id', 0)):
        name = run.get('name')
        if name:
            latest_runs[name] = run

    latest_statuses: dict[str, dict[str, Any]] = {}
    for st in sorted(statuses, key=lambda s: s.get('id', 0)):
        ctx = st.get('context')
        if ctx:
            latest_statuses[ctx] = st

    # 1. Any explicit failure anywhere (including optional checks) immediately fails.
    for name, run in sorted(latest_runs.items()):
        if run.get('status') == 'completed':
            conclusion = run.get('conclusion')
            if name in required_checks:
                allowed = {'success'} | ({'neutral'} if name in TRANSIENT_NEUTRAL_REQUIRED_CHECKS else set())
            else:
                allowed = GOOD_NON_REQUIRED_CONCLUSIONS
            if conclusion not in allowed:
                return 'failed', f'check "{name}" concluded {conclusion!r}'

    for ctx, st in sorted(latest_statuses.items()):
        if st.get('state') in ('failure', 'error'):
            return 'failed', f'status "{ctx}" is {st.get("state")!r}'

    # 2. Required checks must all exist, match genuine app slugs, and be completed+success.
    missing_req = [name for name in required_checks if name not in latest_runs]
    if missing_req:
        return 'pending', f'waiting for required check(s): {", ".join(missing_req)}'

    for name, expected_app in required_checks.items():
        run = latest_runs[name]
        actual_app = (run.get('app') or {}).get('slug')
        if actual_app != expected_app:
            return 'failed', f'required check "{name}" app {actual_app!r} != {expected_app!r}'
        if run.get('status') != 'completed':
            return 'pending', f'required check "{name}" is {run.get("status")!r}'
        conclusion = run.get('conclusion')
        if conclusion == 'neutral' and name in TRANSIENT_NEUTRAL_REQUIRED_CHECKS:
            return 'pending', f'waiting for required check "{name}" (currently neutral)'
        if conclusion != 'success':
            return 'failed', f'required check "{name}" concluded {conclusion!r}'

    # 3. Any other non-optional check-run or commit status must also finish cleanly.
    pending_other = [
        name for name, run in sorted(latest_runs.items())
        if name not in optional_pending and run.get('status') != 'completed'
    ]
    if pending_other:
        return 'pending', f'waiting for check(s): {", ".join(pending_other)}'

    pending_statuses = [
        ctx for ctx, st in sorted(latest_statuses.items())
        if st.get('state') != 'success'
    ]
    if pending_statuses:
        return 'pending', f'waiting for status(es): {", ".join(pending_statuses)}'

    return 'passed', 'all required and CI checks green'


def _wait_for_mergeable(
    client: GitHubClient,
    number: int,
    *,
    sleep_fn: Callable[[float], None] = time.sleep,
    attempts: int = 6,
    interval: float = 5.0,
) -> dict[str, Any]:
    pr = client.api(f'repos/{client.repo}/pulls/{number}')
    for _ in range(attempts):
        if pr.get('mergeable') is not None:
            return pr
        sleep_fn(interval)
        pr = client.api(f'repos/{client.repo}/pulls/{number}')
    return pr


def _poll_pr_checks(
    client: GitHubClient,
    number: int,
    expected_sha: str,
    *,
    wait_seconds: int,
    poll_interval: int,
    grace_seconds: int = 0,
    sleep_fn: Callable[[float], None] = time.sleep,
    monotonic_fn: Callable[[], float] = time.monotonic,
) -> tuple[str, str, dict[str, Any]]:
    if grace_seconds > 0:
        sleep_fn(grace_seconds)
    deadline = monotonic_fn() + max(wait_seconds, 0)
    while True:
        pr = _wait_for_mergeable(client, number, sleep_fn=sleep_fn, attempts=3, interval=2.0)
        if pr.get('state') != 'open' or pr.get('draft'):
            return 'failed', 'PR closed or converted to draft while waiting', pr
        if (pr.get('head') or {}).get('sha') != expected_sha:
            return 'failed', 'PR head SHA changed while waiting', pr
        if pr.get('mergeable') is False or pr.get('mergeable_state') == 'dirty':
            return 'failed', 'PR has merge conflicts', pr

        checks = client.pages(f'repos/{client.repo}/commits/{expected_sha}/check-runs?filter=latest&per_page=100', 'check_runs')
        statuses = client.pages(f'repos/{client.repo}/commits/{expected_sha}/statuses?per_page=100')
        state, reason = evaluate_checks(checks, statuses)
        if state in ('passed', 'failed'):
            return state, reason, pr
        if monotonic_fn() >= deadline:
            return 'pending', f'timed out ({reason})', pr
        sleep_fn(poll_interval)


def _update_branch_and_wait_sha(
    client: GitHubClient,
    number: int,
    old_sha: str,
    *,
    sleep_fn: Callable[[float], None] = time.sleep,
    monotonic_fn: Callable[[], float] = time.monotonic,
    timeout: int = 60,
) -> str:
    client.api(
        f'repos/{client.repo}/pulls/{number}/update-branch',
        method='PUT',
        fields={'expected_head_sha': old_sha},
    )
    deadline = monotonic_fn() + timeout
    while True:
        pr = client.api(f'repos/{client.repo}/pulls/{number}')
        new_sha = (pr.get('head') or {}).get('sha')
        if new_sha and new_sha != old_sha:
            return new_sha
        if monotonic_fn() >= deadline:
            raise MergeBlocked('update-branch did not advance PR head SHA in time')
        sleep_fn(5)


def _verified_update_audit(ref: str) -> str | None:
    if ref.startswith('review-repairs/'):
        return 'manual builtin review'
    if ref.startswith('updates/group/'):
        return 'verified group audit'
    if ref.startswith(('updates/', 'tracked-updates/')):
        return 'verified upstream audit'
    return None


def process_queue(
    client: GitHubClient,
    *,
    do_merge: bool,
    max_merges: int = 10,
    wait_seconds: int = 360,
    poll_interval: int = 15,
    update_grace_seconds: int = 15,
    sleep_fn: Callable[[float], None] = time.sleep,
    monotonic_fn: Callable[[], float] = time.monotonic,
) -> list[RunResult]:
    if do_merge:
        verify_maintainer_identity(client)

    summaries = client.pages(f'repos/{client.repo}/pulls?state=open&base=main&per_page=100')
    summaries.sort(key=lambda item: item.get('number', 0))

    results: list[RunResult] = []
    merged_count = 0

    for summary in summaries:
        number = summary['number']
        title = summary.get('title') or ''

        eligible, why = is_eligible_same_repo_pr(summary, client.repo)
        if not eligible:
            results.append(RunResult(number, title, 'skipped', why))
            continue

        if merged_count >= max_merges:
            results.append(RunResult(number, title, 'deferred', f'reached max_merges limit ({max_merges})'))
            continue

        try:
            main_sha = client.api(f'repos/{client.repo}/branches/main')['commit']['sha']
            pr = _wait_for_mergeable(client, number, sleep_fn=sleep_fn)
            eligible, why = is_eligible_same_repo_pr(pr, client.repo)
            if not eligible:
                results.append(RunResult(number, title, 'skipped', why))
                continue

            if pr.get('mergeable') is False or pr.get('mergeable_state') == 'dirty':
                results.append(RunResult(number, title, 'skipped', 'merge conflicts'))
                continue

            reviews = client.pages(f'repos/{client.repo}/pulls/{number}/reviews?per_page=100')
            blocked, review_reason = has_blocking_review(reviews)
            if blocked:
                results.append(RunResult(number, title, 'skipped', review_reason))
                continue

            head_sha = pr['head']['sha']
            head_ref = pr['head'].get('ref')
            if not isinstance(head_ref, str) or not head_ref:
                raise MergeBlocked('missing or invalid PR head ref')
            required_audit = _verified_update_audit(head_ref)
            checks = client.pages(f'repos/{client.repo}/commits/{head_sha}/check-runs?filter=latest&per_page=100', 'check_runs')
            statuses = client.pages(f'repos/{client.repo}/commits/{head_sha}/statuses?per_page=100')
            state, reason = evaluate_checks(checks, statuses)
            if state == 'failed':
                results.append(RunResult(number, title, 'skipped', reason))
                continue

            comparison = client.api(f'repos/{client.repo}/compare/{main_sha}...{head_sha}')
            behind = comparison.get('behind_by', 0) > 0 or pr.get('mergeable_state') == 'behind'

            if behind:
                if not do_merge:
                    action = f'await {required_audit}' if required_audit else 'merge'
                    results.append(RunResult(number, title, 'dry-run', f'behind main (CI currently {state}: {reason}); would update-branch and {action}'))
                    continue
                head_sha = _update_branch_and_wait_sha(
                    client, number, head_sha, sleep_fn=sleep_fn, monotonic_fn=monotonic_fn,
                )
                if required_audit:
                    # The dedicated workflow rechecks the new head. Never poll for a human here.
                    results.append(RunResult(number, title, 'held', f'requires {required_audit}'))
                    continue
                state, reason, pr = _poll_pr_checks(
                    client,
                    number,
                    head_sha,
                    wait_seconds=wait_seconds,
                    poll_interval=poll_interval,
                    grace_seconds=update_grace_seconds,
                    sleep_fn=sleep_fn,
                    monotonic_fn=monotonic_fn,
                )
            elif state == 'pending' and not required_audit:
                if not do_merge:
                    results.append(RunResult(number, title, 'dry-run', f'CI pending ({reason})'))
                    continue
                state, reason, pr = _poll_pr_checks(
                    client,
                    number,
                    head_sha,
                    wait_seconds=wait_seconds,
                    poll_interval=poll_interval,
                    grace_seconds=0,
                    sleep_fn=sleep_fn,
                    monotonic_fn=monotonic_fn,
                )

            if state != 'passed':
                results.append(RunResult(number, title, 'held', reason))
                continue

            # The branch refresh may advance the SHA, never change the routing identity.
            if (pr.get('head') or {}).get('ref') != head_ref:
                results.append(RunResult(number, title, 'held', 'head ref moved during verification'))
                continue
            # All upstream updates must pass the separate trusted-base audit.
            if required_audit:
                results.append(RunResult(number, title, 'held', f'requires {required_audit}'))
                continue

            # Final pre-merge re-check (reviews, main HEAD, exact head SHA, mergeable state).
            reviews = client.pages(f'repos/{client.repo}/pulls/{number}/reviews?per_page=100')
            blocked, review_reason = has_blocking_review(reviews)
            if blocked:
                results.append(RunResult(number, title, 'held', review_reason))
                continue

            fresh_main = client.api(f'repos/{client.repo}/branches/main')['commit']['sha']
            fresh_pr = _wait_for_mergeable(client, number, sleep_fn=sleep_fn, attempts=3, interval=2.0)
            eligible, why = is_eligible_same_repo_pr(fresh_pr, client.repo)
            if not eligible:
                results.append(RunResult(number, title, 'held', why))
                continue
            if (fresh_pr['head']['sha'] != head_sha or fresh_main != main_sha
                    or fresh_pr['head'].get('ref') != head_ref):
                results.append(RunResult(number, title, 'held', 'head or main moved during verification'))
                continue
            fresh_cmp = client.api(f'repos/{client.repo}/compare/{fresh_main}...{head_sha}')
            if fresh_cmp.get('behind_by', 0) != 0:
                results.append(RunResult(number, title, 'held', f'still behind main by {fresh_cmp.get("behind_by")} commit(s)'))
                continue
            if fresh_pr.get('mergeable') is not True or fresh_pr.get('mergeable_state') not in ('clean', 'unstable'):
                results.append(RunResult(number, title, 'held', f'mergeable_state={fresh_pr.get("mergeable_state")!r}'))
                continue

            if not do_merge:
                results.append(RunResult(number, title, 'dry-run', f'eligible to merge ({head_sha[:7]})'))
                continue

            merge_res = client.api(
                f'repos/{client.repo}/pulls/{number}/merge',
                method='PUT',
                fields={'merge_method': 'squash', 'sha': head_sha},
            )
            if not merge_res.get('merged'):
                results.append(RunResult(number, title, 'held', merge_res.get('message') or 'GitHub rejected merge'))
                continue

            merged_count += 1
            merged_sha = (merge_res.get('sha') or '')[:7]
            branch_ref = (fresh_pr.get('head') or {}).get('ref')
            if branch_ref and branch_ref != 'main':
                client.delete_branch(branch_ref)
            results.append(RunResult(number, title, 'merged', f'squash merged as {EXPECTED_LOGIN} ({merged_sha})'))
        except (MergeBlocked, KeyError, ValueError) as exc:
            results.append(RunResult(number, title, 'held', str(exc)))

    return results


def format_summary(results: list[RunResult], *, do_merge: bool) -> str:
    mode = 'LIVE MERGE (as mashagua)' if do_merge else 'DRY RUN'
    lines = [f'## Daily Auto-Merge Summary ({mode})', '']
    if not results:
        lines.append('No open pull requests targeting `main`.')
        return '\n'.join(lines) + '\n'
    lines.extend([
        '| PR | Outcome | Detail | Title |',
        '| --- | --- | --- | --- |',
    ])
    for r in results:
        safe_title = r.title.replace('|', '\\|')
        safe_detail = r.detail.replace('|', '\\|')
        lines.append(f'| #{r.number} | `{r.outcome}` | {safe_detail} | {safe_title} |')
    return '\n'.join(lines) + '\n'


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--merge', action='store_true', help='Actually update behind branches and squash-merge eligible PRs')
    parser.add_argument('--max-merges', type=int, default=10, help='Maximum number of PRs to merge in one run (1-20)')
    parser.add_argument('--wait-seconds', type=int, default=360, help='Max seconds to wait for CI after update-branch')
    parser.add_argument('--poll-interval', type=int, default=15, help='Polling interval in seconds')
    args = parser.parse_args()

    max_merges = max(1, min(args.max_merges, 20))
    client = GitHubClient(REPO)
    results = process_queue(
        client,
        do_merge=args.merge,
        max_merges=max_merges,
        wait_seconds=args.wait_seconds,
        poll_interval=args.poll_interval,
    )
    summary = format_summary(results, do_merge=args.merge)
    print(summary)
    summary_path = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary_path:
        with Path(summary_path).open('a', encoding='utf-8') as fh:
            fh.write(summary)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
