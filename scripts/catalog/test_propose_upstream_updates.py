#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6.0"]
# ///
"""候选生成只推进来源事实，不冒用旧审核证据。"""
import copy
import unittest
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from unittest.mock import patch
import propose_upstream_updates as proposer
from propose_upstream_updates import candidate


class CandidateTests(unittest.TestCase):
    def setUp(self):
        self.old, self.new = "a" * 40, "b" * 40
        self.entry = {"id": "sample", "latestVersion": "1.0.0", "source": {
            "kind": "git", "repoUrl": "https://github.com/example/sample.git", "ref": self.old}}
        self.sidecar = {"provenance": {"content": {
            "kind": "git", "url": self.entry["source"]["repoUrl"], "ref": self.old}},
            "governance": {"compliance": {"reviewedRef": self.old, "reviewedBy": "reviewer"}}}
        self.result = {"id": "sample", "kind": "skill", "url": self.entry["source"]["repoUrl"],
                       "ref": self.old, "head": self.new, "issues": [{"status": "outdated"}]}

    def test_same_version_content_change_is_proposed_without_fake_review(self):
        before = copy.deepcopy((self.entry, self.sidecar))
        entry, sidecar = candidate(self.entry, self.sidecar, self.result)
        self.assertEqual(entry["source"]["ref"], self.new)
        self.assertEqual(sidecar["provenance"]["content"]["ref"], self.new)
        self.assertEqual(sidecar["governance"], self.sidecar["governance"])
        self.assertEqual(entry["latestVersion"], "1.0.0")
        self.assertEqual((self.entry, self.sidecar), before)

    def test_bad_or_held_snapshots_are_not_proposed(self):
        for status in ("bad-path", "held", "stale-hold", "unreachable", "upstream-path-change"):
            with self.subTest(status=status):
                self.result["issues"] = [{"status": "outdated"}, {"status": status}]
                self.assertIsNone(candidate(self.entry, self.sidecar, self.result))

    def test_stale_report_or_untrusted_paths_are_not_proposed(self):
        for field, value in (("id", "../sample"), ("ref", "c" * 40), ("head", "main"),
                             ("url", "https://github.com/example/other.git"), ("kind", "agent")):
            with self.subTest(field=field):
                result = {**self.result, field: value}
                self.assertIsNone(candidate(self.entry, self.sidecar, result))

    def test_sidecar_must_agree_with_checked_snapshot(self):
        self.sidecar["provenance"]["content"]["ref"] = self.new
        self.assertIsNone(candidate(self.entry, self.sidecar, self.result))


    def exercise_publish(self, audited=True, validation_failure=False, publish_failure=False, existing_open=False, old_receipt=False):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary); folder = root / 'skills/sample'; folder.mkdir(parents=True)
            (folder/'entry.json').write_text(json.dumps(self.entry))
            (folder/'catalog-metadata.v1.json').write_text(json.dumps(self.sidecar))
            if old_receipt:
                (folder/'upstream-audit.v1.json').write_text(json.dumps({'source':{'ref':self.old},'genuineOldReceipt':True}))
            results = root/'results.json'; results.write_text(json.dumps([self.result]))
            updated, metadata = candidate(self.entry, self.sidecar, self.result)
            metadata['governance']['compliance'].update(reviewedRef=self.new, reviewedBy='automated:test')
            seen = {}
            def run(*args, cwd=None):
                if args[:3] == ('gh', 'pr', 'list'):
                    return json.dumps([{'headRefName':'updates/sample-existing'}]) if existing_open and args[-1].endswith('headRefName') else '[]'
                if args[:3] == ('git', 'worktree', 'add'):
                    shutil.copytree(root/'skills', Path(args[4])/'skills'); return ''
                if args[0] == 'uv' and validation_failure:
                    raise subprocess.CalledProcessError(1, args, output='catalog failure')
                if args[:3] == ('gh', 'pr', 'create'):
                    if publish_failure:
                        raise subprocess.CalledProcessError(1, args, stderr='API unavailable')
                    seen['draft'] = '--draft' in args
                    seen['metadata'] = json.loads((cwd/'skills/sample/catalog-metadata.v1.json').read_text())
                    seen['blocked'] = [json.loads(p.read_text()) for p in (cwd/'docs/update-reviews').glob('*.json')]
                    seen['audit'] = json.loads((cwd/'skills/sample/upstream-audit.v1.json').read_text()) if (cwd/'skills/sample/upstream-audit.v1.json').exists() else None
                return ''
            with patch.object(proposer, 'ROOT', root), patch.object(proposer, 'run', side_effect=run), \
                 patch.object(proposer, 'check_identity') as identity_check, \
                 patch.object(proposer, 'audit_update', return_value=(updated, metadata, {'reviewer':'automated:test'}),
                              side_effect=None if audited else proposer.AuditBlocked('license changed')), \
                 patch.dict(os.environ, {'GITHUB_REPOSITORY':'desirecore/market', 'GITHUB_ACTOR':'example-user'}), \
                 patch('sys.argv', ['propose', str(results), '--publish', '--coverage-file', str(root/'coverage.json')]):
                if publish_failure:
                    with self.assertRaises(subprocess.CalledProcessError): proposer.main()
                else:
                    proposer.main()
            identity_check.assert_called_once_with()
            seen['coverage'] = json.loads((root/'coverage.json').read_text())
            return seen

    def test_existing_pr_read_failure_is_unknown_without_stopping_independent_audit(self):
        with patch.object(proposer, 'read_existing_candidate', side_effect=ValueError('GitHub read unavailable')):
            result = self.exercise_publish(existing_open=True)
        self.assertEqual(result['coverage'][0]['status'], 'manual-review-required')
        self.assertTrue(any(row['gate']=='candidate-evidence-read' and row['state']=='not_checked' for row in result['coverage'][0]['findings']))
        self.assertNotIn('draft', result)

    def test_existing_pr_is_reaudited_without_republishing(self):
        result = self.exercise_publish(audited=False, existing_open=True)
        self.assertNotIn('draft', result)
        self.assertEqual(result['coverage'][0]['status'], 'manual-review-required')
        self.assertEqual(result['coverage'][0]['oldRef'], self.old)
        self.assertEqual(result['coverage'][0]['newRef'], self.new)

    def test_successful_audit_and_validation_create_a_normal_pr(self):
        result = self.exercise_publish()
        self.assertFalse(result['draft'])
        self.assertEqual(result['metadata']['governance']['compliance']['reviewedRef'], self.new)
        self.assertEqual(result['audit']['reviewer'], 'automated:test')

    def test_audit_failure_keeps_old_review_and_draft(self):
        result = self.exercise_publish(audited=False)
        self.assertTrue(result['draft'])
        self.assertEqual(result['metadata']['governance']['compliance']['reviewedRef'], self.old)
        self.assertEqual(result['coverage'][0]['status'], 'manual-review-required')

    def test_validator_failure_preserves_genuine_old_receipt_bytes(self):
        result = self.exercise_publish(validation_failure=True, old_receipt=True)
        self.assertEqual(result['audit'], {'source':{'ref':self.old},'genuineOldReceipt':True})
        self.assertEqual(result['blocked'][0]['newRef'], self.new)
        self.assertTrue(result['draft'])

    def test_validator_failure_cannot_publish_a_successful_audit(self):
        result = self.exercise_publish(validation_failure=True)
        self.assertTrue(result['draft'])
        self.assertEqual(result['metadata']['governance']['compliance']['reviewedRef'], self.old)
        self.assertIsNone(result['audit'])
        self.assertEqual(result['blocked'][0]['status'], 'blocked')
        self.assertIn('catalog failure', result['blocked'][0]['reason'])
        self.assertEqual(result['blocked'][0]['oldRef'], self.old)
        self.assertEqual(result['blocked'][0]['newRef'], self.new)

    def test_publish_failure_still_writes_truthful_coverage(self):
        result = self.exercise_publish(publish_failure=True)
        self.assertEqual(result['coverage'][0]['status'], 'publish-failed')

    def test_failed_identity_prevents_any_publish_side_effect(self):
        with patch.object(proposer, 'check_identity', side_effect=proposer.AuditBlocked('not designated maintainer')), \
             patch.object(proposer, 'run') as run, \
             patch.dict(os.environ, {'GITHUB_REPOSITORY':'desirecore/market', 'MARKET_MAINTAINER_LOGIN':'mashagua'}), \
             patch('sys.argv', ['propose', 'not-read-before-identity.json', '--publish']):
            with self.assertRaises(proposer.AuditBlocked):
                proposer.main()
            run.assert_not_called()

    def test_coverage_includes_builtins_and_http_blockers(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for item in ['builtin', 'sample', 'archive']:
                folder = root/'skills'/item; folder.mkdir(parents=True)
                if item == 'builtin': (folder/'SKILL.md').write_text('fixture')
                else:
                    entry = copy.deepcopy(self.entry); entry['id'] = item
                    if item == 'archive': entry['source']['kind'] = 'zip'
                    (folder/'entry.json').write_text(json.dumps(entry))
            rows = {row['id']: row for row in proposer.coverage([self.result], root)}
            self.assertEqual(set(rows), {'builtin','sample','archive'})
            self.assertEqual(rows['builtin']['status'], 'market-release')
            self.assertEqual(rows['archive']['status'], 'governance-blocked')
            self.assertEqual(rows['sample']['status'], 'queued')

    def _exercise_promote(self, *, manual_commit=False, validation_failure=False):
        branch = f"updates/sample-{self.new[:12]}"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary); folder = root / 'skills/sample'; folder.mkdir(parents=True)
            (folder/'entry.json').write_text(json.dumps(self.entry))
            (folder/'catalog-metadata.v1.json').write_text(json.dumps(self.sidecar))
            stale_dir = root / 'docs/update-reviews'; stale_dir.mkdir(parents=True)
            (stale_dir / f'sample-{self.new[:12]}.json').write_text(json.dumps({'status': 'blocked'}))
            results = root / 'results.json'; results.write_text(json.dumps([self.result]))
            updated, metadata = candidate(self.entry, self.sidecar, self.result)
            metadata['governance']['compliance'].update(reviewedRef=self.new, reviewedBy='automated:test')
            events = []

            def run(*args, cwd=None):
                if args[:3] == ('gh', 'pr', 'list'):
                    return json.dumps([{'number': 396, 'headRefOid': '1' * 40, 'isDraft': True, 'headRefName': branch}])
                if args[:3] == ('gh', 'pr', 'view'):
                    commits = [{'messageHeadline': 'chore(market): 提议更新 sample 上游快照'}]
                    if manual_commit:
                        commits.append({'messageHeadline': 'fix: manual human tweak'})
                    return json.dumps({
                        'commits': commits,
                        'files': [
                            {'path': 'skills/sample/entry.json'},
                            {'path': f'docs/update-reviews/sample-{self.new[:12]}.json'},
                        ],
                    })
                if args[:2] == ('git', 'rev-parse'):
                    return '9' * 40
                if args[:3] == ('git', 'worktree', 'add'):
                    dst = Path(args[4])
                    shutil.copytree(root/'skills', dst/'skills')
                    shutil.copytree(root/'docs', dst/'docs')
                    return ''
                if args[:2] == ('git', 'status'):
                    return ' M skills/sample/entry.json'
                if args[0] == 'uv' and validation_failure:
                    raise subprocess.CalledProcessError(1, args, output='catalog failure')
                if 'merge' in args and '--no-edit' in args:
                    events.append(('git', 'merge', '--no-edit'))
                elif args[:3] in (('git', 'push', 'origin'), ('gh', 'pr', 'edit'), ('gh', 'pr', 'ready')):
                    events.append(args[:3])
                    if args[:3] == ('gh', 'pr', 'ready'):
                        events.append(('stale_removed', not (cwd / f'docs/update-reviews/sample-{self.new[:12]}.json').exists()))
                return ''

            with patch.object(proposer, 'ROOT', root), patch.object(proposer, 'run', side_effect=run), \
                 patch.object(proposer, 'check_identity'), \
                 patch.object(proposer, 'read_existing_candidate', return_value=None), \
                 patch.object(proposer, 'audit_update', return_value=(updated, metadata, {'reviewer': 'automated:test'})), \
                 patch.dict(os.environ, {'GITHUB_REPOSITORY': 'desirecore/market', 'MARKET_MAINTAINER_LOGIN': 'mashagua'}), \
                 patch('sys.argv', ['propose', str(results), '--publish', '--coverage-file', str(root/'coverage.json')]):
                proposer.main()
            return events, json.loads((root/'coverage.json').read_text())

    def test_existing_automated_draft_pr_is_promoted_to_ready_when_reaudit_passes(self):
        events, cov = self._exercise_promote()
        self.assertIn(('git', 'merge', '--no-edit'), events)
        self.assertIn(('git', 'push', 'origin'), events)
        self.assertIn(('gh', 'pr', 'edit'), events)
        self.assertIn(('gh', 'pr', 'ready'), events)
        self.assertIn(('stale_removed', True), events)
        self.assertEqual(cov[0]['status'], 'audit-passed')
        self.assertIn('转为 Ready', cov[0]['reason'])

    def test_existing_draft_pr_with_manual_human_edits_is_never_touched(self):
        events, cov = self._exercise_promote(manual_commit=True)
        self.assertEqual(events, [])
        self.assertIn('人工修改', cov[0]['reason'])

    def test_existing_draft_pr_stays_draft_when_promotion_validation_fails(self):
        events, cov = self._exercise_promote(validation_failure=True)
        self.assertNotIn(('git', 'push', 'origin'), events)
        self.assertNotIn(('gh', 'pr', 'ready'), events)
        self.assertIn('校验未通过', cov[0]['reason'])

    def test_oversized_pr_body_is_truncated_below_github_limit(self):
        huge = "x" * 80000
        truncated = proposer._truncate_pr_body(huge)
        self.assertLessEqual(len(truncated), proposer.MAX_PR_BODY_CHARS)
        self.assertLess(len(truncated), 65536)
        self.assertIn("audit-results", truncated)

    def test_non_installable_listing_only_entry_skips_draft_pr_creation(self):
        self.sidecar["governance"]["availability"] = "listing-only"
        result = self.exercise_publish(audited=False)
        self.assertNotIn('draft', result)
        self.assertEqual(result['coverage'][0]['status'], 'governance-blocked')
        self.assertIn('listing-only', result['coverage'][0]['reason'])

    def test_stale_automated_draft_is_closed_and_rotated_when_newer_sha_passes(self):
        stale_branch = "updates/sample-000000000000"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary); folder = root / 'skills/sample'; folder.mkdir(parents=True)
            (folder/'entry.json').write_text(json.dumps(self.entry))
            (folder/'catalog-metadata.v1.json').write_text(json.dumps(self.sidecar))
            results = root / 'results.json'; results.write_text(json.dumps([self.result]))
            updated, metadata = candidate(self.entry, self.sidecar, self.result)
            metadata['governance']['compliance'].update(reviewedRef=self.new, reviewedBy='automated:test')
            events = []

            def run(*args, cwd=None):
                if args[:3] == ('gh', 'pr', 'list'):
                    if '--head' in args:
                        return '[]'
                    return json.dumps([{'number': 396, 'headRefOid': '1' * 40, 'isDraft': True, 'headRefName': stale_branch}])
                if args[:3] == ('gh', 'pr', 'view'):
                    return json.dumps({
                        'commits': [{'messageHeadline': 'chore(market): 提议更新 sample 上游快照'}],
                        'files': [{'path': 'skills/sample/entry.json'}],
                    })
                if args[:3] == ('gh', 'pr', 'close'):
                    events.append(('closed', args[3]))
                    return ''
                if args[:3] == ('git', 'worktree', 'add'):
                    shutil.copytree(root/'skills', Path(args[4])/'skills')
                    return ''
                if args[:3] == ('gh', 'pr', 'create'):
                    events.append(('created', '--draft' in args))
                    return ''
                return ''

            with patch.object(proposer, 'ROOT', root), patch.object(proposer, 'run', side_effect=run), \
                 patch.object(proposer, 'check_identity'), \
                 patch.object(proposer, 'read_existing_candidate', return_value=None), \
                 patch.object(proposer, 'audit_update', return_value=(updated, metadata, {'reviewer': 'automated:test'})), \
                 patch.dict(os.environ, {'GITHUB_REPOSITORY': 'desirecore/market', 'MARKET_MAINTAINER_LOGIN': 'mashagua'}), \
                 patch('sys.argv', ['propose', str(results), '--publish', '--coverage-file', str(root/'coverage.json')]):
                proposer.main()
            self.assertIn(('closed', '396'), events)
            self.assertIn(('created', False), events)


if __name__ == "__main__":
    unittest.main()
