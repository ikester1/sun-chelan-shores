"""Bounded incident details, independent Lakeside permission warning and paired LOG."""

import copy
import unittest
from tests.observations import SettledEngine
from core.homeowner_status import homeowner_message
from core.sms_commands import valid_command_syntax
from core.station_link import packets
from tests.station_fixture import B, StationPair
from tests.private_station import Clock, private_root, standalone
from tests.observations import hold_inputs, sample, sand


class ProblemDetailsTests(unittest.TestCase):
    # Drive actual acquisition without relying on delivery or subscription.
    def setUp(self):
        self.clock = Clock()
        self.c = standalone(private_root(self))
        self.c["station_role"] = "lakeside"
        self.e = SettledEngine(copy.deepcopy(self.c), clock=self.clock)
        self.phone = "+12065550199"

    # An arbitrary sender can request the RAM record, with no fresh sample.
    def step(self, t, **changes):
        self.clock.t = t
        self.e.step(sample(**changes))

    # Real delivery receipt is optional; records are observed even without subscribers.
    def history(self):
        return self.e.receive_sms(self.phone, "LOG ALL")

    # Withhold reassurance during qualification and close the record only after stable recovery.
    def test_lakeside_silent_permission_and_stable_recovery(self):
        self.step(0)
        self.step(1, auto_supply=False)
        self.assertNotIn("Septic readings look normal", homeowner_message(self.e.snapshot()))
        hold_inputs(self.step, range(2, 6), auto_supply=False)
        self.assertNotIn("automatic_supply_failure", self.e.s["alarms"])
        self.step(6, auto_supply=False)
        self.assertIn("automatic_supply_failure", self.e.s["alarms"])
        records = self.e.problem_details.records
        self.assertEqual(len(records), 1)
        self.assertIn("Pumping permission lost", self.history())
        self.assertIn("IR4", self.history())
        self.assertIn("R1", self.history())
        self.assertEqual(records[0].first_at, self.clock.time())
        hold_inputs(self.step, range(7, 307))
        self.assertIsNone(records[0].ended)
        self.step(307)
        self.assertIsNotNone(records[0].ended)
        self.assertNotIn("automatic_supply_failure", self.e.s["alarms"])
        self.assertIn(" - ", self.history())
        hold_inputs(self.step, range(308, 314), auto_supply=False)
        self.assertEqual(len(records), 2)

    # Overlapping IN7/IN8 observations are one house-facing warning, with both retained.
    def test_alarm_bus_coalescence_and_residual_warning(self):
        self.e.subscriptions.command(self.phone, "SUBSCRIBE Owner")
        for t in range(37):
            self.step(t, auto_supply=False, panel_alarm=True)
            self.e.send_pending_sms()
        self.assertEqual(set(self.e.s["alarms"]), {"panel_alarm", "automatic_supply_failure"})
        self.assertEqual(self.e.s["panel_alarm"]["count"], 1)
        texts = [m["message"] for m in self.e.outbox if m["status"] == "TEST_ONLY"]
        self.assertEqual(sum("could not start automatically" in x for x in texts), 1)
        self.assertFalse(
            any("septic system needs a plumber's attention" in x.lower() for x in texts)
        )
        for t in range(37, 368):
            self.step(t, panel_alarm=True)
            self.e.send_pending_sms()
        self.assertNotIn("automatic_supply_failure", self.e.s["alarms"])
        self.step(368, panel_alarm=True)
        self.e.send_pending_sms()
        texts = [m["message"] for m in self.e.outbox if m["status"] == "TEST_ONLY"]
        self.assertEqual(
            sum("the septic system needs a plumber's attention" in x.lower() for x in texts), 1
        )
        self.assertFalse(any("You can use water normally" in x for x in texts))
        self.assertIn("permission is present", self.history())

    # Same episode captures meaningful change, not elapsed age, rests or repeated reports.
    def test_change_and_invalid_read_does_not_clear(self):
        hold_inputs(self.step, range(6), auto_supply=False)
        first = self.e.problem_details.records[0]
        hold_inputs(self.step, range(6, 80), auto_supply=False)
        self.assertEqual(first, self.e.problem_details.records[0])
        self.step(80, auto_supply=False, panel_alarm=True)
        record = self.e.problem_details.records[0]
        self.assertEqual(first.first, record.first)
        self.assertIsNotNone(record.latest)
        self.assertIn("Alarm ON", self.history())
        self.clock.t = 81
        self.e.step({"ok": False, "error": "gap"})
        self.assertIsNone(self.e.problem_details.records[0].ended)
        hold_inputs(self.step, range(82, 90), auto_supply=False, panel_alarm=True)
        self.assertEqual(len(self.e.problem_details.records), 1)
        self.assertIn(" - Pumping permission lost", self.history())

    # Both categories survive independently in RAM and restart empties both.
    def test_capacity_and_restart(self):
        self.step(0, high_water=True)
        self.step(1, control_power_ok=False, auto_supply=False)
        self.clock.t = 2
        self.e.step({"ok": False, "error": "gap"})
        self.clock.t = 32
        self.e.step({"ok": False, "error": "gap"})
        hold_inputs(self.step, range(33, 39), auto_supply=False)
        self.assertIn("water", [r.family for r in self.e.problem_details.records])
        self.assertIn(
            "input_communication_failure",
            [r.family for r in self.e.problem_details.monitor_records],
        )
        self.assertIn("Monitor (", self.history())
        self.e = SettledEngine(copy.deepcopy(self.c), clock=self.clock)
        self.assertFalse(self.e.problem_details.records)
        self.assertNotIn(
            "input_communication_failure",
            [r.family for r in self.e.problem_details.monitor_records],
        )

    # Diagnosis reports missing motor current without claiming the cause or flow.
    def test_response_mismatch_and_idle_rest(self):
        hold_inputs(self.step, range(7), lead_request=True, s1_request=True)
        record = next(
            r for r in self.e.problem_details.records if r.family == "pump_response_mismatch"
        )
        self.assertIn(
            "Expected number of pumps running: 1. Neither pump was running.",
            self.history(),
        )
        self.assertIn("S1/S2 ON/OFF", self.history())
        old = record
        hold_inputs(self.step, range(7, 12), lead_request=True)
        self.assertEqual(
            old,
            next(r for r in self.e.problem_details.records if r.family == "pump_response_mismatch"),
        )
        self.assertTrue(valid_command_syntax("  log "))
        self.assertFalse(valid_command_syntax("LOG now"))

    # Actual float conflicts, High Water changes and the conditional trip pickoff.
    def test_water_and_float_evidence(self):
        hold_inputs(self.step, range(4), high_water=True, shunt_trip_voltage=False)
        self.assertIn("IR1", self.history())
        self.assertIn("float_sequence", self.e.s["alarms"])
        self.assertIn("IR2 Lag", self.history())
        self.step(4, high_water=True, shunt_trip_voltage=True)
        self.assertIn("trip command active", self.history())
        self.assertIn("breaker position unverified", self.history())
        self.step(5, shunt_trip_voltage=True)
        self.assertIn("High Water input inactive", self.history())
        self.assertIsNone(
            next(r for r in self.e.problem_details.records if r.family == "water").ended
        )

    # Existing prolonged-demand and excessive-run thresholds supply actual evidence.
    def test_sustained_demand_and_long_run(self):
        self.e.c["pumping_watch"]["demand_seconds"] = 8
        self.e.c["long_run_seconds"] = 5
        hold_inputs(self.step, range(10), lead_request=True, s1_request=True, pump1_running=True)
        self.assertIn("Contactor1", self.history())
        self.assertIn("IR3 Lead/Stop", self.history())
        self.assertEqual(len(self.e.problem_details.records), 2)
        before = copy.deepcopy(self.e.problem_details.records)
        hold_inputs(
            self.step, range(10, 20), lead_request=True, s1_request=True, pump1_running=True
        )
        self.assertEqual(before, self.e.problem_details.records)

    # A Sand Filter low cutoff is independent, not a missing-permission fault.
    def test_sand_filter_low_level(self):
        self.c["panel_profile"] = "sand_filter"
        self.e = SettledEngine(copy.deepcopy(self.c), clock=self.clock)
        self.e.step(sand(redundant_off_float=False))
        self.assertNotIn("F5 RO", self.history())
        self.clock.t += 1
        self.e.step(sand(redundant_off_float=False))
        self.assertIn("F5 RO", self.history())
        self.assertIn("R1 low-level relay", self.history())
        self.assertNotIn("automatic_supply_failure", self.e.s["alarms"])

    # A qualified maintenance advisory is useful, but a restored flag is not newly observed evidence.
    def test_maintenance_evidence_and_restart(self):
        from core.sms_text import problem_observation, problem_description

        state = {"alarms": {"maintenance_pump2": {}}, "inputs": sample()["inputs"]}
        detail = problem_observation("maintenance_pump2", ("maintenance_pump2",), state, self.c)
        text = problem_description("maintenance_pump2", detail[1], self.c)
        self.assertIn(
            "eight or more consecutive drawdowns finished on the other pump after full Pump 2 primary calls",
            text,
        )
        self.assertIn("Discharge piping", text)
        state["alarms"]["maintenance_pump2"]["resumed"] = True
        self.assertIsNone(
            problem_observation("maintenance_pump2", ("maintenance_pump2",), state, self.c)
        )

    # No suspended observations can populate real history.
    def test_inspection(self):
        self.e.visits.times = (0, 0, 1, self.clock.time() + 300)
        for t in range(7):
            self.clock.t = t
            self.e.step(sample(auto_supply=False))
        self.assertFalse(self.e.problem_details.records)


class PairedProblemDetailsTests(StationPair):
    # Use the existing transport and two small independent problem histories.
    def test_log_source_rendered_and_public(self):
        self.connect()
        self.a.step(sample(control_power_ok=False, auto_supply=False))
        self.b.step(sand(control_power_ok=False))
        self.flush()
        a = self.a.problem_details.local_text(self.a.c)
        b = self.b.problem_details.local_text(self.b.c)
        self.a.receive_sms("+12065550199", "LOG")
        self.flush()
        message = self.a.outbox[-1]["message"]
        self.assertIn(a, message)
        self.assertIn(b, message)
        self.assertIn("IN6", message)
        self.assertIn("IN2", message)
        self.assertFalse(self.a.station_link.report_requests)

    # An old peer can send an ordinary status acknowledgement, never LOG detail.
    def test_log_old_peer_and_timeout(self):
        self.connect()
        number = "+12065550199"
        self.a.receive_sms(number, "LOG")
        request = self.a.station_link.report_requests[number]
        for frame in packets(
            "000000123456",
            {"kind": "ack", "reply": request["id"], **self.b.station_link.exchange()},
        ):
            self.a.receive_sms(B, frame)
        self.assertIn("Problem details unavailable.", self.a.outbox[-1]["message"])
        self.a.receive_sms(number, "LOG")
        self.a.receive_sms(number, "STATUS DETAILS")
        self.assertIn("busy", self.a.outbox[-1]["message"])
        self.mono.return_value += 31
        self.a.station_link.poll()
        self.assertIn("Problem details unavailable.", self.a.outbox[-1]["message"])
        self.assertFalse(self.a.station_link.report_requests)
        self.assertFalse(self.a.station_link.outage_notified)
