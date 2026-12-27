"""Independent expectations for the fourteen AUTO pages in D1 and D2."""

import json
import unittest

from tools import build_service_set, check_kicad
from tools.electrical.connectivity import read
from tools.electrical.evidence import REPORTS
from tools.electrical.operating import operating_states


class OperatingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lake = read(check_kicad.ROOT / build_service_set.LAKESIDE)
        cls.sand = read(check_kicad.ROOT / build_service_set.SANDFILTER)
        cls.d1 = operating_states(cls.lake, (270, 3600))
        cls.d2 = operating_states(cls.sand, (540, 3600, 1620, 240))

    def test_reviewed_sequences_and_motor_power(self):
        for path, drawing, rows, pumps in (
            (REPORTS[0], self.lake, self.d1, [[], [], [1], [], [1, 2], [1, 2]]),
            (REPORTS[1], self.sand, self.d2, [[], [], [1], [], [1], [], [1], []]),
        ):
            self.assertEqual(
                json.loads(path.read_bytes())["operation"], json.loads(json.dumps(rows))
            )
            self.assertEqual([r["pumps"] for r in rows], pumps)
            for row in rows:
                self.assertNotIn(drawing.by_label("NEUT"), row["live"])
                for i in (1, 2):
                    for number in ("1L1", "3L2", "2T1", "4T2", "14NO"):
                        pin = drawing.terminal(f"Contactor{i}", number=number)
                        self.assertEqual(
                            drawing.terminal_nets[pin] in row["live"],
                            number in ("1L1", "3L2") or i in row["pumps"],
                        )

    def test_same_float_level_with_and_without_latch(self):
        for rows, latch in ((self.d1, "IR3"), (self.d2, "R3")):
            self.assertEqual(
                [row["event"] for row in rows[:5]], ["standby", "stop", "lead", "pause", "lag"]
            )
            self.assertEqual([row["level"] for row in rows[:5]], [1, 2, 3, 2, 4])
            self.assertEqual(
                [row["lead"] for row in rows[:5]],
                ["unpowered", "unpowered", "dose", "rest", "dose"],
            )
            for row in rows:
                self.assertEqual(latch in row["coils"], row["lead"] != "unpowered")
                self.assertEqual("Time_Delay_Relay" in row["coils"], row["lead"] != "unpowered")
                self.assertEqual("Time_Delay_Relay" in row["transferred"], row["lead"] == "dose")

    def test_wet_redundant_off_and_closed_sensing_legs(self):
        for row in self.d2:
            self.assertIn("F5:1-2", row["contacts"])
            self.assertEqual("F1:1-2" in row["contacts"], row["level"] == 5)
        for row in self.d1:
            self.assertNotIn("Redundant Off & Low Level Alarm:1-2", row["contacts"])
            self.assertEqual("High Water Alarm:1-2" in row["contacts"], row["level"] == 5)
            ends = {
                point
                for wire in row["sensing"]
                for point in (self.lake.wires[wire].start, self.lake.wires[wire].end)
            }
            for level, name in enumerate(
                ("Pumps Off", "Lead Pump On", "Lag Pump On", "High Water Alarm"), 2
            ):
                for number in ("1", "2"):
                    terminal = self.lake.terminal("F?", value=name, number=number)
                    self.assertEqual(
                        self.lake.pins[terminal].position in ends, row["level"] >= level
                    )
                    self.assertNotIn(self.lake.terminal_nets[terminal], row["live"])

    def test_sand_filter_lag_keeps_lead_wet_and_changes_selection(self):
        waiting, delay, shot = self.d2[4:7]
        for row in (waiting, delay, shot):
            self.assertTrue({"F2:1-2", "F3:1-2", "F4:1-2"} <= set(row["contacts"]))
        self.assertEqual([row["lag"] for row in self.d2[4:7]], ["unpowered", "delay", "shot"])
        self.assertEqual(shot["second"] - delay["second"], 27 * 60)
        self.assertIn("TR1", delay["coils"])
        self.assertNotIn("TR1", delay["transferred"])
        self.assertTrue({"TR1", "TR2"} <= set(shot["transferred"]))
        for row, requests in (
            (waiting, [True, False]),
            (delay, [False, False]),
            (shot, [False, True]),
        ):
            inputs = [self.sand.terminal("Alternating_Relay1", name=n) for n in ("S1", "S2")]
            self.assertEqual([self.sand.terminal_nets[k] in row["live"] for k in inputs], requests)

    # The same float initiates a local horn at Lakeside and a permission change at Sand Filter.
    def test_high_water_before_silence_and_during_lag_delay(self):
        lake, sand = self.d1[-1], self.d2[-1]
        self.assertTrue({"IR1", "R3", "AR2"} <= set(lake["coils"]))
        for ref, number in (("AL1", "1"), ("AL2", "1"), ("AR2", "7"), ("A", "1")):
            net = self.lake.terminal_nets[self.lake.terminal(ref, number=number)]
            self.assertEqual([net in r["live"] for r in self.d1], [False] * 5 + [True])
        self.assertEqual(sand["lag"], "delay")
        self.assertEqual(sand["lead"], "rest")
        self.assertEqual(set(sand["coils"]), {"TR1", "R2", "R3", "Time_Delay_Relay"})

    # Continuation arrows use two outline shapes with opposite anchor ends.
    @staticmethod
    def _arrow_tips(red):
        from tools.electrical.sequence_pdf import point_key

        tips = set()
        for path in red:
            items = path["items"]
            if len(items) not in (5, 6) or items[0][0] != "l":
                continue
            tips.add(point_key(items[0][1]))
            if len(items) == 5:
                tips.add(point_key((items[2][1] + items[3][1]) / 2))
        return tips

    # Compare every published step to the native wiring and the expected operating state.
    def test_published_sheets_match_native_wires_and_device_states(self):
        try:
            import pymupdf
        except ImportError:
            self.skipTest("Requires the document environment")
        from tools.electrical.sequence_pdf import LEVEL, RED, line_key, point_key, schematic_point

        guide = check_kicad.ROOT.parent / "guides/electrical_controller_reference_guide.pdf"
        with pymupdf.open(guide) as pdf:
            text = "\n".join(page.get_text() for page in pdf)
            self.assertIn(
                "Shaded circles mark proposed monitor connections. Verify installation on site.",
                " ".join(text.split()),
            )
            self.assertEqual(text.count("Interpreting Panel Indications"), 1)
            for removed in (
                "Controller Pickoffs",
                "Troubleshooting by",
                "Monitor Installation Interfaces",
                "Common Monitor Schematic",
                "Optional Monitor Interface",
                "Input Module Channels",
            ):
                self.assertNotIn(removed, text)
            pages = {
                title.split()[0]: number - 1
                for level, title, number in pdf.get_toc()
                if level == 3 and title.startswith(("D1.", "D2."))
            }
            self.assertEqual(len(pages), 14)
            for prefix, drawing, rows in (("D1", self.lake, self.d1), ("D2", self.sand, self.d2)):
                for n, row in enumerate(rows, 1):
                    ref = f"{prefix}.{n}"
                    page = pdf[pages[ref]]
                    page_text = page.get_text()
                    self.assertIn(ref, page_text)
                    self.assertIn("Fluid ", page_text)
                    art = page.get_drawings()
                    red = [
                        a
                        for a in art
                        if a.get("color")
                        and all(abs(x - y) < 0.01 for x, y in zip(a["color"], RED))
                    ]
                    tips = self._arrow_tips(red)
                    for position, name in drawing.flags.items():
                        tip = schematic_point(position)
                        self.assertEqual(
                            point_key(tip) in tips,
                            drawing.by_label(name) in row["live"],
                            (ref, name),
                        )
                    # Each page also outlines the powered alternator and one legend sample.
                    self.assertEqual(
                        sum(a["items"][0][0] == "re" for a in red), 2 + len(row["coils"]), ref
                    )
                    (water,) = [
                        a["rect"] for a in art if 0.19 < (a.get("fill_opacity") or 0) < 0.21
                    ]
                    (caption,) = page.search_for(LEVEL[row["event"]])
                    lines = {
                        line_key(item[1], item[2])
                        for a in red
                        for item in a["items"]
                        if item[0] == "l"
                    }
                    if prefix == "D1":
                        self.check_indicators(n, red, lines)
                        # All six captions align with the US Letter title block's left rule.
                        border = [
                            a["rect"]
                            for a in art
                            if a["items"][0][0] == "qu"
                            and a["rect"].width > 250
                            and a["rect"].y0 > page.rect.height / 2
                        ]
                        self.assertEqual(len(border), 1)
                        self.assertAlmostEqual(caption.x0, border[0].x0, places=1)
                        self.assertLess(caption.y1, border[0].y0)
                    if prefix == "D2" or row["event"] == "high":
                        self.assertTrue(water.contains(caption), ref)
                    for uid, wire in drawing.wires.items():
                        key = line_key(schematic_point(wire.start), schematic_point(wire.end))
                        expected = drawing.wire_nets[uid] in row["live"] or uid in row["sensing"]
                        self.assertEqual(key in lines, expected, (ref, uid))

    # Check physical indicators independently of relay outlines and the solver's live-net list.
    def check_indicators(self, n, red, lines):
        from tools.electrical.sequence_pdf import Point, line_key, point_key, schematic_point

        def pin(ref, number, value=None):
            """Locate each symbol using its native pins, including the repeated LA? references."""
            terminal = self.lake.terminal(ref, number=str(number), value=value)
            return schematic_point(self.lake.pins[terminal].position)

        circles = {
            point_key((a["rect"].tl + a["rect"].br) / 2) for a in red if a["items"][0][0] == "c"
        }
        for ref, value, on in (
            ("LA?", "Lead Light", n >= 3),
            ("LA?", "Lag Light", n >= 5),
            ("LA?", "P1 Run Light", n in (3, 5, 6)),
            ("LA?", "P2 Run Light", n >= 5),
            ("AL1", None, n == 6),
            ("AL2", None, n == 6),
            ("AL3", None, False),
            ("ALSF", None, False),
        ):
            center = (pin(ref, 1, value) + pin(ref, 2, value)) / 2
            self.assertEqual(point_key(center) in circles, on, (n, ref, value))
        horn = (pin("A", 1) + pin("A", 2)) / 2
        rim = line_key(horn + Point(-14.4, -24.48), horn + Point(14.4, -24.48))
        self.assertEqual(rim in lines, n == 6)
        for ref in ("R3", "R4"):
            feed, neutral = pin(ref, 7), pin(ref, 2)
            edge = Point(16.2 if ref == "R3" else -16.2, 0)
            self.assertEqual(line_key(feed, feed + edge) in lines, ref == "R3" and n == 6)
            self.assertNotIn(line_key(neutral, neutral - edge), lines)
