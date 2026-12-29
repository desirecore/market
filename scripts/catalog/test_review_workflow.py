#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6.0"]
# ///
"""受信任邀请审核流程不能执行 PR 来源代码或将未知 422 当作审核成功。"""
from pathlib import Path
import json
import subprocess
import unittest
import yaml


class ReviewWorkflowTests(unittest.TestCase):
    def test_request_has_write_context_without_pr_code_execution(self):
        path = Path(__file__).resolve().parents[2] / '.github/workflows/auto-request-copilot-review.yml'
        text = path.read_text()
        workflow = yaml.load(text, Loader=yaml.BaseLoader)
        self.assertIn('pull_request', workflow['on'])
        self.assertNotIn('pull_request_target', workflow['on'])
        self.assertEqual(workflow['permissions']['pull-requests'], 'write')
        job_if = workflow['jobs']['request']['if']
        self.assertIn('github.event.pull_request.draft == false', job_if)
        self.assertIn('github.event.pull_request.head.repo.full_name == github.repository', job_if)
        for step in workflow['jobs']['request']['steps']:
            self.assertNotIn('uses', step)
            script = step.get('run', '')
            self.assertNotIn('checkout', script)
            self.assertNotIn('pull_request.head', script)
            self.assertNotIn('pull_request.title', script)
            self.assertNotIn('pull_request.body', script)
        self.assertIn('/reviews', text)
        self.assertNotIn('likely already reviewed', text)
        self.assertIn('synchronize', workflow['on']['pull_request']['types'])
        self.assertIn("github.event.action != 'synchronize'", job_if)
        self.assertIn("startsWith(github.event.pull_request.head.ref, 'updates/')", job_if)
        self.assertIn('not approval; reviewer may be unavailable', text)

    def test_required_validate_joins_separate_checks_and_never_swallows_a_failure(self):
        root = Path(__file__).resolve().parents[2] / '.github/workflows'
        workflow = yaml.load((root/'i18n-validate.yml').read_text(), Loader=yaml.BaseLoader)
        jobs = workflow['jobs']
        self.assertIn('builtin-review.yml', jobs['builtin-review']['uses'])
        self.assertNotIn('audit_local_builtin_review', str(jobs['catalog-i18n']))
        gate = jobs['validate']
        self.assertEqual(set(gate['needs']), {'catalog-i18n','builtin-review'})
        self.assertEqual(gate['if'], 'always()')
        for left, right in [('success','success'),('success','skipped'),('failure','success'),
                            ('success','failure'),('cancelled','success')]:
            result = subprocess.run(['bash','-ec',gate['steps'][0]['run']],
                                    env={'CATALOG':left,'REVIEW':right},capture_output=True)
            self.assertEqual(result.returncode == 0, left == right == 'success')
        merge = yaml.load((root/'merge-verified-updates.yml').read_text(), Loader=yaml.BaseLoader)
        self.assertIn(workflow['name'], merge['on']['workflow_run']['workflows'])
        repair = yaml.load((root/'repair-builtin-reviews.yml').read_text(), Loader=yaml.BaseLoader)
        self.assertEqual(set(repair['on']), {'push','workflow_dispatch'})
        self.assertEqual(repair['on']['push']['branches'], ['main'])
        self.assertIn("github.ref == 'refs/heads/main'",repair['jobs']['propose']['if'])

    def test_bot_creation_and_promoted_drafts_request_maintainer(self):
        root = Path(__file__).resolve().parents[2] / '.github/workflows'
        health = yaml.load((root/'upstream-health.yml').read_text(), Loader=yaml.BaseLoader)
        proposal = next(s for s in health['jobs']['check']['steps'] if s.get('id') == 'propose')
        self.assertEqual(proposal['env']['MARKET_PR_TOKEN'], '${{ github.token }}')
        self.assertIn('secrets.MARKET_MAINTAINER_TOKEN', proposal['env']['GH_TOKEN'])
        request = yaml.load((root/'auto-request-copilot-review.yml').read_text(), Loader=yaml.BaseLoader)
        step = request['jobs']['request']['steps'][0]
        self.assertIn("github.event.action == 'ready_for_review'", step['env']['PROMOTED_BOT_PR'])
        self.assertIn('41898282', step['env']['PROMOTED_BOT_PR'])
        self.assertIn('reviewers[]=mashagua', step['run'])

    def test_request_matcher_requires_structured_approval(self):
        root = Path(__file__).resolve().parents[2] / '.github/workflows'
        request = yaml.load((root/'auto-request-copilot-review.yml').read_text(), Loader=yaml.BaseLoader)
        request_filter = request['jobs']['request']['steps'][0]['env']['COPILOT_APPROVAL_FILTER']
        head = 'b'*40
        # APPROVED is a synthetic positive; real observed quota/changes/approval-like
        # prose all arrived as COMMENTED and cannot be structured approval.
        bot = {'login':'copilot-pull-request-reviewer[bot]','id':175728472,'type':'Bot'}
        positive = {'id':100,'user':bot,'state':'APPROVED','commit_id':head,'submitted_at':'2026-12-27T01:00:00Z'}
        quota = {**positive,'state':'COMMENTED','body':'Copilot was unable to review this pull request because the user who requested the review has insufficient remaining quota.'}
        cases = [
            ([[]],False), ([[positive]],True), ([[],[positive]],True),
            ([[quota]],False),
            ([[{**quota,'body':'### Approval recommended\n**No open issues**'}]],False),
            ([[{**positive,'commit_id':'a'*40}]],False),
            ([[{**positive,'state':'DISMISSED'}]],False),
            ([[{**positive,'state':'PENDING','submitted_at':None}]],False),
            ([[{**positive,'state':'CHANGES_REQUESTED'}]],False),
            ([[{**positive,'user':{**bot,'id':1}}]],False),
            ([[{**positive,'user':{**bot,'type':'User'}}]],False),
            ([[{**positive,'submitted_at':None}]],False),
            ([[positive],[{**quota,'id':101}]],False),
            ([[positive],[{**positive,'id':101,'state':'DISMISSED'}]],False),
            ([[positive],[{**quota,'id':None}]],False),
        ]
        for pages, expected in cases:
            with self.subTest(pages=pages):
                result = subprocess.run(['jq','-e','--arg','sha',head,request_filter],
                                        input=json.dumps(pages), capture_output=True, text=True)
                self.assertEqual(result.returncode == 0, expected)

    def test_reviews_wake_trusted_main_without_executing_candidate_code(self):
        root = Path(__file__).resolve().parents[2] / '.github/workflows'
        events = yaml.load((root/'upstream-review-events.yml').read_text(), Loader=yaml.BaseLoader)
        self.assertEqual(events['on']['pull_request_review']['types'], ['submitted','edited','dismissed'])
        self.assertEqual(events['permissions'], {})
        self.assertEqual(list(events['jobs']), ['notify'])
        job = events['jobs']['notify']
        self.assertEqual(len(job['steps']), 1)
        self.assertTrue(job['steps'][0]['run'].startswith('echo '))
        condition = job['if']
        self.assertIn("startsWith(github.event.pull_request.head.ref, 'updates/')", condition)
        self.assertIn("startsWith(github.event.pull_request.head.ref, 'tracked-updates/')", condition)
        self.assertIn('github.event.pull_request.head.repo.full_name == github.repository', condition)
        merge = yaml.load((root/'merge-verified-updates.yml').read_text(), Loader=yaml.BaseLoader)
        self.assertIn(events['name'], merge['on']['workflow_run']['workflows'])
        self.assertEqual(merge['on']['schedule'], [{'cron':'47 * * * *'}])
        self.assertEqual(merge['permissions']['statuses'], 'write')
        steps = merge['jobs']['verify-and-merge']['steps']
        self.assertEqual(steps[0]['with']['ref'], 'main')
        self.assertIn('--refresh-reviews', steps[-2]['run'])
        self.assertNotIn('secrets.', str(steps[-2]))
        self.assertIn('--merge', steps[-1]['run'])


if __name__ == '__main__': unittest.main()
