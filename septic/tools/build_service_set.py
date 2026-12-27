#!/usr/bin/env python3
"""Generate trade reference sheets from KiCad and existing human-readable records."""

import argparse
import html
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
from importlib.metadata import version

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    from tools import check_kicad as cad
except ModuleNotFoundError:
    import check_kicad as cad

from targets.simulator import tank_reference
from tools import guide_fingerprints, generate_pickoff_schedule
from tools.electrical import monitor_wiring

ROOT = Path(__file__).resolve().parents[1]
OUT = guide_fingerprints.build_root(ROOT) / "service-drawings"
PLUMBER = ROOT / "docs/sources/notebook/plumber.txt"
ELECTRICAL = ROOT / "docs/sources/notebook/electrical.txt"
LAKESIDE = "docs/engineering/lakeside-schematic/lakeside-controller.kicad_sch"
SANDFILTER = "docs/engineering/sandfilter-schematic/sandfilter-controller.kicad_sch"
PICKOFFS = {station: entry[1] for station, entry in generate_pickoff_schedule.STATIONS.items()}
PRODUCTS = {
    "hydraulic-service.pdf",
    "operation-service.pdf",
    "lakeside-monitor-installation-worksheet.pdf",
    "sandfilter-monitor-installation-worksheet.pdf",
    "service-data.json",
}


def sha(path):
    return guide_fingerprints.file_checksum(path)


# Keep every input to the set explicit; binary source evidence is never treated as disposable output.
def inputs():
    paths = {
        cad.MANIFEST,
        PLUMBER,
        ELECTRICAL,
        *PICKOFFS.values(),
        monitor_wiring.SOURCE,
        Path(monitor_wiring.__file__),
        Path(generate_pickoff_schedule.__file__),
        ROOT / LAKESIDE,
        ROOT / SANDFILTER,
        ROOT / "docs/sources/notebook/plumber-appendices.pdf",
        ROOT / "docs/engineering/references/site/sandfilter-float-notes.jpeg",
        ROOT / "docs/engineering/service-drawings/README.md",
        ROOT / tank_reference.REFERENCE,
        Path(tank_reference.__file__),
        ROOT / "requirements-docs.txt",
        ROOT / "tools/build_homeowner_guide.py",
        ROOT / "docs/guides/pdf-style.ini",
        Path(__file__).resolve(),
        Path(cad.__file__),
        Path(guide_fingerprints.__file__),
    }
    from tools.build_float_records import inputs as float_inputs

    paths.update(float_inputs())
    return {
        cad.inside(p).relative_to(ROOT).as_posix(): guide_fingerprints.source_checksum(p)
        for p in sorted(paths)
    }


# Read one explicitly headed Markdown table without scraping arbitrary nearby numeric text.
def record_table(text, heading):
    marker = re.search(r"^#{1,3} " + re.escape(heading) + r"\s*$", text, re.M)
    if not marker:
        raise ValueError("Missing authoritative table section: " + heading)
    section = re.split(r"^#{1,2} ", text[marker.end() :], maxsplit=1, flags=re.M)[0]
    rows = [
        [x.strip() for x in line.strip().strip("|").split("|")]
        for line in section.splitlines()
        if line.startswith("|")
    ]
    if len(rows) < 3 or any(len(row) != len(rows[0]) for row in rows):
        raise ValueError("Missing or malformed authoritative table: " + heading)
    return [rows[0], *rows[2:]]


def feet_inches(inches):
    feet, remainder = divmod(inches, 12)
    return f"{feet} ft {remainder} in" if remainder else f"{feet} ft"


def float_elevation_rows(tank):
    capacity = tank["nominal_gallons"]
    storage = tank_reference.gallons_per_inch(tank)
    off = tank["off_inches"]
    alarm = tank["alarm_lag_inches"]
    depth = tank["inside_depth_inches"]
    sketch = (
        f"{feet_inches(tank['inside_length_inches'])} × {feet_inches(tank['inside_width_inches'])}"
    )
    drawing = f"{feet_inches(tank['vendor_inside_length_inches'])} × {feet_inches(tank['vendor_inside_width_inches'])}"
    return [
        ["Item", "Field-approved estimate or historical record"],
        [
            "Likely tank",
            f"{tank['manufacturer']}, {tank['location']}, nominal {capacity:,}-gallon dosing tank.",
        ],
        ["Inside footprint", f"About {sketch} from A1. Vendor drawing: {drawing}."],
        [
            "Likely inside depth",
            f"{depth} in ({feet_inches(depth)}) from the floor to the underside of the lid.",
        ],
        [
            "Estimated storage",
            f"About {storage} gal/in. {capacity:,} gal corresponds to about {round(capacity / storage)} in of liquid depth.",
        ],
        ["Off", f"{off} in above the floor, marked at minimum liquid level."],
        ["Redundant Off", f"{tank_reference.redundant_off(tank)} in above the floor."],
        [
            "Upper Alarm/Lag",
            f"{alarm} in above the floor and about {depth - alarm} in below the estimated lid.",
        ],
        [
            "Sketch draw note",
            f"{tank['sketch_on_to_off_draw_inches']}-in on-to-off draw notation. The installed float differential is unverified.",
        ],
        [
            "Design loading note",
            f"About {tank['design_gallons_per_day']:,} gal/day, or {tank['design_gallons_per_cell_day']} gal per cell per day.",
        ],
    ]


def float_elevation_section(source):
    tank = tank_reference.read_reference(ROOT)["sand_filter"]
    marker = "<!-- tank-reference -->"
    if source.count(marker) != 1:
        raise ValueError("Expected one tank reference marker in the Plumber Guide source")
    rows = float_elevation_rows(tank)
    lines = ["| " + " | ".join(row) + " |" for row in [rows[0], ["---", "---"], *rows[1:]]]
    details = (
        f"Appendix A1 reproduces the {tank['sketch_date']} sketch. {tank['status']}",
        "\n".join(lines),
        f"The combined Alarm/Lag mark gives no separate trip elevations. The October Orenco record (A2) recommends Off near {tank['orenco_off_recommendation_inches']} in. See the [{tank['manufacturer']} drawing, Section B]({tank['vendor_drawing']}) for the estimated inside depth.",
    )
    return source.replace(marker, "\n\n".join(details))


# Keep the original qualitative flow sequence authoritative rather than copying its connections into JSON.
def hydraulic_records():
    source = PLUMBER.read_text(encoding="utf-8")
    flow = next(
        (
            line.strip("*").strip()
            for line in source.splitlines()
            if line.startswith("**") and "→" in line
        ),
        "",
    )
    nodes = [x.strip().rstrip(".") for x in flow.split("→")]
    if len(nodes) != 6 or any(not x for x in nodes):
        raise ValueError("Flow Path must contain the six recorded system stages")
    from tools.build_float_records import SOURCE, schematic_station

    stations = [
        schematic_station(station) for station in json.loads(SOURCE.read_text())["stations"]
    ]

    def float_rows(station):
        return [
            ["Float", "Conductors", "Contact"],
            *[
                [
                    name.replace(" / Pumps Off", "").replace(" / Low Level", ""),
                    f"{left} / {right}",
                    contact,
                ]
                for name, _, contact, _, left, _, right in station["rows"]
            ],
        ]

    return {
        "flow": nodes,
        "route": record_table(source, "Route and Static Lift"),
        "floats": float_elevation_rows(tank_reference.read_reference(ROOT)["sand_filter"]),
        "assets": record_table(source, "Chambers, Filter and Discharge Equipment"),
        "drain_note": next(
            (
                line
                for line in source.splitlines()
                if line.startswith("There are no additional documented check valves")
            ),
            "Drain-down volume and pressure not recorded.",
        ),
        "lakeside_floats": float_rows(stations[0]),
        "sandfilter_floats": float_rows(stations[1]),
    }


# Read named setting annotations; never infer electrical logic or timer values from a device's name.
def operation_records():
    # Retain literal native setting annotations for traceability.
    def source_annotations(name):
        tree = cad.parse((ROOT / name).read_text(encoding="utf-8"))
        title = cad.child(tree, "title_block")
        revision = cad.child(title, "rev")
        date = cad.child(title, "date")
        identity = f"rev {revision[1]}" if revision else f"dated {date[1]}" if date else "unmarked"
        return tree, [t[1] for t in cad.children(tree, "text")], identity

    _, lake, lake_rev = source_annotations(LAKESIDE)
    sand_tree, sand, sand_rev = source_annotations(SANDFILTER)
    lead = next((x for x in lake if "Repeat cycle time delay relay" in x), "")
    match = re.search(
        r"(?i)ON first.*?set for ([\d.]+) minute total cycle time.*?starting with ([\d.]+) minutes ON",
        lead,
        re.S,
    )
    if not match:
        raise ValueError("Cannot read the native Lakeside timer annotation; clarification required")
    total, on = map(float, match.groups())
    descriptions = []
    for symbol in cad.children(sand_tree, "symbol"):
        fields = {field[1]: field[2] for field in cad.children(symbol, "property")}
        if fields.get("Reference") in {"TDR1", "Time_Delay_Relay"} and fields.get("Description"):
            descriptions.append(fields["Description"])
    annotations = descriptions + [text for text in sand if "% of" in text.lower()]
    settings = []
    for annotation in annotations:
        match = re.fullmatch(
            r"([\d.]+)% of ([\d.]+) min \(~([\d.]+) min\)", annotation.strip(), re.I
        )
        if not match:
            raise ValueError("Cannot read the native Sand Filter lead timing annotation")
        settings.append(tuple(map(float, match.groups())))
    if not settings:
        raise ValueError("Cannot read the native Sand Filter lead timing annotation")
    if any(setting != settings[0] for setting in settings[1:]):
        raise ValueError("Sand Filter lead timing Description and annotations disagree")
    sf = annotations[0]
    percent, sf_total, stated_on = settings[0]
    sf_on = percent * sf_total / 100
    discrepancy = abs(sf_on - stated_on) > 0.05
    if not 0 < on < total or not 0 < sf_on < sf_total:
        raise ValueError("Invalid lead timing; no timeline can be drawn")
    return {
        "lakeside": {"on": on, "total": total, "annotation": lead, "revision": lake_rev},
        "sandfilter": {
            "on": sf_on,
            "total": sf_total,
            "annotation": sf,
            "revision": sand_rev,
            "conflict": discrepancy,
            "lag_annotations": [x for x in sand if "Selector:" in x or "Lag and Lead pumps" in x],
        },
        "observations": record_table(
            ELECTRICAL.read_text(encoding="utf-8"), "Interpreting Panel Indications"
        ),
    }


# Render the shared service sheets using the existing guide typography and PDF dependencies.
def render(data, directory):
    from reportlab.platypus import (
        SimpleDocTemplate,
        Paragraph,
        Spacer,
        Table,
        TableStyle,
        PageBreak,
    )
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.colors import HexColor
    from reportlab.graphics.shapes import Drawing, Line, Rect, Circle, String
    from tools.build_homeowner_guide import STYLES

    body = ParagraphStyle("service-body", parent=STYLES["body"], fontSize=9, leading=12)
    cell = ParagraphStyle("service-cell", parent=STYLES["cell"], fontSize=8, leading=10)
    head = STYLES["head"]
    blue = HexColor("#245778")
    gray = HexColor("#52616b")

    # Escape all source text before passing it to the shared PDF paragraph engine.
    def p(value, style=body):
        return Paragraph(html.escape(str(value)).replace("\n", "<br/>"), style)

    # Repeat column headers when a table spans pages.
    def table(rows, widths, writing=0):
        t = Table(
            [[p(x, cell) for x in row] for row in rows],
            colWidths=widths,
            repeatRows=1,
            hAlign="LEFT",
            minRowHeights=[0] + [writing] * (len(rows) - 1),
        )
        t.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), HexColor("#edf3f5")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LINEBELOW", (0, 0), (-1, 0), 0.6, blue),
                    ("LINEBELOW", (0, 1), (-1, -1), 0.25, HexColor("#ccd4d9")),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 2),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                ]
            )
        )
        if writing:
            t.setStyle(
                TableStyle(
                    [
                        ("GRID", (0, 0), (-1, -1), 0.4, HexColor("#98acb7")),
                        ("TOPPADDING", (0, 1), (-1, -1), 3),
                        ("BOTTOMPADDING", (0, 1), (-1, -1), 3),
                    ]
                )
            )
        return t

    # Give generated sheets the same restrained typography as the guide bodies.
    def build(name, flow):
        # Preserve a field-readable identity on every continued sheet.
        def footer(c, doc):
            c.setFont("Guide", 7)
            c.setFillColor(gray)
            operation = data["operation"]
            c.drawString(
                30,
                20,
                f"Sun Chelan Shores | Lakeside {operation['lakeside']['revision']}; "
                f"Sand Filter {operation['sandfilter']['revision']} | Generated service reference",
            )
            c.drawRightString(762, 20, str(doc.page))

        SimpleDocTemplate(
            str(directory / name),
            pagesize=(792, 612),
            leftMargin=30,
            rightMargin=30,
            topMargin=28,
            bottomMargin=38,
            title=name.removesuffix(".pdf").replace("-", " ").title(),
            author="Sun Chelan Shores Shared Infrastructure",
        ).build(flow, onFirstPage=footer, onLaterPages=footer)

    h = data["hydraulic"]
    flow = [
        p("Hydraulic Flow and System Geometry", STYLES["title"]),
        p(
            "Functional flow schematic - not a site plan, installation layout or buried-utility location."
        ),
    ]
    d = Drawing(732, 100)
    for i, label in enumerate(h["flow"]):
        x = i * 122
        d.add(Rect(x, 12, 113, 78, strokeColor=blue, fillColor=None))
        words = label.split()
        lines = []
        line = ""
        for word in words:
            if len(line + " " + word) > 18:
                lines.append(line)
                line = word
            else:
                line = (line + " " + word).strip()
        if line:
            lines.append(line)
        if len(lines) > 6:
            raise ValueError("Flow label exceeds reviewed box layout")
        for j, line in enumerate(lines):
            d.add(String(x + 6, 76 - j * 11, line, fontName="Guide", fontSize=8))
        if i < 5:
            d.add(Line(x + 113, 51, x + 121, 51, strokeColor=blue))
            d.add(Line(x + 118, 54, x + 121, 51, strokeColor=blue))
            d.add(Line(x + 118, 48, x + 121, 51, strokeColor=blue))
    flow += [
        d,
        p("Geometry and Route", head),
        table(h["route"], [190, 542]),
        p(
            "Source: Plumber & Hydraulic Service Guide, Flow Path and Route and Static Lift. Distances/elevations are approximate; operating head and inverts remain unverified."
        ),
        Spacer(1, 8),
        p("Tanks, Pumps and Discharge Valves", head),
        table(h["assets"], [190, 542]),
        Spacer(1, 12),
        p(h["drain_note"]),
        PageBreak(),
        p("Float Trees and Elevation Records", STYLES["title"]),
        p(
            "Float order only. Marker spacing is schematic and conveys no measured elevation or differential."
        ),
    ]
    d = Drawing(732, 175)
    for x, title, rows in [
        (20, "Lakeside", h["lakeside_floats"]),
        (390, "Sand Filter", h["sandfilter_floats"]),
    ]:
        d.add(String(x, 160, title, fontName="Guide-Bold", fontSize=11, fillColor=blue))
        d.add(Line(x + 18, 8, x + 18, 140, strokeColor=gray))
        for i, row in enumerate(rows[1:]):
            y = 132 - i * 28
            d.add(Circle(x + 18, y, 4, strokeColor=blue, fillColor=None))
            d.add(Line(x + 22, y, x + 43, y, strokeColor=blue))
            d.add(
                String(x + 48, y - 3, row[0] + " (" + row[-1] + ")", fontName="Guide", fontSize=9)
            )
    flow += [
        d,
        p("Sand Filter Tank and Float Record", head),
        table(h["floats"], [190, 542]),
        p(
            "Source: Plumber Guide Float Elevation Record and Appendices A1 and A2. The recorded estimates and historical annotations do not establish installed trip levels or separate High Water and Lag elevations."
        ),
    ]
    build("hydraulic-service.pdf", flow)
    o = data["operation"]
    flow = [
        p("Control Panel Timing Reference", STYLES["title"]),
        p(
            "Nominal timing read from native controller annotations. These are control requests, not proof of motor current or effluent flow."
        ),
    ]
    for key, title in [
        ("lakeside", "Lakeside timed Lead"),
        ("sandfilter", "Sand Filter timed Lead"),
    ]:
        row = o[key]
        flow += [p(title, head), p(row["annotation"])]
        d = Drawing(732, 62)
        width = 660
        start = 20
        on_width = width * row["on"] / row["total"]
        d.add(Rect(start, 22, width, 18, strokeColor=blue, fillColor=None))
        d.add(Rect(start, 22, on_width, 18, strokeColor=blue, fillColor=HexColor("#dcebec")))
        d.add(String(start, 7, "0", fontName="Guide", fontSize=8))
        d.add(
            String(start + on_width + 4, 7, f"{row['on']:g} min ON", fontName="Guide", fontSize=8)
        )
        d.add(
            String(
                start + width - 70, 7, f"{row['total']:g} min total", fontName="Guide", fontSize=8
            )
        )
        d.add(String(start + on_width + 20, 28, "Timed Lead OFF", fontName="Guide", fontSize=9))
        flow.append(d)
        if key == "sandfilter" and row["conflict"]:
            flow.append(
                p(
                    "CONFLICT: percentage-derived ON interval differs from the approximate duration written on the drawing. Resolve the source annotation before using a setpoint."
                )
            )
    flow += [p("Sand Filter Lag Interlock and Timers", head)]
    flow += [p(x) for x in o["sandfilter"]["lag_annotations"]]
    flow += [
        p(
            "Lakeside Lag can bypass timed Lead. Sand Filter prevents simultaneous Lead and Lag requests. Confirm actual settings during service."
        )
    ]
    flow += [
        PageBreak(),
        p("Interpreting Panel Indications", STYLES["title"]),
        table(o["observations"], [210, 510], writing=40),
        Spacer(1, 16),
        p("Before returning to service", head),
        p(
            "1. Record the cause, repairs, switch positions and timer settings. Resolve any unexpected indications."
        ),
        p(
            "2. Verify the alarm response, clearing and reset at the station. Confirm the actual liquid level."
        ),
        p(
            "3. Check each pump separately for current and delivery. Confirm the intended automatic sequence and final selector positions."
        ),
        p(
            "4. Record the results, outstanding restrictions and who authorized the return to service."
        ),
    ]
    build("operation-service.pdf", flow)

    for station, title, ref in (
        ("lakeside", "Lakeside", "A1"),
        ("sandfilter", "Sand Filter", "B1"),
    ):
        lake = station == "lakeside"
        supply = (
            "CB5 (4 A) is below the UNO2 recommendation of 6 A minimum. Hold connection until resolved. Verify isolation from well trip and panel controls."
            if lake
            else "Record the new breaker ID and rating. Leave the existing receptacle in place and unused by the monitor. Identify the separate control breaker."
        )
        special = (
            "K3 terminal 5 to IN9, neutral compatibility, trip voltage and breaker operation verified separately"
            if lake
            else "IN8 permission before Stop, IN3 downstream supply and separate untimed and timed requests verified"
        )
        title += " Monitor Installation Field Worksheet"
        checks = [
            [
                "Installation record",
                "As found / measured value / evidence",
                "Result or hold",
                "Initials",
            ],
            ["Approved drawing revisions, work procedure and isolation record", "", "", ""],
            [
                "Dedicated MONITOR POWER breaker ID, rating and source. Check purple label and separate controller feed.",
                "",
                "",
                "",
            ],
            [
                "Hardwired 120 VAC. Record L1, neutral, polarity, measured voltage and grounding checks.",
                "",
                "",
                "",
            ],
            [
                "PS1 1399933, 24 V at both loads. Verify K1 reset and automatic recovery after AC dips and outages.",
                "",
                "",
                "",
            ],
            [
                "M12 continuity, RS-485 pair, reference and shield disposition, device path and module response",
                "",
                "",
                "",
            ],
            [
                "IN.COM1 compatibility and isolation. Verify CS1 and CS2 independently against motor current.",
                "",
                "",
                "",
            ],
            [special, "", "", ""],
            [
                "Controller operation restored, alarms checked and outstanding restrictions recorded",
                "",
                "",
                "",
            ],
        ]
        flow = [
            p(title, STYLES["title"]),
            p("Supply and equipment record", head),
            p(
                "Date __________________   Installer _____________________________________   Equipment / enclosure ID ____________________________________"
            ),
            p(
                "Proposed installation. Record results only under an approved procedure. Mark unresolved items HOLD. This sheet does not authorize wiring or energization."
            ),
            p(supply),
            table(checks, [237, 257, 157, 69], writing=41),
            Spacer(1, 9),
            p(
                "Discrepancies / follow-up ________________________________________________________________________________________________________"
            ),
            p(
                "Reviewed by _______________________________________   Date __________________   Disposition __________________________________________"
            ),
            PageBreak(),
            p(title, STYLES["title"]),
            p("Controller pickoffs   /   Drawing " + ref, head),
            p(
                "Date __________________   Installer _____________________________________   Panel ID ___________________________________________________"
            ),
            p(
                "Record each landing, wire ID and OFF / ON readings with units or mark HOLD. Record the common separately. Verify drawing references against actual markings."
            ),
            p(
                "Keep off intrinsically safe float circuits. IN9 indicates switched voltage only. Verify the breaker separately."
                if lake
                else "Leave R1 terminal 1 and the abandoned cable open. Confirm IN5 before timing and IN10 after timing."
            ),
        ]
        rows = [
            [
                "Input",
                "Expected signal",
                "Drawn terminals",
                "Field identification",
                "Actual landing / wire",
                "OFF / ON",
                "Initials",
            ]
        ]
        terminals = dict(generate_pickoff_schedule.drawn_rows(station, compact=True))
        for tap, _, field, signal in data[station + "_pickoffs"][1:]:
            rows.append([tap, signal, terminals[tap], field, "", "", ""])
        flow.append(table(rows, [50, 133, 115, 156, 131, 89, 46], writing=32))
        build(station + "-monitor-installation-worksheet.pdf", flow)


# Verify source/output fingerprints before accepting a generated service set.
def check(directory=None):
    directory = directory or OUT
    receipt = json.loads((directory / "set-receipt.json").read_text(encoding="utf-8"))
    if receipt["inputs"] != inputs() or set(receipt["outputs"]) != PRODUCTS:
        raise ValueError("Service set is stale or incomplete; regenerate guides")
    for name, digest in receipt["outputs"].items():
        if sha(directory / name) != digest:
            raise ValueError("Service output changed: " + name)
    return receipt


# Regenerate all review products atomically with respect to the validity receipt.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        check()
        print("PASS: service set inputs, outputs are current")
        return
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "set-receipt.json").unlink(missing_ok=True)
    before = inputs()
    for station, path in PICKOFFS.items():
        source = path.read_text(encoding="utf-8")
        rendered, missing = generate_pickoff_schedule.render(source, station)
        if rendered != source or missing:
            raise ValueError(f"{station} pickoff schedule stale or incomplete")
    data = {
        "hydraulic": hydraulic_records(),
        "operation": operation_records(),
        **{
            station + "_pickoffs": record_table(
                path.read_text(encoding="utf-8"), "Pickoff Schedule"
            )
            for station, path in PICKOFFS.items()
        },
        "monitor_wiring": monitor_wiring.validate(),
    }
    with tempfile.TemporaryDirectory(prefix="service-products-") as tmp:
        directory = Path(tmp)
        render(data, directory)
        (directory / "service-data.json").write_text(
            json.dumps(data, indent=2) + "\n", encoding="utf-8"
        )
        if before != inputs():
            raise ValueError("Authoritative inputs changed during generation; retry after saving")
        for name in PRODUCTS:
            shutil.copyfile(directory / name, OUT / name)
    receipt = {
        "inputs": before,
        "outputs": {name: sha(OUT / name) for name in sorted(PRODUCTS)},
        "tools": {"python": sys.version.split()[0], "reportlab": version("reportlab")},
    }
    (OUT / "set-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    check()
    print("Generated service set: " + str(OUT))


if __name__ == "__main__":
    main()
