"""Admin review uses only the station's observed inputs and ordinary delivery path."""

import copy
from unittest.mock import patch
from tests.delivery_fixture import DeliveryRace, PairedDelivery, StandaloneDelivery
from tests.observations import sample, sand
from tests.station_fixture import A, B, OTHER, OWNER, StationPair
from core.station_link import STATUS_CLEAR_OPERATION, packets

MISMATCH = "pump_response_mismatch"
CALL = {"lead_request": True, "s1_request": True}
RESUME = "NORMAL WATER USE"


class StatusClear(StandaloneDelivery, DeliveryRace):
    def setUp(self):
        """Keep one administrator and three ordinary recipients in a private installation."""
        super().setUp()
        self.e.control = self.controller()
        self.owner, self.neighbor = self.phones[:2]
        self.e.subscriptions.set_administrator(self.owner, True)
        self.log.clear()

    def read(self, t, **inputs):
        """Update the observation before allowing any queued text to leave."""
        self.clock.t = t
        self.e.step(sample(**inputs))

    def mismatch(self, **inputs):
        """Raise and deliver one genuine pump response warning."""
        for second in range(37):
            self.read(second, **(inputs or CALL))
            self.flush()
        self.assertIn(MISMATCH, self.e.episodes.records)

    def review(self):
        """Exercise the actual incoming command, including the permission check."""
        return self.e.receive_sms(self.owner, "STATUS CLEAR")

    def messages(self):
        """Include only texts for a household that did not request the review."""
        self.flush()
        return [body for number, body in self.log if number == self.neighbor]

    def test_both_starts_required_then_review_ends_only_this_episode(self):
        """No drawdown is needed for human review of a missed electrical start."""
        self.mismatch()
        self.read(37, **CALL, pump2_running=True)
        self.read(38, lead_request=True)
        reply = self.review()
        self.assertIn("The monitor needs to see Pump 1 start", reply)
        self.assertIn("text STATUS CLEAR again", reply)
        self.assertIn(MISMATCH, self.e.s["alarms"])
        self.read(39, **CALL, pump1_running=True)
        before = copy.deepcopy(self.e.s["pumps"])
        self.assertIn("permission", self.e.receive_sms(self.neighbor, "STATUS CLEAR"))
        self.e.clear_past_problems()
        self.assertIn(MISMATCH, self.e.s["alarms"])
        self.assertIn("Cleared by administrator", self.review())
        self.assertEqual(before, self.e.s["pumps"])
        self.assertNotIn(MISMATCH, self.e.s["alarms"])
        self.assertNotIn(MISMATCH, self.e.episodes.records)
        self.assertIn("Cleared by administrator", self.e.receive_sms(self.owner, "LOG S"))
        self.review()
        self.assertEqual(sum(RESUME in t for t in self.messages()), 1)
        self.assertFalse(any("PUMP UPDATE" in t for t in self.messages()))
        self.reboot()
        self.read(40)
        self.assertNotIn(MISMATCH, self.e.s["alarms"])
        for t in range(41, 78):
            self.read(t, **CALL)
        self.assertIn(MISMATCH, self.e.s["alarms"])
        self.assertEqual(sum("didn't start" in t for t in self.messages()), 2)

    def test_identified_start_and_concurrent_high_water(self):
        """Clearing an answered request cannot lift a separate water warning."""
        self.mismatch(**CALL, s2_request=True, pump1_running=True)
        self.read(
            37, **CALL, s2_request=True, high_water=True, pump1_running=True, pump2_running=True
        )
        self.flush()
        reply = self.review()
        self.assertIn("Cleared by administrator", reply)
        self.assertIn("STOP WATER USE", reply)
        self.assertIn("high_water", self.e.s["alarms"])
        self.assertFalse(any(RESUME in t for t in self.messages()))

    def test_unexpected_operation_must_stop(self):
        """An idle observation can resolve unexpected operation but cannot prove a start."""
        self.mismatch(pump1_running=True)
        self.review()
        self.assertIn(MISMATCH, self.e.s["alarms"])
        self.read(37)
        self.assertIn("Cleared by administrator", self.review())

    def test_wrong_motor_needs_correct_response(self):
        """The OFF motor stopping alone cannot establish that the right pump started."""
        self.e.receive_sms(self.owner, "PUMP 1 OFF")
        self.mismatch(**CALL, pump1_running=True)
        self.read(37)
        self.review()
        self.assertIn(MISMATCH, self.e.s["alarms"])
        self.read(38, **CALL, pump2_running=True)
        self.assertIn("Cleared by administrator", self.review())
        self.assertFalse(any("keeping up" in t for t in self.messages()))

    def test_gap_and_old_readings_do_not_supply_start_evidence(self):
        """A new baseline with a motor already running is not a witnessed restart."""
        self.mismatch()
        self.read(37, **CALL, pump1_running=True)
        self.read(38, **CALL, pump2_running=True)
        self.clock.t = 46
        self.assertIn("unavailable", self.review())
        self.e.step({"ok": False})
        self.assertIn("unavailable", self.review())
        self.read(47, **CALL, pump1_running=True)
        self.read(48, **CALL, pump2_running=True)
        self.assertIn("Pump 1", self.review())
        self.assertIn(MISMATCH, self.e.s["alarms"])

    def test_idle_review_rearms_streak_but_retains_unmet_demand(self):
        """A new PUMP CHECK needs new starts. Lead time must survive the review."""
        self.c["pumping_watch"].update(same_pump_seconds=4, same_pump_starts=2)
        for t in range(7):
            on = t in (1, 5)
            self.read(t, lead_request=True, s1_request=on, pump2_running=on)
        self.assertIn("pump1_idle", self.e.s["alarms"])
        self.flush()
        self.assertIn("Cleared by administrator", self.review())
        self.assertEqual(self.e.pumping_watch.demand_since, 0)
        self.read(7, lead_request=True)
        self.assertNotIn("pump1_idle", self.e.s["alarms"])
        for t in range(8, 14):
            on = t in (8, 12)
            self.read(t, lead_request=True, s1_request=on, pump2_running=on)
        self.assertIn("pump1_idle", self.e.s["alarms"])
        self.assertFalse(any(RESUME in t for t in self.messages()))

    def test_discharge_requires_idle_normal_level_and_no_unresolved_problem(self):
        """A reviewed maintenance advisory must never produce an observed repair message."""
        self.read(0, lead_request=True)
        self.e.alarm("maintenance_pump1", True, self.clock.time())
        self.read(1, lead_request=True)
        self.flush()
        self.review()
        self.assertIn("maintenance_pump1", self.e.s["alarms"])
        self.read(2, panel_alarm=True)
        self.review()
        self.assertIn("maintenance_pump1", self.e.s["alarms"])
        self.read(3)
        self.assertIn("Cleared by administrator", self.review())
        self.read(4)
        self.assertNotIn("maintenance_pump1", self.e.s["alarms"])
        self.assertFalse(any("helping lower" in t or RESUME in t for t in self.messages()))

    def test_cycling_quiet_boundary_keeps_rolling_history(self):
        """Four rapid starts, ten quiet minutes, then another breach based on retained starts."""
        for t in range(608):
            on = t in (1, 3, 5, 7)
            self.read(t, lead_request=on, s1_request=on, pump1_running=on)
            if t == 606:
                self.assertIn("ten minutes", self.review())
                self.assertIn("pump_cycling", self.e.s["alarms"])
        self.assertIn("Cleared by administrator", self.review())
        self.assertEqual(list(self.e.cycling.starts[0]), [1, 3, 5, 7])
        self.assertNotIn("pump_cycling", self.e.s["alarms"])
        for t in range(608, 700):
            on = not t % 2
            self.read(t, lead_request=on, s1_request=on, pump1_running=on)
        self.assertEqual(self.e.s["alarms"]["pump_cycling"]["evidence"], [2, 0])

    def test_well_reminder_needs_qualified_recovery_and_powered_reading(self):
        """A missing or unpowered trip signal cannot stand in for a powered, inactive one."""
        self.read(0, **self.high, shunt_trip_voltage=True)
        for t in range(1, 301):
            self.read(t, shunt_trip_voltage=False)
        self.review()
        self.assertIn("high_water", self.e.s["alarms"])
        self.read(301)
        self.review()
        self.assertNotIn("high_water", self.e.s["alarms"])
        self.assertTrue(self.e.s["high_water_condition"]["well_trip"])
        self.read(302, control_power_ok=False, auto_supply=False, shunt_trip_voltage=False)
        self.review()
        self.assertTrue(self.e.s["high_water_condition"]["well_trip"])
        self.read(303, shunt_trip_voltage=False)
        self.review()
        self.assertIsNone(self.e.s["high_water_condition"])

    def test_other_warnings_preserved_with_receipts_and_deadlines(self):
        """No administrative reset of water, electrical, timing, sensor or health alarms."""
        self.read(0)
        for name in (
            "high_water",
            "lag_float",
            "lag_check",
            "control_power_failure",
            "automatic_supply_failure",
            "panel_alarm",
            "float_sequence",
            "redundant_off_low_level",
            "pump1_long_run",
            "pump2_long_run",
            "pumping_recovery",
            "frequent_lag_float",
            "counter_snapshot_failure",
            "input_communication_failure",
            "unknown_warning",
        ):
            self.e.alarm(name, True, self.clock.time())
        before = copy.deepcopy(self.e.s["alarms"])
        self.review()
        self.assertEqual(before, self.e.s["alarms"])

    def single_pump(self):
        """Reproduce the reported OFF arrangement without a hidden simulator water level."""
        self.mismatch()
        self.read(37, lead_request=True)
        self.e.receive_sms(self.owner, "PUMP 1 OFF")
        self.flush()
        self.read(38, lead_request=True)
        self.read(39, **CALL, pump2_running=True)
        self.review()
        self.assertIn(MISMATCH, self.e.s["alarms"])
        self.flush()
        self.read(40)
        self.read(100)

    def test_single_pump_automatic_without_command(self):
        """An approved OFF setting needs a real response and exclusive drop before relief."""
        self.mismatch()
        self.e.receive_sms(self.owner, "PUMP 1 OFF")
        self.read(37, lead_request=True)
        self.read(38, **CALL, pump2_running=True)
        self.read(39, lead_request=True)
        self.assertFalse(any(RESUME in t for t in self.messages()))
        self.read(40, **CALL, pump2_running=True)
        self.read(41)
        self.read(100)
        self.assertFalse(any(RESUME in t for t in self.messages()))
        self.read(101)
        texts = [t for t in self.messages() if RESUME in t]
        self.assertEqual(len(texts), 1)
        self.assertIn("Pump 2 is keeping up. Pump 1 is recorded as OFF.", texts[0])
        self.assertNotIn("Cleared by administrator", self.e.receive_sms(self.owner, "LOG S"))
        self.assertNotIn(MISMATCH, self.e.episodes.records)

    def test_setting_change_overtakes_queued_permission(self):
        """A claim about a particular pump cannot survive a switch change."""
        self.single_pump()
        self.e.receive_sms(self.owner, "PUMP 1 AUTO")
        self.assertFalse(any(RESUME in t for t in self.messages()))

    def test_new_warning_overtakes_prepared_release(self):
        """Interrupt the real sender between text preparation and commitment."""
        self.single_pump()
        record = next(r for _, _, r in self.e.messages.pending if RESUME in r["message"])
        sent = self.between_validation_and_commit(
            self.e, record, lambda: self.read(101, high_water=True)
        )
        self.assertEqual(sent, [])
        self.assertFalse(any(RESUME in t for t in self.messages()))
        self.assertTrue(any("STOP WATER USE" in t for t in self.messages()))

    def test_later_outage_supersedes_release_even_after_power_returns(self):
        """An outage that has already ended still retires the old normal-use text."""
        self.single_pump()
        self.read(101, control_power_ok=False, auto_supply=False)
        self.read(102)
        self.assertFalse(any(RESUME in t for t in self.messages()))

    def test_review_overtakes_queued_advisory(self):
        """Cancel an unsupported advisory even if its body has already been prepared."""
        self.read(0)
        self.e.alarm("maintenance_pump2", True, self.clock.time())
        self.read(30)
        record = next(
            r for _, _, r in self.e.messages.pending if "moving too little" in r["message"]
        )
        self.assertEqual(self.between_validation_and_commit(self.e, record, self.review), [])
        self.assertNotIn("maintenance_pump2", self.e.s["alarms"])
        self.assertFalse(any("moving too little" in t for t in self.messages()))
        self.assertNotIn("maintenance_pump2", self.e.episodes.records)


class SystemReview(StationPair):
    def setUp(self):
        """Leave an eligible warning at each station and an administrator on both lists."""
        super().setUp()
        self.connect()
        for engine in self.engines:
            engine.outbox.clear()
            engine.alarm("maintenance_pump1", True, engine.clock.time())

    def results(self, engine):
        """Exclude partner frames and progress messages from the private result."""
        return [
            item["message"]
            for item in engine.outbox
            if item["recipient"] == OWNER and item["kind"] == "normal"
        ]

    def check_both(self, requester):
        """Run actual frames, including the replica's independent permission check."""
        self.assertEqual(requester.receive_sms(OWNER, "STaTuS CLEAR"), "")
        self.flush()
        for engine in self.engines:
            self.assertFalse(engine.s["alarms"])
            self.assertIsNone(engine.s["last_abnormal"])
            self.assertTrue(engine.problem_details.records[-1].dismissed)
            self.assertFalse(any(item["recipient"] == OTHER for item in engine.outbox))
            if engine is not requester:
                self.assertFalse(self.results(engine))
        (text,) = self.results(requester)
        self.assertIn("Lift Station\n", text)
        self.assertIn("Sand Filter\n", text)
        self.assertEqual(text.count("Cleared by administrator"), 2)
        self.assertNotIn(RESUME, text)

    def test_from_lift(self):
        """Lift can request both reviews."""
        self.check_both(self.a)

    def test_from_sand(self):
        """Sand Filter can initiate the same operation without owning the subscriber list."""
        self.check_both(self.b)

    def test_high_water_stays_active(self):
        """The peer makes its own decision and retains a current STOP."""
        self.read_panel(self.b, high_water=True)
        self.a.receive_sms(OWNER, "STATUS CLEAR")
        self.flush()
        self.assertFalse(self.a.s["alarms"])
        self.assertIn("high_water", self.b.s["alarms"])
        self.assertIn("STOP WATER USE", self.results(self.a)[-1].split("Sand Filter\n")[-1])

    def test_both_permissions(self):
        """A denial here prevents forwarding. A denial there leaves the remote warning alone."""
        self.assertIn("permission", self.a.receive_sms(OTHER, "STATUS CLEAR"))
        self.assertFalse(self.a.station_link.report_requests)
        self.assertTrue(all(e.s["alarms"] for e in self.engines))
        self.b.subscriptions.save({})
        self.a.receive_sms(OWNER, "STATUS CLEAR")
        self.flush()
        self.assertFalse(self.a.s["alarms"])
        self.assertIn("maintenance_pump1", self.b.s["alarms"])
        self.assertIn("permission", self.results(self.a)[-1].split("Sand Filter\n")[-1])

    def test_missing_reply_then_manual_retry(self):
        """Report uncertainty once. Only a new command initiates a later review."""
        self.b.receive_sms(OWNER, "STATUS CLEAR")
        self.flush(drop_ack=True)
        self.mono.return_value += 31
        self.b.station_link.poll()
        self.flush()
        (text,) = self.results(self.b)
        self.assertIn("Lift Station\nClearing not confirmed", text)
        self.assertIn("Try STATUS CLEAR again later", text)
        self.assertFalse(self.b.s["alarms"])
        self.assertIn("maintenance_pump1", self.a.s["alarms"])
        self.assertFalse(self.b.station_link.report_requests)
        self.assertFalse(self.b.station_link.outage_notified)
        self.read_panel(self.a)
        self.read_panel(self.b)
        self.b.receive_sms(OWNER, "STATUS CLEAR")
        self.flush()
        self.assertNotIn("maintenance_pump1", self.a.s["alarms"])
        self.assertIn("Cleared by administrator", self.results(self.b)[-1])
        self.assertNotIn("not confirmed", self.results(self.b)[-1])

    def test_busy_then_duplicate(self):
        """A conflicting request changes nothing. A duplicate cannot review a new warning."""
        self.a.receive_sms(OWNER, "LOG")
        self.assertIn("busy", self.a.receive_sms(OWNER, "STATUS CLEAR"))
        self.assertIn("maintenance_pump1", self.a.s["alarms"])
        self.flush()
        self.a.receive_sms(OWNER, "STATUS CLEAR")
        self.a.alarm("maintenance_pump2", True, self.a.clock.time())
        self.a.receive_sms(OWNER, "STATUS CLEAR")
        self.flush()
        self.assertIn("maintenance_pump2", self.a.s["alarms"])
        self.assertEqual(self.results(self.a)[-1].count("Cleared by administrator"), 2)

    def test_lost_ack_and_late_delivery(self):
        """The peer may already have acted. A late acknowledgment cannot finish a new request."""
        self.a.receive_sms(OWNER, "STATUS CLEAR")
        link = self.a.station_link
        original = link.report_requests[OWNER]["id"]
        with patch.object(self.b.station_link, "emit"):
            self.flush()
        self.assertFalse(self.b.s["alarms"])
        receipt = self.b.station_link.completed[original]
        self.mono.return_value += 31
        link.poll()
        self.assertIn("Clearing not confirmed", self.results(self.a)[-1])
        self.a.receive_sms(OWNER, "STATUS CLEAR")
        for frame in packets("000000123458", receipt):
            self.a.receive_sms(B, frame)
        self.assertIn(OWNER, link.report_requests)
        self.flush()
        self.assertEqual(len(self.results(self.a)), 2)
        self.assertNotIn("not confirmed", self.results(self.a)[-1])

    def test_wrong_reply_cannot_confirm(self):
        """A different operation, even with the right transfer ID, cannot confirm a review."""
        self.a.receive_sms(OWNER, "STATUS CLEAR")
        request = self.a.station_link.report_requests[OWNER]
        ack = {"kind": "ack", "reply": request["id"], "operation": "problem:clear", "text": "OK"}
        for frame in packets("000000123456", ack):
            self.a.receive_sms(B, frame)
        self.assertIn("Clearing not confirmed", self.results(self.a)[-1])
        self.assertNotIn("OK", self.results(self.a)[-1])

    def test_disabled_peer(self):
        """Report a configured but disabled peer immediately, without erasing its warning."""
        self.a.station_link.service = "disabled"
        self.a.receive_sms(OWNER, "STATUS CLEAR")
        self.assertIn("Sand Filter\nClearing not confirmed", self.results(self.a)[-1])
        self.assertFalse(self.a.s["alarms"])
        self.assertTrue(self.b.s["alarms"])

    def test_no_transfer_slot(self):
        """An unsuccessful send must return the local result without waiting or retrying."""
        link = self.a.station_link
        for _ in range(8):
            self.assertTrue(link.start("status", link.exchange()))
        self.a.receive_sms(OWNER, "STATUS CLEAR")
        (result,) = self.results(self.a)
        self.assertIn("Cleared by administrator", result)
        self.assertIn("Sand Filter\nClearing not confirmed", result)
        self.assertFalse(link.report_requests)
        self.flush()
        self.assertTrue(self.b.s["alarms"])

    def test_malformed_ack_cannot_confirm(self):
        """Ignore bogus success with unrelated fields until a genuine result arrives."""
        self.a.receive_sms(OWNER, "STATUS CLEAR")
        link = self.a.station_link
        ack = {
            "kind": "ack",
            "reply": link.report_requests[OWNER]["id"],
            "operation": STATUS_CLEAR_OPERATION,
            "text": "OK",
            "result": 0,
        }
        for frame in packets("000000123459", ack):
            self.a.receive_sms(B, frame)
        self.assertFalse(self.results(self.a))
        self.flush()
        self.assertEqual(self.results(self.a)[-1].count("Cleared by administrator"), 2)

    def test_received_command_validation_and_replay(self):
        """Reject extra fields and unknown senders. Duplicate frames replay only the receipt."""
        payload = {"kind": "status", "operation": STATUS_CLEAR_OPERATION, "text": OWNER}
        for frame in packets("000000123456", dict(payload, diagnostic_only=True)):
            self.b.receive_sms(A, frame)
        wire = packets("000000123457", payload)
        for frame in wire:
            self.b.receive_sms(OTHER, frame)
        self.assertTrue(self.b.s["alarms"])
        with patch.object(self.b, "review_status", wraps=self.b.review_status) as review:
            for _ in range(2):
                for frame in wire:
                    self.b.receive_sms(A, frame)
            review.assert_called_once_with()


class PairedClear(PairedDelivery):
    def sand_release(self, *, missing_peer=False):
        """Sand Filter uses its own Stop evidence and sends the result through Lift Station."""
        self.b.c["panel"]["pump_modes"]["pump2"] = "off"
        for t in range(1, 40):
            self.clock.t = t
            self.a.step(sample())
            self.b.step(sand(**CALL, stop_supply=True, pump1_running=t == 39))
            self.flush()
        self.assertIn(MISMATCH, self.b.episodes.records)
        self.b.station_link.start("status", self.b.station_link.exchange())
        self.flush()
        self.clock.t = 40
        self.a.step(sample())
        if missing_peer:
            self.b.station_link.remote = None
        self.b.step(sand())
        self.clock.t = 100
        self.a.step(sample())
        self.b.step(sand())

    def test_other_station_can_forward_permission(self):
        """Verify named equipment and station heading on the actual paired transport."""
        self.sand_release()
        self.flush()
        messages = [msg for msg in self.delivered if RESUME in msg]
        self.assertEqual(len(messages), 1, self.delivered)
        self.assertIn("Sand Filter", messages[0])
        self.assertIn("Pump 1 is keeping up", messages[0])

    def test_refresh_before_relaying_release(self):
        """An empty peer cache permits a release only after a successful fresh exchange."""
        self.sand_release(missing_peer=True)
        self.flush()
        for t in range(101, 105):
            self.tick(t)
        self.assertEqual(sum(RESUME in msg for msg in self.delivered), 1, self.delivered)

    def test_lift_warning_blocks_sand_permission(self):
        """A local restriction that the other monitor has not heard about still takes priority."""
        self.sand_release()
        self.a.step(sample(high_water=True))
        self.flush()
        self.assertFalse(any(RESUME in msg for msg in self.delivered))

    def test_cannot_verify_peer(self):
        """A bad peer observation cannot authorize a relayed or direct fallback release."""
        self.sand_release()
        self.a.step({"ok": False})
        self.flush()
        self.assertFalse(any(RESUME in msg for msg in self.delivered))
