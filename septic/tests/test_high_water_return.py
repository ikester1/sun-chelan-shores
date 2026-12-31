"""A rising alarm during recovery must change the instructions delivered to subscribers."""

from unittest.mock import patch

from core.monitoring_engine import Engine
from core.sms_text import HIGH_FELL
from targets.simulator.simulate import simulation_action
from tests.delivery_fixture import DeliveryRace, PairedDelivery, StandaloneDelivery
from tests.observations import sample, sand
from tests.simulator_fixture import SimulatorPair


class SimulatorHighWater(SimulatorPair):
    def check_return(self, index: int) -> None:
        """Use only the simulator presets and the subscriber's delivered messages."""
        lift, _ = self.pair.stations
        for station in self.pair.stations:
            station.engine.subscriptions.command("+12065550101", "SUBSCRIBE Morgan")
            station.engine.subscriptions.command("+12065550101", "UPDATES OFF")
        source = self.pair.stations[index].c["reader"]["input_file"]
        name = ("Lift Station", "Sand Filter")[index]
        expected = []
        for scenario, action in (
            ("high", "STOP"),
            ("lag", ""),
            ("high", "STOP"),
            ("high", ""),
        ):
            simulation_action(source, scenario=scenario)
            self.step(1)
            self.step(1)
            if scenario == "lag":
                for _ in range(60):
                    self.step(1)
            if action:
                expected.insert(0, action + " WATER USE")
            texts = [
                row["message"].splitlines()[1]
                for row in lift.phone_snapshot()["messages"]
                if name in row["message"] and "WATER USE" in row["message"]
            ]
            self.assertEqual(texts, expected)

    def test_lift_phone(self):
        """A renewed local warning arrives on the same observation."""
        self.check_return(0)

    def test_sand_filter_phone(self):
        """The actual relay to Lift must deliver the new Sand Filter instruction."""
        self.check_return(1)


class PendingWaterReturn(StandaloneDelivery, DeliveryRace):
    """Drive the actual acquisition filter through a delivery deadline."""

    engine_type = Engine

    def begin_recovery(self, full: bool) -> None:
        """Return below Lag at second 3 and wait until just before the text is due."""
        self.tick(0)
        self.tick(1)
        self.log.clear()
        self.low = dict(self.normal, lead_request=not full)
        for second in range(2, 363):
            self.tick(second, self.low)
        self.assertFalse(self.log)

    def queue_recovery(self, full: bool) -> dict:
        """Keep the sender idle at the second 363 delivery deadline."""
        self.begin_recovery(full)
        self.clock.t = 363
        self.e.step({"ok": True, "inputs": self.low})
        return self.e.messages.pending[0][2]

    def interrupt_send(self, full: bool) -> None:
        """One contrary poll at commit must hold every recipient without losing the batch."""
        record = self.queue_recovery(full)

        def first_high() -> None:
            """The sender has already checked the earlier clear reading."""
            self.clock.t = 364
            self.e.step({"ok": True, "inputs": self.high})

        self.assertFalse(self.between_validation_and_commit(self.e, record, first_high))
        self.flush()
        self.assertFalse(self.log)
        self.tick(365, self.low)
        self.assertCountEqual([number for number, _ in self.log], self.phones)
        self.assertIn("NORMAL" if full else HIGH_FELL, self.personal()[0])

    def test_normal_at_commit(self) -> None:
        """Revalidate full clearance under the state lock."""
        self.interrupt_send(True)

    def test_confirmed_lead_at_commit(self) -> None:
        """A new dose between preparation and submission invalidates every queued all-clear."""
        record = self.queue_recovery(True)

        def start_dose() -> None:
            """Confirm the new request while the sender is out of the engine lock."""
            for t in (364, 365):
                self.clock.t = t
                self.e.step(sample(lead_request=True, s1_request=True, pump1_running=True))

        self.assertFalse(self.between_validation_and_commit(self.e, record, start_dose))
        self.flush()
        self.assertFalse(self.log)
        self.assertEqual(self.e.messages.preparation_failures, 0)

    def test_essential_at_commit(self) -> None:
        """Revalidate relief under the state lock even with continued Lead demand."""
        self.interrupt_send(False)

    def test_confirmed_return_overrides_queued_recovery(self) -> None:
        """A second high supersedes the waiting permission before it reaches any phone."""
        self.queue_recovery(True)
        self.tick(364)
        self.assertFalse(self.log)
        self.tick(365)
        self.assertCountEqual([number for number, _ in self.log], self.phones)
        self.assertTrue(all("STOP WATER USE" in text for _, text in self.log))

    def test_pending_at_five_minutes(self) -> None:
        """A contrary poll holds qualification without erasing the preceding clear interval."""
        self.tick(0)
        self.tick(1)
        self.log.clear()
        for second in range(2, 303):
            self.tick(second, self.normal)
        self.tick(303)
        self.assertIn("high_water", self.e.s["alarms"])
        self.assertEqual(self.e.water_levels["normal"], 3)
        self.tick(304, self.normal)
        self.assertNotIn("high_water", self.e.s["alarms"])
        for second in range(305, 364):
            self.tick(second, self.normal)
        self.assertFalse(self.log)
        self.tick(364, self.normal)
        self.assertIn("NORMAL", self.personal()[0])

    def test_held_submission_keeps_expiry(self) -> None:
        """Deferrals spend no carrier attempts and cannot extend the queue lifetime."""
        record = self.queue_recovery(True)
        self.e.messages.max_age = 1
        attempts = self.e.messages.attempt_count
        self.tick(364)
        self.assertEqual(record["status"], "QUEUED")
        # A different unconfirmed contradiction keeps the hold without a second high.
        self.tick(365, dict(self.low, auto_supply=False))
        self.assertEqual(record["status"], "EXPIRED")
        self.assertEqual(self.e.messages.attempt_count, attempts)
        self.assertFalse(self.log)

    def test_unconfirmed_lag_holds_relief(self) -> None:
        """STATUS and partner reports cannot grant relief ahead of the pending text."""
        self.begin_recovery(False)
        self.tick(363, dict(self.low, s2_request=True))
        self.assertFalse(self.log)
        self.assertEqual(self.e.homeowner.request_web()["advice"], "stop")
        self.assertNotIn("relief", self.e.station_link.status_payload()["high_water_condition"])
        self.tick(364, self.low)
        self.assertIn(HIGH_FELL, self.personal()[0])

    def test_unconfirmed_loss_of_power_holds_normal_use(self) -> None:
        """Retain the existing deadline during one unpowered reading."""
        self.begin_recovery(True)
        self.tick(363, dict(self.low, control_power_ok=False))
        self.assertFalse(self.log)
        self.assertEqual(self.e.homeowner.request_web()["advice"], "pending")
        self.assertTrue(self.e.station_link.status_payload()["pending_problems"])
        self.tick(364, self.low)
        self.assertIn("NORMAL", self.personal()[0])

    def test_gap_during_final_wait(self) -> None:
        """A lost observation breaks the interval even when the next reading looks normal."""
        self.begin_recovery(True)
        self.clock.t = 363
        self.e.step({"ok": False, "error": "gap"})
        for t in range(364, 725):
            self.tick(t, self.low)
        self.assertFalse(self.personal())
        self.tick(725, self.low)
        self.assertEqual(len(self.personal()), 1)
        self.assertIn("NORMAL", self.personal()[0])

    def test_current_change_does_not_hold_clearance(self) -> None:
        """Only contrary evidence about the required clearance can delay a text."""
        self.begin_recovery(True)
        self.tick(363, dict(self.low, pump2_running=True))
        self.assertIn("NORMAL", self.personal()[0])
        self.assertEqual(self.e.s["pumps"]["pump2"]["starts"], 0)


class PendingRelay(PairedDelivery):
    """Deliver Sand Filter's qualified recovery through a real Lift Station input filter."""

    engine_type = Engine

    def check_new_dose(self, index: int, *, stop_only: bool = False) -> None:
        """After five clear minutes, interrupt the one-minute wait and require fresh evidence."""
        source = self.engines[index]
        # Recovery is due at 741. Allow two more polls for partner refresh and forwarding.
        for t in range(1, 744):
            self.clock.t = t
            # High clears at 4. Demand returns at 320, then clears at 381.
            demand = 319 <= t < 380
            high = t <= 2
            self.a.step(
                sample(
                    high_water=high and index == 0,
                    lead_request=index == 0 and (high or demand),
                    s2_request=high and index == 0,
                    pump2_running=high and index == 0,
                )
            )
            self.b.step(
                sand(
                    high_water=high and index == 1,
                    lag_output=high and index == 1,
                    stop_supply=index == 1 and (high or demand),
                    lead_request=index == 1 and (high or (demand and not stop_only)),
                )
            )
            for engine in self.engines:
                engine.messaging_progress()
            self.flush()
            for engine in self.engines:
                engine.homeowner.poll()
            self.flush()
            if t == 364:
                self.assertIn("water_clearance", source.snapshot()["pending_problems"])
                self.assertTrue(source.station_link.status_payload()["pending_problems"])
            if t == 740:
                self.assertEqual(len(self.delivered), 1)
                self.assertIn("STOP WATER USE", self.delivered[0])
        self.assertEqual(len(self.delivered), 2)
        self.assertIn("\nNORMAL\n", self.delivered[1])

    def test_lift_demand_during_settling(self) -> None:
        """Lead can return without another High Water alarm."""
        self.check_new_dose(0)

    def test_sand_demand_during_settling(self) -> None:
        """Check Sand Filter's own clearance before it hands off to Lift Station."""
        self.check_new_dose(1)

    def test_sand_stop_during_settling(self) -> None:
        """Stop supply alone rules out a full Sand Filter clearance."""
        self.check_new_dose(1, stop_only=True)

    def test_unconfirmed_lift_high_at_relay(self) -> None:
        """An accepted handoff must wait for the next poll at the receiving station."""
        for t in range(1, 365):
            self.clock.t = t
            self.a.step(sample(high_water=t == 364))
            self.b.step(
                sand(high_water=t <= 2, lag_output=t <= 2, stop_supply=True, lead_request=True)
            )
            if t == 340:
                self.b.station_link.start("status", self.b.station_link.exchange())
            self.flush()
        self.assertEqual(len(self.delivered), 1)
        self.assertIn("STOP WATER USE", self.delivered[0])
        self.assertTrue(any(HIGH_FELL in r["message"] for _, _, r in self.a.messages.pending))
        self.tick(365)
        self.assertEqual(len(self.delivered), 2)
        self.assertIn(HIGH_FELL, self.delivered[-1])


class HighWaterReturn(StandaloneDelivery, DeliveryRace):
    def hold_below_lag(self, start=1):
        """Keep Lead demand active so the independent Stop check cannot complete."""
        for second in range(start, start + 361):
            self.tick(second, dict(self.normal, lead_request=True))
        self.assertIn(HIGH_FELL, self.personal()[-1])

    def test_slow_sender_and_status_never_relax_early(self):
        """A changing contact between subscribers cannot change a STOP into permission."""
        self.e.step({"ok": True, "inputs": self.high})

        def first(number, text, stamp):
            """Accept one urgent submission before the float drops."""
            self.log.append((number, text))
            return "TEST_ONLY"

        self.assertTrue(self.e.messages.send_one(first, self.e.lock))
        for t in range(1, 91):
            self.clock.t = t
            self.e.step({"ok": True, "inputs": dict(self.high, high_water=False)})
            if t == 8:
                self.flush()
        self.assertEqual([number for number, _ in self.log], self.phones)
        self.assertTrue(all("STOP WATER USE" in text for _, text in self.log))
        self.e.receive_sms(self.phones[0], "STATUS")
        self.tick(91, dict(self.high, high_water=False))
        self.assertEqual(len(self.personal()), 2)
        self.assertTrue(all(text.startswith("STOP WATER USE") for text in self.personal()))

    def test_return_preserves_episode(self):
        """New instructions leave the incident age, reminders and final recovery intact."""
        self.tick(0)
        alarm = self.e.s["alarms"]["high_water"]
        self.hold_below_lag()
        self.tick(362)
        self.tick(363)
        self.assertEqual(len(self.personal()), 3)
        self.assertTrue(self.personal()[-1].startswith("STOP WATER USE"))
        self.assertIs(self.e.s["alarms"]["high_water"], alarm)
        self.assertEqual((alarm["reminders_sent"], alarm["next_reminder_mono"]), (0, 900))
        self.tick(900)
        self.assertEqual((alarm["reminders_sent"], alarm["next_reminder_mono"]), (1, 2700))
        for second in range(901, 1201):
            self.tick(second, self.normal)
        self.assertEqual(len(self.personal()), 4)
        self.assertEqual(sum(HIGH_FELL in text for text in self.personal()), 1)
        self.tick(1201, self.normal)
        self.assertEqual(len(self.personal()), 4)
        for t in range(1202, 1262):
            self.tick(t, self.normal)
        self.assertNotIn("high_water", self.e.s["alarms"])
        self.assertIn("resume normal water use", self.personal()[-1])

    def test_simultaneous_reminder_and_falling_update(self):
        """One instruction covers a reminder due with the automatic update."""
        self.tick(0)
        for second in range(1, 540):
            self.tick(second)
        self.hold_below_lag(540)
        self.tick(901, dict(self.normal, lead_request=True))
        self.assertEqual(len(self.personal()), 2)
        self.assertGreater(self.e.s["alarms"]["high_water"]["next_reminder_mono"], 901)

    def test_submitting_fall_overtaken_by_return(self):
        """New evidence between validation and commitment cancels the milder text."""
        self.tick(0)
        for second in range(1, 362):
            self.clock.t = second
            self.e.step(sample(lead_request=True))
        record = next(row for _, _, row in self.e.messages.pending if HIGH_FELL in row["message"])
        self.clock.t = 362
        sent = self.between_validation_and_commit(
            self.e, record, lambda: self.e.step({"ok": True, "inputs": self.high})
        )
        self.assertFalse(sent)
        self.flush()
        for number in self.phones:
            messages = [text for dest, text in self.log if dest == number]
            self.assertEqual(len(messages), 2)
            self.assertTrue(all("STOP WATER USE" in text for text in messages))

    def test_return_after_reboot(self):
        """Remember the last relief notice across reboot without replaying renewed warnings."""
        self.tick(0)
        self.hold_below_lag()
        self.e.flush_episodes()
        self.reboot()
        self.tick(362)
        self.assertTrue(self.personal()[-1].startswith("STOP WATER USE"))
        self.e.flush_episodes()
        self.reboot()
        self.tick(363)
        for t in range(364, 725):
            self.tick(t, dict(self.normal, lead_request=True))
        self.assertEqual(len(self.personal()), 3)
        self.assertEqual(sum(HIGH_FELL in text for text in self.personal()), 1)

    def test_rejected_return_retries(self):
        """An admission failure cannot leave households waiting for a reminder."""
        self.tick(0)
        self.hold_below_lag()
        with patch.object(self.e, "sms", return_value=False):
            self.tick(362)
        self.tick(363)
        self.assertEqual(len(self.personal()), 3)
        self.assertTrue(self.personal()[-1].startswith("STOP WATER USE"))

    def test_interrupted_observation_is_not_a_fall(self):
        """Unknown or unpowered samples cannot create a new rising edge."""
        self.tick(0)
        self.clock.t = 1
        self.e.step({"ok": False, "error": "missing sample"})
        self.tick(2)
        self.tick(3, dict(self.normal, control_power_ok=False, auto_supply=False))
        self.tick(4)
        self.assertEqual(sum("A septic tank is too full." in text for text in self.personal()), 1)
        self.assertFalse(any(HIGH_FELL in text for text in self.personal()))

    def test_due_reminder_and_return(self):
        """Coincident urgency and reminder produce one submission per household."""
        self.tick(0)
        self.hold_below_lag(539)
        self.tick(900)
        self.assertEqual(len(self.personal()), 3)
        self.assertTrue(self.personal()[-1].startswith("STOP WATER USE"))
        self.assertEqual(self.e.s["alarms"]["high_water"]["next_reminder_mono"], 2700)


class HighWaterFallback(PairedDelivery):
    def test_lift_withholds_sand_relief_after_local_high_water(self):
        """A new Lift emergency after Sand's assessment invalidates the forwarded permission."""
        for t in range(1, 363):
            self.clock.t = t
            self.a.step(sample())
            self.b.step(
                sand(high_water=t == 1, lag_output=t == 1, stop_supply=True, lead_request=True)
            )
            if t == 340:
                self.b.station_link.start("status", self.b.station_link.exchange())
            if t < 362:
                self.flush()
        event = next(
            p["payload"]
            for p in self.b.station_link.pending.values()
            if HIGH_FELL in p["payload"].get("text", "")
        )
        self.assertEqual(event["claim"][:2], ["status", "relief"])
        self.a.step(sample(high_water=True, s2_request=True, lead_request=True, pump2_running=True))
        self.flush()
        self.assertTrue(any("Lift Station\nSTOP WATER USE" in m for m in self.delivered))
        self.assertFalse(any(HIGH_FELL in m for m in self.delivered))

    def test_sand_filter_fallback(self):
        """Loss of the handoff after the falling update must still deliver the return."""
        for second in range(1, 435):
            self.clock.t = second
            self.a.step(sample())
            high = not 2 <= second <= 370
            self.b.step(
                sand(
                    high_water=high,
                    stop_supply=True,
                    lead_request=True,
                    lag_output=high,
                    s1_request=True,
                    s2_request=high,
                    pump1_running=True,
                    pump2_running=high,
                )
            )
            self.b.station_link.poll()
            self.flush(disconnected=second >= 371)
        self.assertEqual(len(self.delivered), 3)
        self.assertIn(HIGH_FELL, self.delivered[1])
        self.assertIn("Sand Filter\nSTOP WATER USE", self.delivered[2])
