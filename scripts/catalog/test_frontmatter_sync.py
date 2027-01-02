#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6.0", "jsonschema>=4.23,<5"]
# ///
"""Description/frontmatter-only upstream updates can be synced into a ready proposal."""
from __future__ import annotations

import copy
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from jsonschema import Draft7Validator

from audit_skill_update import AuditBlocked, audit_snapshots, frontmatter_identity
from frontmatter_sync import recover_frontmatter_update, STATIC_REVIEWER


class FrontmatterSyncTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        self.run_git('init', '--quiet')
        self.run_git('config', 'user.name', 'test')
        self.run_git('config', 'user.email', 'test@example.com')
        self.mit = (Path(__file__).resolve().parents[2] / 'LICENSE').read_text()
        self.write('LICENSE', self.mit)
        self.write('skills/sample/LICENSE', self.mit)
        self.write(
            'skills/sample/SKILL.md',
            '---\nname: sample\ndescription: Delegate work to a helper agent.\nversion: 1.0.0\n---\nOld instructions\n',
        )
        self.old = self.commit()
        self.entry = {
            'id': 'collection',
            'latestVersion': '1.0.0',
            'source': {'kind': 'git', 'repoUrl': 'https://github.com/example/sample.git', 'ref': self.old},
            'children': [{
                'id': 'sample',
                'path': 'skills/sample',
                'version': '1.0.0',
                'i18n': {
                    'zh-CN': {'shortDesc': '旧的中文简介：把工作交给辅助 Agent。'},
                    'en-US': {'shortDesc': 'Delegates work to a helper agent for later follow-up.'},
                },
            }],
        }
        self.metadata = {
            'identity': {'kind': 'skill', 'id': 'collection'},
            'provenance': {'content': {'kind': 'git', 'url': self.entry['source']['repoUrl'], 'ref': self.old}},
            'spec': {'collection': {'children': [{
                'identity': {'kind': 'skill', 'id': 'sample', 'parentId': 'collection'},
                'path': 'skills/sample',
                'presentation': {'defaultLocale': 'en-US', 'i18n': {
                    'en-US': {'name': 'sample', 'summary': self.entry['children'][0]['i18n']['en-US']['shortDesc']},
                    'zh-CN': {'name': 'sample', 'summary': self.entry['children'][0]['i18n']['zh-CN']['shortDesc']},
                }, 'tags': []},
                'release': {'state': 'known', 'version': '1.0.0', 'versionScheme': 'semver'},
            }]}},
            'release': {'state': 'unknown'},
            'governance': {
                'availability': 'installable',
                'license': {'state': 'known', 'value': 'MIT', 'evidencePath': 'LICENSE'},
                'compliance': {
                    'licenseEvidencePath': 'LICENSE',
                    'reviewedRef': self.old,
                    'reviewedAt': '2026-10-01',
                    'reviewedBy': 'previous-reviewer',
                    'upstreamEndorsed': False,
                },
            },
        }
        self.review = {
            'schemaVersion': 1,
            'reviewedBy': 'mashagua',
            'reviewedAt': '2026-10-01',
            'notes': 'Prior pin admitted with unchanged listing copy.',
            'allowOutOfScopeRootDependencyCarryForward': True,
        }

    def tearDown(self):
        self.tmp.cleanup()

    def run_git(self, *args):
        return subprocess.run(['git', *args], cwd=self.repo, check=True, capture_output=True, text=True).stdout.strip()

    def write(self, path, data):
        file = self.repo / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(data)

    def commit(self):
        self.run_git('add', '-A')
        self.run_git('commit', '--quiet', '-m', 'fixture')
        return self.run_git('rev-parse', 'HEAD')

    def _blocked(self, new, review=None):
        with self.assertRaises(AuditBlocked) as raised:
            audit_snapshots(
                self.repo, self.entry, self.metadata, {'ref': self.old, 'head': new},
                '2026-12-24T01:02:03Z', special_review=review if review is not None else self.review,
            )
        return raised.exception

    def test_description_only_change_syncs_bilingual_metadata_and_bound_evidence(self):
        new_description = 'Delegate work to a helper agent and record dated notes in a wiki.'
        self.write(
            'skills/sample/SKILL.md',
            f'---\nname: sample\ndescription: {new_description}\nversion: 1.0.0\n---\nOld instructions\n',
        )
        new = self.commit()
        error = self._blocked(new)
        recovered = recover_frontmatter_update(
            self.repo, self.entry, self.metadata, {'ref': self.old, 'head': new},
            self.review, error, observed_at='2026-12-24T01:02:03Z',
        )
        self.assertIsNotNone(recovered)
        entry, metadata, audit, review, files = recovered
        self.assertEqual(entry['source']['ref'], new)
        self.assertEqual(metadata['governance']['compliance']['reviewedRef'], new)
        self.assertEqual(audit['source']['previousRef'], self.old)
        self.assertEqual(audit['source']['ref'], new)
        self.assertEqual(review['reviewedBy'], STATIC_REVIEWER)
        self.assertNotEqual(review['reviewedBy'], 'mashagua')
        accepted = review['acceptedDescriptionAndLocales']
        self.assertEqual(accepted['fromRef'], self.old)
        self.assertEqual(accepted['toRef'], new)
        self.assertEqual(accepted['files'][0]['path'], 'skills/sample')
        self.assertEqual(accepted['files'][0]['oldDescription'], 'Delegate work to a helper agent.')
        self.assertEqual(accepted['files'][0]['newDescription'], new_description)
        zh = entry['children'][0]['i18n']['zh-CN']['shortDesc']
        en = entry['children'][0]['i18n']['en-US']['shortDesc']
        self.assertNotEqual(zh, self.entry['children'][0]['i18n']['zh-CN']['shortDesc'])
        self.assertNotEqual(en, self.entry['children'][0]['i18n']['en-US']['shortDesc'])
        self.assertRegex(zh, r'[\u3400-\u9fff]')
        self.assertEqual(metadata['spec']['collection']['children'][0]['presentation']['i18n']['zh-CN']['summary'], zh)
        self.assertEqual(metadata['spec']['collection']['children'][0]['presentation']['i18n']['en-US']['summary'], en)
        self.assertEqual(
            review['acceptedFrontmatterSha256']['skills/sample'],
            frontmatter_identity({'name': 'sample', 'description': new_description, 'version': '1.0.0'}),
        )
        self.assertIn('skills/collection/special-review.v1.json', files)
        self.assertEqual(json.loads(files['skills/collection/special-review.v1.json']), review)
        schema = json.loads((Path(__file__).resolve().parents[2] / 'schemas' / 'special-review.v1.schema.json').read_text())
        Draft7Validator(schema).validate(review)
        # Carry-forward notice evidence is preserved; this is not a new human review.
        self.assertTrue(review['allowOutOfScopeRootDependencyCarryForward'])
        replay_entry, replay_meta = copy.deepcopy(self.entry), copy.deepcopy(self.metadata)
        replay_entry['children'][0]['i18n'] = copy.deepcopy(entry['children'][0]['i18n'])
        replay_meta['spec']['collection']['children'][0]['presentation']['i18n'] = copy.deepcopy(
            metadata['spec']['collection']['children'][0]['presentation']['i18n']
        )
        audit_snapshots(
            self.repo, replay_entry, replay_meta, {'ref': self.old, 'head': new},
            '2026-12-24T01:02:03Z', special_review=review,
        )

    def test_description_change_plus_physical_skill_outside_collection_is_not_recovered(self):
        self.write(
            'skills/sample/SKILL.md',
            '---\nname: sample\ndescription: Delegate work to a helper agent and record dated notes.\nversion: 1.0.0\n---\nOld instructions\n',
        )
        self.write(
            'internal/app/context_skill/service-window/SKILL.md',
            '---\nname: service-window\ndescription: Internal helper outside the declared collection.\n---\nInternal only\n',
        )
        new = self.commit()
        error = self._blocked(new)
        recovered = recover_frontmatter_update(
            self.repo, self.entry, self.metadata, {'ref': self.old, 'head': new},
            self.review, error, observed_at='2026-12-24T01:02:03Z',
        )
        self.assertIsNone(recovered)

    def test_description_change_plus_license_blocker_is_not_recovered(self):
        self.write(
            'skills/sample/SKILL.md',
            '---\nname: sample\ndescription: Delegate work to a helper agent and record dated notes.\nversion: 1.0.0\n---\nOld instructions\n',
        )
        self.write('LICENSE', 'different terms\n')
        new = self.commit()
        error = self._blocked(new)
        recovered = recover_frontmatter_update(
            self.repo, self.entry, self.metadata, {'ref': self.old, 'head': new},
            self.review, error, observed_at='2026-12-24T01:02:03Z',
        )
        self.assertIsNone(recovered)

    def test_unrelated_license_blocker_is_not_recovered(self):
        self.write('LICENSE', 'different terms\n')
        new = self.commit()
        error = self._blocked(new)
        recovered = recover_frontmatter_update(
            self.repo, self.entry, self.metadata, {'ref': self.old, 'head': new},
            self.review, error, observed_at='2026-12-24T01:02:03Z',
        )
        self.assertIsNone(recovered)
        self.assertIn('许可', str(error))

    def test_stale_description_review_is_rebound_when_that_is_the_only_blocker(self):
        new_description = 'Delegate work to a helper agent and record dated notes in a wiki.'
        self.write(
            'skills/sample/SKILL.md',
            f'---\nname: sample\ndescription: {new_description}\nversion: 1.0.0\n---\nOld instructions\n',
        )
        new = self.commit()
        stale = copy.deepcopy(self.review)
        stale['acceptedFrontmatterSha256'] = {
            'skills/sample': frontmatter_identity({
                'name': 'sample', 'description': new_description, 'version': '1.0.0',
            }),
        }
        stale['acceptedDescriptionAndLocales'] = {
            'fromRef': 'a' * 40,
            'toRef': 'b' * 40,
            'files': [{
                'path': 'skills/sample',
                'oldDescription': 'old',
                'newDescription': 'new',
                'newFrontmatterSha256': 'c' * 64,
                'locales': {
                    'en-US': {'shortDesc': 'stale english listing text here', 'sha256': 'd' * 64, 'previousShortDesc': 'prev'},
                    'zh-CN': {'shortDesc': '过期中文简介文案', 'sha256': 'e' * 64, 'previousShortDesc': '旧'},
                },
            }],
        }
        error = self._blocked(new, review=stale)
        self.assertIn('未绑定当前固定快照', str(error))
        recovered = recover_frontmatter_update(
            self.repo, self.entry, self.metadata, {'ref': self.old, 'head': new},
            stale, error, observed_at='2026-12-24T01:02:03Z',
        )
        self.assertIsNotNone(recovered)
        _, _, _, review, _ = recovered
        self.assertEqual(review['acceptedDescriptionAndLocales']['fromRef'], self.old)
        self.assertEqual(review['acceptedDescriptionAndLocales']['toRef'], new)

    def test_single_skill_frontmatter_change_ignores_unrelated_monorepo_skill_addition(self):
        single_entry = {
            'id': 'sample',
            'latestVersion': '1.0.0',
            'source': {
                'kind': 'git',
                'repoUrl': 'https://github.com/example/sample.git',
                'path': 'skills/sample',
                'ref': self.old,
            },
            'i18n': {
                'zh-CN': {'shortDesc': '旧的中文简介：把工作交给辅助 Agent。'},
                'en-US': {'shortDesc': 'Delegates work to a helper agent for later follow-up.'},
            },
        }
        single_meta = {
            'identity': {'kind': 'skill', 'id': 'sample'},
            'provenance': {
                'content': {
                    'kind': 'git',
                    'url': single_entry['source']['repoUrl'],
                    'path': 'skills/sample',
                    'ref': self.old,
                },
            },
            'presentation': {
                'defaultLocale': 'en-US',
                'i18n': {
                    'en-US': {'name': 'sample', 'summary': single_entry['i18n']['en-US']['shortDesc']},
                    'zh-CN': {'name': 'sample', 'summary': single_entry['i18n']['zh-CN']['shortDesc']},
                },
            },
            'release': {'state': 'known', 'version': '1.0.0', 'versionScheme': 'semver'},
            'governance': copy.deepcopy(self.metadata['governance']),
        }
        self.write(
            'skills/sample/SKILL.md',
            '---\nname: sample\ndescription: Delegate work to a helper agent.\nversion: 1.0.0\nupstream_commit: 4ab262f89183eb571e04ed7e46df9a743639fe8c\n---\nOld instructions\n',
        )
        # Unrelated sibling skill added elsewhere in the monorepo must not block single-path recovery.
        self.write(
            'skills/unrelated-sibling/SKILL.md',
            '---\nname: unrelated-sibling\ndescription: Another skill in the same monorepo.\n---\nBody\n',
        )
        new = self.commit()
        with self.assertRaises(AuditBlocked) as raised:
            audit_snapshots(
                self.repo, single_entry, single_meta, {'ref': self.old, 'head': new},
                '2026-12-24T01:02:03Z', special_review=self.review,
            )
        recovered = recover_frontmatter_update(
            self.repo, single_entry, single_meta, {'ref': self.old, 'head': new},
            self.review, raised.exception, observed_at='2026-12-24T01:02:03Z',
        )
        self.assertIsNotNone(recovered)
        updated_entry, updated_meta, audit_rec, review_rec, _ = recovered
        self.assertEqual(updated_entry['source']['ref'], new)
        self.assertEqual(updated_meta['governance']['compliance']['reviewedRef'], new)
        self.assertEqual(audit_rec['source']['paths'], ['skills/sample'])
        self.assertIn('skills/sample', review_rec['acceptedFrontmatterSha256'])


if __name__ == '__main__':
    unittest.main()
