#!/usr/bin/env python3
"""Read-only PPTX package, explicit typography and rendered text evidence checks."""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import posixpath
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET
import zipfile


CONTENT_TYPES = "[Content_Types].xml"
ROOT_RELS = "_rels/.rels"
VISUAL_REVIEW = "not_verified"
TEXT_RECALL_THRESHOLD = 0.9
FOOTER_PLACEHOLDERS = {"dt", "ftr", "hdr", "sldNum"}
DRAWABLES = {"sp", "graphicFrame", "cxnSp"}


def local_name(tag):
    return tag.rsplit("}", 1)[-1]


def find_child(element, name):
    return next((child for child in element if local_name(child.tag) == name), None)


def location_issue(code, **location):
    return {"code": code, **location}


def part_candidate(target, owner):
    """Resolve internal package targets; archive entries are never extracted."""
    url = urlsplit(target)
    if url.scheme or url.netloc or url.query or "\\" in url.path:
        return None
    path = url.path
    if not path:
        return owner if url.fragment else None
    absolute = path.startswith("/")
    parent = "" if absolute else posixpath.dirname(owner)
    normalized = posixpath.normpath(posixpath.join(parent, path.lstrip("/")))
    if normalized in {".", ".."} or normalized.startswith("../") or normalized.endswith("/"):
        return None
    return normalized


def existing_target(target, owner, names):
    for spelling in dict.fromkeys((target, unquote(target))):
        try:
            normalized = part_candidate(spelling, owner)
        except ValueError:
            return None
        if normalized in names:
            return normalized
    return None


def linked_part(rels):
    if rels == ROOT_RELS:
        return ""
    folder, file = posixpath.split(rels)
    base, rels_folder = posixpath.split(folder)
    if rels_folder != "_rels" or not file.removesuffix(".rels"):
        return None
    return posixpath.join(base, file.removesuffix(".rels"))


class PackageInspector:
    def __init__(self, archive):
        self.archive = archive
        self.issues = []
        entries = [info.filename for info in archive.infolist() if not info.is_dir()]
        self.names = set(entries)
        for name, occurrences in sorted(Counter(entries).items()):
            if occurrences > 1:
                self.issue("duplicate_zip_part", part=name)
        self.relationships = {}

    def issue(self, code, **location):
        self.issues.append(location_issue(code, **location))

    def xml(self, name):
        if name not in self.names:
            self.issue("missing_zip_part", part=name)
            return None
        try:
            return ET.fromstring(self.archive.read(name))
        except (ET.ParseError, RuntimeError, ValueError, OSError, zipfile.BadZipFile):
            self.issue("unreadable_xml_part", part=name)
            return None

    def check_content_types(self):
        declarations = self.xml(CONTENT_TYPES)
        if declarations is None:
            return
        if local_name(declarations.tag) != "Types":
            self.issue("invalid_content_types_root", part=CONTENT_TYPES)
            return
        overrides = set()
        defaults = set()
        for entry in declarations:
            tag = local_name(entry.tag)
            if tag not in {"Override", "Default"}:
                continue
            if not entry.get("ContentType"):
                self.issue("missing_content_type_value", part=CONTENT_TYPES)
            if tag == "Override":
                part = entry.get("PartName", "")
                name = existing_target(part, "", self.names) if part.startswith("/") else None
                if name is None:
                    self.issue("dangling_content_type_override", part=part)
                elif name in overrides:
                    self.issue("duplicate_content_type_override", part=part)
                else:
                    overrides.add(name)
            else:
                extension = entry.get("Extension", "").lower()
                if not extension or extension in defaults:
                    self.issue("invalid_content_type_default", extension=extension)
                defaults.add(extension)
        for part in sorted(self.names - overrides - {CONTENT_TYPES}):
            extension = posixpath.basename(part).rpartition(".")[2].lower()
            if extension not in defaults:
                self.issue("missing_content_type_declaration", part=part)

    def check_relationships(self):
        if ROOT_RELS not in self.names:
            self.issue("missing_zip_part", part=ROOT_RELS)
        for rels in sorted(name for name in self.names if name.endswith(".rels")):
            owner = linked_part(rels)
            if owner is None or (owner and owner not in self.names):
                self.issue("missing_relationship_source", part=rels, source=owner)
                continue
            root = self.xml(rels)
            if root is None:
                continue
            if local_name(root.tag) != "Relationships":
                self.issue("invalid_relationships_root", part=rels)
                continue
            by_id = self.relationships.setdefault(owner, {})
            for relationship in root:
                if local_name(relationship.tag) != "Relationship":
                    continue
                rel_id = relationship.get("Id")
                kind = relationship.get("Type")
                target = relationship.get("Target")
                mode = relationship.get("TargetMode", "Internal")
                if not rel_id or rel_id in by_id or not kind or not target or mode not in {"External", "Internal"}:
                    self.issue("invalid_relationship", part=rels, relationship_id=rel_id)
                    continue
                if mode == "External":
                    by_id[rel_id] = (kind, None)
                    continue
                name = existing_target(target, owner, self.names)
                if name is None:
                    self.issue("missing_internal_relationship_target", part=rels, relationship_id=rel_id, target=target)
                by_id[rel_id] = (kind, name)

    def ordered_slide_roots(self):
        offices = [
            part for kind, part in self.relationships.get("", {}).values()
            if kind.endswith("/officeDocument") and part
        ]
        if len(offices) != 1:
            self.issue("unresolved_presentation_part", part=ROOT_RELS)
            return []
        presentation = offices[0]
        root = self.xml(presentation)
        if root is None:
            return []
        if local_name(root.tag) != "presentation":
            self.issue("not_a_presentation_document", part=presentation)
            return []
        slide_ids = find_child(root, "sldIdLst")
        if slide_ids is None or not len(slide_ids):
            self.issue("no_presentation_slides", part=presentation)
            return []
        by_id = self.relationships.get(presentation, {})
        slides = []
        for page, slide_id in enumerate(slide_ids, 1):
            # The unqualified numeric 'id' differs from the relationship 'r:id'.
            reference = next(
                (value for key, value in slide_id.attrib.items() if key.endswith("}id")), None
            )
            kind, part = by_id.get(reference, ("", None))
            if not kind.endswith("/slide") or not part:
                self.issue("unresolved_slide_reference", page=page, part=presentation, relationship_id=reference)
                continue
            slide = self.xml(part)
            if slide is None:
                continue
            if local_name(slide.tag) != "sld":
                self.issue("invalid_slide_part", page=page, part=part)
                continue
            self.check_powerpoint_connectors(slide, page, part)
            slides.append((page, part, slide))
        return slides

    def check_powerpoint_connectors(self, slide, page, part):
        # Microsoft MS-OI29500 2.1.1603 permits only preset connector geometry.
        for connector in slide.iter():
            if local_name(connector.tag) != "cxnSp":
                continue
            properties = find_child(connector, "spPr")
            if properties is None or find_child(properties, "custGeom") is None:
                continue
            nonvisual = find_child(connector, "nvCxnSpPr")
            identity = find_child(nonvisual, "cNvPr") if nonvisual is not None else None
            self.issue("unsupported_powerpoint_connector_geometry", page=page, part=part,
                       object_id=identity.get("id") if identity is not None else None)

    def inspect(self):
        self.check_content_types()
        self.check_relationships()
        return self.ordered_slide_roots()


def point_size(properties, default=None):
    if properties is None or "sz" not in properties.attrib:
        return default
    try:
        return int(properties.attrib["sz"]) / 100
    except ValueError:
        return default


def typography(slide, page, minimum):
    explicit_count = 0
    unknown_count = 0
    issues = []
    for shape in slide.iter():
        if local_name(shape.tag) not in DRAWABLES:
            continue
        if any(local_name(e.tag) == "ph" and e.get("type") in FOOTER_PLACEHOLDERS for e in shape.iter()):
            continue
        object_id = next((e.get("id") for e in shape.iter() if local_name(e.tag) == "cNvPr"), None)
        small_counts = Counter()
        for paragraph in (e for e in shape.iter() if local_name(e.tag) == "p"):
            properties = find_child(paragraph, "pPr")
            default = point_size(find_child(properties, "defRPr")) if properties is not None else None
            for run in (e for e in paragraph if local_name(e.tag) in {"r", "fld"}):
                text = find_child(run, "t")
                if text is None or not (text.text or "").strip():
                    continue
                size = point_size(find_child(run, "rPr"), default)
                if size is None:
                    unknown_count += 1
                    continue
                explicit_count += 1
                if size < minimum:
                    small_counts[size] += 1
        if small_counts:
            issues.append(location_issue(
                "small_explicit_font", page=page, object_id=object_id,
                font_pt=min(small_counts), run_count=sum(small_counts.values()),
            ))
    return explicit_count, unknown_count, issues


def character_script(char):
    value = ord(char)
    # Include unified and compatibility ideographs and the Han extension planes.
    if (
        0x3400 <= value <= 0x4DBF or 0x4E00 <= value <= 0x9FFF or
        0xF900 <= value <= 0xFAFF or 0x20000 <= value <= 0x2FFFF or
        0x30000 <= value <= 0x323AF
    ):
        return "han"
    if 0x0E80 <= value <= 0x0EFF and unicodedata.category(char)[0] in {"L", "M"}:
        return "lao"
    return "alphanumeric" if char.isalnum() else None


def character_counts(text, script):
    return Counter(c for c in unicodedata.normalize("NFKC", text) if character_script(c) == script)


def slide_text(slide):
    return " ".join(
        e.text or "" for e in slide.iter()
        if local_name(e.tag) == "t" and "drawingml" in e.tag
    )


def parse_pages(value, count):
    if value is None:
        return list(range(1, count + 1))
    pages = set()
    for selection in value.split(","):
        parts = selection.strip().split("-")
        if len(parts) not in {1, 2} or any(not p.isascii() or not p.isdigit() for p in parts):
            raise ValueError("Use comma-separated page numbers or ranges, for example 1,3-5.")
        first, last = int(parts[0]), int(parts[-1])
        if first < 1 or last > count or first > last:
            raise ValueError("Page selection is outside the slide count or a range is reversed.")
        pages.update(range(first, last + 1))
    return sorted(pages)


def page_ranges(pages):
    start = end = pages[0]
    for page in pages[1:]:
        if page != end + 1:
            yield start, end
            start = page
        end = page
    yield start, end


def run_tool(tool, arguments, environment=None):
    return subprocess.run(
        [tool, *arguments], capture_output=True, encoding="utf-8", errors="replace",
        check=False, timeout=300, env=environment,
    )


def text_evidence(expected_text, actual_text, scripts):
    result = []
    for script in scripts:
        expected = character_counts(expected_text, script)
        actual = character_counts(actual_text, script)
        if not expected:
            continue
        count = sum(expected.values())
        matched = sum((expected & actual).values())
        status = "observed" if matched / count >= TEXT_RECALL_THRESHOLD else "missing_or_partial"
        result.append({
            "script": script, "source_characters": count, "matched_characters": matched, "status": status,
        })
    return result


class RenderError(Exception):
    def __init__(self, reason, **details):
        super().__init__(reason)
        self.reason = reason
        self.details = details


def fontconfig_environment(profile, font_dirs):
    environment = dict(os.environ, SAL_USE_VCLPLUGIN="svp")
    if not font_dirs:
        return environment
    if sys.platform != "darwin" and not sys.platform.startswith("linux"):
        raise RenderError("font_directories_unsupported_on_platform")
    config = ET.Element("fontconfig")
    for directory in font_dirs:
        resolved = directory.resolve()
        if not resolved.is_dir():
            raise RenderError("font_directory_unavailable", path=str(resolved))
        ET.SubElement(config, "dir").text = str(resolved)
    config_path = profile / "fonts.conf"
    cache = profile / "font-cache"
    cache.mkdir()
    ET.SubElement(config, "cachedir").text = str(cache)
    ET.ElementTree(config).write(config_path, encoding="utf-8", xml_declaration=True)
    environment["FONTCONFIG_FILE"] = str(config_path)
    return environment


def create_pdf(source, directory, soffice, font_dirs):
    with tempfile.TemporaryDirectory(prefix="pptx-qa-profile-") as profile:
        profile_path = Path(profile)
        environment = fontconfig_environment(profile_path, font_dirs)
        converted = run_tool(soffice, [
            f"-env:UserInstallation={(profile_path / 'libreoffice').as_uri()}",
            "--headless", "--convert-to",
            'pdf:impress_pdf_Export:{"ExportHiddenSlides":{"type":"boolean","value":"true"}}',
            "--outdir", str(directory), str(source),
        ], environment)
    pdf = directory / f"{source.stem}.pdf"
    if converted.returncode or not pdf.is_file() or not pdf.stat().st_size:
        raise RenderError("pdf_conversion_failed", return_code=converted.returncode)
    return pdf


def read_pdf_pages(pdf, pdftotext, expected_count):
    extracted = run_tool(pdftotext, ["-layout", "-enc", "UTF-8", str(pdf), "-"])
    if extracted.returncode or not extracted.stdout:
        raise RenderError("pdf_text_extraction_failed", return_code=extracted.returncode)
    text_pages = extracted.stdout.split("\f")
    if text_pages and not text_pages[-1].strip():
        text_pages.pop()
    if len(text_pages) != expected_count:
        raise RenderError(
            "pdf_page_count_mismatch", expected_pages=expected_count, actual_pages=len(text_pages),
        )
    return text_pages


def create_previews(pdf, directory, pages, pdftoppm):
    previews = {}
    for start, end in page_ranges(pages):
        prefix = directory / f"page-batch-{start}"
        result = run_tool(pdftoppm, [
            "-png", "-r", "120", "-f", str(start), "-l", str(end), str(pdf), str(prefix),
        ])
        if result.returncode:
            raise RenderError("page_preview_failed", pages=[start, end], return_code=result.returncode)
        for file in prefix.parent.glob(f"{prefix.name}-*.png"):
            page = int(file.stem.rpartition("-")[2])
            if start <= page <= end and file.is_file() and file.stat().st_size:
                previews[page] = str(file)
        if any(page not in previews for page in range(start, end + 1)):
            raise RenderError("missing_page_preview", pages=[start, end])
    return previews


def rendered_evidence(source, slides, pages, args):
    if args.render_dir is None:
        return {"status": "not_verified", "reason": "render_not_requested", "slides": []}
    tools = {
        name: shutil.which(getattr(args, name))
        for name in ("soffice", "pdftotext", "pdftoppm")
    }
    missing = [name for name, path in tools.items() if path is None]
    if missing:
        return {"status": "not_verified", "reason": "render_dependency_unavailable", "missing_tools": missing, "slides": []}
    report = {"status": "failed", "slides": []}
    try:
        parent = args.render_dir.resolve()
        parent.mkdir(parents=True, exist_ok=True)
        directory = Path(tempfile.mkdtemp(prefix="pptx-qa-", dir=parent))
        report["output_dir"] = str(directory)
        pdf = create_pdf(source, directory, tools["soffice"], args.font_dir)
        report["pdf"] = str(pdf)
        text_pages = read_pdf_pages(pdf, tools["pdftotext"], len(slides))
        previews = create_previews(pdf, directory, pages, tools["pdftoppm"])
    except RenderError as error:
        if error.reason == "pdf_page_count_mismatch" and any(
            slide.get("show") in {"0", "false"} for _, _, slide in slides
        ):
            return {**report, "status": "not_verified", "reason": "hidden_slide_rendering_unverified", **error.details}
        return {**report, "reason": error.reason, **error.details}
    except subprocess.TimeoutExpired:
        return {**report, "reason": "render_tool_timed_out"}
    except (OSError, ValueError):
        return {**report, "reason": "render_output_or_tool_unavailable"}
    available_scripts = set()
    incomplete = False
    for page in pages:
        native = slide_text(slides[page - 1][2])
        scripts = [script for script in ("han", "lao") if character_counts(native, script)]
        available_scripts.update(scripts)
        evidence = text_evidence(native, text_pages[page - 1], [*scripts, "alphanumeric"])
        incomplete |= any(row["status"] == "missing_or_partial" for row in evidence)
        report["slides"].append({
            "page": page, "preview": previews[page], "text_evidence": evidence,
            "text_status": "checked" if evidence else "no_native_text_to_check",
        })
    missing_scripts = sorted(set(args.script) - available_scripts)
    if incomplete:
        report.update(status="failed", reason="rendered_text_missing_or_partial")
    elif missing_scripts:
        report.update(status="not_verified", reason="requested_script_not_in_selected_native_text", missing_scripts=missing_scripts)
    elif not any(row["text_evidence"] for row in report["slides"]):
        report.update(status="not_verified", reason="no_native_text_to_check")
    else:
        report.update(status="pass", reason="rendered_text_evidence_observed")
    return report


def inspect_deck(args, source):
    report = {
        "schema_version": 1,
        "package": {"status": "failed", "slide_count": 0, "issues": []},
        "layout": {"status": "not_checked", "issues": []},
        "render": {"status": "not_verified", "reason": "package_not_ready", "slides": []},
        "visual_review": {
            "status": VISUAL_REVIEW,
            "required_checks": ["overlap", "clipping", "contrast", "readability", "diagram_semantics"],
        },
    }
    try:
        with zipfile.ZipFile(source) as archive:
            inspector = PackageInspector(archive)
            slides = inspector.inspect()
    except (OSError, RuntimeError, ValueError, zipfile.BadZipFile):
        report["package"]["issues"] = [location_issue("unreadable_pptx_package")]
        return report, 2
    report["package"] = {
        "status": "failed" if inspector.issues else "pass",
        "slide_count": len(slides),
        "issues": inspector.issues,
    }
    if inspector.issues:
        return report, 2
    try:
        pages = parse_pages(args.pages, len(slides))
    except ValueError as error:
        report["render"]["reason"] = "invalid_page_selection"
        report["render"]["detail"] = str(error)
        return report, 2
    explicit = unknown = 0
    layout_issues = []
    for page, part, slide in slides:
        if page not in pages:
            continue
        checked, inherited, findings = typography(slide, page, args.min_body_font_pt)
        explicit += checked
        unknown += inherited
        layout_issues.extend(findings)
    report["layout"] = {
        "status": "explicit_font_sizes_checked" if explicit else "no_explicit_font_sizes_to_check",
        "checked_pages": pages,
        "minimum_explicit_font_pt": args.min_body_font_pt,
        "explicit_font_runs_checked": explicit,
        "inherited_or_unspecified_font_runs": unknown,
        "issues": layout_issues,
    }
    report["render"] = rendered_evidence(source, slides, pages, args)
    code = {"failed": 2, "not_verified": 3, "pass": 0}[report["render"]["status"]]
    return report, code


def source_sha256(source):
    digest = hashlib.sha256()
    try:
        with source.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError:
        return None
    return digest.hexdigest()


def check(args):
    source = args.deck.resolve()
    before = source_sha256(source)
    report, code = inspect_deck(args, source)
    after = source_sha256(source)
    unchanged = before == after if before is not None or after is not None else None
    report["source"] = {"sha256": before, "sha256_after": after, "unchanged": unchanged}
    if unchanged is False:
        report["package"]["status"] = "failed"
        report["package"]["issues"].append(location_issue("source_changed"))
        report["render"].update(status="not_verified", reason="source_changed")
        return report, 2
    return report, code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("deck", type=Path)
    parser.add_argument("--render-dir", type=Path, help="Parent for a new evidence directory (optional).")
    parser.add_argument("--soffice", default="soffice")
    parser.add_argument("--pdftotext", default="pdftotext")
    parser.add_argument("--pdftoppm", default="pdftoppm")
    parser.add_argument("--font-dir", type=Path, action="append", default=[], help="Use an existing font directory for this render only (macOS/Linux); repeatable.")
    parser.add_argument("--pages", help="Pages to check and preview: for example, 1,3-5.")
    parser.add_argument("--script", action="append", choices=["han", "lao"], default=[], help="Require script-specific rendered text evidence; repeatable.")
    parser.add_argument("--min-body-font-pt", type=float, default=12, help="Report explicit sizes below this advisory threshold.")
    args = parser.parse_args()
    if not 0 < args.min_body_font_pt <= 100:
        parser.error("--min-body-font-pt must be greater than 0 and at most 100")
    report, code = check(args)
    print(json.dumps(report, ensure_ascii=False, separators=(",", ":")))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
