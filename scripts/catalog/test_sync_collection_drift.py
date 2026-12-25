#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6.0"]
# ///
"""Unit tests for sync_collection_drift.py."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import sync_collection_drift as scd  # noqa: E402


OLD_REF = "a" * 40
NEW_REF = "b" * 40


class SyncCollectionDriftTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.skills = Path(self.tmp.name) / "skills"
        sdir = self.skills / "demo-col"
        sdir.mkdir(parents=True)
        (sdir / "entry.json").write_text(
            json.dumps({
                "id": "demo-col",
                "source": {
                    "kind": "git",
                    "repoUrl": "https://example.com/demo.git",
                    "repoBranch": "main",
                    "ref": OLD_REF,
                },
                "children": [
                    {"id": "kept", "path": "skills/kept", "i18n": {"zh-CN": {"shortDesc": "保留"}, "en-US": {"shortDesc": "Kept"}}},
                    {"id": "moved", "path": "skills/old/moved", "i18n": {"zh-CN": {"shortDesc": "迁移"}, "en-US": {"shortDesc": "Moved"}}},
                    {"id": "gone", "path": "skills/gone", "i18n": {"zh-CN": {"shortDesc": "删除"}, "en-US": {"shortDesc": "Gone"}}},
                ],
            }),
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_find_targets_selects_only_path_change_collections(self) -> None:
        results = [
            {
                "kind": "skill",
                "id": "demo-col",
                "url": "https://example.com/demo.git",
                "ref": OLD_REF,
                "head": NEW_REF,
                "issues": [{"status": "upstream-path-change"}, {"status": "outdated"}],
            },
            {
                "kind": "skill",
                "id": "demo-col",
                "url": "https://example.com/demo.git",
                "ref": OLD_REF,
                "head": NEW_REF,
                "issues": [{"status": "upstream-path-change"}, {"status": "bad-path"}],
            },
            {
                "kind": "skill",
                "id": "demo-col",
                "url": "https://example.com/demo.git",
                "ref": OLD_REF,
                "head": NEW_REF,
                "issues": [{"status": "outdated"}],
            },
        ]
        found = scd.find_collection_drift_targets(results, self.skills)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["id"], "demo-col")
        self.assertEqual(found[0]["head"], NEW_REF)

    def test_compute_child_diff_and_render_pr_body(self) -> None:
        old_children = [
            {"id": "kept", "path": "skills/kept"},
            {"id": "moved", "path": "skills/old/moved"},
            {"id": "gone", "path": "skills/gone"},
        ]
        new_children = [
            {"id": "kept", "path": "skills/kept"},
            {"id": "moved", "path": "skills/new/moved"},
            {"id": "added", "path": "skills/added"},
        ]
        diff = scd.compute_child_diff(old_children, new_children)
        self.assertEqual([x["id"] for x in diff["added"]], ["added"])
        self.assertEqual([x["id"] for x in diff["removed"]], ["gone"])
        self.assertEqual(diff["moved"], [{"id": "moved", "oldPath": "skills/old/moved", "newPath": "skills/new/moved"}])
        self.assertEqual(diff["unchanged"], 1)

        body = scd.render_pr_body({"id": "demo-col", "ref": OLD_REF, "head": NEW_REF}, diff)
        self.assertIn("## 改了什么 / What Changed", body)
        self.assertIn("## 怎么验证 / Verification", body)
        self.assertIn("`moved`", body)
        self.assertIn("`added`", body)
        self.assertIn("`gone`", body)

    def test_apply_collection_sync_preserves_i18n_and_sets_semver_release(self) -> None:
        entry = json.loads((self.skills / "demo-col" / "entry.json").read_text(encoding="utf-8"))
        meta = {
            "provenance": {"content": {"ref": OLD_REF}},
            "spec": {
                "collection": {
                    "childCount": 3,
                    "children": [
                        {
                            "identity": {"kind": "skill", "id": "kept", "parentId": "demo-col"},
                            "path": "skills/kept",
                            "presentation": {
                                "defaultLocale": "en-US",
                                "i18n": {
                                    "en-US": {"name": "kept", "summary": "Kept"},
                                    "zh-CN": {"name": "kept", "summary": "保留"},
                                },
                                "tags": [],
                            },
                            "release": {"state": "unknown"},
                        }
                    ],
                }
            },
        }
        discovered = [
            {"id": "kept", "path": "skills/kept", "version": "1.2.3"},
            {"id": "added", "path": "skills/added"},
        ]
        new_e, new_m = scd.apply_collection_sync(entry, meta, discovered, NEW_REF)
        self.assertEqual(new_e["source"]["ref"], NEW_REF)
        self.assertEqual(new_e["children"][0]["i18n"]["zh-CN"]["shortDesc"], "保留")
        self.assertEqual(new_m["provenance"]["content"]["ref"], NEW_REF)
        self.assertEqual(new_m["spec"]["collection"]["childCount"], 2)
        self.assertEqual(
            new_m["spec"]["collection"]["children"][0]["release"],
            {"state": "known", "version": "1.2.3", "versionScheme": "semver"},
        )
        self.assertEqual(new_m["spec"]["collection"]["children"][1]["release"], {"state": "unknown"})


if __name__ == "__main__":
    unittest.main()
