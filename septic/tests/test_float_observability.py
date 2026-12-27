"""Partial consistency checks use real pickoffs only."""

import unittest
from types import SimpleNamespace
from core.panel_inputs import float_positions, sequence_conflicts
from targets.simulator.physical_system import PhysicalSystem, TankPanel
from targets.simulator.virtual_system import defaults
from targets.simulator.simulation_clock import panel_lamps
from zoneinfo import ZoneInfo


# Supply complete, powered controller observations without adding raw float fields.
def signals(sand=False, **changes):
    x = dict(
        control_power_ok=True,
        auto_supply=True,
        high_water=False,
        s1_request=False,
        s2_request=False,
        lead_request=False,
        pump1_running=False,
        pump2_running=False,
    )
    x.update(
        dict(redundant_off_float=True, stop_supply=True, lag_output=False)
        if sand
        else dict(panel_alarm=False)
    )
    return {**x, **changes}


class FloatObservabilityTests(unittest.TestCase):
    # Independent Lead is never invented from a latch; unavailable power masks all positions.
    def test_conditional_positions(self):
        for sand in (False, True):
            for inputs in (None, signals(sand), signals(sand, control_power_ok=False)):
                positions = float_positions(inputs, sand)
                self.assertIsNone(positions["lead_float"])
                if inputs is None or not inputs["control_power_ok"]:
                    self.assertTrue(all(value is None for value in positions.values()))
            x = signals(sand, lead_request=True)
            p = float_positions(x, sand)
            self.assertIsNone(p["lead_float"])
            self.assertEqual(sum(v is not None for v in p.values()), 4 if sand else 3)
            self.assertIsNone(float_positions(signals(sand, auto_supply=False), sand)["lag_float"])
        self.assertIsNone(float_positions(signals(False), False)["lag_float"])
        self.assertIs(float_positions(signals(False, s2_request=True), False)["lag_float"], True)
        self.assertIs(float_positions(signals(False, lead_request=True), False)["lag_float"], False)
        p = float_positions(signals(True, stop_supply=False), True)
        self.assertIs(p["stop_float"], False)
        self.assertIsNone(p["lag_float"])

    # Independent High/RO and supplied Stop checks remain useful when other readings are masked.
    def test_independent_checks_survive_masking(self):
        for sand in (False, True):
            x = signals(sand, high_water=True, auto_supply=False)
            if sand:
                x["redundant_off_float"] = False
            self.assertIn(
                {"higher": "High Water", "lower": "Redundant Off"}, sequence_conflicts(x, sand)
            )
            x = signals(sand, auto_supply=False)
            self.assertIsNone(sequence_conflicts(x, sand))
        x = signals(True, high_water=True, stop_supply=False)
        self.assertIn({"higher": "High Water", "lower": "Stop supply"}, sequence_conflicts(x, True))
        self.assertNotIn(
            {"higher": "High Water", "lower": "Lag demand"}, sequence_conflicts(x, True)
        )

    # Display projection cannot read float contacts or actual motor-running shortcuts.
    def test_panel_lamps_accept_circuit_outputs_only(self):
        class Circuit:
            powered = True
            latched = True
            origin = 0
            commands = [True, False]
            c = {
                "lake_on_seconds": 270,
                "lake_off_seconds": 3330,
                "sand_on_seconds": 540,
                "sand_off_seconds": 3060,
            }

            # Expose only the modeled electrical observations.
            def inputs(self):
                return signals(
                    True, lead_request=True, s2_request=True, lag_output=False, pump1_running=False
                )

            @property
            def contacts(self):
                raise AssertionError("Display bypassed panel circuitry")

            @property
            def running(self):
                raise AssertionError("Display mistook motor operation for contactor voltage")

        result = panel_lamps(SimpleNamespace(lake=Circuit(), sand=Circuit()), 600)
        self.assertTrue(result["lake"]["lag"])
        self.assertFalse(result["sand"]["lag"])
        self.assertEqual(result["lake"]["pumps"], [True, False])
        self.assertIsNotNone(result["lake"]["pause_seconds"])

    # Actual held floats remain visible with panel power removed; electrical indications disappear.
    def test_physical_tree_survives_power_and_monitor_masking(self):
        model = PhysicalSystem(
            defaults(), ZoneInfo("America/Los_Angeles"), 42, 1800000000, pump_seed=42
        )
        for prefix in ("lake", "sand"):
            panel = getattr(model, prefix)
            panel.float_faults = dict.fromkeys(("high", "lag", "lead", "stop", "ro"), True)
            panel.powered = False
            panel.evaluate(model.last)
            self.assertTrue(all(panel.contacts.values()))
            self.assertTrue(
                all(
                    value is None
                    for value in float_positions(panel.inputs(), prefix == "sand").values()
                )
            )
        snapshot = model.snapshot({"occupancy_mode": "fixed", "occupied_homes": 0})
        self.assertFalse(any(snapshot["panel_alarms"].values()))
        for tree in snapshot["float_states"].values():
            self.assertTrue(all(tree.values()))

    # Pressing Silence without an active horn is harmless and never pre-silences a future alarm.
    def test_silence_is_always_safe_to_press(self):
        panel = TankPanel(defaults(), "lake")
        panel.float_faults = dict(ro=True, high=False)
        panel.evaluate(1)
        panel.alarm_action("silence")
        self.assertFalse(panel.silenced)
        panel.float_faults["high"] = True
        panel.evaluate(2)
        self.assertTrue(panel.alarm_box()["horn"])
        panel.alarm_action("silence")
        panel.alarm_action("silence")
        self.assertFalse(panel.alarm_box()["horn"])
        self.assertTrue(panel.alarm_box()["high"])
        panel.float_faults["high"] = False
        panel.evaluate(3)
        self.assertFalse(panel.silenced)
        panel.float_faults["high"] = True
        panel.evaluate(4)
        self.assertTrue(panel.alarm_box()["horn"])
