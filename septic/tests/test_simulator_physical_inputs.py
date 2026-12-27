"""Household inflow, float edges and displayed controller requests without a running pair."""

import unittest
from zoneinfo import ZoneInfo
from targets.simulator.physical_system import TankPanel, display_interval
from targets.simulator.virtual_system import Households, defaults


class PhysicalInputTests(unittest.TestCase):
    # A forced empty home supplies effluent without changing the fixed activity selection.
    def test_house_toggle_affects_flow_and_releases(self):
        h = Households(defaults(), ZoneInfo("America/Los_Angeles"), 42)
        state = {"occupancy_mode": "fixed", "occupied_homes": 0, "season": "all"}
        wall = 1793908800
        self.assertEqual(h.occupied_ids(wall, state), [])
        h.toggle(0, wall, state)
        self.assertEqual(h.occupied_ids(wall, state), [0])
        from datetime import datetime

        day = datetime.fromtimestamp(wall, h.zone).date()
        self.assertTrue(h.pulses(day, state))
        state["occupied_homes"] = 1
        self.assertEqual(h.occupied_ids(wall, state), [0])
        self.assertEqual(h.overrides, {})
        h.toggle(0, wall, state)
        self.assertEqual(h.occupied_ids(wall, state), [])
        self.assertEqual(h.pulses(day, state), [])

    # Requested pumping remains visible even when feedback fails to start.
    def test_panel_request_independent_of_feedback(self):
        c = defaults()
        p = TankPanel(c, "lake")
        p.water = (c["lake_lead_inches"] + 1) * c["lake_gallons_per_inch"]
        p.faults = ["no_start", "no_start"]
        p.evaluate(100)
        seq = p.sequence(100)
        self.assertEqual(seq["phase"], "Dosing")
        self.assertTrue(any(seq["requests"]))
        self.assertFalse(any(p.running))
        p.powered = False
        p.evaluate(101)
        self.assertEqual(p.sequence(101)["phase"], "Power OFF")

    # Counters count actual contact rising edges, not repeated polls or power status.
    def test_float_on_edges(self):
        p = TankPanel(defaults(), "lake")
        baseline = dict(p.float_ons)
        p.water = 55 * defaults()["lake_gallons_per_inch"]
        p.evaluate(10)
        p.evaluate(11)
        self.assertEqual(p.float_ons["high"], baseline["high"] + 1)
        p.float_faults = {"high": False}
        p.evaluate(12)
        p.float_faults = {}
        p.evaluate(13)
        self.assertEqual(p.float_ons["high"], baseline["high"] + 2)

    # Departure adds a fixed fifty gallons over two hours, without unbounded history or re-triggering.
    def test_departure_surge_and_activity_suppression(self):
        h = Households(defaults(), ZoneInfo("UTC"), 42)
        state = {"occupancy_mode": "fixed", "occupied_homes": 1}
        h.rate(43200, state)
        empty = {**state, "occupied_homes": 0}
        rate, deadline = h.rate(43200, empty)
        self.assertAlmostEqual(rate * 7200, 50)
        self.assertEqual(deadline, 50400)
        self.assertAlmostEqual(h.rate(46800, empty)[0] * 7200, 50)
        self.assertEqual(h.rate(47000, {**empty, "_suppress_inflow": True})[0], 0)
        self.assertEqual(h.rate(50400, empty)[0], 0)
        self.assertFalse(h.departures)

    # Compact text changes stay outside installed messages and preserve meaningful units.
    def test_compact_intervals(self):
        self.assertEqual(display_interval(0), "<1 sec")
        self.assertEqual(display_interval(7200), "2 hr")
        self.assertEqual(display_interval(270, precise=True), "4 min 30 sec")
