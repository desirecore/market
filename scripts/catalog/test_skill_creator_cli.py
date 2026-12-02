"""Regression tests for skill-creator's documented CLI with piped output."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "skills" / "skill-creator" / "scripts" / "init_skill.py"


class SkillCreatorCliTest(unittest.TestCase):
    def run_initializer(self, encoding, path, skill_format="desirecore", *, locale_env=None):
        # Emulate the Windows locale pipe on any CI host. No interpreter encoding
        # flags: run the same script entry point as the documented command.
        return subprocess.run(
            [sys.executable, str(SCRIPT), "sample-skill", "--path", str(path),
             "--format", skill_format],
            capture_output=True,
            env={**os.environ, **(locale_env or {}), "PYTHONIOENCODING": f"{encoding}:strict"},
            check=False,
        )

    def test_cp1252_pipe_creates_utf8_files_under_non_ascii_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp) / "示例目录"
            run = self.run_initializer("cp1252", parent)
            self.assertEqual(run.returncode, 0, run.stderr.decode("ascii", "replace"))
            stdout = run.stdout.decode("cp1252", "strict")
            self.assertIn("Initializing skill: sample-skill", stdout)
            self.assertIn("initialized at", stdout)

            skill = parent / "sample-skill"
            self.assertIn("name: sample-skill", (skill / "SKILL.md").read_text(encoding="utf-8"))
            localized = (skill / "SKILL.zh-CN.md").read_text(encoding="utf-8")
            self.assertTrue(any(ord(char) > 127 for char in localized))
            for name in ("scripts/example.py", "references/api_reference.md", "assets/example_asset.txt"):
                self.assertTrue((skill / name).read_text(encoding="utf-8"))

            duplicate = self.run_initializer("cp1252", parent)
            self.assertEqual(duplicate.returncode, 1)
            self.assertIn("Skill directory already exists", duplicate.stdout.decode("cp1252"))
            self.assertNotIn(b"UnicodeEncodeError", duplicate.stderr)

    @unittest.skipUnless(os.name == "posix", "C locale is a POSIX regression fixture")
    def test_template_writes_use_utf8_when_file_default_is_ascii(self):
        locale_env = {
            "LC_ALL": "C",
            "PYTHONUTF8": "0",
            "PYTHONCOERCECLOCALE": "0",
        }
        # PYTHONIOENCODING only affects stdio; independently prove this child
        # interpreter's default file encoding is ASCII.
        probe = subprocess.run(
            [sys.executable, "-c",
             "import codecs, os; print(codecs.lookup(open(os.devnull).encoding).name)"],
            capture_output=True,
            env={**os.environ, **locale_env, "PYTHONIOENCODING": "cp1252:strict"},
            check=True,
        )
        self.assertEqual(probe.stdout.decode("cp1252").strip(), "ascii")

        # A missing explicit file encoding must also fail for templates that
        # currently happen to contain only ASCII.
        locale_env.update(PYTHONWARNDEFAULTENCODING="1", PYTHONWARNINGS="error::EncodingWarning")
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp) / "示例目录"
            run = self.run_initializer("cp1252", parent, locale_env=locale_env)
            diagnostic = run.stdout.decode("cp1252") + run.stderr.decode("cp1252", "replace")
            self.assertEqual(run.returncode, 0, diagnostic)
            skill = parent / "sample-skill"
            self.assertIn("中文一句话简介", (skill / "SKILL.md").read_text(encoding="utf-8"))
            self.assertIn("能力描述", (skill / "SKILL.zh-CN.md").read_text(encoding="utf-8"))
            self.assertIn("—", (skill / "assets/example_asset.txt").read_text(encoding="utf-8"))

    def test_utf8_pipe_preserves_unicode_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp) / "示例目录"
            run = self.run_initializer("utf-8", parent, "basic")
            self.assertEqual(run.returncode, 0, run.stderr.decode("utf-8", "replace"))
            stdout = run.stdout.decode("utf-8", "strict")
            self.assertIn("🚀 Initializing skill: sample-skill", stdout)
            self.assertIn("✅", stdout)
            self.assertIn(parent.name, stdout)


if __name__ == "__main__":
    unittest.main()
