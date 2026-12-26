"""Focused regressions for the read-only PPTX evidence CLI."""

import argparse
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile


SCRIPT = Path(__file__).resolve().parents[1] / "quality_check.py"
spec = importlib.util.spec_from_file_location("quality_check", SCRIPT)
qa = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qa)

TYPES = "http://schemas.openxmlformats.org/package/2006/content-types"
RELS = "http://schemas.openxmlformats.org/package/2006/relationships"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"


def make_deck(path, extra_overrides="", extra_relationships="", omit=(), hidden=False, extra_shapes=""):
    visibility = ' show="0"' if hidden else ""
    parts = {
        "[Content_Types].xml": (
            f'<Types xmlns="{TYPES}">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Override PartName="/ppt/presentation.xml" ContentType="application/presentation"/>'
            '<Override PartName="/ppt/slides/slide9.xml" ContentType="application/slide"/>'
            '<Override PartName="/ppt/slides/slide1.xml" ContentType="application/slide"/>'
            f'{extra_overrides}</Types>'
        ),
        "_rels/.rels": (
            f'<Relationships xmlns="{RELS}">'
            f'<Relationship Id="rId1" Type="{R}/officeDocument" Target="ppt/presentation.xml"/>'
            '</Relationships>'
        ),
        "ppt/presentation.xml": (
            f'<p:presentation xmlns:p="{P}" xmlns:r="{R}"><p:sldIdLst>'
            '<p:sldId id="256" r:id="rId9"/><p:sldId id="257" r:id="rId1"/>'
            '</p:sldIdLst></p:presentation>'
        ),
        "ppt/_rels/presentation.xml.rels": (
            f'<Relationships xmlns="{RELS}">'
            f'<Relationship Id="rId1" Type="{R}/slide" Target="/ppt/slides/slide1.xml"/>'
            f'<Relationship Id="rId9" Type="{R}/slide" Target="slides/slide9.xml"/>'
            f'{extra_relationships}</Relationships>'
        ),
        "ppt/slides/slide9.xml": (
            f'<p:sld xmlns:p="{P}" xmlns:a="{A}"{visibility}><p:cSld><p:spTree>'
            '<p:sp><p:nvSpPr><p:cNvPr id="4"/></p:nvSpPr>'
            '<p:txBody><a:p><a:r><a:rPr sz="820"/><a:t>材料核对</a:t></a:r></a:p></p:txBody></p:sp>'
            '<p:sp><p:nvSpPr><p:cNvPr id="5"/><p:nvPr><p:ph type="sldNum"/></p:nvPr></p:nvSpPr>'
            '<p:txBody><a:p><a:r><a:rPr sz="500"/><a:t>1</a:t></a:r></a:p></p:txBody></p:sp>'
            f'{extra_shapes}</p:spTree></p:cSld></p:sld>'
        ),
        "ppt/slides/slide1.xml": (
            f'<p:sld xmlns:p="{P}" xmlns:a="{A}"><p:cSld><p:spTree>'
            '<p:sp><p:nvSpPr><p:cNvPr id="4"/></p:nvSpPr>'
            '<p:txBody><a:p><a:pPr><a:defRPr sz="1600"/></a:pPr>'
            '<a:r><a:t>Review</a:t></a:r></a:p></p:txBody></p:sp>'
            '</p:spTree></p:cSld></p:sld>'
        ),
    }
    with zipfile.ZipFile(path, "w") as archive:
        for name, body in parts.items():
            if name not in omit:
                archive.writestr(name, body)


class QualityCheckTest(unittest.TestCase):
    def cli(self, deck, *args):
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), str(deck), *args],
            capture_output=True, encoding="utf-8", check=False,
        )
        self.assertTrue(result.stdout, result.stderr)
        return result.returncode, json.loads(result.stdout)

    def test_mixed_script_evidence_requires_latin_text_and_digits(self):
        rows = qa.text_evidence("检查 Approval 123", "检查", ["han", "alphanumeric"])
        self.assertEqual(
            [(row["script"], row["status"]) for row in rows],
            [("han", "observed"), ("alphanumeric", "missing_or_partial")],
        )
        self.assertEqual(rows[1]["source_characters"], len("Approval123"))

    def test_inverse_content_type_check_finds_an_orphan_override(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "example.pptx"
            make_deck(path, extra_overrides='<Override PartName="/ppt/unused.xml" ContentType="application/xml"/>')
            code, report = self.cli(path)
            self.assertEqual(code, 2)
            self.assertEqual(report["package"]["issues"], [
                {"code": "dangling_content_type_override", "part": "/ppt/unused.xml"},
            ])

    def test_catches_geometry_that_powerpoint_does_not_support_on_connectors(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "example.pptx"
            make_deck(path, extra_shapes=(
                '<p:sp><p:spPr><a:custGeom/></p:spPr></p:sp>'
                '<p:cxnSp><p:nvCxnSpPr><p:cNvPr id="6"/></p:nvCxnSpPr>'
                '<p:spPr><a:custGeom/></p:spPr></p:cxnSp>'
                '<p:cxnSp><p:spPr><a:prstGeom prst="bentConnector3"/></p:spPr></p:cxnSp>'
            ))
            code, report = self.cli(path)
            self.assertEqual(code, 2)
            self.assertEqual(report["package"]["issues"], [
                {"code": "unsupported_powerpoint_connector_geometry", "page": 1,
                 "part": "ppt/slides/slide9.xml", "object_id": "6"},
            ])

    def test_internal_edge_must_resolve_external_urls_remain_untouched(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "example.pptx"
            make_deck(path, extra_relationships=(
                f'<Relationship Id="missing" Type="{R}/image" Target="media/missing.png"/>'
                f'<Relationship Id="external" Type="{R}/hyperlink" Target="https://example.org" TargetMode="External"/>'
            ))
            code, report = self.cli(path)
            self.assertEqual(code, 2)
            self.assertEqual(report["package"]["issues"], [
                {
                    "code": "missing_internal_relationship_target",
                    "part": "ppt/_rels/presentation.xml.rels",
                    "relationship_id": "missing",
                    "target": "media/missing.png",
                },
            ])

    def test_missing_existing_slide_is_reported_in_both_directions(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "example.pptx"
            make_deck(path, omit=("ppt/slides/slide1.xml",))
            code, report = self.cli(path)
            self.assertEqual(code, 2)
            self.assertEqual(
                {issue["code"] for issue in report["package"]["issues"]},
                {"dangling_content_type_override", "missing_internal_relationship_target", "unresolved_slide_reference"},
            )

    def test_small_body_text_labeled_with_display_page_footers_excluded(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "example.pptx"
            make_deck(path)
            code, report = self.cli(path, "--pages", "1")
            self.assertEqual(code, 3)
            self.assertEqual(report["package"]["slide_count"], 2)
            self.assertEqual(report["render"]["reason"], "render_not_requested")
            self.assertEqual(report["visual_review"]["status"], "not_verified")
            self.assertEqual(report["layout"]["issues"], [
                {"code": "small_explicit_font", "page": 1, "object_id": "4", "font_pt": 8.2, "run_count": 1},
            ])

    def test_missing_renderer_reported_without_claiming_visual_pass(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "example.pptx"
            make_deck(path)
            workdir = Path(root) / "renders"
            code, report = self.cli(path, "--render-dir", str(workdir), "--soffice", "missing-soffice-for-regression")
            self.assertEqual(code, 3)
            self.assertFalse(workdir.exists())
            self.assertEqual(report["package"]["status"], "pass")
            self.assertIn("soffice", report["render"]["missing_tools"])
            self.assertEqual(report["visual_review"]["status"], "not_verified")

    def test_readback_detects_chinese_text_loss_and_respects_script(self):
        self.assertEqual(
            qa.text_evidence("材料核对", "material", ["han"]),
            [{"script": "han", "source_characters": 4, "matched_characters": 0, "status": "missing_or_partial"}],
        )
        self.assertEqual(qa.text_evidence("材料核对", "材料 核对", ["han"])[0]["status"], "observed")
        self.assertEqual(qa.text_evidence("Review", "Review", ["han"]), [])

    def test_render_package_comparison_invalidated_by_version_change(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "example.pptx"
            make_deck(path)
            args = argparse.Namespace(deck=path, pages=None, render_dir=None, min_body_font_pt=12)
            with patch.object(qa, "source_sha256", side_effect=["old", "new"]):
                report, code = qa.check(args)
            self.assertEqual(code, 2)
            self.assertEqual(report["render"]["reason"], "source_changed")
            self.assertFalse(report["source"]["unchanged"])

    def test_hidden_slide_misrender_is_not_verified_rather_than_failed_text(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "example.pptx"
            make_deck(path, hidden=True)
            args = argparse.Namespace(
                deck=path, pages=None, render_dir=Path(root) / "out", soffice="soffice",
                pdftotext="pdftotext", pdftoppm="pdftoppm", script=[], font_dir=[], min_body_font_pt=12,
            )
            with (
                patch.object(qa.shutil, "which", side_effect=lambda name: name),
                patch.object(qa, "create_pdf", return_value=Path(root) / "out.pdf"),
                patch.object(qa, "read_pdf_pages", side_effect=qa.RenderError("pdf_page_count_mismatch")),
            ):
                report, code = qa.check(args)
            self.assertEqual(code, 3)
            self.assertEqual(report["render"]["reason"], "hidden_slide_rendering_unverified")

    def test_render_evidence_rejects_missing_chinese_even_with_png_and_pdf(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "example.pptx"
            make_deck(path)
            args = argparse.Namespace(
                deck=path, pages="1", render_dir=Path(root) / "out", soffice="soffice",
                pdftotext="pdftotext", pdftoppm="pdftoppm", script=["han"],
                font_dir=[], min_body_font_pt=12,
            )
            with (
                patch.object(qa.shutil, "which", side_effect=lambda name: name),
                patch.object(qa, "create_pdf", return_value=Path(root) / "out.pdf"),
                patch.object(qa, "read_pdf_pages", return_value=["Only Latin.", "Review"]),
                patch.object(qa, "create_previews", return_value={1: "/sample.png"}),
            ):
                report, code = qa.check(args)
            self.assertEqual(code, 2)
            self.assertEqual(report["render"]["reason"], "rendered_text_missing_or_partial")
            self.assertEqual(report["render"]["slides"][0]["preview"], "/sample.png")
            self.assertEqual(report["visual_review"]["status"], "not_verified")

    @unittest.skipUnless(sys.platform == "darwin" or sys.platform.startswith("linux"), "Fontconfig mode")
    def test_font_configuration_is_private_and_escaped(self):
        with tempfile.TemporaryDirectory() as root:
            font_directory = Path(root) / "fonts & more"
            font_directory.mkdir()
            profile = Path(root) / "profile"
            profile.mkdir()
            previous = os.environ.get("FONTCONFIG_FILE")
            generated = qa.fontconfig_environment(profile, [font_directory])
            config = Path(generated["FONTCONFIG_FILE"])
            self.assertEqual(config.parent, profile)
            self.assertEqual(qa.ET.parse(config).getroot().findtext("dir"), str(font_directory.resolve()))
            self.assertEqual(os.environ.get("FONTCONFIG_FILE"), previous)


if __name__ == "__main__":
    unittest.main()
