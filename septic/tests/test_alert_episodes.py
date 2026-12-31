"""Notification continuity and uncertainty using real queues and private durable files."""

from concurrent.futures import ThreadPoolExecutor
import copy
from threading import Event
import json
from unittest.mock import patch
from core.homeowner_status import RECOVERED
from tests.delivery_fixture import StandaloneDelivery


class EpisodeTests(StandaloneDelivery):
    # Current on the idle path must be followed by a qualified drop before clearing.
    def test_unequal_starts_advisory_submission_status_and_reboot(self):
        from core.sms_text import status_report

        self.c["pumping_watch"].update(same_pump_seconds=8, same_pump_starts=3)
        self.e.c["system_name"] = "Lift Station"
        self.e.subscriptions.set_administrator(self.phones[0], True)
        for t in range(42):
            on = t in (1, 5, 9)
            self.tick(t, dict(self.normal, lead_request=on, s1_request=on, pump2_running=on))
        texts = self.personal()
        check = next(text for text in texts if "PUMP CHECK" in text)
        self.assertIn("Pump 2 started repeatedly over at least 38 seconds", check)
        self.assertIn("No Pump 1 starts", check)
        self.assertFalse(any("LIMIT WATER" in text for text in texts))
        hint = next(text for text in texts if "intentionally switched" in text)
        self.assertIn("PUMP 1 OFF to Lift Station.", hint)
        self.assertIn("relay should be on B", hint)
        self.assertIn("PUMP 1 AUTO", hint)
        self.assertNotIn("PUMP 2 OFF", hint)
        self.assertFalse(
            any("intentionally switched" in text for n, text in self.log if n != self.phones[0])
        )
        status = status_report(self.e.snapshot())
        self.assertIn("SERVICE NEEDED", status)
        self.assertIn("no Pump 1 starts", status)
        self.assertIn("no Pump 1 starts", self.e.request_sysinfo())
        self.assertIn("No Pump 1 starts", self.e.receive_sms(self.phones[0], "LOG S"))
        self.e.episodes.flush()
        self.reboot()
        self.tick(15000, self.normal)
        self.assertIn("pump1_idle", self.e.s["alarms"])
        self.assertEqual(sum("PUMP CHECK" in t for t in self.personal()), 1)
        self.assertEqual(sum("intentionally switched" in t for t in self.personal()), 1)
        self.assertFalse(any("LIMIT WATER" in t for t in self.personal()))
        self.tick(15001, dict(self.normal, lead_request=True, s1_request=True, pump1_running=True))
        self.assertIn("pump1_idle", self.e.s["alarms"])
        self.tick(15002, self.normal)
        self.assertNotIn("pump1_idle", self.e.s["alarms"])

    # Older checked records identify the active motor, not the one needing attention.
    def test_legacy_imbalance_does_not_resume_as_restricting(self):
        self.e.s["pumping_recovery_evidence"] = {"kind": 2, "pump": 1, "seconds": 21600}
        self.e.alarm("pumping_recovery", True, self.clock.time())
        self.clock.t = 30
        self.e.send_reminders(self.clock.time(), 30)
        self.flush()
        self.e.episodes.flush()
        self.reboot()
        self.log.clear()
        self.tick(15000, self.normal)
        self.assertIn("pump2_idle", self.e.s["alarms"])
        self.assertNotIn("pumping_recovery", self.e.s["alarms"])
        self.assertFalse(self.personal())

    # Count both pumps once per episode. Only submission persists the warning, never start times.
    def test_cycling_submission_escalation_and_reboot(self):
        from core.sms_text import status_report

        both = dict(
            self.normal,
            lead_request=True,
            s1_request=True,
            s2_request=True,
            pump1_running=True,
            pump2_running=True,
        )
        for t in range(38):
            self.clock.t = t
            self.e.step({"ok": True, "inputs": both if t % 2 else self.normal})
        self.assertNotIn("pump_cycling", self.e.episodes.records)
        self.flush()
        initial = [text for text in self.personal() if "4 times in 10 minutes" in text]
        self.assertEqual(len(initial), 1)
        self.assertIn("Pump 2 started", initial[0])
        self.assertNotIn("LIMIT WATER", initial[0])
        self.assertIn("SERVICE NEEDED", status_report(self.e.snapshot()))
        for t in range(38, 100):
            self.tick(t, both if t % 2 else self.normal)
        self.assertIn("50 times in 24 hours", self.e.request_sysinfo())
        self.assertIn("50 times in 24 hours", self.e.problem_details.local_text(self.c))
        self.assertEqual(self.e.episodes.records["pump_cycling"]["evidence"], [2, 2])
        self.assertFalse(any("50 times" in text for text in self.personal()))
        self.e.flush_episodes()
        self.reboot()
        self.tick(100, self.normal)
        self.assertFalse(any(self.e.cycling.starts))
        self.assertEqual(self.e.s["alarms"]["pump_cycling"]["evidence"], [2, 2])
        self.assertEqual(len([text for text in self.personal() if "times in" in text]), 1)
        self.assertNotIn("LIMIT WATER", status_report(self.e.snapshot()))
        self.tick(101, self.high)
        self.assertIn("STOP WATER USE", status_report(self.e.snapshot()))

    # A second pump can qualify while the original notice is still waiting in the queue.
    def test_pending_cycling_evidence_requires_submission(self):
        for t in range(38):
            self.clock.t = t
            active = bool(t % 2)
            self.e.step(
                {
                    "ok": True,
                    "inputs": dict(
                        self.normal,
                        lead_request=active,
                        s1_request=active,
                        s2_request=active and t > 1,
                        pump1_running=active,
                        pump2_running=active and t > 1,
                    ),
                }
            )
        self.assertNotIn("pump_cycling", self.e.episodes.records)
        self.flush()
        self.assertEqual(self.e.episodes.records["pump_cycling"]["evidence"], [1, 1])
        self.assertEqual(len([text for text in self.personal() if "times in" in text]), 1)

    # Space starts beyond the burst window and advance a valid quiet interval without reminders.
    def test_daily_cycling_without_a_burst(self):
        running = dict(self.normal, lead_request=True, s1_request=True, pump1_running=True)
        self.c["reader_timeout_seconds"] = 1800
        for n in range(50):
            self.tick(n * 1700, self.normal)
            self.tick(n * 1700 + 1, running)
            self.assertEqual("pump_cycling" in self.e.s["alarms"], n == 49)
        last = 49 * 1700 + 1
        self.tick(last + 1, self.normal)
        for dt in range(1800, 86400, 1800):
            self.tick(last + dt, self.normal)
        self.tick(last + 86399, self.normal)
        self.assertIn("pump_cycling", self.e.s["alarms"])
        self.tick(last + 86400, self.normal)
        self.tick(last + 86460, self.normal)
        self.assertNotIn("pump_cycling", self.e.s["alarms"])
        self.assertEqual(sum("50 times in 24 hours" in text for text in self.personal()), 1)
        self.assertEqual(
            sum("pumps are no longer starting so often" in text for text in self.personal()), 1
        )

    # Ten reboots preserve one initial alert and the original 15/45-minute reminders.
    def test_ten_reboots_preserve_cadence(self):
        self.tick(0)
        for t in range(300, 3001, 300):
            self.clock.t = t
            self.reboot()
            self.tick(t)
        self.assertEqual(len(self.personal()), 3)
        self.assertEqual(sum("A septic tank is too full." in text for text in self.personal()), 1)
        self.assertEqual(self.e.s["alarms"]["high_water"]["reminders_sent"], 2)

    # Reboots cannot fabricate warnings in a healthy installation.
    def test_ten_healthy_reboots_stay_quiet(self):
        for t in range(0, 3300, 300):
            self.clock.t = t
            self.reboot()
            self.tick(t, self.normal)
        self.assertEqual(self.personal(), [])

    # Queue admission alone cannot suppress; an aggregate success survives a partial-failure batch.
    def test_unsent_and_partial_submission_favor_delivery(self):
        self.e.step({"ok": True, "inputs": self.high})
        self.reboot()
        self.tick(1)
        self.assertEqual(sum("A septic tank is too full." in x for x in self.personal()), 1)
        self.clock.t = 400
        self.e.step({"ok": True, "inputs": self.high})
        self.e.alarm("high_water", False, self.clock.time())
        self.e.send_reminders(self.clock.time(), 400)
        self.flush()
        self.clock.t = 401
        self.e.alarm("high_water", True, self.clock.time())
        self.flush(fail=self.phones[-1])
        self.clock.t = 402
        self.reboot()
        self.tick(402)
        self.assertEqual(sum("A septic tank is too full." in x for x in self.personal()), 2)

    # Corruption, a clock rollback or a role change cannot suppress a fresh urgent alert.
    def test_uncertain_records_favor_delivery(self):
        for kind in ("corrupt", "rollback", "role"):
            with self.subTest(kind=kind):
                self.tick(0)
                path = self.e.episodes.path
                if kind == "corrupt":
                    path.write_text("{torn")
                if kind == "rollback":
                    self.clock.origin -= 100
                if kind == "role":
                    record = json.loads(path.read_text())
                    record["payload"]["identity"] = ["other", "other"]
                    from core.counter_snapshots import checksum

                    record["crc32"] = checksum(record["payload"])
                    path.write_text(json.dumps(record))
                self.reboot()
                self.assertIsNotNone(self.e.episodes.error)
                self.log.clear()
                self.tick(0)
                self.assertEqual(sum("A septic tank is too full." in x for x in self.personal()), 1)
                path.unlink(missing_ok=True)
                self.reboot()
                self.log.clear()

    # Storage failure leaves the input path running and the next boot free to alert.
    def test_write_failure_favors_delivery_and_does_not_stop_polling(self):
        with patch.object(
            self.e.storage, "replace_durable", side_effect=OSError("disk unavailable")
        ):
            self.tick(0)
            self.assertIsNotNone(self.e.episodes.error)
            self.assertEqual(self.e.s["quality"], "good")
        self.reboot()
        self.tick(1)
        self.assertEqual(sum("A septic tank is too full." in x for x in self.personal()), 2)

    # A failed update must not leave an older receipt suppressing a new boot's warning.
    def test_failed_update_invalidates_older_saved_receipt(self):
        self.tick(0)
        self.assertTrue(self.e.episodes.path.exists())
        with patch.object(
            self.e.storage, "replace_durable", side_effect=OSError("full filesystem")
        ):
            self.tick(900)
        self.assertFalse(self.e.episodes.path.exists())
        self.reboot()
        self.tick(901)
        self.assertEqual(sum("A septic tank is too full." in x for x in self.personal()), 2)

    # Valid observations with a pump recorded OFF clear a persisted episode exactly once.
    def test_pump_off_clears_once_and_invalidates_the_older_receipt(self):
        name = "maintenance_pump1"
        now = self.clock.time()
        alarms = {
            name: {
                "since": now,
                "last_notice": now,
                "reminders_sent": 0,
                "next_reminder_at": now + 60,
                "notified": True,
                "evidence": None,
            }
        }
        episodes = self.e.episodes
        episodes.receipt([name], "raise", alarms)()
        episodes.flush()
        self.assertIn(name, json.loads(episodes.path.read_text())["payload"]["alarms"])
        old_receipt = episodes.receipt([name], "update", alarms)
        self.e.s["alarms"].update(copy.deepcopy(alarms))
        self.e.c["panel"]["pump_modes"]["pump1"] = "off"

        with patch.object(
            self.e.storage, "replace_durable", wraps=self.e.storage.replace_durable
        ) as replace:
            for second in range(1, 1001):
                self.tick(second, self.normal)
                episodes.flush()
            old_receipt()
            episodes.flush()
        self.assertEqual(self.e.s["quality"], "good")
        self.assertNotIn(name, self.e.s["alarms"])
        self.assertNotIn(name, json.loads(episodes.path.read_text())["payload"]["alarms"])
        self.assertEqual(sum(call.args[0] == episodes.path for call in replace.call_args_list), 1)

    # An absent stored episode still invalidates an older queued raise without a durable write.
    def test_absent_pump_episode_clear_invalidates_without_writing(self):
        name = "maintenance_pump1"
        now = self.clock.time()
        alarms = {
            name: {
                "since": now,
                "last_notice": now,
                "reminders_sent": 0,
                "next_reminder_at": now + 60,
                "notified": True,
                "evidence": None,
            }
        }
        episodes = self.e.episodes
        old_receipt = episodes.receipt([name], "raise", alarms)
        self.e.c["panel"]["pump_modes"]["pump1"] = "off"
        self.tick(1, self.normal)
        old_receipt()
        episodes.flush()
        self.assertNotIn(name, episodes.records)
        self.assertFalse(episodes.path.exists())

    # Downtime may make one reminder due, never every missed reminder.
    def test_long_downtime_sends_one_current_reminder(self):
        self.tick(0)
        self.log.clear()
        self.clock.t = 86400
        self.reboot()
        self.tick(86400)
        self.assertEqual(len(self.personal()), 1)
        self.assertIn("Please make sure someone has called the plumber", self.personal()[0])
        self.tick(86401)
        self.assertEqual(len(self.personal()), 1)

    # A muted high-water recovery must clear the live and durable episode without sending.
    def test_muted_recovery_stays_cleared_after_reboot(self):
        self.e.subscriptions.set_administrator(self.phones[1], True)
        self.tick(0)
        self.assertIn("high_water", self.e.episodes.records)
        self.e.receive_sms(self.phones[1], "TEXTS OFF")
        self.log.clear()
        for t in range(1, 303):
            self.tick(t, self.normal)
        self.e.messaging_progress()
        self.assertNotIn("high_water", self.e.s["alarms"])
        self.reboot()
        self.assertNotIn("high_water", self.e.episodes.records)
        self.e.receive_sms(self.phones[1], "TEXTS ON")
        self.tick(303, self.normal)
        self.assertFalse(self.personal())

    # Recovery must be freshly qualified after restart and not repeated by later boots.
    def test_reboot_restarts_recovery_wait_without_new_initial(self):
        self.tick(0)
        self.tick(1, self.normal)
        self.tick(61, self.normal)
        self.clock.t = 200
        self.reboot()
        self.tick(200, self.normal)
        for t in range(201, 500):
            self.tick(t, self.normal)
        self.assertNotIn(RECOVERED, self.personal())
        for t in range(500, 561):
            self.tick(t, self.normal)
        self.assertEqual(self.personal().count(RECOVERED), 1)
        self.reboot()
        self.tick(561, self.normal)
        self.assertEqual(len(self.personal()), 2)

    # Local queued pump notices and new pump/clear messages yield to high water.
    def test_high_water_covers_pump_notices_and_keeps_diagnostics(self):
        now = self.clock.time()
        self.e.alarm("pump1_long_run", True, now)
        self.e.alarm("high_water", True, now)
        self.e.alarm("pump2_long_run", True, now)
        self.flush()
        self.assertEqual(len(self.personal()), 1)
        self.assertIn("pump2_long_run", self.e.s["alarms"])
        self.clock.t = 3600
        self.e.send_reminders(self.clock.time(), 3600)
        self.flush()
        self.assertEqual(len(self.personal()), 2)
        self.e.alarm("pump1_long_run", False, self.clock.time())
        self.e.alarm("pump2_long_run", False, self.clock.time())
        self.flush()
        self.assertEqual(len(self.personal()), 2)

    # A warning before high water still reaches people, followed by immediate escalation.
    def test_delivered_pump_warning_does_not_delay_urgent_escalation(self):
        self.e.alarm("pump1_long_run", True, self.clock.time())
        self.e.send_reminders(self.clock.time() + 30, 30)
        self.flush()
        self.e.alarm("high_water", True, self.clock.time())
        self.flush()
        self.assertEqual(len(self.personal()), 2)
        self.assertIn("A septic tank is too full.", self.personal()[-1])

    # A remaining pump problem is folded into recovery, followed by normal reminders.
    def test_remaining_pump_problem_is_one_recovery_with_action(self):
        self.e.step({"ok": True, "inputs": self.normal})
        self.e.alarm("high_water", True, self.clock.time())
        self.e.alarm("pump1_long_run", True, self.clock.time())
        self.e.send_reminders(self.clock.time() + 30, 30)
        self.flush()

        def long_run(*args):
            """Keep reporting the pump fault while the water readings qualify and settle."""
            self.e.alarm("pump1_long_run", True, self.clock.time())

        with patch.object(self.e, "_observe_pumps", side_effect=long_run):
            for t in range(1, 361):
                self.tick(t, self.normal)
        self.assertEqual(len(self.personal()), 2)
        self.assertIn("arrange for a plumber to check the pumps", self.personal()[-1])
        self.e.send_reminders(self.clock.time(), 360)
        self.flush()
        self.assertEqual(len(self.personal()), 2)
        self.clock.t = 3960
        self.e.send_reminders(self.clock.time(), 3960)
        self.flush()
        self.assertEqual(len(self.personal()), 3)

    # A relay tail after the float drops cannot start another household warning.
    def test_panel_relay_tail_is_covered_through_recovery(self):
        for t in range(381):
            inputs = {**(self.high if 10 <= t < 20 else self.normal), "panel_alarm": 10 <= t < 21}
            self.tick(t, inputs)
            if 10 <= t < 320:
                self.assertEqual(len(self.personal()), 1)
        self.assertEqual(len(self.personal()), 2)
        self.assertEqual(self.personal()[-1], RECOVERED)
        self.assertEqual(self.e.s["panel_alarm"]["count"], 1)
        self.assertEqual(self.e.s["panel_alarm"]["seconds"], 10)

    # A lasting panel alarm becomes one explicit post-high-water warning, then reminders.
    def test_persistent_panel_alarm_warns_after_high_water(self):
        for t in range(3981):
            self.tick(t, {**(self.high if 10 <= t < 20 else self.normal), "panel_alarm": t >= 10})
            if 10 <= t < 320:
                self.assertEqual(len(self.personal()), 1)
            if t == 380:
                self.assertEqual(len(self.personal()), 2)
                self.assertIn("The septic system needs a plumber's attention.", self.personal()[-1])
                self.assertNotIn(RECOVERED, self.personal())
        self.assertEqual(len(self.personal()), 3)
        self.tick(3981, {**self.normal, "panel_alarm": False})
        self.tick(4041, self.normal)
        self.assertEqual(len(self.personal()), 4)
        self.assertEqual(
            self.personal()[-1], "The alarm on the Lift Station control panel has stopped."
        )

    # A known panel warning never falsely ends when a high-water warning begins.
    def test_prior_panel_alarm_is_covered_without_false_clear(self):
        for t in range(411):
            self.tick(t, {**(self.high if 40 <= t < 50 else self.normal), "panel_alarm": t >= 5})
        self.assertEqual(len(self.personal()), 3)
        self.assertNotIn("The panel alarm has ended.", self.personal())
        self.assertIn("The septic system needs a plumber's attention", self.personal()[-1])

    # Reboot preserves coverage and starts fresh qualification rather than replaying warnings.
    def test_panel_coverage_survives_reboot_during_recovery(self):
        for t in range(461):
            if t == 100:
                self.reboot()
            self.tick(t, {**(self.high if 10 <= t < 20 else self.normal), "panel_alarm": t >= 10})
            if 10 <= t < 400:
                self.assertEqual(len(self.personal()), 1)
        self.assertEqual(len(self.personal()), 2)
        self.assertIn("The septic system needs a plumber's attention", self.personal()[-1])

    def test_reminder_receipt_cannot_cross_episodes(self):
        """Keep a late SMS success from acknowledging a replacement at the same wall time."""
        self.tick(1)
        engine = self.e
        now = self.clock.time()
        with patch.object(engine, "sms", return_value=True) as send:
            engine.notice(["high_water"], "remind", now, "Reminder")
            submitted = send.call_args.kwargs["on_submitted"]
            entered, release = Event(), Event()
            original = engine.reminder_policy.submitted

            def hold_update(*args):
                """Pause after the episode check and before creating the durable receipt."""
                entered.set()
                self.assertTrue(release.wait(5))
                original(*args)

            with (
                ThreadPoolExecutor(1) as pool,
                patch.object(engine.reminder_policy, "submitted", side_effect=hold_update),
            ):
                task = pool.submit(submitted)
                try:
                    self.assertTrue(entered.wait(3))
                    if engine.lock.acquire(blocking=False):
                        engine.lock.release()
                        self.fail("A poll could replace the alarm during reminder submission")
                finally:
                    release.set()
                task.result(timeout=3)

            with engine.lock:
                engine.alarm("high_water", False, now)
                engine.episodes.close(["high_water"])
                engine.alarm("high_water", True, now)
                engine.notice(["high_water"], "raise", now, "New warning")
                new_receipt = send.call_args.kwargs["on_submitted"]
                current = engine.s["alarms"]["high_water"]
            submitted()
            self.assertNotIn("repeat_count", current)
            self.assertFalse(engine.episodes.reported("high_water", current))
            new_receipt()
            self.assertTrue(engine.episodes.reported("high_water", current))

    # A late callback for an old episode cannot overwrite newer notification state.
    def test_old_receipt_cannot_resurrect_cleared_episode(self):
        self.e.alarm("high_water", True, self.clock.time())
        before = copy.deepcopy(self.e.s["alarms"])
        receipt = self.e.episodes.receipt(["high_water"], "raise", before)
        self.e.episodes.receipt(["high_water"], "clear", {})()
        receipt()
        self.e.episodes.flush()
        self.reboot()
        self.assertNotIn("high_water", self.e.s["alarms"])

    # Restarting an accumulated-demand observer cannot fabricate a pump recovery.
    def test_resumed_demand_warning_needs_actual_clear_evidence(self):
        self.e.s["pumping_recovery_evidence"] = {"kind": 0, "seconds": 86400}
        self.e.alarm("pumping_recovery", True, self.clock.time())
        self.clock.t = 30
        self.e.send_reminders(self.clock.time(), 30)
        self.flush()
        self.reboot()
        self.log.clear()
        # Neither a missing reading nor a confirmed demand proves recovery.
        self.tick(31, {**self.normal, "stop_float": True, "lead_float": True})
        self.assertEqual(self.e.s["quality"], "unknown")
        self.assertIn("pumping_recovery", self.e.s["alarms"])
        self.tick(32, {**self.normal, "lead_request": True, "s1_request": True})
        self.assertEqual(self.e.s["quality"], "good")
        self.assertIn("pumping_recovery", self.e.s["alarms"])
        self.assertEqual(self.personal(), [])
        for t in range(33, 395):
            self.tick(t, self.normal)
        self.assertNotIn("pumping_recovery", self.e.s["alarms"])
        self.assertEqual(len(self.personal()), 1)

    # No input-loop flash I/O; a complete incident writes only notification transitions.
    def test_writes_follow_submissions_not_input_polls(self):
        writes = []
        original = self.e.storage.replace_durable

        def write(path, text):
            if path.name == "alert-episodes.json":
                writes.append(len(text.encode()))
            return original(path, text)

        with patch.object(self.e.storage, "replace_durable", side_effect=write):
            self.e.step({"ok": True, "inputs": self.high})
            self.assertEqual(writes, [])
            self.flush()
            for t in range(1, 11):
                self.tick(t)
        self.assertEqual(len(writes), 1)
        self.assertLess(writes[0], 16384)
