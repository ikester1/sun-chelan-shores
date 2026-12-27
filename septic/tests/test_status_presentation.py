"""One status-family renderer over bounded observations, with no stored report/history."""

import copy
import unittest
from core import sms_text, homeowner_status, system_information
from core.inter_monitor_protocol import pack_status, unpack_status


# Keep the complete presentation example local to the report tests.
def healthy_status():
    return {
        "quality": "good",
        "input_age_seconds": 0,
        "generated_at": 2000000,
        "operational_monotonic": 1000,
        "system_name": "Lake Equipment",
        "monitor_active_seconds": 3600,
        "alarms": {},
        "pending_problems": [],
        "inputs": {
            "high_water": False,
            "lead_request": False,
            "s2_request": False,
            "s1_request": False,
            "control_power_ok": True,
            "auto_supply": True,
        },
        "pumps": {
            "pump1": {
                "running": False,
                "starts": 10,
                "observed_runtime_seconds": 600,
                "last_seen_running": 1999400,
            },
            "pump2": {
                "running": True,
                "starts": 8,
                "observed_runtime_seconds": 500,
                "current_observed_run_seconds": 120,
            },
        },
        "counter_snapshot": {"totals_started_at": 1900000},
    }


class StatusPresentationTests(unittest.TestCase):
    def test_partner_recovery_explains_who_checks(self):
        """Identical local recovery can call for waiting, a direct text or a visit."""
        state = healthy_status()
        peer = healthy_status()
        state["station_link"] = {
            "enabled": True,
            "name": "Ridge Filter",
            "number": "+12065550102",
            "remote": {"status": peer, "received_mono": 1000},
        }

        def cleared():
            """Use the actual policy, including report age, for every message."""
            return sms_text.recovery_message(state, homeowner_status.recovery_advice(state))

        peer["alarms"] = {"lag_float": {}}
        self.assertIn("monitor at Ridge Filter will text you", cleared())
        peer["texts_off"] = True
        self.assertNotIn("will text you", cleared())
        self.assertIn("STATUS directly to Ridge Filter", cleared())
        peer["texts_off"] = False
        peer["input_age_seconds"] = 301
        stale = cleared()
        self.assertIn("Please keep limiting water use.", stale)
        self.assertIn("no current readings from Ridge Filter", stale)
        self.assertIn("STATUS directly to Ridge Filter at (206) 555-0102", stale)
        self.assertNotIn("will text you", stale)
        peer.update(input_age_seconds=0, alarms={"pump1_long_run": {}})
        self.assertIn("arrange for a plumber to check the pumps at Ridge Filter", cleared())
        peer["alarms"] = {"panel_alarm": {}}
        self.assertIn("check the septic system at Ridge Filter", cleared())
        peer["alarms"] = {"high_water": {}}
        self.assertTrue(cleared().startswith("STOP WATER USE"))

    def test_recovery_claims_follow_the_evidence(self):
        """No sensor agreement, power return or quiet panel alone proves normal use."""
        state = healthy_status()

        def clear(name):
            """Use one source and change only the surviving conditions."""
            return sms_text.alarm_message(name, "clear", state=state)

        self.assertEqual(
            clear("panel_alarm"), "The alarm on the Lake Equipment control panel has stopped."
        )
        self.assertEqual(clear("float_sequence"), "The tank sensors agree again.")
        state["alarms"] = {"lag_float": {}}
        power = clear("control_power_failure")
        self.assertTrue(power.startswith("Please keep limiting water use."))
        self.assertIn("still checking the tank level", power)
        state["input_age_seconds"] = 301
        self.assertIn("doesn't have all the current readings", clear("control_power_failure"))
        self.assertNotIn("still checking", clear("control_power_failure"))
        state["alarms"] = {"high_water": {}}
        state["high_water_condition"] = {"active": False}
        self.assertNotIn("water stays down", sms_text.status_report(state))
        state["input_age_seconds"] = 0
        for name in (
            "float_sequence",
            "panel_alarm",
            "redundant_off_low_level",
            "automatic_supply_failure",
        ):
            self.assertTrue(clear(name).startswith(sms_text.STOP_WATER_USE))
            self.assertNotIn("normally", clear(name))

    # Existing public imports forward to the one renderer; observation modules own no copied formatter.
    def test_formatters_have_one_owner(self):
        for name in (
            "homeowner_message",
            "high_water_reminder",
            "advice_text",
            "notification_text",
        ):
            self.assertIs(getattr(homeowner_status, name), getattr(sms_text, name))
        for name in ("station_info_lines", "monitor_info_lines", "sysinfo_message"):
            self.assertIs(getattr(system_information, name), getattr(sms_text, name))

    # Both channels distinguish an absent monitor from a configured one that missed the check.
    def test_healthy_replies_require_every_configured_station(self):
        state = healthy_status()
        state["panel_profile"] = "lakeside"
        peer = healthy_status()
        for weekly in (False, True):
            with self.subTest(weekly=weekly):
                state["station_link"] = {"configured": False, "name": "Sand Filter"}
                before = copy.deepcopy(state)
                self.assertEqual(
                    sms_text.status_report(state, weekly=weekly),
                    "NORMAL\n  Everything looks good at Lake Equipment."
                    if weekly
                    else "NORMAL\n  Everything looks good.",
                )
                self.assertEqual(state, before)
                state["station_link"].update(
                    configured=True, active=True, remote={"status": peer, "received_mono": 1000}
                )
                self.assertEqual(
                    sms_text.status_report(state, weekly=weekly),
                    "NORMAL\n  Everything looks good at both stations.",
                )
                missed = sms_text.status_report(state, weekly=weekly, refreshed=(True, False))
                self.assertIn("MONITOR PROBLEM", missed)
                self.assertIn("Sand Filter", missed)
                self.assertNotIn("Everything looks good", missed)

    # All weekly conditions use the same advice policy without acquiring or assembling station detail.
    def test_weekly_updates_stay_short_for_problems_and_uncertainty(self):
        states = [healthy_status()]
        for alarm in ("high_water", "lag_check", "lag_float", "automatic_supply_failure"):
            state = healthy_status()
            state["alarms"] = {alarm: {}}
            states.append(state)
        state = healthy_status()
        state["quality"] = "unknown"
        states.append(state)
        state = healthy_status()
        state["pending_problems"] = ["pump1_failed_to_run"]
        states.append(state)
        for state in states:
            with self.subTest(alarms=state["alarms"], quality=state["quality"]):
                expected = sms_text.action_label(homeowner_status.status_advice(state))
                body = sms_text.status_report(state, weekly=True)
                self.assertEqual(body.splitlines()[0], expected)
                self.assertNotIn("last ran", body)
                self.assertLess(len(body), 350)

    # A switch concern or active well trip must never get the healthy reassurance.
    def test_weekly_reassurance_excludes_switch_and_well_concerns(self):
        state = healthy_status()
        self.assertIn(
            "Everything looks good at Lake Equipment.",
            sms_text.status_report(state, weekly=True),
        )
        state["pump_modes"] = {"pump1": "unknown", "pump2": "auto"}
        self.assertNotIn("Everything looks good", sms_text.status_report(state, weekly=True))
        state["pump_modes"]["pump1"] = "off"
        result = sms_text.status_report(state, weekly=True)
        self.assertNotIn("Everything looks good", result)
        self.assertIn(sms_text.manually_off(1), result)
        state["pump_modes"]["pump1"] = "auto"
        state["well_signal"] = "active"
        result = sms_text.status_report(state, weekly=True)
        self.assertNotIn("Everything looks good", result)
        self.assertIn(sms_text.WELL_ACTIVE, result)
        state["quality"] = "unknown"
        self.assertIn(sms_text.WELL_UNKNOWN, sms_text.status_report(state, weekly=True))

    # Advice remains first while urgent messages retain their original short content.
    def test_warning_and_recovery_renderers_stay_short(self):
        state = healthy_status()
        state["alarms"] = {"high_water": {}}
        state["inputs"]["high_water"] = True
        state["high_water_condition"] = {"active": True}
        text = sms_text.status_report(state)
        self.assertTrue(text.startswith("STOP WATER USE"))
        self.assertNotIn("Pump 1:", sms_text.alarm_message("high_water", "raise"))
        self.assertEqual(sms_text.recovery_message(state, "normal"), sms_text.RECOVERED)
        state["inputs"]["high_water"] = False
        state["high_water_condition"]["active"] = False
        self.assertIn(
            "The monitor is checking whether the water stays down", sms_text.status_report(state)
        )

    # Pending, cleared and pre-restart information must never be presented as an all-clear or complete history.
    def test_recent_and_pending_information_has_clear_boundaries(self):
        state = healthy_status()
        state["pending_problems"] = ["pump1_failed_to_run"]
        self.assertTrue(
            sms_text.status_report(state).startswith(
                "MONITOR PROBLEM\n  The monitor is checking a possible problem."
            )
        )
        state["pending_problems"] = []
        state["last_abnormal"] = {
            "name": "high_water",
            "detected_at": 1900000,
            "cleared_at": 1996400,
            "description": "Recorded high water",
        }
        text = sms_text.status_report(state)
        self.assertIn(
            "Recent: Lake Equipment septic tank level too high; ended 1 hr ago",
            text.replace("1 hour", "1 hr"),
        )
        state["last_abnormal"]["cleared_at"] = 1000000
        state["last_abnormal"]["detected_at"] = 999999
        text = sms_text.status_report(state)
        self.assertNotIn("cleared", text)
        self.assertNotIn("Earlier problem history", text)

    # A stale report gives no present-tense level or running claim; old formats cannot fabricate raw levels.
    def test_stale_and_missing_readings_are_explicit(self):
        state = healthy_status()
        state["input_age_seconds"] = 301
        text = sms_text.status_report(state)
        self.assertIn("Readings unavailable.", text)
        self.assertNotIn("Pump 2 running", text)
        self.assertNotIn("Septic tank level is normal.", text)
        del state["inputs"]
        state["input_age_seconds"] = 0
        self.assertIn("Current septic tank level is unknown.", sms_text.status_report(state))

    # The compact extension round-trips existing observations and rejects malformed words before use.
    def test_signal_and_last_running_wire_fields(self):
        state = healthy_status()
        other = unpack_status(pack_status(state))
        self.assertEqual(other["inputs"], state["inputs"])
        self.assertEqual(other["pumps"]["pump1"]["last_seen_running"], 1999400)
        self.assertNotIn("last_seen_running", other["pumps"]["pump2"])
        from core.inter_monitor_protocol import STATUS_FIELDS, SIGNAL_FIELDS

        values = pack_status(state)
        word = STATUS_FIELDS.index("signal_word")
        values[word] = 1  # An UP bit without a known-signal bit is invalid.
        with self.assertRaises(ValueError):
            unpack_status(values)
        values[word] = 1 << (2 * len(SIGNAL_FIELDS))
        with self.assertRaises(ValueError):
            unpack_status(values)
        state["pumps"]["pump1"]["last_run_time_uncertain"] = True
        self.assertTrue(
            unpack_status(pack_status(state))["pumps"]["pump1"]["last_run_time_uncertain"]
        )

    # Cached peer times are aged through transit, and a disabled peer supplies no current septic readings.
    def test_peer_fields_age_without_new_history(self):
        local = healthy_status()
        peer = healthy_status()
        peer["generated_at"] -= 120
        peer["pumps"]["pump1"]["last_seen_running"] -= 120
        local["station_link"] = {
            "enabled": True,
            "active": True,
            "name": "Hill Equipment",
            "summary": "Monitor link working",
            "remote": {"status": peer, "sysinfo": {"uptime": 1000}, "received_mono": 880},
        }
        text = sms_text.status_report(local)
        self.assertIn("Everything looks good at both stations.", text)
        self.assertNotIn("12 min ago", text)
        local["station_link"]["active"] = False
        text = sms_text.status_report(local)
        self.assertIn("Hill Equipment - Readings unavailable", text)
        self.assertIn("marked out of service", text)

    # A brief demand stays quiet, then both alert stages agree across delivery channels.
    def test_brief_lag_is_quiet_but_sustained_lag_is_reported_at_both_stations(self):
        for sand in (False, True):
            with self.subTest(sand=sand):
                state = healthy_status()
                state["panel_profile"] = "sand_filter" if sand else "lakeside"
                signal = "lag_output" if sand else "s2_request"
                state["inputs"][signal] = True
                if sand:
                    state["inputs"].update(stop_supply=True, redundant_off_float=True)
                report = sms_text.status_report(state)
                self.assertTrue(report.startswith("NORMAL"))
                self.assertNotIn("Pump 2 is running.", report)
                self.assertNotIn("The septic tank level is higher than usual.", report)
                self.assertNotIn("Septic tank level is normal.", report)
                state["alarms"]["lag_float"] = {}
                report = sms_text.status_report(state)
                self.assertTrue(report.startswith("LIMIT WATER USE"))
                self.assertIn("The septic tank level is higher than usual.", report)

                state["inputs"].update(lead_request=True, s1_request=True, s2_request=True)
                for name, advice in (("lag_float", "lag"), ("lag_check", "lag_check")):
                    state["alarms"] = {name: {}}
                    action = sms_text.advice_text(advice)
                    self.assertIn("Please limit water use", action)
                    self.assertIn(action, sms_text.alarm_message(name, "raise", state=state))
                    self.assertIn(action, sms_text.alarm_message(name, "reminder", state=state))
                    self.assertTrue(
                        sms_text.status_report(state).startswith("LIMIT WATER USE\n  " + action)
                    )

    def test_pump_clearance_with_open_partner_level_warning(self) -> None:
        """An unresolved warning alone cannot establish the partner's present level."""
        for sand in (False, True):
            local, peer = healthy_status(), healthy_status()
            name = "Ridge Filter" if sand else "Cedar Lift"
            local["system_name"] = "Cedar Lift" if sand else "Ridge Filter"
            pending = f"The monitor at {name} will text you when you can use water normally again."
            local["station_link"] = {
                "enabled": True,
                "name": name,
                "remote": {"status": peer, "received_mono": 1000},
            }
            peer["inputs"].update(lead_request=True, s2_request=sand)
            if sand:
                peer["inputs"].update(stop_supply=True, redundant_off_float=True, lag_output=False)
            for alarm in ("lag_float", "lag_check"):
                with self.subTest(sand=sand, alarm=alarm):
                    peer["alarms"] = {alarm: {}, "pumping_recovery": {}}
                    signal = "lag_output" if sand else "s2_request"
                    peer["inputs"][signal] = False
                    peer["input_age_seconds"] = 0
                    body = sms_text.alarm_message("pump_response_mismatch", "clear", state=local)
                    self.assertEqual(
                        body,
                        f"Please keep limiting water use. {name} is taking longer than usual "
                        f"to pump the tank down. Pumping at {local['system_name']} looks normal now.",
                    )
                    self.assertIn(
                        "Please limit water use. " + pending, sms_text.status_report(local)
                    )
                    peer["inputs"]["lead_request"] = False
                    fallback = sms_text.alarm_message(
                        "pump_response_mismatch", "clear", state=local
                    )
                    self.assertIn(pending, fallback)
                    self.assertNotIn("taking longer", fallback)
                    self.assertNotIn("looks normal", fallback)
                    peer["inputs"]["lead_request"] = True
                    peer["inputs"][signal] = True
                    body = sms_text.alarm_message("pump_response_mismatch", "clear", state=local)
                    self.assertIn(
                        "still high" if alarm == "lag_check" else "higher than usual", body
                    )
                    missed = sms_text.status_report(local, refreshed=(True, False))
                    self.assertIn(pending, missed)
                    peer["input_age_seconds"] = 301
                    self.assertIn(
                        f"The tank warning at {name} still applies.",
                        sms_text.homeowner_message(local),
                    )
                    self.assertNotIn("will text you", sms_text.homeowner_message(local))

    def test_one_station_cannot_promise_to_end_both_restrictions(self):
        """An unrelated pump problem can outlast the automatic level check."""
        local, peer = healthy_status(), healthy_status()
        local["alarms"] = {"lag_check": {}}
        peer["alarms"] = {"pump_response_mismatch": {}}
        peer["inputs"]["lead_request"] = True
        local["station_link"] = {
            "enabled": True,
            "name": "Ridge Filter",
            "remote": {"status": peer, "received_mono": 1000},
        }
        text = sms_text.alarm_message("redundant_off_low_level", "clear", state=local)
        self.assertIn("Please keep limiting water use.", text)
        self.assertIn("above the low-level warning point again", text)
        self.assertIn("The tank warning at Lake Equipment still applies.", text)
        self.assertNotIn("will text you", text)

    # Use actual configured names and distinguish both Lag stages without diagnosing failed pumps.
    def test_compact_lag_examples_and_manual_off(self):
        s = healthy_status()
        s["system_name"] = "Cedar Lift"
        s["inputs"].update(s2_request=True, lead_request=True, s1_request=True)
        s["pumps"]["pump1"]["running"] = True
        s["alarms"] = {"lag_float": {}}
        text = sms_text.status_report(s)
        self.assertTrue(text.startswith("LIMIT WATER USE"))
        self.assertIn("put off showers, laundry and dishwashing.", text)
        self.assertIn("Cedar Lift tank level warning.", text)
        self.assertNotIn("failed", text)
        s["alarms"] = {"lag_check": {}}
        s["pump_modes"] = {"pump1": "auto", "pump2": "off"}
        s["pumps"]["pump2"]["running"] = False
        text = sms_text.status_report(s)
        self.assertTrue(text.startswith("LIMIT WATER USE\n  " + sms_text.advice_text("lag_check")))
        self.assertIn("Pump 2 is recorded as OFF.", text)
        self.assertNotIn("running time", text)

    # Show one latest relevant event across stations and omit healthy link ages/history.
    def test_one_recent_event_and_brief_healthy_link(self):
        s = healthy_status()
        p = healthy_status()
        s["last_abnormal"] = {"name": "high_water", "detected_at": 1990000, "cleared_at": 1996400}
        p["last_abnormal"] = {"name": "lag_float", "detected_at": 1997000, "cleared_at": 1998200}
        s["station_link"] = {
            "enabled": True,
            "active": True,
            "name": "Ridge Filter",
            "summary": "Monitor link working; last verified 1 min ago",
            "remote": {"status": p, "received_mono": 1000},
        }
        text = sms_text.status_report(s)
        self.assertEqual(text.count("Recent:"), 1)
        self.assertIn("Recent: Ridge Filter", text)
        self.assertIn("Everything looks good at both stations.", text)
        self.assertNotIn("last verified", text)
        s["station_link"]["failed"] = True
        s["station_link"]["summary"] = "Monitor link: no reply; last verified 2 hr ago"
        s["station_link"]["last_verified_at"] = s["generated_at"] - 7200
        self.assertNotIn("Everything looks good at both stations.", sms_text.status_report(s))

    # Equivalent physical conditions have one core condition and one text at either panel.
    def test_both_panels_share_conditions_through_ordinary_pumping_and_pauses(self):
        from core.pumping_watch import normal_water_level

        for sand in (False, True):
            for demand in (False, True):
                for scheduled in (False, True):
                    with self.subTest(sand=sand, demand=demand, scheduled=scheduled):
                        s = healthy_status()
                        x = s["inputs"]
                        x.update(lead_request=demand, s1_request=scheduled)
                        if sand:
                            x.update(stop_supply=True, redundant_off_float=True, lag_output=False)
                        self.assertEqual(homeowner_status.status_water_condition(s), "normal")
                        self.assertIn("Everything looks good.", sms_text.status_report(s))
                        self.assertNotIn("below the alarm", sms_text.status_report(s))
                        if demand or sand:
                            self.assertFalse(normal_water_level(x, sand))

    def test_shared_water_conditions_preserve_elevated_alarm_and_recovery_distinctions(self):
        for sand in (False, True):
            s = healthy_status()
            x = s["inputs"]
            lag = "lag_output" if sand else "s2_request"
            if sand:
                x.update(stop_supply=True, redundant_off_float=True, lag_output=False)
            x.update(lead_request=True)
            s["alarms"] = {"lag_float": {}}
            self.assertEqual(homeowner_status.status_water_condition(s), "recovery_pending")
            x[lag] = True
            self.assertEqual(homeowner_status.status_water_condition(s), "elevated")
            x["high_water"] = True
            self.assertEqual(homeowner_status.status_water_condition(s), "high_water")
            x.update(high_water=False, lead_request=False)
            x[lag] = False
            if sand:
                x["stop_supply"] = False
            self.assertEqual(homeowner_status.status_water_condition(s), "recovering")
            self.assertIn(
                "The monitor is checking whether the water stays down", sms_text.status_report(s)
            )
            x["auto_supply"] = False
            self.assertEqual(homeowner_status.status_water_condition(s), "unavailable")
            self.assertNotIn("Everything looks good", sms_text.status_report(s))

    def test_partial_readings_name_the_affected_station_in_either_direction(self):
        for local_name, peer_name in [
            ("Cedar Lift", "Ridge Filter"),
            ("Ridge Filter", "Cedar Lift"),
        ]:
            for bad in ("local", "peer", "both"):
                with self.subTest(local=local_name, bad=bad):
                    s = healthy_status()
                    p = healthy_status()
                    s["system_name"] = local_name
                    s["station_link"] = {
                        "enabled": True,
                        "active": True,
                        "name": peer_name,
                        "remote": {"status": p, "received_mono": 1000},
                        "summary": "No reply from " + peer_name,
                    }
                    if bad in ("local", "both"):
                        s["quality"] = "unknown"
                    if bad in ("peer", "both"):
                        p["quality"] = "unknown"
                    text = sms_text.status_report(s)
                    self.assertNotIn(sms_text.UNKNOWN, text)
                    self.assertTrue(text.startswith("MONITOR PROBLEM\n"))
                    self.assertNotIn("readings are available.", text)
                    self.assertEqual(
                        local_name + " - Readings unavailable." in text, bad in ("local", "both")
                    )
                    self.assertEqual(
                        peer_name + " - Readings unavailable." in text, bad in ("peer", "both")
                    )

    def test_failed_exchange_never_presents_cached_normal_as_current(self):
        s = healthy_status()
        p = healthy_status()
        s["station_link"] = {
            "enabled": True,
            "active": True,
            "name": "Ridge Filter",
            "failed": True,
            "remote": {"status": p, "received_mono": 1000},
            "summary": "No reply from Ridge Filter",
        }
        text = sms_text.status_report(s)
        self.assertIn("Ridge Filter - Readings unavailable.", text)
        self.assertNotIn("Everything looks good", text)
        self.assertNotIn("Cellular link between the monitors is OK.", text)
        p["alarms"] = {"high_water": {}}
        p["high_water_condition"] = {"active": True}
        text = sms_text.status_report(s)
        self.assertTrue(text.startswith("STOP WATER USE"))
        self.assertIn("Readings unavailable.", text)

    def test_partial_status_never_grants_gradual_use_from_cached_peer_facts(self):
        s = healthy_status()
        p = healthy_status()
        s["alarms"] = {"high_water": {}}
        s["high_water_condition"] = {"active": False}
        s["station_link"] = {
            "enabled": True,
            "active": True,
            "name": "Ridge Filter",
            "failed": True,
            "remote": {"status": p, "received_mono": 1000},
            "summary": "No reply from Ridge Filter",
        }
        self.assertEqual(homeowner_status.status_advice(s), "stop")
        self.assertNotIn(sms_text.LAG_CLEARED, sms_text.status_report(s))
        self.assertIn("Readings unavailable.", sms_text.status_report(s))

    # Request-specific facts must override the historical working summary at either station.
    def test_unanswered_request_never_reuses_working_link_summary(self):
        for local_name, peer_name in (
            ("Cedar Lift", "Ridge Filter"),
            ("Ridge Filter", "Cedar Lift"),
        ):
            s = healthy_status()
            p = healthy_status()
            s["system_name"] = local_name
            s["station_link"] = {
                "enabled": True,
                "active": True,
                "name": peer_name,
                "failed": False,
                "number": "+12065550188",
                "last_verified_at": s["generated_at"] - 3600,
                "summary": "Monitor link to " + peer_name + " working; last verified 1 hour ago",
                "remote": {"status": p, "received_mono": 1000},
            }
            text = sms_text.status_report(s, refreshed=(True, False))
            self.assertTrue(text.startswith("MONITOR PROBLEM\n"))
            self.assertIn(peer_name + " - No reply to this STATUS request.", text)
            self.assertIn("Last successful contact: 1 hour ago.", text)
            self.assertIn(
                "You can text STATUS directly to " + peer_name + " at (206) 555-0188.", text
            )
            self.assertNotIn("working", text)
            self.assertNotIn("Everything looks good", text)
            self.assertNotIn("Last readings", text)
            p["alarms"] = {"high_water": {}}
            p["high_water_condition"] = {"active": True}
            self.assertTrue(
                sms_text.status_report(s, refreshed=(True, False)).startswith("STOP WATER USE")
            )

    # A responding monitor without current panel readings is not an unanswered request.
    def test_reply_with_missing_readings_is_distinct_from_no_reply(self):
        s = healthy_status()
        p = healthy_status()
        p["quality"] = "unknown"
        s["station_link"] = {
            "enabled": True,
            "active": True,
            "name": "Ridge Filter",
            "summary": "Monitor link working",
            "remote": {"status": p, "received_mono": 1000},
        }
        text = sms_text.status_report(s, refreshed=(True, True))
        self.assertIn("Ridge Filter - Monitor replied. Current readings unavailable.", text)
        self.assertNotIn("No reply", text)
        self.assertNotIn("You can text STATUS directly", text)
        self.assertNotIn("working", text)
        text = sms_text.status_report(s, refreshed=(True, False))
        self.assertIn("No reply to this STATUS request.", text)
        self.assertNotIn("Last successful contact", text)  # No known verified contact timestamp.
