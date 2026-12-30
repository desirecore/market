# /// script
# requires-python = ">=3.10"
# dependencies = ["lxml>=5.3,<7", "defusedxml>=0.7"]
# ///
"""Run via the real launcher, using synthetic Office packages only."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

SCRIPTS = Path(__file__).resolve().parents[2] / "skills/docx/scripts"
PARTS = {
    "[Content_Types].xml": """<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
      <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
      <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
    </Types>""",
    "_rels/.rels": """<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
      <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
    </Relationships>""",
    "word/document.xml": """<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
      <w:body><w:p><w:r><w:t>测试</w:t></w:r></w:p></w:body>
    </w:document>""",
}


class ValidationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        scripts = self.root / "skills/docx/scripts"
        shutil.copytree(SCRIPTS, scripts)
        self.launcher = scripts / "with-deps.py"
        self.file = self.root / "测试.docx"
        with zipfile.ZipFile(self.file, "w") as archive:
            for name, content in PARTS.items():
                archive.writestr(name, content)

    def invoke(self, tool, *args):
        return subprocess.run(
            [sys.executable, "-I", self.launcher, "office/" + tool + ".py", *args],
            capture_output=True, text=True, encoding="utf-8",
            env={**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"},
        )

    def test_full_validation(self):
        result = self.invoke("validate", self.file)
        self.assertEqual(result.returncode, 0, result)
        self.assertIn("All validations PASSED!", result.stdout)

        self.file.write_bytes(b"invalid data")
        self.assertEqual(self.invoke("validate", self.file).returncode, 1)

    def test_missing_schema_is_not_an_original_error(self):
        parts = self.root / "parts"
        with zipfile.ZipFile(self.file) as archive:
            archive.extractall(parts)
        schema = self.launcher.parent / "office/schemas/ISO-IEC29500-4_2016/wml.xsd"
        schema.unlink()
        for args in ([], ["--original", self.file]):
            result = self.invoke("validate", self.file, *args)
            self.assertEqual(result.returncode, 3, result)
            self.assertNotIn("All validations PASSED!", result.stdout)
        packed = self.invoke("pack", parts, self.root / "packed.docx", "--original", self.file)
        self.assertEqual(packed.returncode, 0, packed)
        self.assertIn("INCOMPLETE", packed.stderr)
        self.assertNotIn("All validations PASSED!", packed.stdout)

    def test_invalid_original(self):
        bad = self.root / "invalid.docx"
        with zipfile.ZipFile(bad, "w") as archive:
            archive.writestr("other.xml", "<test/>")
        self.assertEqual(self.invoke("validate", self.file, "--original", bad).returncode, 1)

    def test_missing_lxml(self):
        libs = self.root / "runtime-deps/python-libs"
        libs.mkdir(parents=True)
        (libs / "lxml.py").write_text("raise ModuleNotFoundError('missing', name='lxml')")
        bad = self.root / "损坏.docx"
        for data in (None, b"invalid data", b"PK"):
            if data is not None:
                bad.write_bytes(data)
            self.assertEqual(self.invoke("validate", bad).returncode, 1)
        with zipfile.ZipFile(bad, "w") as archive:
            archive.writestr("other.xml", "<test/>")
        self.assertEqual(self.invoke("validate", bad).returncode, 1)
        self.assertEqual(self.invoke("validate", self.file, "--original", bad).returncode, 1)
        parts = self.root / "parts"
        with zipfile.ZipFile(self.file) as archive:
            archive.extractall(parts)
        result = self.invoke("validate", self.file)
        self.assertEqual(result.returncode, 3, result)
        self.assertIn("INCOMPLETE", result.stderr)
        self.assertNotIn("PASSED", result.stdout)
        packed = self.invoke("pack", parts, bad, "--original", self.file)
        self.assertEqual(packed.returncode, 0, packed)
        self.assertNotIn("PASSED", packed.stdout)
        self.assertEqual(self.invoke("validate", bad).returncode, 3)
        (parts / "word/document.xml").write_text("<broken>")
        self.assertEqual(self.invoke("validate", parts, "--original", self.file).returncode, 1)


if __name__ == "__main__":
    unittest.main()
