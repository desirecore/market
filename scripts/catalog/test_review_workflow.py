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

    def test_actual_workflow_matchers_agree_on_structured_review_api_fixtures(self):
        root = Path(__file__).resolve().parents[2] / '.github/workflows'
        request = yaml.load((root/'auto-request-copilot-review.yml').read_text(), Loader=yaml.BaseLoader)
        wait = yaml.load((root/'wait-for-copilot-review.yml').read_text(), Loader=yaml.BaseLoader)
        request_filter = request['jobs']['request']['steps'][0]['env']['COPILOT_APPROVAL_FILTER']
        wait_filter = wait['jobs']['wait-for-copilot-review']['steps'][0]['env']['COPILOT_APPROVAL_FILTER']
        self.assertEqual(request_filter, wait_filter)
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
                result = subprocess.run(['jq','-e','--arg','sha',head,wait_filter],
                                        input=json.dumps(pages), capture_output=True, text=True)
                self.assertEqual(result.returncode == 0, expected)
        condition = wait['jobs']['wait-for-copilot-review']['if']
        self.assertIn("startsWith(github.event.pull_request.head.ref, 'updates/')", condition)
        self.assertIn("startsWith(github.event.pull_request.head.ref, 'tracked-updates/')", condition)
        self.assertIn('github.event.pull_request.head.repo.full_name == github.repository', condition)
        script = wait['jobs']['wait-for-copilot-review']['steps'][0]['run']
        self.assertTrue(script.rstrip().endswith('exit 1'))
        self.assertNotIn('treating as pass', script)


if __name__ == '__main__': unittest.main()
