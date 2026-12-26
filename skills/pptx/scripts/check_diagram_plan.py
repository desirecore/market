#!/usr/bin/env python3
"""Check an optional PPTX diagram plan without opening or modifying a presentation."""

import argparse
from collections import defaultdict, deque
import json
from pathlib import Path
import re


SCHEMA_PATH = Path(__file__).resolve().parents[1] / "references" / "diagram-plan.schema.json"
JSON_TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "integer": int,
}


def issue(issues, code, path, message):
    issues.append({"code": code, "path": path, "message": message})


def check_shape(value, schema, definitions, path, issues):
    """Apply the subset of Draft-07 used by the bundled schema."""
    if "$ref" in schema:
        schema = definitions[schema["$ref"].rsplit("/", 1)[1]]
    kind = schema["type"]
    if type(value) is not JSON_TYPES[kind]:
        issue(issues, "invalid_type", path, f"Expected {kind}.")
        return
    if "enum" in schema and value not in schema["enum"]:
        issue(issues, "invalid_choice", path, f"Expected one of {', '.join(schema['enum'])}.")
    if kind == "object":
        properties = schema["properties"]
        for name in schema.get("required", []):
            if name not in value:
                issue(issues, "required_field", f"{path}.{name}", "Field is required.")
        for name, child in value.items():
            child_path = f"{path}.{name}"
            if name in properties:
                check_shape(child, properties[name], definitions, child_path, issues)
            elif not schema.get("additionalProperties", True):
                issue(issues, "unknown_field", child_path, "Field is not part of this format.")
    elif kind == "array":
        if len(value) < schema.get("minItems", 0):
            issue(issues, "too_few_items", path, f"Expected at least {schema['minItems']} item(s).")
        for i, child in enumerate(value):
            check_shape(child, schema["items"], definitions, f"{path}[{i}]", issues)
    elif kind == "string":
        if "pattern" in schema and not re.search(schema["pattern"], value):
            issue(issues, "invalid_text", path, "Expected nonblank text or a valid identifier.")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            issue(issues, "text_too_long", path, f"Limit is {schema['maxLength']} characters.")
    elif "minimum" in schema and value < schema["minimum"]:
        issue(issues, "number_too_small", path, f"Expected a value of at least {schema['minimum']}.")


def reachable(starts, adjacency):
    visited = set(starts)
    remaining = deque(starts)
    while remaining:
        node = remaining.popleft()
        for neighbor in adjacency.get(node, ()):
            if neighbor not in visited:
                visited.add(neighbor)
                remaining.append(neighbor)
    return visited


def check_graph(diagram, path, issues):
    nodes = {}
    for i, node in enumerate(diagram["nodes"]):
        node_id = node["id"]
        if node_id in nodes:
            issue(issues, "duplicate_node", f"{path}.nodes[{i}].id", f"Node {node_id} already exists.")
        nodes[node_id] = node

    outgoing = defaultdict(list)
    incoming = defaultdict(set)
    seen = set()
    for i, edge in enumerate(diagram["edges"]):
        source, target = edge["from"], edge["to"]
        edge_path = f"{path}.edges[{i}]"
        for field, node_id in (("from", source), ("to", target)):
            if node_id not in nodes:
                issue(issues, "unknown_endpoint", f"{edge_path}.{field}", f"Unknown node ID {node_id}.")
        if source not in nodes or target not in nodes:
            continue
        condition = edge.get("condition", "").strip().casefold()
        key = (source, target, condition, edge.get("label", "").strip().casefold())
        if key in seen:
            issue(issues, "duplicate_edge", edge_path, "An edge already has these endpoints, condition and label.")
            continue
        seen.add(key)
        outgoing[source].append((target, condition))
        incoming[target].add(source)

    if diagram["kind"] == "architecture":
        if len(nodes) > 1:
            for node_id in nodes:
                if not outgoing[node_id] and not incoming[node_id]:
                    issue(issues, "isolated_node", f"{path}.nodes", f"Node {node_id} has no edges.")
        return

    entries = [node_id for node_id, node in nodes.items() if node["kind"] == "input"]
    exits = [node_id for node_id, node in nodes.items() if node["kind"] == "output" and not outgoing[node_id]]
    if not entries:
        issue(issues, "missing_input", path, "A flow needs an input node.")
    if not exits:
        issue(issues, "missing_exit", path, "A flow needs a terminal output or handoff node.")
    forward = {source: {target for target, _ in edges} for source, edges in outgoing.items()}
    from_inputs = reachable(entries, forward)
    to_outputs = reachable(exits, incoming)

    for node_id, node in nodes.items():
        if node["kind"] == "decision":
            conditions = [condition for _, condition in outgoing[node_id]]
            if "" in conditions or len(set(conditions)) != len(conditions):
                issue(issues, "ambiguous_condition", path, f"Decision {node_id} needs distinct, nonblank edge conditions.")
            if len(set(conditions)) < 2 or len(forward.get(node_id, ())) < 2:
                issue(issues, "missing_decision_paths", path, f"Decision {node_id} needs two or more distinct condition targets.")
        if entries and node_id not in from_inputs:
            issue(issues, "unreachable_node", path, f"Node {node_id} is unreachable from every input.")
        if exits and node_id not in to_outputs:
            issue(issues, "no_path_to_exit", path, f"Node {node_id} has no path to an output or handoff.")


def check_plan(plan, schema):
    issues = []
    check_shape(plan, schema, schema["definitions"], "$", issues)
    if not issues:
        seen = set()
        for i, diagram in enumerate(plan["diagrams"]):
            path = f"$.diagrams[{i}]"
            if diagram["id"] in seen:
                issue(issues, "duplicate_diagram", f"{path}.id", f"Diagram {diagram['id']} already exists.")
            seen.add(diagram["id"])
            check_graph(diagram, path, issues)
    return {
        "status": "invalid" if issues else "valid_structure",
        "issues": issues,
        "scope": "Diagram structure only. Business accuracy, sources, and slide layout were not checked.",
    }


def reject_duplicate_keys(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("A JSON object repeats a property name.")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path, help="Path to a JSON diagram plan.")
    args = parser.parse_args()
    try:
        with args.plan.open(encoding="utf-8") as source:
            plan = json.load(source, object_pairs_hook=reject_duplicate_keys)
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        result = check_plan(plan, schema)
    except (OSError, ValueError, RecursionError) as error:
        issues = []
        issue(issues, "unreadable_plan", "$", str(error))
        result = {"status": "invalid", "issues": issues}
    print(json.dumps(result, ensure_ascii=True))
    return 0 if result["status"] == "valid_structure" else 2


if __name__ == "__main__":
    raise SystemExit(main())
