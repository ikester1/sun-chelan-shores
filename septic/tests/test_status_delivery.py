"""Queued STATUS validation uses current observations and never replaces operational alerts."""

from tests.status_expectations import LIFT_WEEKLY, LOCAL_STATUS, REASSURANCE
from unittest.mock import patch
from core.homeowner_status import RECOVERED
from core.sms_text import ALARM_TEXT, USE_NORMALLY
from tests.delivery_fixture import DeliveryRace, StandaloneDelivery


class StatusDeliveryTests(DeliveryRace, StandaloneDelivery):
    def test_service_request_cannot_commit_after_demand_returns(self):
        """Recheck the restriction even when the original long-run alarm stays open."""
        self.tick(0, self.normal)
        self.e.alarm("pump1_long_run", True, self.clock.time())
        self.clock.t = 30
        self.e.step({"ok": True, "inputs": self.normal})
        record = next(r for _, _, r in self.e.messages.pending if "SERVICE NEEDED" in r["message"])

        def demand():
            """Observe the change just before the first carrier submission."""
            self.clock.t = 31
            self.e.step({"ok": True, "inputs": dict(self.normal, lead_request=True)})

        self.assertFalse(self.between_validation_and_commit(self.e, record, demand))
        self.flush()
        self.assertIn("pump1_long_run", self.e.s["alarms"])
        self.assertTrue(self.log)
        for _, text in self.log:
            self.assertIn("LIMIT WATER USE", text)
            self.assertNotIn("back to normal", text)

    # Unknown input can cancel the entire batch or just its remaining households.
    def test_shutoff_after_input_gap(self):
        from core.sms_text import FRESH_WATER_SHUTOFF

        reading = {"ok": True, "inputs": dict(self.high, shunt_trip_voltage=True)}
        self.e.step(reading)
        self.e.step({"ok": False, "error": "gap"})
        self.flush()
        self.assertNotIn(FRESH_WATER_SHUTOFF, self.personal())
        self.e.step(reading)
        self.flush()
        self.assertEqual(self.personal().count(FRESH_WATER_SHUTOFF), 1)
        self.e.step({"ok": True, "inputs": dict(self.high, shunt_trip_voltage=False)})
        self.e.step(reading)

        def send(number, text, stamp):
            self.log.append((number, text))
            return "TEST_ONLY"

        while self.personal().count(FRESH_WATER_SHUTOFF) < 2:
            self.assertTrue(self.e.messages.send_one(send, self.e.lock))
        self.e.step({"ok": False, "error": "gap"})
        self.flush()
        self.e.step(reading)
        self.flush()
        self.assertEqual(self.personal().count(FRESH_WATER_SHUTOFF), 2)

    # Drive the real trip, falling-level observation and five-minute qualification.
    def recovering_well(self, signal=False):
        from core.sms_text import FRESH_WATER_SHUTOFF

        self.tick(0, dict(self.high, shunt_trip_voltage=True))
        self.assertIn(FRESH_WATER_SHUTOFF, self.personal())
        self.log.clear()
        normal = dict(self.normal, shunt_trip_voltage=signal, panel_alarm=False)
        for second in range(1, 62):
            self.tick(second, normal)
        self.assertTrue(any("Please leave the well pump off" in t for t in self.personal()))
        for second in range(62, 301):
            self.tick(second, normal)
        self.assertIn("high_water", self.e.s["alarms"])
        self.assertFalse(any("may be restarted" in t for t in self.personal()))
        return normal

    # Clearing past notices cannot erase the intermediate restriction or speed recovery.
    def test_status_clear_preserves_qualification_and_clears_past_well_reminder(self):
        number = self.phones[0]
        self.e.subscriptions.set_administrator(number, True)
        normal = self.recovering_well()
        before = self.e.current_status()
        self.assertIn("STOP WATER USE", before)
        self.e.receive_sms(number, "STATUS CLEAR")
        self.assertEqual(before, self.e.current_status())
        for second in range(301, 362):
            self.tick(second, normal)
        self.assertNotIn("high_water", self.e.s["alarms"])
        self.assertEqual(sum("may be restarted" in t for t in self.personal()), 1)
        self.assertIn("manual reset", self.e.current_status())
        self.assertNotIn(REASSURANCE, self.e.current_status())
        self.e.receive_sms(number, "STATUS CLEAR")
        self.assertNotIn("manual reset", self.e.current_status())
        self.assertNotIn("Recent:", self.e.current_status())

    # An ongoing trip blocks both the restart permission and removal of the warning.
    def test_status_clear_cannot_acknowledge_a_live_trip(self):
        normal = self.recovering_well(True)
        for second in range(301, 362):
            self.tick(second, normal)
        self.e.clear_past_problems()
        self.assertIn("Please do not restart", self.e.current_status())
        self.assertFalse(any("may be restarted" in t for t in self.personal()))

    # Losing the optional channel cannot establish that a previously asserted trip ended.
    def test_missing_trip_input_never_authorizes_restart(self):
        normal = self.recovering_well()
        normal.pop("shunt_trip_voltage")
        for second in range(301, 362):
            self.tick(second, normal)
        self.assertTrue(any("cannot confirm" in t for t in self.personal()))
        self.assertFalse(any("may be restarted" in t for t in self.personal()))
        self.e.clear_past_problems()
        self.assertIn("Please do not restart", self.e.current_status())

    # Reassertion under the state lock between validation and submission revokes permission.
    def test_trip_reasserted_at_well_restart_commit(self):
        normal = self.recovering_well()
        for second in range(301, 361):
            self.tick(second, normal)
        self.clock.t = 361
        self.e.step({"ok": True, "inputs": normal})
        record = next(
            r for r in self.e.outbox if "may be restarted" in r["message"] and "_prepare" in r
        )

        def reassert():
            self.clock.t += 1
            self.e.step({"ok": True, "inputs": dict(normal, shunt_trip_voltage=True)})

        self.assertEqual(self.between_validation_and_commit(self.e, record, reassert), [])
        self.assertEqual(record["status"], "CANCELLED")

    def test_later_lag_clearance_after_well_trip(self) -> None:
        """Keep the well history for STATUS without repeating it on a later Lag recovery."""
        normal = self.recovering_well()
        for second in range(301, 370):
            self.tick(second, normal)
        self.assertTrue(any("may be restarted" in t for t in self.personal()))
        self.log.clear()
        lag = dict(normal, lead_request=True, s2_request=True, pump2_running=True)
        for second in range(370, 980):
            self.tick(second, lag)
        self.assertTrue(any("higher than usual" in t for t in self.personal()))
        for second in range(980, 1300):
            self.tick(second, normal)
        self.assertNotIn("lag_float", self.e.s["alarms"])
        self.log.clear()
        dose = dict(normal, lead_request=True, s1_request=True, pump1_running=True)
        for second in range(1300, 1342):
            self.tick(second, dose)
        # The later Lag warning needs its own fresh clearance after the dose.
        for second in range(1342, 1702):
            self.tick(second, normal)
        self.assertFalse(self.personal())
        self.tick(1702, normal)
        self.assertEqual(self.personal(), [RECOVERED])
        self.assertIn("manual reset", self.e.current_status())

    def test_new_dose_during_current_trip_recovery(self) -> None:
        """A first recovery still needs restart evidence, even without any other warnings."""
        normal = self.recovering_well()
        for second in range(301, 322):
            self.tick(second, normal)
        self.log.clear()
        dose = dict(normal, lead_request=True, s1_request=True, pump1_running=True)
        for second in range(322, 363):
            self.tick(second, dose)
        self.assertFalse(self.e.s["alarms"])
        self.assertFalse(self.personal())
        # The original hold still applies. Ask for STATUS during the new demand.
        self.e.receive_sms(self.phones[0], "STATUS")
        self.flush()
        (text,) = self.personal()
        self.assertIn("leave the well pump off", text)
        self.assertNotIn("Other warnings", text)
        self.assertNotIn("may be restarted", text)
        self.log.clear()
        for second in range(363, 723):
            self.tick(second, normal)
        self.assertFalse(self.personal())
        self.tick(723, normal)
        (recovery,) = self.personal()
        self.assertIn("well shutoff signal has ended", recovery)
        self.assertIn("may be restarted", recovery)

    def test_lag_clearance_during_partner_stop(self) -> None:
        """A partner STOP survives a Lag recovery without reviving a historical well hold."""
        state = self.e.snapshot()
        state["station_link"] = {
            "enabled": True,
            "name": "Sand Filter",
            "remote": {"status": {"alarms": {"high_water": {}}}},
        }
        for signal in ("ended", "active", "unknown"):
            state["well_signal"] = signal
            text = self.e.homeowner.clear_message({"names": ["lag_float"]}, state)
            self.assertIn("STOP WATER USE", text)
            self.assertIn("Sand Filter", text)
            self.assertEqual("well pump" in text, signal != "ended")
            self.assertEqual(state["well_signal"], signal)

    # Queue the reply immediately, withholding sender progress for the race checks.
    def queue_status(self, weekly=False):
        self.clock.t = 0
        self.e.step({"ok": True, "inputs": self.normal})
        if weekly:
            for phone in self.phones:
                self.e.subscriptions.command(phone, "UPDATES ON")
        self.e.homeowner.request(None if weekly else self.phones[0], weekly=weekly)
        self.assertFalse(self.e.homeowner.pending)
        return [r for r in self.e.outbox if "_prepare" in r]

    # A still-true healthy reply remains useful with current readings, even after queue delay.
    def test_unchanged_healthy_reply_sends(self):
        records = self.queue_status()
        self.clock.t = 100
        self.e.step({"ok": True, "inputs": self.normal})
        self.flush()
        self.assertEqual(len(self.personal()), 1)
        self.assertEqual(self.personal()[0], LOCAL_STATUS)
        self.assertNotIn("Pump 1 ", self.personal()[0])
        self.assertEqual(records[0]["status"], "TEST_ONLY")
        self.assertNotIn("_is_current", records[0])
        self.assertNotIn("_prepare", records[0])

    # A reply with unchanged advice still refreshes pump facts before submission.
    def test_delayed_details_are_rerendered_before_send(self):
        records = self.queue_status()
        self.clock.t = 2
        self.e.step(
            {
                "ok": True,
                "inputs": {
                    **self.normal,
                    "pump1_running": True,
                    "lead_request": True,
                    "s1_request": True,
                },
            }
        )
        self.flush()
        self.assertEqual(len(self.personal()), 1)
        self.assertEqual(self.personal()[0], LOCAL_STATUS)
        self.assertNotIn("Pump 1 is running.", self.personal()[0])
        self.assertNotIn("Pump 1: stopped", self.personal()[0])
        self.assertEqual(records[0]["status"], "TEST_ONLY")

    # A high-water sample after rendering must still overtake an otherwise valid STATUS.
    def test_high_water_after_status_preparation(self):
        record = self.queue_status()[0]

        # Advance the live engine while the sender is paused outside both queue and state locks.
        def high_water():
            self.clock.t += 1
            self.e.step({"ok": True, "inputs": self.high})

        self.assertEqual(self.between_validation_and_commit(self.e, record, high_water), [])
        self.assertEqual(record["status"], "CANCELLED")
        self.assertNotIn("send_attempts", record)
        self.flush()
        self.assertTrue(
            self.personal()[0].startswith(
                "STOP WATER USE\n  " + ALARM_TEXT["high_water"][1].splitlines()[0]
            )
        )

    # Elapsed freshness can expire between rendering and sending even with no newer observation.
    def test_weekly_reading_expires_at_commit(self):
        records = self.queue_status(weekly=True)
        self.assertEqual(
            self.between_validation_and_commit(
                self.e, records[0], lambda: setattr(self.clock, "t", 302)
            ),
            [],
        )
        self.flush()
        self.assertTrue(all(record["status"] == "CANCELLED" for record in records))
        self.assertEqual(self.log, [])

    # Joining must still be current when the welcome summary leaves the queue.
    def test_welcome_unsubscribe_at_commit(self):
        phone = self.phones[0]
        self.e.step({"ok": True, "inputs": self.normal})
        self.e.homeowner.request(phone, brief=True)
        self.clock.t += 1
        self.e.step({"ok": True, "inputs": self.normal})
        record = next(r for r in self.e.outbox if "_prepare" in r)
        self.assertEqual(
            self.between_validation_and_commit(
                self.e, record, lambda: self.e.subscriptions.command(phone, "UNSUBSCRIBE")
            ),
            [],
        )
        self.assertNotIn(phone, self.e.subscriptions.cached_records())
        self.assertEqual(record["status"], "CANCELLED")

    # A warning overtakes a healthy reply without a contradictory follow-up or replacement text.
    def test_new_high_water_discards_healthy_reply(self):
        records = self.queue_status()
        self.clock.t = 100
        self.e.step({"ok": True, "inputs": self.high})
        self.flush()
        self.assertEqual(len(self.personal()), 1)
        self.assertTrue(
            self.personal()[0].startswith(
                "STOP WATER USE\n  " + ALARM_TEXT["high_water"][1].splitlines()[0]
            )
        )
        self.assertEqual(records[0]["status"], "CANCELLED")
        self.assertNotIn("send_attempts", records[0])

    # Missing readings invalidate reassurance without generating an extra notification.
    def test_unverifiable_reply_is_silent(self):
        records = self.queue_status()
        self.clock.t = 2
        self.e.step({"ok": False, "error": "missing input"})
        self.flush()
        self.assertEqual(self.personal(), [])
        self.assertEqual(records[0]["status"], "CANCELLED")

    # Old normal flags without current observations cannot justify a delayed all-clear.
    def test_old_readings_alone_cannot_send_healthy_reply(self):
        records = self.queue_status()
        self.clock.t = 302
        self.flush()
        self.assertEqual(self.personal(), [])
        self.assertEqual(records[0]["status"], "CANCELLED")

    # A backward wall-clock correction cannot make a stale reading fresh again.
    def test_backward_clock_correction_cancels_stale_healthy_reply(self):
        records = self.queue_status()
        self.clock.t = 302
        self.clock.origin -= 299
        self.flush()
        self.assertEqual(records[0]["status"], "CANCELLED")
        self.assertEqual(self.personal(), [])
        self.assertEqual(self.e.snapshot()["input_age_seconds"], 302)
        self.assertEqual(self.e.snapshot()["quality"], "stale")
        self.assertEqual(self.e.system_information.snapshot()["input_age_seconds"], 302)
        self.e.step({"ok": True, "inputs": self.normal})
        self.assertEqual(self.e.snapshot()["input_age_seconds"], 0)
        self.assertEqual(self.e.snapshot()["quality"], "good")

    # A forward wall-clock correction must not expire genuinely fresh local evidence.
    def test_forward_clock_correction_preserves_fresh_healthy_reply(self):
        records = self.queue_status()
        self.clock.t = 2
        self.clock.origin += 300
        self.flush()
        self.assertEqual(records[0]["status"], "TEST_ONLY")
        self.assertEqual(self.personal()[0], LOCAL_STATUS)
        self.assertEqual(self.e.snapshot()["input_age_seconds"], 2)
        self.assertEqual(self.e.snapshot()["quality"], "good")
        self.assertEqual(self.e.system_information.snapshot()["input_age_seconds"], 2)

    # Warnings remain unfiltered and a freshly verified recovery still sends.
    def test_automatic_warning_and_valid_recovery_still_send(self):
        self.e.step({"ok": True, "inputs": self.normal})
        self.e.alarm("pump1_long_run", True, self.clock.time())
        self.e.send_reminders(self.clock.time() + 30, 30)
        self.flush()
        self.assertEqual(len(self.personal()), 1)
        self.log.clear()
        self.e.alarm("pump1_long_run", False, self.clock.time())
        self.e.send_reminders(self.clock.time() + 90, 90)
        self.flush()
        self.assertEqual(len(self.personal()), 1)
        self.assertIn("The pump warning at Lift Station has cleared.", self.personal()[0])

    def test_pumping_problem_clears_only_after_both_reported_conditions_end(self):
        self.e.step({"ok": True, "inputs": self.normal})
        for name in ("pump1_unexpected_running", "pump2_long_run"):
            self.e.alarm(name, True, self.clock.time())
        self.e.send_reminders(self.clock.time() + 30, 30)
        self.flush()
        self.log.clear()
        self.e.alarm("pump1_unexpected_running", False, self.clock.time())
        self.flush()
        self.assertEqual(self.personal(), [])
        self.assertIn("pump2_long_run", self.e.s["alarms"])
        self.e.alarm("pump2_long_run", False, self.clock.time())
        self.e.send_reminders(self.clock.time() + 90, 90)
        self.flush()
        self.assertEqual(
            self.personal(), ["The pump warning at Lift Station has cleared. " + USE_NORMALLY]
        )

    def test_queued_pumping_clear_is_rechecked_when_another_problem_appears(self):
        self.e.step({"ok": True, "inputs": self.normal})
        self.e.alarm("pump1_long_run", True, self.clock.time())
        self.e.send_reminders(self.clock.time() + 30, 30)
        self.flush()
        self.e.alarm("pump1_long_run", False, self.clock.time())
        self.e.send_reminders(self.clock.time() + 90, 90)
        notice = next(
            r
            for r in self.e.outbox
            if "The pump warning at Lift Station has cleared." in r["message"]
        )
        # Withhold queue admission so this directly exercises send-time validation.
        with patch.object(self.e, "notice", return_value=False):
            self.e.alarm("pump2_long_run", True, self.clock.time())
        self.assertIsNone(notice["_prepare"]())

    # A confirmed monitoring outage still reaches the owner while old reassurance is removed.
    def test_monitor_warning_is_not_discarded(self):
        self.queue_status()
        for t in range(2, 33):
            self.clock.t = t
            self.e.step({"ok": False, "error": "missing input"})
        self.flush()
        self.assertEqual(len(self.personal()), 1)
        self.assertIn(
            "The monitor can't get current readings. Please ask a homeowner on site to arrange a monitor check.",
            self.personal()[0],
        )

    # Every subscribed weekly recipient is independently protected at submission time.
    def test_weekly_check_in_is_validated_for_every_phone(self):
        records = self.queue_status(weekly=True)
        self.assertEqual(len(records), 4)
        self.clock.t = 2
        self.e.step({"ok": True, "inputs": self.high})
        self.flush()
        for phone in self.phones:
            bodies = [text.partition("\n")[2] for recipient, text in self.log if recipient == phone]
            texts = bodies
            self.assertEqual(len(texts), 1)
            self.assertTrue(
                texts[0].startswith(
                    "STOP WATER USE\n  " + ALARM_TEXT["high_water"][1].splitlines()[0]
                )
            )
        self.assertTrue(all(r["status"] == "CANCELLED" for r in records))

    # Normal automatic updates remain one short summary for each opted-in subscriber.
    def test_weekly_summary_is_short_at_actual_submission(self):
        records = self.queue_status(weekly=True)
        self.flush()
        self.assertEqual(len(records), 4)
        for phone in self.phones:
            bodies = [text.partition("\n")[2] for recipient, text in self.log if recipient == phone]
            texts = bodies
            self.assertEqual(texts, [LIFT_WEEKLY])

    # A failed carrier attempt cannot freeze an old body for the next retry.
    def test_retry_rechecks_after_conditions_change(self):
        records = self.queue_status()
        record = records[0]

        def fail(*args):
            raise OSError("cellular unavailable")

        self.e.messages.send_one(fail, self.e.lock)
        self.assertEqual(record["status"], "RETRY_PENDING")
        self.clock.t = max(record["_due"], 2)
        self.e.step({"ok": True, "inputs": self.high})
        self.flush()
        self.assertEqual(record["send_attempts"], 1)
        self.assertEqual(record["status"], "CANCELLED")
        self.assertEqual(len(self.personal()), 1)
        self.assertTrue(
            self.personal()[0].startswith(
                "STOP WATER USE\n  " + ALARM_TEXT["high_water"][1].splitlines()[0]
            )
        )

    # An old requested warning cannot outlive a confirmed recovery; automatic notices remain intact.
    def test_requested_warning_is_discarded_after_recovery(self):
        self.clock.t = 0
        self.e.step({"ok": True, "inputs": self.high})
        self.flush()
        self.log.clear()
        self.e.homeowner.request(self.phones[0])
        self.clock.t = 1
        self.e.step({"ok": True, "inputs": self.high})
        records = [r for r in self.e.outbox if "_prepare" in r]
        for t in range(2, 363):
            self.clock.t = t
            self.e.step({"ok": True, "inputs": self.normal})
        self.flush()
        self.assertEqual(self.personal(), [RECOVERED])
        self.assertEqual(records[0]["status"], "CANCELLED")

    # A source validator can acquire its own lock without inheriting the queue's state lock.
    def test_queue_does_not_hold_state_lock_during_validation(self):
        import threading
        from core.sms_queues import Outgoing

        lock = threading.Lock()
        queue = Outgoing(clock=self.clock)

        def current():
            acquired = lock.acquire(blocking=False)
            if acquired:
                lock.release()
            return acquired

        record = {
            "recipient": self.phones[0],
            "message": "STATUS",
            "time": self.clock.time(),
            "_is_current": current,
        }
        queue.submit(record, 20)
        queue.send_one(lambda *args: "TEST_ONLY", lock)
        self.assertEqual(record["status"], "TEST_ONLY")

    # Validator failures discard only their STATUS and leave the sender usable for real warnings.
    def test_validation_failure_is_closed_and_sender_continues(self):
        records = self.queue_status()
        self.clock.t = 2
        self.e.step({"ok": True, "inputs": self.high})
        with patch.object(
            self.e.homeowner, "prepare_reply", side_effect=ValueError("invalid status")
        ):
            self.flush()
        self.assertEqual(records[0]["status"], "CANCELLED")
        self.assertNotIn("error", records[0])
        self.assertEqual(len(self.personal()), 1)
        self.assertEqual(self.e.messages.active, 0)
        self.assertIsNone(self.e.messages.active_record)
