"""Homeowner notification boundaries using real rules/queues and isolated state."""

import copy
from tests.status_expectations import BOTH_HEALTHY, REASSURANCE
from tests.observations import SettledEngine
from core.homeowner_status import homeowner_message, UNKNOWN, RECOVERED, RESTORED, PARTIAL
from core.subscriptions import display_phone
from core.sms_text import STORAGE_RESTORED, ALARM_TEXT
from targets.simulator.adapter import prepare_incoming_sms
from tests.delivery_fixture import PairedDelivery
from tests.observations import sample, sand


class HomeownerTests(PairedDelivery):
    # Recover supply on Sand Filter while controlling the Lift readings and their freshness.
    def recover_supply(self, *, refresh_at=None, **lift):
        for t in range(370):
            self.clock.t = t
            self.a.step(sample(**lift))
            self.b.step(sand(auto_supply=t >= 7))
            if t == refresh_at:
                self.b.station_link.start("status", self.b.station_link.exchange())
            for engine in self.engines:
                engine.messaging_progress()
            self.flush()

    # A framed handoff must preserve the original recovery text.
    def test_supply_recovery_handoff(self):
        self.recover_supply(refresh_at=300)
        clear = "The pumps can start automatically again. You can use water normally unless a plumber has told you otherwise."
        self.assertEqual(sum(clear in text for text in self.delivered_bodies), 1)
        self.assertNotIn("automatic_supply_failure", self.b.s["alarms"])

    # Stale peer readings cannot turn a local control recovery into permission for normal use.
    def test_supply_recovery_handoff_with_stale_peer(self):
        self.recover_supply()
        self.assertTrue(any("You can use water normally" in text for text in self.delivered_bodies))
        self.assertFalse(any("plumber's attention" in text for text in self.delivered_bodies))
        self.assertNotIn("automatic_supply_failure", self.b.s["alarms"])

    # A real peer high-water episode prevents an all-clear when local supply recovers.
    def test_supply_recovery_handoff_keeps_peer_warning(self):
        self.recover_supply(
            high_water=True,
            s2_request=True,
            lead_request=True,
            pump1_running=True,
            pump2_running=True,
        )
        self.assertIn(
            "Please stop all water use now. The pumps can start automatically again.",
            self.delivered_bodies,
        )
        self.assertFalse(
            any("You can use water normally" in text for text in self.delivered_bodies)
        )

    # Monitor faults do not imply stopped pumps, septic repair, or normal conditions.
    def test_plain_status_distinguishes_monitor_and_septic_problems(self):
        state = {"quality": "good", "input_age_seconds": 0, "alarms": {}}
        self.assertEqual(homeowner_message(state), "Septic readings look normal.")
        for changes in (
            {"quality": "unknown"},
            {"storage_recovery": "unreadable settings"},
            {"alarms": {"input_communication_failure": {}}},
        ):
            text = homeowner_message({**state, **changes})
            self.assertNotIn("Septic readings look normal", text)
            self.assertNotIn("plumber", text)
            self.assertNotIn("Please limit water use", text)
        for alarm in ("high_water", "dose_activity_missing", "pump1_failed_to_run"):
            text = homeowner_message(
                {
                    **state,
                    "quality": "unknown",
                    "alarms": {alarm: {}, "input_communication_failure": {}},
                }
            )
            self.assertIn(
                "Please stop all water use" if alarm == "high_water" else "Please limit water use",
                text,
            )
        for fault in ("input_communication_failure", "counter_snapshot_failure"):
            from core.sms_text import alarm_message

            text = alarm_message(fault, "raise")
            self.assertNotIn("plumber", text)
        from core.sms_text import alarm_message, description

        text = alarm_message("input_communication_failure", "raise")
        self.assertIn(
            "The monitor can't get current readings. Please ask a homeowner on site to arrange a monitor check.",
            text,
        )
        evidence = {"pumping_recovery_evidence": {"kind": 0, "seconds": 7200}}
        self.assertIn("2 hours", description("pumping_recovery", evidence))
        self.assertNotIn("2 hours", alarm_message("pumping_recovery", "raise", state=evidence))

    # The current local reading and a real peer reply suffice without a new panel poll.
    def test_status_refresh_and_diagnostics(self):
        self.assertEqual(self.a.receive_sms(self.phone, "STATUS"), "")
        self.assertTrue(self.a.homeowner.pending)
        self.flush()
        self.a.homeowner.poll()
        self.flush()
        self.assertFalse(self.a.homeowner.pending)
        replies = [m for m in self.delivered_bodies if m.startswith("NORMAL\n")]
        self.assertEqual(len(replies), 1)
        self.assertNotIn("Pump 1 ", replies[0])
        self.assertIn(BOTH_HEALTHY, replies[0])
        detail = self.a.request_sysinfo()
        self.assertIn("Regular Pumping", detail)
        self.assertNotIn("Tank and Controller", detail)

    # An unanswered request expires once at thirty seconds and cannot create an automatic outage warning.
    def test_timeout_and_bounded_requests(self):
        self.a.receive_sms(self.phone, "STATUS")
        self.flush(True)
        for t in range(1, 31):
            self.tick(t, disconnected=True)
        self.assertEqual(
            sum("No reply to this STATUS request." in m for m in self.delivered_bodies), 1
        )
        self.assertFalse(self.a.homeowner.pending)
        self.assertFalse(self.a.station_link.outage_notified)
        for t in range(31, 36):
            self.tick(t, disconnected=True)
        self.assertEqual(
            sum("No reply to this STATUS request." in m for m in self.delivered_bodies), 1
        )

    # Hold the single prepared timeout until a late peer sample has crossed the link.
    def late_reply(self, reading):
        for t in range(1, 31):
            self.clock.t = t
            self.a.step(sample())
        (record,) = (
            r
            for r in self.a.outbox
            if "No reply to this STATUS request." in r["message"] and "_prepare" in r
        )
        record["_due"] = 100
        self.clock.t = 31
        self.b.step(reading)
        self.a.station_link.start("status", self.a.station_link.exchange())
        self.flush()
        record["_due"] = 0
        self.flush()
        return record["status"]

    # A late real peer exchange can supersede a timeout reply before it reaches the modem.
    def test_late_peer_readings_discard_queued_uncertainty(self):
        self.a.receive_sms(self.phone, "STATUS")
        self.assertEqual(self.late_reply(sand()), "CANCELLED")
        self.assertFalse(
            any("No reply to this STATUS request." in m for m in self.delivered_bodies)
        )
        self.assertFalse(any(REASSURANCE in m for m in self.delivered_bodies))

    # Reproduce the screen report before the scheduled outage flag is raised, in both directions.
    def test_manual_status_timeout_does_not_claim_historical_link_is_working(self):
        for engine in self.engines:
            with self.subTest(role=engine.c["station_role"]):
                self.delivered.clear()
                engine.station_link.last_verified = self.clock.time() - 3600
                engine.station_link.last_verified_mono = self.clock.monotonic() - 3600
                engine.receive_sms(self.phone, "STATUS")
                self.flush(True)
                first = self.clock.t
                for t in range(first + 1, first + 31):
                    self.tick(t, disconnected=True)
                self.assertFalse(engine.station_link.failed)
                self.assertIn("working", engine.station_link.link_line())
                replies = [
                    m for m in self.delivered_bodies if "No reply to this STATUS request." in m
                ]
                self.assertEqual(len(replies), 1)
                self.assertNotIn("working", replies[0])
                self.assertIn("Last successful contact: 1 hour ago.", replies[0])
                self.assertIn(
                    "You can text STATUS directly to "
                    + engine.station_link.name
                    + " at "
                    + display_phone(engine.station_link.number)
                    + ".",
                    replies[0],
                )
                self.assertFalse(engine.station_link.outage_notified)

    # A later unreadable-panel reply updates a queued timeout without claiming link failure or healthy readings.
    def test_late_unreadable_partner_updates_queued_timeout(self):
        self.a.receive_sms(self.phone, "STATUS")
        self.flush(True)
        status = self.late_reply({"ok": False, "error": "panel not answering"})
        self.assertEqual(status, "TEST_ONLY")
        self.assertTrue(
            any(
                "Monitor replied. Current readings unavailable." in m for m in self.delivered_bodies
            )
        )
        self.assertFalse(
            any(
                "No reply to this STATUS request." in m
                or "Cellular link between the monitors is OK." in m
                for m in self.delivered_bodies
            )
        )

    # Invalid acquisition immediately changes quality but brief gaps never send a warning/recovery pair.
    def test_short_and_sustained_input_failure(self):
        self.tick(2, invalid=True)
        self.assertEqual(self.a.s["quality"], "unknown")
        self.tick(3)
        self.assertFalse(any("Monitoring" in m for m in self.delivered_bodies))
        for t in range(4, 35):
            self.tick(t, invalid=True)
        self.assertEqual(
            sum(
                m.startswith(
                    "MONITOR PROBLEM\n  The monitor can't get current readings. Please ask a homeowner on site to arrange a monitor check."
                )
                for m in self.delivered_bodies
            ),
            1,
        )
        self.tick(35)
        self.assertEqual(sum(m == RESTORED for m in self.delivered_bodies), 1)

    # Each renewed rise warns immediately within one episode and one stable recovery.
    def test_flapping_and_stable_clear(self):
        high = dict(
            lead_request=True,
            s1_request=True,
            s2_request=True,
            high_water=True,
            pump1_running=True,
            pump2_running=True,
        )
        stop = "STOP WATER USE\n  " + ALARM_TEXT["high_water"][1].splitlines()[0]
        for t in range(2, 140):
            before = len(self.delivered)
            self.tick(t, changes=high if t % 10 == 0 else {})
            new = self.delivered_bodies[before:]
            self.assertEqual(sum(m.startswith(stop) for m in new), int(t % 10 == 0))
        self.assertEqual(self.a.alarm_generation["high_water"], 1)
        self.assertFalse(any("only for essentials" in m for m in self.delivered_bodies))
        self.assertNotIn(RECOVERED, self.delivered_bodies)
        # Both motors also crossed the cycling threshold. High water covers
        # that advisory until one recovery reports the remaining service need.
        self.assertEqual(sum(m.startswith("STOP WATER USE") for m in self.delivered_bodies), 13)
        self.assertFalse(any("4 times in 10 minutes" in m for m in self.delivered_bodies))
        for t in range(140, 512):
            self.tick(t)
        self.assertFalse(any("only for essentials" in m for m in self.delivered_bodies))
        recovery = [m for m in self.delivered_bodies if "back to normal" in m]
        self.assertEqual(len(recovery), 1)
        self.assertTrue(recovery[0].startswith("SERVICE NEEDED"))
        self.assertIn("resume normal water use", recovery[0])
        self.assertIn("Pump 2 started 4 times in 10 minutes", recovery[0])
        self.tick(513, changes=high)
        self.assertEqual(self.a.alarm_generation["high_water"], 2)
        self.assertTrue(self.delivered_bodies[-1].startswith(stop))

    # Observation gaps reset stable recovery rather than crediting unobserved time.
    def test_recovery_excludes_missing_samples(self):
        self.tick(
            2, changes=dict(lead_request=True, s1_request=True, s2_request=True, high_water=True)
        )
        for t in range(3, 200):
            self.tick(t)
        self.tick(200, invalid=True)
        for t in range(201, 501):
            self.tick(t)
        self.assertNotIn(RECOVERED, self.delivered_bodies)
        for t in range(501, 564):
            self.tick(t)
        self.assertIn(RECOVERED, self.delivered_bodies)

    # Healthy reassurance requires every participating observation within five minutes and no warnings.
    def test_freshness_and_partial_monitoring(self):
        s = copy.deepcopy(self.a.snapshot())
        s["station_link"]["remote"]["received_mono"] = -301
        self.assertEqual(homeowner_message(s), UNKNOWN)
        s = copy.deepcopy(self.a.snapshot())
        s["station_link"]["remote"]["status"]["quality"] = "unknown"
        self.assertEqual(homeowner_message(s), UNKNOWN)
        self.a.s["quality"] = "unknown"
        self.b.station_link.outage_notified = True
        self.b.station_link.accept_exchange(self.a.station_link.exchange(), verified=True)
        self.flush()
        self.assertTrue(any(PARTIAL in text for text in self.delivered_bodies))

    # Receiving a delayed SMS cannot make its old source readings fresh again.
    def test_transport_delay_and_future_peer_clock(self):
        s = copy.deepcopy(self.a.snapshot())
        s["station_link"]["remote"]["status"]["generated_at"] -= 301
        self.assertEqual(homeowner_message(s), UNKNOWN)
        s = copy.deepcopy(self.a.snapshot())
        s["station_link"]["remote"]["status"]["generated_at"] += 10
        self.assertEqual(homeowner_message(s), UNKNOWN)
        s = copy.deepcopy(self.a.snapshot())
        s["station_link"]["remote"]["status"]["generated_at"] -= 300
        self.assertIn("Septic readings look normal", homeowner_message(s))

    # Weekly reports reach only opt-ins and use fresh paired observations without pump statistics.
    def test_weekly_opt_in_and_no_daily_push(self):
        # The shared clock starts on Sunday; move to Wednesday for the weekly check.
        self.clock.origin += 3 * 86400
        self.a.subscriptions.command(self.phone, "UPDATES ON")
        self.tick(1)
        self.tick(2)
        self.assertEqual(sum(BOTH_HEALTHY in m for m in self.delivered_bodies), 1)
        self.clock.origin += 86400
        self.tick(3, changes={"lead_request": True})
        self.assertEqual(sum(BOTH_HEALTHY in m for m in self.delivered_bodies), 1)

    # Counter storage issues remain diagnostic records and cannot create homeowner warning spam.
    def test_counter_errors_are_diagnostic_only(self):
        self.a.alarm("counter_snapshot_failure", True, self.clock.time())
        self.clock.t = 4000
        self.a.current_mono = 4000
        self.a.send_reminders(self.clock.time(), 4000)
        self.a.alarm("counter_snapshot_failure", False, self.clock.time())
        self.flush()
        self.assertFalse(any("totals" in m for m in self.delivered_bodies))

    # Existing urgent warnings bypass the status wait even when the peer cannot be reached.
    def test_urgent_status_never_waits(self):
        self.tick(
            2, changes=dict(lead_request=True, s1_request=True, s2_request=True, high_water=True)
        )
        self.delivered.clear()
        self.a.receive_sms(self.phone, "STATUS")
        self.flush(True)
        self.assertTrue(any("Please stop all water use" in m for m in self.delivered_bodies))
        self.assertFalse(self.a.homeowner.pending)

    # A source reboot after a completed partner handoff must not re-alert households.
    def test_partner_episode_survives_source_reboot(self):
        self.b.alarm("high_water", True, self.clock.time())
        self.flush()
        self.b.messaging_progress()
        self.assertEqual(sum("A septic tank is too full." in m for m in self.delivered_bodies), 1)
        self.clock.t = 2
        self.b = SettledEngine(self.b.c, clock=self.clock)
        self.engines[1] = self.b
        self.b.current_mono = 2
        self.b.alarm("high_water", True, self.clock.time())
        self.flush()
        self.assertEqual(sum("A septic tank is too full." in m for m in self.delivered_bodies), 1)

    # The source records the episode only after the acceptance acknowledgment returns.
    def test_partner_acceptance_commits_source_episode(self):
        self.b.alarm("high_water", True, self.clock.time())
        event = next(
            k for k, v in self.b.station_link.pending.items() if v["payload"]["kind"] == "event"
        )

        def send(number, text, stamp):
            if number == self.a.c["station_number"]:
                self.a.receive_sms(
                    self.b.c["station_number"], prepare_incoming_sms(text, {})["message"]
                )
            return "TEST_ONLY"

        while self.b.messages.send_one(send, self.b.lock):
            pass
        self.assertIn(event, self.b.station_link.pending)
        self.assertNotIn("high_water", self.b.episodes.records)
        self.assertTrue(any(r["recipient"] == self.phone for _, _, r in self.a.messages.pending))
        self.flush()
        self.b.messaging_progress()
        self.assertNotIn(event, self.b.station_link.pending)
        self.assertIn("high_water", self.b.episodes.records)

    # Resumed service warnings retain uncertainty wording across the compact handoff.
    def test_resumed_pump_reminder_preserves_wording_through_partner(self):
        self.b.alarm("pump1_long_run", True, self.clock.time())
        self.clock.t = 30
        self.b.send_reminders(self.clock.time(), 30)
        self.flush()
        self.b.messaging_progress()
        self.b = SettledEngine(self.b.c, clock=self.clock)
        self.engines[1] = self.b
        self.clock.t = 3600
        self.b.current_mono = 3600
        self.b.alarm("pump1_long_run", True, self.clock.time())
        self.b.send_reminders(self.clock.time(), 3600)
        self.delivered.clear()
        self.flush()
        self.clock.t = 3631
        self.flush()
        self.assertTrue(
            any(
                "An earlier septic warning still needs attention" in m
                for m in self.delivered_bodies
            )
        )

    # Either corrupt list can heal from its configured partner without warnings or merging.
    def test_corrupt_lists_recover_from_trusted_peer_quietly(self):
        for index in (0, 1):
            with self.subTest(role=index):
                e = self.engines[index]
                other = self.engines[1 - index]
                authoritative = other.subscriptions.cached_records()
                e.subscriptions.path.write_text("torn")
                e.subscriptions._last_good = None
                e.subscriptions.load()
                e.next_storage_check = 0
                e.station_link.last_recovery_request = float("-inf")
                self.tick(2 + index)
                self.tick(4 + index)
                self.assertIsNone(e.subscriptions.recovery_error)
                self.assertEqual(e.subscriptions.cached_records(), authoritative)
                self.assertEqual(other.subscriptions.cached_records(), authoritative)
        from core.homeowner_status import STORAGE_PROBLEM, RESTORED

        self.assertNotIn(STORAGE_PROBLEM, self.delivered_bodies)
        self.assertNotIn(RESTORED, self.delivered_bodies)

    # Recovery after an already announced incident waits for fresh evidence from both monitors.
    def test_storage_recovery_waits_for_a_new_peer_exchange(self):
        from core.homeowner_status import STORAGE_PROBLEM, RESTORED

        self.a.subscriptions.path.write_text("torn")
        self.a.subscriptions.load()
        self.a.subscriptions.recovery_pending = False
        self.a.storage_health()
        self.flush()
        self.assertIn("MONITOR PROBLEM\n  " + STORAGE_PROBLEM, self.delivered_bodies)
        self.a.subscriptions.recover()
        self.a.storage_health()
        self.flush()
        self.assertNotIn(RESTORED, self.delivered_bodies)
        self.tick(2)
        self.tick(6)
        self.tick(7)
        self.assertEqual(self.delivered_bodies.count(STORAGE_RESTORED), 1)
