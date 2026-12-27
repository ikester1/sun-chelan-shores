"""Independent Sand Filter expectations from the native drawing and pickoff worklist."""

from pathlib import Path
import unittest

from targets.simulator.physical_system import TankPanel
from targets.simulator.virtual_system import defaults
from tools import check_kicad as cad
from tools.electrical.connectivity import read
from tools.electrical.sandfilter import Inputs, Mode, SandFault, SandPanel


class SandFilterAnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.drawing = read(
            cad.ROOT / Path("docs/engineering/sandfilter-schematic/sandfilter-controller.kicad_sch")
        )

    def panel(self):
        return SandPanel(self.drawing, 540, 3600, 1620, 240)

    def test_pickoffs_keep_control_motor_and_stop_paths_distinct(self):
        p = self.panel()
        standby = p.step(Inputs(0, True, False, False))["pickoffs"]
        self.assertEqual({key for key, state in standby.items() if state}, {"IN1", "IN2", "IN8"})
        drawdown = p.step(Inputs(1, True, True, True))["pickoffs"]
        self.assertEqual(
            {key for key, state in drawdown.items() if state},
            {"IN1", "IN2", "IN3", "IN4", "IN6", "IN8", "IN9"},
        )
        high = p.step(Inputs(2, False, True, False, high_wet=True))["pickoffs"]
        self.assertTrue(high["IN0"] and high["IN3"] and high["IN8"])
        self.assertFalse(high["IN1"])
        dry = p.step(Inputs(3, False, False, False))["pickoffs"]
        self.assertEqual({key for key, state in dry.items() if state}, {"IN2"})

    def test_lag_delay_shot_and_interlock(self):
        p = self.panel()
        first = p.step(Inputs(0, True, True, True, True))["pickoffs"]
        self.assertTrue(first["IN5"] and first["IN9"])
        self.assertFalse(first["IN10"])
        for second, expect_lag in (
            (540, False),
            (2159, False),
            (2160, True),
            (2399, True),
            (2400, False),
        ):
            state = p.step(Inputs(second, True, True, False, True))["pickoffs"]
            self.assertTrue(state["IN4"] and state["IN5"])
            self.assertFalse(state["IN9"])
            self.assertEqual(state["IN10"], expect_lag)

    def test_starter_open_removes_current_but_leaves_manual_coil_on(self):
        e = Inputs(0, False, False, False, modes=(Mode.MAN, Mode.OFF))
        state = self.panel().step(e, SandFault("MS1", "open"))
        self.assertIn("M1", state["coils"])
        self.assertFalse(state["pickoffs"]["IN6"])
        self.assertFalse(state["pickoffs"]["IN7"])
        self.assertFalse(state["starter_path_permissive"][0])
        self.assertFalse(state["pickoffs"]["IN8"])

    def test_timer_loss_keeps_lead_latched_and_allows_delayed_lag(self):
        p = self.panel()
        fault = SandFault("Time_Delay_Relay", "no-actuation")
        p.step(Inputs(0, True, True, True, True), fault)
        after = p.step(Inputs(1620, True, True, False, True), fault)["pickoffs"]
        self.assertTrue(after["IN4"] and after["IN10"])
        self.assertFalse(after["IN9"])

    def test_simulator_agrees_with_reviewed_normal_sand_filter_sequence(self):
        p = self.panel()
        sim = TankPanel(defaults(), "sand")
        mappings = (
            "high_water",
            "redundant_off_float",
            "control_power_ok",
            "stop_supply",
            "lead_request",
            "lag_output",
            "pump1_running",
            "pump2_running",
            "auto_supply",
            "s1_request",
            "s2_request",
        )
        for event in (
            Inputs(0, True, False, False),
            Inputs(1, True, True, True),
            Inputs(5, True, True, False, True),
            Inputs(541, True, True, False, True),
            Inputs(2161, True, True, False, True),
            Inputs(2401, True, True, False, True),
            Inputs(2500, True, False, False),
        ):
            sim.float_faults = dict(
                zip(
                    ("ro", "stop", "lead", "lag", "high"),
                    (
                        event.redundant_off_wet,
                        event.stop_wet,
                        event.lead_wet,
                        event.lag_wet,
                        event.high_wet,
                    ),
                    strict=True,
                )
            )
            sim.evaluate(event.second)
            state = p.step(event)["pickoffs"]
            with self.subTest(second=event.second):
                self.assertEqual(
                    {name: state[f"IN{index}"] for index, name in enumerate(mappings)}, sim.inputs()
                )
