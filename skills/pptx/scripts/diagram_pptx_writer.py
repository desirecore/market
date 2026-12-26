"""Write a laid-out diagram plan to an editable PowerPoint package."""

from pathlib import Path
import xml.etree.ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


NS = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}
OPC = "http://schemas.openxmlformats.org/package/2006"
for prefix, uri in NS.items():
    ET.register_namespace(prefix, uri)

EMU = 914400
SLIDE_SIZE = (12192000, 6858000)
NOTE_SIZE = (6858000, 9144000)
# ECMA-376 DrawingML preset roundRect: top, left, bottom, right.
PORT_INDEX = {"top": 0, "left": 1, "bottom": 2, "right": 3}
# A return along one axis can have zero displacement on that axis. A
# subpixel extent gives the corresponding preset adjustment a denominator
# without overflowing its signed 32-bit guide value on a widescreen slide.
RETURN_AXIS_EMU = 1024

INK = "142D46"
PAPER = "FFFFFF"
TEAL = "196867"
AMBER = "8D512A"
BLUE = "255888"
NODE_STYLE = {
    "input": ("E9F2FA", "9CBAD5", BLUE),
    "step": ("F0F5FA", "B1C6D9", INK),
    "decision": ("FFF3E8", "D7A777", AMBER),
    "review": ("ECF6F4", "9DBFBC", TEAL),
    "output": (INK, INK, PAPER),
}
COLOR_MAP = {
    "bg1": "lt1", "tx1": "dk1", "bg2": "lt2", "tx2": "dk2",
    **{f"accent{i}": f"accent{i}" for i in range(1, 7)},
    "hlink": "hlink", "folHlink": "folHlink",
}


def qname(name):
    prefix, local = name.split(":")
    return f"{{{NS[prefix]}}}{local}"


def element(tag, parent=None, **attrs):
    node = ET.Element(qname(tag), {key: str(value) for key, value in attrs.items()})
    if parent is not None:
        parent.append(node)
    return node


def transform(parent, rect):
    x, y, width, height = (round(value * EMU) for value in rect)
    position = element("a:xfrm", parent)
    element("a:off", position, x=x, y=y)
    element("a:ext", position, cx=max(width, 1), cy=max(height, 1))


def solid_fill(parent, color):
    element("a:srgbClr", element("a:solidFill", parent), val=color)


def line_style(parent, color=None, width=1, arrow=False):
    line = element("a:ln", parent, w=round(width * 12700))
    if color:
        solid_fill(line, color)
    else:
        element("a:noFill", line)
    if arrow:
        element("a:tailEnd", line, type="triangle", w="sm", len="sm")
    return line


def text_body(shape, paragraphs, font, size, color, *, align="ctr", anchor="ctr",
              padding=0, bold=False):
    body = element("p:txBody", shape)
    side = round(padding * EMU)
    body_pr = element("a:bodyPr", body, anchor=anchor, wrap="square",
                      lIns=side, rIns=side, tIns=0, bIns=0)
    element("a:noAutofit", body_pr)
    element("a:lstStyle", body)
    for text in paragraphs:
        paragraph = element("a:p", body)
        element("a:pPr", paragraph, algn=align)
        if not text:
            element("a:endParaRPr", paragraph, sz=round(size * 100))
            continue
        run = element("a:r", paragraph)
        props = element("a:rPr", run, sz=round(size * 100), b=int(bold), dirty=0)
        solid_fill(props, color)
        for base in ("latin", "ea", "cs"):
            element(f"a:{base}", props, typeface=font)
        element("a:t", run).text = text


def shape(tree, identifier, name, rect, *, preset="rect", fill=None, stroke=None,
          textbox=False, note=False):
    node = element("p:sp", tree)
    visual = element("p:nvSpPr", node)
    element("p:cNvPr", visual, id=identifier, name=name)
    shape_props = element("p:cNvSpPr", visual)
    if textbox:
        shape_props.set("txBox", "1")
    app_props = element("p:nvPr", visual)
    if note:
        element("p:ph", app_props, type="body", idx=1)
    props = element("p:spPr", node)
    transform(props, rect)
    adjustments = element("a:avLst", element("a:prstGeom", props, prst=preset))
    if preset == "roundRect":
        element("a:gd", adjustments, name="adj", fmla="val 9400")
    if fill:
        solid_fill(props, fill)
    else:
        element("a:noFill", props)
    line_style(props, stroke)
    return node


def connector_geometry(props, route):
    """Translate an alternating orthogonal route into a PowerPoint preset."""
    points = [(round(x * EMU), round(y * EMU)) for x, y in route]
    segments = len(points) - 1
    if not 1 <= segments <= 5:
        raise ValueError("A PowerPoint connector needs between one and five segments.")

    x0, y0 = points[0]
    relative = [(x - x0, y - y0) for x, y in points]
    # Elbow presets begin horizontally. Invert a quarter turn for paths
    # that begin vertically, then mirror the preset for negative excursions.
    rotated = segments > 1 and relative[1][0] == 0
    if rotated:
        relative = [(y, -x) for x, y in relative]
    dx, dy = relative[-1]
    sign_x = -1 if dx < 0 else 1
    sign_y = -1 if dy < 0 else 1
    width, height = abs(dx), abs(dy)
    if segments > 1:
        width = width or RETURN_AXIS_EMU
        height = height or RETURN_AXIS_EMU
    center_x, center_y = sign_x * width / 2, sign_y * height / 2
    transform_attrs = {}
    if rotated:
        center_x, center_y = -center_y, center_x
        transform_attrs["rot"] = 5400000
    if sign_x < 0:
        transform_attrs["flipH"] = 1
    if sign_y < 0:
        transform_attrs["flipV"] = 1
    transform = element("a:xfrm", props, **transform_attrs)
    element("a:off", transform, x=round(x0 + center_x - width / 2), y=round(y0 + center_y - height / 2))
    element("a:ext", transform, cx=width, cy=height)
    preset = "straightConnector1" if segments == 1 else f"bentConnector{segments}"
    adjustments = element("a:avLst", element("a:prstGeom", props, prst=preset))
    guides = [relative[1][0] * sign_x / width] if segments >= 3 else []
    if segments >= 4:
        guides.append(relative[2][1] * sign_y / height)
    if segments == 5:
        guides.append(relative[3][0] * sign_x / width)
    for index, ratio in enumerate(guides, 1):
        element("a:gd", adjustments, name=f"adj{index}", fmla=f"val {round(ratio * 100000)}")


def connector(tree, identifier, edge, shape_ids, color):
    node = element("p:cxnSp", tree)
    visual = element("p:nvCxnSpPr", node)
    name = f"edge-{edge['from']}-{edge['to']}-{identifier}"
    element("p:cNvPr", visual, id=identifier, name=name)
    bindings = element("p:cNvCxnSpPr", visual)
    element("a:stCxn", bindings, id=shape_ids[edge["from"]], idx=PORT_INDEX[edge["from_port"]])
    element("a:endCxn", bindings, id=shape_ids[edge["to"]], idx=PORT_INDEX[edge["to_port"]])
    element("p:nvPr", visual)

    props = element("p:spPr", node)
    connector_geometry(props, edge["points"])
    line_style(props, color, width=1.3, arrow=True)


def shape_tree(root, name):
    common = element("p:cSld", root, name=name)
    tree = element("p:spTree", common)
    visual = element("p:nvGrpSpPr", tree)
    element("p:cNvPr", visual, id=1, name="Drawing")
    element("p:cNvGrpSpPr", visual)
    element("p:nvPr", visual)
    element("p:grpSpPr", tree)
    return tree


def slide_part(slide, font):
    root = element("p:sld")
    tree = shape_tree(root, slide["id"])
    shape(tree, 2, "Diagram background", (0.43, 1.57, 12.47, 5.54),
          preset="roundRect", fill="FBFCFE", stroke="E2EAF1")
    shape(tree, 3, "Heading rule", (0.57, 0.35, 0.44, 0.045), fill=TEAL)
    title = shape(tree, 4, "Diagram title", (0.56, 0.50, 12.2, 0.96), textbox=True)
    text_body(title, slide["reader_question"].splitlines(), font, 26, INK, align="l", bold=True)

    node_ids = {node["id"]: index for index, node in enumerate(slide["nodes"], 5)}
    node_kinds = {node["id"]: node["kind"] for node in slide["nodes"]}
    first_edge_id = 5 + len(node_ids)
    for index, edge in enumerate(slide["edges"], first_edge_id):
        color = AMBER if node_kinds[edge["from"]] == "decision" else BLUE
        connector(tree, index, edge, node_ids, color)
    for node in slide["nodes"]:
        node_id = node["id"]
        fill, stroke, text_color = NODE_STYLE[node["kind"]]
        box = shape(tree, node_ids[node_id], f"node-{node_id}", node["rect"],
                    preset="roundRect", fill=fill, stroke=stroke)
        text_body(box, node["label"].splitlines(), font, 13, text_color,
                  padding=0.10, bold=node["kind"] in {"decision", "output"})
    first_label_id = first_edge_id + len(slide["edges"])
    for index, edge in enumerate(slide["edges"], first_label_id):
        if edge["label_rect"] is None:
            continue
        color = AMBER if node_kinds[edge["from"]] == "decision" else BLUE
        label = shape(tree, index, f"label-{edge['from']}-{edge['to']}-{index}",
                      edge["label_rect"], fill=PAPER, textbox=True)
        text_body(label, [edge["display_label"]], font, 11, color, padding=0.025)
    return root


def note_lines(slide):
    lines = [f"{slide['id']} ({slide['kind']})"]
    for node in slide["nodes"]:
        details = [f"{key}: {node[key]}" for key in ("evidence", "owner", "destination") if key in node]
        if details:
            lines.extend([f"{node['label']} [{node['id']}]", *details])
    for edge in slide["edges"]:
        details = [f"{key}: {edge[key]}" for key in ("condition", "label") if key in edge]
        if details:
            lines.extend([f"{edge['from']} → {edge['to']}", *details])
    return [line for text in lines for line in text.splitlines()]


def notes_part(slide, font):
    root = element("p:notes" if slide else "p:notesMaster")
    tree = shape_tree(root, "Diagram notes")
    body = shape(tree, 2, "Notes", (0.6, 4.1, 6.3, 5.3), note=True)
    text_body(body, note_lines(slide) if slide else [""], font, 11, INK, align="l", anchor="t")
    if not slide:
        element("p:clrMap", root, **COLOR_MAP)
    return root


def theme_part(font):
    root = element("a:theme", name="Diagram")
    elements = element("a:themeElements", root)
    colors = element("a:clrScheme", elements, name="Diagram")
    for name, color in (
        ("dk1", INK), ("lt1", PAPER), ("dk2", BLUE), ("lt2", "F0F5FA"),
        ("accent1", BLUE), ("accent2", TEAL), ("accent3", AMBER), ("accent4", "4D7D9F"),
        ("accent5", "4F726F"), ("accent6", "8D7571"), ("hlink", "175692"), ("folHlink", "5F4672"),
    ):
        element("a:srgbClr", element(f"a:{name}", colors), val=color)
    fonts = element("a:fontScheme", elements, name="Diagram")
    for name in ("majorFont", "minorFont"):
        group = element(f"a:{name}", fonts)
        for kind in ("latin", "ea", "cs"):
            element(f"a:{kind}", group, typeface=font)
    styles = element("a:fmtScheme", elements, name="Diagram")
    fills = element("a:fillStyleLst", styles)
    lines = element("a:lnStyleLst", styles)
    effects = element("a:effectStyleLst", styles)
    backgrounds = element("a:bgFillStyleLst", styles)
    for index in range(3):
        for fills_list in (fills, backgrounds):
            element("a:schemeClr", element("a:solidFill", fills_list), val="phClr")
        line = element("a:ln", lines, w=(index + 1) * 6350)
        element("a:schemeClr", element("a:solidFill", line), val="phClr")
        element("a:effectLst", element("a:effectStyle", effects))
    return root


def add_relationship(parts, path, entries):
    root = ET.Element("Relationships", xmlns=f"{OPC}/relationships")
    for index, (kind, target) in enumerate(entries, 1):
        ET.SubElement(root, "Relationship", Id=f"rId{index}", Type=f"{NS['r']}/{kind}", Target=target)
    parts[path] = root


def build_parts(slides, font):
    presentation = element("p:presentation")
    slide_master = element("p:sldMaster")
    shape_tree(slide_master, "Diagram master")
    element("p:clrMap", slide_master, **COLOR_MAP)
    layouts = element("p:sldLayoutIdLst", slide_master)
    element("p:sldLayoutId", layouts, id=2147483649).set(qname("r:id"), "rId1")
    slide_layout = element("p:sldLayout", type="blank", preserve=1)
    shape_tree(slide_layout, "Blank")
    element("a:masterClrMapping", element("p:clrMapOvr", slide_layout))
    element("p:sldMasterId", element("p:sldMasterIdLst", presentation), id=2147483648).set(qname("r:id"), "rId1")
    element("p:notesMasterId", element("p:notesMasterIdLst", presentation)).set(qname("r:id"), "rId2")
    slide_ids = element("p:sldIdLst", presentation)
    element("p:sldSz", presentation, cx=SLIDE_SIZE[0], cy=SLIDE_SIZE[1], type="screen16x9")
    element("p:notesSz", presentation, cx=NOTE_SIZE[0], cy=NOTE_SIZE[1])

    typed_parts = {
        "ppt/presentation.xml": ("presentation.main", presentation),
        "ppt/presProps.xml": ("presProps", element("p:presentationPr")),
        "ppt/slideMasters/slideMaster1.xml": ("slideMaster", slide_master),
        "ppt/slideLayouts/slideLayout1.xml": ("slideLayout", slide_layout),
        "ppt/notesMasters/notesMaster1.xml": ("notesMaster", notes_part(None, font)),
        "ppt/theme/theme1.xml": ("theme", theme_part(font)),
        "ppt/theme/theme2.xml": ("theme", theme_part(font)),
    }
    parts = {}
    add_relationship(parts, "_rels/.rels", [("officeDocument", "ppt/presentation.xml")])
    add_relationship(parts, "ppt/slideMasters/_rels/slideMaster1.xml.rels", [
        ("slideLayout", "../slideLayouts/slideLayout1.xml"), ("theme", "../theme/theme1.xml"),
    ])
    add_relationship(parts, "ppt/slideLayouts/_rels/slideLayout1.xml.rels", [
        ("slideMaster", "../slideMasters/slideMaster1.xml"),
    ])
    # PowerPoint maintains independent theme parts for the slide and notes masters.
    add_relationship(parts, "ppt/notesMasters/_rels/notesMaster1.xml.rels", [("theme", "../theme/theme2.xml")])
    presentation_rels = [
        ("slideMaster", "slideMasters/slideMaster1.xml"), ("notesMaster", "notesMasters/notesMaster1.xml"),
    ]
    for index, slide in enumerate(slides, 1):
        slide_name = f"slide{index}.xml"
        notes_name = f"notesSlide{index}.xml"
        element("p:sldId", slide_ids, id=255 + index).set(qname("r:id"), f"rId{index + 2}")
        typed_parts[f"ppt/slides/{slide_name}"] = ("slide", slide_part(slide, font))
        typed_parts[f"ppt/notesSlides/{notes_name}"] = ("notesSlide", notes_part(slide, font))
        presentation_rels.append(("slide", f"slides/{slide_name}"))
        add_relationship(parts, f"ppt/slides/_rels/{slide_name}.rels", [
            ("slideLayout", "../slideLayouts/slideLayout1.xml"), ("notesSlide", f"../notesSlides/{notes_name}"),
        ])
        add_relationship(parts, f"ppt/notesSlides/_rels/{notes_name}.rels", [
            ("notesMaster", "../notesMasters/notesMaster1.xml"), ("slide", f"../slides/{slide_name}"),
        ])
    presentation_rels.extend([("presProps", "presProps.xml"), ("theme", "theme/theme1.xml")])
    add_relationship(parts, "ppt/_rels/presentation.xml.rels", presentation_rels)

    content_types = ET.Element("Types", xmlns=f"{OPC}/content-types")
    ET.SubElement(content_types, "Default", Extension="rels",
                  ContentType="application/vnd.openxmlformats-package.relationships+xml")
    for path, (kind, part) in typed_parts.items():
        media = f"presentationml.{kind}" if kind != "theme" else kind
        ET.SubElement(content_types, "Override", PartName=f"/{path}",
                      ContentType=f"application/vnd.openxmlformats-officedocument.{media}+xml")
        parts[path] = part
    parts["[Content_Types].xml"] = content_types
    return parts


def write_deck(slides, output, font="Arial"):
    """Write a new, deterministic PPTX from already validated layout data."""
    parts = {}
    for name, document in build_parts(slides, font).items():
        data = ET.tostring(document, encoding="utf-8", xml_declaration=True)
        try:
            ET.fromstring(data)
        except ET.ParseError as error:
            raise ValueError(f"Text in {name} contains a character that XML cannot encode.") from error
        parts[name] = data
    with Path(output).open("xb") as target, ZipFile(target, "w") as package:
        for name, data in sorted(parts.items()):
            package.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
