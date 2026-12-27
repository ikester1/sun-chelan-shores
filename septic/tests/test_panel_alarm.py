"""Common alarm observation, durable totals and isolated inspection accounting."""

import copy
from core.monitoring_engine import Engine
from tests.station_fixture import StandaloneStation
from tests.observations import sample


class PanelAlarmTests(StandaloneStation):
    # Count episodes, accumulate known active seconds and keep independent High Water warnings.
    def test_alarm_totals_restart_and_status(self):
        for t, on in enumerate((False, True, True, False, True, True)):
            self.e.step(sample(panel_alarm=on), 1000 + t, t)
        self.assertEqual(self.e.s["panel_alarm"]["count"], 2)
        self.assertEqual(self.e.s["panel_alarm"]["seconds"], 2)
        self.assertIn("panel_alarm", self.e.s["alarms"])
        from core.sms_text import local_status_message as status_message

        self.assertIn("Panel alarm history: 2; total", status_message(self.e.snapshot(1005, 5)))
        self.assertTrue(self.e.checkpoint_counters(1006, 6, shutdown=True))
        again = Engine(self.c)
        self.assertEqual(again.s["panel_alarm"]["count"], 2)
        self.assertEqual(again.s["panel_alarm"]["seconds"], 2)
        self.e.step(sample(panel_alarm=True, high_water=True), 1006, 6)
        self.assertIn("high_water", self.e.s["alarms"])
        self.assertNotIn("panel_alarm", self.e.s["alarms"])

    # Paused readings cannot change the real alarm meter.
    def test_inspection_does_not_change_alarm_totals(self):
        before = copy.deepcopy(self.e.s["panel_alarm"])
        self.e.visits.times = (0, 900, 950, 1100)
        self.e.step(sample(panel_alarm=True), 1000, 0)
        self.e.step(sample(panel_alarm=True), 1005, 5)
        self.assertEqual(self.e.s["panel_alarm"], before)

    # Old raw-float files cannot be promoted into the required measured-input schema.
    def test_legacy_simulator_alarm_initialization(self):
        import json
        from core.panel_inputs import valid_record
        from targets.simulator.simulate import initialize_alarm_input

        path = self.path.parent / "legacy-inputs.json"
        original = {
            "ok": True,
            "inputs": {
                "high_water": True,
                "lag_float": True,
                "lead_float": True,
                "stop_float": True,
                "redundant_off_float": True,
                "pump1_running": False,
                "pump2_running": False,
            },
        }
        path.write_text(json.dumps(original))
        initialize_alarm_input(path)
        restored = json.loads(path.read_text())
        self.assertEqual(restored, original)
        self.assertFalse(valid_record(restored, self.c))
