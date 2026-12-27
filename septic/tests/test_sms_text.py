"""HOA-facing copy avoids repeated names and preserves diagnostic uncertainty."""

import unittest
from core.sms_text import pump_totals_lines, pump_totals_start_line, report_text
from core.sms_text import (
    STATION,
    ALARM_TEXT,
    alarm_message,
    local_status_message as status_message,
    notification_text,
    unavailable_message,
)


class SmsTextTests(unittest.TestCase):
    def test_control_power_warning(self):
        """Use one clear explanation for a measured loss, distinct from an unverified reminder."""
        from core.sms_text import advice_text

        name = "control_power_failure"
        for station in ("Lift Station", "Sand Filter"):
            message = station + " has lost power. The pumps will not run until power returns."
            state = {"system_name": station, "alarms": {name: {}}}
            self.assertEqual(alarm_message(name, "raise", state=state), message)
            self.assertEqual(alarm_message(name, "reminder", state=state), "Reminder: " + message)
            self.assertEqual(advice_text("power", state), message)
            self.assertNotIn("resume normal", alarm_message(name, "clear", state=state))
        self.assertNotIn("lost power", alarm_message(name, "reminder", verified=False))
        self.assertNotIn("lost power", alarm_message("automatic_supply_failure", "raise"))

    def test_power_conflict_is_station_specific(self):
        """Do not announce stopped pumps when the affected station still reports powered inputs."""
        from core.sms_text import status_summary

        name = "control_power_failure"
        state = {"alarms": {name: {}}, "inputs": {"control_power_ok": False}}
        for key in ("auto_supply", "s1_request", "s2_request", "pump1_running", "pump2_running"):
            state["inputs"] = {"control_power_ok": False, key: True}
            for text in (
                alarm_message(name, "raise", state=state),
                alarm_message(name, "reminder", state=state),
                status_summary(state, "power"),
            ):
                self.assertIn("power readings disagree", text)
                self.assertNotIn("will not run", text)
        peer = {"inputs": {"control_power_ok": False}, "alarms": {name: {}}}
        state["station_link"] = {"enabled": True, "name": "Sand Filter", "remote": {"status": peer}}
        state["inputs"] = {"control_power_ok": True, "pump1_running": True}
        state["alarms"] = {}
        self.assertIn("Sand Filter has lost power", status_summary(state, "power"))
        peer["inputs"]["pump2_running"] = True
        self.assertIn("readings disagree", status_summary(state, "power"))

    # Restart permission must never be implied by an active or unconfirmed trip.
    def test_well_hold_and_release_wording(self):
        from core.sms_text import FRESH_WATER_OFF, WELL_ACTIVE, WELL_UNKNOWN, WELL_ENDED

        for text in (FRESH_WATER_OFF, WELL_ACTIVE, WELL_UNKNOWN):
            self.assertIn("Please do not restart the well pump.", text)
            self.assertNotIn("may be restarted", text)
        self.assertIn("no restrictions remain, the well pump may be restarted", WELL_ENDED)

    # Unavailable readings or missing power cannot identify a new failed start.
    def test_missed_start_needs_live_evidence(self):
        inputs = dict(
            control_power_ok=True,
            auto_supply=True,
            s1_request=True,
            pump1_running=False,
            pump2_running=False,
        )
        state = {"panel": {"possible_motor_states": [[True, False]]}, "inputs": inputs}
        for key in ("auto_supply", "control_power_ok", "s1_request", "pump1_running"):
            with self.subTest(key=key):
                value = inputs.pop(key)
                text = alarm_message("pump_response_mismatch", "raise", state=state)
                self.assertNotIn("didn't start", text)
                inputs[key] = value
        stale = alarm_message("pump_response_mismatch", "reminder", verified=False, state=state)
        self.assertNotIn("didn't start", stale)

    # SERVICE and direct station references use configured, readable phone numbers.
    def test_service_and_redirect_numbers(self):
        from core.sms_text import (
            help_reply,
            subscription_redirect,
            administrator_redirect,
            direct_status,
        )

        c = {
            "system_name": "Lift Station",
            "station_number": "+12065550101",
            "partner": {"name": "Sand Filter", "number": "+12065550102"},
        }
        text = help_reply(
            c, member=True, admin=True, recovering=False, replica=False, menu="SERVICE"
        )
        self.assertIn("Lift Station\n(206) 555-0101", text)
        self.assertIn("Sand Filter\n(206) 555-0102", text)
        for reply in (subscription_redirect, administrator_redirect):
            self.assertIn("at (206) 555-0101.", reply("Lift Station", c["station_number"]))
        self.assertEqual(
            direct_status("Sand Filter"), "You can text STATUS directly to Sand Filter."
        )

    # Apply the optional site exactly once, including a relay and a blank installation.
    def test_optional_site_and_fixed_headings(self):
        from core.sms_text import sms_text

        c = {"site_name": "Cedar Point", "system_name": "Lift Station"}
        message = sms_text("STOP WATER USE", c)
        self.assertEqual(message, "Cedar Point - Lift Station\nSTOP WATER USE")
        self.assertEqual(sms_text(message, c), message)
        self.assertEqual(
            sms_text("NORMAL", c, "Septic System"), "Cedar Point Septic System\nNORMAL"
        )
        c["site_name"] = ""
        self.assertEqual(sms_text("STATUS", c, "Septic Monitor"), "Septic Monitor\nSTATUS")

    # Homeowner coordination/elapsed advice stays above the separated technical clue.
    def test_monitor_technical_clue_stays_at_bottom_of_reminder(self):
        from core.sms_text import reminder_digest, warning_context

        state = {
            "generated_at": 3600,
            "alarms": {
                "input_communication_failure": {"since": 0, "handled_by": "Bill"},
                "high_water": {"since": 0},
            },
        }
        body = reminder_digest(state, ["input_communication_failure", "high_water"], False)
        text = warning_context(body, state, list(state["alarms"]), "remind")
        human, detail = text.split("\n\nDetails: ")
        self.assertNotIn("Bill is looking into it.", human)
        self.assertIn("First noticed", human)
        self.assertIn("Please stop all water use", human)
        self.assertEqual(detail, "No current panel-input readings.")

    # Check every alarm phase omits repeated branding and avoids internal codes.
    def test_every_alarm_phase_omits_station_and_avoids_internal_codes(self):
        for code in ALARM_TEXT:
            for phase in ("raise", "reminder", "clear"):
                with self.subTest(code=code, phase=phase):
                    text = alarm_message(code, phase)
                    self.assertNotIn(STATION, text)
                    self.assertEqual(text.count(STATION), 0)
                    self.assertNotIn("showing as", text)
                    self.assertNotIn("The monitor is working", text)
                    for token in (
                        "Modbus",
                        "lag_float",
                        "long_run",
                        "failed_to_run",
                        "input_communication",
                        "IR3",
                        "S1",
                        "NO/NC",
                        "sqlite",
                    ):
                        self.assertNotIn(token, text)

    # Check high water is urgent and actionable.
    def test_high_water_is_urgent_and_actionable(self):
        text = alarm_message("high_water", "raise")
        self.assertIn("A septic tank is too full.", text)
        self.assertTrue(text.startswith("Please stop all water use, including flushing toilets."))
        self.assertIn("Please alert the other homes and agree who will call the plumber now.", text)

    def test_guide_examples_keep_body_flush_below_the_station(self):
        from tools.guide_examples import sms_examples

        examples = sms_examples()
        for name in ("DOSE MISSING", "SUSTAINED LAG"):
            self.assertIn("LIMIT WATER USE\n  Please limit water use.", examples[name])
            self.assertNotIn("back to normal", examples[name])
        for name in (
            "LAG CLEARED",
            "LOW WATER",
            "DOSE MISSING",
            "PUMP MAINTENANCE",
            "SAND WARNING",
        ):
            with self.subTest(name=name):
                heading, body = examples[name].split("\n", 1)
                self.assertIn(
                    heading, ("Sun Chelan Shores - Lift Station", "Sun Chelan Shores - Sand Filter")
                )
                self.assertEqual(body, body.lstrip())

    # Check lost observation reminder does not claim current high water.
    def test_lost_observation_reminder_does_not_claim_current_high_water(self):
        text = alarm_message("high_water", "reminder", verified=False)
        self.assertIn("Please stop all water use", text)
        self.assertIn("make sure someone has called the plumber", text)
        self.assertNotIn("wastewater level is unusually high", text)

    # Check high water duration uses shared units and retained status is not duplicated.
    def test_high_water_duration_uses_shared_units_and_retained_status_is_not_duplicated(self):
        for seconds, interval in (
            (5, "5 sec"),
            (125, "2 min"),
            (7200, "2 hours"),
            (172800, "2 days"),
            (1209600, "2 weeks"),
        ):
            condition = {
                "active": True,
                "observed_seconds": seconds,
                "start_observed": True,
                "observation_interrupted": False,
            }
            state = {
                "quality": "good",
                "alarms": {"high_water": {}},
                "high_water_condition": condition,
            }
            for phase in ("raise", "reminder"):
                self.assertRegex(
                    alarm_message("high_water", phase, state=state), r"Please stop all water use"
                )
            self.assertIn("too high for " + interval, status_message(state))
            condition["active"] = False
            state["alarms"] = {}
            state["last_abnormal"] = {
                "name": "high_water",
                "description": "Septic tank alarm lasted " + interval + ".",
                "cleared_at": 100,
            }
            self.assertIn(
                "The septic tank level is back to normal.",
                alarm_message("high_water", "clear", state=state),
            )
            self.assertEqual(
                status_message(state).count("Septic tank alarm lasted " + interval + "."), 1
            )
            # A newer, unrelated fault must not erase the completed high-water duration.
            state["last_abnormal"]["name"] = "float_sequence"
            state["last_abnormal"]["description"] = "Float switches disagreed."
            self.assertEqual(
                status_message(state).count("Septic tank alarm lasted " + interval + "."), 1
            )

    # Check high water unknown duration does not claim an exact zero or ongoing gap.
    def test_high_water_unknown_duration_does_not_claim_an_exact_zero_or_ongoing_gap(self):
        state = {
            "quality": "unknown",
            "alarms": {"high_water": {}},
            "high_water_condition": {
                "active": True,
                "observed_seconds": 600,
                "observation_interrupted": True,
            },
        }
        text = alarm_message("high_water", "reminder", verified=False, state=state)
        self.assertIn("make sure someone has called the plumber", text)
        self.assertNotIn("has been unusually high for", text)
        state["high_water_condition"]["observed_seconds"] = 0
        self.assertIn("resume normal water use", alarm_message("high_water", "clear", state=state))

    # Check clearing one alarm does not claim station all clear.
    def test_clearing_one_alarm_does_not_claim_station_all_clear(self):
        text = alarm_message("lag_float", "clear")
        self.assertIn("warning", text)
        self.assertNotIn("Everything is normal", text)
        self.assertNotIn("All problems", text)

    # Check status omits diagnostics and keeps pump state.
    def test_status_omits_diagnostics_and_keeps_pump_state(self):
        text = status_message(
            {
                "quality": "good",
                "alarms": {},
                "pumps": {
                    "pump1": {
                        "running": True,
                        "current_observed_run_seconds": 125,
                        "run_start_observed": True,
                    },
                    "pump2": {"running": False},
                },
            }
        )
        self.assertIn("Pump 1: running 2 min.", text)
        self.assertIn("Pump 2: stopped; no run observed", text)
        for token in ("session", "runtime", "stop_float", "UTC", "TEST MODE", "input quality"):
            self.assertNotIn(token, text)

    # Homeowner warnings omit duration while the requested service report retains it.
    def test_running_duration_covers_status_alarms_and_reminders(self):
        state = {
            "quality": "good",
            "alarms": {"pump1_long_run": {}},
            "pumps": {
                "pump1": {
                    "running": True,
                    "current_observed_run_seconds": 367.9,
                    "run_start_observed": True,
                }
            },
        }
        for code in ("pump1_long_run", "pump1_unexpected_running"):
            for phase in ("raise", "reminder"):
                warning = alarm_message(code, phase, state=state)
                self.assertNotIn("6 min", warning)
                self.assertNotIn("Pump 1", warning)
                self.assertIn("plumber", warning)
        self.assertIn("6 min", status_message(state))
        state["pumps"]["pump1"]["run_start_observed"] = False
        self.assertIn("≥6 min", status_message(state))
        self.assertNotIn(
            "6 min", alarm_message("pump1_long_run", "reminder", verified=False, state=state)
        )

    # Check status summary is concise and duration occurs once.
    def test_status_summary_is_concise_and_duration_occurs_once(self):
        state = {
            "quality": "good",
            "alarms": {"pump_response_mismatch": {}, "pump1_unexpected_running": {}},
            "pumps": {
                "pump1": {
                    "running": True,
                    "current_observed_run_seconds": 367,
                    "run_start_observed": True,
                },
                "pump2": {"running": False},
            },
        }
        text = status_message(state)
        self.assertTrue(text.startswith("Septic System Status"))
        self.assertIn("WARNING: Pump 1 running unexpectedly.", text)
        self.assertEqual(text.count("6 min"), 1)
        self.assertNotIn("Pumps not operating as expected", text)
        self.assertIn("Pump 2: stopped; no run observed", text)
        state["alarms"]["high_water"] = {}
        self.assertIn("Septic tank level too high", status_message(state))

    # Check pump mismatch explains count and identity.
    def test_pump_history_describes_complete_count_mismatches(self):
        from core.sms_text import past_problem

        for expected, running, text in (
            ([2], False, "Neither pump was running when pumping was needed."),
            ([0], True, "Both pumps were running when at least one should have been off."),
        ):
            with self.subTest(expected=expected, running=running):
                state = {
                    "panel": {"expected_running_counts": expected},
                    "pumps": {f"pump{i}": {"running": running} for i in (1, 2)},
                }
                self.assertEqual(past_problem("pump_response_mismatch", state), text)

    # Keep the detailed diagnosis in requested status and the plain action in SMS.
    def test_pump_mismatch_explains_count_and_identity(self):
        cases = [
            (
                [[True, False], [False, True]],
                [False, False],
                "The controller called for a pump. Neither pump is running.",
            ),
            (
                [[True, True]],
                [False, False],
                "The controller called for both pumps. Neither pump is running.",
            ),
            (
                [[True, True]],
                [True, False],
                "The controller called for Pump 2. It is stopped.",
            ),
            (
                [[True, False], [False, True]],
                [True, True],
                "The pumps did not respond as expected. The switches and alternating relay should be checked.",
            ),
            (
                [[False, False]],
                [True, False],
                "A pump is running when it should be stopped. Check whether a switch is set to MAN.",
            ),
            (
                [[False, False]],
                [True, True],
                "A pump is running when it should be stopped. Check whether a switch is set to MAN.",
            ),
            (
                [[True, False], [True, True]],
                [False, False],
                "The controller called for a pump. Neither pump is running.",
            ),
            (
                [[False, False], [True, False], [False, True]],
                [True, True],
                "The pumps did not respond as expected. The switches and alternating relay should be checked.",
            ),
            (
                [[False, True]],
                [True, False],
                "The controller called for Pump 2. It is stopped.",
            ),
        ]
        for choices, actual, explanation in cases:
            state = {
                "quality": "good",
                "alarms": {"pump_response_mismatch": {}},
                "panel": {"possible_motor_states": choices},
                "pumps": {"pump1": {"running": actual[0]}, "pump2": {"running": actual[1]}},
            }
            with self.subTest(choices=choices, actual=actual):
                for phase in ("raise", "reminder"):
                    self.assertIn(
                        "A septic pump did not respond as expected and should be checked",
                        alarm_message("pump_response_mismatch", phase, state=state),
                    )
                    self.assertNotIn(
                        explanation, alarm_message("pump_response_mismatch", phase, state=state)
                    )
                self.assertIn(explanation.rstrip("."), status_message(state))
                unverified = alarm_message(
                    "pump_response_mismatch", "reminder", verified=False, state=state
                )
                self.assertNotIn(explanation, unverified)
                self.assertIn("Current readings are unavailable", unverified)

    # Check stopped age selects compact units and unknown history.
    def test_stopped_age_selects_compact_units_and_unknown_history(self):
        for age, expected in (
            (0, "just now"),
            (59, "59 seconds ago"),
            (60, "1 minute ago"),
            (3599, "59 minutes ago"),
            (3600, "1 hour ago"),
            (86399, "23 hours ago"),
            (86400, "1 day ago"),
            (259200, "3 days ago"),
        ):
            state = {
                "quality": "good",
                "alarms": {},
                "generated_at": 400000,
                "pumps": {
                    "pump1": {"running": False, "last_seen_running": 400000 - age},
                    "pump2": {},
                },
            }
            self.assertIn("Pump 1: stopped, last ran " + expected, status_message(state))
        state["pumps"]["pump1"]["last_run_time_uncertain"] = True
        self.assertIn("last seen running 3 days ago", status_message(state))
        state["pumps"]["pump1"]["last_seen_running"] = None
        self.assertIn("no run observed", status_message(state))

    # Check status blank lines separate header summary and pumps.
    def test_status_blank_lines_separate_header_summary_and_pumps(self):
        text = status_message(
            {
                "quality": "good",
                "alarms": {},
                "monitor_active_seconds": 180,
                "pumps": {"pump1": {}, "pump2": {}},
            }
        )
        self.assertTrue(text.startswith("Septic System Status\n"))
        self.assertRegex(
            text,
            r"System operating normally\.\n\nRegular Pumping\n  Activity unavailable\.\n\nPumps\n  Pump 1:[^\n]+\n  Pump 2:",
        )
        self.assertNotIn("Current status.", text)
        self.assertNotIn("Monitor Active", text)
        self.assertNotIn(STATION, text)

    # Check recent problem is lay description not present fault.
    def test_recent_problem_is_lay_description_not_present_fault(self):
        text = status_message(
            {
                "quality": "good",
                "alarms": {},
                "last_abnormal": {
                    "name": "pump_response_mismatch",
                    "description": "Neither pump was operating when pumping was needed.",
                    "cleared_at": 1000,
                },
                "pumps": {"pump1": {}, "pump2": {}},
            }
        )
        self.assertIn("Previous problem; has ended:", text)
        self.assertIn("Neither pump was operating when pumping was needed.", text)
        self.assertNotIn("System operating normally", text)
        self.assertNotIn("pump_response_mismatch", text)

    # Check latest problem has compact detection age.
    def test_latest_problem_has_compact_detection_age(self):
        for elapsed, expected in (
            (1, "1 second"),
            (45, "45 seconds"),
            (120, "2 minutes"),
            (7200, "2 hours"),
            (172800, "2 days"),
        ):
            state = {
                "quality": "good",
                "alarms": {},
                "generated_at": 200000 + elapsed,
                "last_abnormal": {
                    "name": "high_water",
                    "detected_at": 200000,
                    "cleared_at": 200001,
                    "description": "The wastewater level rose unusually high.",
                },
            }
            self.assertIn(
                "Previous problem (detected " + expected + " ago); has ended:",
                status_message(state),
            )

    # Check float warning names the actual disagreement.
    def test_float_warning_names_the_actual_disagreement(self):
        from core.sms_text import past_problem

        state = {
            "quality": "good",
            "alarms": {"float_sequence": {}},
            "float_conflicts": [
                {"higher": "Lag Float", "lower": "Lead Float"},
                {"higher": "Lead Float", "lower": "Stop Float"},
            ],
        }
        for phase in ("raise", "reminder"):
            text = alarm_message("float_sequence", phase, state=state)
            self.assertIn("The monitor can't reliably tell how full the septic tank is", text)
            self.assertNotIn("Lag Float", text)
            self.assertNotIn("Stop Float", text)
        self.assertIn("Lag Float is ON while Lead Float is OFF", status_message(state))
        past = past_problem("float_sequence", state)
        self.assertIn("Lag Float was ON while Lead Float was OFF", past)
        state["alarms"]["float_sequence"]["past_description"] = past
        self.assertIn(
            "Current readings are unavailable",
            alarm_message("float_sequence", "reminder", verified=False, state=state),
        )

    # Check running line has compact duration and float cause.
    def test_running_line_has_compact_duration_and_float_cause(self):
        from core.sms_text import running_sentence

        for seconds, expected in ((3, "3 sec"), (60, "1 min"), (125, "2 min")):
            text = running_sentence(
                "Pump 1",
                {"current_observed_run_seconds": seconds, "run_start_observed": True},
                "Lead Float ON.",
            )
            self.assertEqual(text, "Pump 1: running " + expected + "; Lead Float ON.")
            self.assertNotIn("0 min", text)
            self.assertNotIn("0 sec", text)
        self.assertEqual(
            running_sentence(
                "Pump 1",
                {"current_observed_run_seconds": 0, "run_start_observed": True},
                "Lead Float ON.",
            ),
            "Pump 1: just started; Lead Float ON.",
        )
        ambiguous = running_sentence(
            "Pump 1", {"current_observed_run_seconds": 3}, "Lead Float ON; Lag Float ON."
        )
        self.assertNotIn("because", ambiguous)

    # Check pumps reply matches status details and handles missing data.
    def test_pumps_reply_matches_status_details_and_handles_missing_data(self):
        from core.sms_text import pump_lines

        state = {
            "quality": "good",
            "generated_at": 2000,
            "monitor_active_seconds": 120,
            "pumps": {
                "pump1": {
                    "running": True,
                    "current_observed_run_seconds": 65,
                    "run_start_observed": True,
                },
                "pump2": {"running": False, "last_seen_running": 1880},
            },
            "panel": {"run_reasons": {"pump1": "Lead Float ON."}},
        }
        text = "\n".join(pump_lines(state))
        self.assertIn("Pump 1: running 1 min.", text)
        self.assertNotIn("; Lead Float ON", text)
        self.assertIn("Pump 2: stopped, last ran 2 minutes ago", text)
        for line in text.splitlines()[1:]:
            self.assertIn(line, status_message(state))
        state["quality"] = "unknown"
        unknown = "\n".join(pump_lines(state))
        self.assertEqual(unknown.count("current state unknown"), 2)
        self.assertNotIn("because", unknown)

    # Check failed to run wording.
    def test_failed_to_run_wording(self):
        for number in (1, 2):
            text = alarm_message("pump%d_failed_to_run" % number, "raise")
            self.assertIn("A plumber should check the septic pump.", text)
            self.assertNotIn("showing as running", text)

    # Check unknown and unavailable never look healthy.
    def test_unknown_and_unavailable_never_look_healthy(self):
        unknown = status_message({"quality": "unknown", "alarms": {"high_water": {}}})
        self.assertIn("Float and pump readings unavailable", unknown)
        self.assertNotIn("System operating normally", unknown)
        for stale in (False, True):
            text = unavailable_message(stale=stale)
            self.assertNotIn(STATION, text)
            self.assertNotIn("System operating normally", text)
            self.assertNotIn("/dev/shm", text)

    # Check heartbeat and unknown future alarm use plain text.
    def test_heartbeat_and_unknown_future_alarm_use_plain_text(self):
        text = status_message({"quality": "good", "alarms": {}}, heartbeat=True)
        self.assertIn("System operating normally.", text)
        self.assertNotIn("monitor is working", text)
        self.assertNotIn("Pump 1", text)
        future = alarm_message("future_internal_code", "raise")
        self.assertNotIn("future_internal_code", future)
        self.assertNotIn(STATION, text)

    # Check status includes separate approximate counts and total time.
    def test_status_includes_separate_approximate_counts_and_total_time(self):
        state = {
            "quality": "good",
            "alarms": {},
            "pumps": {
                "pump1": {
                    "running": True,
                    "run_start_observed": True,
                    "current_observed_run_seconds": 120,
                    "starts": 123,
                    "observed_runtime_seconds": 12 * 3600 + 59,
                },
                "pump2": {"running": False, "starts": 1, "observed_runtime_seconds": 45},
            },
        }
        text = status_message(state)
        self.assertIn("Pump 1: running 2 min", text)
        self.assertNotIn("Approximate Pump Totals", text)
        text = report_text(
            ["Approximate Pump Totals", pump_totals_start_line(state), *pump_totals_lines(state)]
        )
        self.assertIn(
            "Approximate Pump Totals\n  Start time unknown\n  Pump 1\n  Starts: 123; Runtime: 12 hours\n  Average per start: 5.9 min",
            text,
        )
        self.assertIn("Pump 2\n  Starts: 1; Runtime: 45 sec\n  Average per start: 0.8 min", text)
        self.assertNotIn("Approximate Pump Totals", status_message(state, heartbeat=True))

    # Check status totals do not claim live feedback and handle zero or missing.
    def test_status_totals_do_not_claim_live_feedback_and_handle_zero_or_missing(self):
        state = {
            "quality": "unknown",
            "alarms": {},
            "pumps": {
                "pump1": {"starts": 0, "observed_runtime_seconds": 0},
                "pump2": {"starts": 17, "observed_runtime_seconds": 3 * 604800},
            },
        }
        text = status_message(state)
        self.assertIn("Float and pump readings unavailable", text)
        self.assertNotIn("Pump 2: stopped", text)
        text = report_text(["Approximate Pump Totals", *pump_totals_lines(state)])
        self.assertIn("Pump 1\n  Starts: 0; Runtime: 0 hours", text)
        self.assertIn(
            "Pump 2\n  Starts: 17; Runtime: 3 weeks\n  Average per start: 1778.8 min", text
        )
        text = report_text(["Approximate Pump Totals", *pump_totals_lines({"pumps": {}})])
        self.assertIn("Pump 1: totals unavailable", text)
        self.assertNotIn("Pump 1: 0 cycles", text)

    # Check total start is formatted as a date distinct from uptime.
    def test_total_start_is_formatted_as_a_date_distinct_from_uptime(self):
        from datetime import datetime, timezone

        origin = datetime(2026, 10, 28, 16, 30, tzinfo=timezone.utc).timestamp()
        state = {
            "quality": "good",
            "alarms": {},
            "generated_at": origin + 86400,
            "monitor_active_seconds": 60,
            "display_timezone": "America/Los_Angeles",
            "counter_snapshot": {"totals_started_at": origin},
            "pumps": {},
        }
        self.assertEqual(pump_totals_start_line(state), "Since Oct 28, 2026 at 9:30 AM PDT")
        text = status_message(state)
        self.assertNotIn("Monitor Active", text)
        self.assertNotIn("Approximate Pump Totals", text)
        self.assertNotIn("Recorded pump totals", text)
        state["display_timezone"] = "Invalid/Zone"
        self.assertEqual(pump_totals_start_line(state), "Since Oct 28, 2026 at 4:30 PM UTC")
        state["counter_snapshot"]["totals_started_at"] = None
        self.assertEqual(pump_totals_start_line(state), "Start time unknown")
        state["counter_snapshot"]["totals_started_at"] = state["generated_at"] + 1
        self.assertEqual(pump_totals_start_line(state), "Start time unknown")

    # Identify SUBSCRIBE confirmations once, including a custom installation name.
    def test_join_identification_is_explicit_and_idempotent(self):
        reply = notification_text("You are subscribed as Pat.", "Example Monitor")
        self.assertEqual(reply, "Example Monitor\nYou are subscribed as Pat.")
        self.assertEqual(notification_text(reply, "Example Monitor"), reply)


if __name__ == "__main__":
    unittest.main()

    # Peer names replace generic references without altering machine frames or actual float semantics.
    def test_named_peer_and_float_signal_names(self):
        from core.sms_text import named_partner, float_lines

        config = {"station_role": "sand_filter", "partner": {"name": "Harbor Monitor"}}
        self.assertEqual(
            named_partner("Ask the sibling monitor or other monitor", config),
            "Ask Harbor Monitor or Harbor Monitor",
        )
        self.assertEqual(named_partner("@PartnerMonitor", config), "@PartnerMonitor")
        lines = float_lines(
            {
                "panel_profile": "sand_filter",
                "quality": "good",
                "inputs": {"lead_request": True, "lag_output": False, "stop_supply": True},
            }
        )
        self.assertIn("Pumping cycle: ON", lines)
        self.assertIn("Lag demand: OFF", lines)
