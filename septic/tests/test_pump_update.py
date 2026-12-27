"""Progress after a missed start is separate from recovery and reminder evidence."""

from core.sms_text import pump_update
from tests.delivery_fixture import DeliveryRace, PairedDelivery, StandaloneDelivery
from tests.observations import sample, sand

ALARM = "pump_response_mismatch"
CALL = dict(lead_request=True, s1_request=True)
ENDED = "Pumping at Lift Station looks normal now. You can use water normally unless a plumber has told you otherwise."
BOTH = (
    "PUMP UPDATE\n  Please limit water use. Both pumps have started. "
    "The monitor is checking whether the water level drops."
)


class PumpUpdate(StandaloneDelivery, DeliveryRace):
    def read(self, t: int, **inputs: bool) -> None:
        """Leave delivery pending so another observation can overtake it."""
        self.clock.t = t
        self.e.step(sample(**inputs))

    def miss(self, **inputs: bool) -> None:
        """Qualify a real mismatch and complete its initial subscriber batch."""
        for second in range(37):
            self.read(second, **(inputs or CALL))
            self.flush()
        self.assertIn(ALARM, self.e.s["alarms"])

    def queue_progress(self) -> dict:
        """Respond on both paths without any evidence of falling water."""
        self.miss()
        self.read(37, **CALL, pump2_running=True)
        self.read(38, lead_request=True)
        self.read(39, **CALL, pump1_running=True)
        return next(r for _, _, r in self.e.messages.pending if BOTH in r["message"])

    def test_high_water_overtakes_lost_response(self):
        """A new emergency cancels the pump text even after the sender has prepared it."""
        self.read(0)
        self.read(1, **CALL, pump1_running=True)
        for second in range(2, 38):
            self.read(second, **CALL)
        record = next(r for _, _, r in self.e.messages.pending if "no longer tell" in r["message"])
        sent = self.between_validation_and_commit(
            self.e, record, lambda: self.read(38, **self.high)
        )
        self.assertFalse(sent)
        self.flush()
        self.assertEqual(len(self.personal()), 1)
        self.assertIn("STOP WATER USE", self.personal()[0])
        self.assertEqual(self.e.messages.preparation_failures, 0)

    def test_delayed_reminder_rechecks_the_level(self):
        """Prepare a service reminder only after a new pump request has changed the advice."""
        self.miss()
        self.e.s["alarms"][ALARM]["next_reminder_mono"] = 38
        self.read(37)
        for second in range(38, 44):
            self.read(second, pump1_running=True)
        self.assertTrue(
            any("SERVICE NEEDED" in r["message"] for _, _, r in self.e.messages.pending)
        )
        self.read(44, **CALL)
        self.flush()
        self.assertIn("LIMIT WATER USE", self.personal()[-1])
        self.assertNotIn("level is normal", self.personal()[-1])

    def test_progress_once_then_only_exclusive_drops_end_warning(self):
        """A pause, healthy partner, or both responses alone cannot clear the concern."""
        self.miss()
        alarm = self.e.s["alarms"][ALARM]
        reminders = (alarm["next_reminder_mono"], alarm["reminders_sent"])
        self.assertIn("didn't start", self.personal()[0])
        self.tick(37, dict(self.normal, lead_request=True))
        self.tick(38, dict(self.normal, **CALL, pump2_running=True))
        self.assertEqual(len(self.personal()), 1)
        self.tick(39, dict(self.normal, lead_request=True))
        self.tick(40, dict(self.normal, **CALL, pump1_running=True))
        self.assertEqual(self.personal()[1:], [BOTH])
        self.assertTrue(all(len(text) <= 160 for _, text in self.log if BOTH in text))
        self.assertEqual(reminders, (alarm["next_reminder_mono"], alarm["reminders_sent"]))
        self.assertEqual(self.e.s["pump_concern"]["falling_water_mask"], 0)
        self.tick(41, self.normal)
        self.assertIn(ALARM, self.e.s["alarms"])
        self.tick(42, dict(self.normal, **CALL, pump2_running=True))
        self.tick(43, self.normal)
        self.tick(103, self.normal)
        self.assertNotIn(ALARM, self.e.s["alarms"])
        self.assertEqual(self.personal()[1:], [BOTH, ENDED])
        self.assertEqual(sum(BOTH in text for _, text in self.log), len(self.phones))

    def test_no_progress_before_warning_submission(self):
        """Pending admission alone cannot cause a follow-up or replace the original."""
        for second in range(37):
            self.read(second, **CALL)
        self.read(37, **CALL, pump1_running=True)
        self.read(38, **CALL, pump2_running=True)
        self.flush()
        self.assertEqual(len(self.personal()), 1)
        self.assertNotIn("PUMP UPDATE", self.personal()[0])
        self.read(39, **CALL, pump2_running=True)
        self.flush()
        self.assertEqual(self.personal()[1:], [BOTH])

    def test_specific_pump_and_no_duplicate_on_repeated_miss(self):
        """Two requests with one response identify the missing pump."""
        self.miss(**CALL, s2_request=True, pump1_running=True)
        self.tick(37, dict(self.normal, lead_request=True))
        self.tick(38, dict(self.normal, **CALL, pump2_running=True))
        self.assertEqual(self.personal()[1:], [pump_update(2)])
        self.assertIn("Pump 2 has started.", self.personal()[1])
        for second in range(39, 46):
            self.tick(second, dict(self.normal, **CALL))
        self.tick(46, dict(self.normal, **CALL, pump2_running=True))
        self.tick(47, dict(self.normal, **CALL, pump1_running=True))
        self.assertEqual(self.personal()[1:], [pump_update(2)])

    def test_unexpected_running_has_no_start_update(self):
        """A pump running without a request never earns a missed-start update."""
        self.miss(pump1_running=True)
        self.tick(37, dict(self.normal, **CALL, pump1_running=True))
        self.tick(38, dict(self.normal, **CALL, pump2_running=True))
        self.assertFalse(any("PUMP UPDATE" in text for text in self.personal()))

    def test_renewed_mismatch_after_validation(self):
        """Change the sample between preparation and queue commitment on separate threads."""
        record = self.queue_progress()
        sent = self.between_validation_and_commit(self.e, record, lambda: self.read(40, **CALL))
        self.assertFalse(sent)
        self.flush()
        self.assertNotIn(BOTH, self.personal())
        self.assertEqual(self.e.messages.preparation_failures, 0)

    def test_high_water_overtakes_update(self):
        """Higher priority restrictions win even when progress was already queued."""
        self.queue_progress()
        self.tick(40)
        self.assertNotIn(BOTH, self.personal())
        self.assertTrue(any("STOP WATER USE" in text for text in self.personal()))

    def test_initially_offline_or_stale_sample_cancels(self):
        """No progress can bridge a failed reading."""
        self.queue_progress()
        self.clock.t = 40
        self.e.step({"ok": False, "error": "gap"})
        self.flush()
        self.assertNotIn(BOTH, self.personal())

    def test_full_recovery_overtakes_update(self):
        """Send just the final message when the sender falls behind the observations."""
        self.queue_progress()
        self.read(40)
        self.read(41, **CALL, pump2_running=True)
        self.read(42)
        self.read(102)
        self.flush()
        self.assertEqual(self.personal()[1:], [ENDED])

    def test_reboot_does_not_repeat_update(self):
        """A restored alarm has no new missed-start episode."""
        self.queue_progress()
        self.flush()
        self.reboot()
        self.tick(40, dict(self.normal, **CALL, pump1_running=True))
        self.tick(41, dict(self.normal, **CALL, pump2_running=True))
        self.assertEqual(self.personal().count(BOTH), 1)
        self.assertIn(ALARM, self.e.s["alarms"])


class PairedPumpUpdate(PairedDelivery):
    def test_lost_response_and_service_reminder_via_lift(self):
        """Sand Filter sends its own current pump advice through Lift Station."""
        for t in range(1, 45):
            self.clock.t = t
            self.a.step(sample())
            if t <= 37:
                self.b.step(sand(stop_supply=True, **CALL, pump1_running=t == 1))
            else:
                self.b.s["alarms"][ALARM]["next_reminder_mono"] = 44
                self.b.step(sand(pump2_running=t > 38))
            self.flush()
        self.assertEqual(len(self.delivered), 2, self.delivered)
        self.assertTrue(all("Sand Filter\n" in text for text in self.delivered))
        self.assertIn("A pump started, but the monitor can no longer tell", self.delivered[0])
        self.assertIn("SERVICE NEEDED", self.delivered[1])
        self.assertNotIn("limit water use", self.delivered[1].lower())

    def sand_progress(self) -> None:
        """Have Sand Filter qualify the warning and offer progress to Lift Station."""
        for t in range(1, 40):
            self.clock.t = t
            self.a.step(sample())
            self.b.step(
                sand(stop_supply=True, **CALL, pump1_running=t == 38, pump2_running=t == 39)
            )
            if t < 39:
                self.flush()
        self.assertTrue(any("didn't start" in text for text in self.delivered))
        self.assertTrue(
            any(i.get("notice_key") == "pump_update" for i in self.b.station_link.pending.values())
        )

    def test_sand_filter_relay(self):
        """Lift preserves the source heading and wording for a warning-only subscriber."""
        self.sand_progress()
        self.flush()
        self.assertEqual(self.delivered_bodies[1:], [BOTH])
        self.assertIn("Sand Filter\n", self.delivered[-1])

    def test_relay_checks_lift_water(self):
        """A competing local emergency at Lift blocks the incoming progress text."""
        self.sand_progress()
        self.a.step(
            sample(high_water=True, s2_request=True, **CALL, pump1_running=True, pump2_running=True)
        )
        self.flush()
        self.assertNotIn(BOTH, self.delivered_bodies)
        self.assertTrue(any("STOP WATER USE" in text for text in self.delivered))

    def test_sand_filter_fallback(self):
        """A timed-out handoff retains the same source text and audience."""
        self.sand_progress()
        self.flush(disconnected=True)
        for t in range(40, 100):
            self.clock.t = t
            self.b.step(sand(stop_supply=True, **CALL, pump2_running=True))
            self.b.station_link.poll()
            self.flush(disconnected=True)
        self.assertEqual(self.delivered_bodies[1:], [BOTH])
