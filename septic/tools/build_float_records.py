"""Produce current vector float wiring sheets; never edit KiCad."""

import argparse
import json
from pathlib import Path
import sys
import textwrap

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import guide_fingerprints

SOURCE = ROOT / "docs/engineering/service-drawings/float-records/records.json"
OUT = guide_fingerprints.build_root(ROOT) / "float-records"


# Only the saved schematics and presentation inputs govern generated float sheets.
def inputs():
    stations = json.loads(SOURCE.read_text())["stations"]
    return [
        SOURCE,
        Path(__file__).resolve(),
        Path(guide_fingerprints.__file__),
        ROOT / "tools/check_kicad.py",
        ROOT / "tools/electrical/connectivity.py",
        *(ROOT / station["schematic"] for station in stations if "schematic" in station),
    ]


# Check the field record against native switch pins and documented part numbers.
def check_native_leads(station):
    if "rows" not in station:
        station = schematic_station(station)
    if station["key"] != "lakeside":
        return
    from tools.electrical.connectivity import read

    drawing = read(ROOT / station["schematic"])

    # Several interface modules have two G pins. Resolve terminals by their
    # names and the connected nets so an unused G cannot hide a mismatch.
    def panel_nets(terminal):
        reference, pin_name = terminal.split()
        return {
            drawing.terminal_nets[key]
            for key, pin in drawing.pins.items()
            if pin.reference == reference and pin.name == pin_name
        }

    for name, _, contact, left, _, right, _ in station["rows"]:
        value = station["schematic_values"][name]
        pins = [drawing.terminal("F?", value=value, number=number) for number in ("1", "2")]
        fields = drawing.instance_fields[pins[0].instance]
        if (
            fields.get("MFR") != station["manufacturer"]
            or fields.get("MFN") != station["part_numbers"][contact]
        ):
            raise ValueError(f"Float part number differs from current KiCad: {name}")

        first, second = (drawing.terminal_nets[pin] for pin in pins)
        left_nets, right_nets = panel_nets(left), panel_nets(right)
        if not (
            (first in left_nets and second in right_nets)
            or (second in left_nets and first in right_nets)
        ):
            raise ValueError(f"Float panel connection differs from current KiCad: {name}")


def lakeside_station(station, drawing, tree, annotations):
    from tools.check_kicad import child, children
    from tools.electrical.connectivity import identifier

    values = {value for _, _, value in station["presentation"]}
    float_nets = {
        drawing.terminal_nets[key] for key, pin in drawing.pins.items() if pin.value in values
    }
    numbers = {}
    for text, pos in annotations:
        if not text.isdigit():
            continue
        candidates = [
            (abs(wire.start.x - pos.x), drawing.wire_nets[key])
            for key, wire in drawing.wires.items()
            if drawing.wire_nets[key] in float_nets
            and wire.start.x == wire.end.x
            and abs(wire.start.x - pos.x) <= 3_000_000
            and min(wire.start.y, wire.end.y) <= pos.y <= max(wire.start.y, wire.end.y)
        ]
        if candidates:
            distance = min(distance for distance, _ in candidates)
            nearest = {net for offset, net in candidates if offset == distance}
            if len(nearest) != 1:
                raise ValueError(f"Ambiguous wire marking {text} at {pos}")
            numbers.setdefault(nearest.pop(), set()).add(text)
    symbols = {identifier(node): child(node, "lib_id")[1] for node in children(tree, "symbol")}
    rows = []
    parts = {}
    manufacturers = set()
    for name, body, value in station["presentation"]:
        pins = sorted(
            (pin for pin in drawing.pins.values() if pin.value == value),
            key=lambda pin: pin.position.x,
        )
        if len(pins) != 2:
            raise ValueError(f"Expected two float terminals: {value}")
        fields = drawing.instance_fields[pins[0].terminal.instance]
        contact = {"Septic:Pump_Down_Float": "NO", "Septic:Pump Up Float": "NC"}[
            symbols[pins[0].terminal.instance]
        ]
        manufacturers.add(fields["MFR"])
        if parts.setdefault(contact, fields["MFN"]) != fields["MFN"]:
            raise ValueError(f"Different part numbers for {contact} float contacts")
        row = [name, body, contact]
        for pin in pins:
            net = drawing.terminal_nets[pin.terminal]
            wire_numbers = numbers.get(net, set())
            if len(wire_numbers) != 1:
                raise ValueError(f"Unresolved float wire number: {value} pin {pin.number}")
            interfaces = [
                other
                for key, other in drawing.pins.items()
                if drawing.terminal_nets[key] == net and other.reference.startswith("IR")
            ]
            # H and L share a jumper on the single-level modules; present H.
            terminals = [
                other
                for other in interfaces
                if other.name != "L"
                or not any(p.reference == other.reference and p.name == "H" for p in interfaces)
            ]
            if len(terminals) != 1:
                raise ValueError(f"Unresolved float terminal: {value} pin {pin.number}")
            terminal = terminals[0]
            row.extend((f"{terminal.reference} {terminal.name}", next(iter(wire_numbers))))
        rows.append(row)
    if len(manufacturers) != 1:
        raise ValueError("Lakeside float manufacturers differ")
    manufacturer = manufacturers.pop()
    return {
        **station,
        "rows": rows,
        "manufacturer": manufacturer,
        "part_numbers": parts,
        "manufacturer_model": manufacturer + " — float part numbers below",
        "schematic_values": {name: value for name, _, value in station["presentation"]},
    }


# Extract Sand Filter connections and printed wire markings from the saved schematic.
def schematic_station(station):
    from tools.check_kicad import child, children, parse
    from tools.electrical.connectivity import read, point, identifier

    path = ROOT / station["schematic"]
    drawing = read(path)
    tree = parse(path.read_text())
    annotations = [(node[1], point(child(node, "at"))) for node in children(tree, "text")]
    if station["key"] == "lakeside":
        return lakeside_station(station, drawing, tree, annotations)
    symbols = {identifier(node): child(node, "lib_id")[1] for node in children(tree, "symbol")}
    colors = {"Pink", "Purple", "Yellow", "Black", "White", "Red", "Blue", "Green"}
    rows, net_pairs = [], []
    parts = set()
    for name, body, value in station["presentation"]:
        pins = sorted(
            (pin for pin in drawing.pins.values() if pin.value == value),
            key=lambda pin: pin.position.x,
        )
        if len(pins) != 2:
            raise ValueError(f"Expected two float terminals: {value}")
        fields = drawing.instance_fields[pins[0].terminal.instance]
        parts.add((fields["MFR"], fields["MFN"], fields["Description"]))
        description = fields["Description"].lower()
        contact = {"Septic:Pump_Down_Float": "NO", "Septic:Pump Up Float": "NC"}[
            symbols[pins[0].terminal.instance]
        ]
        declared = (
            "NO"
            if "normally open" in description
            else "NC"
            if "normally closed" in description
            else None
        )
        if declared is not None and declared != contact:
            raise ValueError(f"Float symbol and Description disagree: {value}")
        # High Water is displayed with its switched side first.
        if name == "High Water":
            pins.reverse()
        row = [name, body, contact]
        pair = []
        for pin in pins:
            net = drawing.terminal_nets[pin.terminal]
            labels = sorted(label for label, node in drawing.label_nets.items() if node == net)
            if not labels:
                raise ValueError(f"Float connection has no schematic net label: {value}")
            label = "L1" if "L1" in labels else labels[0]
            nearby = [
                (text, abs(pos.x - pin.position.x) + abs(pos.y - pin.position.y))
                for text, pos in annotations
                if abs(pos.x - pin.position.x) <= 1_500_000
                and 0 < pin.position.y - pos.y <= 12_000_000
            ]
            if not any(text.isdigit() for text, _ in nearby):
                # Shared return: its marking may be on the other float's branch.
                nearby = []
                for terminal, other in sorted(
                    drawing.pins.items(), key=lambda item: item[1].position.y, reverse=True
                ):
                    if drawing.terminal_nets[terminal] == net and other.reference.startswith("F"):
                        marks = [
                            (text, abs(pos.x - other.position.x) + abs(pos.y - other.position.y))
                            for text, pos in annotations
                            if abs(pos.x - other.position.x) <= 1_500_000
                            and 0 < other.position.y - pos.y <= 12_000_000
                        ]
                        if any(text.isdigit() for text, _ in marks):
                            nearby = marks
                            break
            marks = []
            for kind, predicate in (("number", str.isdigit), ("color", colors.__contains__)):
                candidates = [(distance, text) for text, distance in nearby if predicate(text)]
                if not candidates:
                    raise ValueError(f"Missing wire {kind}: {value} pin {pin.number}")
                distance = min(distance for distance, _ in candidates)
                nearest = {text for offset, text in candidates if offset == distance}
                if len(nearest) != 1:
                    raise ValueError(f"Ambiguous wire {kind}: {value} pin {pin.number}")
                marks.append(nearest.pop())
            number, color = marks
            row.extend((label, f"{number} {color}"))
            pair.append(net)
        rows.append(row)
        net_pairs.append(pair)
    # Group physically common conductors from KiCad rather than the field transcription.
    # Retain distinct tracks for separate L1 stubs; they share a terminal label.
    members = {}
    for index, (row, pair) in enumerate(zip(rows, net_pairs)):
        for side, net in enumerate(pair):
            key = (net, index) if row[3 + side * 2] == "L1" else (net, None)
            members.setdefault(key, []).append((index, side))
    tracks = [[None, None] for _ in rows]
    top = {}
    groups = sorted(
        members.values(), key=lambda group: (sum(i for i, _ in group) / len(group), group[0])
    )
    if len(groups) == 8:
        positions = (160, 192, 234, 310, 360, 410, 460, 492)
        # In the current arrangement the shared return is after the Stop feed.
        groups = sorted(groups, key=lambda group: (max(i for i, _ in group), group[-1][1]))
    else:
        positions = tuple(round(160 + i * 332 / (len(groups) - 1)) for i in range(len(groups)))
    for x, group in zip(positions, groups, strict=True):
        index, side = group[-1]
        label, wire = rows[index][3 + side * 2 : 5 + side * 2]
        key = wire
        while key in top:
            key += " "
        top[key] = (x, label)
        for index, side in group:
            tracks[index][side] = x
    if len(parts) != 1:
        raise ValueError("Sand Filter floats have different part descriptions")
    mfr, mfn, description = parts.pop()
    # Part identification and all connections come from KiCad; body roles are presentation only.
    return {
        **station,
        "rows": rows,
        "manufacturer_model": f"{mfr} {description.split(',')[0]} {mfn}",
        "layout": {"tracks": tracks, "top": top, "cross": None, "jumpers": []},
    }


# Fixed page positions organize circuit connections extracted from KiCad.
def wiring(station):
    if station["key"] == "lakeside":
        tracks = [(160, 192), (234, 270), (310, 340), (380, 410), (460, 492)]
        if "rows" not in station:
            station = schematic_station(station)
        top = {}
        for row, (left, right) in zip(station["rows"], tracks, strict=True):
            for side, x in enumerate((left, right)):
                terminal, wire = row[3 + side * 2 : 5 + side * 2]
                if sum(wire == other[i] for other in station["rows"] for i in (4, 6)) > 1:
                    wire += " " + row[0].split()[0]
                top[wire] = (x, terminal.replace(" ", "."))
        from tools.electrical.connectivity import read

        drawing = read(ROOT / station["schematic"])
        jumpers = []
        for ref, high, low in [("IR1", 160, 176), ("IR2", 234, 250), ("IR4", 460, 476)]:
            if (
                drawing.terminal_nets[drawing.terminal(ref, name="H")]
                == drawing.terminal_nets[drawing.terminal(ref, name="L")]
            ):
                jumpers.append((f"{ref}.H", f"{ref}.L", high, low))
        grounds = [
            {
                drawing.terminal_nets[key]
                for key, pin in drawing.pins.items()
                if pin.reference == ref and pin.name == "G"
            }
            for ref in ("IR2", "IR3")
        ]
        cross = (
            {
                "start": (266, 480),
                "via_y": 442,
                "end": (410, 442),
                "crossings": [270, 310, 340, 380],
            }
            if grounds[0] & grounds[1]
            else None
        )
    else:
        return (
            schematic_station(station)["layout"] if "layout" not in station else station["layout"]
        )
    return {"tracks": tracks, "top": top, "cross": cross, "jumpers": jumpers}


# One page couples traceable field wiring, actual contact types and stepped float silhouettes.
def redraw(station, target):
    from reportlab.pdfgen import canvas

    station = schematic_station(station)
    if station["key"] == "lakeside":
        check_native_leads(station)
    c = canvas.Canvas(str(target), pagesize=(792, 612))
    c.setTitle(station["title"] + " — Combined Reference")
    c.setAuthor("Sun Chelan Shores HOA")
    c.setFillColorRGB(0.08, 0.28, 0.32)
    c.setFont("Helvetica-Bold", 18)
    c.drawString(28, 582, station["title"] + " — Combined Reference")
    c.setFont("Helvetica", 9)
    if date := station.get("date"):
        c.drawString(28, 565, date)
    c.drawString(28, 550 if date else 565, station["manufacturer_model"])
    c.setFillColorRGB(0.15, 0.2, 0.23)
    c.setFont("Helvetica", 8.5)
    c.drawString(
        28,
        535,
        "Current wiring reference; relative float order, not to scale. NO/NC identify installed contacts.",
    )
    c.setFont("Helvetica-Bold", 10)
    c.drawString(38, 518, "Pictorial Float Wiring")
    c.drawString(550, 518, "Conductor Reference")
    c.setStrokeColorRGB(0.75, 0.82, 0.83)
    c.setLineWidth(0.6)
    c.roundRect(28, 185, 505, 325, 5, stroke=1, fill=0)
    c.roundRect(540, 185, 224, 325, 5, stroke=1, fill=0)
    layout = wiring(station)
    levels = [385 - i * 42 for i in range(5)]
    c.setStrokeColorRGB(0.24, 0.33, 0.36)
    c.setFillColorRGB(0.12, 0.16, 0.19)
    c.setLineWidth(0.9)

    # Render a crossing gap instead of an ambiguous apparent junction.
    def horizontal(x1, x2, y, crossings=()):
        cursor = x1
        for x in sorted(v for v in crossings if x1 < v < x2):
            c.line(cursor, y, x - 3, y)
            c.bezier(x - 3, y, x - 3, y + 4, x + 3, y + 4, x + 3, y)
            cursor = x + 3
        c.line(cursor, y, x2, y)

    def dot(x, y):
        c.circle(x, y, 2, stroke=0, fill=1)

    if station["key"] == "lakeside":
        # Same named terminal groups and H-L jumpers as the original; unused G stays distinct.
        for title, xs in [
            ("IR1", [144, 160, 176, 192]),
            ("IR2", [218, 234, 250, 266]),
            ("IR3", [284, 310, 360, 410]),
            ("IR4", [444, 460, 476, 492]),
        ]:
            c.setFont("Helvetica-Bold", 8)
            c.drawCentredString((xs[0] + xs[-1]) / 2, 498, title)
            for label, x in zip(("G", "H", "L", "G"), xs):
                c.setFont("Helvetica", 7)
                c.drawCentredString(x, 487, label)
                c.circle(x, 480, 1.8, stroke=1, fill=0)
        for _, _, x1, x2 in layout["jumpers"]:
            c.lines([(x1, 480, x1, 465), (x1, 465, x2, 465), (x2, 465, x2, 480)])
        if cross := layout["cross"]:
            x, y = cross["start"]
            c.line(x, y, x, cross["via_y"])
            horizontal(x, cross["end"][0], cross["via_y"], cross["crossings"])
            dot(*cross["end"])
    else:
        for x, terminal in layout["top"].values():
            c.setFont("Helvetica-Bold", 7.5)
            shown = terminal
            c.drawCentredString(x, 497, shown)
            c.circle(x, 480, 1.8, stroke=1, fill=0)
    # Lakeside has ten separate field leads; its three 56 leads meet only at the panel lug.
    bottoms = {}
    for (left, right), level in zip(layout["tracks"], levels):
        for x in (left, right):
            bottoms[x] = min(bottoms.get(x, level), level)
    ports = {
        "IR1.H": 160,
        "IR1.L": 176,
        "IR1.G": 192,
        "IR2.H": 234,
        "IR2.L": 250,
        "IR2.G": 266,
        "IR3.H": 310,
        "IR3.L": 360,
        "IR3.G": 410,
        "IR4.H": 460,
        "IR4.L": 476,
        "IR4.G": 492,
    }
    for label, (x, terminal) in layout["top"].items():
        if station["key"] == "lakeside" and ports[terminal] != x:
            c.line(ports[terminal], 480, x, 450)
            c.line(x, 450, x, bottoms[x])
        else:
            c.line(x, 478, x, bottoms[x])
        c.saveState()
        c.translate(x - 3, 452)
        c.rotate(90)
        c.setFont("Helvetica", 7.5)
        c.drawRightString(0, 0, label.split()[0] if station["key"] == "lakeside" else label.strip())
        c.restoreState()
    if station["key"] == "lakeside":
        for terminal in set(terminal for _, terminal in layout["top"].values()):
            if sum(item[1] == terminal for item in layout["top"].values()) > 1:
                dot(ports[terminal], 480)
        c.setDash(3, 3)
        c.setStrokeColorRGB(0.55, 0.62, 0.64)
        c.line(37, 432, 524, 432)
        c.setDash()
        c.setFont("Helvetica", 7)
        c.drawString(38, 444, "DAX-2 panel")
        c.drawString(38, 421, "Tank float leads (IS)")
        c.setStrokeColorRGB(0.24, 0.33, 0.36)
    for index, ((name, body, contact, left, lwire, right, rwire), (x1, x2), level) in enumerate(
        zip(station["rows"], layout["tracks"], levels)
    ):
        center = (x1 + x2) / 2 if index != 1 else x1 + 24
        if index == 2 and station["key"] == "sandfilter":
            center = x1 + 23
        # Contact and actuator keep the conductor pair electrically separate.
        crossings = [x for x in bottoms if x1 < x < x2 and bottoms[x] < level]
        horizontal(x1, center - 8, level, crossings)
        horizontal(center + 8, x2, level, crossings)
        c.circle(center - 8, level, 1.5, stroke=1, fill=0)
        c.circle(center + 8, level, 1.5, stroke=1, fill=0)
        c.line(center - 8, level, center + 6, level + (8 if contact == "NO" else 0))
        # Branch dots only where the conductor continues below this connection.
        for x in (x1, x2):
            if bottoms[x] < level:
                dot(x, level)
        c.setDash(1, 2)
        c.line(center, level - 3, center, level - 8)
        c.setDash()
        c.saveState()
        c.translate(center, level - 19)
        c.rotate(20)
        c.setFillColorRGB(0.9, 0.94, 0.94)
        c.ellipse(-7, -10, 7, 10, stroke=1, fill=1)
        c.setFillColorRGB(0.08, 0.28, 0.32)
        c.setFont("Helvetica-Bold", 7)
        c.drawCentredString(0, -2, body.split("-")[0])
        c.restoreState()
        c.setFillColorRGB(0.12, 0.16, 0.19)
        c.setFont("Helvetica-Bold", 8)
        c.drawString(center + 12, level - 22, contact)
        short = name.replace(" / Pumps Off", "").replace(" / Low Level", "")
        c.drawString(38, level - 2, short)
        if station["key"] == "sandfilter" and index == 1:
            c.setFont("Helvetica", 7.5)
            c.drawString(center + 12, level + 7, rwire)
        y = 492 - index * 56
        c.setFont("Helvetica-Bold", 8)
        c.drawString(550, y, name)
        c.setFont("Helvetica", 7.5)
        c.drawString(550, y - 12, contact + " / Float " + body)
        if "part_numbers" in station:
            c.drawRightString(752, y - 12, station["part_numbers"][contact])
        for offset, value in [(25, lwire + " / " + left), (36, rwire + " / " + right)]:
            c.drawString(550, y - offset, value)
        if index < 4:
            c.setStrokeColorRGB(0.77, 0.83, 0.84)
            c.setLineWidth(0.5)
            c.line(550, y - 44, 754, y - 44)
            c.setStrokeColorRGB(0.24, 0.33, 0.36)
            c.setLineWidth(0.9)
    c.setFont("Helvetica", 7.5)
    c.drawString(
        38,
        195,
        "Dots mark joints; crossings without dots are not joined. Float bodies are not live-state indications.",
    )
    c.setFont("Helvetica", 8)
    y = 166
    for note in station["notes"]:
        for line in textwrap.wrap(note, width=155):
            c.drawString(28, y, line)
            y -= 10
        y -= 2
    c.setStrokeColorRGB(0.77, 0.83, 0.84)
    c.line(28, 33, 764, 33)
    c.setFont("Helvetica", 7.5)
    c.drawString(28, 21, station["attribution"])
    c.save()


# Regenerate disposable outputs and record all source checksums for dependency checks.
def build():
    OUT.mkdir(parents=True, exist_ok=True)
    records = json.loads(SOURCE.read_text())
    for station in records["stations"]:
        redraw(station, OUT / (station["key"] + "-redraw.pdf"))
    for obsolete in ("lakeside-original.pdf", "sandfilter-original.pdf"):
        (OUT / obsolete).unlink(missing_ok=True)
    stamp = {
        p.relative_to(ROOT).as_posix(): guide_fingerprints.source_checksum(p) for p in inputs()
    }
    output_hashes = {p.name: guide_fingerprints.file_checksum(p) for p in sorted(OUT.glob("*.pdf"))}
    (OUT / "receipt.json").write_text(
        json.dumps({"inputs": stamp, "outputs": output_hashes}, indent=2) + "\n"
    )
    return OUT


# Refuse stale diagrams or missing source evidence instead of silently reusing them.
def check():
    import pymupdf

    record = json.loads((OUT / "receipt.json").read_text())
    if record["inputs"] != {
        p.relative_to(ROOT).as_posix(): guide_fingerprints.source_checksum(p) for p in inputs()
    }:
        raise ValueError("Float records are stale; rebuild the guides")
    for name, digest in record["outputs"].items():
        if guide_fingerprints.file_checksum(OUT / name) != digest:
            raise ValueError("Float-record output was modified; rebuild the guides")
    for station in json.loads(SOURCE.read_text())["stations"]:
        for kind in ("redraw",):
            with pymupdf.open(OUT / (station["key"] + "-" + kind + ".pdf")) as d:
                if len(d) != 1:
                    raise ValueError("Expected one float-record page")


# Build records independently for editorial review, or validate a previous build.
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        check()
    else:
        print(build())
