"""Compact incident retention, independent pool limits and public LOG pagination."""

import unittest

from core.panel_inputs import sequence_conflicts
from core.problem_details import HISTORY_LIMIT, PROBLEM_SECTION_BYTES, ProblemDetails
from core.sms_commands import problem_operation, is_problem_operation, valid_command_syntax
from core.station_link import packets
from tests.station_fixture import B, StationPair


CONFIG = {"panel_profile": "lakeside", "system_name": "Lift Station", "display_timezone": "UTC"}
START = 1796070000
PUBLIC_PHONE = "+12065550199"


# Observe one already-qualified controller power incident and its positive recovery.
def power_episode(history, now, config=CONFIG):
    history.observe(
        {
            "quality": "good",
            "alarms": {"control_power_failure": {}},
            "inputs": {"control_power_ok": False},
        },
        config,
        now,
    )
    history.observe(
        {"quality": "good", "alarms": {}, "inputs": {"control_power_ok": True}}, config, now + 10
    )


# Record a qualified transport failure and a successful subsequent submission.
def submission_episode(history, now):
    history.set_monitor("sms_submission", ("timeout",), now)
    history.set_monitor("sms_submission", None, now + 10)


class CompactHistoryTests(unittest.TestCase):
    # Retain identifiers and compact typed evidence, not a rendered narrative.
    def test_compact_evidence_change_ending_and_recurrence(self):
        history = ProblemDetails()
        history.set_monitor("sms_submission", ("timeout",), START)
        first = history.monitor_records[0]
        self.assertEqual(first.family, "sms_submission")
        self.assertEqual(first.first, ("timeout",))
        self.assertEqual(first.first_at, START)
        self.assertIsNone(first.latest)
        self.assertIsNone(first.ended)
        history.set_monitor("sms_submission", ("timeout",), START + 60)
        self.assertEqual(history.monitor_records, [first])
        history.set_monitor("sms_submission", ("failed",), START + 120)
        changed = history.monitor_records[0]
        self.assertEqual(changed.first, first.first)
        self.assertEqual(changed.first_at, first.first_at)
        self.assertEqual(changed.latest, ("failed",))
        self.assertEqual(changed.latest_at, START + 120)
        history.set_monitor("sms_submission", None, START + 180)
        self.assertEqual(history.monitor_records[0].ended, START + 180)
        history.set_monitor("sms_submission", None, START + 240)
        self.assertEqual(history.monitor_records[0].ended, START + 180)
        history.set_monitor("sms_submission", ("timeout",), START + 300)
        self.assertEqual(len(history.monitor_records), 2)
        self.assertEqual(history.monitor_records[1].first_at, START + 300)
        report = history.local_text(CONFIG, "problem:a:all")
        self.assertIn(" - SMS submission failed", report)
        self.assertIn(" - ", report)
        self.assertIn("SMS submission command timed out", report)
        self.assertIn("SMS submission failed", report)

    # Repeated transport incidents never displace septic records, and vice versa.
    def test_independent_capacity_and_eviction_order(self):
        history = ProblemDetails()
        for index in range(60):
            power_episode(history, START + 600 * index)
        self.assertEqual(HISTORY_LIMIT, 50)
        self.assertEqual(len(history.records), HISTORY_LIMIT)
        self.assertEqual(history.records[0].first_at, START + 6000)
        septic_before = history.records[:]
        for index in range(60):
            submission_episode(history, START + 40000 + 600 * index)
        self.assertEqual(history.records, septic_before)
        self.assertEqual(len(history.monitor_records), HISTORY_LIMIT)
        self.assertEqual(history.monitor_records[0].first_at, START + 46000)
        self.assertEqual(history.monitor_records[-1].first_at, START + 75400)
        monitor_before = history.monitor_records[:]
        for index in range(8):
            power_episode(history, START + 76000 + 600 * index)
        self.assertEqual(history.monitor_records, monitor_before)
        self.assertEqual(len(history.records), HISTORY_LIMIT)
        self.assertTrue(all(isinstance(record.first, tuple) for record in history.records))

    # Eviction is not recovery: a held evicted incident does not return on every observation.
    def test_evicted_active_episode_stays_out_until_recurrence(self):
        history = ProblemDetails()
        history.set_monitor("self_text_no_reply", (), START)
        for index in range(HISTORY_LIMIT):
            submission_episode(history, START + 60 + 600 * index)
        self.assertIn("self_text_no_reply", history.monitor_active)
        before = history.monitor_records[:]
        history.set_monitor("self_text_no_reply", (), START + 31000)
        self.assertEqual(history.monitor_records, before)
        history.set_monitor("self_text_no_reply", None, START + 31001)
        self.assertEqual(history.monitor_records, before)
        self.assertNotIn("self_text_no_reply", history.monitor_active)
        history.set_monitor("self_text_no_reply", (), START + 31002)
        self.assertEqual(len(history.monitor_records), HISTORY_LIMIT)
        self.assertEqual(history.monitor_records[-1].family, "self_text_no_reply")
        self.assertEqual(history.monitor_records[-1].first_at, START + 31002)

    # Select positive/negative records from independent numbered pools.
    def test_selection_and_counts(self):
        history = ProblemDetails()
        for index in range(50):
            power_episode(history, START + 600 * index)
        for index in range(4):
            submission_episode(history, START + 40000 + 600 * index)
        first = history.local_text(CONFIG)
        self.assertIn("Septic (50 recorded)", first)
        self.assertIn("Monitor (4 recorded)", first)
        self.assertEqual(first.count("  1. "), 2)
        self.assertIn("LOG 2 and LOG ALL", first)
        report = history.local_text(CONFIG, "problem:s:2,5")
        self.assertNotIn("Monitor (", report)
        for i in (2, 3, 4, 5):
            self.assertIn("  " + str(i) + ". ", report)
        self.assertNotIn("  1. ", report)
        self.assertNotIn("  6. ", report)
        report = history.local_text(CONFIG, "problem:s:47,100")
        for i in (47, 48, 49, 50):
            self.assertIn("  " + str(i) + ". ", report)
        self.assertNotIn("  46. ", report)
        monitor = history.local_text(CONFIG, "problem:m:-1,-100")
        for i in range(1, 5):
            self.assertIn("  " + str(i) + ". ", monitor)
        self.assertIn("No matching records", history.local_text(CONFIG, "problem:m:50,100"))
        self.assertIn("for remaining records.", history.local_text(CONFIG, "problem:s:all"))

    # Prefixes, inclusive signed ranges, ALL, CLEAR and malformed inputs.
    def test_selection_syntax(self):
        for message, operation in (
            ("LOG", "problem:a:1"),
            ("LOGS 2 5", "problem:a:2,5"),
            ("LOGS 3 100", "problem:a:3,100"),
            ("LOG S -1 -5", "problem:s:-1,-5"),
            ("LOGS MON ALL", "problem:m:all"),
            ("LOG CLEAR", "problem:clear"),
        ):
            self.assertTrue(valid_command_syntax(message))
            self.assertEqual(problem_operation(message), operation)
            self.assertTrue(is_problem_operation(operation))
        for message in (
            "LOG 0",
            "LOG 51",
            "LOG -51",
            "LOG +2",
            "LOG 02",
            "LOG ALL 2",
            "LOG ２",
            "LOGS 1 2 3",
            "LOG 2 0",
        ):
            self.assertFalse(valid_command_syntax(message))
        self.assertFalse(is_problem_operation("problem:s:51"))
        self.assertFalse(is_problem_operation("problem:s:1,2,3"))

    # A full page with distinct first/latest evidence and long component lists must fit a peer section.
    def test_full_diagnostic_page_fits_peer_bound(self):
        for sand in (False, True):
            with self.subTest(sand=sand):
                history = ProblemDetails()
                config = {
                    **CONFIG,
                    "panel_profile": "sand_filter" if sand else "lakeside",
                    "panel": {"pump_modes": {"pump1": "auto", "pump2": "auto"}},
                }
                x = {
                    "control_power_ok": True,
                    "auto_supply": True,
                    "high_water": True,
                    "shunt_trip_voltage": None if sand else True,
                    "s1_request": True,
                    "s2_request": True,
                    "lead_request": True,
                    "lag_output": True,
                    "redundant_off_float": True,
                    "stop_supply": True,
                    "pump1_running": False,
                    "pump2_running": False,
                }
                warnings = dict.fromkeys(("lag_float", "lag_check", "high_water"), {})
                history.observe({"quality": "good", "inputs": x, "alarms": warnings}, config, START)
                history.observe(
                    {
                        "quality": "good",
                        "inputs": {
                            **x,
                            "high_water": False,
                            "shunt_trip_voltage": None if sand else False,
                            "auto_supply": False,
                        },
                        "alarms": warnings,
                    },
                    config,
                    START + 60,
                )
                history.observe({"quality": "good", "inputs": x, "alarms": {}}, config, START + 120)
                # Derive conflict pairs from observable states; no combination of masked float positions.
                observations = (
                    (
                        {**x, "redundant_off_float": False, "lag_output": False},
                        {**x, "redundant_off_float": False, "stop_supply": False},
                    )
                    if sand
                    else ({**x, "s2_request": False}, {**x, "auto_supply": False})
                )
                for offset, observed in enumerate(observations):
                    history.observe(
                        {
                            "quality": "good",
                            "inputs": observed,
                            "alarms": {"float_sequence": {}},
                            "float_conflicts_observable": True,
                            "float_conflicts": sequence_conflicts(observed, sand),
                        },
                        config,
                        START + 180 + 60 * offset,
                    )
                history.observe({"quality": "good", "inputs": x, "alarms": {}}, config, START + 300)
                # Both measured requests and neither contactor, then one contrary response.
                history.observe(
                    {
                        "quality": "good",
                        "inputs": x,
                        "alarms": {"pump_response_mismatch": {}},
                        "panel": {"possible_motor_states": [[True, True]]},
                    },
                    config,
                    START + 360,
                )
                config["panel"]["pump_modes"]["pump2"] = "off"
                history.observe(
                    {
                        "quality": "good",
                        "inputs": {**x, "s2_request": False, "pump2_running": True},
                        "alarms": {"pump_response_mismatch": {}},
                        "panel": {"possible_motor_states": [[True, False]]},
                    },
                    config,
                    START + 420,
                )
                history.observe({"quality": "good", "inputs": x, "alarms": {}}, config, START + 480)
                for i, (family, first, latest) in enumerate(
                    (
                        (
                            "storage_recovery",
                            ("configuration", "pairing", "subscribers"),
                            ("configuration", "pairing"),
                        ),
                        ("input_communication_failure", ("timeout",), ("selector",)),
                        ("sms_submission", ("timeout",), ("failed",)),
                    )
                ):
                    now = START + 600 + 180 * i
                    history.set_monitor(family, first, now)
                    history.set_monitor(family, latest, now + 60)
                    history.set_monitor(family, None, now + 120)
                self.assertEqual(len(history.records), 3)
                self.assertEqual(len(history.monitor_records), 3)
                self.assertTrue(
                    all(
                        record.latest is not None and record.ended is not None
                        for record in history.records + history.monitor_records
                    )
                )
                page = history.local_text(config, "problem:a:all")
                self.assertEqual(
                    sum(line.startswith(("  1. ", "  2. ", "  3. ")) for line in page.splitlines()),
                    6,
                )
                self.assertEqual(page.count("Items worth checking: "), 3)
                self.assertLessEqual(len(page.encode("utf-8")), PROBLEM_SECTION_BYTES)


class PairedHistoryTests(StationPair):
    # A valid unsubscribed phone receives the independently paged literal sections from both peers.
    def test_real_paired_request_pages(self):
        self.connect()
        for index in range(50):
            power_episode(self.a.problem_details, START + 600 * index, self.a.c)
            power_episode(self.b.problem_details, START + 40000 + 600 * index, self.b.c)
        for index in range(4):
            submission_episode(self.a.problem_details, START + 80000 + 600 * index)
        self.assertNotIn(PUBLIC_PHONE, self.a.subscriptions.cached_records())
        for page in ("1", "2 5", "47 100", "-1 -3"):
            with self.subTest(page=page):
                a = self.a.problem_details.local_text(
                    self.a.c, problem_operation("LOG " + str(page))
                )
                b = self.b.problem_details.local_text(
                    self.b.c, problem_operation("LOG " + str(page))
                )
                self.assertLessEqual(len(a.encode()), PROBLEM_SECTION_BYTES)
                self.assertLessEqual(len(b.encode()), PROBLEM_SECTION_BYTES)
                self.assertEqual(self.a.receive_sms(PUBLIC_PHONE, "LOG " + str(page)), "")
                self.flush()
                message = self.a.outbox[-1]["message"]
                self.assertIn(a, message)
                self.assertIn(b, message)
                self.assertFalse(self.a.station_link.report_requests)
                self.assertFalse(self.b.station_link.report_requests)

    # An ordinary old-peer acknowledgment or a mismatched page cannot supply requested details.
    def test_wrong_page_and_old_ack(self):
        self.connect()
        for index, operation in enumerate((None, "more", "more:3")):
            with self.subTest(operation=operation):
                self.assertEqual(self.a.receive_sms(PUBLIC_PHONE, "LOG 2"), "")
                request = self.a.station_link.report_requests[PUBLIC_PHONE]
                ack = {"kind": "ack", "reply": request["id"]}
                if operation is None:
                    ack.update(self.b.station_link.exchange())
                else:
                    ack.update(operation=operation, text="WRONG PAGE PAYLOAD")
                for frame in packets(f"00000012345{index}", ack):
                    self.a.receive_sms(B, frame)
                if PUBLIC_PHONE in self.a.station_link.report_requests:
                    self.mono.return_value += 31
                    self.a.station_link.poll()
                self.assertFalse(self.a.station_link.report_requests)
                message = self.a.outbox[-1]["message"]
                self.assertIn("Problem history.", message)
                self.assertIn("Problem details unavailable.", message)
                self.assertNotIn("WRONG PAGE PAYLOAD", message)
                self.assertFalse(self.a.station_link.outage_notified)

    # A report timeout returns available local history without creating a link-outage episode.
    def test_paged_timeout_is_not_outage(self):
        self.connect()
        self.assertEqual(self.a.receive_sms(PUBLIC_PHONE, "LOG 17"), "")
        self.flush(drop_ack=True)
        self.mono.return_value += 31
        self.a.station_link.poll()
        self.assertFalse(self.a.station_link.report_requests)
        message = self.a.outbox[-1]["message"]
        self.assertIn("Problem history.", message)
        self.assertIn("Problem details unavailable.", message)
        self.assertFalse(self.a.station_link.outage_notified)
        self.assertFalse(
            any(record.family == "peer_outage" for record in self.a.problem_details.monitor_records)
        )

    # CLEAR is admin-only at both stations; no alarms or active signatures are removed.
    def test_clear(self):
        self.connect()
        for engine in (self.a, self.b):
            engine.problem_details.set_monitor("self_text_no_reply", (), START)
        self.a.receive_sms(PUBLIC_PHONE, "LOGS CLEAR")
        self.assertTrue(self.a.problem_details.monitor_records)
        admin = next(iter(self.a.subscriptions.cached_records()))
        self.a.receive_sms(admin, "LOGS CLEAR")
        self.flush()
        self.assertFalse(self.a.problem_details.monitor_records)
        self.assertFalse(self.b.problem_details.monitor_records)
        self.a.problem_details.set_monitor("self_text_no_reply", (), START + 1)
        self.assertFalse(self.a.problem_details.monitor_records)
