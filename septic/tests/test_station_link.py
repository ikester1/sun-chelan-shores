"""Short, deterministic two-station fault tests; no real texts or live data."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import copy
from pathlib import Path
import threading
from tests.status_expectations import BOTH_HEALTHY
from unittest.mock import patch
from core.configuration import validate
from core.monitoring_engine import Engine
from core.station_link import packets, list_revision
from core.panel_inputs import valid_record
from core.sms_text import status_message
from targets.simulator.adapter import prepare_incoming_sms
from tests.station_fixture import A, B, OTHER, OWNER, StationPair
from tests.observations import sample, sand


class StationLinkTests(StationPair):
    # Reuse one bounded self-text result; submission without return never proves texting works.
    def test_outage_probe_followup_and_cancel_on_restoration(self):
        for outcome in ("received", "failed", "timeout"):
            with self.subTest(outcome=outcome):
                e = self.a
                link = e.station_link
                e.outbox.clear()
                e.messages.pending.clear()
                link.outage_notified = False
                link.outage_probe = None
                e.self_text.pending = None
                e.self_text.next_allowed = 0
                link.notify_outage()
                probe = link.outage_probe
                self.assertIsNotNone(probe)
                if outcome == "received":
                    e.self_text.receive(e.c["station_number"], probe["token"])
                elif outcome == "failed":
                    probe["record"]["status"] = "FAILED"
                    e.self_text.poll()
                else:
                    probe["deadline"] = 0
                    e.self_text.poll()
                link.poll()
                link.poll()
                notes = [m for m in e.outbox if "\n\nDetails: Self-text" in m["message"]]
                self.assertEqual(len(notes), 2)  # one batch, two recipients
                self.assertTrue(all("at (206) 555-0181." in m["message"] for m in notes))
                self.assertEqual(
                    "Texting works at my end" in notes[0]["message"], outcome == "received"
                )
                if outcome == "failed":
                    self.assertIn("submission failed", notes[0]["message"])
                if outcome == "timeout":
                    self.assertIn("return not verified", notes[0]["message"])
                link.outage_notified = False
                e.send_pending_sms()
                self.assertTrue(all(m["status"] == "CANCELLED" for m in notes))

    # A rate-limited new test must not borrow a previous successful probe's result.
    def test_outage_does_not_reuse_old_success_when_probe_is_rate_limited(self):
        from core import sms_text as wording

        e = self.a
        e.self_text.result = wording.SELF_TEXT_TEXT_MESSAGE_SENT_AND_RECEIVED
        e.self_text.next_allowed = e.clock.monotonic() + 30
        e.station_link.notify_outage()
        e.station_link.poll()
        notes = [m["message"] for m in e.outbox if "\n\nDetails: Self-text" in m["message"]]
        self.assertEqual(len(notes), 2)
        self.assertFalse(any("Texting works at my end" in text for text in notes))

    # The one-word wire format survives uppercasing and never requires concatenated SMS.
    def test_hook_safe_packets_and_full_handshake(self):
        wire = packets("000000123456", {"kind": "event", "text": "Mixed case José = hello\nworld"})
        for text in wire:
            self.assertEqual(text, prepare_incoming_sms(text, {})["message"])
            self.assertLessEqual(len(text), 160)
            self.assertNotIn(" ", text)
        self.connect()
        for engine in self.engines:
            self.assertIsNotNone(engine.station_link.last_verified)
            self.assertFalse(engine.station_link.pending)
        self.assertEqual(
            list_revision(self.a.subscriptions.cached_records()),
            list_revision(self.b.subscriptions.cached_records()),
        )

    # A received request alone does not prove its acknowledgment made the return trip.
    def test_one_way_receipt_does_not_verify_two_way_link(self):
        for text in packets("000000123456", {"kind": "status", **self.a.station_link.exchange()}):
            self.b.receive_sms(A, text)
        self.assertIsNotNone(self.b.station_link.remote)
        self.assertIsNone(self.b.station_link.last_verified)

    # Sand Filter current starts appear in both source-rendered detail and compact paired STATUS.
    def test_paired_cycling_reports(self):
        self.connect()
        for t in range(1, 9):
            self.mono.return_value = 1000 + t
            self.a.step(sample())
            self.b.step(
                sand(
                    lead_request=True, stop_supply=True, s1_request=True, pump2_running=bool(t % 2)
                )
            )
        self.assertEqual(self.b.s["alarms"]["pump_cycling"]["evidence"], [0, 1])
        self.flush()
        for command, expected in (
            ("STATUS", "Frequent pump starts"),
            ("STATUS DETAILS", "Pump 2 started 4 times"),
            ("LOG", "Pump 2 started 4 times"),
        ):
            self.a.outbox.clear()
            self.a.receive_sms(OWNER, command)
            self.a.step(sample())
            self.flush()
            self.a.homeowner.poll()
            self.flush()
            messages = [m["message"] for m in self.a.outbox if m["recipient"] == OWNER]
            self.assertTrue(any(expected in text for text in messages), messages)
            self.assertFalse(any("LIMIT WATER USE" in text for text in messages))

    # User queries work without membership or administrator permission.
    def test_public_ping_help_sysinfo_and_whole_system_status(self):
        self.connect()
        self.assertEqual("", self.a.receive_sms("+12065550199", "PING"))
        self.flush()
        self.assertEqual(self.a.receive_sms(OWNER, "STATUS"), "")
        self.a.step(sample())
        self.flush()
        self.a.homeowner.poll()
        self.flush()
        text = self.a.outbox[-1]["message"]
        self.assertIn(BOTH_HEALTHY, text)
        self.assertNotIn("Regular Pumping", text)
        self.assertIn("Regular Pumping", self.a.request_sysinfo())
        self.assertIn("PING\n  Check the monitor link", self.a.receive_sms(OWNER, "SERVICE"))
        self.assertEqual("", self.a.receive_sms(OWNER, "STATUS DETAILS"))
        self.flush()
        self.assertIn("(206) 555-0181", self.a.outbox[-1]["message"])

    # Repeated PING retires only its sender's old work; old valid acknowledgments are harmless.
    def test_ping_replacement_and_late_reply(self):
        self.connect()
        self.a.station_link.ping(OWNER)
        old_id = next(k for k, v in self.a.station_link.pending.items() if v.get("ping"))
        self.a.station_link.ping(OTHER)
        self.a.station_link.ping(OWNER)
        self.assertNotIn(old_id, self.a.station_link.pending)
        self.assertEqual(len(self.a.station_link.ping_runs), 2)
        self.assertFalse(
            any(row[2].get("_partner_transfer") == old_id for row in self.a.messages.pending)
        )
        before = self.a.anomaly_summary()
        for text in packets(
            "000000123456", {"kind": "ack", "reply": old_id, **self.b.station_link.exchange()}
        ):
            self.a.receive_sms(B, text)
        self.assertEqual(before, self.a.anomaly_summary())
        self.assertFalse(self.a.station_link.failed)
        self.flush()
        self.assertFalse(self.a.station_link.ping_runs)

    # Human PING times out at ninety seconds while automatic supervision keeps its own policy.
    def test_ping_short_timeout(self):
        self.connect()
        self.a.station_link.config["reply_seconds"] = 300
        self.a.station_link.ping(OWNER)
        self.flush(drop_ack=True)
        for second in (1030, 1060):
            self.mono.return_value = second
            self.a.station_link.poll()
            self.flush(drop_ack=True)
            self.assertTrue(self.a.station_link.ping_runs)
        self.mono.return_value = 1090
        self.a.station_link.poll()
        self.flush(drop_ack=True)
        self.assertFalse(self.a.station_link.ping_runs)
        self.assertEqual(
            f"Text message link to {self.a.station_link.name}: No reply. 0 of 1 checks passed.",
            self.a.station_link.last_ping_result,
        )

    # Clock deadlines must not accumulate unsent copies of a transfer behind a slow modem.
    def test_ping_retry_replaces_queued_frames_and_timeout_discards_them(self):
        self.connect()
        link = self.a.station_link
        link.ping(OWNER)
        identifier = next(key for key, item in link.pending.items() if item.get("ping"))

        # Inspect only frames for this one application request, without submitting any.
        def frames():
            return [
                record["message"]
                for _, _, record in self.a.messages.pending
                if record.get("_partner_transfer") == identifier
            ]

        original = frames()
        self.assertTrue(original)
        for second in (1030, 1060):
            self.mono.return_value = second
            link.poll()
            self.assertEqual(frames(), original)
        self.mono.return_value = 1090
        link.poll()
        self.assertNotIn(identifier, link.pending)
        self.assertEqual(frames(), [])
        self.assertFalse(link.ping_runs)

    # Only the primary can mutate subscription preferences or permissions via text.
    def test_replica_directs_all_changes_to_lakeside(self):
        self.connect()
        for command in (
            "SUBSCRIBE Claire",
            "UNSUBSCRIBE",
            "REMOVE Bob",
            "UPDATES ON",
            "UPDATES OFF",
            "ADMIN GRANT Bob",
            "ADMIN CONFIRM ABC",
        ):
            self.assertIn("(206) 555-0180", self.b.receive_sms(OWNER, command))
        self.assertIn("🕒 Weekly updates", self.b.receive_sms(OWNER, "LIST"))
        self.assertEqual("", self.b.receive_sms(OTHER, "STATUS"))
        self.assertIn(OTHER, self.b.homeowner.pending)

    # Full lists, including an intentional final UNSUBSCRIBE, replicate without merge logic.
    def test_list_edits_and_empty_list_replicate(self):
        self.connect()
        self.a.receive_sms(OTHER, "UNSUBSCRIBE")
        self.mono.return_value = 1061
        self.a.station_link.poll()
        self.flush()
        self.assertNotIn(OTHER, self.b.subscriptions.cached_records())
        reply = self.a.receive_sms(OWNER, "UNSUBSCRIBE")
        code = reply.split("ADMIN CONFIRM ")[1].split()[0]
        self.assertIn(OWNER, self.a.subscriptions.cached_records())
        self.a.receive_sms(OWNER, "ADMIN CONFIRM " + code)
        self.mono.return_value = 1122
        self.a.station_link.poll()
        self.flush()
        self.assertEqual({}, self.b.subscriptions.cached_records())
        self.assertTrue(Path(str(self.a.subscriptions.path) + ".established").exists())

    # Fresh empty authority never erases the partner's only saved fallback recipients.
    def test_fresh_empty_authority_does_not_overwrite_replica(self):
        self.a.subscriptions.path.unlink()
        Path(str(self.a.subscriptions.path) + ".established").unlink()
        fresh = Engine(self.a.c)
        fresh.station_link.poll()
        self.assertNotIn(
            "list", [v["payload"]["kind"] for v in fresh.station_link.pending.values()]
        )

    # An incomplete or corrupt transfer leaves the existing durable phone file intact.
    def test_incomplete_reordered_duplicate_and_corrupt_list(self):
        self.connect()
        before = self.b.subscriptions.path.read_bytes()
        records = {
            "+1206555%04d" % i: {
                "name": "Member" + str(i),
                "periodic_status": False,
                "administrator": False,
            }
            for i in range(100)
        }
        payload = {
            "kind": "list",
            "records": records,
            "revision": list_revision(records),
            "previous_revision": list_revision(self.b.subscriptions.cached_records()),
        }
        wire = packets("000000123456", payload)
        self.assertGreater(len(wire), 1)
        for text in wire[:-1]:
            self.b.receive_sms(A, text)
        self.assertEqual(before, self.b.subscriptions.path.read_bytes())
        for text in reversed(wire):
            self.b.receive_sms(A, text)
        self.assertEqual(100, len(self.b.subscriptions.cached_records()))
        self.assertEqual(records, Engine(self.b.c).subscriptions.cached_records())
        payload["revision"] = "invalid"
        for text in packets("000000223456", payload):
            self.b.receive_sms(A, text)
        self.assertEqual(records, self.b.subscriptions.cached_records())

    # Source authorization and malformed packets cannot create notices or change recipients.
    def test_wrong_sender_and_bad_packets_are_silent(self):
        before = len(self.b.outbox)
        for text in packets("000000123456", {"kind": "event", "text": "fake"}):
            self.b.receive_sms(OTHER, text)
        self.b.receive_sms(A, "SM1:not-valid")
        self.b.receive_sms(A, "SM1:000000123456:0:193:AAAA")
        self.assertEqual(before, len(self.b.outbox))
        self.assertFalse(self.b.station_link.incoming)

    # Duplicate transfers re-acknowledge ownership without duplicating homeowner messages.
    def test_event_forwarding_and_duplicate_suppression(self):
        self.connect()
        payload = {
            "kind": "event",
            "text": "Sand Filter\nHigh water",
            "critical": True,
            "audience": "subscribers",
            "notice_key": "water",
            "order": [1, 1],
            "generated_at": self.a.clock.time(),
        }
        for _ in range(2):
            for text in packets("000000123456", payload):
                self.a.receive_sms(B, text)
        sent = [
            m for m in self.a.outbox if m["recipient"] == OWNER and "High water" in m["message"]
        ]
        self.assertEqual(1, len(sent))

    # Normal sand-filter notifications go through lakeside, never directly to homeowners.
    def test_handoff_and_fallback_on_failed_acknowledgment(self):
        self.connect()
        self.b.outbox.clear()
        self.b.alarm("high_water", True, self.b.clock.time())
        self.assertFalse(any(m["recipient"] == OWNER for m in self.b.outbox))
        self.flush(drop_ack=True)
        for t in (1031, 1062, 1093):
            self.mono.return_value = t
            self.b.station_link.poll()
            self.flush(drop_ack=True)
        fallback = [
            m
            for m in self.b.outbox
            if m["recipient"] == OWNER and "A septic tank is too full." in m["message"]
        ]
        self.assertEqual(1, len(fallback))
        self.assertIn("Please stop all water use", fallback[0]["message"])

    # Only administrators get link failure/recovery; ordinary subscribers stay quiet.
    def test_failure_recovery_and_stale_status(self):
        self.connect()
        self.a.outbox.clear()
        self.a.station_link.ping(None)
        self.flush(drop_ack=True)
        for t in (1031, 1062, 1093):
            self.mono.return_value = t
            self.a.station_link.poll()
            self.flush(drop_ack=True)
        notices = [m for m in self.a.outbox if m["kind"] == "partner_notice"]
        self.assertFalse(notices)
        self.assertEqual(set(), {m["recipient"] for m in notices})
        self.assertIn("Sand Filter - Readings unavailable.", status_message(self.a.snapshot()))
        self.a.station_link.ping(None)
        self.flush()
        self.assertFalse(self.a.station_link.failed)
        self.assertFalse(any("communications restored" in m["message"] for m in self.a.outbox))

    # Use the current encoder and enough records to guarantee multiple valid fragments.
    def list_frames(self, identifier):
        records = {
            f"+1206555{i:04d}": {
                "name": f"Member {i}",
                "periodic_status": False,
                "administrator": False,
            }
            for i in range(30)
        }
        wire = packets(
            identifier,
            {
                "kind": "list",
                "records": records,
                "revision": list_revision(records),
                "previous_revision": list_revision(self.b.subscriptions.cached_records()),
            },
        )
        self.assertGreater(len(wire), 1)
        return wire

    # A fifth transfer must wait, but a full buffer can still finish an admitted transfer.
    def test_bounded_incomplete_transfers(self):
        link = self.b.station_link
        ids = [f"{i:012X}" for i in range(5)]
        transfers = [self.list_frames(identifier) for identifier in ids]
        for wire in transfers[:4]:
            self.b.receive_sms(A, wire[0])
        admitted = {(A, identifier) for identifier in ids[:4]}
        self.assertEqual(set(link.incoming), admitted)
        self.b.receive_sms(A, transfers[4][0])
        self.assertEqual(set(link.incoming), admitted)
        for text in transfers[0][1:]:
            self.b.receive_sms(A, text)
        self.assertIn(ids[0], link.completed)
        self.b.receive_sms(A, transfers[4][0])
        self.assertEqual(set(link.incoming), {(A, identifier) for identifier in ids[1:]})

    # Expire from first arrival, even if the same part was repeated just before expiry.
    def test_incomplete_transfer_expires_after_ten_minutes(self):
        link = self.b.station_link
        identifier = "000000123456"
        first, second, *_ = self.list_frames(identifier)
        self.b.receive_sms(A, first)
        self.mono.return_value = 1599
        self.b.receive_sms(A, first)
        self.assertEqual(set(link.incoming[A, identifier]["parts"]), {0})
        self.mono.return_value = 1600
        self.b.receive_sms(A, second)
        self.assertEqual(set(link.incoming[A, identifier]["parts"]), {1})
        self.assertNotIn(identifier, link.completed)

    # Conflicting data must discard only the matching sender and transfer.
    def test_conflict_does_not_discard_another_senders_parts(self):
        from core.inter_monitor_protocol import check

        identifier = "000000123456"
        first = self.list_frames(identifier)[0]
        link = self.b.station_link
        for sender in (A, OTHER):
            self.b.receive_sms(sender, first)
        self.assertEqual(set(link.incoming), {(A, identifier), (OTHER, identifier)})
        chunk = ("0" if first[12] != "0" else "1") + first[13:]
        self.b.receive_sms(A, first[:10] + check(first[:10] + chunk) + chunk)
        self.assertEqual(link.last_error, "Conflicting transfer part")
        self.assertEqual(set(link.incoming), {(OTHER, identifier)})

    # Stop a real receive worker at a known boundary while the test acts as another worker.
    @contextmanager
    def paused_delivery(self, wire, owner, method):
        arrived, resume = threading.Event(), threading.Event()
        original = getattr(owner, method)

        # Keep the worker's current locks until the other thread has checked them.
        def pause(*args, **kwargs):
            arrived.set()
            self.assertTrue(resume.wait(5))
            return original(*args, **kwargs)

        # Deliver all parts serially, as on the monitor.
        def deliver():
            for text in wire:
                self.b.receive_sms(A, text)

        with patch.object(owner, method, pause), ThreadPoolExecutor(max_workers=1) as executor:
            worker = executor.submit(deliver)
            try:
                self.assertTrue(arrived.wait(5), method)
                yield
            finally:
                resume.set()
                worker.result(timeout=5)

    # Change partners only if the receive thread has released both locks in the right order.
    def retire_while_receiving(self):
        self.assertTrue(self.b.pairing.lock.acquire(blocking=False))
        try:
            self.assertTrue(self.b.lock.acquire(blocking=False))
            try:
                self.b.pairing.retire_relationship()
            finally:
                self.b.lock.release()
        finally:
            self.b.pairing.lock.release()

    # A pending failure report consumes duplicates and cannot acknowledge a retired sender.
    def test_failure_report_retired_during_storage(self):
        self.connect()
        self.b.outbox.clear()
        link = self.b.station_link
        identifier = "000000123456"
        wire = packets(
            identifier,
            {
                "kind": "event",
                "purpose": "delivery_failure",
                "text": "Delivery failed",
                "critical": False,
                "audience": "administrators",
                "notice_key": "delivery_failure",
                "order": [1, 1],
                "generated_at": 1000,
            },
        )
        with self.paused_delivery(wire, self.b.episodes, "flush"):
            self.assertIsNone(link.completed[identifier])
            for part in wire:
                link.receive(A, part)
            self.assertFalse(self.b.outbox)
            self.retire_while_receiving()
        self.assertNotIn(identifier, link.completed)
        self.assertFalse(self.b.outbox)

    # Resend the original answer on a retry without repeating work or refreshing its age.
    def test_cached_reports_are_bounded_and_replayed(self):
        link = self.b.station_link
        payload = {"kind": "status", "operation": "problem:a:1"}
        ids = [f"{i:012X}" for i in range(65)]
        with patch.object(link, "emit") as send:
            for identifier in ids[:64]:
                for part in packets(identifier, payload):
                    link.receive(A, part)
            self.assertEqual(list(link.completed), ids[:64])
            original = link.completed[ids[0]]
            with patch.object(self.b.problem_details, "local_text") as report:
                for part in packets(ids[0], payload):
                    link.receive(A, part)
                report.assert_not_called()
            self.assertEqual(send.call_count, 65)
            self.assertEqual(send.call_args.args[1], original)
            for part in packets(ids[-1], payload):
                link.receive(A, part)
            self.assertEqual(list(link.completed), ids[1:])

    # A completed transfer still belongs to the relationship that collected its last part.
    def test_relationship_retired_during_verification(self):
        identifier = "000000123456"
        link = self.b.station_link
        wire = packets(identifier, {"kind": "status", **self.a.station_link.exchange()})
        with self.paused_delivery(wire, self.b.monitor_setup, "verify"):
            self.retire_while_receiving()
        self.assertIsNone(link.remote)
        self.assertNotIn(identifier, link.completed)
        self.assertFalse(self.b.outbox)

    # Retrying LOG CLEAR must not erase incidents recorded after the first reply.
    def test_clear_retry_uses_original_decision(self):
        from core.problem_details import CLEAR_OPERATION

        self.connect()
        wire = packets(
            "000000123456", {"kind": "status", "operation": CLEAR_OPERATION, "text": OWNER}
        )
        details = self.b.problem_details
        with patch.object(details, "clear", wraps=details.clear) as clear:
            for _ in range(2):
                for part in wire:
                    self.b.receive_sms(A, part)
            clear.assert_called_once_with()

    def test_status_clear_rechecks_pair_after_permission_lookup(self):
        """A delayed administrator lookup must not clear warnings after a pairing change."""
        from core.station_link import STATUS_CLEAR_OPERATION

        self.connect()
        wire = packets(
            "000000123456", {"kind": "status", "operation": STATUS_CLEAR_OPERATION, "text": OWNER}
        )
        with patch.object(self.b, "review_status") as review:
            with self.paused_delivery(wire, self.b.subscriptions, "load"):
                self.retire_while_receiving()
            review.assert_not_called()
        self.assertFalse(self.b.station_link.completed)

    # A pairing change during the permission lookup must invalidate the pending clear.
    def test_clear_permission_cannot_follow_a_new_relationship(self):
        from core.problem_details import CLEAR_OPERATION

        self.connect()
        identifier = "000000123456"
        wire = packets(identifier, {"kind": "status", "operation": CLEAR_OPERATION, "text": OWNER})
        with patch.object(self.b.problem_details, "clear") as clear:
            with self.paused_delivery(wire, self.b.subscriptions, "administrator_info"):
                self.retire_while_receiving()
            clear.assert_not_called()
        self.assertNotIn(identifier, self.b.station_link.completed)

    # The pairing lock guards replica replacement without blocking polling or replying early.
    def test_replica_write_precedes_acknowledgment(self):
        identifier = "000000123456"
        link = self.b.station_link
        with self.paused_delivery(self.list_frames(identifier), self.b.subscriptions, "save"):
            self.assertFalse(self.b.pairing.lock.acquire(blocking=False))
            self.assertTrue(self.b.lock.acquire(blocking=False))
            try:
                self.assertNotIn(identifier, link.completed)
                self.assertIsNone(link.remote_revision)
            finally:
                self.b.lock.release()
        self.assertIn(identifier, link.completed)
        self.assertEqual(link.remote_revision, list_revision(self.b.subscriptions.cached_records()))

    # The eight pickoffs permit normal rest but eventually warn about missing activity.
    def test_sand_filter_rest_masking_low_level_and_metering(self):
        self.assertTrue(valid_record(sand(), self.b.c))
        self.assertFalse(valid_record(sand(), self.a.c))
        self.b.c["panel"]["dose_opportunity_seconds"] = 6
        self.b.c["panel"]["pump_modes"] = {"pump1": "auto", "pump2": "auto"}
        self.b.step(sand(stop_supply=True, lead_request=True, s1_request=True), mono=1000)
        for t in range(1, 8):
            self.b.step(sand(stop_supply=True, lead_request=True, s1_request=True), mono=1000 + t)
        self.assertNotIn("dose_activity_missing", self.b.s["alarms"])
        self.assertIn("pump_response_mismatch", self.b.s["alarms"])
        self.b.step(sand(pump1_running=True), mono=1008)
        self.b.step(sand(pump1_running=True), mono=1009)
        self.assertEqual(1, self.b.s["pumps"]["pump1"]["starts"])
        self.assertEqual(1, self.b.s["pumps"]["pump1"]["observed_runtime_seconds"])
        self.b.step(sand(control_power_ok=False, redundant_off_float=False), mono=1010)
        self.assertNotIn("redundant_off_low_level", self.b.s["alarms"])
        self.assertIn("control_power_failure", self.b.s["alarms"])
        text = self.b.request_sysinfo()
        self.assertIn("Pumping cycle", text)
        self.assertNotIn("Lead:", text)

    # Restart never restores remote readings as current or forgets a replicated audience.
    def test_restart_and_initial_setup_guards(self):
        self.connect()
        again = Engine(self.b.c)
        self.assertIsNone(again.station_link.remote)
        self.assertEqual(
            self.b.subscriptions.cached_records(), again.subscriptions.cached_records()
        )
        config = copy.deepcopy(self.a.c)
        config["partner"]["number"] = A
        with self.assertRaises(ValueError):
            validate(config)

    # Queue congestion cannot falsely acknowledge a septic notification responsibility.
    def test_full_queue_does_not_ack_event(self):
        self.connect()
        self.a.messages.pending.clear()
        for _i in range(self.a.messages.capacity):
            self.a.queue_message(0, "urgent", OWNER, 0)
        for text in packets(
            "000000123456", {"kind": "event", "text": "High water", "critical": True}
        ):
            self.a.receive_sms(B, text)
        self.assertNotIn("000000123456", self.a.station_link.completed)

    # A delayed old full list cannot undo a later acknowledged registration change.
    def test_old_list_cannot_overwrite_newer_replica(self):
        self.connect()
        old = self.a.subscriptions.cached_records()
        old = {n: {**v, "administrator": bool(v.get("administrator"))} for n, v in old.items()}
        payload = {
            "kind": "list",
            "records": old,
            "revision": list_revision(old),
            "previous_revision": list_revision({}),
        }
        self.a.receive_sms(OTHER, "UNSUBSCRIBE")
        self.mono.return_value = 1061
        self.a.station_link.poll()
        self.flush()
        self.b.station_link.completed.clear()  # Also exercise replay after loss of RAM history.
        for text in packets("000000199999", payload):
            self.b.receive_sms(A, text)
        self.assertNotIn(OTHER, self.b.subscriptions.cached_records())

    # Worst permitted Unicode labels remain within the bounded transfer budget.
    def test_unicode_names_fit_full_list(self):
        records = {
            "+1206555%04d" % i: {
                "name": "🚀" * 19 + ("%03d" % i),
                "periodic_status": False,
                "administrator": False,
            }
            for i in range(100)
        }
        wire = packets(
            "000000123456", {"kind": "list", "records": records, "revision": list_revision(records)}
        )
        self.assertLessEqual(len(wire), 192)
        self.assertTrue(all(len(part) <= 160 for part in wire))

    # Reject CRC damage, legacy packets and metadata edits without applying any state.
    def test_crc_rejects_human_typed_damaged_and_reidentified_packets(self):
        self.connect()
        before = self.b.subscriptions.cached_records()
        payload = {"kind": "status", **self.a.station_link.exchange()}
        wire = packets("000000123456", payload)
        malformed = ["SM1:000000123456:0:1:AAAA", "SM2:typed by hand"]
        for text in wire:
            from targets.simulator.exchange_view import corrupt_text

            malformed.append(corrupt_text(text))
        for text in malformed:
            self.b.receive_sms(A, text)
        self.assertGreater(self.b.anomaly_summary()["invalid"]["count"], 0)
        self.assertEqual(before, self.b.subscriptions.cached_records())
        self.b.station_link.remote = None
        for text in wire:
            self.b.receive_sms(A, text[:2] + ("0" if text[2] != "0" else "1") + text[3:])
        self.assertIsNone(self.b.station_link.remote)
        for text in wire:
            self.b.receive_sms(A, text)
        self.assertIsNotNone(self.b.station_link.remote)

    # Never create a pending pairing operation from a corrupted discovery offer.
    def test_corrupt_pairing_offer_has_no_management_side_effect(self):
        self.b.station_link.enabled = False
        self.b.station_link.number = None
        for text in packets("000000111111", {"kind": "pair_offer", "tx": "222222222222"}):
            from targets.simulator.exchange_view import corrupt_text

            self.b.receive_sms(A, corrupt_text(text))
        self.assertIsNone(self.b.pairing.op)
        self.assertFalse(self.b.station_link.enabled)

    # Malformed payloads cannot install a list, update observations, or acknowledge ownership.
    def test_malformed_payload_matrix_leaves_valid_state_intact(self):
        import zlib
        from core.inter_monitor_protocol import number, check, CHUNK

        self.connect()
        before = self.b.subscriptions.cached_records()
        bad = [
            b"not json",
            b"[]",
            b"null",
            b'{"kind": []}',
            b'{"kind":"ack","reply":{}}',
            b'{"kind":"unknown"}',
            b'{"kind":"status","status":{}}',
            b"[null,[-1]]",
        ]
        for i, raw in enumerate(bad):
            body = number(int.from_bytes(b"\x01" + zlib.compress(raw), "big"))
            chunks = [body[j : j + CHUNK] for j in range(0, len(body), CHUNK)]
            for n, chunk in enumerate(chunks):
                head = "@A" + number(100 + i, 4) + number(n, 2) + number(len(chunks), 2)
                self.b.receive_sms(A, head + check(head + chunk) + chunk)
        self.assertEqual(before, self.b.subscriptions.cached_records())
        self.assertGreaterEqual(self.b.anomaly_summary()["invalid"]["count"], len(bad))

    # Reject over-sized data before dispatch.
    def test_bounded_decompression(self):
        import zlib
        from core.inter_monitor_protocol import number, check, CHUNK

        raw = b"x" * 40000
        body = number(int.from_bytes(b"\x01" + zlib.compress(raw), "big"))
        chunks = [body[i : i + CHUNK] for i in range(0, len(body), CHUNK)]
        for i, chunk in enumerate(chunks):
            head = "@A" + number(100, 4) + number(i, 2) + number(len(chunks), 2)
            self.b.receive_sms(A, head + check(head + chunk) + chunk)
        self.assertIn("oversized", self.b.station_link.last_error)

    # A damaged ACK leaves responsibility pending until a valid retry succeeds.
    def test_corrupt_ack_then_retry_recovers_without_duplicate_notification(self):
        self.connect()
        self.a.outbox.clear()
        self.b.station_link.notification("High water", True)

        # Deliver the request and corrupt only acknowledgments on the return path.
        def send(number, text, stamp):
            if number == B:
                damaged = text[:10] + ("0" if text[10] != "0" else "1") + text[11:]
                self.b.receive_sms(A, damaged)
            return "TEST_ONLY"

        for _ in range(100):
            first = self.b.messages.send_one(
                lambda n, t, s: (self.a.receive_sms(B, t) if n == A else None) or "TEST_ONLY",
                self.b.lock,
            )
            second = self.a.messages.send_one(send, self.a.lock)
            if not first and not second:
                break
        self.assertTrue(self.b.station_link.pending)
        self.mono.return_value = 1060
        self.b.station_link.poll()
        self.flush()
        self.assertFalse(self.b.station_link.pending)
        self.assertEqual(
            len(
                [
                    m
                    for m in self.a.outbox
                    if m["recipient"] == OWNER and "High water" in m["message"]
                ]
            ),
            1,
        )

    # Report old input age separately even when the cellular round trip just succeeded.
    def test_reading_age_is_independent_of_link_verification(self):
        self.connect()
        self.a.station_link.remote["status"]["input_age_seconds"] = 3600
        self.a.station_link.remote["status"]["quality"] = "stale"
        self.a.station_link.remote["received_mono"] = 1000
        self.a.station_link.last_verified_mono = 1000
        text = status_message(self.a.snapshot())
        self.assertIn("Last readings 1 hour ago", text)
        self.assertIn("Last successful contact: less than 1 sec ago.", text)
        self.assertNotIn("working", text)
        self.assertNotIn("(current)", text)
        self.assertNotIn("(current)", self.a.request_sysinfo())

    # Late validation failures must leave previously accepted observations and activity intact.
    def test_invalid_exchange_is_atomic(self):
        self.connect()
        from copy import deepcopy

        baseline = deepcopy(self.a.station_link.remote)
        for field, value in (
            ("running", "yes"),
            ("last_seen_running", float("inf")),
            ("last_run_time_uncertain", 3),
        ):
            payload = deepcopy(self.b.station_link.exchange())
            payload["status"]["pumps"]["pump1"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.a.station_link.accept_exchange(payload)
            self.assertEqual(self.a.station_link.remote, baseline)
        payload = deepcopy(self.b.station_link.exchange())
        payload["status"]["pumps"]["pump1"]["last_seen_running"] = float("nan")
        self.a.daily_status.state["activity"] = False
        with self.assertRaises(ValueError):
            self.a.station_link.accept_exchange(payload)
        self.assertFalse(self.a.daily_status.state["activity"])
        self.assertEqual(self.a.station_link.remote, baseline)

    # Local operation continues through a link outage; restoration publishes changed totals/history.
    def test_physical_changes_during_outage_are_visible_after_recovery(self):
        self.connect()
        self.a.station_link.ping(None)
        self.b.station_link.ping(None)
        self.flush(drop_ack=True)
        for second in (1031, 1062, 1093):
            self.mono.return_value = second
            for engine in self.engines:
                engine.station_link.poll()
            self.flush(drop_ack=True)
        self.assertTrue(self.a.station_link.failed)
        self.mono.return_value = 1094
        self.b.step(sand())
        self.mono.return_value = 1095
        self.b.step(sand(high_water=True, stop_supply=True, lead_request=True, pump1_running=True))
        self.assertIn("high_water", self.b.s["alarms"])
        self.flush(drop_ack=True)
        self.mono.return_value = 1096
        self.b.step(sand(high_water=True, stop_supply=True, lead_request=True, pump1_running=True))
        self.mono.return_value = 1097
        self.b.step(sand())
        self.assertIn("high_water", self.b.s["alarms"])
        for second in range(1098, 1398):
            self.mono.return_value = second
            self.b.step(sand())
        self.assertNotIn("high_water", self.b.s["alarms"])
        self.flush(drop_ack=True)
        self.a.station_link.ping(None)
        self.b.station_link.ping(None)
        self.flush()
        remote = self.a.station_link.remote["status"]
        self.assertNotIn("high_water", remote["alarms"])
        self.assertNotIn("starts", remote["pumps"]["pump1"])
        self.assertNotIn("observed_runtime_seconds", remote["pumps"]["pump1"])
        self.assertIsNotNone(remote["last_abnormal"])
        self.assertFalse(self.a.station_link.failed)

    # Scheduled checks notify all subscribers once and announce communication recovery.
    def test_two_hour_defaults_retry_visibility_and_recovery_notice(self):
        from core.configuration import load

        self.assertEqual(load("targets/simulator/config.json")["partner"]["interval_seconds"], 7200)
        self.assertEqual(load("targets/advantech/config.json")["partner"]["interval_seconds"], 7200)
        self.connect()
        self.a.outbox.clear()
        self.b.outbox.clear()
        self.a.station_link.config["interval_seconds"] = 3600
        self.a.station_link.next_check = 4600
        self.mono.return_value = 4599
        self.a.station_link.poll()
        self.assertFalse(self.a.station_link.pending)
        self.mono.return_value = 4600
        self.a.station_link.poll()
        self.flush(drop_ack=True)
        self.assertTrue(self.a.station_link.pending)
        self.mono.return_value = 4631
        self.a.station_link.poll()
        self.flush(drop_ack=True)
        self.assertIn("retrying", self.a.station_link.link_line())
        for second in (4662, 4693):
            self.mono.return_value = second
            self.a.station_link.poll()
            self.flush(drop_ack=True)
        self.assertIn("no reply", self.a.station_link.link_line())
        self.assertIn("may have lost power or cellular service", self.a.station_link.link_line())
        self.a.station_link.ping(None)
        self.flush()
        self.assertNotIn("may have lost power", self.a.station_link.link_line())
        self.assertIn("working", self.a.station_link.link_line())
        self.assertNotIn("WARNING", self.a.station_link.link_line())
        messages = [m["message"] for m in self.a.outbox if m["recipient"] == OWNER]
        self.assertEqual(sum("can't reach" in m for m in messages), 1)
        self.assertEqual(sum("Communication with" in m for m in messages), 1)

    # Primary exchanges recur at two hours; the secondary speaks only after an overdue primary.
    def test_primary_schedule_and_secondary_overdue(self):
        self.connect()
        for engine in self.engines:
            engine.station_link.config["interval_seconds"] = 7200
            engine.station_link.next_check = 8200
        self.a.outbox.clear()
        self.b.outbox.clear()
        self.mono.return_value = 8199
        self.a.station_link.poll()
        self.b.station_link.poll()
        self.assertFalse(self.a.station_link.pending)
        self.assertFalse(self.b.station_link.pending)
        self.mono.return_value = 8200
        self.a.station_link.poll()
        self.assertTrue(self.a.station_link.pending)
        self.flush()
        self.b.station_link.poll()
        self.assertFalse(self.b.station_link.pending)
        self.mono.return_value = 15701
        self.b.station_link.poll()
        self.assertTrue(self.b.station_link.pending)

    # Both roles use their actual partner names, directly reaching the replicated phone list.
    def test_outage_once_both_directions_self_probe_and_recovery(self):
        self.connect()
        for engine in self.engines:
            link = engine.station_link
            link.name = "Custom Partner"
            engine.outbox.clear()
            link.start("status", link.exchange())
        self.flush(drop_ack=True)
        for second in (1031, 1062, 1093):
            self.mono.return_value = second
            for engine in self.engines:
                engine.station_link.poll()
            self.flush(drop_ack=True)
        for engine in self.engines:
            notices = [m for m in engine.outbox if "can't reach" in m["message"]]
            self.assertEqual({m["recipient"] for m in notices}, {OWNER, OTHER})
            self.assertEqual(len(notices), 2)
            self.assertTrue(
                all(
                    "The "
                    + engine.c["system_name"]
                    + " monitor can't reach the Custom Partner monitor"
                    in m["message"]
                    and "You can text STATUS directly to Custom Partner" in m["message"]
                    for m in notices
                )
            )
            number = "(206) 555-0181" if engine is self.a else "(206) 555-0180"
            self.assertTrue(
                all("Custom Partner at " + number + "." in m["message"] for m in notices)
            )
            self.assertIsNotNone(engine.self_text.pending)
            engine.station_link.notify_outage()
            self.assertEqual(sum("can't reach" in m["message"] for m in engine.outbox), 2)
            self.assertFalse(any(m.get("_partner_transfer") for m in notices))
        self.a.station_link.ping(None)
        self.b.station_link.ping(None)
        self.flush()
        for engine in self.engines:
            self.assertFalse(engine.station_link.outage_notified)
            restored = [
                m
                for m in engine.outbox
                if "Communication with" in m["message"]
                and m["status"] in ("TEST_ONLY", "SUBMITTED")
            ]
            self.assertEqual(len(restored), 2)
            self.assertTrue(all("septic system is normal" not in m["message"] for m in restored))

    # Probe correlation, expiry and late duplicates cannot trigger commands or count as strangers.
    def test_self_text_validation_expiry_and_duplicate_handling(self):
        probe = self.a.self_text
        self.assertIn("Testing", probe.start())
        token = probe.pending["token"]
        self.assertLessEqual(len(token), 160)
        self.assertEqual(token, prepare_incoming_sms(token, {})["message"])
        self.assertIn("in progress", probe.start())
        probe.receive(B, token)
        self.assertIsNotNone(probe.pending)
        self.a.receive_sms(A, "SCHECK" + "F" * 24)
        self.assertIsNotNone(probe.pending)
        self.a.receive_sms(A, token)
        self.assertIsNone(probe.pending)
        self.assertEqual(probe.result, "Text message sent and received.")
        count = len(self.a.outbox)
        self.a.receive_sms(A, token)
        self.assertEqual(len(self.a.outbox), count)
        self.assertEqual(self.a.unexpected_messages, 0)
        self.mono.return_value = 1040
        probe.start()
        late = probe.pending["token"]
        self.mono.return_value = 1340
        probe.poll()
        self.assertIsNone(probe.pending)
        self.assertIn("could not be verified", probe.result)
        self.a.receive_sms(A, late)
        self.assertIn("could not be verified", probe.result)
        self.assertEqual(self.a.unexpected_messages, 0)
        probe.start()
        probe.pending["record"]["status"] = "FAILED"
        probe.poll()
        self.assertEqual(probe.result, "Could not send the test text message.")

    # A manual link check or disabled pairing does not raise an unsolicited outage warning.
    def test_manual_failure_and_disabled_link_stay_quiet(self):
        self.connect()
        self.a.outbox.clear()
        self.a.station_link.ping(None)
        self.flush(drop_ack=True)
        for second in (1031, 1062, 1093):
            self.mono.return_value = second
            self.a.station_link.poll()
            self.flush(drop_ack=True)
        self.assertFalse(self.a.station_link.outage_notified)
        self.assertFalse(any("can't reach" in m["message"] for m in self.a.outbox))
        self.a.station_link.service = "absent"
        self.a.station_link.notify_outage()
        self.assertFalse(self.a.station_link.outage_notified)

    # Hold Lakeside's engine lock while another thread runs work; return its progress meanwhile.
    def while_locked(self, work, observe):
        worker = threading.Thread(target=work, daemon=True)
        with self.a.lock:
            worker.start()
            worker.join(0.3)
            during = (worker.is_alive(), observe())
        worker.join(5)
        self.assertFalse(worker.is_alive())
        return during

    # Other workers allocate and register transfers only under the lock poll() holds.
    def test_transfer_allocation_waits_for_engine_lock(self):
        link = self.a.station_link
        identifiers = []
        self.assertEqual(
            self.while_locked(
                lambda: identifiers.append(link.transfer_id()), lambda: list(identifiers)
            ),
            (True, []),
        )
        self.assertEqual(len(identifiers), 1)
        before, payload, started = dict(link.pending), link.exchange(), []
        self.assertEqual(
            self.while_locked(
                lambda: started.append(link.start("status", payload)), lambda: dict(link.pending)
            ),
            (True, before),
        )
        self.assertIn(started[0], link.pending)

    # start() returns the identifier it registered, and None once the transfer bound is full.
    def test_start_returns_registered_identifier_until_bound(self):
        link = self.a.station_link
        started = [link.start("status", link.exchange()) for _ in range(9)]
        self.assertEqual(len(link.pending), 8)
        self.assertTrue({identifier for identifier in started if identifier} <= set(link.pending))
        self.assertIsNone(started[-1])

    # A transfer finished earlier in the same poll pass is skipped, not deleted twice.
    def test_poll_skips_transfer_finished_earlier_in_pass(self):
        link = self.a.station_link
        notice = {
            "text": "Notice",
            "critical": False,
            "audience": "subscribers",
            "notice_key": None,
            "order": [0, 1],
        }
        link.start("event", dict(notice))
        link.start("event", dict(notice, order=[0, 2]))
        first, second = list(link.pending)[-2:]

        def obsolete():
            link.pending.pop(second, None)
            return False

        link.pending[first]["is_current"] = obsolete
        link.pending[second]["is_current"] = lambda: False
        link.poll()
        self.assertNotIn(first, link.pending)
        self.assertNotIn(second, link.pending)

    # The receive worker's replica-reply cleanup waits for the sender's polling lock.
    def test_list_recovery_reply_waits_for_engine_lock(self):
        from core.phone_list_recovery import receive

        link = self.a.station_link
        request_id = "0123456789abcdef"
        self.a.subscriptions.degrade(ValueError("unreadable phone list"))
        self.a.subscriptions.recovery_id = request_id
        request = link.start("list_recovery_request", {"request_id": request_id})
        reply = {
            "kind": "list_recovery_reply",
            "request_id": request_id,
            "records": {},
            "revision": list_revision({}),
        }
        self.assertEqual(
            self.while_locked(lambda: receive(link, reply), lambda: request in link.pending),
            (True, True),
        )
        self.assertNotIn(request, link.pending)
