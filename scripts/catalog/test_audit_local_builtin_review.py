#!/usr/bin/env python3
"""Synthetic local Git tests. No external repository or Skill execution."""
from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from repair_builtin_reviews import build_repair, prepare
from audit_local_builtin_review import AuditError, CANONICAL_URL, SIDECAR, audit, main


class LocalReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="local-builtin-review-")
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        self.env = {
            "PATH": os.environ.get("PATH", os.defpath), "HOME": str(self.repo),
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_ALLOW_PROTOCOL": "", "GIT_NO_LAZY_FETCH": "1",
            "GIT_TERMINAL_PROMPT": "0",
        }
        self.git("init", "--quiet", "--template=", "--object-format=sha1")
        self.put("skills/demo/SKILL.md", "---\nname: demo\nversion: 1.0.0\n---\nBody.\n")
        self.put("skills/demo/scripts/one.py", "raise RuntimeError('fixture must not run')\n")
        self.put("skills/demo/LICENSE", "Synthetic license evidence; no rights assertion.\n")
        self.put("skills/demo/NOTICE.md", "Synthetic notice.\n")
        self.review = self.commit("original payload")
        self.sidecar(self.review)
        self.base = self.commit("bind actual local review")

    def git(self, *args: str) -> str:
        result = subprocess.run(
            ["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
             "-c", "commit.gpgsign=false", "-c", f"core.hooksPath={os.devnull}",
             "-c", "core.filemode=true", *args],
            cwd=self.repo, env=self.env, check=True, capture_output=True, timeout=20,
        )
        return result.stdout.decode("utf-8").strip()

    def put(self, path: str, data: str):
        file = self.repo / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(data, encoding="utf-8")

    def commit(self, message: str) -> str:
        self.git("add", "-A", "--", ".")
        self.git("commit", "--quiet", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def sidecar(self, ref: str, skill="demo", *,
                url=CANONICAL_URL, path=None, reviewed_ref=None, mutate=None):
        data = {
            "identity": {"kind": "skill", "id": skill},
            "provenance": {"content": {"kind": "git", "url": url,
                                       "ref": ref, "path": path or f"skills/{skill}"}},
            "governance": {"availability": "installable", "license": {"state": "known",
                           "value": "Synthetic", "evidencePath": "LICENSE"},
                           "redistribution": "verify-package-terms",
                           "compliance": {"reviewedRef": reviewed_ref or ref,
                                          "reviewedAt": "2026-12-26", "reviewedBy": "fixture",
                                          "licenseEvidencePath": "LICENSE"}},
            "timestamps": {"reviewedAt": {"state": "known", "value": "2026-12-26", "precision": "day"}},
            "presentation": {"name": "fixture"},
        }
        if mutate:
            mutate(data)
        self.put(f"skills/{skill}/{SIDECAR}", json.dumps(data) + "\n")

    def row(self, candidate: str, base=None, skill="demo") -> dict:
        result = audit(self.repo, base or self.base, candidate)
        self.assertEqual(result["scope"], "committed-tree-only")
        return next(row for row in result["entries"] if row["skillId"] == skill)

    def test_old_reachable_review_and_sidecar_presentation_only_are_valid(self):
        self.sidecar(self.review, mutate=lambda data: data["presentation"].update(name="new display"))
        self.put("docs/new.md", "unrelated repository path\n")
        candidate = self.commit("metadata only")
        self.assertNotEqual(self.review, candidate)
        row = self.row(candidate)
        self.assertEqual(row["classification"], "verified")
        self.assertFalse(row["newReviewRequired"])
        self.assertEqual(row["candidate"]["differences"], [])

    def test_same_version_script_change_is_new_drift(self):
        self.put("skills/demo/scripts/one.py", "raise RuntimeError('modified fixture')\n")
        candidate = self.commit("same version changed script")
        row = self.row(candidate)
        self.assertEqual(row["classification"], "new-or-changed-drift")
        self.assertTrue(row["newReviewRequired"])
        self.assertEqual([c["path"] for c in row["candidate"]["differences"]], ["scripts/one.py"])
        self.assertNotEqual(row["candidate"]["differences"][0]["reviewed"]["oid"],
                            row["candidate"]["differences"][0]["current"]["oid"])

    def test_add_and_remove_payload_paths(self):
        (self.repo / "skills/demo/scripts/one.py").unlink()
        self.put("skills/demo/scripts/two.py", "raise RuntimeError('fixture')\n")
        row = self.row(self.commit("replace payload file"))
        changes = row["candidate"]["differences"]
        self.assertEqual([x["path"] for x in changes], ["scripts/one.py", "scripts/two.py"])
        self.assertIsNone(changes[0]["current"])
        self.assertIsNone(changes[1]["reviewed"])
        self.assertTrue(row["newReviewRequired"])

    def test_mode_only_change_is_detected(self):
        file = self.repo / "skills/demo/scripts/one.py"
        file.chmod(0o755)
        row = self.row(self.commit("mode drift"))
        change = row["candidate"]["differences"][0]
        self.assertEqual(change["reviewed"]["oid"], change["current"]["oid"])
        self.assertEqual(change["reviewed"]["mode"], "100644")
        self.assertEqual(change["current"]["mode"], "100755")
        self.assertTrue(row["newReviewRequired"])

    def test_license_and_notice_are_not_excluded(self):
        self.put("skills/demo/LICENSE", "Different fixture evidence, not rights.\n")
        self.put("skills/demo/NOTICE.md", "Changed fixture notice.\n")
        row = self.row(self.commit("license and notice change"))
        self.assertEqual([x["path"] for x in row["candidate"]["differences"]],
                         ["LICENSE", "NOTICE.md"])
        self.assertTrue(row["newReviewRequired"])

    def test_nested_sidecar_name_is_not_excluded(self):
        self.put(f"skills/demo/scripts/{SIDECAR}", '{"synthetic": true}\n')
        row = self.row(self.commit("nested payload with sidecar filename"))
        self.assertEqual(row["candidate"]["differences"][0]["path"], f"scripts/{SIDECAR}")
        self.assertTrue(row["newReviewRequired"])

    def test_symlink_and_gitlink_are_not_regular_payload(self):
        (self.repo / "skills/demo/alias").symlink_to("scripts/one.py")
        self.git("add", "-A", "--", ".")
        self.git("update-index", "--add", "--cacheinfo", f"160000,{self.review},skills/demo/module")
        self.git("commit", "--quiet", "-m", "nonregular fixture")
        row = self.row(self.git("rev-parse", "HEAD"))
        self.assertEqual(row["candidate"]["state"], "unverifiable")
        self.assertEqual(row["candidate"]["nonregularPaths"], ["alias", "module"])
        self.assertTrue(row["newReviewRequired"])

    def test_external_pointer_and_local_tracked_upstream_are_not_local_commit_claims(self):
        # If these fake external OIDs were looked up locally, the audit would fail.
        self.put("skills/remote/entry.json", '{}\n')
        self.sidecar("1" * 40, skill="remote", url="https://github.com/example/remote.git")
        self.put("skills/tracked/SKILL.md", "synthetic external-source adaptation\n")
        self.sidecar("2" * 40, skill="tracked", url="https://github.com/example/tracked.git")
        candidate = self.commit("external sources")
        report = audit(self.repo, self.base, candidate)
        rows = {r["skillId"]: r for r in report["entries"]}
        self.assertEqual(rows["remote"]["classification"], "not-applicable")
        self.assertEqual(rows["tracked"]["classification"], "not-applicable")
        self.assertEqual(report["newReviewRequiredCount"], 0)

    def test_wrong_source_path_and_noncanonical_market_url_are_rejected(self):
        self.sidecar(self.review, path="skills/other")
        wrong_path = self.commit("wrong source scope")
        self.assertEqual(self.row(wrong_path)["candidate"]["state"], "unverifiable")
        self.sidecar(self.review, url="https://github.com/desirecore/market")
        wrong_url = self.commit("noncanonical same repo URL")
        self.assertTrue(self.row(wrong_url, wrong_path)["newReviewRequired"])
        self.assertEqual(self.row(wrong_url)["candidate"]["state"], "unverifiable")

    def test_bad_ref_short_missing_blob_and_off_branch_rejected(self):
        # Blob object exists, but must never become a review commit.
        blob = self.git("rev-parse", f"{self.review}:skills/demo/SKILL.md")
        self.git("checkout", "--quiet", "--detach", self.review)
        self.put("skills/demo/scripts/unrelated.py", "not the official candidate\n")
        off_branch = self.commit("off branch review")
        self.git("checkout", "--quiet", "--detach", self.base)
        for wrong in (self.review[:12], "3" * 40, blob, off_branch):
            with self.subTest(ref=wrong):
                self.sidecar(wrong)
                candidate = self.commit("bad review ref")
                row = self.row(candidate)
                self.assertEqual(row["candidate"]["state"], "unverifiable")
                self.assertTrue(row["newReviewRequired"])

    def test_mismatched_ref_and_date_are_unverifiable(self):
        self.sidecar(self.review, reviewed_ref=self.base)
        ref_bad = self.commit("mismatched review and provenance")
        self.assertEqual(self.row(ref_bad)["candidate"]["state"], "unverifiable")
        self.sidecar(self.review, mutate=lambda d: d["timestamps"]["reviewedAt"].update(value="2026-12-25"))
        date_bad = self.commit("review date mismatch")
        self.assertEqual(self.row(date_bad)["candidate"]["state"], "unverifiable")

    def test_baseline_drift_is_reported_and_same_path_new_bytes_are_not_exempt(self):
        self.put("skills/demo/scripts/one.py", "fixture drift A\n")
        drift_base = self.commit("preexisting drift")
        self.sidecar(self.review, mutate=lambda d: d["presentation"].update(name="new label"))
        metadata_only = self.commit("no runtime change")
        row = self.row(metadata_only, drift_base)
        self.assertEqual(row["classification"], "preexisting-drift")
        self.assertFalse(row["newReviewRequired"])
        self.assertEqual(row["candidate"]["state"], "drift")
        # Same filename changed again: do not classify only by its name.
        self.put("skills/demo/scripts/one.py", "fixture drift B\n")
        drift_next = self.commit("genuinely new drift")
        row = self.row(drift_next, metadata_only)
        self.assertEqual(row["classification"], "new-or-changed-drift")
        self.assertTrue(row["newReviewRequired"])

    def test_real_new_payload_review_resolves_drift_without_requiring_review_equals_head(self):
        self.put("skills/demo/scripts/one.py", "synthetic fixed source\n")
        actual_reviewed = self.commit("review snapshot")
        self.sidecar(actual_reviewed)
        candidate = self.commit("metadata binds already committed payload")
        self.assertNotEqual(actual_reviewed, candidate)
        row = self.row(candidate, actual_reviewed)
        self.assertEqual(row["classification"], "resolved-drift")
        self.assertFalse(row["newReviewRequired"])

    def test_removed_review_claim_cannot_erase_a_local_failure(self):
        self.put("skills/demo/scripts/one.py", "fixture drift\n")
        drift_base = self.commit("preexisting local drift")
        self.sidecar("4" * 40, url="https://github.com/example/external.git")
        candidate = self.commit("scope changed")
        row = self.row(candidate, drift_base)
        self.assertEqual(row["classification"], "local-review-scope-changed")
        self.assertTrue(row["newReviewRequired"])

    def test_missing_sidecar_after_claim_is_reported(self):
        (self.repo / f"skills/demo/{SIDECAR}").unlink()
        row = self.row(self.commit("remove sidecar"))
        self.assertEqual(row["classification"], "local-review-scope-changed")
        self.assertTrue(row["newReviewRequired"])

    def test_entire_removed_skill_is_reported_without_installable_payload(self):
        self.git("rm", "-r", "--quiet", "--", "skills/demo")
        candidate = self.commit("remove entire skill")
        row = self.row(candidate)
        self.assertEqual(row["classification"], "removed")
        self.assertFalse(row["newReviewRequired"])

    def test_malformed_or_symlink_sidecar_not_silently_ignored(self):
        self.put(f"skills/demo/{SIDECAR}", '{"identity":{},"identity":{}}\n')
        malformed = self.commit("ambiguous sidecar")
        row = self.row(malformed)
        self.assertEqual(row["candidate"]["state"], "unverifiable")
        self.assertTrue(row["newReviewRequired"])
        f = self.repo / f"skills/demo/{SIDECAR}"
        f.unlink()
        f.symlink_to("LICENSE")
        candidate = self.commit("symlink sidecar")
        self.assertEqual(self.row(candidate)["candidate"]["state"], "unverifiable")

    def test_commit_scope_is_not_silently_replaced_with_worktree(self):
        candidate = self.commit("committed fixture")
        self.put("skills/demo/scripts/one.py", "uncommitted fixture\n")
        before = self.git("status", "--porcelain")
        row = self.row(candidate)
        after = self.git("status", "--porcelain")
        self.assertEqual(row["classification"], "verified")
        self.assertEqual(before, after)
        self.assertTrue(before)

    def test_annotated_tag_object_and_named_tag_are_not_review_commit(self):
        self.git("tag", "-a", "fixture-approval", "-m", "tag is not commit identity", self.review)
        tag_oid = self.git("rev-parse", "fixture-approval")
        self.assertEqual(self.git("cat-file", "-t", tag_oid), "tag")
        for ref in ("fixture-approval", tag_oid):
            with self.subTest(ref=ref):
                self.sidecar(ref)
                row = self.row(self.commit("reject tag ref"))
                self.assertEqual(row["candidate"]["state"], "unverifiable")
                self.assertTrue(row["newReviewRequired"])

    def test_real_shallow_fixture_does_not_fetch_missing_review_commit(self):
        # Only local synthetic fixture input; the auditor itself must not use
        # the clone's origin to fetch the missing historical review object.
        with tempfile.TemporaryDirectory(prefix="local-shallow-fixture-") as temporary:
            clone = Path(temporary) / "clone"
            completed = subprocess.run(
                ["git", "-c", "protocol.file.allow=always", "clone", "--quiet",
                 "--depth=1", "--no-tags", "--no-local", self.repo.as_uri(), str(clone)],
                env={**self.env, "GIT_ALLOW_PROTOCOL": "file"}, capture_output=True,
                check=True, timeout=20,
            )
            self.assertEqual(completed.returncode, 0)
            def missing_review():
                return subprocess.run(["git", "cat-file", "-t", self.review], cwd=clone,
                                      env=self.env, capture_output=True, timeout=20).returncode != 0
            self.assertTrue(missing_review())
            with self.assertRaises(AuditError):
                audit(clone, self.base, self.base)
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(["--repo", str(clone), "--base", self.base,
                                       "--candidate", self.base]), 2)
            self.assertTrue(missing_review())

    def test_base_and_candidate_require_full_reachable_commit_objects(self):
        with self.assertRaises(AuditError):
            audit(self.repo, "HEAD", self.base)
        with self.assertRaises(AuditError):
            audit(self.repo, self.base, "5" * 40)
        self.git("checkout", "--quiet", "--detach", self.review)
        self.put("unrelated.txt", "separate branch\n")
        off_branch = self.commit("off branch candidate")
        with self.assertRaises(AuditError):
            audit(self.repo, self.base, off_branch)

    def test_bootstrap_new_members_without_local_review_reported_separately(self):
        self.put("skills/new-external/SKILL.md", "external fixture\n")
        self.sidecar("7" * 40, skill="new-external", url="https://github.com/example/external.git")
        self.put("builtin-skills.json", json.dumps({"skills": ["demo", "new-external", "missing"]}))
        candidate = self.commit("new bootstrap membership")
        report = audit(self.repo, self.base, candidate)
        self.assertEqual(report["bootstrapAdditionsWithoutVerifiedLocalReview"], [
            {"skillId": "missing", "state": "absent"},
            {"skillId": "new-external", "state": "not-applicable"},
        ])
        self.assertEqual(report["newReviewRequiredCount"], 0)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--repo", str(self.repo), "--base", self.base, "--candidate", candidate]), 1)

    def test_git_replace_is_ignored(self):
        self.put("skills/demo/scripts/one.py", "synthetic changed payload\n")
        candidate = self.commit("changed actual payload")
        self.git("replace", self.review, candidate)
        row = self.row(candidate)
        self.assertTrue(row["newReviewRequired"])
        self.assertEqual(row["candidate"]["differences"][0]["path"], "scripts/one.py")

    def test_nul_tree_paths_preserve_spaces_and_unicode_but_reject_controls(self):
        self.put("skills/demo/scripts/含 空格.txt", "fixture\n")
        valid = self.commit("unicode path fixture")
        row = self.row(valid)
        self.assertEqual(row["candidate"]["differences"][0]["path"], "scripts/含 空格.txt")
        self.put("skills/demo/scripts/tab\tname.txt", "fixture rejected\n")
        invalid = self.commit("unsafe control")
        with self.assertRaises(AuditError):
            audit(self.repo, self.base, invalid)

    def test_ambiguous_builtin_pointer_and_invalid_slug_are_unverifiable(self):
        self.put("skills/demo/entry.json", "{}\n")
        both = self.commit("ambiguous entry")
        self.assertEqual(self.row(both)["candidate"]["state"], "unverifiable")
        self.put("skills/Bad Slug/SKILL.md", "fixture\n")
        bad = self.commit("invalid slug")
        with self.assertRaises(AuditError):
            audit(self.repo, self.base, bad)

    def cli(self, repo: Path, candidate: str, base=None) -> int:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return main(["--repo", str(repo), "--base", base or self.base, "--candidate", candidate])

    def clone_fixture(self, target: Path, *options):
        subprocess.run(["git", "-c", "protocol.file.allow=always", "clone", "--quiet",
                        *options, self.repo.as_uri(), str(target)],
                       env={**self.env, "GIT_ALLOW_PROTOCOL": "file"}, capture_output=True,
                       check=True, timeout=20)

    def test_graft_cannot_make_offbranch_review_reachable(self):
        self.git("checkout", "--quiet", "--detach", self.review)
        off = self.commit("separate exact payload review")
        self.git("checkout", "--quiet", "--detach", self.base)
        self.sidecar(off)
        candidate = self.commit("bind unreachable exact review")
        self.assertEqual(self.row(candidate)["candidate"]["state"], "unverifiable")
        def reachable():
            return subprocess.run(["git", "merge-base", "--is-ancestor", off, candidate],
                                  cwd=self.repo, env={**self.env, "GIT_NO_REPLACE_OBJECTS": "1"},
                                  capture_output=True, timeout=20).returncode
        self.assertEqual(reachable(), 1)
        self.put(".git/info/grafts", f"{candidate} {self.base} {off}\n")
        # Actual Git supports grafted parents even independently of replacement
        # refs. In future Git versions removal of graft support still must not
        # cause our audit to accept such metadata.
        grafted = reachable()
        self.assertIn(grafted, (0, 1))
        with self.assertRaisesRegex(AuditError, "graft"):
            audit(self.repo, self.base, candidate)
        self.assertEqual(self.cli(self.repo, candidate), 2)
        # Retain actual observed graft behavior in the private test log.
        print(f"synthetic graft ancestry old=1 after={grafted} audit=2", flush=True)

    def test_graft_path_dangling_and_parent_symlink_rejected(self):
        info = self.repo / ".git/info"
        info.mkdir(exist_ok=True)
        (info / "grafts").symlink_to(self.repo / "missing-graft")
        self.assertTrue((info / "grafts").is_symlink())
        self.assertEqual(self.cli(self.repo, self.base), 2)
        (info / "grafts").unlink()
        info.rmdir()
        info.symlink_to(self.repo / "missing-info", target_is_directory=True)
        self.assertEqual(self.cli(self.repo, self.base), 2)

    def test_linked_worktree_gitfile_and_external_gitdir_rejected(self):
        with tempfile.TemporaryDirectory(prefix="local-linked-fixture-") as temporary:
            root = Path(temporary)
            linked = root / "linked"
            self.git("worktree", "add", "--quiet", "--detach", str(linked), self.base)
            self.assertTrue((linked / ".git").is_file())
            self.assertEqual(self.cli(linked, self.base), 2)
            (self.repo / ".git/info").mkdir(exist_ok=True)
            self.put(".git/info/grafts", f"{self.base} {self.review}\n")
            self.assertEqual(self.cli(linked, self.base), 2)
            # Separate .git indirection to a real synthetic object directory.
            external = root / "external"
            subprocess.run(["git", "init", "--quiet", "--template=",
                            "--separate-git-dir", str(root / "external-db"), str(external)],
                           env=self.env, capture_output=True, check=True, timeout=20)
            self.assertTrue((external / ".git").is_file())
            self.assertEqual(self.cli(external, self.base), 2)
            symlinked = root / "symlinked"
            symlinked.mkdir()
            (symlinked / ".git").symlink_to(self.repo / ".git", target_is_directory=True)
            self.assertEqual(self.cli(symlinked, self.base), 2)

    def test_common_dir_indirection_is_rejected_before_git_reads(self):
        (self.repo / ".git/commondir").symlink_to(self.repo / "missing-common")
        self.assertEqual(self.cli(self.repo, self.base), 2)

    def test_shared_clone_and_dangling_alternate_rejected(self):
        with tempfile.TemporaryDirectory(prefix="local-shared-fixture-") as temporary:
            clone = Path(temporary) / "shared"
            # --shared actually uses alternates for a local filesystem clone.
            subprocess.run(["git", "clone", "--quiet", "--shared", str(self.repo), str(clone)],
                           env={**self.env, "GIT_ALLOW_PROTOCOL": "file"},
                           capture_output=True, check=True, timeout=20)
            self.assertTrue((clone / ".git/objects/info/alternates").is_file())
            self.assertEqual(self.cli(clone, self.base), 2)
        alternates = self.repo / ".git/objects/info/alternates"
        alternates.parent.mkdir(exist_ok=True)
        alternates.symlink_to(self.repo / "missing-alternate")
        self.assertTrue(alternates.is_symlink())
        self.assertEqual(self.cli(self.repo, self.base), 2)

    def test_config_include_and_promisor_settings_fail_closed(self):
        # Malformed synthetic included file ensures an accidental include is
        # distinguishable from the explicit key-only rejection.
        self.put("outside-config", "this is intentionally invalid cfg %%%\n")
        self.git("config", "--local", "include.path", str(self.repo / "outside-config"))
        with self.assertRaisesRegex(AuditError, "unsupported local Git configuration"):
            audit(self.repo, self.base, self.base)
        # Edit fixture include away without asking Git to load it.
        config = self.repo / ".git/config"
        config.write_text(config.read_text().split("[include]")[0], encoding="utf-8")
        self.git("config", "--local", "remote.origin.promisor", "true")
        with self.assertRaisesRegex(AuditError, "unsupported local Git configuration"):
            audit(self.repo, self.base, self.base)
        self.assertEqual(self.cli(self.repo, self.base), 2)

    def test_ordinary_full_local_clone_positive(self):
        with tempfile.TemporaryDirectory(prefix="local-full-fixture-") as temporary:
            clone = Path(temporary) / "full"
            self.clone_fixture(clone, "--no-local")
            report = audit(clone, self.base, self.base)
            row = next(r for r in report["entries"] if r["skillId"] == "demo")
            self.assertEqual(row["classification"], "verified")
            self.assertEqual(self.cli(clone, self.base), 0)

    def test_real_partial_clone_is_rejected_without_fetch(self):
        with tempfile.TemporaryDirectory(prefix="local-partial-fixture-") as temporary:
            clone = Path(temporary) / "partial"
            self.git("config", "uploadpack.allowFilter", "true")
            self.git("config", "uploadpack.allowAnySHA1InWant", "true")
            self.clone_fixture(clone, "--filter=blob:none", "--no-checkout", "--no-local")
            pack_dir = clone / ".git/objects/pack"
            self.assertTrue(list(pack_dir.glob("*.promisor")))
            before = {p.name for p in pack_dir.iterdir()}
            with self.assertRaisesRegex(AuditError, "partial/promisor"):
                audit(clone, self.base, self.base)
            self.assertEqual(self.cli(clone, self.base), 2)
            self.assertEqual(before, {p.name for p in pack_dir.iterdir()})

    def test_missing_local_payload_blob_is_unverifiable(self):
        self.put("skills/demo/scripts/one.py", "new unique fixture blob\n")
        candidate = self.commit("candidate with missing local blob")
        blob = self.git("rev-parse", f"{candidate}:skills/demo/scripts/one.py")
        object_path = self.repo / ".git/objects" / blob[:2] / blob[2:]
        self.assertEqual(self.git("cat-file", "-t", blob), "blob")
        object_path.unlink()
        self.assertFalse(object_path.exists())
        self.assertIn(blob, self.git("ls-tree", "-r", candidate, "--", "skills/demo"))
        with self.assertRaisesRegex(AuditError, "local object missing"):
            audit(self.repo, self.base, candidate)
        self.assertEqual(self.cli(self.repo, candidate), 2)
        self.assertFalse(object_path.exists())

    def test_wrong_object_type_referenced_as_payload_blob_is_unverifiable(self):
        def git_input(args, data):
            return subprocess.run(["git", "-c", "user.name=Fixture",
                                  "-c", "user.email=fixture@example.invalid",
                                  "-c", "commit.gpgsign=false", *args], cwd=self.repo,
                                  env=self.env, input=data, check=True, capture_output=True,
                                  timeout=20).stdout.decode("ascii").strip()

        # A syntactically structured tree is deliberately made inconsistent:
        # its regular-file mode references a *commit* instead of a blob.
        scripts = git_input(["hash-object", "-w", "--literally", "-t", "tree", "--stdin"],
                            b"100644 one.py\0" + bytes.fromhex(self.review))

        def replace_child(treeish, child, new_tree):
            lines = self.git("ls-tree", treeish).splitlines()
            records = []
            for line in lines:
                meta, name = line.split("\t", 1)
                records.append(f"040000 tree {new_tree}\t{name}" if name == child else line)
            return git_input(["mktree"], ("\n".join(records) + "\n").encode("utf-8"))

        demo = replace_child(f"{self.base}:skills/demo", "scripts", scripts)
        skills = replace_child(f"{self.base}:skills", "demo", demo)
        root = replace_child(self.base, "skills", skills)
        candidate = git_input(["commit-tree", root, "-p", self.base, "-m",
                               "wrong payload object type"], b"")
        self.assertEqual(self.git("cat-file", "-t", self.review), "commit")
        self.assertIn(f"100644 blob {self.review}", self.git("ls-tree", "-r", candidate, "--", "skills/demo"))
        with self.assertRaisesRegex(AuditError, "local object missing, wrong type"):
            audit(self.repo, self.base, candidate)
        self.assertEqual(self.cli(self.repo, candidate), 2)

    def test_64hex_named_ref_and_exact_format_are_not_commit_identity(self):
        fake = "a" * 64
        self.git("tag", fake, self.review)
        self.assertEqual(self.git("rev-parse", fake), self.review)
        self.sidecar(fake)
        candidate = self.commit("review named 64hex tag")
        self.assertEqual(self.row(candidate)["candidate"]["state"], "unverifiable")
        self.assertEqual(self.cli(self.repo, candidate), 2)
        other = "b" * 40
        self.git("tag", other, self.review)
        self.sidecar(other)
        named = self.commit("full-looking SHA-1 tag is not that object")
        self.assertEqual(self.row(named)["candidate"]["state"], "unverifiable")
        self.assertEqual(self.cli(self.repo, named), 2)
        # A SHA-256 repository is not the official Market object format.
        with tempfile.TemporaryDirectory(prefix="local-sha256-fixture-") as temporary:
            root = Path(temporary)
            subprocess.run(["git", "init", "--quiet", "--template=", "--object-format=sha256", str(root)],
                           env=self.env, capture_output=True, check=True, timeout=20)
            self.assertEqual(self.cli(root, candidate), 2)

    def test_commit_graph_disabled_with_normal_local_config(self):
        self.git("config", "core.commitGraph", "true")
        self.git("commit-graph", "write", "--reachable")
        self.assertTrue((self.repo / ".git/objects/info/commit-graph").is_file())
        self.assertEqual(self.row(self.base)["classification"], "verified")
        self.assertEqual(self.cli(self.repo, self.base), 0)

    def test_partial_restoration_preserves_only_unchanged_historical_tuple(self):
        script = self.repo / "skills/demo/scripts/one.py"
        original = script.read_text()
        self.put("skills/demo/scripts/one.py", "historical changed bytes A\n")
        script.chmod(0o755)
        self.put("skills/demo/NOTICE.md", "historical changed bytes B\n")
        drift = self.commit("two historical differences")
        self.put("skills/demo/scripts/one.py", original)
        script.chmod(0o644)
        restored = self.commit("restore actual reviewed bytes and mode A")
        row = self.row(restored, drift)
        self.assertEqual(row["classification"], "partially-resolved-drift")
        self.assertEqual(row["candidate"]["differences"], [
            item for item in row["base"]["differences"] if item["path"] == "NOTICE.md"
        ])
        self.assertEqual(self.cli(self.repo, restored, drift), 0)
        self.sidecar(self.review, mutate=lambda d: d["governance"]["compliance"].update(reviewedBy="different-reviewer"))
        changed_claim = self.commit("changed review claim not exempt")
        self.assertEqual(self.row(changed_claim, restored)["classification"], "new-or-changed-drift")
        self.assertEqual(self.cli(self.repo, changed_claim, restored), 1)
        self.put("skills/demo/NOTICE.md", "new changed bytes C\n")
        changed_path = self.commit("same historical filename changed again")
        self.assertEqual(self.cli(self.repo, changed_path, changed_claim), 1)

    def test_tracked_skill_root_symlink_and_gitlink_cannot_be_removed(self):
        self.git("rm", "-r", "--quiet", "--", "skills/demo")
        skills = self.repo / "skills"
        skills.mkdir(exist_ok=True)
        (skills / "demo").symlink_to("another-skill")
        symlinked = self.commit("tracked Skill root replaced with symlink")
        row = self.row(symlinked)
        self.assertEqual(row["candidate"]["root"]["mode"], "120000")
        self.assertEqual(row["candidate"]["state"], "unverifiable")
        self.assertEqual(self.cli(self.repo, symlinked), 2)
        self.git("rm", "--quiet", "--", "skills/demo")
        self.git("update-index", "--add", "--cacheinfo", f"160000,{self.review},skills/demo")
        self.git("commit", "--quiet", "-m", "tracked Skill root replaced by gitlink")
        gitlinked = self.git("rev-parse", "HEAD")
        row = self.row(gitlinked)
        self.assertEqual(row["candidate"]["root"]["mode"], "160000")
        self.assertEqual(row["candidate"]["state"], "unverifiable")
        self.assertEqual(self.cli(self.repo, gitlinked), 2)

    def test_removing_both_markers_with_residual_payload_is_not_removal(self):
        self.git("rm", "--quiet", "--", "skills/demo/SKILL.md", f"skills/demo/{SIDECAR}")
        candidate = self.commit("marker removal with scripts still present")
        self.assertTrue((self.repo / "skills/demo/scripts/one.py").is_file())
        row = self.row(candidate)
        self.assertEqual(row["candidate"]["state"], "unverifiable")
        self.assertTrue(row["newReviewRequired"])
        self.assertEqual(self.cli(self.repo, candidate), 2)

    def test_missing_bootstrap_member_and_manifest_removal_not_clean(self):
        self.put("builtin-skills.json", json.dumps({"skills": ["demo"]}))
        declared = self.commit("existing bootstrap membership")
        self.git("rm", "-r", "--quiet", "--", "skills/demo")
        missing = self.commit("remove directory but leave membership")
        row = self.row(missing, declared)
        self.assertEqual(row["classification"], "bootstrap-skill-missing")
        self.assertTrue(row["newReviewRequired"])
        self.assertEqual(self.cli(self.repo, missing, declared), 1)
        self.git("rm", "--quiet", "--", "builtin-skills.json")
        no_manifest = self.commit("remove bootstrap manifest")
        report = audit(self.repo, declared, no_manifest)
        self.assertTrue(report["bootstrapManifestRemoved"])
        self.assertEqual(self.cli(self.repo, no_manifest, declared), 1)

    def test_manifest_removal_is_reported_even_if_skill_directory_remains(self):
        self.put("builtin-skills.json", json.dumps({"skills": ["demo"]}))
        declared = self.commit("existing bootstrap membership")
        self.git("rm", "--quiet", "--", "builtin-skills.json")
        candidate = self.commit("erase whole manifest but keep Skill")
        report = audit(self.repo, declared, candidate)
        self.assertTrue(report["bootstrapManifestRemoved"])
        self.assertEqual(self.row(candidate, declared)["classification"], "verified")
        self.assertEqual(report["newReviewRequiredCount"], 0)
        self.assertEqual(self.cli(self.repo, candidate, declared), 1)

    def test_entire_removal_with_explicit_manifest_change_is_clean(self):
        self.put("builtin-skills.json", json.dumps({"skills": ["demo"]}))
        declared = self.commit("existing bootstrap membership")
        self.git("rm", "-r", "--quiet", "--", "skills/demo")
        self.put("builtin-skills.json", json.dumps({"skills": []}))
        self.put("skills/README.md", "preserve unrelated root file\n")
        candidate = self.commit("remove complete Skill and synchronously update manifest")
        report = audit(self.repo, declared, candidate)
        self.assertEqual(self.row(candidate, declared)["classification"], "removed")
        self.assertEqual([r["skillId"] for r in report["entries"]], ["demo"])
        self.assertFalse(report["bootstrapManifestRemoved"])
        self.assertEqual(self.cli(self.repo, candidate, declared), 0)

    def external_bootstrap_fixture(self) -> tuple[str, str]:
        skill = "external-adapted"
        self.put(f"skills/{skill}/SKILL.md", "synthetic externally adapted builtin\n")
        self.sidecar("8" * 40, skill=skill, url="https://github.com/example/external.git")
        self.put("builtin-skills.json", json.dumps({"skills": [skill]}))
        return skill, self.commit("existing externally adapted builtin membership")

    def test_retained_external_bootstrap_regular_shape_ok_but_pointer_conversion_blocks(self):
        skill, declared = self.external_bootstrap_fixture()
        self.sidecar("8" * 40, skill=skill, url="https://github.com/example/external.git",
                     mutate=lambda data: data["presentation"].update(name="new label"))
        valid = self.commit("same real builtin external source")
        report = audit(self.repo, declared, valid)
        self.assertEqual(report["bootstrapShapeIssues"], [])
        self.assertEqual(self.row(valid, declared, skill)["classification"], "not-applicable")
        self.assertEqual(self.cli(self.repo, valid, declared), 0)
        self.git("rm", "--quiet", "--", f"skills/{skill}/SKILL.md")
        self.put(f"skills/{skill}/entry.json", "{}\n")
        pointer = self.commit("convert retained external bootstrap member to pointer")
        row = self.row(pointer, valid, skill)
        self.assertEqual(row["base"]["state"], "not-applicable")
        self.assertEqual(row["candidate"]["state"], "not-applicable")
        self.assertEqual(row["classification"], "retained-bootstrap-shape-invalid")
        self.assertTrue(row["newReviewRequired"])
        self.assertEqual(audit(self.repo, valid, pointer)["bootstrapShapeIssues"], [
            {"skillId": skill, "baseMember": True, "candidateMember": True,
             "baseIssue": None, "candidateIssue": "pointer-entry-present"}])
        self.assertEqual(self.cli(self.repo, pointer, valid), 1)

    def test_historical_invalid_retained_bootstrap_shape_reported_and_real_restoration_allowed(self):
        skill, declared = self.external_bootstrap_fixture()
        self.git("rm", "--quiet", "--", f"skills/{skill}/SKILL.md")
        self.put(f"skills/{skill}/entry.json", "{}\n")
        pointer = self.commit("historical bad bootstrap shape")
        unchanged = self.commit("unrelated commit retains historical bad shape")
        history = audit(self.repo, pointer, unchanged)
        self.assertEqual(history["bootstrapShapeIssues"], [
            {"skillId": skill, "baseMember": True, "candidateMember": True,
             "baseIssue": "pointer-entry-present", "candidateIssue": "pointer-entry-present"}])
        self.assertEqual(self.cli(self.repo, unchanged, pointer), 1)
        self.git("rm", "--quiet", "--", f"skills/{skill}/entry.json")
        self.put(f"skills/{skill}/SKILL.md", "synthetic restored external builtin\n")
        repaired = self.commit("restore true external builtin shape")
        report = audit(self.repo, unchanged, repaired)
        self.assertEqual(report["bootstrapShapeIssues"], [
            {"skillId": skill, "baseMember": True, "candidateMember": True,
             "baseIssue": "pointer-entry-present", "candidateIssue": None}])
        self.assertEqual(report["newReviewRequiredCount"], 0)
        self.assertEqual(self.cli(self.repo, repaired, unchanged), 0)

    def test_retained_external_bootstrap_missing_or_nonregular_marker_reported(self):
        skill, declared = self.external_bootstrap_fixture()
        self.git("rm", "--quiet", "--", f"skills/{skill}/SKILL.md")
        missing = self.commit("missing builtin marker but retain sidecar/membership")
        issue = audit(self.repo, declared, missing)["bootstrapShapeIssues"]
        self.assertEqual(issue, [{"skillId": skill, "baseMember": True, "candidateMember": True,
                                 "baseIssue": None, "candidateIssue": "skill-marker-missing"}])
        self.assertEqual(self.cli(self.repo, missing, declared), 2)
        (self.repo / f"skills/{skill}/SKILL.md").symlink_to(SIDECAR)
        symlink = self.commit("nonregular builtin marker")
        self.assertEqual(audit(self.repo, declared, symlink)["bootstrapShapeIssues"][0]["candidateIssue"],
                         "skill-marker-not-regular")
        self.assertEqual(self.cli(self.repo, symlink, declared), 2)

    def test_catalog_slug_schema_bounds_and_hyphen_shape(self):
        valid = ["a", "a0-z", "1", "a" * 160]
        for skill in valid:
            self.put(f"skills/{skill}/SKILL.md", "synthetic new builtin\n")
        good = self.commit("canonical one-character and length-bound catalog slugs")
        report = audit(self.repo, self.base, good)
        self.assertEqual({row["skillId"] for row in report["entries"]}, set(valid) | {"demo"})
        self.assertEqual(self.cli(self.repo, good), 0)
        for invalid in ("bad--slug", "bad-tail-", "-bad", "a" * 161):
            with self.subTest(slug=invalid):
                self.git("checkout", "--quiet", "--detach", good)
                self.put(f"skills/{invalid}/SKILL.md", "synthetic invalid catalog slug\n")
                candidate = self.commit("invalid official catalog slug")
                with self.assertRaisesRegex(AuditError, "noncanonical Skill ID"):
                    audit(self.repo, good, candidate)
                self.assertEqual(self.cli(self.repo, candidate, good), 2)

    def off_branch(self):
        self.git("checkout", "--quiet", "--detach", self.review)
        off = self.commit("original reviewed payload")
        self.git("checkout", "--quiet", "--detach", self.base)
        self.sidecar(off)
        return off, self.commit("squash with old reference")

    def test_unrelated_history_is_visible_but_does_not_block_changes_only(self):
        self.sidecar("6" * 40)
        base = self.commit("missing original object")
        self.put("docs/guide.md", "Unrelated change")
        candidate = self.commit("update guide")
        args = ["--repo", str(self.repo), "--base", base, "--candidate", candidate]
        self.assertEqual(self.cli(self.repo, candidate, base), 2)
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main([*args, "--changes-only"]), 0)
            report = json.loads(output.getvalue())
            self.assertEqual(report["unchangedReferenceIssues"], ["demo"])
            self.assertEqual(report["unverifiableSnapshotCount"], 2)
            self.assertEqual(report["unresolvedSnapshotCount"], 0)
        self.put("builtin-skills.json", json.dumps({"skills":["demo"]}))
        changed = self.commit("changed membership")
        self.assertTrue(audit(self.repo,base,changed,changes_only=True)["unresolvedSnapshotCount"])
        self.put("skills/demo/LICENSE", "new terms")
        touched = self.commit("touch broken skill")
        self.assertTrue(audit(self.repo,changed,touched,changes_only=True)["newReviewRequiredCount"])

    def test_missing_original_requires_new_review_of_current_files(self):
        self.sidecar("6" * 40)
        base = self.commit("missing review")
        self.put("skills/demo/LICENSE", "changed terms")
        snapshot = self.commit("snapshot for new review")
        self.sidecar(snapshot)
        self.assertEqual(self.cli(self.repo, self.commit("ref change alone"), base), 2)

        def reviewed(data):
            data["governance"]["compliance"]["reviewedAt"] = "2026-12-27"
            data["timestamps"]["reviewedAt"]["value"] = "2026-12-27"

        self.sidecar(snapshot, mutate=reviewed)
        candidate = self.commit("record new review")
        result = audit(self.repo, base, candidate, changes_only=True)
        self.assertEqual(result["freshReviews"], ["demo"])
        self.assertEqual(result["repairedBaseReferences"], [])
        self.assertEqual(result["unresolvedSnapshotCount"], 0)
        self.assertEqual(self.cli(self.repo, candidate, base), 0)
        self.put("skills/demo/LICENSE", "further change")
        self.assertNotEqual(self.cli(self.repo, self.commit("after review"), base), 0)

    def test_repair_generated_from_real_sibling_does_not_touch_checkout_or_recur(self):
        off, base = self.off_branch()
        self.put("docs/new.md", "uncommitted")
        dirty = self.git("status", "--porcelain")
        commit, skills = build_repair(self.repo, base)
        self.assertEqual(skills, ["demo"])
        self.assertEqual(self.git("rev-parse", "HEAD"), base)
        self.assertEqual(self.git("status", "--porcelain"), dirty)
        self.assertEqual(self.git("diff", "--name-only", base, commit), f"skills/demo/{SIDECAR}")
        original = self.git("show", f"{base}:skills/demo/{SIDECAR}")
        self.assertEqual(self.git("show", f"{commit}:skills/demo/{SIDECAR}"), original.replace(off, base))
        report = audit(self.repo, base, commit)
        self.assertEqual(report["repairedBaseReferences"], ["demo"])
        self.assertEqual(report["unresolvedSnapshotCount"], 0)
        self.assertIsNone(build_repair(self.repo, commit))

    def test_repair_cannot_inherit_changed_payload_or_metadata(self):
        off, base = self.off_branch()
        self.sidecar(base, mutate=lambda d: d["governance"].update(availability="listing-only"))
        self.assertEqual(self.cli(self.repo, self.commit("changed governance"), base), 2)
        self.sidecar(off)
        self.put("skills/demo/scripts/one.py", "changed")
        changed = self.commit("edited after review")
        self.assertIsNone(build_repair(self.repo, changed))
        self.sidecar(changed)
        self.assertEqual(self.cli(self.repo, self.commit("blind ref bump"), changed), 2)

    def test_mode_change_missing_object_and_symlink_never_inherit_review(self):
        _, base = self.off_branch()
        (self.repo / "skills/demo/scripts/one.py").chmod(0o755)
        self.assertIsNone(build_repair(self.repo, self.commit("mode only")))
        (self.repo / "skills/demo/link").symlink_to("LICENSE")
        self.assertIsNone(build_repair(self.repo, self.commit("symlink")))
        self.sidecar("6" * 40)
        self.assertIsNone(build_repair(self.repo, self.commit("missing object")))

    def test_fetch_uses_only_missing_base_claims_for_changed_skills(self):
        self.sidecar("6" * 40)
        base = self.commit("missing original")
        self.put("docs/guide.md", "unrelated")
        unchanged = self.commit("docs")
        self.sidecar("7" * 40)
        candidate = self.commit("candidate cannot select a fetch target")
        real_run = subprocess.run
        fetches = []
        def spy(args, **kwargs):
            if args[:2] == ["git", "fetch"]:
                fetches.append(args[-2:])
                raise subprocess.TimeoutExpired(args, 30)
            return real_run(args, **kwargs)
        with patch("subprocess.run", side_effect=spy):
            prepare(self.repo, base, unchanged)
            self.assertEqual(fetches, [])
            prepare(self.repo, base, candidate)
            self.assertEqual(fetches, [[CANONICAL_URL, "6" * 40]])
        self.assertEqual(self.cli(self.repo, candidate, base), 2)

    def test_read_only_cli_exit_states(self):
        self.put("skills/demo/scripts/one.py", "new payload\n")
        candidate = self.commit("candidate drift")
        args = ["--repo", str(self.repo), "--base", self.base, "--candidate", candidate]
        before = self.git("status", "--porcelain")
        with contextlib.redirect_stdout(io.StringIO()) as report:
            self.assertEqual(main(args), 1)
            self.assertEqual(json.loads(report.getvalue())["newReviewRequiredCount"], 1)
        with contextlib.redirect_stdout(io.StringIO()) as history:
            self.assertEqual(main(["--repo", str(self.repo), "--base", candidate, "--candidate", candidate]), 0)
            self.assertEqual(json.loads(history.getvalue())["summary"]["preexisting-drift"], 1)
        self.sidecar("6" * 40)
        bad = self.commit("missing review object")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--repo", str(self.repo), "--base", candidate, "--candidate", bad]), 2)
        self.assertEqual(before, self.git("status", "--porcelain"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
