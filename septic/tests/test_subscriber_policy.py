"""SUB-01–SUB-10 through private files, real queues and pairing transactions."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import copy
from pathlib import Path
from threading import Event, get_ident
from unittest.mock import patch
from core.monitoring_engine import Engine
from core.station_link import list_revision
from core.subscriptions import read_records
from tests.station_fixture import B, OTHER, OWNER, StationPair


class SubscriberPolicyTests(StationPair):
    # Begin with empty independent installations in either physical arrival order.
    def independent(self):
        for e in self.engines:
            e.pairing.commit({"service": "absent"})
            e.subscriptions.save({})

    # Populate one complete list with deliberately different roles and preferences.
    def records(self, engine, name, number=OWNER):
        engine.subscriptions.command(number, "SUBSCRIBE " + name)
        engine.subscriptions.command(number, "UPDATES ON")
        engine.subscriptions.set_administrator(number, True)
        return engine.subscriptions.cached_records()

    # Run the protected two-browser approval handshake through production SMS framing.
    def approve(self):
        self.a.pairing.command(OWNER, "PAIR ADD " + B, web=True)
        self.flush()
        self.b.pairing.command(OWNER, "PAIR CONFIRM " + self.a.pairing.op["code"], web=True)
        self.flush()

    # Either first station can manage its own list without warnings about an absent partner.
    def test_SUB01_SUB02_independent_installations(self):
        self.independent()
        for e in self.engines:
            self.assertIn("subscribed as", e.subscriptions.command(OWNER, "SUBSCRIBE Alice"))
            self.assertFalse(e.subscriptions.read_only)
            self.mono.return_value = 1000 + 60 * 60 * 24 * 10
            e.station_link.poll()
            self.flush()
            self.assertFalse(e.station_link.active)
            self.assertFalse(e.station_link.failed)
            self.assertIn(OWNER, e.subscriptions.cached_records())

    # The sole populated list survives either installation order, including roles and weekly ON.
    def test_SUB03_SUB04_sole_list_becomes_authoritative(self):
        for source in (0, 1):
            with self.subTest(source=source):
                self.independent()
                expected = self.records(self.engines[source], "Alice")
                self.approve()
                for e in self.engines:
                    self.assertTrue(e.station_link.active)
                    self.assertEqual(e.subscriptions.cached_records(), expected)
                    self.assertFalse(e.subscriptions.pairing_busy)
                self.assertFalse(self.a.subscriptions.read_only)
                self.assertTrue(self.b.subscriptions.read_only)

    # Both full lists remain untouched until one whole reviewed list is chosen, or canceled.
    def test_SUB05_choice_contains_complete_lists_and_does_not_merge(self):
        for choice in ("lakeside", "sand_filter", "cancel"):
            with self.subTest(choice=choice):
                self.independent()
                a = self.records(self.a, "Alice")
                b = self.records(self.b, "Bob", OTHER)
                self.approve()
                self.assertEqual(self.a.pairing.list_choices(), {"lakeside": a, "sand_filter": b})
                self.assertEqual(self.a.subscriptions.cached_records(), a)
                self.assertEqual(self.b.subscriptions.cached_records(), b)
                self.assertIn(
                    "Pairing is in progress", self.a.subscriptions.command(OTHER, "SUBSCRIBE Carol")
                )
                self.a.pairing.choose_list(choice)
                self.flush()
                if choice == "cancel":
                    self.assertEqual(self.a.subscriptions.cached_records(), a)
                    self.assertEqual(self.b.subscriptions.cached_records(), b)
                    self.assertFalse(self.a.station_link.active)
                    self.assertFalse(self.b.station_link.active)
                else:
                    expected = a if choice == "lakeside" else b
                    for e in self.engines:
                        self.assertEqual(e.subscriptions.cached_records(), expected)

    # An empty installation remains empty; progress recipient never becomes a subscriber.
    def test_SUB06_both_empty(self):
        self.independent()
        self.approve()
        for e in self.engines:
            self.assertTrue(e.station_link.active)
            self.assertEqual(e.subscriptions.cached_records(), {})
        self.assertIn("subscribed as", self.a.receive_sms(OWNER, "SUBSCRIBE Alice"))
        self.assertNotIn("Subscribed", self.b.receive_sms(OTHER, "SUBSCRIBE Bob"))

    # Disabled participation and link loss do not make the replica independently writable.
    def test_SUB07_retains_authority_through_disable_and_loss(self):
        self.connect()
        before = self.b.subscriptions.cached_records()
        self.b.station_link.failed = True
        self.assertNotIn("Subscribed", self.b.receive_sms(OTHER, "SUBSCRIBE Carol"))
        self.a.pairing.command(OWNER, "PAIR DISABLE", web=True)
        self.a.pairing.command(OWNER, "PAIR CONFIRM " + self.a.pairing.op["code"], web=True)
        self.flush()
        self.assertTrue(self.b.subscriptions.read_only)
        self.assertEqual(self.b.subscriptions.cached_records(), before)
        self.assertNotIn("unsubscribed", self.b.receive_sms(OWNER, "UNSUBSCRIBE").lower())

    # Cold primary recovery prefers the trusted partner's complete current copy to its old backup.
    def test_SUB08_partner_precedes_old_backup_and_heals_quietly(self):
        self.connect()
        new = self.a.subscriptions.cached_records()
        new[OTHER].update(administrator=True, periodic_status=True)
        self.a.subscriptions.save(new)
        self.b.subscriptions.save(new)
        self.a.subscriptions.path.write_text("torn")
        self.a = Engine(self.a.c)
        self.engines[0] = self.a
        self.assertNotEqual(self.a.subscriptions.cached_records(), new)
        self.a.check_storage()
        self.connect()
        self.assertIsNone(self.a.subscriptions.recovery_error)
        self.assertEqual(self.a.subscriptions.cached_records(), new)
        self.assertTrue(self.b.subscriptions.read_only)
        self.assertFalse(
            any(
                "Monitoring needs a service check" in m["message"]
                for e in self.engines
                for m in e.outbox
            )
        )

    # An unreachable partner falls back to a fingerprinted backup after a bounded opportunity.
    def test_SUB08_partner_timeout_uses_validated_backup(self):
        self.connect()
        expected = self.a.subscriptions.cached_records()
        self.a.subscriptions.save(expected)
        self.a.subscriptions.path.write_text("torn")
        self.a = Engine(self.a.c)
        self.engines[0] = self.a
        self.a.check_storage()
        self.assertTrue(self.a.subscriptions.recovery_pending)
        self.mono.return_value = 1061
        self.a.check_storage()
        self.assertIsNone(self.a.subscriptions.recovery_error)
        self.assertEqual(self.a.subscriptions.cached_records(), expected)

    # Even after initial repair fails, a later healthy partner can restore a lost whole list.
    def test_SUB09_late_peer_repairs_no_valid_local_copy(self):
        self.connect()
        expected = self.b.subscriptions.cached_records()
        self.a.subscriptions.path.write_text("torn")
        Path(str(self.a.subscriptions.path) + ".bak").write_text("torn")
        self.a = Engine(self.a.c)
        self.engines[0] = self.a
        self.a.check_storage()
        self.mono.return_value = 1061
        self.a.check_storage()
        self.assertFalse(self.a.subscriptions.recovery_pending)
        self.assertIsNotNone(self.a.subscriptions.recovery_error)
        self.connect()
        self.assertIsNone(self.a.subscriptions.recovery_error)
        self.assertEqual(self.a.subscriptions.cached_records(), expected)

    # Uncertain saved pairing never grants Sand Filter the right to change subscribers.
    def test_SUB10_pairing_corruption_retains_read_only(self):
        self.connect()
        self.b.pairing.path.write_text("torn")
        Path(str(self.b.pairing.path) + ".bak").write_text("torn")
        self.b = Engine(self.b.c)
        self.assertTrue(self.b.subscriptions.read_only)
        self.assertFalse(self.b.station_link.active)
        before = self.b.subscriptions.cached_records()
        self.assertIn(
            "Please ask a homeowner on site to arrange a monitor check.",
            self.b.receive_sms(OTHER, "SUBSCRIBE Carol"),
        )
        self.b.receive_sms(OWNER, "UNSUBSCRIBE")
        self.assertEqual(self.b.subscriptions.cached_records(), before)

    # Rebooting both sides during review preserves choices and prevents list edits.
    def test_reboot_during_installer_choice(self):
        self.independent()
        a = self.records(self.a, "Alice")
        b = self.records(self.b, "Bob", OTHER)
        self.approve()
        self.engines = [Engine(e.c) for e in self.engines]
        self.a, self.b = self.engines
        self.assertEqual(self.a.pairing.list_choices(), {"lakeside": a, "sand_filter": b})
        self.assertTrue(self.a.subscriptions.pairing_busy)
        self.assertTrue(self.b.subscriptions.pairing_busy)
        self.a.pairing.choose_list("sand_filter")
        self.flush()
        self.assertEqual(self.a.subscriptions.cached_records(), b)
        self.assertTrue(self.a.station_link.active)

    # Out-of-band list changes invalidate the review instead of being overwritten.
    def test_changed_candidate_aborts_without_overwrite(self):
        self.independent()
        self.records(self.a, "Alice")
        b = self.records(self.b, "Bob", OTHER)
        self.approve()
        changed = copy.deepcopy(b)
        changed[OTHER]["periodic_status"] = False
        self.b.subscriptions.save(changed, confirmed=True)
        self.a.pairing.choose_list("lakeside")
        self.flush()
        self.assertEqual(self.b.subscriptions.cached_records(), changed)
        self.assertFalse(self.a.station_link.active)
        self.assertFalse(self.b.station_link.active)

    # Missing candidate lists from older handshakes fail validation before any replacement.
    def test_old_pairing_payload_cannot_erase_list(self):
        self.independent()
        before = self.records(self.a, "Alice")
        self.a.pairing.command(OWNER, "PAIR ADD " + B, web=True)
        self.flush()
        with self.assertRaises(ValueError):
            self.a.pairing.receive(B, {"kind": "pair_confirmed", "tx": self.a.pairing.op["tx"]})
        self.assertEqual(self.a.subscriptions.cached_records(), before)

    # A crash after selected subscribers were saved still completes the durable agreed transaction.
    def test_restart_after_selected_primary_list_saved(self):
        self.independent()
        self.records(self.a, "Alice")
        expected = self.records(self.b, "Bob", OTHER)
        self.approve()
        original = self.a.pairing.save

        # Fail only the coordinator's final relationship save, after the list write.
        def failed_commit(*args, **kwargs):
            if self.a.pairing.state["partner"].get("number"):
                raise OSError("power loss")
            return original(*args, **kwargs)

        with patch.object(self.a.pairing, "save", side_effect=failed_commit):
            self.a.pairing.choose_list("sand_filter")
            self.flush()
        self.assertEqual(self.a.subscriptions.cached_records(), expected)
        self.a = Engine(self.a.c)
        self.engines[0] = self.a
        self.mono.return_value = 1031
        self.a.pairing.poll()
        self.flush()
        self.assertTrue(self.a.station_link.active)
        self.assertTrue(self.b.station_link.active)
        self.assertEqual(
            list_revision(self.a.subscriptions.cached_records()), list_revision(expected)
        )

    # A late recovery response cannot replace a repaired list or a subsequent subscription edit.
    def test_late_recovery_reply_does_not_overwrite_new_edits(self):
        from core.phone_list_recovery import receive

        self.connect()
        store = self.a.subscriptions
        old = store.cached_records()
        store.path.write_text("torn")
        store.load()
        request = store.recovery_id
        store.recover()
        store.command("+12065550103", "SUBSCRIBE Carol")
        expected = store.cached_records()
        receive(
            self.a.station_link,
            {
                "kind": "list_recovery_reply",
                "request_id": request,
                "records": old,
                "revision": list_revision(old),
            },
        )
        self.assertEqual(store.cached_records(), expected)

    # Pause only the fallback's transaction so the competing operation can commit first.
    def overlap_local_recovery(self, store, compete):
        transaction = store.transaction
        main = get_ident()
        waiting, release = Event(), Event()

        @contextmanager
        def controlled_transaction():
            if get_ident() != main:
                waiting.set()
                if not release.wait(4):
                    raise TimeoutError("test did not release local recovery")
            with transaction():
                yield

        with (
            patch.object(store, "transaction", side_effect=controlled_transaction),
            ThreadPoolExecutor(1) as workers,
        ):
            fallback = workers.submit(store.recover)
            try:
                self.assertTrue(waiting.wait(2), "local recovery did not reach the transaction")
                compete()
            finally:
                release.set()
            self.assertFalse(fallback.result(timeout=2))

    # An authenticated peer winner leaves the obsolete local candidate unable to replace it.
    def test_peer_repair_wins_over_local_fallback_waiting_to_commit(self):
        from core.phone_list_recovery import receive

        self.connect()
        store, link = self.a.subscriptions, self.a.station_link
        recovered = {OTHER: {"name": "Bob", "periodic_status": False, "administrator": True}}
        self.assertNotEqual(store.cached_records(), recovered)
        store.path.write_text("torn")
        store.load()
        request_id = store.recovery_id
        pending = link.start("list_recovery_request", {"request_id": request_id})
        other = link.start("list_recovery_request", {"request_id": "f" * 16})
        self.assertIsNotNone(pending)
        self.assertIsNotNone(other)

        def repair_from_peer():
            with self.a.pairing.lock:
                receive(
                    link,
                    {
                        "kind": "list_recovery_reply",
                        "request_id": request_id,
                        "records": recovered,
                        "revision": list_revision(recovered),
                    },
                )

        self.overlap_local_recovery(store, repair_from_peer)
        self.assertEqual(read_records(store.path, store.limit, True), recovered)
        self.assertEqual(store.cached_records(), recovered)
        self.assertIsNone(store.recovery_error)
        self.assertIsNone(store.recovery_id)
        self.assertNotIn(pending, link.pending)
        self.assertTrue(
            all(
                record.get("_partner_transfer") != pending
                for _, _, record in self.a.messages.pending
            )
        )
        self.assertIn(other, link.pending)

    # Local retirement clears both persisted copies before the suspended fallback resumes.
    def test_retirement_wins_over_local_fallback_waiting_to_commit(self):
        from core.administration import Control
        from core.configuration import load, write

        self.connect()
        store = self.a.subscriptions
        path = store.path.parent / "config.json"
        write(path, {**load("targets/simulator/config.json"), **self.a.c})
        self.a.control = Control(self.a, path)
        self.assertTrue(store.cached_recipients())
        store.path.write_text("torn")
        store.load()
        request_id = store.recovery_id

        self.overlap_local_recovery(store, lambda: self.a.monitor_setup.remove("local"))
        self.assertTrue(self.a.monitor_setup.out_of_service)
        self.assertEqual(read_records(store.path, store.limit, True), {})
        self.assertEqual(store.cached_records(), {})
        self.assertFalse(Path(str(store.path) + ".bak").exists())
        self.assertFalse(store.recovery_pending)
        self.assertIsNone(store.recovery_id)
        self.assertFalse(
            store.recover(
                {OTHER: {"name": "Bob", "periodic_status": True, "administrator": True}},
                expected_id=request_id,
            )
        )

    # Failure to enter the filesystem transaction retains the checked candidate for this repair.
    def test_peer_repair_survives_unavailable_subscription_lock_file(self):
        from core.phone_list_recovery import receive

        self.connect()
        store, link = self.a.subscriptions, self.a.station_link
        store.path.write_text("torn")
        store.load()
        request_id = store.recovery_id
        recovered = {OTHER: {"name": "Bob", "periodic_status": False, "administrator": True}}
        reply = {
            "kind": "list_recovery_reply",
            "request_id": request_id,
            "records": recovered,
            "revision": list_revision(recovered),
        }
        with patch.object(store, "transaction", side_effect=OSError("lock file unavailable")):
            receive(link, reply)
        self.assertEqual(store.recovery_id, request_id)
        self.assertEqual(store.recovery_records, recovered)
        self.assertIsNotNone(store.recovery_error)
        self.assertTrue(store.recover())
        self.assertEqual(read_records(store.path, store.limit, True), recovered)

    # Maximum accepted lists fit the existing bounded durable review and framing limits.
    def test_full_lists_fit_existing_pairing_storage_bound(self):
        self.independent()
        for index, e in enumerate(self.engines):
            records = {
                "+1206555" + str(1000 + index * 100 + i): {
                    "name": str(i) + "é" * (40 - len(str(i))),
                    "administrator": i == 0,
                    "periodic_status": i % 2 == 0,
                }
                for i in range(100)
            }
            e.subscriptions.save(records)
        expected = self.b.subscriptions.cached_records()
        self.approve()
        self.assertIsNotNone(self.a.pairing.list_choices())
        for e in self.engines:
            self.assertLessEqual(e.pairing.path.stat().st_size, 65536)
        self.a.pairing.choose_list("sand_filter")
        self.flush()
        for e in self.engines:
            self.assertTrue(e.station_link.active)
            self.assertEqual(e.subscriptions.cached_records(), expected)
            self.assertLessEqual(e.pairing.path.stat().st_size, 65536)

    # An unanswered review expires without replacing either list or leaving edits frozen.
    def test_choice_timeout_preserves_lists_and_unfreezes_edits(self):
        self.independent()
        a = self.records(self.a, "Alice")
        b = self.records(self.b, "Bob", OTHER)
        self.approve()
        self.mono.return_value = 1601
        self.a.pairing.poll()
        self.flush()
        self.assertIsNone(self.a.pairing.op)
        self.assertIsNone(self.b.pairing.op)
        for e, expected in zip(self.engines, (a, b)):
            self.assertEqual(e.subscriptions.cached_records(), expected)
            self.assertFalse(e.subscriptions.pairing_busy)

    # Persistent write failure still releases the RAM edit guard at the bounded timeout.
    def test_storage_failure_timeout_releases_guard(self):
        self.independent()
        self.records(self.a, "Alice")
        self.records(self.b, "Bob", OTHER)
        self.approve()
        self.a.pairing.runtime_error = "storage unavailable"
        self.mono.return_value = 1601
        self.a.pairing.poll()
        self.assertIsNone(self.a.pairing.op)
        self.assertFalse(self.a.subscriptions.pairing_busy)
