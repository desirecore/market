#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6.0"]
# ///
"""Unit tests for sync_collection_drift.py."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent))
import sync_collection_drift as scd  # noqa: E402
import propose_upstream_updates as proposer  # noqa: E402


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
                    "repoUrl": "https://github.com/example/demo.git",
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

        self.folder = sdir
        self.root = self.skills.parent
        self.entry = json.loads((sdir / "entry.json").read_text())
        self.meta = {
            "identity": {"kind": "skill", "id": "demo-col"},
            "provenance": {"content": {"kind": "git", "url": self.entry["source"]["repoUrl"], "ref": OLD_REF}},
            "governance": {"availability": "installable", "compliance": {"reviewedRef": OLD_REF}},
            "spec": {"collection": {"childCount": 3, "children": []}},
        }
        (sdir / scd.SIDECAR).write_text(json.dumps(self.meta))
        (sdir / scd.OVERRIDES).write_text(json.dumps({
            child["id"]: {"i18n": child["i18n"]} for child in self.entry["children"]
        }))
        self.result = dict(kind="skill", id="demo-col", url=self.entry["source"]["repoUrl"],
                           ref=OLD_REF, head=NEW_REF, issues=[{"status": scd.PATH_CHANGE}, {"status": "outdated"}])

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_scope_requires_path_change_and_exact_installable_reviewed_snapshot(self):
        self.assertTrue(scd.read_collection(self.folder, self.result))
        for status in ("held", "bad-path", "unreachable", "stale-hold", "gone", "unknown"):
            self.assertFalse(scd.is_drift(dict(self.result, issues=self.result["issues"] + [{"status": status}])))
        for invalid in (dict(id="../demo"), dict(head="main"), dict(head=OLD_REF), dict(kind="team"),
                        dict(issues=[{"status": "outdated"}, {"status": "new-skill"}])):
            self.assertFalse(scd.is_drift(dict(self.result, **invalid)))
        for stale in (dict(url="https://example.com/other"), dict(ref="c"*40)):
            with self.assertRaises(ValueError):
                scd.read_collection(self.folder, dict(self.result, **stale))
        self.meta["provenance"]["content"]["ref"] = NEW_REF
        (self.folder / scd.SIDECAR).write_text(json.dumps(self.meta))
        with self.assertRaises(ValueError):
            scd.read_collection(self.folder, self.result)
        (self.folder / "upstream-health-hold.json").touch()
        self.assertIsNone(scd.read_collection(self.folder, self.result))

    def test_fetch_requires_checked_branch_without_credentials_or_checkout(self):
        source = dict(self.entry["source"], repoBranch="master")
        with patch.object(subprocess, "run") as call:
            call.return_value.stdout = NEW_REF
            scd.fetch_snapshot(self.root, source, NEW_REF)
            commands = [c.args[0] for c in call.call_args_list]
            self.assertIn("refs/heads/master", commands[1])
            self.assertNotIn("checkout", sum(commands, []))
            for c in call.call_args_list:
                for var in ("GH_TOKEN", "GITHUB_TOKEN", "GIT_CONFIG_COUNT"):
                    self.assertNotIn(var, c.kwargs["env"])
            call.return_value.stdout = OLD_REF
            with self.assertRaises(ValueError):
                scd.fetch_snapshot(self.root, source, NEW_REF)
            with self.assertRaises(ValueError):
                scd.fetch_snapshot(self.root, dict(source, repoUrl="file:///example"), NEW_REF)

    def test_untrusted_names_paths_and_prose(self):
        for path in ("../added", "skills/abc|def/added", "skills/abc\n/added", ".git/added", "skills/other"):
            with self.assertRaises(ValueError):
                scd.apply_collection_sync(self.entry, self.meta, [{"id": "added", "path": path}], NEW_REF)
        child = {"id": "added", "path": "skills/added", "i18n": {"en-US": {"shortDesc": "Unreviewed text"}}}
        with self.assertRaises(ValueError):
            scd.apply_collection_sync(self.entry, self.meta, [dict(child, name="Unreviewed text")], NEW_REF)
        candidate = scd.apply_collection_sync(self.entry, self.meta, [child], NEW_REF)
        self.assertNotIn("Unreviewed text", str(candidate))

    def test_validation_allows_only_this_candidates_expected_review_failures(self):
        issue = dict(path=f"skills/demo-col/{scd.SIDECAR}", rule=scd.OLD_REF_ERROR[0],
                     message=scd.OLD_REF_ERROR[1], severity="error")
        def report(issues):
            return subprocess.CompletedProcess([], 1, stdout=json.dumps({"issues": issues}))
        with patch.object(subprocess, "run", return_value=report([issue])) as call:
            scd.validate_draft(self.root, "demo-col")
            self.assertEqual(call.call_count, 3)
            self.assertIn("--check", call.call_args.args[0])
            for errors in ([], [dict(issue, path="other")], [issue, dict(issue, message="other")]):
                call.return_value = report(errors)
                with self.assertRaises(ValueError):
                    scd.validate_draft(self.root, "demo-col")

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

    def exercise(self, *extra, open_heads=(), fail=False, branch_exists=False):
        # Drive the workflow entry point with real Git tree discovery and the
        # repository generator. All GitHub, remote and publication calls are mocked.
        repo = self.root / "upstream"
        repo.mkdir(exist_ok=True)

        def git(*args, data=""):
            return subprocess.run(["git", *args], input=data, text=True, cwd=repo,
                                  capture_output=True, check=True).stdout.strip()
        git("init", "--quiet")
        records = []
        for cid in ("kept", "moved", "added"):
            text = f"---\nname: {cid}\nversion: 2.0\ndescription: Unreviewed text\n---\n"
            blob = git("hash-object", "-w", "--stdin", data=text)
            tree = git("mktree", data=f"100644 blob {blob}\tSKILL.md\n")
            records.append(f"040000 tree {tree}\t{cid}\n")
        head = git("mktree", data="".join(records))
        report = self.root / "results"
        report.write_text(json.dumps([dict(self.result, head=head)]))
        coverage = self.root / "coverage"
        calls = []

        def fetch(dest, source, ref):
            self.assertEqual(source, self.entry["source"])
            self.assertEqual(ref, head)
            shutil.copytree(repo, dest, dirs_exist_ok=True)

        def run(*args, cwd=None):
            calls.append(args)
            if args[:3] == ("gh", "pr", "list"):
                return json.dumps([{"headRefName": h} for h in open_heads])
            if args[:2] == ("git", "ls-remote"):
                if args[-1] == "refs/heads/main" or branch_exists:
                    return OLD_REF + "\t" + args[-1]
                raise subprocess.CalledProcessError(2, args)
            if args[:2] == ("git", "rev-parse"):
                return OLD_REF
            if args[:3] == ("git", "worktree", "add"):
                self.assertEqual(args[3], "--detach")
                checkout = Path(args[4])
                shutil.copytree(self.skills, checkout / "skills")
                (checkout / "scripts").mkdir()
                shutil.copy(proposer_file, checkout / "scripts")
            if args[:3] == ("gh", "pr", "create"):
                self.assertIn("--draft", args)
                target = cwd / "skills/demo-col"
                self.assertEqual(set(json.loads((target / scd.OVERRIDES).read_text())), {"kept", "moved", "added"})
                self.assertNotIn("Unreviewed text", (target / "entry.json").read_text())
                sidecar = json.loads((target / scd.SIDECAR).read_text())
                self.assertEqual(sidecar["governance"], self.meta["governance"])
                self.assertEqual(sidecar["provenance"]["content"]["ref"], head)
                self.assertEqual(sidecar["spec"]["collection"]["childCount"], 3)
                self.assertIn("reviewedRef", Path(args[-1]).read_text())
            return ""

        proposer_file = proposer.ROOT / "scripts/gen-collection-children.py"
        argv = ["propose", str(report), "--sync-collections", "--coverage-file", str(coverage), *extra]
        with (patch.object(proposer, "ROOT", self.root), patch.object(proposer, "run", side_effect=run),
              patch.object(proposer, "check_identity") as identity, patch.object(sys, "argv", argv),
              patch.dict(os.environ, {"GITHUB_REF": "refs/heads/main", "GITHUB_REPOSITORY": "desirecore/market"}),
              patch.object(scd, "fetch_snapshot", side_effect=fetch),
              patch.object(scd, "validate_draft", side_effect=ValueError("other errors") if fail else None)):
            if fail or branch_exists:
                with self.assertRaises(SystemExit) as exc:
                    proposer.main()
                self.assertEqual(exc.exception.code, 1)
            else:
                proposer.main()
            self.assertEqual(identity.call_count, int("--publish" in extra))
        self.assertEqual(json.loads((self.folder / "entry.json").read_text()), self.entry)
        return calls, json.loads(coverage.read_text())[0]

    def test_publish_opens_only_a_blocked_draft_using_create_only_lease(self):
        calls, row = self.exercise("--publish", "--ids", "demo-col")
        self.assertEqual(row["status"], "manual-review-required")
        self.assertEqual(len([c for c in calls if c[:3] == ("gh", "pr", "create")]), 1)
        push = next(c for c in calls if c[:2] == ("git", "push"))
        self.assertTrue(push[2].startswith("--force-with-lease=refs/heads/collection-sync/demo-col-"))
        self.assertTrue(push[2].endswith(":"))

    def test_dry_run_filters_duplicates_and_failures(self):
        calls, row = self.exercise()
        self.assertIn("只读预演", row["reason"])
        self.assertFalse(any(c[0] == "gh" or c[:2] == ("git", "push") for c in calls))
        for options in (("--only-ready",), ("--ids", "another")):
            calls, _ = self.exercise("--publish", *options)
            self.assertFalse(any(c[:3] == ("git", "worktree", "add") for c in calls))
        for branch in ("updates/demo-col-123456789012", "collection-sync/demo-col-123456789012"):
            calls, row = self.exercise("--publish", open_heads=[branch])
            self.assertEqual(row["status"], "already-open")
        for error in ({"fail": True}, {"branch_exists": True}):
            calls, row = self.exercise("--publish", **error)
            self.assertEqual(row["status"], "publish-failed")
            self.assertFalse(any(c[:2] == ("git", "push") for c in calls))

    def test_shares_the_existing_draft_budget_and_skips_unresolved_failures(self):
        # An ordinary blocked update uses the only draft slot before collection sync.
        ordinary = "sample"
        folder = self.skills / ordinary
        folder.mkdir()
        entry = dict(self.entry, id=ordinary)
        del entry["children"]
        (folder / "entry.json").write_text(json.dumps(entry))
        (folder / scd.SIDECAR).write_text(json.dumps(self.meta))
        results = self.root / "results"
        results.write_text(json.dumps([self.result, dict(self.result, id=ordinary, issues=[{"status": "outdated"}])]))
        argv = ["propose", str(results), "--sync-collections", "--draft-limit", "1"]
        with (patch.object(proposer, "ROOT", self.root), patch.object(sys, "argv", argv),
              patch.object(proposer, "prepare_proposal", return_value=((entry, self.meta), None, "blocked")),
              patch.object(proposer, "run") as run):
            proposer.main()
            run.assert_not_called()
        with (patch.object(proposer, "ROOT", self.root), patch.object(sys, "argv", argv + ["--publish"]),
              patch.object(proposer, "check_identity"), patch.object(proposer, "run", return_value="[]"),
              patch.object(proposer, "remote_branch_tip", return_value=OLD_REF),
              patch.object(proposer, "prepare_proposal", return_value=((entry, self.meta), None, "blocked")),
              patch.object(proposer, "propose_collection_drafts") as drafts, self.assertRaises(SystemExit)):
            proposer.main()
        drafts.assert_not_called()


if __name__ == "__main__":
    unittest.main()
