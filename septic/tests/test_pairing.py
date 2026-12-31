"""Exercise management through real queues and firmware framing, without hardware."""

from concurrent.futures import ThreadPoolExecutor
import copy
from pathlib import Path
import threading
from unittest.mock import patch
from core.monitoring_engine import Engine
from core.pairing import read_pairing
from core.station_link import list_revision
from tests.station_fixture import A, B, OTHER, OWNER, StationPair


class PairingTests(StationPair):
    # Begin with independent configured devices, as in a staged field installation.
    def independent(self):
        for engine in self.engines:
            engine.pairing.commit({"service": "absent"})
        self.b.subscriptions.save({})

    # Approve through the protected service path, retaining the selected progress recipient.
    def add_pair(self):
        self.a.pairing.command(OWNER, "PAIR ADD " + B, web=True)
        self.flush()
        code = self.a.pairing.op["code"]
        self.b.pairing.command(OWNER, "PAIR CONFIRM " + code, web=True)
        self.flush()

    # Stop after service approval, before the coordinator's list reaches the candidate.
    def candidate_list(self):
        self.independent()
        self.a.pairing.command(OWNER, "PAIR ADD " + B, web=True)
        self.flush()
        op = self.a.pairing.op
        self.b.pairing.command(OWNER, "PAIR CONFIRM " + op["code"], web=True)
        self.assertEqual(self.b.pairing.op["phase"], "confirmed")
        records = self.a.subscriptions.cached_records()
        return {
            "kind": "pair_list",
            "tx": op["tx"],
            "records": records,
            "revision": list_revision(records),
            "base_revision": self.b.pairing.op["local_revision"],
        }

    # Only the selected endpoint, transaction and phase may advance an approved list.
    def test_candidate_rejects_unrelated_progress(self):
        payload = self.candidate_list()
        pairing = self.b.pairing
        other_tx = "F" * 12 if payload["tx"] != "F" * 12 else "0" * 12
        before = copy.deepcopy(pairing.op)
        with patch.object(pairing, "reply") as reply, patch.object(pairing, "save") as save:
            for sender, message in (
                (OTHER, payload),
                (A, dict(payload, tx=other_tx)),
                (A, dict(payload, kind="pair_finish")),
                (A, dict(payload, kind="pair_activated")),
                (OTHER, dict(payload, kind="pair_abort")),
            ):
                self.assertTrue(pairing.receive(sender, message))
            with self.assertRaisesRegex(ValueError, "Invalid pairing transaction"):
                pairing.receive(A, dict(payload, tx="invalid"))
            reply.assert_not_called()
            save.assert_not_called()
        self.assertEqual(pairing.op, before)
        self.assertFalse(self.b.station_link.active)

    # Block the actual write and check both lock owners from a separate thread.
    def test_staging_keeps_polling_free_and_replies_only_after_save(self):
        payload = self.candidate_list()
        pairing = self.b.pairing
        writing, resume = threading.Event(), threading.Event()
        save = pairing.save

        # The worker must retain pairing ownership until the record is durable.
        def pause_save():
            writing.set()
            self.assertTrue(resume.wait(5))
            save()

        with (
            patch.object(pairing, "save", pause_save),
            patch.object(pairing, "reply") as reply,
            ThreadPoolExecutor(max_workers=1) as workers,
        ):
            work = workers.submit(pairing.receive, A, payload)
            try:
                self.assertTrue(writing.wait(5))
                self.assertFalse(pairing.lock.acquire(blocking=False))
                self.assertTrue(self.b.lock.acquire(blocking=False))
                self.b.lock.release()
                reply.assert_not_called()
                self.assertIsNone(read_pairing(pairing.path)["candidate"])
            finally:
                resume.set()
                self.assertTrue(work.result(timeout=5))
            reply.assert_called_once_with(A, "pair_staged", payload["tx"])
        self.assertEqual(read_pairing(pairing.path)["candidate"]["records"], payload["records"])
        self.assertFalse(self.b.station_link.active)

    # A failed write sends an error, never an acknowledgment for an unsaved list.
    def test_failed_stage_is_not_acknowledged(self):
        payload = self.candidate_list()
        pairing = self.b.pairing
        with (
            patch.object(pairing, "save", side_effect=OSError("storage unavailable")),
            patch.object(pairing, "reply") as reply,
        ):
            self.assertTrue(pairing.receive(A, payload))
        self.assertTrue(pairing.runtime_error)
        reply.assert_called_once_with(A, "pair_error", payload["tx"], reason=pairing.runtime_error)
        self.assertIsNone(read_pairing(pairing.path)["candidate"])
        self.assertFalse(self.b.station_link.active)

    # Repeated confirmations must retain both frozen lists and the original choice deadline.
    def test_repeated_confirmation_while_choosing_lists(self):
        self.independent()
        self.b.subscriptions.command(OTHER, "SUBSCRIBE Candidate")
        self.add_pair()
        pairing = self.a.pairing
        self.assertEqual(pairing.op["phase"], "list_choice")
        before = copy.deepcopy(pairing.op)
        self.mono.return_value += 30
        with patch.object(pairing, "reply") as reply, patch.object(pairing, "save") as save:
            self.assertTrue(pairing.receive(B, {"kind": "pair_confirmed", "tx": before["tx"]}))
            reply.assert_called_once_with(
                B, "pair_ready", before["tx"], identity=pairing.identity(), list_choice=True
            )
            save.assert_not_called()
        self.assertEqual(pairing.op, before)
        self.assertEqual(read_pairing(pairing.path)["pending"], before)

    # A lost final reply can be reissued after restart without a second commit or list write.
    def check_restart_replay(self, kind, response):
        tx = self.b.pairing.state["completed_tx"]
        restarted = Engine(self.b.c)
        pairing = restarted.pairing
        self.assertIsNone(pairing.op)
        with patch.object(pairing, "commit") as commit, patch.object(pairing, "reply") as reply:
            self.assertTrue(pairing.receive(A, {"kind": kind, "tx": tx}))
            reply.assert_called_once_with(A, response, tx)
            commit.assert_not_called()
        return restarted

    # Rollback after restart still needs the original transaction and sender.
    def test_final_reply_and_abort_after_restart(self):
        self.independent()
        self.add_pair()
        restarted = self.check_restart_replay("pair_finish", "pair_finished")
        pairing = restarted.pairing
        tx = pairing.state["completed_tx"]
        abort = {"kind": "pair_abort", "tx": tx}
        pairing.receive(OTHER, abort)
        pairing.receive(A, dict(abort, tx=f"{int(tx, 16) ^ 1:012X}"))
        self.assertTrue(restarted.station_link.active)
        pairing.receive(A, abort)
        self.assertFalse(restarted.station_link.active)
        self.assertIsNone(read_pairing(pairing.path)["rollback"])
        self.assertEqual(restarted.subscriptions.cached_records(), {})

    # Removing the partner clears its number, but a repeated final request still gets a reply.
    def test_remove_reply_after_restart(self):
        self.connect()
        self.a.pairing.command(OWNER, "PAIR REMOVE", web=True)
        self.a.pairing.command(OWNER, "PAIR CONFIRM " + self.a.pairing.op["code"], web=True)
        self.flush()
        restarted = self.check_restart_replay("pair_apply_change", "pair_changed")
        self.assertEqual(restarted.station_link.service, "removed")
        self.assertIsNone(restarted.station_link.number)

    # At detach, only the former sibling can acknowledge its own removal.
    def test_replacement_waits_for_old_endpoint(self):
        self.independent()
        old = "+12065550199"
        self.a.pairing.commit({"service": "enabled", "name": "Former", "number": old})
        self.add_pair()
        pairing = self.a.pairing
        self.assertEqual(pairing.op["phase"], "detach")
        self.assertEqual(self.a.station_link.number, B)
        receipt = {"kind": "pair_detached", "tx": pairing.op["tx"]}
        pairing.receive(B, receipt)
        self.assertEqual(pairing.op["endpoint"], old)
        pairing.receive(old, receipt)
        self.assertIsNone(pairing.op)
        self.assertEqual(self.a.station_link.number, B)

    # A previously unregistered candidate completes discovery, list copy and activation.
    def test_initial_pairing_is_sms_only(self):
        self.independent()
        self.a.subscriptions.set_administrator(OTHER, True)
        self.add_pair()
        for engine in self.engines:
            self.assertTrue(engine.station_link.active)
            self.assertIsNone(engine.pairing.op)
        self.assertEqual(
            list_revision(self.a.subscriptions.cached_records()),
            list_revision(self.b.subscriptions.cached_records()),
        )
        self.assertTrue(any("Pairing complete" in m["message"] for m in self.a.outbox))
        self.assertTrue(
            any(
                m["kind"] == "partner_notice" and "completed pairing" in m["message"]
                for m in self.a.outbox
            )
        )

    # Legacy labels cannot change role names. Independent preconfigured sites retain their labels.
    def test_pairing_normalizes_legacy_names(self):
        self.independent()
        self.a.c.update(system_name="Harbor Transfer", site_name="Harbor Association")
        self.b.c.update(system_name="Ridge Treatment", site_name="")
        self.add_pair()
        self.assertEqual(self.a.c["site_name"], "Harbor Association")
        self.assertEqual(self.a.station_link.name, "Sand Filter")
        self.assertEqual(self.b.station_link.name, "Lift Station")
        self.assertEqual(self.a.c["partner"]["name"], "Sand Filter")
        self.assertEqual(self.b.c["partner"]["name"], "Lift Station")
        self.assertEqual(self.a.c["station_role"], "lakeside")
        self.assertEqual(self.b.c["station_role"], "sand_filter")

    # In-service commands are permission checked; approval is tied to one phone.
    def test_permissions_wrong_confirmation_and_serialization(self):
        self.independent()
        self.assertIn("Service Sign-In", self.a.receive_sms(OTHER, "PAIR ADD " + B))
        self.a.pairing.command(OWNER, "PAIR ADD " + B, web=True)
        self.flush()
        self.assertIn("already in progress", self.a.pairing.command(OWNER, "PAIR REMOVE", web=True))
        code = self.a.pairing.op["code"]
        self.assertIn("Service Sign-In", self.b.receive_sms(OTHER, "PAIR CONFIRM " + code))
        self.assertFalse(self.b.station_link.active)
        self.assertFalse(any(m["kind"] == "partner_notice" for m in self.a.outbox))

    # Disable both ends, permit a diagnostic ping, then resume from the remote station.
    def test_disable_ping_does_not_enable_and_resume_from_sand_filter(self):
        self.independent()
        self.add_pair()
        self.a.pairing.command(OWNER, "PAIR OFFLINE", web=True)
        code = self.a.pairing.op["code"]
        self.a.pairing.command(OWNER, "PAIR CONFIRM " + code, web=True)
        self.flush()
        self.assertFalse(self.a.station_link.active)
        self.assertFalse(self.b.station_link.active)
        self.assertEqual(self.a.station_link.service, "disabled")
        self.a.receive_sms(OTHER, "PING 3")
        self.flush()
        self.assertFalse(self.a.station_link.active)
        self.assertFalse(self.b.station_link.active)
        results = [
            m["message"]
            for m in self.a.outbox
            if f"Text message link to {self.a.station_link.name}: OK. 3 of 3 checks passed."
            in m["message"]
        ]
        self.assertEqual(1, len(results))
        self.assertNotIn("Pump", results[0])
        self.b.pairing.command(OWNER, "PAIR ENABLE", web=True)
        self.flush()
        self.assertTrue(self.a.station_link.active)
        self.assertTrue(self.b.station_link.active)

    # Removal hides peer output, restores replica authority, and remembers the old identity.
    def test_remove_and_readd_without_number(self):
        self.independent()
        self.add_pair()
        self.a.pairing.command(OWNER, "PAIR REMOVE", web=True)
        self.a.pairing.command(OWNER, "PAIR CONFIRM " + self.a.pairing.op["code"], web=True)
        self.flush()
        self.assertFalse(self.b.subscriptions.read_only)
        self.assertIsNone(self.b.station_link.number)
        self.assertNotIn("Link Between Monitors", self.a.request_sysinfo())
        self.a.pairing.command(OWNER, "PAIR ADD", web=True)
        self.flush()
        self.assertEqual(B, self.a.pairing.op["target"])
        self.b.pairing.command(OWNER, "PAIR CONFIRM " + self.a.pairing.op["code"], web=True)
        self.flush()
        self.assertIsNotNone(self.a.pairing.list_choices())
        self.a.pairing.choose_list("lakeside")
        self.flush()
        self.assertTrue(self.b.station_link.active)

    # A pairing change drops relays still addressed to the old partner and finishes resetting the link.
    def test_change_with_pending_relay_resets_the_link(self):
        link = self.b.station_link
        identifier = link.start(
            "event",
            {
                "text": "Notice",
                "critical": False,
                "audience": "subscribers",
                "notice_key": None,
                "order": [0, 1],
            },
        )
        self.assertIn(identifier, link.pending)
        self.assertTrue(
            any(row[2].get("_partner_transfer") == identifier for row in self.b.messages.pending)
        )
        self.b.pairing.commit({"service": "absent"}, retain_previous=False)
        self.assertEqual({}, link.pending)
        self.assertFalse(
            any(row[2].get("_partner_transfer") == identifier for row in self.b.messages.pending)
        )
        self.assertIsNone(link.remote)
        self.assertEqual("absent", link.service)

    # A failed candidate leaves the previous pair unchanged and emits no admin completion.
    def test_no_response_preserves_pair_and_reports_failure(self):
        old = copy.deepcopy(self.a.c["partner"])
        self.a.pairing.command(OWNER, "PAIR ADD +12065550199", web=True)
        self.flush(drop_ack=True)
        for t in (1031, 1062, 1093):
            self.mono.return_value = t
            self.a.pairing.poll()
            self.flush(drop_ack=True)
        self.assertEqual(old, self.a.c["partner"])
        self.assertIsNone(self.a.pairing.op)
        self.assertTrue(
            any(
                "check power and cellular service at (206) 555-0199." in m["message"]
                for m in self.a.outbox
            )
        )
        self.assertFalse(any(m["kind"] == "partner_notice" for m in self.a.outbox))

    # The surviving monitor can deliberately suspend an unreachable sibling.
    def test_disable_unreachable_peer_and_persist_setting(self):
        self.a.pairing.command(OWNER, "PAIR DISABLE", web=True)
        self.a.pairing.command(OWNER, "PAIR CONFIRM " + self.a.pairing.op["code"], web=True)
        for t in (1031, 1062, 1093):
            self.mono.return_value = t
            self.a.pairing.poll()
            self.flush(drop_ack=True)
        self.assertFalse(self.a.station_link.active)
        again = Engine(self.a.c)
        self.assertFalse(again.station_link.active)
        self.assertEqual(B, again.station_link.number)
        self.assertTrue(
            any(
                self.a.station_link.name in m["message"] and "could not be updated" in m["message"]
                for m in self.a.outbox
            )
        )

    # A candidate restart after staging resumes the idempotent activation handshake.
    def test_restart_after_staging(self):
        self.independent()
        self.a.pairing.command(OWNER, "PAIR ADD " + B, web=True)
        self.flush()
        self.b.pairing.command(OWNER, "PAIR CONFIRM " + self.a.pairing.op["code"], web=True)
        # Stop before coordinator consumes the candidate's staged acknowledgment.
        for _ in range(100):

            def to_b(number, text, stamp):
                if number == B:
                    self.b.receive_sms(A, text)
                return "TEST_ONLY"

            def to_a(number, text, stamp):
                if number == A:
                    self.a.receive_sms(B, text)
                return "TEST_ONLY"

            self.b.messages.send_one(to_a, self.b.lock)
            self.a.messages.send_one(to_b, self.a.lock)
            if self.b.pairing.state.get("candidate"):
                break
        self.assertIsNotNone(self.b.pairing.state.get("candidate"))
        # Let a new process retain prepared state and reply to retried activation.
        self.b = Engine(self.b.c)
        self.engines[1] = self.b
        self.mono.return_value = 1031
        self.a.pairing.poll()
        self.flush()
        # If only the staged acknowledgment was lost, primary resends the full list.
        for t in (1062, 1093):
            self.mono.return_value = t
            self.a.pairing.poll()
            self.flush()
        self.assertTrue(self.a.station_link.active)
        self.assertTrue(self.b.station_link.active)

    # PING accepts bounded counts and never sends a septic-status reply.
    def test_public_repeated_ping_validation_and_one_result(self):
        self.connect()
        self.a.outbox.clear()
        for command in ("PING 0", "PING 6", "PING -1", "PING two", "PING 2 extra"):
            self.assertIn("PING works on its own", self.a.receive_sms(OTHER, command))
        self.a.outbox.clear()
        self.a.receive_sms(OTHER, "PING 5")
        self.flush()
        result = [r["message"] for r in self.a.outbox if r["recipient"] == OTHER]
        self.assertEqual(1, len(result))
        self.assertIn("5 of 5", result[0])
        self.assertNotIn("Pump", result[0])

    # Both directions' invalid counts are receiver observations, not inferred failures.
    def test_sysinfo_anomaly_directions_and_silent_success(self):
        self.a.c["system_name"] = "Lakeside"
        self.b.c["system_name"] = "Sand Filter"
        self.a.receive_sms(OTHER, "what is this")
        self.a.receive_sms(B, "@ABROKEN")
        self.b.receive_sms(A, "@ABROKEN")
        self.b.receive_sms(A, "@ABROKEN")
        self.connect()
        self.a.receive_sms(OTHER, "STATUS DETAILS")
        self.flush()
        text = next(
            m["message"]
            for m in reversed(self.a.outbox)
            if m["recipient"] == OTHER and "Regular Pumping" in m["message"]
        )
        self.assertIn("Unrecognized messages: 1; latest", text)
        link = text
        self.assertIn("1 invalid msg from Sand Filter;", link)
        self.assertIn("2 invalid msgs from " + self.b.station_link.name + ";", link)
        for unwanted in ("checks passed", "Metrics age", "Phone list: synchronized"):
            self.assertNotIn(unwanted, text)
        self.assertIn("Phone: (206) 555-0180", text)
        self.assertLess(text.index("Phone:"), text.index("Monitor running for:"))
        self.assertLess(text.index("Memory available:"), text.index("Software:"))

    # All operational and monitor details occur in two consistent named groups, then one link group.
    def test_sysinfo_groups_stations_without_repeating_status(self):
        self.connect()
        self.a.receive_sms(OTHER, "STATUS DETAILS")
        self.flush()
        text = next(
            m["message"]
            for m in reversed(self.a.outbox)
            if m["recipient"] == OTHER and "Regular Pumping" in m["message"]
        )
        self.assertEqual(
            text.splitlines().count(self.a.c["system_name"]),
            2 if self.a.c["system_name"] == self.b.c["system_name"] else 1,
        )
        self.assertEqual(text.count("Regular Pumping"), 2)
        self.assertEqual(text.splitlines().count("Monitor"), 2)
        self.assertNotIn("Link Between Monitors", text)
        self.assertNotIn("last verified", text)
        self.assertIn(" working.", text)
        self.assertEqual(text.count(self.a.station_link.link_line(reply_received=True)), 1)
        self.assertNotIn("Septic System Status", text)
        for source in (self.a, self.b):
            for field in ("storage", "ram", "version", "software_restarts"):
                from core.system_information import local_monitor_info

                self.assertIn(field, local_monitor_info(source))
            self.assertNotIn("sysinfo", source.station_link.exchange())

    # Disabled PING may update device diagnostics, but not operational septic status.
    def test_disabled_ping_quarantines_remote_readings(self):
        self.connect()
        self.a.pairing.commit({**self.a.c["partner"], "service": "disabled"})
        self.b.pairing.commit({**self.b.c["partner"], "service": "disabled"})

        self.read_panel(self.b, high_water=True)
        self.a.receive_sms(OTHER, "PING")
        self.flush()
        self.assertIsNone(self.a.station_link.remote)
        self.assertIn("Sand Filter - Readings unavailable.", self.a.current_status())
        self.assertIn("Monitor marked out of service", self.a.current_status())
        self.assertNotIn("Septic tank level too high", self.a.current_status())
        self.assertFalse(self.a.station_link.active)

    # Old anomalies remain informative through their age without bucket state or expiry.
    def test_counts_keep_old_occurrence_age_and_reset_on_restart(self):
        self.a.receive_sms(OTHER, "unknown")
        self.mono.return_value = 1000 + 180 * 86400
        text = self.a.request_sysinfo()
        self.assertIn("Unrecognized messages: 1; latest", text)
        self.assertNotIn("latest less than", text)
        again = Engine(self.a.c)
        self.assertNotIn("unrecognized SMS", again.request_sysinfo())

    # A full first installation can operate alone without a missing-sibling warning.
    def test_independent_operation_has_no_partner_chatter(self):
        self.independent()
        self.a.outbox.clear()
        self.a.station_link.poll()
        self.assertFalse(self.a.station_link.pending)
        self.assertFalse(self.a.outbox)
        self.assertNotIn("Link Between Monitors", self.a.request_sysinfo())
        self.assertNotIn("Sand Filter", self.a.current_status())

    # Reset produces two valid zero generations and retains the user-maintained list.
    def test_explicit_meter_reset_preserves_subscription_and_active_warning(self):
        before = self.a.subscriptions.cached_records()
        self.a.s["pumps"]["pump1"].update(starts=42, observed_runtime_seconds=3600)
        self.a.checkpoint_counters(shutdown=True)
        self.a.alarm("high_water", True, 0)
        self.a.reset_totals()
        self.assertIn("high_water", self.a.s["alarms"])
        self.assertEqual(before, self.a.subscriptions.cached_records())
        again = Engine(self.a.c)
        self.assertEqual(0, again.s["pumps"]["pump1"]["starts"])
        self.assertEqual(0, again.s["pumps"]["pump1"]["observed_runtime_seconds"])

    # Lost final acknowledgments expire rather than locking administration forever.
    def test_lost_activation_ack_rolls_back_candidate_and_releases_operation(self):
        self.independent()
        real = self.b.pairing.reply

        # Drop only final replies, while allowing all other management traffic.
        def reply(sender, kind, tx, **fields):
            if kind != "pair_finished":
                return real(sender, kind, tx, **fields)

        with patch.object(self.b.pairing, "reply", side_effect=reply):
            self.add_pair()
            self.assertIsNotNone(self.a.pairing.op)
            for t in (1031, 1062, 1093):
                self.mono.return_value = t
                self.a.pairing.poll()
                self.flush()
        self.assertIsNone(self.a.pairing.op)
        self.assertFalse(self.a.station_link.active)
        self.assertFalse(self.b.station_link.active)

    # Existing alerts and data requests continue while a pairing attempt is waiting.
    def test_monitoring_continues_during_pairing(self):
        self.connect()
        self.a.outbox.clear()
        self.a.pairing.command(OWNER, "PAIR ADD +12065550199", web=True)
        self.b.sms(0, "URGENT: wastewater level is unusually high", critical=True)
        self.flush()
        self.assertTrue(
            any("URGENT" in r["message"] and r["recipient"] == OWNER for r in self.a.outbox)
        )
        self.assertEqual("", self.a.receive_sms(OTHER, "STATUS"))
        self.assertIn(OTHER, self.a.homeowner.pending)

    # A retried status packet must retain diagnostic-only quarantine at a disabled peer.
    def test_duplicate_disabled_reply_cannot_publish_shop_readings(self):
        from core.station_link import packets

        self.connect()
        self.b.pairing.commit({**self.b.c["partner"], "service": "disabled"})
        self.a.station_link.remote = None
        self.a.station_link.start("status", self.a.station_link.exchange())
        identifier = next(
            k for k, v in self.a.station_link.pending.items() if v["payload"]["kind"] == "status"
        )
        request = self.a.station_link.pending[identifier]["payload"]
        wire = packets(identifier, request)
        for text in wire:
            self.b.receive_sms(A, text)
        self.b.messages.pending.clear()  # Simulate loss of the first acknowledgment.
        for text in wire:
            self.b.receive_sms(A, text)
        self.a.messages.pending.clear()  # Deliver only the duplicate response.
        self.flush()
        self.assertIsNone(self.a.station_link.remote)

    # Unreadable management state cannot prevent acquisition and local warning generation.
    def test_bad_pairing_file_keeps_local_monitoring_and_allows_sms_repair(self):
        self.a.pairing.path.write_text("{broken")
        Path(str(self.a.pairing.path) + ".bak").write_text("{broken")
        again = Engine(self.a.c)
        self.assertIsNotNone(again.pairing.restore_error)
        self.assertFalse(again.station_link.active)
        self.assertIn("Saved pairing", again.request_sysinfo())
        self.assertIn("enter code", again.pairing.command(OWNER, "PAIR REMOVE", web=True))
        again.pairing.command(OWNER, "PAIR CONFIRM " + again.pairing.op["code"], web=True)
        self.assertIsNone(again.pairing.restore_error)
        self.assertFalse(again.station_link.active)

    # Failed staging storage must report the real cause and preserve the existing pair.
    def test_pairing_storage_failure_does_not_stop_sms_or_local_monitoring(self):
        self.independent()
        self.a.pairing.command(OWNER, "PAIR ADD " + B, web=True)
        self.flush()
        with patch.object(self.b.pairing, "save", side_effect=OSError("read-only storage")):
            self.b.pairing.command(OWNER, "PAIR CONFIRM " + self.a.pairing.op["code"], web=True)
            self.flush()
            self.b.messaging_progress()  # The sender callback must not raise.
        self.assertFalse(self.a.station_link.active)
        self.assertFalse(self.b.station_link.active)
        self.assertTrue(any("could not be saved" in r["message"] for r in self.b.outbox))
        self.assertEqual("", self.a.receive_sms(OTHER, "STATUS"))
        self.assertFalse(self.a.homeowner.pending)
        self.assertEqual(self.a.outbox[-1]["recipient"], OTHER)
        self.assertIn("Everything looks good", self.a.outbox[-1]["message"])

    # SMS Administrator permission cannot initiate or approve any pairing change.
    def test_sms_pairing_changes_rejected_even_for_administrator(self):
        before = copy.deepcopy(self.a.pairing.state)
        for text in [
            "PAIR",
            "PAIR " + B,
            "PAIR ADD " + B,
            "PAIR OFFLINE",
            "PAIR ONLINE",
            "PAIR REMOVE",
            "PAIR CONFIRM 123456",
        ]:
            self.assertIn("Service Sign-In", self.a.receive_sms(OWNER, text))
            self.assertEqual(self.a.pairing.state, before)
            self.assertIsNone(self.a.pairing.op)
        self.a.pairing.command(OWNER, "PAIR REMOVE", web=True)
        code = self.a.pairing.op["code"]
        pending = copy.deepcopy(self.a.pairing.op)
        self.assertIn("Service Sign-In", self.a.receive_sms(OWNER, "PAIR CONFIRM " + code))
        self.assertEqual(self.a.pairing.op, pending)
        self.assertNotIn("PAIR", self.a.receive_sms(OWNER, "HELP"))

    # Initial Wi-Fi confirmation allows travel between the two distant stations.
    def test_initial_approval_after_ten_minutes(self):
        self.independent()
        self.a.pairing.command(OWNER, "PAIR " + B, web=True)
        self.flush()
        code = self.a.pairing.op["code"]
        self.mono.return_value += 601
        self.b.pairing.command(OWNER, "PAIR CONFIRM " + code, web=True)
        self.flush()
        self.assertTrue(self.a.station_link.active)
        self.assertTrue(self.b.station_link.active)

    # A new Sand Filter can be approved over Wi-Fi before the phone list is copied.
    def test_service_confirm_without_local_phone_list(self):
        from core.administration import Control
        from pathlib import Path

        self.independent()
        self.a.pairing.command(OWNER, "PAIR " + B, web=True)
        self.flush()
        self.assertFalse(self.b.subscriptions.cached_records())
        service = Control(self.b, Path(self.folder.name) / "candidate.json")
        service.handle(
            "pair_command",
            {"sender": "", "command": "PAIR CONFIRM " + self.a.pairing.op["code"]},
            service.csrf,
        )
        self.flush()
        self.assertTrue(self.a.station_link.active)
        self.assertTrue(self.b.station_link.active)

    # Updating the configured peer also updates subscription redirections without a restart.
    def test_named_peer_subscription_redirection(self):
        partner = {**self.b.c["partner"], "name": "Harbor Monitor"}
        self.b.pairing.commit(partner)
        reply = self.b.receive_sms(OTHER, "SUBSCRIBE Bob")
        self.assertIn("Lift Station handles subscription changes", reply)
        self.assertNotIn("Lakeside Monitor", reply)
        self.assertIn("Lift Station", self.b.subscriptions.command(OTHER, "SUBSCRIBE Bob"))
