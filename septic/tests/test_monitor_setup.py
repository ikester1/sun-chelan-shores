"""Exercise approved enrollment and retirement over the regular firmware framing."""

from concurrent.futures import ThreadPoolExecutor
import copy
from threading import Event
import json
from pathlib import Path
from unittest.mock import patch

from core.administration import Control
from core.configuration import load
from core.monitoring_engine import Engine
from tests.station_fixture import A, EnrollmentPair, OTHER, OWNER


class MonitorSetupTests(EnrollmentPair):
    # Approved setup copies only the installation prefix and keeps role labels stable.
    def test_site_enrollment(self):
        self.configure(self.a, self.b)
        self.a.c["site_name"] = "Cedar Point"
        self.b.c["site_name"] = ""
        self.enroll(self.a, self.b)
        self.assertEqual(self.b.c["site_name"], "Cedar Point")
        self.assertEqual(load(self.b.monitor_setup.config_path)["site_name"], "Cedar Point")
        self.assertEqual(self.b.c["system_name"], "Sand Filter")
        self.assertEqual(self.b.station_link.name, "Lift Station")

    # A paused service request cannot turn a monitor being enrolled into a new independent site.
    def test_enrollment_excludes_first_administrator(self):
        self.configure(self.a, self.b)
        engine = self.b
        engine.c["setup_pending"] = True
        path = engine.monitor_setup.config_path
        from core.configuration import write

        write(path, dict(load(path), setup_pending=True))
        data = {"name": "Alex", "number": "2065550123", "site_name": "Private site"}
        ready = Event()

        # Hold the pairing owner until the invitation request is visible to the concurrent installer.
        def start():
            ready.set()
            return engine.control.handle("monitor_first", data, engine.control.csrf)

        with ThreadPoolExecutor(max_workers=1) as pool:
            with engine.pairing.lock:
                request = pool.submit(start)
                self.assertTrue(ready.wait(2))
                engine.monitor_setup.begin(self.a.c["station_number"], True)
            with self.assertRaises(ValueError):
                request.result(timeout=3)
        self.assertTrue(load(path)["setup_pending"])
        self.assertFalse(engine.subscriptions.cached_records())
        self.assertNotEqual(load(path)["site_name"], data["site_name"])

    def test_lift_station_can_be_the_candidate(self):
        self.configure(self.b, self.a)
        self.enroll(self.b, self.a)
        self.assertFalse(self.a.subscriptions.read_only)
        self.assertTrue(self.b.subscriptions.read_only)

    def test_authenticated_removal_and_key_copy_recovery(self):
        self.configure(self.a, self.b)
        self.enroll(self.a, self.b)
        key = self.b.monitor_setup.key
        broken = self.b.monitor_setup.key_paths[0]
        broken.write_text("damaged")
        self.b.monitor_setup.check_keys()
        self.assertEqual(self.b.monitor_setup.key, key)
        self.assertEqual(broken.read_bytes(), self.b.monitor_setup.key_paths[1].read_bytes())
        from core.inter_monitor_protocol import encode

        for text in encode(
            "000000000023",
            {"kind": "monitor_setup", "action": "remove", "tx": "AABBCCDDEEFF", "which": "remote"},
        ):
            self.b.receive_sms(A, text)
        self.assertFalse(self.b.monitor_setup.out_of_service)
        self.a.monitor_setup.remove("partner")
        self.flush()
        self.b.monitor_setup.poll()
        self.flush()
        self.assertIn("confirmed", self.a.monitor_setup.view()["message"])
        self.assertTrue(self.b.monitor_setup.out_of_service)
        self.assertEqual(self.b.subscriptions.cached_records(), {})
        self.assertFalse(self.a.station_link.active)
        self.assertIn(OWNER, self.a.subscriptions.cached_records())
        saved = json.loads(self.b.control.config_path.read_text())
        restarted = Engine(saved)
        self.assertTrue(restarted.monitor_setup.out_of_service)
        self.assertEqual(restarted.receive_sms(OWNER, "STATUS"), "")

    def restart_for_setup(self, old):
        """Simulate the service restart after a saved role or an interrupted setup."""
        path = old.control.config_path
        engine = type(old)(load(path))
        engine.control = Control(engine, path)
        self.engines[self.engines.index(old)] = engine
        self.a, self.b = self.engines
        return engine

    def choose_after_erasure(self, engine, role):
        """Choose the station through protected setup only after finishing erasure."""
        self.assertTrue(engine.monitor_setup.out_of_service)
        self.assertFalse(engine.subscriptions.cached_records())
        engine.control.handle(
            "configure_new_monitor",
            {"role": role, "station_number": engine.c["station_number"]},
            engine.control.csrf,
        )
        fresh = self.restart_for_setup(engine)
        self.assertTrue(fresh.c["setup_pending"])
        self.assertFalse(fresh.control.setup_progress()["complete"])
        self.assertEqual(fresh.receive_sms(OWNER, "SUBSCRIBE Former"), "")
        self.assertFalse(fresh.subscriptions.cached_records())
        return fresh

    def test_erased_first_monitor_changes_role_and_retries_setup(self):
        """A new first administrator can retry after only the phone list was committed."""
        self.configure(self.a, self.b)
        self.a.monitor_setup.remove("local")
        fresh = self.choose_after_erasure(self.a, "sand_filter")
        data = {"name": "New", "number": "+12065550199", "site_name": "Replacement"}
        with patch("core.configuration.write", side_effect=OSError("interrupted")):
            with self.assertRaises(OSError):
                fresh.control.handle("monitor_first", data, fresh.control.csrf)
        restarted = self.restart_for_setup(fresh)
        self.assertTrue(restarted.c["setup_pending"])
        restarted.control.handle("monitor_first", data, restarted.control.csrf)
        active = self.restart_for_setup(restarted)
        self.assertTrue(active.control.setup_progress()["complete"])
        self.assertFalse(active.monitor_setup.out_of_service)
        self.assertEqual(active.c["panel_profile"], "sand_filter")
        self.assertEqual(active.c["site_name"], "Replacement")
        records = active.subscriptions.cached_records()
        self.assertEqual(list(records), [data["number"]])
        self.assertTrue(records[data["number"]]["administrator"])
        self.read_panel(active)
        self.assertEqual(active.s["quality"], "good")

    def test_rejoin_after_local_erasure_uses_surviving_list(self):
        """Rejoining must replace the old relationship and preserve new subscriber changes."""
        self.configure(self.a, self.b)
        self.enroll(self.a, self.b)
        old_key = self.b.monitor_setup.key
        self.b.monitor_setup.remove("local")
        self.flush()
        self.assertFalse(self.a.station_link.active)
        self.a.subscriptions.command("+12065550199", "SUBSCRIBE New")
        survivor = self.a.subscriptions.cached_records()
        self.assertIn("+12065550199", survivor)
        fresh = self.choose_after_erasure(self.b, "sand_filter")
        self.mono.return_value += 100
        self.enroll(self.a, fresh)
        self.assertNotEqual(fresh.monitor_setup.key, old_key)
        active = self.restart_for_setup(fresh)
        self.assertFalse(active.monitor_setup.out_of_service)
        self.assertTrue(active.station_link.active)
        self.assertEqual(active.subscriptions.cached_records(), survivor)

    def test_unreachable_partner_is_never_reported_erased(self):
        self.configure(self.a, self.b)
        self.enroll(self.a, self.b)
        self.a.monitor_setup.remove("partner")
        self.flush(drop_ack=True)
        self.assertFalse(self.a.station_link.active)
        self.assertTrue(self.b.station_link.active)
        self.assertFalse(self.b.monitor_setup.out_of_service)
        self.assertIn("erasure are unconfirmed", self.a.monitor_setup.view()["message"])

    def test_two_bad_copies_leave_local_monitor_in_service(self):
        self.configure(self.a, self.b)
        self.enroll(self.a, self.b)
        for path in self.b.monitor_setup.key_paths:
            path.write_text("damaged")
        self.b.monitor_setup.check_keys()
        self.assertFalse(self.b.station_link.active)
        self.assertFalse(self.b.monitor_setup.out_of_service)
        self.assertIn(OWNER, self.b.subscriptions.cached_records())
        self.b.messaging_progress()
        self.assertTrue(
            any(
                "Set up this monitor again on site" in r["message"] and r["recipient"] == OWNER
                for r in self.b.outbox
            )
        )

    # Changed signing context cannot update readings or durable participation state.
    def test_keyed_status_rejects_changed_authentication_context(self):
        from core.inter_monitor_protocol import CODES, encode
        from core.monitor_setup import message_tag

        self.configure(self.a, self.b)
        self.enroll(self.a, self.b)
        self.read_panel(self.b, high_water=True)
        payload = {"kind": "status", **self.b.station_link.exchange()}
        before = copy.deepcopy(self.a.station_link.remote)
        durable = {
            path: path.read_bytes() for path in (self.a.subscriptions.path, self.a.pairing.path)
        }
        key = self.b.monitor_setup.key
        wrong_key = ("00" if key[:2] != "00" else "01") + key[2:]
        for index, field in enumerate(
            ("key", "source", "target", "identifier", "schema", "payload")
        ):
            with self.subTest(changed=field):
                identifier = f"{8000 + index:012X}"

                # Sign a different context while keeping frame syntax/checksums valid.
                def sign(schema, raw, field=field, index=index, identifier=identifier):
                    return message_tag(
                        wrong_key if field == "key" else key,
                        A if field == "source" else self.b.c["station_number"],
                        self.b.c["station_number"] if field == "target" else A,
                        f"{9000 + index:012X}" if field == "identifier" else identifier,
                        CODES["ack"] if field == "schema" else schema,
                        raw + b" " if field == "payload" else raw,
                    )

                invalid = self.a.anomaly_summary()["invalid"]["count"]
                for frame in encode(identifier, payload, sign=sign):
                    self.a.receive_sms(self.b.c["station_number"], frame)
                self.assertIn("authentication", self.a.station_link.last_error)
                self.assertEqual(self.a.anomaly_summary()["invalid"]["count"], invalid + 1)
                self.assertEqual(self.a.station_link.remote, before)
                self.assertEqual({path: path.read_bytes() for path in durable}, durable)
        identifier = "000000002500"
        for frame in encode(
            identifier, payload, sign=self.b.monitor_setup.signer(identifier, A, payload)
        ):
            self.a.receive_sms(self.b.c["station_number"], frame)
        self.assertIn("high_water", self.a.station_link.remote["status"]["alarms"])

    # Keyed operational traffic never falls back to an unsigned envelope.
    def test_keyed_operational_messages_reject_unsigned_downgrade(self):
        from core.inter_monitor_protocol import encode
        from core.station_link import list_revision

        self.configure(self.a, self.b)
        self.enroll(self.a, self.b)
        records = copy.deepcopy(self.a.subscriptions.cached_records())
        records[OWNER]["name"] = "Updated Subscriber"
        messages = [
            (self.b, self.a, {"kind": "status", **self.b.station_link.exchange()}),
            (
                self.a,
                self.b,
                {
                    "kind": "list",
                    "records": records,
                    "revision": list_revision(records),
                    "previous_revision": list_revision(self.b.subscriptions.cached_records()),
                },
            ),
            (self.b, self.a, {"kind": "event", "text": "Source warning", "critical": True}),
        ]
        for index, (source, receiver, payload) in enumerate(messages):
            with self.subTest(kind=payload["kind"]):
                before = copy.deepcopy(receiver.station_link.remote)
                phones = receiver.subscriptions.path.read_bytes()
                queued = len(receiver.outbox)
                for frame in encode(f"{10000 + index:012X}", payload):
                    receiver.receive_sms(source.c["station_number"], frame)
                self.assertIn("authentication", receiver.station_link.last_error)
                self.assertEqual(receiver.station_link.remote, before)
                self.assertEqual(receiver.subscriptions.path.read_bytes(), phones)
                self.assertEqual(len(receiver.outbox), queued)

    # Two valid but disagreeing copies cannot silently choose an operational key.
    def test_conflicting_checked_key_copies_fail_closed(self):
        from core.monitor_setup import checked_record, save_record

        self.configure(self.a, self.b)
        self.enroll(self.a, self.b)
        first, second = self.b.monitor_setup.key_paths
        original = checked_record(first)
        changed = {
            **original,
            "key": ("00" if original["key"][:2] != "00" else "01") + original["key"][2:],
        }
        save_record(second, changed)
        self.assertNotEqual(checked_record(first), checked_record(second))
        phones = self.b.subscriptions.path.read_bytes()
        self.b.monitor_setup.check_keys()
        self.assertIsNone(self.b.monitor_setup.key)
        self.assertFalse(self.b.station_link.active)
        self.assertFalse(self.b.monitor_setup.out_of_service)
        self.assertEqual(self.b.subscriptions.path.read_bytes(), phones)
        self.read_panel(self.b)
        self.assertEqual(self.b.s["quality"], "good")
        self.assertIn("Set up this monitor again on site", self.b.monitor_setup.view()["message"])

    # A real pair's MAC adds at most one segment and preserves hook-safe payloads.
    def test_keyed_message_segments_respect_budgets(self):
        from core.inter_monitor_protocol import assemble, encode, frame
        from core.system_information import local_sysinfo
        from core.sms_text import HIGH_FELL
        from targets.simulator.adapter import prepare_incoming_sms

        self.configure(self.a, self.b)
        self.enroll(self.a, self.b)
        self.b.station_link.notification(
            HIGH_FELL, True, {"names": ["high_water"], "phase": "high_fell"}
        )
        notice = next(
            item["payload"]
            for item in reversed(self.b.station_link.pending.values())
            if item["payload"]["kind"] == "event"
        )
        messages = [
            ({"kind": "status", **self.b.station_link.exchange()}, 1),
            (notice, 3),
            ({"kind": "status", "operation": "sysinfo"}, 1),
            (
                {
                    "kind": "ack",
                    "operation": "sysinfo",
                    "reply": "000000002800",
                    "text": local_sysinfo(self.b),
                },
                15,
            ),
        ]
        for index, (payload, unsigned_budget) in enumerate(messages):
            with self.subTest(kind=payload["kind"], operation=payload.get("operation")):
                identifier = f"{11000 + index:012X}"
                unsigned = encode(identifier, payload)
                signed = encode(
                    identifier, payload, sign=self.b.monitor_setup.signer(identifier, A, payload)
                )
                self.assertLessEqual(len(unsigned), unsigned_budget)
                self.assertLessEqual(len(signed), len(unsigned) + 1)
                for wire in signed:
                    self.assertLessEqual(len(wire), 160)
                    self.assertEqual(prepare_incoming_sms(wire, {})["message"], wire)
                pieces = [frame(wire) for wire in signed]
                transfer = {**pieces[0], "parts": {part["index"]: part["chunk"] for part in pieces}}

                # Decode through the live receiver's authentication contract.
                def verify(schema, raw, tag, value, identifier=identifier):
                    self.a.monitor_setup.verify(
                        self.b.c["station_number"], identifier, schema, raw, tag, value
                    )

                decoded = assemble(identifier, transfer, verify=verify)
                self.assertEqual(decoded["kind"], payload["kind"])

    # A queued human command belongs to its original installation, including while out of service.
    def test_incoming_commands_do_not_cross_retirement_or_reactivation(self):
        from core.runtime_session import RuntimeSession

        self.configure(self.a, self.b)
        engine = self.a
        session = RuntimeSession(engine, engine.control.config_path)
        old = session.incoming.submit(OTHER, "SUBSCRIBE Former")
        engine.monitor_setup.remove("local")
        during = session.incoming.submit(OWNER, "SUBSCRIBE Waiting")
        engine.monitor_setup.resume_service()
        new = session.incoming.submit(OWNER, "SUBSCRIBE Current")
        for future in (old, during):
            self.assertTrue(session.incoming.process_one())
            self.assertEqual(future.result(0), "")
            self.assertEqual(engine.subscriptions.load(), {})
            self.assertFalse(engine.homeowner.pending)
            self.assertFalse(engine.messages.pending)
        self.assertTrue(session.incoming.process_one())
        self.assertTrue(new.result(0))
        self.assertEqual(engine.subscriptions.load()[OWNER]["name"], "Current")

    # A producer waiting for installation state cannot delay closure of admission.
    def test_stop_during_installation_lookup(self):
        from core.sms_queues import Incoming

        reading, release = Event(), Event()

        # Hold the state read until STOP has had a chance to close the queue.
        def installation():
            reading.set()
            if not release.wait(5):
                raise TimeoutError("lookup blocked")
            return object()

        queue = Incoming(self.a.receive_sms, installation=installation)
        with ThreadPoolExecutor(max_workers=2) as workers:
            submission = workers.submit(queue.submit, OTHER, "SUBSCRIBE Former")
            try:
                self.assertTrue(reading.wait(2))
                workers.submit(queue.close_admission).result(2)
            finally:
                release.set()
            with self.assertRaisesRegex(ValueError, "stopping"):
                submission.result(2)
        self.assertFalse(queue.process_one())

    # Reinitialization still admits a fresh maintenance reply while subscriber commands stay muted.
    def test_retired_setup_preserves_maintenance_only(self):
        from core.runtime_session import RuntimeSession
        from core import sms_text

        self.configure(self.a, self.b)
        engine = self.a
        session = RuntimeSession(engine, engine.control.config_path)
        engine.monitor_setup.remove("local")
        engine.c["station_role"] = "lakeside"
        self.assertTrue(engine.monitor_setup.reinitializing())
        ordinary = session.incoming.submit(OWNER, "SUBSCRIBE Former")
        maintenance = session.incoming.submit(OWNER, "TEST")
        self.assertTrue(session.incoming.process_one())
        self.assertTrue(session.incoming.process_one())
        self.assertEqual(ordinary.result(0), "")
        self.assertEqual(maintenance.result(0), sms_text.TEXT_TEST_NOT_WAITING)
        self.assertEqual(engine.subscriptions.load(), {})
        self.assertEqual(len(engine.messages.pending), 1)
        self.assertTrue(engine.messages.pending[0][2]["_maintenance"])

    # Suspend an already dispatched request before its command owner is acquired.
    def test_dispatched_pump_request_cannot_follow_a_new_installation(self):
        from core.sms_commands import canonical_message

        self.configure(self.a, self.b)
        engine = self.a
        dispatch, resume = Event(), Event()

        # Pause the old command before it can check privileges or enter the settings transaction.
        def paused(message):
            if message == "PUMP 1 OFF":
                dispatch.set()
                if not resume.wait(8):
                    raise TimeoutError("Pump command was not released")
            return canonical_message(message)

        with (
            patch("core.sms_commands.canonical_message", paused),
            ThreadPoolExecutor(max_workers=1) as workers,
        ):
            old = workers.submit(engine.receive_sms, OWNER, "PUMP 1 OFF")
            try:
                self.assertTrue(dispatch.wait(4))
                engine.monitor_setup.remove("local")
                engine.monitor_setup.resume_service()
                engine.subscriptions.command(OWNER, "SUBSCRIBE Current")
                engine.subscriptions.set_administrator(OWNER, True)
            finally:
                resume.set()
            self.assertEqual(old.result(timeout=4), "")
        self.assertEqual(load(engine.control.config_path)["panel"]["pump_modes"]["pump1"], "auto")
        self.assertEqual(engine.c["panel"]["pump_modes"]["pump1"], "auto")
        self.assertFalse(engine.messages.pending)

    # Hold an actual durable command write while removal reaches its admission boundary.
    def overlap_retirement(self, invoke, owner, operation):
        engine = self.a
        setup = engine.monitor_setup
        writing, release, removing = Event(), Event(), Event()
        original, retire = getattr(owner, operation), setup.retire

        # Only the first command write is paused. Erasure uses the normal store.
        def pause_write(*args, **kwargs):
            if not writing.is_set():
                writing.set()
                if not release.wait(8):
                    raise TimeoutError("Command write was not released")
            return original(*args, **kwargs)

        # Establish that the removal request reached retirement before releasing flash.
        def mark_retiring(state):
            removing.set()
            return retire(state)

        with (
            patch.object(owner, operation, pause_write),
            patch.object(setup, "retire", mark_retiring),
            ThreadPoolExecutor(max_workers=3) as workers,
        ):
            incoming = workers.submit(invoke)
            try:
                self.assertTrue(writing.wait(4))
                self.assertTrue(setup.command_lock.locked())
                removal = workers.submit(setup.remove, "local")
                self.assertTrue(removing.wait(4))
                self.assertFalse(removal.done())
                # Neither the transaction nor retirement's wait may monopolize observation state.
                workers.submit(engine.snapshot).result(timeout=4)
            finally:
                release.set()
            self.assertTrue(incoming.result(timeout=4))
            self.assertTrue(removal.result(timeout=4)["out_of_service"])
        self.assertEqual(setup.retirement["phase"], "quiet")
        self.assertEqual(engine.subscriptions.load(), {})
        self.assertFalse(Path(str(engine.subscriptions.path) + ".bak").exists())
        self.assertFalse(engine.homeowner.pending)
        self.assertFalse(engine.messages.pending)

    # Retirement waits for the durable OFF change and then removes both local marker copies.
    def test_retirement_follows_texts_off(self):
        from core import durable_records

        self.configure(self.a, self.b)
        self.overlap_retirement(
            lambda: self.a.receive_sms(OWNER, "TEXTS OFF"), durable_records, "write_pair"
        )
        self.assertFalse(durable_records.present(self.a.texts_path))
        self.assertFalse(self.a.texts_off)

    # A subscription's reply, welcome and durable list retire together.
    def test_retirement_follows_active_subscription_transaction(self):
        self.configure(self.a, self.b)
        self.a.subscriptions.save({})
        self.overlap_retirement(
            lambda: self.a.receive_sms(OWNER, "SUBSCRIBE Former"), self.a.subscriptions, "save"
        )

    # Pause browser enrollment after number resolution, before the store takes its transaction.
    def test_retirement_follows_service_subscription(self):
        self.configure(self.a, self.b)
        self.a.subscriptions.save({})
        control = self.a.control
        data = {"operation": "SUBSCRIBE", "number": OTHER, "name": "Former"}
        self.overlap_retirement(
            lambda: control.handle("subscription", data, control.csrf),
            self.a.subscriptions,
            "command",
        )

    # An authorized browser edit that has not acquired the gate still belongs to its first installation.
    def test_delayed_service_grant_cannot_follow_reactivation(self):
        self.configure(self.a, self.b)
        setup, control = self.a.monitor_setup, self.a.control
        captured, release = Event(), Event()
        installation = setup.installation

        # Retire between capturing the original identity and taking the command lock.
        def paused():
            identity = installation()
            if not captured.is_set():
                captured.set()
                if not release.wait(8):
                    raise TimeoutError("Service request was not released")
            return identity

        with patch.object(setup, "installation", paused), ThreadPoolExecutor(1) as worker:
            old = worker.submit(
                control.handle, "administrator", {"number": OTHER, "granted": True}, control.csrf
            )
            try:
                self.assertTrue(captured.wait(4))
                setup.remove("local")
                setup.resume_service()
                self.a.subscriptions.command(OTHER, "SUBSCRIBE Current")
            finally:
                release.set()
            with self.assertRaisesRegex(ValueError, "installation changed"):
                old.result(4)
        self.assertFalse(self.a.subscriptions.administrator_info(OTHER)[1])
        self.assertFalse(self.a.messages.pending)

    # Pump changes use the configuration transaction and must be erased in RAM and on disk.
    def test_retirement_follows_active_pump_transaction(self):
        from core import configuration

        self.configure(self.a, self.b)
        self.overlap_retirement(
            lambda: self.a.receive_sms(OWNER, "PUMP 1 OFF"), configuration, "write"
        )
        self.assertEqual(load(self.a.control.config_path)["panel"]["pump_modes"]["pump1"], "auto")
        self.assertEqual(self.a.c["panel"]["pump_modes"]["pump1"], "auto")
        with self.assertRaisesRegex(ValueError, "out of service"):
            self.a.control.pump_mode(1, "off")

    # Service removal clears live keys and the peer's trust while preserving the survivor's list.
    def test_local_retirement_clears_current_keys_and_notifies_survivor(self):
        self.configure(self.a, self.b)
        self.enroll(self.a, self.b)
        keys = list(self.a.monitor_setup.key_paths)
        phones = copy.deepcopy(self.b.subscriptions.cached_records())
        self.assertTrue(all(path.exists() for path in keys))
        result = self.a.control.handle(
            "monitor_remove", {"which": "local", "confirmed": True}, self.a.control.csrf
        )
        self.assertTrue(result["out_of_service"])
        self.assertIn("erased", result["message"])
        self.flush()
        self.assertFalse(any(path.exists() for path in keys))
        self.assertEqual(self.a.subscriptions.cached_records(), {})
        self.assertFalse(self.b.station_link.active)
        self.assertEqual(self.b.subscriptions.cached_records(), phones)
        restarted = Engine(load(self.a.control.config_path))
        self.assertTrue(restarted.monitor_setup.out_of_service)
        self.assertEqual(restarted.receive_sms(OWNER, "STATUS"), "")

    # A failed filesystem erase stays muted and completes current key cleanup after restart.
    def test_interrupted_retirement_resumes_erasure_after_restart(self):
        from core.monitor_setup import checked_record

        self.configure(self.a, self.b)
        self.enroll(self.a, self.b)
        prior_keys = list(self.a.monitor_setup.key_paths)
        config_path = self.a.control.config_path
        unlink = Path.unlink

        # Inject only a filesystem failure; keep the entire removal workflow real.
        def unavailable(path, *args, **kwargs):
            if path == prior_keys[0]:
                raise OSError("storage unavailable")
            return unlink(path, *args, **kwargs)

        with patch.object(Path, "unlink", unavailable):
            with self.assertRaisesRegex(OSError, "storage unavailable"):
                self.a.control.handle(
                    "monitor_remove", {"which": "local", "confirmed": True}, self.a.control.csrf
                )
        self.assertTrue(self.a.monitor_setup.out_of_service)
        self.assertEqual(checked_record(self.a.monitor_setup.retirement_path)["phase"], "erase")
        self.assertTrue(prior_keys[0].exists())
        restarted = Engine(load(config_path))
        restarted.control = Control(restarted, config_path)
        self.engines[0] = self.a = restarted
        self.assertTrue(restarted.monitor_setup.out_of_service)
        self.assertEqual(restarted.receive_sms(OWNER, "STATUS"), "")
        restarted.monitor_setup.progress()
        self.assertEqual(checked_record(restarted.monitor_setup.retirement_path)["phase"], "quiet")
        self.assertFalse(
            any(path.exists() for path in prior_keys + restarted.monitor_setup.key_paths)
        )
        self.assertEqual(restarted.subscriptions.cached_records(), {})

    # An unsubmitted scoped receipt expires without leaving authentication material on disk.
    def test_remote_retirement_expires_undelivered_receipt_key(self):
        from core.monitor_setup import checked_record

        self.configure(self.a, self.b)
        self.enroll(self.a, self.b)
        self.a.monitor_setup.remove("partner")
        # Deliver the request but leave the retired monitor's receipt queued.
        self.a.messages.send_one(
            lambda number, text, stamp: self.b.receive_sms(A, text), self.a.lock
        )
        self.assertTrue(self.b.monitor_setup.out_of_service)
        state = checked_record(self.b.monitor_setup.retirement_path)
        self.assertIn("receipt_key", state)
        self.assertFalse(any(path.exists() for path in self.b.monitor_setup.key_paths))
        with patch.object(self.b.clock, "time", return_value=state["deadline"]):
            self.b.monitor_setup.poll()
        self.assertNotIn("receipt_key", checked_record(self.b.monitor_setup.retirement_path))
        self.assertIn("unconfirmed", self.a.monitor_setup.view()["message"])
