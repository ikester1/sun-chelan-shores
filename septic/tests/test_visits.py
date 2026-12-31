"""Date, suspension, delivery and repair through the real paired SMS queues."""

from datetime import datetime
from unittest.mock import patch

from core.monitoring_engine import Engine
from core.sms_text import status_report
from core.visits import ZONE, appointment, boundaries, validate_visit
from tests.station_fixture import OTHER, OWNER, StationPair


class VisitTests(StationPair):
    # Give each monitor private flash and the same controllable Pacific calendar.
    def setUp(self):
        self.before, self.start, self.morning, self.end = boundaries("2027-11-03")
        clock = patch("time.time", return_value=self.before - 120)
        self.wall = clock.start()
        self.addCleanup(clock.stop)
        super().setUp()
        self.connect()
        self.a.subscriptions.command(OTHER, "UPDATES OFF")
        self.a.outbox.clear()
        self.b.outbox.clear()

    # The communications worker owns durable replication and runs independently from sampling.
    def advance(self, now):
        self.mono.return_value += 1
        self.wall.return_value = now
        for _ in range(5):
            for e in self.engines:
                e.messaging_progress()
            self.flush()

    # Select one household's successfully submitted texts, ignoring wire fragments.
    def texts(self, number=OTHER):
        return [
            r["message"]
            for e in self.engines
            for r in e.outbox
            if r["recipient"] == number and r["status"] == "TEST_ONLY"
        ]

    # Edits require local permission. A subscriber can always inquire privately.
    def test_permissions(self):
        self.assertIn("administrator", self.a.receive_sms(OTHER, "PLUMBER Nov 3").lower())
        self.assertFalse(self.a.visits.times)
        self.assertIn("No plumber", self.a.receive_sms(OTHER, "PLUMBER"))
        self.assertIn("date", self.a.receive_sms(OWNER, "PLUMBER Feb 30"))
        self.assertIn("subscriber", self.a.receive_sms("2065550198", "PLUMBER").lower())

    # A Sand Filter request is acknowledged by the Lift Station, including with weekly texts off.
    def test_schedule_both(self):
        self.b.receive_sms(OWNER, "plumber november 3")
        self.advance(self.before - 60)
        self.assertTrue(all(e.visits.confirmed() and e.visits.times for e in self.engines))
        self.assertIn("Confirmed by both monitors.", self.texts(OWNER)[-1])
        self.assertFalse(self.texts())
        self.advance(self.before)
        self.assertEqual(len(self.texts()), 1)
        self.assertIn("5 AM to 8 PM", self.texts()[0])
        self.advance(self.start)
        self.read_panel(self.a, high_water=True)
        self.read_panel(self.b, high_water=True)
        self.advance(self.morning - 1)
        self.assertEqual(len(self.texts()), 1)
        self.advance(self.morning)
        self.assertEqual(len(self.texts()), 2)
        self.assertIn("today", self.texts()[1])
        self.assertTrue(all(not e.s["alarms"] for e in self.engines))
        self.a.receive_sms(OTHER, "STATUS")
        self.read_panel(self.a)
        self.advance(self.morning + 1)
        self.assertIn("PLUMBER VISIT", self.texts()[-1])
        self.assertIn("both stations", self.texts()[-1])
        self.a.receive_sms(OWNER, "PLUMBER CANCEL")
        self.advance(self.morning + 2)
        self.assertFalse(any(e.visits.times for e in self.engines))
        self.assertIn("early", self.texts()[-1])
        self.assertIn("does not cancel the plumber's appointment", self.texts()[-1])
        self.read_panel(self.a, high_water=True)
        self.assertIn("high_water", self.a.s["alarms"])

    # Only administrators receive cancellation instructions. Do not repeat a changed visit at announcement time.
    def test_move_active_visit(self):
        self.a.receive_sms(OWNER, "PLUMBER Nov 3")
        self.advance(self.before)
        self.advance(self.start)
        self.a.receive_sms(OWNER, "PLUMBER Nov 4")
        self.advance(self.start + 2)
        self.assertEqual(len(self.texts()), 2)
        self.assertIn("November 4", self.texts()[-1])
        self.assertIn("resuming at Lift Station", self.texts()[-1])
        self.assertIn("Sand Filter has not confirmed", self.texts()[-1])
        self.assertNotIn("PLUMBER CANCEL", self.texts()[-1])
        self.assertTrue(
            all(e.visits.confirmed() and not e.visits.active(self.start + 3) for e in self.engines)
        )

    # Resolve the shorthand once and replicate a fixed calendar date across midnight.
    def test_relative_day_is_shared_as_a_date(self):
        self.b.receive_sms(OWNER, "plumber tomorrow")
        self.advance(self.before)
        self.assertTrue(all(e.visits.visit[1] == "2027-11-03" for e in self.engines))
        self.advance(self.start)
        self.assertTrue(all(e.visits.active(self.start) for e in self.engines))
        self.a.receive_sms(OWNER, "PLUMBER TODAY")
        self.assertEqual(self.a.visits.visit, self.b.visits.visit)
        self.assertIn("administrator", self.b.receive_sms(OTHER, "PLUMBER TOMORROW").lower())

    # Validate both midnight rollover and the evening before a daylight saving change.
    def test_calendar(self):
        local = datetime(2027, 12, 31, 23, tzinfo=ZONE)
        self.assertEqual(appointment("ToMoRrOw", local), "2028-01-01")
        self.assertEqual(appointment("TODAY", local.replace(hour=19)), "2027-12-31")
        self.assertEqual(appointment("Jan 1", local), "2028-01-01")
        self.assertEqual(appointment("FEBRUARY 29", local), "2028-02-29")
        for bad in [
            "today",
            "tomorrow?",
            "tomorrow morning",
            "Tuesday",
            "Nov -1",
            "Nov 0",
            "13 5",
            "Feb 30",
            "Jan 1 extra",
        ]:
            with self.assertRaises(ValueError):
                appointment(bad, local)
        for start in ["2027-03-14", "2027-11-07"]:
            self.assertEqual(
                [datetime.fromtimestamp(t, ZONE).hour for t in boundaries(start)], [18, 5, 9, 20]
            )
        with self.assertRaises(ValueError):
            appointment("Nov 3", datetime.fromtimestamp(self.end, ZONE))
        for bad in [
            [True, ""],
            [0, "2027-11-03"],
            [1, "2027-02-29"],
            [2, False],
            {},
            [1, "", 2],
            [1, "0001-01-01"],
        ]:
            with self.assertRaises(ValueError):
                validate_visit(bad)

    # Missing acknowledgments cannot be interpreted as success, and stale traffic cannot undo a cancellation.
    def test_repair_and_stale_exchange(self):
        self.a.receive_sms(OWNER, "PLUMBER Nov 3")
        self.a.messaging_progress()
        self.flush(drop_ack=True)
        self.mono.return_value += 12
        self.a.messaging_progress()
        self.flush(drop_ack=True)
        self.assertIn("Awaiting", self.texts(OWNER)[-1])
        self.assertFalse(self.b.visits.times)
        self.a.station_link.start("status", self.a.station_link.exchange())
        self.advance(self.before - 40)
        self.assertIn("confirmed", self.texts(OWNER)[-1])
        delayed = self.b.visits.visit
        self.a.receive_sms(OWNER, "PLUMBER CANCEL")
        self.advance(self.before - 30)
        self.a.visits.receive(delayed)
        self.advance(self.before - 10)
        self.assertFalse(any(e.visits.times for e in self.engines))
        self.assertFalse(self.texts())
        self.assertFalse(Engine(self.a.c).visits.times)

    # Reconstruction after loss of power must not resend the evening notice.
    def test_restart_and_expiry(self):
        self.a.receive_sms(OWNER, "PLUMBER Nov 3")
        self.advance(self.before - 1)
        self.advance(self.before)
        self.wall.return_value = self.start
        restart = Engine(self.a.c)
        restart.visits.poll()
        self.assertEqual(restart.visits.stage, 1)
        self.assertFalse(any(r["kind"] == "plumber" for r in restart.outbox))
        self.read_panel(restart, high_water=True, pump1_running=True)
        self.assertFalse(restart.s["alarms"])
        self.assertEqual(restart.s["pumps"]["pump1"]["starts"], 0)
        restart.checkpoint_counters(shutdown=True)
        self.wall.return_value = self.end
        self.read_panel(restart, high_water=True)
        self.assertNotIn("high_water", restart.s["alarms"])
        self.read_panel(restart, high_water=True)
        self.assertIn("high_water", restart.s["alarms"])
        restart.visits.poll()
        self.assertFalse(Engine(self.a.c).visits.times)

    # A real alarm remains restricted throughout a visit and needs five fresh minutes to clear.
    def test_existing_restrictions(self):
        self.read_panel(self.a, high_water=True)
        self.a.receive_sms(OWNER, "PLUMBER Nov 3")
        self.advance(self.start)
        self.read_panel(self.a)
        self.assertIn("STOP WATER USE", status_report(self.a.snapshot()))
        self.wall.return_value = self.end
        before = self.a.message_id
        self.read_panel(self.a, high_water=True)
        self.assertTrue(any(r["id"] > before and r["kind"] == "operational" for r in self.a.outbox))
        for _ in range(300):
            self.mono.return_value += 1
            self.read_panel(self.a)
        self.assertIn("high_water", self.a.s["alarms"])
        self.mono.return_value += 1
        self.read_panel(self.a)
        self.assertNotIn("high_water", self.a.s["alarms"])

    # Standalone visits have no peer prerequisite or duplicate short-notice bulletin.
    def test_same_day(self):
        self.a.pairing.commit({"service": "absent"})
        self.wall.return_value = self.morning + 300
        self.assertIn("November 3", self.a.receive_sms(OWNER, "PLUMBER NOV 3"))
        self.advance(self.morning + 310)
        self.assertEqual(len(self.texts()), 1)
        self.assertTrue(self.a.visits.view()["active"])
        self.advance(self.end)
        self.assertEqual(len(self.texts()), 1)
        self.mono.return_value += 1
        self.read_panel(self.a)
        self.assertNotIn("high_water", self.a.s["alarms"])

    # An appointment made during the visit must pause immediately and skip missed reminders.
    def test_late_booking(self):
        self.advance(self.morning + 60)
        self.b.receive_sms(OWNER, "PLUMBER Nov 3")
        self.advance(self.morning + 61)
        self.assertEqual(len(self.texts()), 1)
        self.assertIn("today", self.texts()[0])
        self.assertTrue(all(e.visits.active(self.end - 1) for e in self.engines))
        self.advance(self.end)
        self.assertEqual(len(self.texts()), 1)
        self.assertTrue(all(not e.visits.active(self.end) for e in self.engines))

    # An intentional pause must not hide an earlier restriction or claim a fresh measurement.
    def test_standalone_paused_status(self):
        self.a.pairing.commit({"service": "absent"})
        self.read_panel(self.a, high_water=True)
        self.a.receive_sms(OWNER, "PLUMBER Nov 3")
        self.advance(self.start)
        self.read_panel(self.a)
        self.a.receive_sms(OTHER, "STATUS")
        self.read_panel(self.a)
        self.advance(self.start + 1)
        text = self.texts()[-1]
        self.assertIn("STOP WATER USE", text)
        self.assertIn("Earlier warning not cleared", text)
        self.assertNotIn("is too full", text)
        self.assertIn("paused", text)
        self.assertTrue(self.a.homeowner.web_status()["attention"])

    # A warning at the other station and the outcome of the request both survive a partial pause.
    def test_partial_pause(self):
        local = self.a.snapshot()
        local.update(monitor_mode="PLUMBER", quality="inspection")
        self.read_panel(self.b, stop_supply=True, lead_request=True, lag_output=True)
        peer = self.b.snapshot()
        peer.update(alarms={"lag_check": {}}, input_age_seconds=0, quality="good")
        local["station_link"].update(
            remote={"status": peer, "received_mono": local["operational_monotonic"]},
            last_verified_at=local["generated_at"] - 60,
        )
        text = status_report(local, peer_replied=True)
        self.assertTrue(text.startswith("LIMIT WATER USE"))
        self.assertIn("needs checking now", text)
        self.assertIn("Sand Filter", text)
        self.assertIn("paused", text)
        peer["inputs"]["lag_output"] = False
        text = status_report(local, peer_replied=True)
        self.assertIn("The monitor at Sand Filter will text you", text)
        self.assertNotIn("is still high", text)
        peer["inputs"]["lag_output"] = True
        text = status_report(local, peer_replied=False)
        self.assertIn("LIMIT WATER USE", text)
        self.assertNotIn("is still high", text)
        for phrase in (
            "No reply",
            "Last successful contact",
            "text STATUS directly",
            "Earlier warning",
        ):
            self.assertIn(phrase, text)
        peer.update(alarms={"pump1_long_run": {}})
        self.assertIn("plumber", status_report(local, peer_replied=True).splitlines()[1])
        peer.update(monitor_mode="PLUMBER", quality="inspection", alarms={"high_water": {}})
        local["visit_confirmed"] = True
        text = status_report(local, peer_replied=True)
        self.assertIn("STOP WATER USE", text)
        self.assertIn("both stations", text)
        self.assertNotIn("is too full", text)

    # An early booking still has a future 9 AM announcement.
    def test_before_morning(self):
        self.a.pairing.commit({"service": "absent"})
        self.advance(self.start + 3600)
        receipt = self.a.receive_sms(OWNER, "PLUMBER Nov 3")
        self.assertIn("paused until 8 PM", receipt)
        self.advance(self.morning - 1)
        self.assertEqual(len(self.texts()), 1)
        self.assertIn("today", self.texts()[0])
        self.advance(self.morning)
        self.advance(self.morning + 1)
        self.assertEqual(len(self.texts()), 2)
