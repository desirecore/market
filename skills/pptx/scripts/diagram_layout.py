"""Deterministic layout for small presentation diagrams.

Coordinates are routed on a centi-inch grid and returned in inches. The
layout is deliberately separate from serialization and from business checks.
"""

from collections import defaultdict
from heapq import heappop, heappush
from itertools import count
from math import ceil
from unicodedata import combining, east_asian_width


# Reserve clear space for the slide header, footer and outer routing channels.
LEFT, TOP, RIGHT, BOTTOM = 40, 170, 1293, 699
BOX_LEFT, BOX_TOP, BOX_RIGHT, BOX_BOTTOM = 65, 207, 1268, 666
COLUMN_GAP = 78
PORTS = ("top", "left", "bottom", "right")
DIRECTIONS = ((0, -1), (-1, 0), (0, 1), (1, 0))
STUB = 16
CLEARANCE = 9
LABEL_HEIGHT = 24
MAX_NODES = 16
MAX_EDGES = 32
# Native PowerPoint elbow connector presets can express up to five segments.
MAX_CONNECTOR_SEGMENTS = 5


def inflate(rect, padding):
    x, y, width, height = rect
    return x - padding, y - padding, width + 2 * padding, height + 2 * padding


def contains(rect, point):
    x, y, width, height = rect
    px, py = point
    return x < px < x + width and y < py < y + height


def overlap(a1, a2, b1, b2):
    a1, a2 = sorted((a1, a2))
    b1, b2 = sorted((b1, b2))
    return max(0, min(a2, b2) - max(a1, b1))


def intersects_rect(a, b):
    x, y, w, h = a
    u, v, s, t = b
    return bool(overlap(x, x + w, u, u + s) and overlap(y, y + h, v, v + t))


def hits_rect(a, b, rect):
    x, y, width, height = rect
    if a[1] == b[1]:
        return y < a[1] < y + height and bool(overlap(a[0], b[0], x, x + width))
    return x < a[0] < x + width and bool(overlap(a[1], b[1], y, y + height))


def port_points(box, port):
    x, y, w, h = box
    mid_x, mid_y = x + w // 2, y + h // 2
    if port == "top":
        return (mid_x, y), (mid_x, y - STUB)
    if port == "left":
        return (x, mid_y), (x - STUB, mid_y)
    if port == "bottom":
        return (mid_x, y + h), (mid_x, y + h + STUB)
    return (x + w, mid_y), (x + w + STUB, mid_y)


def display_units(value):
    return sum(1.0 if east_asian_width(c) in {"W", "F", "A"} or c in "MWmw@%" else 0.62
               for c in value if not combining(c))


def line_count(value, units_per_line):
    return sum(max(1, ceil(display_units(line) / units_per_line)) for line in value.splitlines())


def ranks(diagram):
    nodes = diagram["nodes"]
    by_id = {node["id"]: i for i, node in enumerate(nodes)}
    outgoing = defaultdict(list)
    for edge in diagram["edges"]:
        outgoing[edge["from"]].append(edge["to"])
    visiting, visited = set(), set()
    forward = defaultdict(list)
    indegree = dict.fromkeys(by_id, 0)

    # Drop DFS back edges for placement only. The router still sees every
    # original relationship, including return paths and self-loops.
    def visit(node):
        visiting.add(node)
        for other in sorted(set(outgoing[node]), key=by_id.get):
            if other in visiting:
                continue
            forward[node].append(other)
            indegree[other] += 1
            if other not in visited:
                visit(other)
        visiting.remove(node)
        visited.add(node)

    for node in sorted(nodes, key=lambda n: (n["kind"] != "input", by_id[n["id"]])):
        if node["id"] not in visited:
            visit(node["id"])

    ready = [(i, node) for node, i in by_id.items() if indegree[node] == 0]
    ready.sort()
    level = dict.fromkeys(by_id, 0)
    groups = defaultdict(list)
    while ready:
        _, node = heappop(ready)
        groups[level[node]].append(node)
        for other in forward[node]:
            level[other] = max(level[other], level[node] + 1)
            indegree[other] -= 1
            if indegree[other] == 0:
                heappush(ready, (by_id[other], other))
    return [groups[i] for i in sorted(groups)]


def place_nodes(diagram):
    groups = ranks(diagram)
    layered = len(groups) <= 4 and max(map(len, groups)) <= 4
    if layered:
        columns, rows = len(groups), max(map(len, groups))
    else:
        order = [node for group in groups for node in group]
        columns, rows = min(4, len(order)), (len(order) + 3) // 4
    width = min(318, (BOX_RIGHT - BOX_LEFT - (columns - 1) * COLUMN_GAP) // columns)
    width -= width % 2
    height = 86
    pitch_x = width + COLUMN_GAP
    pitch_y = min(150, (BOX_BOTTOM - BOX_TOP - height) // max(1, rows - 1))
    initial_x = (BOX_LEFT + BOX_RIGHT - width - (columns - 1) * pitch_x) // 2
    initial_y = (BOX_TOP + BOX_BOTTOM - height - (rows - 1) * pitch_y) // 2
    if layered:
        return {
            node: (initial_x + col * pitch_x, initial_y + row * pitch_y + (rows - len(group)) * pitch_y // 2, width, height)
            for col, group in enumerate(groups)
            for row, node in enumerate(group)
        }
    boxes = {}
    for index, node in enumerate(order):
        row, col = divmod(index, columns)
        if row % 2:
            col = columns - 1 - col
        boxes[node] = initial_x + col * pitch_x, initial_y + row * pitch_y, width, height
    return boxes


def segment_penalty(a, b, used, shared_stub=False):
    horizontal = a[1] == b[1]
    penalty = 0
    for c, d in used:
        previous_horizontal = c[1] == d[1]
        if horizontal == previous_horizontal:
            axis = 0 if horizontal else 1
            distance = abs(a[1 - axis] - c[1 - axis])
            shared_length = overlap(a[axis], b[axis], c[axis], d[axis])
            if not distance and shared_length:
                if not shared_stub or (b[axis] - a[axis]) * (d[axis] - c[axis]) < 0:
                    return None
                penalty += 100
            if distance <= 8:
                penalty += 4 * shared_length
        else:
            h1, h2, v1, v2 = (a, b, c, d) if horizontal else (c, d, a, b)
            if (min(h1[0], h2[0]) < v1[0] <= max(h1[0], h2[0])
                    and min(v1[1], v2[1]) < h1[1] <= max(v1[1], v2[1])):
                penalty += 24
    return penalty


def axis_of(a, b):
    return 0 if a[1] == b[1] else 1


def simplify(points):
    cleaned = []
    for p in points:
        if cleaned and cleaned[-1] == p:
            continue
        if len(cleaned) > 1 and axis_of(cleaned[-2], cleaned[-1]) == axis_of(cleaned[-1], p):
            cleaned.pop()
        cleaned.append(p)
    return cleaned


def port_penalty(port, other, origin):
    dx, dy = (other[i] - origin[i] for i in (0, 1))
    if abs(dx) >= abs(dy):
        preferred, opposite = ("right", "left") if dx >= 0 else ("left", "right")
    else:
        preferred, opposite = ("bottom", "top") if dy >= 0 else ("top", "bottom")
    return 0 if port == preferred else 72 if port == opposite else 28


def make_grid(boxes, obstacles):
    xs, ys = {LEFT + 3, RIGHT - 3}, {TOP + 3, BOTTOM - 3}
    for node in boxes.values():
        for port in PORTS:
            _, (x, y) = port_points(node, port)
            xs.add(x)
            ys.add(y)
    for x, y, w, h in obstacles:
        xs.update((x, x + w, x - 11, x + w + 11))
        ys.update((y, y + h, y - 11, y + h + 11))
    xs = sorted(x for x in xs if LEFT + 3 <= x <= RIGHT - 3)
    ys = sorted(y for y in ys if TOP + 3 <= y <= BOTTOM - 3)
    return xs, ys


def route(source, target, boxes, label_rects, used, blocked_source_port=None, blocked_target_port=None,
          shared_stubs=False):
    label_obstacles = [inflate(rect, 4) for rect in label_rects]
    obstacles = [inflate(rect, CLEARANCE) for rect in boxes.values()]
    obstacles.extend(label_obstacles)
    xs, ys = make_grid(boxes, obstacles)
    xt, yt = {x: i for i, x in enumerate(xs)}, {y: i for i, y in enumerate(ys)}

    source_ports = {p: port_points(boxes[source], p) for p in PORTS}
    target_ports = {p: port_points(boxes[target], p) for p in PORTS}

    def port_cost(anchor, stub, outgoing):
        if (stub[0] not in xt or stub[1] not in yt
                or any(contains(rect, stub) for rect in obstacles)
                or any(hits_rect(anchor, stub, rect) for rect in label_obstacles)):
            return None
        start, end = (anchor, stub) if outgoing else (stub, anchor)
        return segment_penalty(start, end, used, shared_stub=shared_stubs)

    goals = {}
    for p, (anchor, stub) in target_ports.items():
        if p == blocked_target_port:
            continue
        penalty = port_cost(anchor, stub, outgoing=False)
        if penalty is not None:
            goals[stub] = p, (PORTS.index(p) + 2) % len(PORTS), penalty
    if not goals:
        return None
    source_center = port_points(boxes[source], "top")[0]
    target_center = port_points(boxes[target], "top")[0]
    sequence = count()
    queue, best, parent, costs = [], {}, {}, {}
    for p, (anchor, stub) in source_ports.items():
        if p == blocked_source_port:
            continue
        penalty = port_cost(anchor, stub, outgoing=True)
        if penalty is None:
            continue
        state = (stub, PORTS.index(p), 1, p)
        initial = port_penalty(p, target_center, source_center) + penalty
        best[state] = initial
        heappush(queue, (initial, next(sequence), state))

    winner, winner_cost, terminal = None, float("inf"), None
    while queue:
        cost, _, state = heappop(queue)
        if cost >= winner_cost:
            break
        if cost != best[state]:
            continue
        point, direction, segments, original_port = state
        if point in goals:
            end_port, end_direction, penalty = goals[point]
            turns = int(end_direction != direction)
            if ((source != target or end_port != original_port)
                    and (end_direction + 2) % len(PORTS) != direction
                    and segments + turns <= MAX_CONNECTOR_SEGMENTS):
                total = cost + port_penalty(end_port, source_center, target_center)
                total += penalty + 18 * turns
                if total < winner_cost:
                    winner, winner_cost, terminal = state, total, end_port
        x, y = point
        i, j = xt[x], yt[y]
        for next_direction, (dx, dy) in enumerate(DIRECTIONS):
            turns = int(next_direction != direction)
            if (direction + 2) % len(PORTS) == next_direction or segments + turns > MAX_CONNECTOR_SEGMENTS:
                continue
            a, b = i + dx, j + dy
            if not (0 <= a < len(xs) and 0 <= b < len(ys)):
                continue
            nxt = (xs[a], ys[b])
            key = tuple(sorted((point, nxt)))
            if key not in costs:
                if any(hits_rect(point, nxt, rect) for rect in obstacles):
                    costs[key] = None
                else:
                    penalty = segment_penalty(point, nxt, used)
                    costs[key] = None if penalty is None else abs(nxt[0] - x) + abs(nxt[1] - y) + penalty
            step_cost = costs[key]
            if step_cost is None:
                continue
            next_state = (nxt, next_direction, segments + turns, original_port)
            next_cost = cost + step_cost + 18 * turns
            if next_cost < best.get(next_state, float("inf")):
                best[next_state] = next_cost
                parent[next_state] = state
                heappush(queue, (next_cost, next(sequence), next_state))
    if winner is None:
        return None
    original_port = winner[3]
    backwards = [target_ports[terminal][0], winner[0]]
    while winner in parent:
        winner = parent[winner]
        backwards.append(winner[0])
    backwards.append(source_ports[original_port][0])
    points = simplify(list(reversed(backwards)))
    return winner_cost, original_port, terminal, points


def place_label(label, points, obstacles, used):
    width = max(34, round(display_units(label) * 11 * 100 / 72 + 13))
    height = LABEL_HEIGHT
    segments = list(zip(points, points[1:]))
    candidates = []
    for a, b in segments:
        segment_length = abs(a[0] - b[0]) + abs(a[1] - b[1])
        if segment_length < 14:
            continue
        if a[1] == b[1]:
            left, right = sorted((a[0], b[0]))
            offsets = [(left + right - width) // 2, left, right - width]
            for x in offsets:
                candidates.extend((x, y, width, height) for y in (a[1] - height - 4, a[1] + 4))
        else:
            top, bottom = sorted((a[1], b[1]))
            offsets = [(top + bottom - height) // 2, top, bottom - height]
            for y in offsets:
                candidates.extend((x, y, width, height) for x in (a[0] + 5, a[0] - width - 5))
    for rect in candidates:
        x, y, w, h = rect
        if x < LEFT or y < TOP or x + w > RIGHT or y + h > BOTTOM:
            continue
        padding = inflate(rect, 2)
        if not any(intersects_rect(padding, other) for other in obstacles) and not any(
            hits_rect(a, b, padding) for a, b in used + segments
        ):
            return rect
    return None


def route_with_label(source, target, label, boxes, labels, used):
    shortest = route(source, target, boxes, labels, used)
    shared_stubs = shortest is None
    if shared_stubs:
        # A hub can exhaust its four ports. Allow only its short common stem
        # in the same direction. All runs beyond that stem stay distinct.
        shortest = route(source, target, boxes, labels, used, shared_stubs=True)
    if shortest is None:
        raise ValueError(f"Edge {source!r} to {target!r} cannot fit an editable connector of up to "
                         f"{MAX_CONNECTOR_SEGMENTS} segments. Split the diagram across slides.")
    _, start, finish, points = shortest
    if not label:
        return start, finish, points, None
    obstacles = list(boxes.values()) + labels
    rect = place_label(label, points, obstacles, used)
    if rect is not None:
        return start, finish, points, rect

    # The shortest connector may only cross the small space between two box
    # faces. Try approaching a different face to make room for a caption.
    alternatives = []
    for source_port, target_port in ((start, None), (None, finish), (start, finish)):
        candidate = route(source, target, boxes, labels, used, source_port, target_port, shared_stubs=shared_stubs)
        if candidate is not None:
            alternatives.append(candidate)
    for _, new_start, new_finish, new_points in sorted(alternatives):
        rect = place_label(label, new_points, obstacles, used)
        if rect is not None:
            return new_start, new_finish, new_points, rect
    raise ValueError(f"Edge {source!r} to {target!r} cannot fit its label. Shorten the label or split the diagram.")


def inches(values):
    return [value / 100 for value in values]


def layout_diagram(diagram):
    """Return drawable boxes, connector ports and label positions in inches."""
    if len(diagram["nodes"]) > MAX_NODES or len(diagram["edges"]) > MAX_EDGES:
        raise ValueError(f"Diagram {diagram['id']!r} exceeds {MAX_NODES} nodes or {MAX_EDGES} edges. Split it across slides.")
    # The writer reserves space for a two-line header.
    if line_count(diagram["reader_question"], 27) > 2:
        raise ValueError(f"Diagram heading {diagram['id']!r} cannot fit in two lines. Shorten the reader question.")
    boxes = place_nodes(diagram)
    nodes = []
    for node in diagram["nodes"]:
        rect = boxes[node["id"]]
        # Three lines at 13 pt fit the box. Prefer a useful short label over
        # hard-wrapping a prose paragraph into an unreadable block.
        available_units = (rect[2] - 20) / (13 * 100 / 72)
        if line_count(node["label"], available_units) > 3:
            raise ValueError(f"Node label {node['id']!r} cannot fit in three lines. Shorten it and move detail to speaker notes.")
        nodes.append({**node, "rect": inches(rect)})
    laid_out = {}
    used, labels = [], []
    order = sorted(enumerate(diagram["edges"]), key=lambda item: (not bool(item[1].get("condition") or item[1].get("label")), item[0]))
    for index, edge in order:
        source, target = edge["from"], edge["to"]
        label = (edge.get("condition") or edge.get("label") or "").strip()
        if len(label.splitlines()) > 1:
            raise ValueError(f"Edge {source!r} to {target!r} needs a one-line label.")
        start, finish, points, label_rect = route_with_label(source, target, label, boxes, labels, used)
        if label_rect:
            labels.append(label_rect)
        used.extend(zip(points, points[1:]))
        laid_out[index] = {
            **edge, "from_port": start, "to_port": finish,
            "points": [inches(point) for point in points],
            "label_rect": inches(label_rect) if label_rect else None,
            "display_label": label,
        }
    return {
        "id": diagram["id"], "kind": diagram["kind"], "reader_question": diagram["reader_question"],
        **({"page": diagram["page"]} if "page" in diagram else {}),
        "nodes": nodes, "edges": [laid_out[i] for i in range(len(laid_out))],
    }
