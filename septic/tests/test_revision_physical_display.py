"""Revision wire fidelity and physical observations independent of monitor state."""

import re
import unittest
from core.software_version import VERSION, PROTOCOL_VERSION, TARGET_REVISIONS, version_for
from core.inter_monitor_protocol import encode, frame, assemble
from targets.simulator.physical_system import TankPanel
from targets.simulator.virtual_system import defaults


class RevisionPhysicalTests(unittest.TestCase):
    # Version strings retain independent integer components through actual hook-safe frames.
    def test_revision_wire_round_trip(self):
        self.assertRegex(VERSION, r"^\d+\.\d+$")
        for version in (VERSION, version_for("advantech"), "12.100", "100.12", "0.3.0-dev.25"):
            parts = [
                frame(s)
                for s in encode(
                    "12",
                    {
                        "kind": "ack",
                        "operation": "sysinfo",
                        "reply": "1",
                        "text": "Software: " + version,
                    },
                )
            ]
            transfer = {
                "schema": parts[0]["schema"],
                "count": len(parts),
                "parts": {p["index"]: p["chunk"] for p in parts},
            }
            self.assertEqual(assemble("12", transfer)["text"], "Software: " + version)
            self.assertTrue(
                all(
                    re.fullmatch(r"[^ =\s]+", s) and len(s) <= 160
                    for s in encode(
                        "12",
                        {
                            "kind": "ack",
                            "operation": "sysinfo",
                            "reply": "1",
                            "text": "Software: " + version,
                        },
                    )
                )
            )

    # Per-target builds share the protocol generation without conflating target executable revisions.
    def test_build_selected_target_revisions(self):
        self.assertEqual(VERSION, version_for("simulator"))
        for target, revision in TARGET_REVISIONS.items():
            self.assertEqual(
                tuple(map(int, version_for(target).split("."))), (PROTOCOL_VERSION, revision)
            )
        with self.assertRaises(KeyError):
            version_for("unknown")

    # Actual alarm meters and motors exist without a monitor and survive its conceptual absence.
    def test_physical_alarm_and_motor(self):
        for prefix in ("lake", "sand"):
            p = TankPanel(defaults(), prefix)
            p.water = 55 * defaults()[prefix + "_gallons_per_inch"]
            p.evaluate(1000)
            p.evaluate(1010)
            self.assertTrue(p.alarm_meter["active"])
            self.assertEqual(p.alarm_meter["count"], 1)
            self.assertEqual(p.alarm_meter["seconds"], 10)
            p.water = 0
            p.evaluate(1020)
            p.evaluate(1030)
            self.assertEqual(p.alarm_meter["active"], prefix == "lake")
            p.powered = False
            p.evaluate(1040)
            self.assertFalse(any(p.running))
            self.assertFalse(p.alarm_meter["active"])

    # Panel hours count energized contactors, including a failed motor or No Flow.
    def test_physical_runtime_meter(self):
        for prefix in ("lake", "sand"):
            p = TankPanel(defaults(), prefix)
            p.modes = ["hand", "off"]
            p.water = 40 * defaults()[prefix + "_gallons_per_inch"]
            p.evaluate(1000)
            p.evaluate(1060)
            self.assertEqual(p.starts, [1, 0])
            self.assertEqual(p.runtime, [60, 0])
            p.faults[0] = "no_flow"
            p.evaluate(1090)
            self.assertEqual(p.runtime, [90, 0])
            p.powered = False
            p.evaluate(1100)
            p.evaluate(1200)
            self.assertEqual(p.runtime, [100, 0])
            self.assertEqual(p.starts, [1, 0])

    # Panel starts increment only on rising contactor edges; motor failure does not stop meters.
    def test_start_edges_and_accumulated_hours(self):
        for prefix in ("lake", "sand"):
            p = TankPanel(defaults(), prefix)
            p.water = 40 * defaults()[prefix + "_gallons_per_inch"]
            p.modes = ["hand", "off"]
            p.evaluate(1000)
            p.evaluate(1060)
            self.assertEqual(p.starts, [1, 0])
            self.assertEqual(p.runtime, [60, 0])
            p.modes = ["off", "off"]
            p.evaluate(1120)
            p.evaluate(1180)
            self.assertEqual(p.starts, [1, 0])
            self.assertEqual(p.runtime, [120, 0])
            p.faults[0] = "no_start"
            p.modes = ["hand", "off"]
            p.evaluate(1240)
            self.assertEqual(p.starts, [2, 0])
            self.assertEqual(p.runtime, [120, 0])
            self.assertFalse(p.running[0])
            self.assertTrue(p.commands[0])
            p.faults[0] = "no_flow"
            p.evaluate(1300)
            p.evaluate(1360)
            self.assertEqual(p.starts, [2, 0])
            self.assertEqual(p.runtime, [240, 0])

    def test_failed_motor_leaves_panel_lamps_and_meters_active_at_both_stations(self):
        from types import SimpleNamespace
        from targets.simulator.simulation_clock import panel_lamps

        panels = {name: TankPanel(defaults(), name) for name in ("lake", "sand")}
        model = SimpleNamespace(**panels)
        for name, p in panels.items():
            with self.subTest(station=name):
                p.water = 40 * p.c[name + "_gallons_per_inch"]
                p.modes = ["hand", "off"]
                p.faults[0] = "no_start"
                p.evaluate(1000)
                p.evaluate(1060)
                self.assertEqual(p.running, [False, False])
                self.assertEqual(p.commands, [True, False])
                self.assertEqual(panel_lamps(model, 1060)[name]["pumps"], [True, False])
                self.assertEqual(p.starts, [1, 0])
                self.assertEqual(p.runtime, [60, 0])
                p.powered = False
                p.evaluate(1070)
                p.evaluate(1100)
                self.assertEqual(panel_lamps(model, 1100)[name]["pumps"], [False, False])
                self.assertEqual(p.runtime, [70, 0])
