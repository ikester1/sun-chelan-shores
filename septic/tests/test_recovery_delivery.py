"""Automatic recovery claims are verified at every actual household submission."""

from functools import partial
import unittest
from targets.simulator.adapter import prepare_incoming_sms

from core.homeowner_status import FRESH_SECONDS, PARTIAL, RECOVERED, RESTORED
from core.sms_text import POWER_LOSS
from tools.recovery_message_counts import run
from tests.delivery_fixture import DeliveryRace, PairedDelivery, StandaloneDelivery
from tests.observations import sample, sand


class RecoveryDeliveryTests(unittest.TestCase):
    # Count actual submissions after the initial recovery is overtaken or delayed.
    def test_recovery_submissions(self):
        for scenario, count in (
            ("valid_supply", 1),
            ("high_water", 1),
            ("returned", 1),
            ("returned_then_ended", 1),
            ("retry", 1),
            ("unknown", 0),
            ("unknown_supply", 0),
        ):
            with self.subTest(scenario=scenario):
                self.assertEqual(run(scenario)["per_person"], count)


class LocalMonitoringRecoveryTests(DeliveryRace, StandaloneDelivery):
    def test_station_power_restoration(self):
        """Only an observed power failure followed by healthy readings permits reassurance."""
        self.tick(0, self.normal)
        self.reboot()
        self.tick(180, self.normal)
        self.assertEqual(self.personal(), [])
        for t in range(181, 212):
            self.tick(t, dict(self.normal, control_power_ok=False, auto_supply=False))
        self.assertIn("Lift Station has lost power.", self.personal()[-1])
        self.e.episodes.flush()
        self.reboot()
        self.tick(360, self.normal)
        self.tick(420, self.normal)
        self.assertEqual(len(self.personal()), 2)
        self.assertEqual(
            self.personal()[-1],
            "Power is back on at Lift Station. The septic system appears to be operating normally. "
            "You can resume normal water use.",
        )

    def test_restored_power_during_high_water(self):
        """The power update must leave the household stop instruction in effect."""
        self.tick(0)
        for t in range(1, 32):
            self.tick(t, dict(self.normal, control_power_ok=False, auto_supply=False))
        self.tick(32)
        self.tick(92)
        text = self.personal()[-1]
        self.assertTrue(text.startswith("STOP WATER USE"))
        self.assertIn("Power is back on at Lift Station.", text)
        self.assertNotIn("normal", text)

    def test_power_restored_without_automatic_permission(self):
        """An interruption, even before the supply grace expires, rules out normal use."""
        for t in range(31):
            self.tick(t, dict(self.normal, control_power_ok=False, auto_supply=False))
        self.tick(31, dict(self.normal, auto_supply=False))
        self.tick(91, dict(self.normal, auto_supply=False))
        text = self.personal()[-1]
        self.assertIn("Power is back on at Lift Station.", text)
        self.assertTrue(text.startswith("Please keep limiting water use."))
        self.assertIn("The pumps still can't start automatically.", text)
        self.assertNotIn("normal", text)

    def test_new_demand_invalidates_power_reassurance(self):
        """A new Lag reading invalidates normal advice before its own ten-minute warning."""
        for t in range(31):
            self.tick(t, dict(self.normal, control_power_ok=False, auto_supply=False))
        self.tick(31, self.normal)
        self.clock.t = 91
        self.e.step(sample())
        record = next(r for _, _, r in self.e.messages.pending if "resume normal" in r["message"])

        def lag():
            """Change the source after preparation but before the transport commitment."""
            self.clock.t = 92
            self.e.step(sample(lead_request=True, s2_request=True, pump2_running=True))

        self.assertFalse(self.between_validation_and_commit(self.e, record, lag))
        self.flush()
        self.assertFalse(any("resume normal" in text for _, text in self.log))
        self.assertEqual(self.e.messages.preparation_failures, 0)

    # Monitoring recovery is useful while a septic warning remains active.
    def test_monitoring_is_distinct(self):
        engine = self.e
        engine.step(sample(high_water=True))
        engine.alarm("input_communication_failure", True, self.clock.time())
        self.flush()
        self.log.clear()
        self.clock.t += 1
        engine.step(sample(high_water=True))
        self.flush()
        self.assertIn("high_water", engine.snapshot()["alarms"])
        self.assertEqual(self.personal(), [RESTORED])

    # A recurring input fault can clear in the same wall-clock tick but has its own recovery.
    def test_same_tick_recurrence_cannot_submit_original_recovery(self):
        engine = self.e
        engine.step(sample())
        engine.alarm("input_communication_failure", True, self.clock.time())
        self.flush()
        self.log.clear()
        engine.alarm("input_communication_failure", False, self.clock.time())
        record = min(item for item in engine.messages.pending if RESTORED in item[2]["message"])[2]

        # Replace the original episode between validation and submission.
        def recur():
            with engine.lock:
                engine.alarm("input_communication_failure", True, self.clock.time())
                engine.alarm("input_communication_failure", False, self.clock.time())

        self.assertEqual(self.between_validation_and_commit(engine, record, recur), [])
        self.flush()
        self.assertEqual(self.personal().count(RESTORED), 1)


class PowerRelayTests(PairedDelivery):
    def test_sand_filter_power_returns(self):
        """Lift relays the named restoration only when both stations still look normal."""
        for t in range(31):
            self.clock.t = t
            self.b.step(sand(control_power_ok=False, auto_supply=False))
        self.flush()
        self.assertIn("Sand Filter has lost power.", self.delivered[-1])
        self.clock.t = 31
        self.b.step(sand())
        self.clock.t = 91
        self.a.step(sample())
        self.b.step(sand())
        self.flush()
        self.assertEqual(len(self.delivered), 2)
        self.assertIn("Power is back on at Sand Filter.", self.delivered[-1])
        self.assertIn("appears to be operating normally", self.delivered[-1])

    def test_sand_filter_restoration_overtaken_by_local_problem(self):
        """A new Lift emergency wins over Sand Filter's previously normal assessment."""
        for t in range(31):
            self.clock.t = t
            self.b.step(sand(control_power_ok=False, auto_supply=False))
        self.flush()
        self.clock.t = 31
        self.b.step(sand())
        self.clock.t = 91
        self.a.step(sample())
        self.b.step(sand())
        self.a.step(sample(high_water=True, lead_request=True, s2_request=True, pump1_running=True))
        self.flush()
        self.assertTrue(any("STOP WATER USE" in text for text in self.delivered))
        self.assertFalse(any("resume normal" in text for text in self.delivered))


class HighWaterRecoveryDeliveryTests(DeliveryRace):
    # Queue a real high-water recovery after continuous powered readings, without submitting it.
    def queued_recovery(self, relay=False):
        fixture = PairedDelivery() if relay else StandaloneDelivery()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        engine = fixture.b if relay else fixture.e
        reading = sand if relay else sample
        now = fixture.clock.t + 1
        fixture.clock.t = now
        engine.step(reading(high_water=True))
        fixture.flush()
        for stamp in range(now + 1, now + 361):
            fixture.clock.t = stamp
            engine.step(reading())
        if relay:
            fixture.a.step(sample())
            self.assertIsNotNone(
                engine.station_link.start("status", engine.station_link.exchange())
            )
        fixture.flush()
        if relay:
            fixture.delivered.clear()
        else:
            fixture.log.clear()
        fixture.clock.t += 1
        engine.step(reading())
        if relay:
            (identifier,) = (
                key
                for key, item in engine.station_link.pending.items()
                if item["payload"]["kind"] == "event" and RECOVERED in item["payload"]["text"]
            )
            record = min(
                item
                for item in engine.messages.pending
                if item[2].get("_partner_transfer") == identifier
            )[2]
        else:
            record = min(
                item for item in engine.messages.pending if RECOVERED in item[2]["message"]
            )[2]
        return fixture, engine, reading, record

    # Transport the event separately so the final sender can fall behind the observations.
    def handoff(self, delay=0):
        fixture, source, _, _ = self.queued_recovery(True)
        frames = []
        while source.messages.send_one(
            lambda n, x, t: frames.append(x) or "TEST_ONLY", source.lock
        ):
            pass
        fixture.clock.t += delay
        lift = fixture.a
        lift.step(sample())
        for frame in frames:
            lift.receive_sms(source.c["station_number"], prepare_incoming_sms(frame, {})["message"])
        self.assertTrue(any(RECOVERED in r["message"] for _, _, r in lift.messages.pending))
        return fixture

    # Aging in transit matters even if the household queue is empty on arrival.
    def test_final_sender_checks_age(self):
        for delay in (300, 301):
            f = self.handoff(delay)
            f.flush()
            self.assertEqual(any(RECOVERED in x for x in f.delivered), delay == 300)

    # A carrier retry at Lift must never reverse a fresh local stop warning.
    def test_relay_retry_during_high_water(self):
        f = self.handoff()
        lift = f.a

        f.flush(failed_sender=lift)
        self.assertTrue(any(r["status"] == "RETRY_PENDING" for _, _, r in lift.messages.pending))
        for delta in (1, 29):
            f.clock.t += delta
            lift.step(
                sample(
                    lead_request=True,
                    s1_request=True,
                    s2_request=True,
                    high_water=True,
                    pump1_running=True,
                    pump2_running=True,
                    panel_alarm=True,
                )
            )
            f.flush()
        self.assertTrue(any("STOP WATER USE" in x for x in f.delivered))
        self.assertFalse(any(RECOVERED in x for x in f.delivered))

    # An intervening incident invalidates a permission even after a healthy sample.
    def test_relay_new_episode(self):
        for station in ("a", "b"):
            f = self.handoff()
            e = getattr(f, station)
            e.alarm("control_power_failure", True, f.clock.time())
            e.alarm("control_power_failure", False, f.clock.time())
            if station == "b":
                f.a.station_link.accept_exchange(e.station_link.exchange(), verified=True)
            f.flush()
            self.assertFalse(any(RECOVERED in x for x in f.delivered))

    def test_new_sand_stop_after_handoff(self) -> None:
        """An updated Sand Filter reading can invalidate a claim without a new alarm."""
        f = self.handoff()
        f.clock.t += 1
        f.b.step(sand(stop_supply=True))
        f.a.station_link.accept_exchange(f.b.station_link.exchange(), verified=True)
        f.flush()
        self.assertFalse(any(RECOVERED in text for text in f.delivered))

    # Advance through the actual observation path so the power warning is sent normally.
    def lose_control_power(self, fixture, engine, reading):
        for _ in range(31):
            fixture.clock.t += 1
            engine.step(reading(control_power_ok=False, auto_supply=False))
        self.assertIn("control_power_failure", engine.snapshot()["alarms"])

    # The same approved recovery wording reaches the ordinary transport when it remains accurate.
    def test_valid_high_water_all_clear(self):
        for relay in (False, True):
            with self.subTest(relay=relay):
                fixture, _, _, _ = self.queued_recovery(relay)
                fixture.flush()
                texts = fixture.delivered_bodies if relay else fixture.personal()
                self.assertEqual(texts.count(RECOVERED), 1)

    # A fresh sample that agrees with prepared advice preserves its send eligibility.
    def test_unchanged_observation_after_preparation(self):
        for relay in (False, True):
            with self.subTest(relay=relay):
                fixture, engine, reading, record = self.queued_recovery(relay)

                # Advance the current case before committing the prepared message.
                def observe(fixture=fixture, engine=engine, reading=reading):
                    fixture.clock.t += 1
                    engine.step(reading())

                submissions = self.between_validation_and_commit(engine, record, observe)
                self.assertEqual(submissions, [(record["recipient"], record["message"])])

    # Power loss before preparation blocks a queued all-clear while its new warning still submits.
    def test_control_power_loss_before_preparation(self):
        for relay in (False, True):
            with self.subTest(relay=relay):
                fixture, engine, reading, _ = self.queued_recovery(relay)
                self.lose_control_power(fixture, engine, reading)
                fixture.flush()
                texts = fixture.delivered if relay else fixture.personal()
                self.assertFalse(any(RECOVERED in text for text in texts), texts)
                self.assertTrue(
                    any(
                        POWER_LOSS.format(station=engine.c["system_name"]) in text for text in texts
                    ),
                    texts,
                )

    # Check consumption at the real transport boundary for both the local text and first relay frame.
    def test_control_power_loss_after_preparation(self):
        for relay in (False, True):
            with self.subTest(relay=relay):
                fixture, engine, reading, record = self.queued_recovery(relay)
                submissions = self.between_validation_and_commit(
                    engine, record, partial(self.lose_control_power, fixture, engine, reading)
                )
                self.assertEqual(submissions, [])
                fixture.flush()
                texts = fixture.delivered if relay else fixture.personal()
                self.assertFalse(any(RECOVERED in text for text in texts), texts)
                self.assertTrue(
                    any(
                        POWER_LOSS.format(station=engine.c["system_name"]) in text for text in texts
                    ),
                    texts,
                )

    # A frozen good snapshot can age out without another observation or alarm transition.
    def test_reading_expiry_after_preparation(self):
        for relay in (False, True):
            with self.subTest(relay=relay):
                fixture, engine, _, record = self.queued_recovery(relay)

                # Age only this case's snapshot.
                def expire(fixture=fixture):
                    fixture.clock.t += FRESH_SECONDS + 1

                submissions = self.between_validation_and_commit(engine, record, expire)
                self.assertEqual(submissions, [])


class PairedMonitoringRecoveryDeliveryTests(PairedDelivery):
    # Recovery travels through Lakeside and remains guarded before leaving its source.
    def test_paired_recovery_uses_lakeside(self):
        self.tick(0)
        self.tick(1)
        e = self.b
        e.alarm("input_communication_failure", True, self.clock.time())
        self.flush()
        self.delivered.clear()
        e.alarm("input_communication_failure", False, self.clock.time())
        self.assertFalse(
            any(
                r["recipient"] == self.phone and r["message"].partition("\n")[2] == RESTORED
                for r in e.outbox
            )
        )
        self.flush()
        self.assertEqual(sum(RESTORED in text for text in self.delivered), 1)
        self.assertTrue(
            any(r["recipient"] == self.phone and RESTORED in r["message"] for r in self.a.outbox)
        )

    # A source becoming unknown invalidates its recovery before any handoff frame sends.
    def test_source_loses_readings_before_handoff(self):
        self.tick(0)
        self.tick(1)
        e = self.b
        e.alarm("automatic_supply_failure", True, self.clock.time())
        e.send_reminders(self.clock.time() + 30, self.clock.t + 30)
        self.flush()
        self.delivered.clear()
        e.alarm("automatic_supply_failure", False, self.clock.time())
        e.send_reminders(self.clock.time() + 90, self.clock.t + 90)
        self.assertTrue(
            any(
                i.get("event_info", {}).get("phase") == "clear"
                for i in e.station_link.pending.values()
            )
        )
        e.s["quality"] = "unknown"
        self.flush()
        self.assertFalse(any("You can use water normally" in text for text in self.delivered))

    # Queue source observation recovery with either full or partial measured station availability.
    def queued_monitoring_recovery(self, partial=False):
        source = self.b
        self.tick(1)
        if partial:
            self.lose_peer_readings()
        source.alarm("input_communication_failure", True, self.clock.time())
        self.flush()
        self.delivered.clear()
        source.alarm("input_communication_failure", False, self.clock.time())

    # Accept a newer, verified observation that the participating peer cannot read its panel.
    def lose_peer_readings(self):
        self.a.step({"ok": False, "error": "panel unreachable"})
        self.b.station_link.accept_exchange(self.a.station_link.exchange(), verified=True)

    # The source chooses partial wording when its own panel is back and the other stays unknown.
    def test_partial_monitoring_recovery_preserves_source_wording(self):
        self.queued_monitoring_recovery(partial=True)
        self.flush()
        self.assertEqual(self.delivered_bodies.count(PARTIAL), 1)
        self.assertNotIn(RESTORED, self.delivered_bodies)

    # A full restoration that becomes false has no replacement on either route.
    def test_full_monitoring_recovery_drops_after_peer_loses_readings(self):
        self.queued_monitoring_recovery()
        self.lose_peer_readings()
        self.flush()
        self.assertNotIn(RESTORED, self.delivered_bodies)
        self.assertNotIn(PARTIAL, self.delivered_bodies)
