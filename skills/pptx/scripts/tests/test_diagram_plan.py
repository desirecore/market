"""Regression examples for the presentation skill's optional graph inspection."""

import importlib.util
import json
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SKILL_DIR = Path(__file__).resolve().parents[2]
CHECKER = SKILL_DIR / "scripts" / "check_diagram_plan.py"
spec = importlib.util.spec_from_file_location("check_diagram_plan", CHECKER)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
schema = json.loads(module.SCHEMA_PATH.read_text(encoding="utf-8"))


def sample(locale=""):
    document = (SKILL_DIR / "references" / f"scenario-design{locale}.md").read_text(encoding="utf-8")
    return json.loads(re.search(r"```json\n(.*?)\n```", document, re.DOTALL)[1])


def check(plan):
    return module.check_plan(plan, schema)


def codes(result):
    return {item["code"] for item in result["issues"]}


class DiagramPlanTest(unittest.TestCase):
    def test_both_documented_examples_pass(self):
        for locale in ("", ".zh-CN"):
            with self.subTest(locale=locale):
                self.assertEqual(check(sample(locale))["status"], "valid_structure")

    def test_explicit_endpoints_work_independently_of_order(self):
        plan = sample()
        diagram = plan["diagrams"][0]
        diagram["nodes"].reverse()
        diagram["edges"].reverse()
        self.assertEqual(check(plan)["status"], "valid_structure")

    def test_missing_node_endpoint_and_unreachable_work(self):
        plan = sample()
        plan["diagrams"][0]["edges"][0]["to"] = "missing"
        reported = codes(check(plan))
        self.assertIn("unknown_endpoint", reported)
        self.assertIn("unreachable_node", reported)
        self.assertIn("no_path_to_exit", reported)

    def test_decision_needs_explicit_different_targets_with_distinct_conditions(self):
        plan = sample()
        diagram = plan["diagrams"][0]
        diagram["edges"][1]["condition"] = " YES "
        diagram["edges"][1]["to"] = "review"
        diagram["edges"][1]["label"] = "A separate label does not distinguish the condition"
        reported = codes(check(plan))
        self.assertIn("ambiguous_condition", reported)
        self.assertIn("missing_decision_paths", reported)

    def test_returns_need_a_path_to_an_exit(self):
        plan = sample()
        diagram = plan["diagrams"][0]
        diagram["edges"][2]["to"] = "repair"
        self.assertIn("no_path_to_exit", codes(check(plan)))

    def test_duplicate_ids_are_local_to_the_graph(self):
        plan = sample()
        same_nodes = sample()["diagrams"][0]
        same_nodes["id"] = "alternate-page"
        plan["diagrams"].append(same_nodes)
        self.assertEqual(check(plan)["status"], "valid_structure")
        same_nodes["nodes"].append(same_nodes["nodes"][0])
        same_nodes["id"] = "request-check"
        self.assertEqual(codes(check(plan)), {"duplicate_node", "duplicate_diagram"})

    def test_architecture_validates_ids_without_flow_entry_exit_rules(self):
        plan = {"diagrams": [{
            "id": "context", "kind": "architecture", "reader_question": "Where are records supplied?",
            "nodes": [
                {"id": "archive", "kind": "step", "label": "Archive"},
                {"id": "report", "kind": "step", "label": "Reporting"},
            ],
            "edges": [
                {"from": "archive", "to": "report", "label": "Records"},
                {"from": "archive", "to": "report", "label": "Record dates"},
            ],
        }]}
        self.assertEqual(check(plan)["status"], "valid_structure")
        plan["diagrams"][0]["edges"] = []
        self.assertEqual(codes(check(plan)), {"isolated_node"})

    def test_blank_ids_and_invalid_page_are_invalid(self):
        plan = sample()
        plan["diagrams"][0]["nodes"][0]["id"] = " "
        plan["diagrams"][0]["nodes"][1]["id"] = "misleading\n"
        plan["diagrams"][0]["page"] = True
        self.assertEqual(codes(check(plan)), {"invalid_text", "invalid_type"})

    def test_cli_exit_codes_and_json(self):
        with tempfile.TemporaryDirectory() as directory:
            plan = Path(directory) / "plan.json"
            plan.write_text(json.dumps(sample()), encoding="utf-8")
            good = subprocess.run([sys.executable, str(CHECKER), str(plan)], capture_output=True, text=True)
            self.assertEqual(good.returncode, 0)
            self.assertEqual(json.loads(good.stdout)["status"], "valid_structure")
            plan.write_text('{"diagrams": [], "diagrams": []}', encoding="utf-8")
            bad = subprocess.run([sys.executable, str(CHECKER), str(plan)], capture_output=True, text=True)
            self.assertEqual(bad.returncode, 2)
            self.assertEqual(codes(json.loads(bad.stdout)), {"unreadable_plan"})


if __name__ == "__main__":
    unittest.main()
