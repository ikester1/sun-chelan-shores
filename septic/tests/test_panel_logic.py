"""Measured controller requests replace timer/latch reconstruction without proving flow."""

import copy
import unittest
from core.configuration import load
from core.panel_logic import PanelObserver
from core.sand_filter_logic import SandFilterObserver
from core.panel_inputs import valid_record
from tests.observations import sample, sand


class PanelTests(unittest.TestCase):
    # Use the actual shared observer and ordinary installation settings.
    def setUp(self):
        self.c = copy.deepcopy(load("targets/simulator/config.json")["panel"])
        self.panel = PanelObserver(self.c)

    # Startup during a dose immediately reports measured ON without reconstructing its beginning.
    def test_startup_dose_and_rest_are_measured(self):
        x = sample(lead_request=True, s1_request=True)["inputs"]
        self.assertEqual(self.panel.observe(x, 100)["timer_phase"], "measured_on")
        x["s1_request"] = False
        self.assertEqual(self.panel.observe(x, 101)["timer_phase"], "measured_off")
        self.panel.reset()
        self.assertEqual(self.panel.observe(x, 500)["timer_phase"], "measured_off")
        self.assertFalse(hasattr(self.panel, "timer_origin"))

    # A selected working pump receives S1; S2 alone must not demand the disabled pump.
    def test_disabled_pump_and_correct_alternator_selection(self):
        for disabled in ("pump1", "pump2"):
            self.c["pump_modes"] = {"pump1": "auto", "pump2": "auto"}
            self.c["pump_modes"][disabled] = "off"
            p = PanelObserver(self.c)
            x = sample(lead_request=True, s1_request=True)["inputs"]
            expected = [disabled != "pump1", disabled != "pump2"]
            self.assertEqual(p.observe(x, 0)["possible_motor_states"], [expected])
            x.update(s1_request=False, s2_request=True)
            self.assertEqual(p.observe(x, 1)["possible_motor_states"], [[False, False]])

    # Both requests permit both contactors when both pumps are AUTO.
    def test_duplex_requests(self):
        x = sample(lead_request=True, s1_request=True, s2_request=True)["inputs"]
        self.assertEqual(self.panel.observe(x, 0)["possible_motor_states"], [[True, True]])

    # A quiet rest remains quiet even with latched demand; no missed-dose timer is invented.
    def test_rest_does_not_expire(self):
        for now in (0, 3900, 86400):
            view = self.panel.observe(sample(lead_request=True)["inputs"], now)
            self.assertEqual(view["possible_motor_states"], [[False, False]])
            self.assertFalse(view["dose_overdue"])

    # Permission loss prevents AUTO and Lakeside MAN, while Sand Filter MAN uses control L1.
    def test_permission_and_hand_supply_paths(self):
        self.c["pump_modes"] = {"pump1": "hand", "pump2": "off"}
        x = sample(auto_supply=False)["inputs"]
        self.assertEqual(
            PanelObserver(self.c).observe(x, 0)["possible_motor_states"], [[False, False]]
        )
        self.assertEqual(
            SandFilterObserver(self.c).observe(sand(auto_supply=False)["inputs"], 0)[
                "possible_motor_states"
            ],
            [[True, False]],
        )

    # Missing request evidence is invalid; raw Lakeside floats cannot substitute for controller inputs.
    def test_required_observations(self):
        for key in ("s1_request", "s2_request", "lead_request", "auto_supply", "control_power_ok"):
            x = sample()
            del x["inputs"][key]
            self.assertFalse(valid_record(x))
        self.assertFalse(
            valid_record(
                {
                    "ok": True,
                    "inputs": dict(
                        high_water=False,
                        lead_float=False,
                        stop_float=False,
                        lag_float=False,
                        pump1_running=False,
                        pump2_running=False,
                    ),
                }
            )
        )

    # Sand Filter S2 does not replace continuous untimed Lag demand.
    def test_sand_filter_lag_during_delay(self):
        x = sand(stop_supply=True, lead_request=True, lag_output=True)["inputs"]
        result = SandFilterObserver(self.c).observe(x, 0)
        self.assertTrue(result["lag_request"])
        self.assertFalse(result["s2_request"])
