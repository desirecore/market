#!/usr/bin/env python3
"""Export a checked diagram plan as editable PowerPoint pages."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile

from check_diagram_plan import SCHEMA_PATH, check_plan, reject_duplicate_keys
from diagram_layout import layout_diagram
from diagram_pptx_writer import write_deck


MAX_PLAN_BYTES = 1024 * 1024
MAX_PAGES = 40


def report_error(code, message, **details):
    return {"status": "failed", "code": code, "message": message, **details}


def export(plan_path, output_path, font="Arial"):
    if output_path.suffix.lower() != ".pptx":
        return report_error("invalid_output", "Use a .pptx output filename.")
    if not output_path.parent.is_dir():
        return report_error("invalid_output", "Choose an existing output directory.")
    if os.path.lexists(output_path):
        return report_error("output_exists", "Choose a new output filename.")
    font = font.strip()
    if not font or len(font) > 80 or not font.isprintable():
        return report_error("invalid_font", "Use a nonblank local font family name of at most 80 characters.")

    try:
        with plan_path.open("rb") as source:
            plan_bytes = source.read(MAX_PLAN_BYTES + 1)
        if len(plan_bytes) > MAX_PLAN_BYTES:
            return report_error("input_too_large", "Split the diagram plan into smaller files.")
        plan = json.loads(plan_bytes.decode("utf-8-sig"), object_pairs_hook=reject_duplicate_keys)
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        result = check_plan(plan, schema)
    except (OSError, ValueError, RecursionError) as error:
        return report_error("unreadable_plan", str(error))
    if result["status"] != "valid_structure":
        issues = result["issues"]
        return report_error("invalid_diagram_plan", "Fix the graph issues before exporting.",
                            issue_count=len(issues), issues=issues[:20])
    if len(plan["diagrams"]) > MAX_PAGES:
        return report_error("too_many_diagrams", f"Export at most {MAX_PAGES} diagrams at a time.")

    slides = []
    for diagram in plan["diagrams"]:
        try:
            slides.append(layout_diagram(diagram))
        except ValueError as error:
            return report_error("diagram_does_not_fit", str(error), diagram_id=diagram["id"])

    try:
        with tempfile.TemporaryDirectory(prefix=".diagram-export-", dir=output_path.parent) as directory:
            candidate = Path(directory) / "diagram.pptx"
            write_deck(slides, candidate, font=font)
            with candidate.open("rb") as artifact:
                digest = hashlib.sha256(artifact.read()).hexdigest()
            # Publish only a complete package; a concurrently created name wins.
            os.link(candidate, output_path)
    except FileExistsError:
        return report_error("output_exists", "Choose a new output filename.")
    except (OSError, ValueError) as error:
        return report_error("export_failed", str(error))

    return {
        "status": "exported",
        "path": str(output_path.absolute()),
        "sha256": digest,
        "plan_sha256": hashlib.sha256(plan_bytes).hexdigest(),
        "page_count": len(slides),
        "pages": [
            {"page": index, "diagram_id": slide["id"], "nodes": len(slide["nodes"]), "connectors": len(slide["edges"])}
            for index, slide in enumerate(slides, 1)
        ],
        "visual_review": "not_verified",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path, help="Existing diagram plan JSON.")
    parser.add_argument("output", type=Path, help="New .pptx file in an existing directory.")
    parser.add_argument("--font", default="Arial", help="Installed font family for editable text.")
    args = parser.parse_args()
    report = export(args.plan, args.output, args.font)
    print(json.dumps(report, ensure_ascii=True, separators=(",", ":")))
    return 0 if report["status"] == "exported" else 2


if __name__ == "__main__":
    raise SystemExit(main())
