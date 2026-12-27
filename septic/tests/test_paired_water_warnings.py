"""One household restriction applies even when the stations report different problems."""

from core import sms_text
from core.homeowner_status import status_advice
from targets.simulator.adapter import prepare_incoming_sms
from tests.delivery_fixture import PairedDelivery
from tests.observations import sample, sand


class PairedWaterWarnings(PairedDelivery):
    def check_lag(self, local: int, *, ping: bool = True) -> None:
        """Deliver both Lag stages with a fresh High Water warning at the other station."""
        records = (
            sample(lead_request=True, s2_request=True, pump2_running=True, high_water=local != 0),
            sand(stop_supply=True, lead_request=True, lag_output=True, high_water=local != 1),
        )
        source, partner = self.engines[local], self.engines[1 - local]
        for second in range(1, 16):
            self.tick(second)
        for second in range(16, (1200 if local == 0 else 2700) + 20):
            self.clock.t = second
            for engine, record in zip(self.engines, records):
                engine.step(record)
                engine.messaging_progress()
            if ping and second % 240 == 1:
                self.a.station_link.ping(None)
            self.flush()
        messages = [
            message
            for message in self.delivered
            if source.c["system_name"] + "\nSTOP WATER USE\n" in message
        ]
        self.assertEqual(len(messages), 2, self.delivered)
        self.assertIn("higher than usual", messages[0])
        self.assertIn("needs checking now", messages[1])
        for message in messages:
            self.assertIn(partner.c["system_name"], message)
            self.assertIn("stop all water use", message.lower())
            self.assertNotIn("limit water use", message.lower())
        self.assertEqual(status_advice(source.snapshot()), "stop")
        self.assertIn("STOP WATER USE", source.current_status())

    def test_lift_lag(self) -> None:
        """Lift Station delivers its own warnings."""
        self.check_lag(0)

    def test_sand_lag(self) -> None:
        """Sand Filter sends through Lift Station."""
        self.check_lag(1)

    def test_sand_lag_without_manual_status_checks(self) -> None:
        """Lift Station can have a new alarm since its last regular report to Sand Filter."""
        self.check_lag(1, ping=False)

    def test_missing_partner_cannot_silence_lag(self) -> None:
        """Use the existing 30-second refresh limit and still report the local problem."""
        for second in range(1, 632):
            self.tick(
                second,
                dict(lead_request=True, s2_request=True, pump2_running=True),
                disconnected=True,
            )
            if second == 630:
                self.assertFalse(self.delivered)
        [message] = self.delivered
        self.assertIn("LIMIT WATER USE", message)
        self.assertIn("higher than usual", message)
        self.assertNotIn("STOP WATER USE", message)

    def test_high_water_overtakes_pending_lag_check(self) -> None:
        """Do not let an unanswered status request hold or dilute a new local emergency."""
        for second in range(1, 603):
            self.tick(
                second,
                dict(
                    lead_request=True, s2_request=True, pump2_running=True, high_water=second == 602
                ),
                disconnected=True,
            )
        [message] = self.delivered
        self.assertIn("STOP WATER USE", message)
        self.assertIn("including flushing toilets", message)
        self.assertNotIn("limit water use", message.lower())

    def test_partner_rechecks_slow_pumping_before_delivery(self) -> None:
        """A drop in demand can change the message while the warning stays open."""
        self.tick(1, dict(lead_request=True))
        for name in ("lag_check", "pumping_recovery"):
            self.a.alarm(name, True, self.clock.time())
        self.a.station_link.ping(None)
        self.flush()
        info = {"names": ["pump_response_mismatch"], "phase": "clear"}
        claim = self.b.homeowner.relay_claim(info)
        self.assertEqual(claim[:2], ["status", "slow_drawdown"])
        body = self.b.homeowner.notice_text(info)
        self.assertIn("Lift Station is taking longer than usual", body)
        self.assertIn("Pumping at Sand Filter looks normal now.", body)
        link = self.a.station_link
        guard = self.a.homeowner.relay_guard(
            dict(
                status=link.remote["status"],
                order=link.remote_order,
                audience="subscribers",
                claim=claim,
            )
        )
        self.assertTrue(guard())
        self.a.step(sample())
        self.assertIn("lag_check", self.a.snapshot()["alarms"])
        self.assertFalse(guard())

    def test_lag_drops_during_partner_check(self) -> None:
        """Report the open warning even if the local signal drops before the reply."""
        for second in range(1, 632):
            self.tick(
                second,
                dict(lead_request=True, s2_request=second <= 601, pump2_running=second <= 601),
                disconnected=True,
            )
        [message] = self.delivered
        self.assertIn("The monitor at Lift Station will text you", message)
        self.assertIn("Please limit water use", message)
        self.assertNotIn("higher than usual", message)

    def test_lag_dropped_while_partner_requires_stop(self) -> None:
        """Keep the household stop unambiguous while the local station checks recovery."""
        self.a.alarm("lag_float", True, self.clock.time())
        self.b.step(sand(high_water=True, lead_request=True, lag_output=True, stop_supply=True))
        self.b.station_link.ping(None)
        self.flush()
        text = sms_text.alarm_message("lag_float", "raise", state=self.a.snapshot())
        self.assertIn("still checking the tank level", text)
        self.assertIn("Sand Filter", text)
        self.assertIn("stop all water use", text)
        self.assertNotIn("use water normally", text)

    def test_high_water_learned_while_lag_waits(self) -> None:
        """An unsent Lag text must reflect a High Water report received before submission."""
        for second in range(1, 602):
            self.clock.t = second
            self.a.step(sample(lead_request=True, s2_request=True, pump2_running=True))
            if second < 601:
                self.b.step(sand())
                self.flush()
        self.assertEqual(status_advice(self.a.snapshot()), "lag")
        self.assertFalse(self.delivered)
        self.b.step(sand(high_water=True, stop_supply=True, lead_request=True, lag_output=True))

        self.handoff()
        self.assertEqual(status_advice(self.a.snapshot()), "stop")
        self.flush()
        [lag] = [text for text in self.delivered if "higher than usual" in text]
        self.assertIn("STOP WATER USE", lag)
        self.assertIn("Sand Filter", lag)
        self.assertNotIn("limit water use", lag.lower())

    def test_reminders_during_stop(self) -> None:
        """Retain the restriction in a digest even when a local reading goes missing."""
        self.b.step(sand(high_water=True, stop_supply=True, lead_request=True, lag_output=True))
        self.a.station_link.ping(None)
        self.flush()
        state = self.a.snapshot()
        self.assertEqual(status_advice(state), "stop")
        names = ["lag_check", "automatic_supply_failure", "pump_response_mismatch"]
        for verified in (True, False):
            with self.subTest(verified=verified):
                body = sms_text.reminder_digest(state, names, verified)
                text = sms_text.warning_context(body, state, names, "remind")
                self.assertTrue(text.startswith("STOP WATER USE"))
                self.assertNotIn("limit water use", text.lower())
                self.assertIn("needs checking now" if verified else "earlier", text)

    def handoff(self) -> None:
        """Deliver Sand Filter's frames while Lift Station's sender is still busy."""

        def relay(number: str, text: str, stamp: float) -> str:
            """Use the normal simulated transport boundary for each incoming part."""
            self.assertEqual(number, self.a.c["station_number"])
            self.a.receive_sms(
                self.b.c["station_number"], prepare_incoming_sms(text, {})["message"]
            )
            return "TEST_ONLY"

        while self.b.messages.send_one(relay, self.b.lock):
            pass

    def queued_lag(self) -> str:
        """Reach Sand Filter's first Lag deadline with a recent normal Lift report."""
        for second in range(1, 1802):
            self.clock.t = second
            self.a.step(sample())
            self.b.step(sand(stop_supply=True, lead_request=True, lag_output=True))
            if second == 1780:
                self.a.station_link.ping(None)
            if second < 1801:
                self.flush()
        [event] = [
            item["payload"]
            for item in self.b.station_link.pending.values()
            if item.get("notice_key") == "water"
        ]
        self.assertIn("Sand Filter\nLIMIT WATER USE", event["text"])
        self.handoff()
        self.assertIn(
            event["text"], [record["message"] for _, _, record in self.a.messages.pending]
        )
        return event["text"]

    def lift_high(self) -> None:
        """Change only Lift Station after it accepted the original Sand Filter notice."""
        self.clock.t += 1
        self.a.step(sample(high_water=True, s2_request=True, lead_request=True, pump2_running=True))
        self.assertEqual(status_advice(self.a.snapshot()), "stop")

    def test_stop_after_handoff(self) -> None:
        """A newly urgent STOP supersedes the accepted LIMIT without rewriting it."""
        self.queued_lag()
        self.lift_high()
        self.flush()
        [message] = self.delivered
        self.assertIn("Lift Station\nSTOP WATER USE", message)
        self.clock.t += 60
        self.b.messaging_progress()
        self.flush()
        self.assertEqual(self.delivered, [message])

    def queued_service(self) -> str:
        """Leave Sand Filter's settled service request waiting in Lift Station's queue."""
        self.tick(1)
        self.a.station_link.ping(None)
        self.flush()
        self.b.alarm("pump2_long_run", True, self.clock.time())
        self.clock.t = 31
        self.a.step(sample())
        self.b.step(sand())
        [event] = [
            item["payload"]
            for item in self.b.station_link.pending.values()
            if item.get("notice_key") == "pump2_long_run"
        ]
        self.assertEqual(event["claim"][:2], ["status", "service"])
        self.assertIn("Sand Filter\nSERVICE NEEDED", event["text"])
        self.assertNotIn("limit water", event["text"].lower())
        self.handoff()
        self.assertIn(event["text"], [r["message"] for _, _, r in self.a.messages.pending])
        return event["text"]

    def test_unchanged_service_advice_survives_handoff(self) -> None:
        """The relay delivers the original service request exactly once."""
        expected = self.queued_service()
        self.flush()
        self.assertEqual(self.delivered, [expected])

    def test_high_water_overtakes_service_retry(self) -> None:
        """A successful handoff cannot freeze advice through a failed submission."""
        expected = self.queued_service()
        self.flush(failed_sender=self.a)
        [retry] = [r for _, _, r in self.a.messages.pending if r["message"] == expected]
        self.assertEqual(retry["status"], "RETRY_PENDING")
        self.lift_high()
        self.flush()
        self.clock.t += 29
        self.flush()
        self.assertEqual(retry["status"], "CANCELLED")
        [message] = self.delivered
        self.assertIn("Lift Station\nSTOP WATER USE", message)

    def test_stop_between_recipients(self) -> None:
        """One submission has already committed when the next becomes inappropriate."""
        second_phone = "+12065550102"
        self.a.subscriptions.command(second_phone, "SUBSCRIBE Neighbor")
        expected = self.queued_lag()
        sent = []

        def submit(number: str, text: str, stamp: float) -> str:
            """Raise High Water as soon as one household receives the original text."""
            if number in (self.phone, second_phone):
                sent.append((number, text))
                if len(sent) == 1:
                    self.lift_high()
            return "TEST_ONLY"

        while self.a.messages.send_one(submit, self.a.lock):
            pass
        self.assertEqual(sent[0][1], expected)
        self.assertCountEqual([number for number, _ in sent[1:]], [self.phone, second_phone])
        for _, message in sent[1:]:
            self.assertIn("Lift Station\nSTOP WATER USE", message)

    def test_stop_before_lag_retry(self) -> None:
        """A failed first submission must not let a later retry contradict STOP."""
        expected = self.queued_lag()
        self.flush(failed_sender=self.a)
        [retry] = [r for _, _, r in self.a.messages.pending if r["message"] == expected]
        self.assertEqual(retry["status"], "RETRY_PENDING")
        self.lift_high()
        self.flush()
        self.clock.t += 29
        self.flush()
        self.assertEqual(retry["status"], "CANCELLED")
        [message] = self.delivered
        self.assertIn("Lift Station\nSTOP WATER USE", message)

    def test_stop_overrides_power_reminder_but_keeps_information(self) -> None:
        """Apply the action to reminders across families, independent of the words."""
        for second in range(1, 33):
            self.clock.t = second
            self.a.step(sample())
            self.b.step(sand(control_power_ok=False, auto_supply=False))
            self.flush()
        [initial] = self.delivered
        self.assertIn("Sand Filter\nLIMIT WATER USE", initial)
        self.delivered.clear()
        now = self.clock.time()
        names = ["control_power_failure"]
        self.b.notice(
            names, "remind", now, sms_text.reminder_digest(self.b.snapshot(), names, True)
        )
        note = "The previous LIMIT WATER USE notice is in the log."
        self.b.sms(now, note)
        self.handoff()
        self.assertTrue(
            any("Reminder:" in record["message"] for _, _, record in self.a.messages.pending)
        )
        self.lift_high()
        self.flush()
        stop, information = self.delivered
        self.assertIn("Lift Station\nSTOP WATER USE", stop)
        self.assertEqual(information, "Sun Chelan Shores - Sand Filter\n" + note)
