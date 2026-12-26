from pathlib import Path
import sys
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from diagram_layout import layout_diagram


def node(node_id, kind, label):
    return {"id": node_id, "kind": kind, "label": label}


def edge(source, target, **caption):
    return {"from": source, "to": target, **caption}


def review_flow():
    return {
        "id": "request-review",
        "kind": "flow",
        "page": 4,
        "reader_question": "申请如何完成复核和移交？",
        "nodes": [
            node("request", "input", "接收申请"),
            node("fields", "step", "提取关键字段"),
            node("complete", "decision", "材料是否齐备？"),
            node("repair", "step", "补齐材料"),
            node("check", "step", "核对材料"),
            node("consistent", "decision", "字段是否一致？"),
            node("discrepancy", "step", "记录差异"),
            node("summary", "step", "形成复核摘要"),
            node("review", "review", "人工确认"),
            node("handoff", "output", "移交正式结果"),
        ],
        "edges": [
            edge("request", "fields"),
            edge("fields", "complete"),
            edge("complete", "repair", condition="否：申请材料不全"),
            edge("repair", "fields", label="补齐后重新提取"),
            edge("complete", "check", condition="是：材料齐备"),
            edge("check", "consistent"),
            edge("consistent", "discrepancy", condition="有差异"),
            edge("consistent", "summary", condition="无差异"),
            edge("discrepancy", "summary"),
            edge("summary", "review"),
            edge("review", "handoff"),
        ],
    }


def centi_inches(values):
    return [round(value * 100) for value in values]


def midpoint(rect, port):
    x, y, w, h = rect
    return {
        "top": [x + w / 2, y],
        "left": [x, y + h / 2],
        "bottom": [x + w / 2, y + h],
        "right": [x + w, y + h / 2],
    }[port]


def direction(a, b):
    return ((b[0] > a[0]) - (b[0] < a[0]), (b[1] > a[1]) - (b[1] < a[1]))


PORT_DIRECTION = {"top": (0, -1), "left": (-1, 0), "bottom": (0, 1), "right": (1, 0)}


def covers(segment, rect):
    (ax, ay), (bx, by) = segment
    x, y, w, h = rect
    if ay == by:
        return y < ay < y + h and min(ax, bx) < x + w and max(ax, bx) > x
    return x < ax < x + w and min(ay, by) < y + h and max(ay, by) > y


def overlaps(a, b):
    x, y, w, h = a
    u, v, uw, vh = b
    return x < u + uw and x + w > u and y < v + vh and y + h > v


def collinear_overlap(a, b, c, d):
    horizontal = a[1] == b[1]
    dim = 0 if horizontal else 1
    if horizontal != (c[1] == d[1]) or a[1 - dim] != c[1 - dim]:
        return 0
    length = max(0, min(max(a[dim], b[dim]), max(c[dim], d[dim]))
                 - max(min(a[dim], b[dim]), min(c[dim], d[dim])))
    return length if (b[dim] - a[dim]) * (d[dim] - c[dim]) > 0 else -length


class DiagramLayoutTest(unittest.TestCase):
    def assert_inside_content(self, rect):
        x, y, w, h = rect
        self.assertGreaterEqual(x, 40)
        self.assertGreaterEqual(y, 170)
        self.assertLessEqual(x + w, 1293)
        self.assertLessEqual(y + h, 699)

    def assert_geometry(self, diagram, result):
        boxes = {item["id"]: centi_inches(item["rect"]) for item in result["nodes"]}
        self.assertEqual(list(boxes), [item["id"] for item in diagram["nodes"]])
        for rect in boxes.values():
            self.assert_inside_content(rect)

        segments, labels = [], []
        self.assertEqual(len(diagram["edges"]), len(result["edges"]))
        for expected, actual in zip(diagram["edges"], result["edges"]):
            self.assertEqual(expected, {field: actual[field] for field in expected})
            points = [centi_inches(point) for point in actual["points"]]
            self.assertGreaterEqual(len(points), 2)
            self.assertLessEqual(len(points), 6, "PowerPoint's presets support up to five segments")
            self.assertEqual(points[0], midpoint(boxes[actual["from"]], actual["from_port"]))
            self.assertEqual(points[-1], midpoint(boxes[actual["to"]], actual["to_port"]))
            self.assertEqual(direction(points[0], points[1]), PORT_DIRECTION[actual["from_port"]])
            self.assertEqual(direction(points[-1], points[-2]), PORT_DIRECTION[actual["to_port"]])
            self.assertNotEqual(points[0], points[-1])
            for a, b in zip(points, points[1:]):
                self.assert_inside_content([*a, 0, 0])
                self.assert_inside_content([*b, 0, 0])
                self.assertNotEqual(a, b)
                self.assertTrue(a[0] == b[0] or a[1] == b[1])
                self.assertFalse(any(covers((a, b), rect) for rect in boxes.values()))
                for c, d in segments:
                    shared = collinear_overlap(a, b, c, d)
                    self.assertGreaterEqual(shared, 0, "Opposing arrows cannot share a segment")
                    self.assertLessEqual(shared, 16, "Only the short port stem may be shared")
                segments.append((a, b))
            caption = expected.get("condition") or expected.get("label") or ""
            self.assertEqual(actual["display_label"], caption)
            if caption:
                rect = centi_inches(actual["label_rect"])
                self.assert_inside_content(rect)
                self.assertFalse(any(overlaps(rect, other) for other in [*boxes.values(), *labels]))
                labels.append(rect)
            else:
                self.assertIsNone(actual["label_rect"])
        for rect in labels:
            self.assertFalse(any(covers(segment, rect) for segment in segments))

    def test_ten_node_flow_preserves_branch_and_retry_geometry(self):
        diagram = review_flow()
        result = layout_diagram(diagram)
        self.assertEqual(result, layout_diagram(diagram))
        self.assertEqual(result["page"], 4)
        self.assert_geometry(diagram, result)

    def test_architecture_supports_simultaneous_forward_and_return_connections(self):
        diagram = {
            "id": "service",
            "kind": "architecture",
            "reader_question": "数据怎样交换？",
            "nodes": [
                node("portal", "step", "服务入口"),
                node("processor", "step", "处理服务"),
                node("database", "step", "数据存储"),
            ],
            "edges": [
                edge("portal", "processor", label="提交请求"),
                edge("processor", "portal", label="返回结果"),
                edge("processor", "database"),
                edge("processor", "processor", label="后台检查"),
            ],
        }
        result = layout_diagram(diagram)
        self.assert_geometry(diagram, result)
        forward, reverse = result["edges"][:2]
        self.assertNotEqual(forward["points"], list(reversed(reverse["points"])))

    def test_parallel_relationships_keep_independent_connectors_and_labels(self):
        diagram = {
            "id": "events",
            "kind": "architecture",
            "reader_question": "系统如何接收和处理事件？",
            "nodes": [node("entry", "step", "事件入口"), node("processor", "step", "处理服务")],
            "edges": [
                edge("entry", "processor", label="接收实时请求"),
                edge("entry", "processor", label="接收批量请求"),
                edge("processor", "entry", label="返回结果"),
            ],
        }
        result = layout_diagram(diagram)
        self.assert_geometry(diagram, result)
        self.assertEqual(len({tuple(map(tuple, item["points"])) for item in result["edges"]}), 3)

    def test_crowded_handoff_uses_a_path_that_fits_a_connector_preset(self):
        handoffs = [(0, 4), (5, 2), (6, 3), (2, 6)]
        diagram = {
            "id": "team-handoff",
            "kind": "architecture",
            "reader_question": "How does each team hand off a result?",
            "nodes": [node(str(i), "step", f"Team {i}") for i in range(8)],
            "edges": [edge(str(i), str(i + 1)) for i in range(7)] + [
                edge(str(source), str(target), label=f"Handoff {i}")
                for i, (source, target) in enumerate(handoffs)
            ],
        }
        self.assert_geometry(diagram, layout_diagram(diagram))

    def test_large_diagram_has_actionable_diagnostic(self):
        diagram = review_flow()
        diagram["kind"] = "architecture"
        current = "handoff"
        for i in range(7):
            next_node = f"step-{i}"
            diagram["nodes"].append(node(next_node, "step", f"Review {i}"))
            diagram["edges"].append(edge(current, next_node))
            current = next_node
        with self.assertRaisesRegex(ValueError, "Split it across slides"):
            layout_diagram(diagram)

    def test_oversize_caption_has_actionable_diagnostic(self):
        diagram = review_flow()
        diagram["edges"][2]["condition"] = "申请材料不全" * 100
        with self.assertRaisesRegex(ValueError, "Shorten the label or split the diagram"):
            layout_diagram(diagram)

    def test_oversize_title_has_actionable_diagnostic(self):
        diagram = review_flow()
        diagram["reader_question"] *= 10
        with self.assertRaisesRegex(ValueError, "Shorten the reader question"):
            layout_diagram(diagram)


if __name__ == "__main__":
    unittest.main()
