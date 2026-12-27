"""Check current wiring sheets, preserved evidence and conductor topology."""

import ast
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import pymupdf
from tools import build_float_records as drawings


# PDF coordinates start at the top left, drawing coordinates at the bottom left.
def _point(pdf_point):
    return round(pdf_point.x, 2), round(612 - pdf_point.y, 2)


# Axis-aligned wire bounds allow for the PDF plotter's rounding.
def _contains(segment, point):
    a, b = segment
    return (
        min(a[0], b[0]) - 0.02 <= point[0] <= max(a[0], b[0]) + 0.02
        and min(a[1], b[1]) - 0.02 <= point[1] <= max(a[1], b[1]) + 0.02
    )


# Extract each solid path once. Curves and diagonals join only at their endpoints.
def _wiring(page):
    segments, bridges = [], []
    for path in page.get_drawings():
        if path["dashes"] != "[] 0":
            continue
        for item in path["items"]:
            if item[0] not in ("l", "c"):
                continue
            a, b = item[1], item[-1]
            ends = _point(a), _point(b)
            if item[0] == "l" and (abs(a.x - b.x) < 0.01 or abs(a.y - b.y) < 0.01):
                segments.append(ends)
            else:
                bridges.append(set(ends))

    points = {p for wire in segments + bridges for p in wire}
    for a, b in segments:
        for c, d in segments:
            crossing = (a[0], c[1]) if a[0] == b[0] else (c[0], a[1])
            if _contains((a, b), crossing) and _contains((c, d), crossing):
                points.add(crossing)
    return segments, bridges, points


# Include only this query's probes so another test point cannot join two conductors.
def _connected(wiring, start, end):
    segments, bridges, junctions = wiring
    points = junctions | {start, end}
    wires = bridges + [{p for p in points if _contains(seg, p)} for seg in segments]
    seen = {start}
    previous = 0
    while len(seen) != previous:
        previous = len(seen)
        for wire in wires:
            if seen & wire:
                seen.update(wire)
    return end in seen


class FloatRecordTests(unittest.TestCase):
    # Use independent output paths; never rewrite the authoritative originals in verification.
    def test_evidence_preserved_and_current_sheets_are_vector_records(self):
        records = json.loads(drawings.SOURCE.read_text())
        evidence = [
            drawings.ROOT / "docs/engineering/references/historical-system" / name
            for name in ("LiftStationFloats.jpg", "SandDFilterFloats.jpg")
        ]
        sources = {
            p: hashlib.sha256(p.read_bytes()).hexdigest() for p in [*drawings.inputs(), *evidence]
        }
        with tempfile.TemporaryDirectory() as folder, patch.object(drawings, "OUT", Path(folder)):
            drawings.build()
            drawings.check()
            for station in records["stations"]:
                self.assertFalse((Path(folder) / (station["key"] + "-original.pdf")).exists())
                with pymupdf.open(Path(folder) / (station["key"] + "-redraw.pdf")) as redraw:
                    self.assertEqual(len(redraw), 1)
                    self.assertFalse(redraw[0].get_images())
                    text = redraw[0].get_text()
                    for row in drawings.schematic_station(station)["rows"]:
                        for item in row:
                            self.assertIn(item, text)
                    self.assertIn("Current wiring reference", text)
                    self.assertIn("not to scale", text)
                    self.assertTrue(
                        all(
                            redraw[0].rect.contains(pymupdf.Rect(block[:4]))
                            for block in redraw[0].get_text("blocks")
                        )
                    )
            output = Path(folder) / "lakeside-redraw.pdf"
            output.write_bytes(output.read_bytes() + b"changed")
            with self.assertRaisesRegex(ValueError, "modified"):
                drawings.check()
        self.assertEqual(sources, {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in sources})

    def test_wire_pairs_are_derived_from_native_float_nets(self):
        from tools.electrical.connectivity import read

        records = json.loads(drawings.SOURCE.read_text())
        for station in records["stations"]:
            self.assertNotIn("rows", station)
            self.assertNotIn("nets", station)
            derived = drawings.schematic_station(station)
            drawing = read(drawings.ROOT / station["schematic"])
            for row, (_, _, value) in zip(derived["rows"], station["presentation"]):
                pins = [key for key, pin in drawing.pins.items() if pin.value == value]
                nets = {drawing.terminal_nets[key] for key in pins}
                if station["key"] == "sandfilter":
                    self.assertEqual(nets, {drawing.by_label(row[3]), drawing.by_label(row[5])})
                else:
                    for endpoint in (row[3], row[5]):
                        ref, name = endpoint.split()
                        self.assertTrue(
                            any(
                                pin.reference == ref
                                and pin.name == name
                                and drawing.terminal_nets[key] in nets
                                for key, pin in drawing.pins.items()
                            )
                        )
        sand = drawings.schematic_station(records["stations"][1])
        self.assertEqual(sand["rows"][3][3:], ["IN8", "7 Pink", "IN3", "6 Purple"])
        self.assertIn("not intrinsically safe", json.dumps(records))

    # Check the actual PDF's continuous conductors, not just text or a duplicate net table.
    def test_rendered_shared_wiring_and_unconnected_crossings(self):
        records = json.loads(drawings.SOURCE.read_text())["stations"]
        with tempfile.TemporaryDirectory() as folder:
            for station in records:
                station = drawings.schematic_station(station)
                out = Path(folder) / (station["key"] + ".pdf")
                drawings.redraw(station, out)
                with pymupdf.open(out) as doc:
                    p = doc[0]
                    wiring = _wiring(p)
                    words = p.get_text("words")
                    text = p.get_text()
                    self.assertIn(station["manufacturer_model"], text)
                    self.assertIn("NO/NC identify installed contacts", text)
                    for index, (row, (x1, x2)) in enumerate(
                        zip(station["rows"], drawings.wiring(station)["tracks"])
                    ):
                        center = (x1 + x2) / 2 if index != 1 else x1 + 24
                        if index == 2 and station["key"] == "sandfilter":
                            center = x1 + 23
                        level = 385 - index * 42
                        nearby = [
                            w[4]
                            for w in words
                            if center + 10 <= w[0] <= center + 15
                            and 612 - level + 10 <= w[1] <= 612 - level + 30
                        ]
                        self.assertIn(row[2], nearby)
                    if station["key"] == "lakeside":
                        for target in [(266, 343), (333, 301), (387, 259)]:
                            self.assertTrue(_connected(wiring, (360, 480), target), target)
                        for h, l in [(160, 176), (234, 250), (460, 476)]:
                            self.assertTrue(_connected(wiring, (h, 480), (l, 480)))
                        self.assertTrue(_connected(wiring, (266, 480), (410, 478)))
                        self.assertFalse(_connected(wiring, (266, 480), (360, 480)))
                        self.assertFalse(_connected(wiring, (310, 478), (360, 480)))
                        self.assertIn("Wire numbers are labeled at both ends.", text)
                        self.assertNotIn("white", text.lower())
                        for color in (
                            "51 BL",
                            "52 BLK",
                            "53 BLK",
                            "54 BL",
                            "55 YEL",
                            "56 BLK",
                            "57 BLK",
                            "58 WH",
                            "1-OR",
                            "2-PLAIN",
                            "3-BLK",
                            "4-RED",
                            "5-YELLOW",
                        ):
                            self.assertNotIn(color, text)
                    else:
                        for target in [(266, 343), (341, 301), (393, 259)]:
                            self.assertTrue(_connected(wiring, (410, 478), target), target)
                        self.assertFalse(_connected(wiring, (360, 478), (410, 478)))
                        self.assertFalse(_connected(wiring, (310, 478), (410, 478)))
                        self.assertIn("4 Pink", text)

    def test_current_lakeside_leads_are_checked_against_kicad(self):
        station = drawings.schematic_station(json.loads(drawings.SOURCE.read_text())["stations"][0])
        drawings.check_native_leads(station)
        self.assertEqual(
            sum(
                row[start : start + 2] == ["IR3 L", "56"]
                for row in station["rows"]
                for start in (3, 5)
            ),
            3,
        )
        self.assertEqual(len({x for pair in drawings.wiring(station)["tracks"] for x in pair}), 10)

        high_water = station["rows"][0]
        high_water[3] = "IR4 H"
        with self.assertRaisesRegex(ValueError, "Float panel connection differs"):
            drawings.check_native_leads(station)
        high_water[3] = "IR1 H"
        high_water[2] = "NC"
        with self.assertRaisesRegex(ValueError, "Float part number differs"):
            drawings.check_native_leads(station)

    # Current reading paths must not embed the superseded float scans again.
    def test_trade_builder_replaces_scans_with_current_sheets(self):
        text = (drawings.ROOT / "docs/sources/notebook/build_notebook.py").read_text()
        tree = ast.parse(text)
        sheets = [
            ast.literal_eval(node.value)
            for node in ast.walk(tree)
            if isinstance(node, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "float_sheets" for t in node.targets)
        ]
        self.assertEqual(
            sheets, [{"plumber": [("F1", "lakeside", "redraw"), ("F2", "sandfilter", "redraw")]}]
        )
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                self.assertNotIn("-original.pdf", node.value)
