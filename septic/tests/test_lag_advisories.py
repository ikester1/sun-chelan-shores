"""Shared two-stage advisories, valid Lead/Stop recovery and bounded delivery."""

import unittest
from unittest.mock import patch
from tests.observations import SettledEngine
from core.homeowner_status import RECOVERED, HIGH_FELL, HIGH_RECOVERING, homeowner_message
from core.panel_inputs import names_for
from core.sms_text import ALARM_TEXT, alarm_message, LAG_CLEARED, report_text, warning_context
from tests.observations import hold_inputs, sample
from tests.private_station import Clock, private_root, standalone


class LagAdvisoryTests(unittest.TestCase):
    # Isolate saved episodes and use an ordinary subscribed test recipient.
    def setUp(self):
        self.folder = private_root(self)
        self.clock = Clock()

    # Select a real panel schema while leaving unknown manual selectors unconstrained.
    def station(self, sand=False):
        c = standalone(self.folder, sand=sand)
        c.update(recipients=["+12065550101"], long_run_seconds=7200)
        c["panel"]["pump_modes"] = {"pump1": "unknown", "pump2": "unknown"}
        self.e = SettledEngine(c, clock=self.clock)
        self.e.subscriptions.command("+12065550101", "UPDATES OFF")
        self.sand = sand

    # Supply one valid second, with optional faults, through the actual engine.
    def tick(self, t, lag=False, demand=False, high=False, valid=True, powered=True):
        self.clock.t = t
        x = dict.fromkeys(names_for(self.e.c), False)
        x.update(control_power_ok=powered, auto_supply=powered)
        if self.sand:
            x.update(
                control_power_ok=powered,
                auto_supply=powered,
                redundant_off_float=True,
                stop_supply=demand,
                lead_request=demand,
                lag_output=lag,
                high_water=high,
            )
        else:
            x.update(lead_request=demand, s2_request=lag, high_water=high)
        self.e.step({"ok": valid, "inputs": x} if valid else {"ok": False, "error": "test outage"})

    # Compare water-policy bodies; test_handling independently checks reminder time decoration.
    def texts(self):
        bodies = [
            row["message"].partition("\n")[2].split("\n  First noticed ", 1)[0]
            for row in self.e.outbox
        ]
        return [
            body.partition("\n")[2].lstrip()
            if body.startswith(("LIMIT WATER USE\n", "STOP WATER USE\n"))
            else body
            for body in bodies
        ]

    # A short two-motor run stays silent. High water overrides the Lag delay immediately.
    def test_brief_lag_and_immediate_high_water(self):
        self.station()
        for t in range(60):
            self.clock.t = t
            self.e.step(
                sample(
                    lead_request=True,
                    s1_request=True,
                    s2_request=True,
                    pump1_running=True,
                    pump2_running=True,
                )
            )
        self.tick(60)
        self.assertFalse(self.e.outbox)
        self.tick(61, lag=True, demand=True, high=True)
        self.assertIn("high_water", self.e.s["alarms"])
        self.assertNotIn("lag_float", self.e.s["alarms"])

    # Both stages occur exactly once and Lag clearance cannot give early permission.
    def test_both_station_thresholds_and_recovery(self):
        for sand in (False, True):
            with self.subTest(sand=sand):
                self.station(sand)
                first, second = (1800, 2700) if sand else (600, 1200)
                hold_inputs(self.tick, range(first), lag=True, demand=True)
                self.assertNotIn(ALARM_TEXT["lag_float"][1], self.texts())
                self.tick(first, lag=True, demand=True)
                self.e.send_pending_sms()
                self.assertEqual(self.texts().count(ALARM_TEXT["lag_float"][1]), 1)
                hold_inputs(self.tick, range(first + 1, second), lag=True, demand=True)
                self.assertNotIn(ALARM_TEXT["lag_check"][1], self.texts())
                hold_inputs(self.tick, range(second, second + 301), lag=True, demand=True)
                texts = self.texts()
                self.assertEqual(texts.count(ALARM_TEXT["lag_float"][1]), 1)
                self.assertEqual(texts.count(ALARM_TEXT["lag_check"][1]), 1)
                hold_inputs(self.tick, range(second + 301, second + 701), demand=True)
                self.assertNotIn(RECOVERED, self.texts())
                self.assertNotIn("lag_check", self.e.reminder_ready)
                hold_inputs(self.tick, range(second + 701, second + 1062))
                self.assertEqual(self.texts().count(RECOVERED), 1)
                self.assertFalse(any("four homes" in text for text in self.texts()))

    # An acquisition gap restarts each station's continuous Lag qualification timer.
    def test_short_lag_and_acquisition_gap(self):
        for sand in (False, True):
            with self.subTest(sand=sand):
                self.station(sand)
                first = 1800 if sand else 600
                hold_inputs(self.tick, range(100), lag=True, demand=True)
                self.tick(100, valid=False)
                hold_inputs(self.tick, range(101, first + 101), lag=True, demand=True)
                self.assertNotIn(ALARM_TEXT["lag_float"][1], self.texts())
                self.tick(first + 101, lag=True, demand=True)
                self.assertEqual(self.texts().count(ALARM_TEXT["lag_float"][1]), 1)

    # Missing Sand Filter power must never be read as below-Stop recovery.
    def test_supply_loss_cannot_clear_advisory(self):
        self.station(True)
        hold_inputs(self.tick, range(1801), lag=True, demand=True)
        hold_inputs(self.tick, range(1801, 2202), powered=False)
        self.assertNotIn(RECOVERED, self.texts())
        self.assertIn("lag_float", self.e.s["alarms"])

    def test_stop_until_five_continuous_minutes_both_profiles(self):
        """A dry contact, renewed Lag, a lost poll and a power interruption all break continuity."""
        for sand in (False, True):
            with self.subTest(sand=sand):
                self.station(sand)
                self.tick(0, lag=True, high=True, demand=True)
                hold_inputs(self.tick, range(1, 361), lag=True, demand=True)
                self.assertTrue(self.e.current_status().startswith("STOP WATER USE"))
                hold_inputs(self.tick, range(361, 660), demand=True)
                self.tick(660, lag=True, demand=True)
                hold_inputs(self.tick, range(661, 960), demand=True)
                self.tick(960, valid=False)
                hold_inputs(self.tick, range(961, 1260), demand=True)
                self.tick(1260, powered=False)
                hold_inputs(self.tick, range(1261, 1561), demand=True)
                self.assertTrue(self.e.current_status().startswith("STOP WATER USE"))
                self.assertNotIn(HIGH_FELL, self.texts())
                self.tick(1561, demand=True)
                self.assertFalse(self.e.current_status().startswith("STOP WATER USE"))
                hold_inputs(self.tick, range(1562, 1621), demand=True)
                self.assertNotIn(HIGH_FELL, self.texts())
                self.tick(1621, demand=True)
                self.assertEqual(self.texts().count(HIGH_FELL), 1)

    # High Water overrides stages; its falling edge is followed by Lead-qualified all-clear.
    def test_high_water_escalation_and_single_all_clear(self):
        self.station()
        hold_inputs(self.tick, range(601), lag=True, demand=True)
        hold_inputs(self.tick, range(601, 1201), lag=True, demand=True, high=True)
        self.assertNotIn(ALARM_TEXT["lag_check"][1], self.texts())
        hold_inputs(self.tick, range(1201, 1602), demand=True)
        self.assertEqual(self.texts().count(HIGH_FELL), 1)
        self.assertNotIn(RECOVERED, self.texts())
        hold_inputs(self.tick, range(1602, 1963))
        self.assertEqual(self.texts().count(RECOVERED), 1)

    # Exercise delivered reminders on both sides of the falling edge, through qualified recovery.
    def test_complete_high_water_message_sequence_both_stations(self):
        for sand in (False, True):
            with self.subTest(sand=sand):
                self.station(sand)
                second = 2700 if sand else 1200
                hold_inputs(self.tick, range(second + 1), lag=True, demand=True)
                raised = second + 1
                hold_inputs(
                    self.tick, range(raised, raised + 901), lag=True, demand=True, high=True
                )
                hold_inputs(self.tick, range(raised + 901, raised + 6401), demand=True)
                self.assertEqual(homeowner_message(self.e.snapshot()), LAG_CLEARED)
                self.assertNotIn(RECOVERED, self.texts())
                hold_inputs(self.tick, range(raised + 6401, raised + 6762))
                expected = [
                    ALARM_TEXT["lag_float"][1],
                    ALARM_TEXT["lag_check"][1],
                    report_text([ALARM_TEXT["high_water"][1]]),
                    "Please stop all water use now. Please make sure someone has called the plumber.",
                    HIGH_FELL,
                    LAG_CLEARED,
                    LAG_CLEARED,
                    RECOVERED,
                ]
                self.assertEqual(self.texts(), expected)
                self.assertIn("septic tank level is below the alarm level", HIGH_RECOVERING)
                self.assertNotIn("isn't back to normal", HIGH_RECOVERING)
                for text in (HIGH_FELL, HIGH_RECOVERING):
                    self.assertIn("Please use water only for essentials", text)
                    self.assertIn("Showers, laundry and dishwashing should wait", text)
                    self.assertNotIn("water use stopped", text)
                hold_inputs(self.tick, range(raised + 6762, raised + 7003))
                self.assertEqual(self.texts(), expected)

    def test_delayed_raise_preserves_stop_during_qualification(self):
        """Neither a queued alert nor a requested reply may ease STOP after a single low poll."""
        for sand in (False, True):
            with self.subTest(sand=sand):
                self.station(sand)
                self.tick(0, lag=True, demand=True, high=True)
                self.tick(1, demand=True)
                info = {"names": ["high_water"], "phase": "raise"}
                self.assertTrue(self.e.homeowner.notice_text(info).startswith("STOP WATER USE"))
                self.assertEqual(
                    homeowner_message(self.e.snapshot()), "Please stop all water use now."
                )
                self.tick(2, lag=True, demand=True, high=True)
                self.assertEqual(
                    self.e.homeowner.notice_text(info),
                    warning_context(
                        ALARM_TEXT["high_water"][1], self.e.snapshot(), info["names"], "raise"
                    ),
                )
                self.assertEqual(
                    homeowner_message(self.e.snapshot()), "Please stop all water use now."
                )
                self.tick(3, demand=True)
                self.tick(4, valid=False)
                self.assertNotEqual(self.e.homeowner.notice_text(info), HIGH_RECOVERING)

    # Unverified old falling-edge evidence must not claim that current water has dropped.
    def test_recovery_reminder_requires_verified_readings(self):
        state = {
            "high_water_condition": {"active": False, "relief": True},
            "inputs": sample()["inputs"],
        }
        self.assertEqual(alarm_message("high_water", "reminder", state=state), HIGH_RECOVERING)
        text = alarm_message("high_water", "reminder", verified=False, state=state)
        self.assertNotEqual(text, HIGH_RECOVERING)
        self.assertIn("cannot check current conditions", text)
        state["high_water_condition"]["active"] = True
        self.assertEqual(
            alarm_message("high_water", "reminder", state=state),
            "Please stop all water use now. Please make sure someone has called the plumber.",
        )

    # A full message queue must not discard a promised all-clear permanently.
    def test_rejected_all_clear_retries(self):
        self.station()
        hold_inputs(self.tick, range(601), lag=True, demand=True)
        self.e.send_pending_sms()
        hold_inputs(self.tick, range(601, 961))
        with patch.object(self.e, "sms", return_value=False):
            self.tick(961)
        self.assertIn("lag_float", self.e.household.recoveries)
        self.tick(962)
        self.assertEqual(self.texts().count(RECOVERED), 1)

    # Float chatter sends one intermediate follow-up, not one per falling edge.
    def test_high_water_falling_follow_up_is_once_per_episode(self):
        self.station()
        for t in range(90):
            self.tick(t, lag=True, demand=True, high=t % 10 == 0)
        self.assertNotIn(HIGH_FELL, self.texts())
        hold_inputs(self.tick, range(90, 480), demand=True)
        self.assertEqual(self.texts().count(HIGH_FELL), 1)

    # A water-level sensor disagreement must block normal-use permission too.
    def test_sensor_warning_blocks_normal_use_permission(self):
        self.station()
        self.tick(0)
        self.e.alarm("float_sequence", True, self.clock.time())
        text = self.e.homeowner.high_water_recovery(self.e.snapshot())
        self.assertNotIn("resume normal water use", text)
        self.assertIn("Please limit water use", text)
