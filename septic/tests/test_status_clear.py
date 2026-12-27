"""Admin review uses only the station's observed inputs and ordinary delivery path."""

import copy
from tests.delivery_fixture import DeliveryRace, PairedDelivery, StandaloneDelivery
from tests.observations import sample, sand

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
