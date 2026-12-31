"""Field-signal regression: request timing, single-pump advice, hints and supplied recovery."""

import copy
import unittest
from tests.observations import SettledEngine
from core.sms_text import ALARM_TEXT, RECOVERED, HIGH_FELL
from tests.private_station import Clock, private_root, standalone
from tests.observations import hold_inputs, sample, sand


class MeasuredFlowTests(unittest.TestCase):
    # Exercise a real engine and sender queue with private data for either field profile.
    def station(self, sand_filter=False):
        self.clock = Clock()
        self.sent = []
        self.is_sand = sand_filter
        c = standalone(private_root(self), sand=sand_filter)
        c["long_run_seconds"] = 7200
        c["panel"]["pump_modes"] = {"pump1": "auto", "pump2": "off"}
        self.e = SettledEngine(copy.deepcopy(c), clock=self.clock)
        for n in ("+12065550101", "+12065550102"):
            self.e.subscriptions.command(n, "SUBSCRIBE Person" + n[-1])
        self.e.subscriptions.set_administrator("+12065550101", True)
        self.tick(0)
        self.sent.clear()

    # Deliver current supplied controller observations; physical float positions are never passed to Lakeside.
    def tick(self, t, **values):
        self.clock.t = t
        record = sand(**values) if self.is_sand else sample(**values)
        self.e.step(record)
        while self.e.messages.send_one(
            lambda n, text, *_: self.sent.append((n, text)) or "TEST_ONLY", self.e.lock
        ):
            pass

    # Neither dose/rest transitions nor an OFF setting accelerate or delay either Lag deadline.
    def test_one_pump_flow_both_stations(self):
        for role in (False, True):
            with self.subTest(sand_filter=role):
                self.station(role)
                first, second = (1800, 2700) if role else (600, 1200)
                values = dict(lead_request=True, s1_request=False, s2_request=True)
                if role:
                    values.update(stop_supply=True, lag_output=True)
                hold_inputs(self.tick, range(1, first + 1), **values)
                self.assertFalse(any(ALARM_TEXT["lag_float"][1] in text for _, text in self.sent))
                hold_inputs(self.tick, range(first + 1, second + 2), **values)
                texts = [text for n, text in self.sent if n == "+12065550102"]
                self.assertEqual(sum(ALARM_TEXT["lag_float"][1] in text for text in texts), 1)
                self.assertEqual(sum(ALARM_TEXT["lag_check"][1] in text for text in texts), 1)
                self.assertFalse(
                    any("A pump did not respond as expected" in text for _, text in self.sent)
                )
                hold_inputs(self.tick, range(second + 2, second + 364))
                texts = [text for n, text in self.sent if n == "+12065550102"]
                self.assertEqual(
                    sum(
                        text.endswith("Pump 2 is recorded as OFF.") and RECOVERED in text
                        for text in texts
                    ),
                    1,
                )

    # A missing current signal identifies a pump only if demand and the recorded modes resolve it.
    def test_current_missing_with_known_and_unknown_selection(self):
        for role in (False, True):
            for pump, expected in ((1, "Pump 1"), (2, "Pump 2"), (None, "A pump")):
                with self.subTest(sand_filter=role, pump=pump):
                    self.station(role)
                    modes = self.e.c["panel"]["pump_modes"]
                    for number in (1, 2):
                        modes["pump" + str(number)] = "auto" if pump in (None, number) else "off"
                    hold_inputs(self.tick, range(1, 40), lead_request=True, s1_request=True)
                    warnings = [
                        text
                        for n, text in self.sent
                        if n == "+12065550102" and "didn't start" in text
                    ]
                    self.assertEqual(len(warnings), 1, self.sent)
                    self.assertIn(expected + " didn't start and should be checked.", warnings[0])

    def pump_request(self, role: bool) -> dict:
        """Begin a supplied dose with both pumps available and Pump 2 responding."""
        self.station(role)
        self.e.c["panel"]["pump_modes"]["pump2"] = "auto"
        call = dict(lead_request=True, s1_request=True)
        if role:
            call["stop_supply"] = True
        self.tick(1, **call, pump2_running=True)
        return call

    def test_lost_response_during_request(self):
        """A running indication disappears with no interruption in the request."""
        for role in (False, True):
            with self.subTest(sand_filter=role):
                call = self.pump_request(role)
                hold_inputs(self.tick, range(2, 7), **call)
                self.assertFalse(self.sent)
                hold_inputs(self.tick, range(7, 38), **call)
                warnings = [text for n, text in self.sent if n == "+12065550102"]
                self.assertEqual(len(warnings), 1)
                self.assertIn("LIMIT WATER USE", warnings[0])
                self.assertIn("A pump started, but the monitor can no longer tell", warnings[0])
                self.assertNotIn("didn't start", warnings[0])
                self.assertLessEqual(len(warnings[0]), 160)

    def test_prior_response_cannot_explain_a_new_request(self):
        """A pause, power interruption or observation gap breaks continuity."""
        for role in (False, True):
            for interruption in ("pause", "power", "gap"):
                with self.subTest(sand_filter=role, interruption=interruption):
                    call = self.pump_request(role)
                    if interruption == "gap":
                        self.clock.t = 2
                        self.e.step({"ok": False, "error": "gap"})
                    elif interruption == "power":
                        self.tick(2, control_power_ok=False, auto_supply=False)
                    else:
                        self.tick(2, **dict(call, s1_request=False))
                    hold_inputs(self.tick, range(3, 39), **call)
                    self.assertTrue(any("A pump didn't start" in text for _, text in self.sent))

    def test_second_request_without_second_response(self):
        """A running pump does not explain the missing partner when both are requested."""
        for role in (False, True):
            with self.subTest(sand_filter=role):
                call = self.pump_request(role)
                if role:
                    call["lag_output"] = True
                hold_inputs(self.tick, range(2, 38), **call, s2_request=True, pump2_running=True)
                self.assertTrue(any("Pump 1 didn't start" in text for _, text in self.sent))

    def test_pumping_ends_during_warning_delay(self):
        """The first text and its reminder agree with STATUS before full clearance."""
        for role in (False, True):
            for alarm in ("pump1_long_run", "pump2_long_run", "pumping_recovery"):
                with self.subTest(sand_filter=role, alarm=alarm):
                    self.station(role)
                    self.e.c["panel"]["pump_modes"]["pump2"] = "auto"
                    if alarm == "pumping_recovery":
                        self.e.c["pumping_watch"]["demand_seconds"] = 60
                    else:
                        self.e.c["long_run_seconds"] = 60
                    inputs = dict(lead_request=True, s1_request=True)
                    inputs["pump2_running" if alarm == "pump2_long_run" else "pump1_running"] = True
                    if role:
                        inputs["stop_supply"] = True
                    hold_inputs(self.tick, range(1, 71), **inputs)
                    self.assertIn(alarm, self.e.s["alarms"])
                    hold_inputs(self.tick, range(71, 91))
                    self.assertFalse(self.sent)
                    self.tick(91)
                    self.assertIn("SERVICE NEEDED", self.e.current_status())
                    self.e.s["alarms"][alarm]["next_reminder_mono"] = 92
                    hold_inputs(self.tick, range(92, 99))
                    messages = [text for n, text in self.sent if n == "+12065550102"]
                    self.assertEqual(len(messages), 2, messages)
                    for text in messages:
                        self.assertIn("SERVICE NEEDED", text)
                        self.assertIn("Pumping took longer than usual.", text)
                        self.assertIn("plumber", text)
                        self.assertNotIn("limit water", text.lower())
                        self.assertNotIn("resume", text.lower())

    def test_service_reminder_uses_current_water_advice(self):
        """A normal level removes the limit from the reminder while the concern stays open."""
        for role in (False, True):
            with self.subTest(sand_filter=role):
                call = self.pump_request(role)
                hold_inputs(self.tick, range(2, 38), **call)
                alarm = self.e.s["alarms"]["pump_response_mismatch"]
                self.tick(38)
                alarm["next_reminder_mono"] = 39
                hold_inputs(self.tick, range(39, 45), pump1_running=True)
                reminder = [text for n, text in self.sent if n == "+12065550102"][-1]
                self.assertIn("SERVICE NEEDED", reminder)
                self.assertIn("Please arrange for a plumber to check the pumps.", reminder)
                self.assertNotIn("limit water use", reminder.lower())
                self.assertNotIn("resume normal", reminder.lower())
                self.assertEqual(alarm["repeat_count"], 1)
                alarm["next_reminder_mono"] = 45
                alarm["repeat_count"] = 3
                self.tick(45, pump1_running=True)
                self.assertEqual(alarm["reminders_sent"], 1)
                self.tick(46, **call)
                reminder = [text for n, text in self.sent if n == "+12065550102"][-1]
                self.assertIn("LIMIT WATER USE", reminder)
                self.assertIn("Please limit water use.", reminder)

    # A real request without motor current gets a short-grace warning and one admin-only hint.
    def test_request_response_and_one_admin_hint(self):
        for role in (False, True):
            with self.subTest(sand_filter=role):
                self.station(role)
                self.e.c["panel"]["pump_modes"]["pump2"] = "auto"
                hold_inputs(self.tick, range(1, 39), lead_request=True, s1_request=True)
                hints = [
                    (n, text)
                    for n, text in self.sent
                    if "A pump did not respond as expected" in text
                ]
                self.assertEqual(len(hints), 1)
                self.assertEqual(hints[0][0], "+12065550101")
                self.assertIn("pump_response_mismatch", self.e.s["alarms"])
                hold_inputs(self.tick, range(39, 50), lead_request=True, s1_request=True)
                self.assertEqual(
                    sum("A pump did not respond as expected" in text for _, text in self.sent), 1
                )

    # Loss of sensing power cannot generate a High Water falling update or qualify an all-clear.
    def test_supply_loss_not_recovery(self):
        for role in (False, True):
            with self.subTest(sand_filter=role):
                self.station(role)
                values = dict(high_water=True, lead_request=True, s2_request=True)
                if role:
                    values.update(stop_supply=True, lag_output=True)
                self.tick(1, **values)
                self.sent.clear()
                hold_inputs(self.tick, range(2, 305), control_power_ok=False, auto_supply=False)
                self.assertFalse(
                    any(HIGH_FELL in text or RECOVERED in text for _, text in self.sent)
                )
                self.assertIn("high_water", self.e.s["alarms"])

    # Cycling the lead request cannot shorten the Lag delay. One running motor still qualifies.
    def test_no_opportunity_accelerator(self):
        self.station()
        for t in range(1, 590):
            self.tick(
                t,
                lead_request=True,
                s2_request=True,
                s1_request=t % 60 < 5,
                pump1_running=t % 60 < 5,
            )
        self.assertNotIn("lag_float", self.e.s["alarms"])
        self.assertNotIn("lag_check", self.e.s["alarms"])
        hold_inputs(
            self.tick,
            range(590, 602),
            lead_request=True,
            s2_request=True,
            s1_request=False,
            pump1_running=True,
        )
        self.assertIn("lag_float", self.e.s["alarms"])
