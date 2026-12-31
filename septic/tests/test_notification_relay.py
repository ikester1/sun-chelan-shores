"""Actual paired queues and sampled signals: no simulated knowledge in monitor decisions."""

import copy
from core.administration import Control
from core.panel_logic import PumpSignals
from core.sms_text import USE_NORMALLY, warning_context
from tests.delivery_fixture import PairedDelivery
from tests.station_fixture import A, B, OTHER, OWNER, StationPair
from tests.observations import sample, sand


class PumpAdvisoryTests(PairedDelivery):
    def test_idle_pump_with_old_partner_readings(self) -> None:
        """Keep the local diagnosis when the last routine exchange is over five minutes old."""
        self.a.c["pumping_watch"].update(same_pump_seconds=8, same_pump_starts=3)
        self.a.station_link.ping(None)
        self.flush()
        for t in range(1, 392):
            on = t in (340, 350, 360)
            self.tick(t, dict(lead_request=on, s1_request=on, pump2_running=on))
        self.assertEqual(len(self.delivered), 1)
        self.assertIn("\nPUMP CHECK\n", self.delivered[0])
        self.assertIn("Pump 2 started repeatedly", self.delivered[0])

    def test_idle_pump_heading_with_missing_or_restricting_partner(self) -> None:
        """Only a stronger household instruction takes precedence over the advisory."""
        state = self.a.snapshot()
        state["station_link"] = {"configured": True, "active": True}
        names = ["pump1_idle"]
        self.assertTrue(
            warning_context("Check pumps.", state, names, "raise").startswith("PUMP CHECK\n")
        )
        peer = self.b.snapshot()
        peer["alarms"] = {"high_water": {}}
        state["station_link"]["remote"] = {"status": peer, "received_mono": 0}
        self.assertTrue(
            warning_context("Check pumps.", state, names, "raise").startswith("STOP WATER USE\n")
        )


class NotificationRelayTests(StationPair):
    # Establish a quiet, connected pair before each relay scenario.
    def setUp(self):
        super().setUp()
        self.a.c["system_name"] = "Lakeside"
        self.b.c["system_name"] = "Sand Filter"
        self.connect()
        for e in (self.a, self.b):
            e.outbox.clear()

    def personal(self, e, number=OWNER):
        return [
            m["message"]
            for m in e.outbox
            if m["recipient"] == number and m["status"] == "TEST_ONLY"
        ]

    # Lock the simulated lead to Pump 1 without providing the monitor a switch signal.
    def sand_pump_one(self):
        self.b.c["pumping_watch"].update(same_pump_seconds=8, same_pump_starts=3)
        for t in range(41):
            self.mono.return_value = 1000 + t
            on = t in (1, 5, 9)
            self.a.step(sample())
            self.b.step(sand(stop_supply=on, lead_request=on, s1_request=on, pump1_running=on))
            self.flush()

    # The owner needs the Sand Filter destination when the envelope comes from Lift Station.
    def test_sand_single_pump_hint_and_peer_advice(self):
        from core.sms_text import status_report

        self.sand_pump_one()
        subscriber = self.personal(self.a, OTHER)
        self.assertEqual(sum("Pump 1 started repeatedly" in text for text in subscriber), 1)
        self.assertTrue(any("\nPUMP CHECK\n" in text for text in subscriber))
        self.assertFalse(any("PUMP 2 OFF" in text or "LIMIT WATER" in text for text in subscriber))
        hint = next(text for text in self.personal(self.a) if "intentionally switched" in text)
        self.assertIn("PUMP 2 OFF to Sand Filter at (206) 555-0181.", hint)
        self.assertIn("relay should be on A", hint)
        self.assertNotIn("PUMP 1 OFF", hint)
        status = status_report(self.a.snapshot())
        self.assertIn("Sand Filter - Repeated Pump 1 starts", status)
        self.assertNotIn("LIMIT WATER", status)

    # When the relay declines, the same restricted hint comes directly from Sand Filter.
    def test_sand_single_pump_direct_fallback(self):
        self.a.receive_sms(OWNER, "TEXTS OFF")
        self.sand_pump_one()
        hint = next(text for text in self.personal(self.b) if "intentionally switched" in text)
        self.assertIn("PUMP 2 OFF to Sand Filter.", hint)
        self.assertNotIn("555-", hint)
        self.assertFalse(
            any("intentionally switched" in text for text in self.personal(self.b, OTHER))
        )

    # HELP must stay local, including replica redirects for subscription settings.
    def test_topic_help_on_replica(self):
        self.assertIn("LOG 3 5", self.b.receive_sms(OTHER, "HELP LOG"))
        self.assertNotIn("LOG CLEAR", self.b.receive_sms(OTHER, "HELP LOG"))
        self.assertIn("LOG CLEAR", self.b.receive_sms(OWNER, "HELP LOG"))
        self.assertIn("(206) 555-0180", self.b.receive_sms(OTHER, "HELP UPDATES"))
        self.assertIn("PING 3", self.b.receive_sms(OTHER, "HELP PING"))
        self.assertFalse(self.b.station_link.report_requests)

    def test_lift_sends_once_with_source_heading(self):
        self.b.sms(self.b.clock.time(), "Current warning", prepare=lambda: "Current warning")
        self.flush()
        self.assertEqual(self.personal(self.a), ["Sand Filter\nCurrent warning"])
        self.assertFalse(self.personal(self.b))
        self.a.queue_message(self.a.clock.time(), "exact wire frame", B, 20, kind="partner")
        self.a.queue_message(
            self.a.clock.time(), "SCHECK0123456789ABCDEF01234567", A, 20, kind="self_test"
        )
        self.assertEqual(
            [entry["message"] for entry in list(self.a.outbox)[-2:]],
            ["exact wire frame", "SCHECK0123456789ABCDEF01234567"],
        )

    def test_pumping_recovery_is_source_rendered_after_the_last_reported_problem(self):
        self.a.step(sample())
        self.b.step(sand())
        self.flush()
        now = self.b.clock.time()
        for name in ("pump1_unexpected_running", "pump2_long_run"):
            self.b.alarm(name, True, now)
        self.b.send_reminders(now + 30, self.b.current_mono + 30)
        self.flush()
        expected = "Sand Filter\nThe pump warning at Sand Filter has cleared. " + USE_NORMALLY
        self.b.alarm("pump1_unexpected_running", False, now)
        self.flush()
        for engine in (self.a, self.b):
            self.assertNotIn(expected, self.personal(engine))
        self.b.alarm("pump2_long_run", False, now)
        self.b.send_reminders(now + 90, self.b.current_mono + 90)
        self.flush()
        self.assertEqual(self.personal(self.a).count(expected), 1)
        self.assertNotIn(expected, self.personal(self.b))

    def test_pump_announcements_use_common_relay_and_command_reply_stays_local(self):
        from core.configuration import load, write

        path = self.b.subscriptions.path.parent / "config.json"
        config = {**load("targets/simulator/mountainside-config.json"), **self.b.c}
        config["panel"]["pump_modes"]["pump2"] = "auto"
        write(path, config)
        self.b.control = Control(self.b, path)
        self.b.receive_sms(OWNER, "PUMP 1 OFF")
        self.flush()
        self.assertTrue(
            any("Pump 1 is recorded as OFF." in t and "Sand" in t for t in self.personal(self.a))
        )
        self.assertFalse(any("Pump 1 is recorded as OFF." in t for t in self.personal(self.b)))
        self.assertFalse(
            any(
                "The red switch on the ALTERNATING RELAY should be on B (Pump 2)" in t
                for t in self.personal(self.a)
            )
        )
        self.assertTrue(
            any(
                "The red switch on the ALTERNATING RELAY should be on B (Pump 2)" in t
                for t in self.personal(self.b)
            )
        )
        before = len(self.personal(self.a))
        self.b.receive_sms(OWNER, "PUMP 1 OFF")
        self.flush()
        self.assertEqual(len(self.personal(self.a)), before)
        self.b.receive_sms(OWNER, "PUMP 1 AUTO")
        self.flush()
        self.assertTrue(any("Both switches recorded as AUTO" in t for t in self.personal(self.a)))

    def test_relay_warning_subscribers_backoff_and_source_heading(self):
        self.b.c["system_name"] = "My Uphill Monitor"
        self.b.c["panel"]["pump_modes"].update(pump1="off", pump2="auto")
        x = sand(s1_request=True)["inputs"]
        # Start in the morning: reminders are held from 10 PM to 7 AM, so the
        # real clock made this test fail when run in the evening.
        from datetime import datetime
        from zoneinfo import ZoneInfo

        zone = ZoneInfo(self.b.c.get("display_timezone", "America/Los_Angeles"))
        now = datetime(2026, 6, 1, 8, tzinfo=zone).timestamp()
        grace = self.b.c["panel"]["response_grace_seconds"]
        before = self.b.clock.monotonic()

        def check(offset, **overrides):
            pumps = PumpSignals({**x, **overrides}, None)
            self.b.check_alternating_relay(pumps, now + offset, before + offset)
            self.flush()

        def received(engine, number):
            return [
                m
                for m in self.personal(engine, number)
                if "Pump 1 should be OFF and Pump 2 on AUTO." in m
            ]

        check(0)
        check(grace - 1)
        self.assertFalse(received(self.a, OTHER))
        check(grace)
        for number in (OWNER, OTHER):
            self.assertFalse(received(self.b, number))
            (warning,) = received(self.a, number)
            self.assertTrue(
                warning.startswith("My Uphill Monitor\nPump 1 should be OFF and Pump 2 on AUTO.")
            )
            self.assertEqual(warning.count("My Uphill Monitor"), 1)
        delay = self.b.reminder_policy.interval("alternating_relay", 0)
        check(grace + delay - 1)
        self.assertEqual(len(received(self.a, OTHER)), 1)
        check(grace + delay)
        self.assertEqual(len(received(self.a, OTHER)), 2)
        check(grace + delay + 1, pump2_running=True)
        self.assertIsNone(self.b.relay_warning)
        check(grace + 2 * delay + 1, pump2_running=True)
        self.assertEqual(len(received(self.a, OTHER)), 2)

    def test_admin_audience_is_preserved_by_both_routes(self):
        self.b.sms(self.b.clock.time(), "Admin-only example", audience="administrators")
        self.flush()
        self.assertFalse(self.personal(self.b))
        self.assertTrue(any("Admin-only example" in t for t in self.personal(self.a)))
        self.assertFalse(self.personal(self.a, OTHER))
        self.a.receive_sms(OWNER, "TEXTS OFF")
        self.b.sms(self.b.clock.time(), "Restricted fallback", audience="administrators")
        self.flush()
        self.assertTrue(any("Restricted fallback" in t for t in self.personal(self.b)))
        self.assertFalse(self.personal(self.b, OTHER))

    # One monotonic deadline covers normal notices and urgent high water.
    def test_no_contact_falls_back_at_sixty_seconds(self):
        self.b.sms(self.b.clock.time(), "Source notice")
        self.b.sms(self.b.clock.time(), "High water", critical=True)
        self.flush(drop_ack=True)
        for at in (1030, 1059, 1060, 1120):
            self.mono.return_value = at
            self.b.station_link.poll()
            self.flush(drop_ack=True)
            self.assertEqual(len(self.personal(self.b)), 0 if at < 1060 else 2)
        self.assertFalse(self.b.station_link.failed)

    # Lift accepts before sending a single subscriber text. Lost ACKs can cause a duplicate.
    def test_acceptance_before_delivery_and_late_ack(self):
        for lost in (False, True):
            accepted = []
            self.b.sms(
                self.b.clock.time(),
                "Alert",
                critical=True,
                on_submitted=lambda log=accepted: log.append(True),
            )
            while self.b.messages.send_one(
                lambda n, t, s: (self.a.receive_sms(B, t), "TEST_ONLY")[1], self.b.lock
            ):
                pass
            replies = []
            self.a.messages.send_one(
                lambda n, t, s, log=replies: (log.append((n, t)), "TEST_ONLY")[1], self.a.lock
            )
            self.assertEqual(replies[0][0], B)
            if lost:
                self.mono.return_value += 60
                self.b.station_link.poll()
            self.b.receive_sms(A, replies[0][1])
            self.assertEqual(accepted, [] if lost else [True])
            self.flush()
            self.assertEqual(accepted, [True])
            self.assertEqual(len(self.personal(self.b)), int(lost))
            self.assertEqual(len(self.personal(self.a)), 1 + int(lost))

    def test_newer_family_cancels_old_queued_relay(self):
        self.b.station_link.notification("Old warning", family="water")
        # Deliver wire packets but leave Lakeside household traffic pending.
        while self.b.messages.send_one(
            lambda n, t, s: (self.a.receive_sms(B, t), "TEST_ONLY")[1] if n == A else "TEST_ONLY",
            self.b.lock,
        ):
            pass
        self.b.station_link.notification("New recovery", family="water")
        while self.b.messages.send_one(
            lambda n, t, s: (self.a.receive_sms(B, t), "TEST_ONLY")[1] if n == A else "TEST_ONLY",
            self.b.lock,
        ):
            pass
        self.flush()
        self.assertFalse(any("Old warning" in t for t in self.personal(self.a)))
        self.assertTrue(any("New recovery" in t for t in self.personal(self.a)))

    def test_sysinfo_is_fresh_local_only_and_does_not_recurse(self):
        self.a.receive_sms(OWNER, "STATUS DETAILS")
        self.flush()
        text = self.personal(self.a)[-1]
        self.assertEqual(text.count("Regular Pumping"), 2)
        self.assertNotIn("Link Between Monitors", text)
        self.assertNotIn("last verified", text)
        self.assertIn(" working.", text)
        self.assertFalse(self.a.station_link.report_requests)
        self.assertFalse(self.b.station_link.report_requests)
        self.assertNotIn("sysinfo", self.a.station_link.exchange())

    def test_sysinfo_timeout_returns_one_local_report(self):
        self.a.receive_sms(OWNER, "STATUS DETAILS")
        self.flush(drop_ack=True)
        self.mono.return_value = 1029
        self.a.station_link.poll()
        self.flush(drop_ack=True)
        self.assertFalse(any("Regular Pumping" in t for t in self.personal(self.a)))
        self.mono.return_value = 1030
        self.a.station_link.poll()
        self.flush(drop_ack=True)
        texts = [t for t in self.personal(self.a) if "Regular Pumping" in t]
        self.assertEqual(len(texts), 1)
        self.assertEqual(texts[0].count("Regular Pumping"), 1)
        self.assertIn("No reply from", texts[0])
        self.assertNotIn(" working", texts[0])
        self.assertIn(self.a.station_link.name, texts[0])
        self.assertFalse(self.a.station_link.report_requests)

    def test_response_concern_survives_pauses_and_healthy_partner_turn(self):
        for e, record in ((self.a, sample), (self.b, sand)):
            with self.subTest(role=e.c["station_role"]):

                def step(t, e=e, record=record, **kw):
                    values = {"lead_request": True, "s1_request": True, **kw}
                    if e is self.b:
                        values["stop_supply"] = True
                    e.step(record(**values), now=1000 + t, mono=1000 + t)

                for t in range(8):
                    step(t)
                self.assertIn("pump_response_mismatch", e.s["alarms"])
                for t in range(8, 12):
                    step(t, s1_request=False)
                self.assertIn("pump_response_mismatch", e.s["alarms"])
                for t in range(12, 15):
                    step(t, pump1_running=True)
                step(15, pump1_running=True, lead_request=False)
                self.assertIn("pump_response_mismatch", e.s["alarms"])
                for t in range(16, 18):
                    step(t, pump2_running=True)
                step(18, pump2_running=True, lead_request=False)
                self.assertNotIn("pump_response_mismatch", e.s["alarms"])

    def test_unknown_history_and_timer_edge_cannot_prove_water_recovery(self):
        from core.pumping_watch import PumpConcern

        c = copy.deepcopy(self.b.c)
        watch = PumpConcern()
        watch.require_available(c)
        x = sand(lead_request=True, stop_supply=True, s1_request=True, pump1_running=True)["inputs"]
        watch.observe(PumpSignals(x, x), False, c)
        paused = {**x, "s1_request": False, "pump1_running": False}
        self.assertFalse(watch.observe(PumpSignals(paused, x), False, c))
        self.assertEqual(watch.water, 0)
        watch.interrupt()
        self.assertEqual(watch.responses, 0)

    def test_deferred_source_notice_is_not_discarded(self):
        body = {"value": False}
        self.b.station_link.notification("Waiting", family="water", prepare=lambda: body["value"])
        self.flush()
        self.assertTrue(
            any(p["payload"]["kind"] == "event" for p in self.b.station_link.pending.values())
        )
        body["value"] = "Current recovery"
        self.mono.return_value += 1
        self.b.station_link.poll()
        self.flush()
        self.assertTrue(any("Current recovery" in t for t in self.personal(self.a)))
        self.assertFalse(any("Waiting" in t for t in self.personal(self.a)))

    def test_float_releases_contactor_in_same_sample(self):
        from core.pumping_watch import PumpConcern

        c = copy.deepcopy(self.a.c)
        watch = PumpConcern()
        watch.required = 1
        x = sample(lead_request=True, s1_request=True, pump1_running=True)["inputs"]
        watch.observe(PumpSignals(x, None), False, c)
        low = sample()["inputs"]
        self.assertTrue(watch.observe(PumpSignals(low, x), False, c))
        self.assertEqual(watch.water, 1)

    def test_shared_unexpected_message_interval_in_fresh_report(self):
        self.a.daily_status.state["baseline"] = {"at": 1000, "number": B, "unexpected": [0, 5]}
        self.b.unexpected_messages = 50
        self.b.daily_status.state["baseline"] = {"at": 2000, "number": A, "unexpected": [40, 0]}
        self.a.receive_sms(OWNER, "STATUS DETAILS")
        self.flush()
        self.assertIn("Unexpected text messages: 45", self.personal(self.a)[-1])

    def test_sysinfo_roundtrip_verifies_link_but_does_not_replace_readings(self):
        link = self.a.station_link
        old = link.remote
        link.failed = True
        link.last_error = "Previous exchange failed"
        self.a.receive_sms(OWNER, "STATUS DETAILS")
        self.flush()
        self.assertFalse(link.failed)
        self.assertIsNone(link.last_error)
        self.assertIs(link.remote, old)
        self.assertIn("working", self.personal(self.a)[-1])

    def test_notification_ack_verifies_link_without_replacing_readings(self):
        link = self.b.station_link
        old = link.remote
        link.failed = True
        self.b.sms(self.b.clock.time(), "Current notification")
        self.flush()
        self.assertFalse(link.failed)
        self.assertIs(link.remote, old)

    def test_unrelated_announcements_never_supersede_one_another(self):
        self.b.sms(self.b.clock.time(), "First independent notice")
        self.b.sms(self.b.clock.time(), "Second independent notice")
        self.flush()
        self.assertFalse(self.personal(self.b))
        self.assertEqual(
            self.personal(self.a),
            ["Sand Filter\nFirst independent notice", "Sand Filter\nSecond independent notice"],
        )

    def test_held_long_run_notice_does_not_claim_a_current_run(self):
        from core.sms_text import alarm_message

        state = {"quality": "good", "pumps": {"pump1": {"running": False}}}
        for phase in ("raise", "reminder"):
            text = alarm_message("pump1_long_run", phase, state=state)
            self.assertNotIn("running longer", text)
            self.assertIn("plumber", text)

    def test_subscriber_warning_refreshes_peer_facts_without_losing_phone_revision(self):
        from core.homeowner_status import homeowner_advice

        revision = self.a.station_link.remote_revision
        self.b.step(
            sand(
                high_water=True,
                stop_supply=True,
                lead_request=True,
                lag_output=True,
                s1_request=True,
                s2_request=True,
                pump1_running=True,
            )
        )
        self.flush()
        remote = self.a.station_link.remote["status"]
        self.assertIn("high_water", remote["alarms"])
        self.assertTrue(remote["high_water_condition"]["active"])
        self.assertEqual(homeowner_advice(self.a.snapshot()), "stop")
        self.assertEqual(self.a.station_link.remote_revision, revision)

    def test_status_timeout_names_missing_peer_even_while_cached_readings_are_recent(self):
        self.assertEqual(self.a.station_link.remote["status"]["quality"], "good")
        self.a.receive_sms(OWNER, "STATUS")
        self.flush(drop_ack=True)
        self.mono.return_value = 1030
        self.a.step(sample())
        self.flush(drop_ack=True)
        texts = [t for t in self.personal(self.a) if "No reply to this STATUS request." in t]
        self.assertEqual(len(texts), 1)
        self.assertTrue(texts[0].startswith("Septic System\n"))
        self.assertIn("Sand Filter - No reply to this STATUS request.", texts[0])
        self.assertNotIn("The monitor can't check conditions", texts[0])
        self.assertNotIn("Cellular link between the monitors is OK.", texts[0])

    # The receiving station retains command service and reports its switch to the partner.
    def test_station_text_setting_persists_and_does_not_disable_partner(self):
        from core.monitoring_engine import Engine

        self.assertIn("permission", self.b.receive_sms(OTHER, "TEXTS OFF"))
        self.assertFalse(self.b.texts_off)
        self.assertIn("OFF", self.b.receive_sms(OWNER, "texts off"))
        self.assertTrue(Engine(self.b.c).texts_off)
        self.assertEqual(self.b.receive_sms(OTHER, "nonsense"), "")
        self.assertIn("LOG", self.b.receive_sms(OTHER, "help"))
        self.assertFalse(self.b.sms(self.b.clock.time(), "Quiet", critical=True))
        self.assertFalse(self.b.broadcast("Weekly", routine_status=True))
        self.mono.return_value += 6
        self.b.step(sand(high_water=True))
        self.a.step(sample())
        self.b.station_link.poll()
        self.flush()
        self.assertIn("high_water", self.b.s["alarms"])
        self.assertFalse(self.personal(self.a))
        self.assertIn("Sand Filter - Automatic texts are OFF.", self.a.current_status())
        self.assertIn("Automatic texts are OFF.", self.b.current_status())
        self.assertIn("ON", self.b.receive_sms(OWNER, "TEXTS ON"))
        self.assertFalse(Engine(self.b.c).texts_off)
        self.mono.return_value += 6
        self.b.step(sand(high_water=True))
        self.flush()
        self.assertEqual(sum("Please stop all water use" in t for t in self.personal(self.a)), 1)
        self.assertFalse(any("Quiet" in t or "Weekly" in t for t in self.personal(self.a)))

    # Block preparation outside the engine lock and switch off/on before queue commitment.
    def test_off_invalidates_in_progress_and_pending_but_keeps_command_replies(self):
        from threading import Event, Thread

        ready, release = Event(), Event()
        sent = []

        # Keep the sender in its preparation window until both commands complete.
        def prepare():
            ready.set()
            release.wait(5)
            return "Obsolete"

        self.a.broadcast("Obsolete", critical=True, prepare=prepare)
        self.a.receive_sms(OTHER, "typo")
        worker = Thread(
            target=self.a.messages.send_one, args=(lambda n, t, s: sent.append(t), self.a.lock)
        )
        worker.start()
        try:
            self.assertTrue(ready.wait(3))
            self.a.receive_sms(OWNER, "TEXTS OFF")
            self.a.receive_sms(OWNER, "TEXTS ON")
        finally:
            release.set()
            worker.join(5)
        self.assertFalse(worker.is_alive())
        self.assertFalse(sent)
        self.flush()
        self.assertFalse(self.personal(self.a, OTHER))
        self.assertEqual(sum("Automatic texts are" in t for t in self.personal(self.a)), 2)

    # Reject the change when the storage transaction fails, leaving delivery available.
    def test_texts_write_failure(self):
        from unittest.mock import patch

        with patch("core.durable_records.write_pair", side_effect=OSError):
            self.assertIn("Could not save", self.a.receive_sms(OWNER, "TEXTS OFF"))
        self.assertFalse(self.a.texts_off)
        self.assertTrue(self.a.broadcast("Still active"))

    # A failed frame submission triggers direct delivery on the next progress tick.
    def test_failed_request_and_queue_refusal_fall_back(self):
        from core.sms_queues import Outgoing

        self.b.sms(self.b.clock.time(), "First alert")
        self.b.messages.send_one(lambda *_: "FAILED", self.b.lock)
        self.b.station_link.poll()
        self.flush()
        self.assertEqual(self.personal(self.b), ["Sand Filter\nFirst alert"])
        self.a.messages = Outgoing(2, 1, clock=self.a.clock)
        self.b.sms(self.b.clock.time(), "Next alert")
        self.flush()
        self.assertIn("Sand Filter\nNext alert", self.personal(self.b))
        self.assertFalse(self.personal(self.a))

    # Suppression before acknowledgment invalidates the handoff and its fallback.
    def test_off_cancels_pending_handoff(self):
        self.b.sms(self.b.clock.time(), "Obsolete")
        self.b.receive_sms(OWNER, "TEXTS OFF")
        self.b.receive_sms(OWNER, "TEXTS ON")
        self.mono.return_value += 61
        self.b.station_link.poll()
        self.flush()
        for e in (self.a, self.b):
            self.assertFalse(any("Obsolete" in t for t in self.personal(e)))

    # A changing claim can replace the wire text but cannot extend the original deadline.
    def test_refresh_keeps_original_handoff_deadline(self):
        body = ["First"]
        self.b.sms(self.b.clock.time(), body[0], prepare=lambda: body[0], notice_key=("state",))
        self.flush(drop_ack=True)
        body[0] = "Latest"
        self.mono.return_value += 59
        self.b.station_link.poll()
        self.flush(drop_ack=True)
        self.assertFalse(self.personal(self.b))
        self.mono.return_value += 1
        self.b.station_link.poll()
        self.flush(drop_ack=True)
        self.assertEqual(self.personal(self.b), ["Sand Filter\nLatest"])

    # A later notice in the same family retires the earlier deadline.
    def test_superseded_notice_does_not_fall_back(self):
        self.b.sms(self.b.clock.time(), "Obsolete", notice_key=("water",))
        self.mono.return_value += 30
        self.b.sms(self.b.clock.time(), "Replacement", notice_key=("water",))
        self.flush(drop_ack=True)
        for seconds in (30, 30):
            self.mono.return_value += seconds
            self.b.station_link.poll()
            self.flush(drop_ack=True)
        self.assertEqual(self.personal(self.b), ["Sand Filter\nReplacement"])
