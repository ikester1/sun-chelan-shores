"""Simulator-only reuse preserves edits, failures and common monitor observations."""

import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo
from targets.simulator.physical_system import PhysicalSystem
from targets.simulator.virtual_system import (
    defaults,
    load_settings,
    save_settings,
    _settings_snapshot,
)
from targets.simulator.simulate import simulation_action
from tests.simulator_fixture import SimulatorPair


class SettingsReuseTests(unittest.TestCase):
    # Use private missing/saved settings and confirm public copies cannot poison reuse.
    def test_defaults_external_edits_and_public_ownership(self):
        with tempfile.TemporaryDirectory() as folder:
            c = {"subscriptions_file": folder + "/phones"}
            first = _settings_snapshot(c)
            self.assertIs(first, _settings_snapshot(c))
            expected_head = first["lake_curve"][0][1]
            public = load_settings(c)
            public["lake_curve"][0][1] = 1
            self.assertEqual(_settings_snapshot(c)["lake_curve"][0][1], expected_head)
            save_settings(c, {**defaults(), "homes": 5})
            self.assertEqual(_settings_snapshot(c)["homes"], 5)
            path = Path(folder) / "virtual-system.json"
            stamp = path.stat().st_mtime_ns
            data = json.loads(path.read_text())
            data["homes"] = 6
            path.write_text(json.dumps(data))
            os.utime(path, ns=(stamp, stamp))
            self.assertEqual(_settings_snapshot(c)["homes"], 6)
            path.write_text("broken")
            with self.assertRaises(ValueError):
                _settings_snapshot(c)
            path.unlink()
            self.assertEqual(_settings_snapshot(c)["homes"], 4)

    # Repeated same-instant reads do no plant work; water/control changes still apply immediately.
    def test_model_reuse_and_invalidations(self):
        c = defaults()
        model = PhysicalSystem(c, ZoneInfo("America/Los_Angeles"), 42, 1000)
        state = {"occupancy_mode": "fixed", "occupied_homes": 0, "faults": {}}
        model.update(1000, state)
        with patch.object(model.lake, "evaluate", wraps=model.lake.evaluate) as evaluate:
            model.update(1000, copy.deepcopy(state))
            self.assertEqual(evaluate.call_count, 0)
            model.set_level("lake", {"high_water": True})
            evaluate.reset_mock()
            model.update(1000, state)
            self.assertGreater(evaluate.call_count, 0)
            evaluate.reset_mock()
            model.update(1000, state)
            self.assertEqual(evaluate.call_count, 0)
            state["faults"] = {"lake": {"pump1": "off"}}
            model.update(1000, state)
            self.assertFalse(model.lake.running[0])
            model.reset_water("empty")
            model.update(1000, state)
            self.assertEqual(model.lake.water, 0)
            model.lake.water = 100
            evaluate.reset_mock()
            model.update(1000, state)
            self.assertGreater(evaluate.call_count, 0)


class IdleRecognitionTests(SimulatorPair):
    # Read stable permission as idle, but preserve demand, failures, pending rules and TEST exclusions.
    def test_sand_permission_without_demand(self):
        sand = self.pair.stations[1]
        simulation_action(sand.source, updates={"stop_supply": True})
        self.step(1)
        self.assertFalse(self.pair.quiet())
        self.step(1)
        self.assertTrue(self.pair.quiet())
        for inputs in ({"lead_request": True}, {"lag_output": True}, {"pump1_running": True}):
            simulation_action(sand.source, updates=inputs)
            self.assertFalse(self.pair.quiet())
            simulation_action(sand.source, updates={key: False for key in inputs})
            self.step(1)
        sand.engine.pending_rules["test"] = 1
        self.assertFalse(self.pair.quiet())
        sand.engine.pending_rules.clear()
        simulation_action(sand.source, scenario="fault")
        self.assertFalse(self.pair.quiet())

    # Idle skipping retains observation quality and cannot hide a new demand or Lakeside latch.
    def test_permission_jump_and_lakeside_conservatism(self):
        from targets.simulator.simulation_clock import read_control

        sand = self.pair.stations[1]
        simulation_action(sand.source, updates={"stop_supply": True})
        self.step(1)
        self.step(1)
        state = {**read_control(self.c), "rate": 100000}
        mono = self.pair.clock.monotonic()
        instant = self.pair.next_instant(mono + 300, state)
        self.assertGreater(instant - mono, 1)
        for station in self.pair.stations:
            station.engine.last_mono = instant - 1
        self.pair.clock.mono = instant
        self.pair.clock.wall += instant - mono
        for station in self.pair.stations:
            station.sample(state)
            self.assertEqual(station.engine.s["quality"], "good")
            self.assertFalse(station.engine.s["alarms"])
            self.assertEqual(
                sum(p["observed_runtime_seconds"] for p in station.engine.s["pumps"].values()), 0
            )
        simulation_action(self.pair.stations[0].source, updates={"lead_request": True})
        self.step(1)
        self.assertFalse(self.pair.quiet())

    # Important conditions remain available while detailed panes are frozen for fast operation.
    def test_lightweight_critical_conditions(self):
        from targets.simulator.simulation_clock import critical_conditions

        self.assertEqual(critical_conditions(), [])
        engine = self.pair.stations[0].engine
        engine.alarm("high_water", True, engine.clock.time())
        self.assertTrue(any("Septic tank level too high" in line for line in critical_conditions()))

        engine.alarm("high_water", False, engine.clock.time())
        self.assertEqual(critical_conditions(), [])
        self.assertTrue(
            any("Previous warning:" in line for line in critical_conditions(include_previous=True))
        )
