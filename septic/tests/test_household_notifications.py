"""Real queues, ordinary subscriptions and the same deadlines for both station profiles."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import patch

from tests.delivery_fixture import DeliveryRace, PairedDelivery, StandaloneDelivery
from tests.observations import sample, sand
from core.sms_text import HIGH_FELL

OUT = dict(control_power_ok=False, auto_supply=False)
POWER = "control_power_failure"


class SubmissionTests(StandaloneDelivery):
    def start_outage(self):
        """Leave all four recipients queued at the warning deadline."""
        for second in range(31):
            self.clock.t = second
            self.e.step(sample(**OUT))

    def test_restore_between_subscribers(self):
        """One success warrants one subscriber recovery even if the batch is unfinished."""
        for count in range(5):
            with self.subTest(count=count):
                self.start_outage()
                warnings = []

                def submit(number, text, stamp, warnings=warnings):
                    """Confirm each individual submission to the actual sender."""
                    warnings.append(number)
                    return "TEST_ONLY"

                for _ in range(count):
                    self.assertTrue(self.e.messages.send_one(submit, self.e.lock))
                self.assertEqual(len(warnings), count)
                self.tick(31, self.normal)
                self.tick(90, self.normal)
                self.assertFalse(self.log)
                self.tick(91, self.normal)
                self.assertEqual(
                    [n for n, text in self.log if "Power is back" in text],
                    self.phones if count else [],
                )
                self.assertNotIn(POWER, self.e.episodes.records)
                self.log.clear()
                self.reboot()

    def test_power_returns_inside_submission(self):
        """Wait for an actual result without blocking observation or reviving an old alarm."""
        for result in ("TEST_ONLY", "FAILED"):
            with self.subTest(result=result):
                self.start_outage()
                started, release = Event(), Event()

                def submit(*args, started=started, release=release, result=result):
                    """Pause inside the transport, after the irrevocable send decision."""
                    started.set()
                    release.wait(8)
                    return result

                with ThreadPoolExecutor(1) as pool:
                    work = pool.submit(self.e.messages.send_one, submit, self.e.lock)
                    try:
                        self.assertTrue(started.wait(5))
                        for at in (31, 91):
                            self.clock.t = at
                            self.e.step(sample())
                        self.assertFalse(
                            any(
                                "Power is back" in row["message"]
                                for _, _, row in self.e.messages.pending
                            )
                        )
                    finally:
                        release.set()
                    self.assertTrue(work.result(5))
                self.tick(92, self.normal)
                self.assertEqual(len(self.log), 4 if result == "TEST_ONLY" else 0)
                self.assertTrue(all("Power is back" in text for _, text in self.log))
                self.assertNotIn(POWER, self.e.episodes.records)
                self.log.clear()
                self.reboot()


class Settling(StandaloneDelivery, DeliveryRace):
    def test_short_outage_is_visible_but_silent(self):
        """Acquisition, history and a requested reply see a fault before automatic delivery."""
        self.tick(0, self.normal)
        off = dict(self.normal, **OUT)
        self.tick(1, off)
        self.assertIn(POWER, self.e.s["alarms"])
        self.assertFalse(self.personal())
        self.assertNotIn(POWER, self.e.episodes.records)
        self.e.receive_sms(self.phones[0], "STATUS")
        self.tick(2, off)
        self.assertIn("LIMIT WATER USE", self.personal()[-1])
        self.log.clear()
        self.tick(20, off)
        self.tick(21, self.normal)
        self.tick(100, self.normal)
        self.assertFalse(self.personal())
        self.assertFalse(self.e.household.warnings)
        self.assertFalse(self.e.household.recoveries)
        self.assertEqual(
            [r["kind"] for r in self.e.events if r["detail"] == POWER],
            ["alarm_raised", "alarm_cleared"],
        )

    def test_unsubmitted_power_warning_does_not_generate_reassurance(self):
        """Withhold the worker past the deadline and clear between preparation and commit."""
        self.tick(0, dict(self.normal, **OUT))
        self.clock.t = 30
        self.e.step(sample(**OUT))
        record = next(r for _, _, r in self.e.messages.pending if "lost power" in r["message"])
        self.assertNotIn(POWER, self.e.episodes.records)
        self.assertFalse(
            self.between_validation_and_commit(self.e, record, lambda: self.e.step(sample()))
        )
        self.flush()
        self.tick(91, self.normal)
        self.assertFalse(self.personal())
        self.assertFalse(self.e.messages.preparation_failures)

    def test_return_during_settling_and_admission_retry(self):
        """One outstanding warning stays in effect until the last continuous restoration."""
        off = dict(self.normal, **OUT)
        self.tick(0, off)
        self.clock.origin += 3600
        self.tick(29, off)
        self.assertFalse(self.personal())
        with patch.object(self.e, "sms", return_value=False):
            self.tick(30, off)
        self.tick(31, off)
        self.assertIn("lost power", self.personal()[0])
        self.tick(32, self.normal)
        self.tick(91, off)
        self.tick(125, off)
        self.tick(126, self.normal)
        self.tick(185, self.normal)
        self.assertEqual(len(self.personal()), 1)
        self.tick(186, self.normal)
        self.assertEqual(len(self.personal()), 2)
        self.assertIn("Power is back on", self.personal()[-1])

    def test_renewed_stop_beats_pending_fall(self):
        """A false fall cannot spend the update for a later sustained fall."""
        self.tick(0)
        self.tick(1, self.normal)
        self.tick(60, self.normal)
        self.tick(61)
        self.assertEqual(len(self.personal()), 2)
        self.assertTrue(all(t.startswith("STOP WATER USE") for t in self.personal()))
        for second in range(62, 423):
            self.tick(second, dict(self.normal, lead_request=True))
        self.assertIn(HIGH_FELL, self.personal()[-1])

    def test_no_sensor_clear_during_emergency(self):
        """A corrected sensor relationship does not tell anyone the emergency is over."""
        for t in range(101):
            self.tick(t, dict(self.high, s2_request=t >= 36))
        self.assertNotIn("float_sequence", self.e.s["alarms"])
        self.assertTrue(any("reliably tell" in t for t in self.personal()))
        self.assertFalse(any("agree again" in t for t in self.personal()))
        self.assertNotIn("float_sequence", self.e.episodes.records)


class SettlingPair(PairedDelivery):
    def test_sand_short_outage_and_critical_bypass(self):
        """Sand Filter decides once. Lift Station relays without an additional wait."""
        for t in range(1, 122):
            self.clock.t = t
            self.a.step(sample())
            self.b.step(sand(**OUT) if t <= 20 else sand())
            self.flush()
        self.assertFalse(self.delivered)
        self.b.step(sand(high_water=True, stop_supply=True, lag_output=True, lead_request=True))
        self.flush()
        self.assertIn("Sand Filter\nSTOP WATER USE", self.delivered[0])

    def test_lag_survives_delayed_cycling_advisory(self):
        """Delay delivery through the next advisory and inspect each source separately."""
        for engine, threshold in ((self.a, 600), (self.b, 1800)):
            with self.subTest(profile=engine.c["panel_profile"]):
                self.delivered.clear()
                for t in range(threshold + 32):
                    self.clock.t += 1
                    on = t - threshold in (-5, -3, -1, 1)
                    both = dict(
                        lead_request=True,
                        s2_request=True,
                        pump2_running=True,
                        s1_request=on,
                        pump1_running=on,
                    )
                    self.a.step(sample(**both) if engine is self.a else sample())
                    self.b.step(
                        sand(stop_supply=True, lag_output=True, **both)
                        if engine is self.b
                        else sand()
                    )
                    if t < threshold:
                        self.flush()
                self.flush()
                # The held sender can now check its stale partner report. The independent
                # cycling notice goes through before the Lag text retries on the next tick.
                self.assertTrue(any("4 times in 10 minutes" in t for t in self.delivered))
                self.clock.t += 1
                self.flush()
                texts = [
                    text
                    for text in self.delivered
                    if engine.c["system_name"] in text.splitlines()[0]
                ]
                self.assertEqual(
                    sum("level is higher than usual" in t for t in texts),
                    1,
                    self.delivered,
                )
                self.assertEqual(
                    sum("4 times in 10 minutes" in t for t in texts), 1, self.delivered
                )
