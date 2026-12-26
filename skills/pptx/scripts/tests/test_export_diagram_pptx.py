import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile


CLI = Path(__file__).resolve().parents[1] / "export_diagram_pptx.py"
NS = {
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
}


def fixture():
    return {"diagrams": [{
        "id": "review",
        "kind": "flow",
        "reader_question": "资料如何核对与移交？",
        "nodes": [
            {"id": "request", "kind": "input", "label": "接收资料"},
            {"id": "decision", "kind": "decision", "label": "资料齐备？"},
            {"id": "repair", "kind": "step", "label": "补充资料"},
            {"id": "reviewer", "kind": "review", "label": "人员复核"},
            {"id": "exit", "kind": "output", "label": "移交成果"},
        ],
        "edges": [
            {"from": "request", "to": "decision"},
            {"from": "decision", "to": "repair", "condition": "否"},
            {"from": "repair", "to": "decision", "label": "补件后再核"},
            {"from": "decision", "to": "reviewer", "condition": "是"},
            {"from": "reviewer", "to": "exit"},
        ],
    }]}


class ExportDiagramTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.plan = Path(work.name) / "diagram.json"
        self.deck = Path(work.name) / "diagram.pptx"

    def run_export(self, content):
        self.plan.write_text(json.dumps(content), encoding="utf-8")
        result = subprocess.run(
            [sys.executable, "-B", str(CLI), str(self.plan), str(self.deck)],
            capture_output=True, text=True, timeout=30, check=False,
        )
        self.assertEqual(result.stderr, "")
        return result.returncode, json.loads(result.stdout)

    def test_exports_every_edge_with_actual_editable_endpoints(self):
        plan = fixture()
        status, report = self.run_export(plan)
        self.assertEqual(status, 0, report)
        self.assertEqual(report["page_count"], 1)
        with ZipFile(self.deck) as archive:
            slide = ET.fromstring(archive.read("ppt/slides/slide1.xml"))
        ids = {
            shape.attrib["id"]: shape.attrib["name"].removeprefix("node-")
            for shape in slide.findall(".//p:sp/p:nvSpPr/p:cNvPr", NS)
            if shape.attrib.get("name", "").startswith("node-")
        }
        actual_edges = []
        for connector in slide.findall(".//p:cxnSp", NS):
            start = connector.find(".//a:stCxn", NS)
            end = connector.find(".//a:endCxn", NS)
            self.assertIsNotNone(start)
            self.assertIsNotNone(end)
            actual_edges.append((ids[start.attrib["id"]], ids[end.attrib["id"]]))
        expected = [(edge["from"], edge["to"]) for edge in plan["diagrams"][0]["edges"]]
        self.assertCountEqual(actual_edges, expected)
        self.assertIn("补件后再核", [text.text for text in slide.findall(".//a:t", NS)])

    def test_invalid_edge_leaves_no_output(self):
        plan = fixture()
        plan["diagrams"][0]["edges"][0]["to"] = "missing"
        status, report = self.run_export(plan)
        self.assertEqual(status, 2, report)
        self.assertEqual(report["code"], "invalid_diagram_plan")
        self.assertFalse(self.deck.exists())

    def test_existing_file_is_preserved(self):
        self.deck.write_bytes(b"existing contents")
        status, report = self.run_export(fixture())
        self.assertEqual(status, 2, report)
        self.assertEqual(report["code"], "output_exists")
        self.assertEqual(self.deck.read_bytes(), b"existing contents")


if __name__ == "__main__":
    unittest.main()
