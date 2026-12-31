"""Physical faults enter simulated contacts/motors; monitor rules remain unchanged."""

import copy
from pathlib import Path
import tempfile
import unittest
from zoneinfo import ZoneInfo
from core.configuration import load
from core.monitoring_engine import Engine
from targets.simulator.physical_system import PhysicalSystem, TankPanel
from targets.simulator.virtual_system import defaults


class ComponentFaultTests(unittest.TestCase):
    # Allocate a private plant and no-flow household state for each case.
    def setUp(self):
        self.c = defaults()
        self.model = PhysicalSystem(self.c, ZoneInfo("America/Los_Angeles"), 42, 1000, pump_seed=1)
        self.state = {"occupancy_mode": "fixed", "occupied_homes": 0, "seed": 42, "faults": {}}

    # Stuck contacts persist through water changes and generate each profile's actual pickoffs.
    def test_all_float_faults_and_recovery(self):
        for prefix in ("lake", "sand"):
            panel = getattr(self.model, prefix)
            for name in ("high", "lag", "lead", "stop", "ro"):
                for forced in (False, True):
                    with self.subTest(prefix=prefix, float=name, value=forced):
                        self.state["faults"] = {prefix: {"floats": {name: forced}}}
                        for level in (0, 60, 0):
                            panel.water = level * self.c[prefix + "_gallons_per_inch"]
                            self.model.update(self.model.last, self.state)
                            self.assertEqual(panel.contacts[name], forced)
                        self.state["faults"] = {}
                        self.model.update(self.model.last, self.state)
                        self.assertFalse(panel.contacts[name])

    # HAND/OFF/AUTO remains independent of a motor failure or hydraulic failure.
    def test_pump_modes_failures_and_flow(self):
        for prefix in ("lake", "sand"):
            panel = getattr(self.model, prefix)
            panel.water = 60 * self.c[prefix + "_gallons_per_inch"]
            for mode in ("hand", "off", "auto"):
                for fault in ("healthy", "no_start", "no_flow"):
                    with self.subTest(prefix=prefix, mode=mode, fault=fault):
                        panel.faults = [fault, fault]
                        panel.modes = [mode, mode]
                        panel.evaluate(1000)
                        if mode == "off":
                            self.assertFalse(any(panel.commands))
                            self.assertFalse(any(panel.running))
                        if fault == "no_start":
                            self.assertFalse(any(panel.running))
                        observations = panel.inputs()
                        self.assertEqual(
                            [observations["pump1_running"], observations["pump2_running"]],
                            panel.running,
                        )
                        if mode == "hand":
                            self.assertEqual(panel.running, [fault != "no_start"] * 2)
                        if mode == "hand":
                            self.assertTrue(all(panel.commands))
                        flow = self.model.varied_flow(prefix, panel, 1000)
                        if fault in ("no_flow", "no_start") or mode == "off":
                            self.assertEqual(flow, 0)
                        elif mode == "hand":
                            self.assertGreater(flow, 0)

    # Lag during a dose pause gets its own concise phase without losing the dose timer.
    def test_lake_pause_lag_both_idle_and_power(self):
        p = TankPanel(self.c, "lake")
        self.assertEqual(p.sequence(0)["phase"], "Idle")
        p.water = 60 * self.c["lake_gallons_per_inch"]
        p.evaluate(1000)
        self.assertEqual(p.sequence(1000)["phase"], "Both")
        at = 1000 + self.c["lake_on_seconds"] + 1
        p.evaluate(at)
        seq = p.sequence(at)
        self.assertEqual(seq["phase"], "Lag")
        self.assertIsNotNone(seq["remaining"])
        p.powered = False
        p.evaluate(at)
        self.assertEqual(p.sequence(at)["phase"], "Power OFF")
        self.assertFalse(any(p.sequence(at)["requests"]))

    # A temporary contact override releases naturally; persistent failure has priority.
    def test_persistent_fault_does_not_expire_with_water(self):
        for prefix in ("lake", "sand"):
            p = getattr(self.model, prefix)
            self.model.force_float(prefix, "high", True)
            self.assertTrue(p.contacts["high"])
            p.water = 60 * self.c[prefix + "_gallons_per_inch"]
            p.evaluate(1001)
            p.water = 0
            p.evaluate(1002)
            self.assertFalse(p.contacts["high"])
            p.float_faults = {"high": True}
            p.evaluate(1003)
            self.assertTrue(self.model.signals(prefix)["high_water"])
            p.float_faults = {}
            p.evaluate(1004)
            self.assertFalse(self.model.signals(prefix)["high_water"])

    # The actual shared monitor detects and clears high water caused solely by a physical fault.
    def test_float_fault_through_monitor_observer(self):
        for prefix, profile in (("lake", "lakeside"), ("sand", "sand_filter")):
            with tempfile.TemporaryDirectory(dir="/dev/shm") as directory:
                c = copy.deepcopy(load("targets/simulator/config.json"))
                c.update(
                    panel_profile=profile,
                    station_role="standalone",
                    partner={"number": ""},
                    recipients=[],
                    volatile_directory=directory,
                    counter_snapshot_directory=directory + "/meters",
                    subscriptions_file=directory + "/phones",
                )
                engine = Engine(c)
                p = getattr(self.model, prefix)
                p.water = 60 * self.c[prefix + "_gallons_per_inch"]
                p.float_faults = {"high": True}
                p.evaluate(1000)
                engine.step({"ok": True, "inputs": self.model.signals(prefix)}, 999, -1)
                self.assertNotIn("high_water", engine.s["alarms"])
                engine.step({"ok": True, "inputs": self.model.signals(prefix)}, 1000, 0)
                self.assertIn("high_water", engine.s["alarms"])
                p.water = 0
                p.float_faults = {}
                p.evaluate(1001)
                engine.step({"ok": True, "inputs": self.model.signals(prefix)}, 1001, 1)
                self.assertIn("high_water", engine.s["alarms"])
                self.assertEqual(engine.s["quality"], "good")
                self.assertTrue(Path(directory).exists())
