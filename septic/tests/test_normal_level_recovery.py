"""Recovery at Lead/Stop with a separate high-water threshold follow-up."""

import unittest
from unittest.mock import patch
from tests.observations import SettledEngine
from core.homeowner_status import RECOVERED
from tests.private_station import Clock, private_root, standalone
from tests.observations import hold_inputs, sample, sand


class NormalLevelRecoveryTests(unittest.TestCase):
    # Give each rule check private storage and one subscribed phone.
    def setUp(self):
        self.c = standalone(private_root(self))
        self.c["recipients"] = ["+12065550101"]
        self.clock = Clock()
        self.engine = SettledEngine(self.c, clock=self.clock)

    # Feed a fresh valid observation with controlled elapsed time.
    def step(self, t, **changes):
        self.clock.t = t
        reading = sand if self.engine.c["panel_profile"] == "sand_filter" else sample
        self.engine.step(reading(**changes))

    # Lead must clear before recovery; clearing Lag alone is insufficient.
    def test_stable_normal_level_not_just_high_threshold(self):
        self.step(0, lead_request=True, s1_request=True, s2_request=True, high_water=True)
        hold_inputs(self.step, range(1, 400), lead_request=True, s1_request=True, s2_request=True)
        self.assertIn("high_water", self.engine.s["alarms"])
        hold_inputs(self.step, range(400, 701), lead_request=True, s1_request=True)
        texts = [m["message"] for m in self.engine.outbox]
        self.assertEqual(texts.count(RECOVERED), 0)
        hold_inputs(self.step, range(701, 1062))
        self.assertEqual(
            sum(
                "The septic tank level is back to normal." in m["message"]
                for m in self.engine.outbox
            ),
            1,
        )
        self.assertTrue(
            any(
                "arrange for a plumber to check the pumps" in m["message"]
                for m in self.engine.outbox
            )
        )
        self.assertFalse(any("Expect another" in m for m in texts))

    # Full queues cannot silently discard recovery and close the episode.
    def test_rejected_recovery_is_retried(self):
        self.step(0, lead_request=True, s1_request=True, s2_request=True, high_water=True)
        hold_inputs(self.step, range(1, 361))
        with patch.object(self.engine, "sms", return_value=False):
            self.step(361)
        self.assertTrue(self.engine.household.water_pending)
        self.step(362)
        self.assertFalse(self.engine.household.water_pending)
        self.assertNotIn("high_water", self.engine.s["alarms"])
        self.assertEqual(
            sum(m["message"].partition("\n")[2] == RECOVERED for m in self.engine.outbox), 1
        )

    # Sand Filter recovery waits for Stop when raw Lead is not observed.
    def test_sand_filter_waits_for_stop_and_latch_clear(self):
        self.c["panel_profile"] = "sand_filter"
        self.engine = SettledEngine(self.c, clock=self.clock)
        self.step(
            0,
            high_water=True,
            control_power_ok=True,
            stop_supply=True,
            lead_request=True,
            lag_output=True,
        )
        hold_inputs(
            self.step,
            range(1, 400),
            control_power_ok=True,
            stop_supply=True,
            lead_request=True,
            lag_output=True,
        )
        self.assertIn("high_water", self.engine.s["alarms"])
        hold_inputs(
            self.step, range(400, 701), control_power_ok=True, stop_supply=True, lead_request=True
        )
        self.assertEqual(
            sum(m["message"].partition("\n")[2] == RECOVERED for m in self.engine.outbox), 0
        )
        hold_inputs(self.step, range(701, 1062), control_power_ok=True)
        self.assertEqual(
            sum(m["message"].partition("\n")[2] == RECOVERED for m in self.engine.outbox), 1
        )

    # Both consumers share one qualification update; invalid reads cannot advance it.
    def test_qualification_has_one_owner_per_sample(self):
        with patch.object(
            self.engine.water_levels, "observe", wraps=self.engine.water_levels.observe
        ) as qualify:
            self.step(0, lead_request=True, s1_request=True, s2_request=True, high_water=True)
            levels = ["normal", "relief"]
            self.assertEqual([c.args[0] for c in qualify.call_args_list], levels)
            self.step(1)
            self.assertEqual([c.args[0] for c in qualify.call_args_list], levels * 2)
            self.assertEqual(self.engine.water_levels["normal"], 1)
            qualify.reset_mock()
            self.clock.t = 2
            self.engine.step({"ok": False})
            qualify.assert_not_called()
            self.assertFalse(self.engine.water_levels)
            self.step(3)
            self.assertEqual([c.args[0] for c in qualify.call_args_list], levels)
            self.assertEqual(self.engine.water_levels["normal"], 3)
