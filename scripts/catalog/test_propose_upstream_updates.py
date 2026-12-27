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
import yaml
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

    def exercise_group(self, *, opened='', closed='', blocked='', fail=False, invalid=False):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            items = []
            for name in ('sample', 'sample-zh'):
                folder = root / 'skills' / name
                folder.mkdir(parents=True)
                entry = copy.deepcopy(self.entry)
                entry.update(id=name)
                entry['source']['path'] = 'skills/' + name
                self.sidecar['governance']['availability'] = 'installable'
                (folder / 'entry.json').write_text(json.dumps(entry))
                (folder / 'catalog-metadata.v1.json').write_text(json.dumps(self.sidecar))
                items.append(dict(self.result, id=name))
            (root / 'results').write_text(json.dumps(items))
            calls = []
            def audit(entry, meta, result, **kw):
                if entry['id'] == blocked:
                    raise proposer.AuditBlocked('license changed')
                return (*candidate(entry, meta, result), {'id':entry['id']})
            def run(*args, cwd=None):
                if args[:3] == ('gh','pr','list'):
                    head = {'open':opened, 'closed':closed}.get(args[args.index('--state')+1])
                    return json.dumps([dict(headRefName=head)] if head else [])
                if args[:2] == ('git','ls-remote'):
                    raise subprocess.CalledProcessError(2, args)
                if args[:3] == ('git','worktree','add'):
                    shutil.copytree(root/'skills', Path(args[4])/'skills')
                if args[0] == 'uv' and invalid and len(list(cwd.glob('skills/*/upstream-audit*'))) > 1:
                    raise subprocess.CalledProcessError(1, args)
                if args[:3] == ('gh','pr','create'):
                    branch = args[args.index('--head')+1]
                    calls.append((branch, '--draft' in args))
                    if fail:
                        raise subprocess.CalledProcessError(1, args)
                    if proposer.members(branch):
                        self.assertEqual({json.loads(p.read_text())['id'] for p in cwd.glob('skills/*/upstream-audit*')},
                                         {'sample', 'sample-zh'})
                return ''
            with patch.object(proposer,'ROOT',root), patch.object(proposer,'check_identity'), \
                    patch.object(proposer,'run',side_effect=run), patch.object(proposer,'audit_update',side_effect=audit), \
                    patch.dict(os.environ, {'GITHUB_REPOSITORY':'desirecore/market'}), \
                    patch('sys.argv',['propose',str(root/'results'),'--publish','--coverage-file',str(root/'out')]):
                if fail:
                    with self.assertRaises(SystemExit):
                        proposer.main()
                else:
                    proposer.main()
            return calls, [r['status'] for r in json.loads((root/'out').read_text())]

    def test_same_source_one_ready_and_no_republishing(self):
        branch = 'updates/group/sample+sample-zh-' + self.new[:12]
        self.assertEqual(self.exercise_group(), ([(branch,False)], ['audit-passed']*2))
        self.assertEqual(self.exercise_group(opened=branch), ([], ['already-open']*2))
        self.assertEqual(self.exercise_group(closed=branch), ([], ['already-proposed']*2))
        self.assertEqual(self.exercise_group(fail=True), ([(branch,False)], ['publish-failed']*2))
        calls, _ = self.exercise_group(opened='updates/sample-zh-' + self.new[:12])
        self.assertEqual(calls, [('updates/sample-' + self.new[:12],False)])

    def test_group_validation_failure_falls_back_before_push_and_blocked_stays_separate(self):
        singles = ['updates/' + name + '-' + self.new[:12] for name in ('sample','sample-zh')]
        self.assertEqual(self.exercise_group(invalid=True)[0], [(n,False) for n in singles])
        self.assertEqual(self.exercise_group(blocked='sample-zh')[0], [(singles[0],False),(singles[1],True)])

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


    def exercise_publish(self, audited=True, validation_failure=False, publish_failure=False, existing_open=False, old_receipt=False, push_failure=False, orphan=False, unknown_ref=False, next_item=False):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary); folder = root / 'skills/sample'; folder.mkdir(parents=True)
            (folder/'entry.json').write_text(json.dumps(self.entry))
            (folder/'catalog-metadata.v1.json').write_text(json.dumps(self.sidecar))
            if old_receipt:
                (folder/'upstream-audit.v1.json').write_text(json.dumps({'source':{'ref':self.old},'genuineOldReceipt':True}))
            items = [self.result]
            if next_item:
                second = root / 'skills/second'
                shutil.copytree(folder, second)
                (second/'entry.json').write_text(json.dumps({**self.entry, 'id':'second'}))
                items.append({**self.result, 'id':'second'})
            results = root/'results.json'; results.write_text(json.dumps(items))
            updated, metadata = candidate(self.entry, self.sidecar, self.result)
            metadata['governance']['compliance'].update(reviewedRef=self.new, reviewedBy='automated:test')
            seen = {'pushed': [], 'created': []}
            def run(*args, cwd=None):
                if args[:2] == ('git', 'ls-remote'):
                    ref = args[-1]
                    if ref.startswith('refs/heads/updates/sample-'):
                        if unknown_ref:
                            raise subprocess.CalledProcessError(128, args, stderr='raw network error')
                        if orphan:
                            return f"{self.old}\t{ref}"
                    raise subprocess.CalledProcessError(2, args)
                if args[:2] == ('git', 'push'):
                    seen['pushed'].append(args[-1])
                    if push_failure and 'updates/sample-' in args[-1]:
                        raise subprocess.CalledProcessError(1, args, stderr='raw transport error')
                if args[:3] == ('gh', 'pr', 'list'):
                    return json.dumps([{'headRefName':'updates/sample-existing'}]) if existing_open and args[-1].endswith('headRefName') else '[]'
                if args[:3] == ('git', 'worktree', 'add'):
                    shutil.copytree(root/'skills', Path(args[4])/'skills'); return ''
                if args[0] == 'uv' and validation_failure:
                    raise subprocess.CalledProcessError(1, args, output='catalog failure')
                if args[:3] == ('gh', 'pr', 'create'):
                    head = args[args.index('--head') + 1]
                    if publish_failure and head.startswith('updates/sample-'):
                        raise subprocess.CalledProcessError(1, args, stderr='API unavailable')
                    seen['created'].append(head)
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
                if publish_failure or push_failure or orphan or unknown_ref:
                    with self.assertRaises(SystemExit) as exit: proposer.main()
                    self.assertEqual(exit.exception.code, 1)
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

    def test_read_existing_candidate_tolerates_missing_audit_on_draft_only(self):
        pr = {'number': 699, 'headRefOid': self.new, 'isDraft': True}
        def fake_run(*args, **kwargs):
            target = args[-1]
            if 'entry.json' in target:
                return json.dumps(self.entry)
            if 'catalog-metadata.v1.json' in target:
                return json.dumps(self.sidecar)
            if 'upstream-audit.v1.json' in target:
                raise subprocess.CalledProcessError(1, args, stderr='gh: Not Found (HTTP 404)')
            if 'check-runs' in target:
                return json.dumps({'total_count': 0, 'check_runs': []})
            raise AssertionError(f'unexpected call {args}')
        with patch.object(proposer, 'run', side_effect=fake_run):
            view = proposer.read_existing_candidate('desirecore/market', 'sample', pr)
            self.assertIsNone(view['audit'])
            with self.assertRaises(subprocess.CalledProcessError):
                proposer.read_existing_candidate('desirecore/market', 'sample', {**pr, 'isDraft': False})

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

    def _frontmatter_block(self, extra_gates=()):
        error = proposer.AuditBlocked('名称、简介、依赖、兼容性或其他结构化声明有变化，需同步审核元数据和翻译')
        error.findings = [
            dict(id='sample', path='.', oldRef=self.old, newRef=self.new,
                 gate='actual-pipeline-failure', state='blocked', origin='unknown',
                 reason=str(error), repair='sync'),
            dict(id='sample', path='SKILL.md', oldRef=self.old, newRef=self.new,
                 gate='description-and-locales', state='manual_review', origin='changed',
                 reason='Upstream description changed', repair='sync locales'),
        ]
        for gate in extra_gates:
            error.findings.append(dict(id='sample', path='LICENSE', oldRef=self.old, newRef=self.new,
                                       gate=gate, state='blocked', origin='changed',
                                       reason='license changed', repair='human review'))
        return error

    def exercise_frontmatter_publish(self, *, recover=True, extra_gates=()):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary); folder = root / 'skills/sample'; folder.mkdir(parents=True)
            (folder/'entry.json').write_text(json.dumps(self.entry))
            (folder/'catalog-metadata.v1.json').write_text(json.dumps(self.sidecar))
            results = root/'results.json'; results.write_text(json.dumps([self.result]))
            updated, metadata = candidate(self.entry, self.sidecar, self.result)
            metadata['governance']['compliance'].update(reviewedRef=self.new, reviewedBy='automated:source-license-metadata-v1')
            metadata.setdefault('presentation', {}).setdefault('i18n', {})
            updated.setdefault('i18n', {
                'zh-CN': {'shortDesc': '已按当前上游简介更新的中文简介。'},
                'en-US': {'shortDesc': 'Updated English listing summary for the current upstream description.'},
            })
            review = {
                'schemaVersion': 1,
                'reviewedBy': 'automated:static-diff-review',
                'reviewedAt': '2026-12-24',
                'notes': 'Static frontmatter/description sync.',
                'acceptedFrontmatterSha256': {'': 'a' * 64},
                'acceptedDescriptionAndLocales': {
                    'fromRef': self.old, 'toRef': self.new,
                    'files': [{'path': '', 'oldDescription': 'old', 'newDescription': 'new',
                               'newFrontmatterSha256': 'a' * 64,
                               'locales': {
                                   'zh-CN': {'shortDesc': updated['i18n']['zh-CN']['shortDesc'],
                                             'sha256': 'b' * 64, 'previousShortDesc': '旧'},
                                   'en-US': {'shortDesc': updated['i18n']['en-US']['shortDesc'],
                                             'sha256': 'c' * 64, 'previousShortDesc': 'old english'},
                               }}],
                },
            }
            files = {'skills/sample/special-review.v1.json': json.dumps(review, ensure_ascii=False, indent=2) + '\n'}
            seen = {'created': [], 'draft': None, 'files': []}

            def run(*args, cwd=None):
                if args[:2] == ('git', 'ls-remote'):
                    raise subprocess.CalledProcessError(2, args)
                if args[:3] == ('gh', 'pr', 'list'):
                    return '[]'
                if args[:3] == ('git', 'worktree', 'add'):
                    shutil.copytree(root/'skills', Path(args[4])/'skills'); return ''
                if args[:3] == ('gh', 'pr', 'create'):
                    seen['created'].append(args[args.index('--head') + 1])
                    seen['draft'] = '--draft' in args
                    seen['review'] = json.loads((cwd/'skills/sample/special-review.v1.json').read_text()) if (cwd/'skills/sample/special-review.v1.json').exists() else None
                    seen['entry'] = json.loads((cwd/'skills/sample/entry.json').read_text())
                    seen['audit'] = json.loads((cwd/'skills/sample/upstream-audit.v1.json').read_text()) if (cwd/'skills/sample/upstream-audit.v1.json').exists() else None
                    seen['metadata'] = json.loads((cwd/'skills/sample/catalog-metadata.v1.json').read_text())
                return ''

            recovered = ((updated, metadata), {'reviewer': 'automated:source-license-metadata-v1',
                                               'source': {'previousRef': self.old, 'ref': self.new},
                                               '_files': files}, None)
            with patch.object(proposer, 'ROOT', root), patch.object(proposer, 'run', side_effect=run), \
                 patch.object(proposer, 'check_identity'), \
                 patch.object(proposer, 'audit_update', side_effect=self._frontmatter_block(extra_gates)), \
                 patch.object(proposer, 'try_recover_frontmatter_update',
                              return_value=((updated, metadata, recovered[1] | {'_files': files}, review, files)
                                            if recover else None)), \
                 patch.dict(os.environ, {'GITHUB_REPOSITORY':'desirecore/market', 'MARKET_MAINTAINER_LOGIN':'mashagua'}), \
                 patch('sys.argv', ['propose', str(results), '--publish', '--coverage-file', str(root/'coverage.json')]):
                proposer.main()
            seen['coverage'] = json.loads((root/'coverage.json').read_text())
            return seen

    def test_description_only_change_creates_ready_pr_with_synced_evidence(self):
        result = self.exercise_frontmatter_publish(recover=True)
        self.assertFalse(result['draft'])
        self.assertEqual(result['coverage'][0]['status'], 'audit-passed')
        self.assertEqual(result['review']['reviewedBy'], 'automated:static-diff-review')
        self.assertEqual(result['review']['acceptedDescriptionAndLocales']['fromRef'], self.old)
        self.assertEqual(result['review']['acceptedDescriptionAndLocales']['toRef'], self.new)
        self.assertEqual(result['entry']['i18n']['zh-CN']['shortDesc'], '已按当前上游简介更新的中文简介。')
        self.assertEqual(result['metadata']['governance']['compliance']['reviewedRef'], self.new)
        self.assertNotIn('_files', result['audit'])

    def test_description_change_plus_license_blocker_stays_draft(self):
        result = self.exercise_frontmatter_publish(recover=False, extra_gates=('installed-project-notice',))
        self.assertTrue(result['draft'])
        self.assertIsNone(result['review'])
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

    def test_push_failure_preserves_failure_but_continues_to_next_item(self):
        result = self.exercise_publish(push_failure=True, next_item=True)
        self.assertEqual(result['created'], [f'updates/second-{self.new[:12]}'])
        by_id = {r['id']: r for r in result['coverage']}
        self.assertEqual(by_id['sample']['status'], 'publish-failed')
        self.assertIn(' at push', by_id['sample']['reason'])
        self.assertNotIn('raw transport error', by_id['sample']['reason'])
        self.assertEqual(by_id['second']['status'], 'audit-passed')

    def test_pr_create_failure_then_stranded_ref_is_never_overwritten(self):
        first = self.exercise_publish(publish_failure=True)
        self.assertEqual(first['created'], [])
        self.assertEqual(len(first['pushed']), 1)
        self.assertIn(' at create-pr', first['coverage'][0]['reason'])
        next_run = self.exercise_publish(orphan=True)
        self.assertEqual(next_run['pushed'], [])
        self.assertEqual(next_run['created'], [])
        self.assertIn(self.old, next_run['coverage'][0]['reason'])

    def test_remote_lookup_failure_is_not_absence(self):
        result = self.exercise_publish(unknown_ref=True)
        self.assertEqual(result['pushed'], [])
        self.assertEqual(result['created'], [])
        self.assertIn('Remote ref lookup failed', result['coverage'][0]['reason'])
        self.assertNotIn('raw network error', result['coverage'][0]['reason'])

    def test_create_only_push_never_fast_forwards_an_existing_remote_branch(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            repo, remote = root/'repo', root/'remote'
            subprocess.run(['git', 'init', '-q', str(repo)], check=True)
            subprocess.run(['git', 'init', '-q', '--bare', str(remote)], check=True)
            proposer.run('git', 'remote', 'add', 'origin', str(remote), cwd=repo)
            branch = 'updates/sample-' + self.new[:12]
            def commit():
                proposer.run('git', '-c', 'user.name=fixture', '-c', 'user.email=fixture@example.com',
                             'commit', '-q', '--allow-empty', '-m', 'fixture', cwd=repo)
            commit()
            self.assertIsNone(proposer.remote_branch_tip(branch, repo))
            proposer.push_new_branch(branch, repo)
            first = proposer.remote_branch_tip(branch, repo)
            self.assertEqual(first, proposer.run('git', 'rev-parse', 'HEAD', cwd=repo))
            commit()
            with self.assertRaises(subprocess.CalledProcessError):
                proposer.push_new_branch(branch, repo)
            self.assertEqual(first, proposer.remote_branch_tip(branch, repo))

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
                elif args[:3] in (('git', 'push', 'origin'), ('gh', 'pr', 'ready')) or args[:4] == ('gh', 'api', '--method', 'PATCH'):
                    events.append(args[:4] if args[:2] == ('gh', 'api') else args[:3])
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
        self.assertIn(('gh', 'api', '--method', 'PATCH'), events)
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

    def test_standard_five_section_pr_body_for_ready_and_draft(self):
        required_sections = (
            "## 改了什么 / What Changed",
            "## 修改前 / Before",
            "## 修改后 / After",
            "## 影响了什么 / Impact",
            "## 怎么验证 / Verification",
        )
        ready_body = proposer._format_pr_body(
            "sample", self.old, self.new, ["skills/sample/entry.json"], {"reviewer": "automated:test"}
        )
        draft_body = proposer._format_pr_body(
            "sample", self.old, self.new, ["skills/sample/entry.json"], None, "blocked-reason"
        )
        for heading in required_sections:
            self.assertIn(heading, ready_body)
            self.assertIn(heading, draft_body)
        self.assertIn("blocked-reason", draft_body)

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
                if args[:2] == ('git', 'ls-remote'):
                    raise subprocess.CalledProcessError(2, args)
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

    def test_oldest_updated_order_prevents_alphabetical_starvation(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for item_id, ts in (('alpha', '2026-12-10T00:00:00Z'), ('zeta', '2026-11-01T00:00:00Z'), ('mid', '2026-11-15T00:00:00Z')):
                folder = root / 'skills' / item_id
                folder.mkdir(parents=True)
                meta = json.loads(json.dumps(self.sidecar))
                meta['timestamps'] = {'catalogUpdatedAt': {'state': 'known', 'value': ts, 'precision': 'second'}}
                (folder / 'catalog-metadata.v1.json').write_text(json.dumps(meta))
            raw = [{'id': 'alpha'}, {'id': 'mid'}, {'id': 'zeta'}]
            ordered = proposer.order_results(raw, root, 'oldest-updated')
            self.assertEqual([r['id'] for r in ordered], ['zeta', 'mid', 'alpha'])
            alpha_order = proposer.order_results(raw, root, 'alphabetical')
            self.assertEqual([r['id'] for r in alpha_order], ['alpha', 'mid', 'zeta'])

    def test_unlimited_ready_and_separate_draft_limit_and_filters(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            ids = ('alpha-blocked', 'beta-blocked', 'gamma-ready', 'delta-ready')
            raw_results = []
            for item_id in ids:
                folder = root / 'skills' / item_id
                folder.mkdir(parents=True)
                entry = json.loads(json.dumps(self.entry))
                entry['id'] = item_id
                sidecar = json.loads(json.dumps(self.sidecar))
                sidecar['timestamps'] = {'catalogUpdatedAt': {'state': 'known', 'value': '2026-11-01T00:00:00Z', 'precision': 'second'}}
                (folder / 'entry.json').write_text(json.dumps(entry))
                (folder / 'catalog-metadata.v1.json').write_text(json.dumps(sidecar))
                raw_results.append({**self.result, 'id': item_id})
            results_file = root / 'results.json'
            results_file.write_text(json.dumps(raw_results))

            created = []

            def fake_prepare(entry, sidecar, result, candidate_view=None):
                item_id = result['id']
                updated, meta = candidate(entry, sidecar, result)
                if item_id.endswith('-ready'):
                    meta['governance']['compliance'].update(reviewedRef=self.new, reviewedBy='automated:test')
                    return (updated, meta), {'reviewer': 'automated:test'}, ''
                return (updated, meta), None, 'blocked-for-test'

            def run(*args, cwd=None):
                if args[:2] == ('git', 'ls-remote'):
                    raise subprocess.CalledProcessError(2, args)
                if args[:3] == ('gh', 'pr', 'list'):
                    return '[]'
                if args[:3] == ('git', 'worktree', 'add'):
                    shutil.copytree(root / 'skills', Path(args[4]) / 'skills')
                    return ''
                if args[:3] == ('gh', 'pr', 'create'):
                    head = args[args.index('--head') + 1]
                    created.append((head, '--draft' in args))
                    return ''
                return ''

            # 1) --limit 0 --draft-limit 1: both ready PRs created, drafts capped at 1 (never crowding out ready)
            with patch.object(proposer, 'ROOT', root), patch.object(proposer, 'run', side_effect=run), \
                 patch.object(proposer, 'check_identity'), \
                 patch.object(proposer, 'prepare_proposal', side_effect=fake_prepare), \
                 patch.dict(os.environ, {'GITHUB_REPOSITORY': 'desirecore/market', 'MARKET_MAINTAINER_LOGIN': 'mashagua'}), \
                 patch('sys.argv', ['propose', str(results_file), '--publish', '--limit', '0', '--draft-limit', '1',
                                    '--order', 'alphabetical', '--coverage-file', str(root / 'cov1.json')]):
                proposer.main()
            ready_created = [h for h, is_draft in created if not is_draft]
            draft_created = [h for h, is_draft in created if is_draft]
            self.assertEqual(len(ready_created), 2)
            self.assertEqual(len(draft_created), 1)

            # 2) --only-ready + --ids filter: skips drafts and unselected skills
            created.clear()
            with patch.object(proposer, 'ROOT', root), patch.object(proposer, 'run', side_effect=run), \
                 patch.object(proposer, 'check_identity'), \
                 patch.object(proposer, 'prepare_proposal', side_effect=fake_prepare), \
                 patch.dict(os.environ, {'GITHUB_REPOSITORY': 'desirecore/market', 'MARKET_MAINTAINER_LOGIN': 'mashagua'}), \
                 patch('sys.argv', ['propose', str(results_file), '--publish', '--limit', '0', '--only-ready',
                                    '--ids', 'alpha-blocked,gamma-ready', '--coverage-file', str(root / 'cov2.json')]):
                proposer.main()
            self.assertEqual(created, [(f'updates/gamma-ready-{self.new[:12]}', False)])
            cov2 = {r['id']: r for r in json.loads((root / 'cov2.json').read_text())}
            self.assertEqual(cov2['alpha-blocked']['status'], 'manual-review-required')
            self.assertEqual(cov2['delta-ready']['status'], 'not-checked')

    def test_deferred_static_media_listing_only_entry_is_proposed_instead_of_governance_blocked(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            raw_results = []
            for item_id, enable_deferred in (('plain-listing', False), ('deferred-media-listing', True)):
                folder = root / 'skills' / item_id
                folder.mkdir(parents=True)
                entry = json.loads(json.dumps(self.entry))
                entry['id'] = item_id
                sidecar = json.loads(json.dumps(self.sidecar))
                sidecar['governance']['availability'] = 'listing-only'
                (folder / 'entry.json').write_text(json.dumps(entry))
                (folder / 'catalog-metadata.v1.json').write_text(json.dumps(sidecar))
                if enable_deferred:
                    (folder / 'special-review.v1.json').write_text(json.dumps({
                        'schemaVersion': 1,
                        'reviewedBy': 'mashagua',
                        'reviewedAt': '2026-12-19',
                        'notes': 'Deferred static media audit enabled.',
                        'allowDeferredStaticMediaAudit': True,
                    }))
                raw_results.append({**self.result, 'id': item_id})
            results_file = root / 'results.json'
            results_file.write_text(json.dumps(raw_results))

            def fake_prepare(entry, sidecar, result, candidate_view=None):
                updated, meta = candidate(entry, sidecar, result)
                meta['governance']['compliance'].update(reviewedRef=self.new, reviewedBy='automated:test')
                return (updated, meta), {'reviewer': 'automated:test'}, ''

            with patch.object(proposer, 'ROOT', root), \
                 patch.object(proposer, 'prepare_proposal', side_effect=fake_prepare), \
                 patch('sys.argv', ['propose', str(results_file), '--limit', '0', '--coverage-file', str(root / 'cov.json')]):
                proposer.main()
            cov = {r['id']: r for r in json.loads((root / 'cov.json').read_text())}
            self.assertEqual(cov['plain-listing']['status'], 'governance-blocked')
            self.assertEqual(cov['deferred-media-listing']['status'], 'audit-passed')

    def _make_git_upstream_fixture(self, temp_dir: Path, *, break_license: bool = False):
        from audit_skill_update import audit_snapshots
        upstream = temp_dir / 'upstream'
        upstream.mkdir(parents=True)
        subprocess.run(['git', 'init', '-q', str(upstream)], check=True)
        subprocess.run(['git', '-C', str(upstream), 'config', 'user.name', 'test'], check=True)
        subprocess.run(['git', '-C', str(upstream), 'config', 'user.email', 'test@example.com'], check=True)
        mit = (Path(__file__).resolve().parents[2] / 'LICENSE').read_text()
        (upstream / 'LICENSE').write_text(mit)
        (upstream / 'SKILL.md').write_text('---\nname: sample\ndescription: Sample test skill.\nversion: 1.0.0\n---\nBody\n')
        subprocess.run(['git', '-C', str(upstream), 'add', '-A'], check=True)
        subprocess.run(['git', '-C', str(upstream), 'commit', '-q', '-m', 'old'], check=True)
        old = subprocess.run(['git', '-C', str(upstream), 'rev-parse', 'HEAD'], check=True, capture_output=True, text=True).stdout.strip()
        (upstream / 'SKILL.md').write_text('---\nname: sample\ndescription: Sample test skill.\nversion: 1.0.0\n---\nUpdated body\n')
        if break_license:
            (upstream / 'LICENSE').write_text('Proprietary altered terms\n')
        subprocess.run(['git', '-C', str(upstream), 'add', '-A'], check=True)
        subprocess.run(['git', '-C', str(upstream), 'commit', '-q', '-m', 'new'], check=True)
        new = subprocess.run(['git', '-C', str(upstream), 'rev-parse', 'HEAD'], check=True, capture_output=True, text=True).stdout.strip()

        entry = {
            'id': 'sample',
            'latestVersion': '1.0.0',
            'source': {'kind': 'git', 'repoUrl': 'https://github.com/example/sample.git', 'ref': old},
            'i18n': {
                'zh-CN': {'shortDesc': '用于测试草稿转正的示例技能。'},
                'en-US': {'shortDesc': 'Sample skill fixture for draft promotion tests.'},
            },
        }
        sidecar = {
            'identity': {'kind': 'skill', 'id': 'sample'},
            'provenance': {'content': {'kind': 'git', 'url': entry['source']['repoUrl'], 'ref': old}},
            'presentation': {
                'defaultLocale': 'en-US',
                'i18n': {
                    'en-US': {'name': 'sample', 'summary': entry['i18n']['en-US']['shortDesc']},
                    'zh-CN': {'name': 'sample', 'summary': entry['i18n']['zh-CN']['shortDesc']},
                },
                'tags': [],
            },
            'release': {'state': 'known', 'version': '1.0.0', 'versionScheme': 'semver'},
            'governance': {
                'availability': 'installable',
                'license': {'state': 'known', 'value': 'MIT', 'evidencePath': 'LICENSE'},
                'compliance': {
                    'licenseEvidencePath': 'LICENSE',
                    'reviewedRef': old,
                    'reviewedAt': '2026-12-01',
                    'reviewedBy': 'mashagua',
                    'upstreamEndorsed': False,
                },
            },
        }
        result = {'id': 'sample', 'kind': 'skill', 'url': entry['source']['repoUrl'],
                  'ref': old, 'head': new, 'issues': [{'status': 'outdated'}]}

        def real_local_audit(ent, meta, res, observed_at=None, special_review=None, candidate_view=None):
            return audit_snapshots(upstream, ent, meta, res, observed_at or '2026-12-27T00:00:00Z',
                                   special_review=special_review, candidate_view=candidate_view)

        return old, new, entry, sidecar, result, real_local_audit

    def test_unsigned_draft_pr_with_failing_candidate_view_promotes_via_real_audit_snapshots(self):
        with tempfile.TemporaryDirectory() as temporary:
            temp_dir = Path(temporary)
            old, new, entry, sidecar, result, real_local_audit = self._make_git_upstream_fixture(temp_dir)
            root = temp_dir / 'market'
            folder = root / 'skills/sample'
            folder.mkdir(parents=True)
            (folder / 'entry.json').write_text(json.dumps(entry))
            (folder / 'catalog-metadata.v1.json').write_text(json.dumps(sidecar))
            results_path = root / 'results.json'
            results_path.write_text(json.dumps([result]))
            branch = f'updates/sample-{new[:12]}'
            draft_entry, draft_meta = candidate(entry, sidecar, result)
            realistic_draft_view = {
                'head': '1' * 40,
                'number': 717,
                'isDraft': True,
                'entry': draft_entry,
                'metadata': draft_meta,
                'audit': None,
                'checks': [{'name': 'validate', 'status': 'completed', 'conclusion': 'failure', 'details_url': 'https://example.test/check'}],
            }
            events = []

            def run(*args, cwd=None):
                if args[:3] == ('gh', 'pr', 'list'):
                    return json.dumps([{'number': 717, 'headRefOid': '1' * 40, 'isDraft': True, 'headRefName': branch}])
                if args[:3] == ('gh', 'pr', 'view'):
                    return json.dumps({
                        'commits': [
                            {'messageHeadline': 'chore(market): 提议更新 sample 上游快照'},
                            {'messageHeadline': f"Merge commit '{'9' * 40}' into HEAD"},
                            {'messageHeadline': 'chore(market): 重审通过并更新 sample 上游快照'},
                        ],
                        'files': [{'path': 'skills/sample/entry.json'}, {'path': 'skills/sample/catalog-metadata.v1.json'}],
                    })
                if args[:2] == ('git', 'rev-parse'):
                    return '9' * 40
                if args[:3] == ('git', 'worktree', 'add'):
                    shutil.copytree(root / 'skills', Path(args[4]) / 'skills')
                    return ''
                if args[:2] == ('git', 'status'):
                    return ' M skills/sample/catalog-metadata.v1.json'
                if args[:3] in (('git', 'push', 'origin'), ('gh', 'pr', 'ready')) or args[:4] == ('gh', 'api', '--method', 'PATCH'):
                    events.append(args[:4] if args[:2] == ('gh', 'api') else args[:3])
                return ''

            with patch.object(proposer, 'ROOT', root), patch.object(proposer, 'run', side_effect=run), \
                 patch.object(proposer, 'check_identity'), \
                 patch.object(proposer, 'read_existing_candidate', return_value=realistic_draft_view), \
                 patch.object(proposer, 'audit_update', side_effect=real_local_audit), \
                 patch.dict(os.environ, {'GITHUB_REPOSITORY': 'desirecore/market', 'MARKET_MAINTAINER_LOGIN': 'mashagua'}), \
                 patch('sys.argv', ['propose', str(results_path), '--publish', '--coverage-file', str(root / 'cov.json')]):
                proposer.main()
            self.assertIn(('git', 'push', 'origin'), events)
            self.assertIn(('gh', 'api', '--method', 'PATCH'), events)
            self.assertIn(('gh', 'pr', 'ready'), events)
            cov = json.loads((root / 'cov.json').read_text())
            self.assertEqual(cov[0]['status'], 'audit-passed')
            self.assertEqual(cov[0]['findings'], [])

    def test_stale_unsigned_draft_pr_with_candidate_source_mismatch_rotates_via_real_audit_snapshots(self):
        with tempfile.TemporaryDirectory() as temporary:
            temp_dir = Path(temporary)
            old, new, entry, sidecar, result, real_local_audit = self._make_git_upstream_fixture(temp_dir)
            root = temp_dir / 'market'
            folder = root / 'skills/sample'
            folder.mkdir(parents=True)
            (folder / 'entry.json').write_text(json.dumps(entry))
            (folder / 'catalog-metadata.v1.json').write_text(json.dumps(sidecar))
            results_path = root / 'results.json'
            results_path.write_text(json.dumps([result]))
            stale_sha = 'c' * 40
            stale_branch = f'updates/sample-{stale_sha[:12]}'
            stale_entry = copy.deepcopy(entry)
            stale_entry['source']['ref'] = stale_sha
            stale_meta = copy.deepcopy(sidecar)
            stale_meta['provenance']['content']['ref'] = stale_sha
            realistic_stale_view = {
                'head': '2' * 40,
                'number': 699,
                'isDraft': True,
                'entry': stale_entry,
                'metadata': stale_meta,
                'audit': None,
                'checks': [{'name': 'validate', 'status': 'completed', 'conclusion': 'failure', 'details_url': 'https://example.test/check'}],
            }
            events = []

            def run(*args, cwd=None):
                if args[:2] == ('git', 'ls-remote'):
                    raise subprocess.CalledProcessError(2, args)
                if args[:3] == ('gh', 'pr', 'list'):
                    if '--head' in args:
                        return '[]'
                    return json.dumps([{'number': 699, 'headRefOid': '2' * 40, 'isDraft': True, 'headRefName': stale_branch}])
                if args[:3] == ('gh', 'pr', 'view'):
                    return json.dumps({
                        'commits': [{'messageHeadline': 'chore(market): 提议更新 sample 上游快照'}],
                        'files': [{'path': 'skills/sample/entry.json'}, {'path': 'skills/sample/catalog-metadata.v1.json'}],
                    })
                if args[:3] == ('gh', 'pr', 'close'):
                    events.append(('closed', args[3]))
                    return ''
                if args[:3] == ('git', 'worktree', 'add'):
                    shutil.copytree(root / 'skills', Path(args[4]) / 'skills')
                    return ''
                if args[:3] == ('gh', 'pr', 'create'):
                    events.append(('created', args[args.index('--head') + 1], '--draft' in args))
                    return ''
                return ''

            with patch.object(proposer, 'ROOT', root), patch.object(proposer, 'run', side_effect=run), \
                 patch.object(proposer, 'check_identity'), \
                 patch.object(proposer, 'read_existing_candidate', return_value=realistic_stale_view), \
                 patch.object(proposer, 'audit_update', side_effect=real_local_audit), \
                 patch.dict(os.environ, {'GITHUB_REPOSITORY': 'desirecore/market', 'MARKET_MAINTAINER_LOGIN': 'mashagua'}), \
                 patch('sys.argv', ['propose', str(results_path), '--publish', '--coverage-file', str(root / 'cov.json')]):
                proposer.main()
            self.assertIn(('closed', '699'), events)
            self.assertIn(('created', f'updates/sample-{new[:12]}', False), events)
            cov = json.loads((root / 'cov.json').read_text())
            self.assertEqual(cov[0]['status'], 'audit-passed')

    def test_blocked_draft_pr_with_candidate_view_stays_draft_and_reports_findings(self):
        with tempfile.TemporaryDirectory() as temporary:
            temp_dir = Path(temporary)
            old, new, entry, sidecar, result, real_local_audit = self._make_git_upstream_fixture(temp_dir, break_license=True)
            root = temp_dir / 'market'
            folder = root / 'skills/sample'
            folder.mkdir(parents=True)
            (folder / 'entry.json').write_text(json.dumps(entry))
            (folder / 'catalog-metadata.v1.json').write_text(json.dumps(sidecar))
            results_path = root / 'results.json'
            results_path.write_text(json.dumps([result]))
            branch = f'updates/sample-{new[:12]}'
            draft_entry, draft_meta = candidate(entry, sidecar, result)
            realistic_draft_view = {
                'head': '3' * 40,
                'number': 714,
                'isDraft': True,
                'entry': draft_entry,
                'metadata': draft_meta,
                'audit': None,
                'checks': [{'name': 'validate', 'status': 'completed', 'conclusion': 'failure', 'details_url': 'https://example.test/check'}],
            }
            events = []

            def run(*args, cwd=None):
                if args[:3] == ('gh', 'pr', 'list'):
                    return json.dumps([{'number': 714, 'headRefOid': '3' * 40, 'isDraft': True, 'headRefName': branch}])
                if args[:3] in (('gh', 'pr', 'ready'), ('gh', 'pr', 'close'), ('git', 'push', 'origin')):
                    events.append(args[:3])
                return ''

            with patch.object(proposer, 'ROOT', root), patch.object(proposer, 'run', side_effect=run), \
                 patch.object(proposer, 'check_identity'), \
                 patch.object(proposer, 'read_existing_candidate', return_value=realistic_draft_view), \
                 patch.object(proposer, 'audit_update', side_effect=real_local_audit), \
                 patch.dict(os.environ, {'GITHUB_REPOSITORY': 'desirecore/market', 'MARKET_MAINTAINER_LOGIN': 'mashagua'}), \
                 patch('sys.argv', ['propose', str(results_path), '--publish', '--coverage-file', str(root / 'cov.json')]):
                proposer.main()
            self.assertEqual(events, [])
            cov = json.loads((root / 'cov.json').read_text())
            self.assertEqual(cov[0]['status'], 'manual-review-required')
            self.assertTrue(any(r['gate'] == 'candidate-reviewed-ref' for r in cov[0]['findings']))

    def test_promote_verified_draft_pr_unshallows_depth_one_checkout_before_merging(self):
        with tempfile.TemporaryDirectory() as temporary:
            temp_dir = Path(temporary)
            remote = temp_dir / 'remote.git'
            subprocess.run(['git', 'init', '--bare', '-q', str(remote)], check=True)
            seed = temp_dir / 'seed'
            subprocess.run(['git', 'clone', '-q', str(remote), str(seed)], check=True)
            subprocess.run(['git', '-C', str(seed), 'config', 'user.name', 'seed'], check=True)
            subprocess.run(['git', '-C', str(seed), 'config', 'user.email', 'seed@example.com'], check=True)
            subprocess.run(['git', '-C', str(seed), 'checkout', '-q', '-b', 'main'], check=True)
            folder = seed / 'skills/sample'
            folder.mkdir(parents=True)
            (folder / 'entry.json').write_text(json.dumps(self.entry, indent=2) + '\n')
            (folder / 'catalog-metadata.v1.json').write_text(json.dumps(self.sidecar, indent=2) + '\n')
            subprocess.run(['git', '-C', str(seed), 'add', '-A'], check=True)
            subprocess.run(['git', '-C', str(seed), 'commit', '-q', '-m', 'initial main'], check=True)
            subprocess.run(['git', '-C', str(seed), 'push', '-q', 'origin', 'main'], check=True)

            branch = f'updates/sample-{self.new[:12]}'
            subprocess.run(['git', '-C', str(seed), 'checkout', '-q', '-b', branch], check=True)
            draft_entry, draft_meta = candidate(self.entry, self.sidecar, self.result)
            (folder / 'entry.json').write_text(json.dumps(draft_entry, indent=2) + '\n')
            (folder / 'catalog-metadata.v1.json').write_text(json.dumps(draft_meta, indent=2) + '\n')
            subprocess.run(['git', '-C', str(seed), 'add', '-A'], check=True)
            subprocess.run(['git', '-C', str(seed), 'commit', '-q', '-m', 'chore(market): 提议更新 sample 上游快照'], check=True)
            subprocess.run(['git', '-C', str(seed), 'push', '-q', 'origin', branch], check=True)

            # Advance main independently (e.g. special-review rule merged on main)
            subprocess.run(['git', '-C', str(seed), 'checkout', '-q', 'main'], check=True)
            (folder / 'special-review.v1.json').write_text(json.dumps({'schemaVersion': 1}, indent=2) + '\n')
            subprocess.run(['git', '-C', str(seed), 'add', '-A'], check=True)
            subprocess.run(['git', '-C', str(seed), 'commit', '-q', '-m', 'chore: add special review on main'], check=True)
            subprocess.run(['git', '-C', str(seed), 'push', '-q', 'origin', 'main'], check=True)

            # Simulate actions/checkout@v4 default depth=1 shallow clone of main
            shallow = temp_dir / 'shallow'
            subprocess.run(['git', 'clone', '-q', '--depth=1', '--branch', 'main', f'file://{remote}', str(shallow)], check=True)
            self.assertEqual(
                subprocess.run(['git', '-C', str(shallow), 'rev-parse', '--is-shallow-repository'],
                               check=True, capture_output=True, text=True).stdout.strip(),
                'true',
            )

            ready_calls = []
            real_run = proposer.run

            def hybrid_run(*args, cwd=None):
                effective_cwd = cwd if cwd is not None else shallow
                if args[0] == 'gh':
                    if args[:3] == ('gh', 'pr', 'view'):
                        return json.dumps({
                            'commits': [{'messageHeadline': 'chore(market): 提议更新 sample 上游快照'}],
                            'files': [{'path': 'skills/sample/entry.json'}, {'path': 'skills/sample/catalog-metadata.v1.json'}],
                        })
                    if args[:3] == ('gh', 'pr', 'ready'):
                        ready_calls.append(args[3])
                    return ''
                if args[0] == 'uv':
                    return ''
                return real_run(*args, cwd=effective_cwd)

            ready_meta = copy.deepcopy(draft_meta)
            ready_meta['governance']['compliance'].update(reviewedRef=self.new, reviewedBy='automated:test')
            with patch.object(proposer, 'ROOT', shallow), patch.object(proposer, 'run', side_effect=hybrid_run):
                promoted, note = proposer.promote_verified_draft_pr(
                    'desirecore/market', 'mashagua', 'sample',
                    {'number': 717, 'isDraft': True, 'headRefName': branch},
                    branch,
                    shallow / 'skills/sample/entry.json',
                    shallow / 'skills/sample/catalog-metadata.v1.json',
                    (draft_entry, ready_meta),
                    {'reviewer': 'automated:test', 'source': {'ref': self.new}},
                    self.result,
                )
            self.assertTrue(promoted, note)
            self.assertEqual(ready_calls, ['717'])
            # Verify remote branch contains both special-review.v1.json from main and upstream-audit.v1.json
            verify = temp_dir / 'verify'
            subprocess.run(['git', 'clone', '-q', '--branch', branch, str(remote), str(verify)], check=True)
            self.assertTrue((verify / 'skills/sample/special-review.v1.json').is_file())
            self.assertTrue((verify / 'skills/sample/upstream-audit.v1.json').is_file())


class UpstreamPublishWorkflowTests(unittest.TestCase):
    def test_check_job_uses_full_git_history_for_draft_promotion_merges(self):
        workflow = Path(proposer.ROOT) / '.github/workflows/upstream-health.yml'
        steps = yaml.safe_load(workflow.read_text())['jobs']['check']['steps']
        checkout_step = next(step for step in steps if str(step.get('uses', '')).startswith('actions/checkout@'))
        self.assertEqual(checkout_step.get('with', {}).get('fetch-depth'), 0)

    def test_tracked_evidence_is_audit_only_after_failed_proposal(self):
        workflow = Path(proposer.ROOT) / '.github/workflows/upstream-health.yml'
        steps = yaml.safe_load(workflow.read_text())['jobs']['check']['steps']
        script = next(step['run'] for step in steps if step.get('id') == 'propose')
        stub = """uv() {
          printf '%s\n' "$*" >> calls
          case "$*" in
            *propose_upstream_updates.py*) return "$PROPOSAL_EXIT" ;;
            *publish_tracked_updates.py*) return "$TRACKED_EXIT" ;;
          esac
        }
        """
        for propose, tracked, expected, publish in [(0, 0, 0, True), (7, 0, 7, False), (7, 8, 7, False), (0, 8, 8, True)]:
            with self.subTest(propose=propose, tracked=tracked), tempfile.TemporaryDirectory() as temp:
                env = {**os.environ, 'MAINTAINER_TOKEN_AVAILABLE': 'true',
                       'PROPOSAL_EXIT': str(propose), 'TRACKED_EXIT': str(tracked)}
                result = subprocess.run(['bash', '-ec', stub + '\n' + script], cwd=temp, env=env)
                self.assertEqual(result.returncode, expected)
                ordinary, followup = (Path(temp) / 'calls').read_text().splitlines()
                self.assertIn('--publish', ordinary)
                self.assertEqual('--publish' in followup, publish)
                self.assertIn('--report-file tracked-results.json', followup)


if __name__ == "__main__":
    unittest.main()
