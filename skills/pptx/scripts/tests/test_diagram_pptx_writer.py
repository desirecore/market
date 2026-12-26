"""Package and native geometry regressions for the diagram writer."""

from pathlib import Path
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from diagram_pptx_writer import EMU, NS, connector_geometry, write_deck


def read_preset_points(shape_props):
    """Evaluate the straight and bent presets defined by DrawingML."""
    transform = shape_props.find("a:xfrm", NS)
    origin = transform.find("a:off", NS)
    extents = transform.find("a:ext", NS)
    left, top = (int(origin.get(axis)) for axis in ("x", "y"))
    width, height = (int(extents.get(axis)) for axis in ("cx", "cy"))
    geometry = shape_props.find("a:prstGeom", NS)
    preset = geometry.get("prst")
    points = [(0, 0)]
    if preset != "straightConnector1":
        guides = {guide.get("name"): int(guide.get("fmla").split()[1]) / 100000
                  for guide in geometry.findall("a:avLst/a:gd", NS)}
        x1 = width * guides.get("adj1", 1)
        y2 = height * guides.get("adj2", 1)
        x3 = width * guides.get("adj3", 1)
        bends = [(x1, 0), (x1, y2), (x3, y2), (x3, height)]
        points.extend(bends[:int(preset[-1]) - 1])
    points.append((width, height))
    output = []
    for x, y in points:
        x, y = x - width / 2, y - height / 2
        x = -x if transform.get("flipH") == "1" else x
        y = -y if transform.get("flipV") == "1" else y
        if transform.get("rot") == "5400000":
            x, y = -y, x
        output.append((left + width / 2 + x, top + height / 2 + y))
    return output


def layout_fixture():
    return {
        "id": "handoff", "kind": "flow", "reader_question": "材料核对完成后，如何交付？",
        "nodes": [
            {"id": "intake", "kind": "input", "label": "收取材料", "rect": [0.8, 3.0, 2.2, 0.6]},
            {"id": "check", "kind": "decision", "label": "资料齐全？", "rect": [4.0, 3.0, 2.2, 0.6],
             "evidence": "材料核对要求第2节"},
            {"id": "review", "kind": "review", "label": "人工复核", "owner": "复核人员",
             "rect": [4.0, 5.1, 2.2, 0.6]},
            {"id": "archive", "kind": "output", "label": "归档交付", "destination": "内部资料库",
             "rect": [9.0, 3.0, 2.2, 0.6]},
        ],
        "edges": [
            {"from": "intake", "to": "check", "from_port": "right", "to_port": "left",
             "points": [[3.0, 3.3], [4.0, 3.3]], "label_rect": None, "display_label": ""},
            {"from": "check", "to": "review", "from_port": "bottom", "to_port": "top",
             "condition": "待复核", "label": "补录后人工复核", "points": [[5.1, 3.6], [5.1, 5.1]],
             "label_rect": [5.25, 4.2, 0.85, 0.24], "display_label": "待复核"},
            {"from": "check", "to": "archive", "from_port": "right", "to_port": "left",
             "condition": "齐全", "points": [[6.2, 3.3], [9.0, 3.3]],
             "label_rect": [7.2, 2.9, 0.7, 0.24], "display_label": "齐全"},
            {"from": "review", "to": "archive", "from_port": "right", "to_port": "bottom",
             "points": [[6.2, 5.4], [10.1, 5.4], [10.1, 3.6]], "label_rect": None, "display_label": ""},
        ],
    }


class WriterTest(unittest.TestCase):
    def test_connectors_bind_shapes_and_preserve_path_order(self):
        fixture = layout_fixture()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "diagram.pptx"
            write_deck([fixture], path)
            with ZipFile(path) as archive:
                self.assertIsNone(archive.testzip())
                self.assertFalse(any(name.startswith("ppt/media/") for name in archive.namelist()))
                slide = ET.fromstring(archive.read("ppt/slides/slide1.xml"))

        shapes = {item.get("name"): item.get("id") for item in slide.findall(".//p:sp/p:nvSpPr/p:cNvPr", NS)}
        connectors = slide.findall(".//p:cxnSp", NS)
        self.assertEqual(len(connectors), len(fixture["edges"]))
        for edge, connector, ports in zip(fixture["edges"], connectors, [(3, 1), (2, 0), (3, 1), (3, 2)]):
            with self.subTest(edge=edge):
                source = connector.find(".//a:stCxn", NS)
                target = connector.find(".//a:endCxn", NS)
                self.assertEqual(source.get("id"), shapes[f"node-{edge['from']}"])
                self.assertEqual(target.get("id"), shapes[f"node-{edge['to']}"])
                self.assertEqual((int(source.get("idx")), int(target.get("idx"))), ports)
                self.assertEqual(connector.find(".//a:tailEnd", NS).get("type"), "triangle")
                self.assertIsNone(connector.find(".//a:custGeom", NS))
                self.assert_route(connector.find("p:spPr", NS), edge["points"])

        slide_text = [item.text for item in slide.findall(".//p:sp/p:txBody//a:t", NS)]
        self.assertIn(fixture["reader_question"], slide_text)
        self.assertIn("待复核", slide_text)

    def assert_route(self, shape_props, route):
        points = read_preset_points(shape_props)
        self.assertEqual(len(points), len(route))
        for index, ((x, y), (expected_x, expected_y)) in enumerate(zip(points, route)):
            # Rounding guide values can shift a bend by a fraction of a
            # pixel; return paths need a subpixel extent on the last axis.
            tolerance = 1 if index == 0 else 1100 if index >= len(points) - 2 else 61
            self.assertAlmostEqual(x, round(expected_x * EMU), delta=tolerance)
            self.assertAlmostEqual(y, round(expected_y * EMU), delta=tolerance)

    def test_elbow_presets_preserve_return_and_reverse_flow_routes(self):
        examples = [
            ("bentConnector3", [[8, 4], [8, 3.8], [5, 3.8], [5, 4]]),
            ("bentConnector4", [[9, 3], [9.3, 3], [9.3, 2], [11, 2], [11, 2.5]]),
            ("bentConnector5", [[7, 4], [6.3, 4], [6.3, 5], [3.2, 5], [3.2, 4], [3, 4]]),
        ]
        for preset, route in examples:
            with self.subTest(preset=preset):
                props = ET.Element("shape")
                connector_geometry(props, route)
                self.assertEqual(props.find("a:prstGeom", NS).get("prst"), preset)
                self.assert_route(props, route)

    def test_rejects_more_bends_than_powerpoint_can_store_in_one_connector(self):
        route = [[1, 1], [2, 1], [2, 2], [3, 2], [3, 3], [4, 3], [4, 4]]
        with self.assertRaisesRegex(ValueError, "between one and five segments"):
            connector_geometry(ET.Element("shape"), route)

    def test_notes_use_body_placeholder_and_retain_source_fields_per_slide(self):
        first = layout_fixture()
        second = {"id": "storage", "kind": "architecture", "reader_question": "Where are records stored?",
                  "nodes": [{"id": "vault", "kind": "step", "label": "Records vault",
                             "rect": [4.0, 3.0, 2.2, 0.6]}],
                  "edges": []}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "diagram.pptx"
            write_deck([first, second], path, font="Test Font")
            with ZipFile(path) as archive:
                notes_master = ET.fromstring(archive.read("ppt/notesMasters/notesMaster1.xml"))
                notes = ET.fromstring(archive.read("ppt/notesSlides/notesSlide1.xml"))
                next_notes = ET.fromstring(archive.read("ppt/notesSlides/notesSlide2.xml"))
                slide = ET.fromstring(archive.read("ppt/slides/slide1.xml"))

        placeholder = notes.find(".//p:sp/p:nvSpPr/p:nvPr/p:ph", NS)
        self.assertEqual(placeholder.get("type"), "body")
        self.assertIsNone(notes_master.find(".//a:r", NS))
        self.assertIsNotNone(notes_master.find(".//a:p/a:endParaRPr", NS))
        note_text = [item.text for item in notes.findall(".//p:sp/p:txBody//a:t", NS)]
        self.assertIn("evidence: 材料核对要求第2节", note_text)
        self.assertIn("owner: 复核人员", note_text)
        self.assertIn("destination: 内部资料库", note_text)
        self.assertIn("label: 补录后人工复核", note_text)
        self.assertEqual(next_notes.find(".//a:t", NS).text, "storage (architecture)")
        self.assertEqual({item.get("typeface") for item in slide.findall(".//a:ea", NS)}, {"Test Font"})

    def test_writer_is_deterministic_and_never_replaces_existing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            first = Path(directory) / "first.pptx"
            second = Path(directory) / "second.pptx"
            fixture = layout_fixture()
            write_deck([fixture], first)
            write_deck([fixture], second)
            with self.assertRaises(FileExistsError):
                write_deck([fixture], first, font="Other Font")
            self.assertEqual(first.read_bytes(), second.read_bytes())

    def test_package_includes_presentation_properties_and_independent_notes_theme(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "diagram.pptx"
            write_deck([layout_fixture()], path)
            with ZipFile(path) as archive:
                presentation_rels = ET.fromstring(archive.read("ppt/_rels/presentation.xml.rels"))
                notes_master_rels = ET.fromstring(archive.read("ppt/notesMasters/_rels/notesMaster1.xml.rels"))
                content_types = ET.fromstring(archive.read("[Content_Types].xml"))
                properties = ET.fromstring(archive.read("ppt/presProps.xml"))

        targets = {item.get("Type").rsplit("/", 1)[-1]: item.get("Target") for item in presentation_rels}
        self.assertEqual(targets["presProps"], "presProps.xml")
        self.assertEqual(targets["theme"], "theme/theme1.xml")
        self.assertEqual(notes_master_rels[0].get("Target"), "../theme/theme2.xml")
        self.assertEqual(properties.tag, f"{{{NS['p']}}}presentationPr")
        overrides = {item.get("PartName"): item.get("ContentType") for item in content_types}
        self.assertEqual(overrides["/ppt/presProps.xml"],
                         "application/vnd.openxmlformats-officedocument.presentationml.presProps+xml")
        self.assertEqual(overrides["/ppt/theme/theme2.xml"], overrides["/ppt/theme/theme1.xml"])

    def test_invalid_xml_text_is_rejected_before_creating_output(self):
        fixture = layout_fixture()
        fixture["nodes"][0]["evidence"] = "Section\x00two"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "diagram.pptx"
            with self.assertRaisesRegex(ValueError, "XML cannot encode"):
                write_deck([fixture], path)
            self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
