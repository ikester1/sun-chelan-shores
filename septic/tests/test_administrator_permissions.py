"""Exercise durable roles, SMS recovery, reauthorization and browser isolation."""

import concurrent.futures
import json
from pathlib import Path
import tempfile
from threading import Event
import time
import unittest
from unittest.mock import patch
from core import configuration
from core.subscriptions import Subscriptions
from core.sms_commands import incoming_reply
from core.configuration import load, save
from core.monitoring_engine import Engine
from core.administration import Control
from core.setup_status import progress, INPUT_CHANNELS
from tests.private_station import Clock
from tests.observations import sample

A, B, C = "+12065550101", "+12065550102", "+12065550103"


class AdministratorTests(unittest.TestCase):
    # Give every test its own persistent list, configuration and volatile state.
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.store = Subscriptions(self.folder / "subscriptions.txt")
        for number, name in ((A, "Alice"), (B, "Bob"), (C, "Chris")):
            self.store.command(number, "SUBSCRIBE " + name)
        self.config = load("targets/simulator/config.json")
        self.config.update(
            station_role="standalone",
            partner={"number": ""},
            simulator_partner_port=None,
            simulator_peer_number="",
        )
        self.config.update(
            volatile_directory=str(self.folder / "ram"),
            subscriptions_file=str(self.store.path),
            counter_snapshot_directory=str(self.folder / "counters"),
        )
        Path(self.config["volatile_directory"]).mkdir()
        self.path = self.folder / "config.json"
        self.path.write_text(json.dumps(self.config))

    # Confirm a pending change using only the code returned to this sender.
    def confirm(self, number, request):
        reply = self.store.command(number, request)
        self.assertIn("ADMIN CONFIRM", reply)
        return self.store.command(
            number, "ADMIN CONFIRM " + reply.split("ADMIN CONFIRM ")[1].split()[0].lower()
        )

    # Bootstrap from a subscribed phone and preserve names/preferences on grants.
    def test_bootstrap_then_restrict_existing_members(self):
        self.store.set_administrator(A, True)
        before = self.store.load()
        self.assertIn("granted", self.confirm(A, "ADMIN GRANT " + B))
        after = Subscriptions(self.store.path).load()
        self.assertTrue(after[B]["administrator"])
        for number in before:
            self.assertEqual(before[number]["name"], after[number]["name"])
            self.assertEqual(before[number]["periodic_status"], after[number]["periodic_status"])
        self.assertIn("permission required", self.store.command(C, "ADMIN GRANT " + A))
        self.assertIn("granted", self.confirm(B, "ADMIN GRANT " + C))
        self.assertIn("Administrators", self.store.command(A, "LIST"))
        self.assertIn(B, self.store.command(B, "ADMIN LIST"))

    # Reject grants that would create a new phone record, including web requests.
    def test_only_existing_numbers_and_no_add_remove_aliases(self):
        self.store.set_administrator(A, True)
        self.assertIn("SUBSCRIBE", self.store.command(A, "ADMIN GRANT 2065550199"))
        with self.assertRaises(ValueError):
            self.store.set_administrator("2065550199", True)
        for request in ("ADMIN ADD " + B, "ADMIN REMOVE " + B):
            self.assertIn("ADMIN GRANT", self.store.command(A, request))
        self.assertEqual(len(self.store.load()), 3)
        self.assertEqual(sum(r["administrator"] for r in self.store.load().values()), 1)

    # A confirmation must match, be fresh, and not survive a restart or reuse.
    def test_confirmation_expiry_replacement_and_restart(self):
        self.store.set_administrator(B, True)
        self.store.set_administrator(A, True)
        first = self.store.command(A, "ADMIN GRANT " + C).split("ADMIN CONFIRM ")[1].split()[0]
        self.store.command(A, "ADMIN REVOKE " + B)
        self.assertIn("invalid", self.store.command(A, "ADMIN CONFIRM " + first))
        reply = self.store.command(A, "ADMIN GRANT " + C)
        code = reply.split("ADMIN CONFIRM ")[1].split()[0]
        with patch("core.subscriptions.time.monotonic", return_value=time.monotonic() + 301):
            self.assertIn("expired", self.store.command(A, "ADMIN CONFIRM " + code))
        reply = self.store.command(A, "ADMIN GRANT " + C)
        code = reply.split("ADMIN CONFIRM ")[1].split()[0]
        self.assertIn("invalid", Subscriptions(self.store.path).command(A, "ADMIN CONFIRM " + code))

    # Recheck authorization when a former administrator confirms an old request.
    def test_revoked_sender_cannot_confirm(self):
        self.store.set_administrator(A, True)
        self.store.set_administrator(B, True)
        reply = self.store.command(A, "ADMIN GRANT " + C)
        code = reply.split("ADMIN CONFIRM ")[1].split()[0]
        self.store.set_administrator(A, False)
        self.assertIn("required", self.store.command(A, "ADMIN CONFIRM " + code))
        self.assertFalse(self.store.load()[C]["administrator"])

    # Two bootstrap confirmations cannot each exploit the zero-admin exception.
    def test_sms_bootstrap_rejected_across_store_instances(self):
        second = Subscriptions(self.store.path)
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            replies = list(
                pool.map(
                    lambda item: item[0].command(item[1], "ADMIN GRANT " + item[1]),
                    [(self.store, A), (second, B)],
                )
            )
        self.assertTrue(all("Service Sign-In" in reply for reply in replies))
        self.assertFalse(any(r["administrator"] for r in self.store.load().values()))

    # Last admin may quit; rejoining does not recover the previous permission.
    def test_last_removal_warns_and_requires_site_recovery(self):
        self.store.set_administrator(A, True)
        original = self.store.path.read_bytes()
        reply = self.store.command(A, "STOP")
        self.assertIn("on-site visit", reply)
        self.assertEqual(original, self.store.path.read_bytes())
        self.assertIn(
            "unsubscribed",
            self.store.command(A, "ADMIN CONFIRM " + reply.split("ADMIN CONFIRM ")[1].split()[0]),
        )
        self.assertNotIn(A, self.store.load())
        self.assertIn("Service Sign-In", self.store.command(B, "ADMIN GRANT " + B))
        self.store.set_administrator(B, True)
        self.assertIn("revoked", self.confirm(B, "ADMIN REVOKE " + B))
        self.assertIn("Service Sign-In", self.store.command(C, "ADMIN GRANT " + C))

    # Unsubscribed senders never get the bootstrap exception or sensitive HELP.
    def test_help_and_bootstrap_require_membership(self):
        unknown = "+12065550199"
        self.assertNotIn("ADMIN GRANT", incoming_reply(self.config, unknown, "HELP", self.store))
        # The no-administrator notice is in ADMIN LIST and Wi-Fi, not ordinary HELP.
        self.assertNotIn("Service Sign-In", incoming_reply(self.config, A, "HELP", self.store))
        self.assertIn("Service Sign-In", self.store.command(A, "ADMIN LIST"))
        self.assertNotIn("STATUS CLEAR", incoming_reply(self.config, A, "HELP", self.store))
        self.assertIn("SUBSCRIBE", self.store.command(unknown, "ADMIN GRANT " + unknown))
        self.store.set_administrator(A, True)
        self.assertIn("STATUS CLEAR", incoming_reply(self.config, A, "SERVICE", self.store))
        self.assertNotIn("STATUS CLEAR", incoming_reply(self.config, B, "HELP", self.store))
        self.assertNotIn("ADMIN GRANT", incoming_reply(self.config, B, "HELP", self.store))

    # Restricted clears must preserve ended history until an authorized clear.
    def test_status_clear_authorization_and_active_warning(self):
        engine = Engine(self.config)
        engine.step(sample(high_water=True), 999, -1)
        engine.step(sample(high_water=True), 1000, 0)
        engine.step(sample(), 1001, 1)
        engine.step(sample(), 1002, 2)
        self.assertIn("permission", engine.receive_sms(A, "STATUS CLEAR"))
        self.assertIsNotNone(engine.s["high_water_condition"])
        engine.subscriptions.set_administrator(A, True)
        self.assertIn("cleared", engine.receive_sms(A, "STATUS CLEAR"))
        self.assertFalse(engine.s["high_water_condition"]["active"])
        engine.step(sample(high_water=True), 1003, 3)
        engine.step(sample(high_water=True), 1004, 4)
        engine.receive_sms(A, "STATUS CLEAR")
        self.assertIn("high_water", engine.s["alarms"])
        self.assertTrue(engine.s["high_water_condition"]["active"])

    # Persisting roles can fail without confirming or changing the committed list.
    def test_failed_save_does_not_grant(self):
        self.store.set_administrator(A, True)
        self.store.take_admin_notices()
        reply = self.store.command(A, "ADMIN GRANT " + B)
        code = reply.split("ADMIN CONFIRM ")[1].split()[0]
        with patch.object(self.store, "replace", side_effect=OSError("write failed")):
            self.assertIn("not confirmed", self.store.command(A, "ADMIN CONFIRM " + code))
        self.assertFalse(self.store.load()[B]["administrator"])
        self.assertEqual(self.store.take_admin_notices(), [])

    # Legacy text records have no role until explicitly granted and saved.
    def test_legacy_storage_and_preferences(self):
        Path(str(self.store.path) + ".established").unlink(
            missing_ok=True
        )  # Legacy format, before integrity upgrade.
        Path(str(self.store.path) + ".bak").unlink(missing_ok=True)
        self.store.path.write_text(A + "\tAlice\n" + B + "\tBob\tstatus=off\n")
        restored = Subscriptions(self.store.path)
        self.assertFalse(restored.load()[A]["administrator"])
        self.assertTrue(restored.load()[A]["periodic_status"])
        restored.set_administrator(B, True)
        self.assertIn("status=off\tadmin=on", restored.path.read_text())
        restored.command(B, "SUBSCRIBE Robert")
        self.assertTrue(restored.load()[B]["administrator"])
        self.assertFalse(restored.load()[B]["periodic_status"])

    # Both browser mutation paths use CSRF and notify through the real queue.
    def test_browser_roles_and_clear(self):
        engine = Engine(self.config)
        control = Control(engine, self.path)
        with self.assertRaises(PermissionError):
            control.handle("administrator", {"number": B, "granted": True})
        control.handle("administrator", {"number": B, "granted": True}, control.csrf)
        self.assertTrue(engine.subscriptions.load()[B]["administrator"])
        self.assertTrue(
            any(
                r["recipient"] == B and "permission has been granted" in r["message"]
                for r in engine.outbox
            )
        )
        control.handle("administrator", {"number": B, "granted": False}, control.csrf)
        self.assertEqual(len(engine.subscriptions.load()), 3)
        engine.step(sample(high_water=True), 999, -1)
        engine.step(sample(high_water=True), 1000, 0)
        control.handle("clear_history", {}, control.csrf)
        self.assertIn("high_water", engine.s["alarms"])

    # The overview omits approval details. Only a separate protected setup request gets them.
    def test_overview_and_setup_have_distinct_replies(self):
        control = Control(Engine(self.config), self.path)
        view = {"approval": "123456", "active": False}
        with patch.object(control.engine.monitor_setup, "view", return_value=view):
            overview = control.handle("state")
            self.assertEqual(overview["monitor_setup"], {"active": False})
            self.assertEqual(overview["subscriber_count"], 3)
            with self.assertRaises(PermissionError):
                control.handle("monitor_setup_state", csrf="stale")
            setup = control.handle("monitor_setup_state", csrf=overview["token"])
            self.assertEqual(setup["approval"], view["approval"])
            self.assertIn("self_text", setup)

    # Reinitialization admits a maintenance test without reopening ordinary commands.
    def test_retired_service_actions(self):
        engine = Engine(self.config)
        control = Control(engine, self.path)
        engine.monitor_setup.out_of_service = True
        self.assertIn("last_acquisition", control.handle("hardware_read", {}, control.csrf))
        with self.assertRaisesRegex(ValueError, "out of service"):
            control.handle("sms_test", {"recipient": A}, control.csrf)
        with (
            patch.object(engine.monitor_setup, "reinitializing", return_value=True),
            patch.object(
                engine.communication_tests, "start", return_value={"started": True}
            ) as start,
        ):
            result = control.handle("sms_test", {"recipient": "Alice"}, control.csrf)
            self.assertEqual(result, {"started": True})
            start.assert_called_once_with(A)
            for action in (
                "service_send",
                "reset_totals",
                "plumber",
                "administrator",
                "pair_command",
            ):
                with (
                    self.subTest(action=action),
                    self.assertRaisesRegex(ValueError, "out of service"),
                ):
                    control.handle(action, {}, control.csrf)

    # Reject truthy substitutes before beginning enrollment or removing a monitor.
    def test_setup_actions_require_explicit_booleans(self):
        control = Control(Engine(self.config), self.path)
        setup = control.engine.monitor_setup
        with patch.object(setup, "begin") as begin, patch.object(setup, "remove") as remove:
            with self.assertRaisesRegex(ValueError, "setup action"):
                control.handle("monitor_setup", {"number": B, "join": 1}, control.csrf)
            with self.assertRaisesRegex(ValueError, "Confirm which monitor"):
                control.handle("monitor_remove", {"which": "local", "confirmed": 1}, control.csrf)
            begin.assert_not_called()
            remove.assert_not_called()

    # A legacy confirmation uses the original initiator. A keyed installation requires setup.
    def test_legacy_pairing_confirmation_source(self):
        engine = Engine(self.config)
        control = Control(engine, self.path)
        data = {"command": "PAIR CONFIRM 123456", "sender": B}
        with patch.object(engine.pairing, "command", return_value="Confirmed") as command:
            with self.assertRaisesRegex(ValueError, "No pairing change"):
                control.handle("pair_command", data, control.csrf)
            engine.pairing.op = {"initiator": A}
            reply = control.handle("pair_command", data, control.csrf)
            self.assertEqual(reply, {"message": "Confirmed"})
            engine.pairing.state["partner"]["key_id"] = "test"
            with self.assertRaisesRegex(ValueError, "Use Add or Remove Monitor"):
                control.handle("pair_command", data, control.csrf)
            command.assert_called_once_with(A, data["command"], web=True)

    # Removing the last administrator through either form must stop at the confirmation prompt.
    def test_last_admin_prompt_does_not_edit_or_notify(self):
        engine = Engine(self.config)
        control = Control(engine, self.path)
        control.handle("administrator", {"number": A, "granted": True}, control.csrf)
        before = self.store.path.read_bytes()
        with patch.object(engine, "send_administrator_notices") as notify:
            for action, change in (
                ("administrator", {"granted": False}),
                ("subscription", {"operation": "UNSUBSCRIBE"}),
            ):
                data = dict(change, number=A, confirmed=1)
                reply = control.handle(action, data, control.csrf)
                self.assertTrue(reply["confirmation_required"])
                self.assertEqual(self.store.path.read_bytes(), before)
            notify.assert_not_called()
            removal = {"number": A, "operation": "UNSUBSCRIBE", "confirmed": True}
            control.handle("subscription", removal, control.csrf)
            notify.assert_called_once_with()
        self.assertNotIn(A, engine.subscriptions.load())

    def test_concurrent_totals_confirmation(self):
        """Two requests racing the expiry check must admit only one counter reset."""
        engine = Engine(self.config, clock=Clock())
        control = Control(engine, self.path)
        prompt = control.handle("reset_totals", {}, control.csrf)
        entered, release = Event(), Event()

        def expiry_check():
            """Stop the first request between loading the code and consuming it."""
            entered.set()
            self.assertTrue(release.wait(5))
            return 0

        with (
            concurrent.futures.ThreadPoolExecutor(2) as pool,
            patch.object(engine.clock, "monotonic", side_effect=expiry_check),
            patch.object(engine, "reset_totals", return_value="done") as reset,
        ):
            first = pool.submit(control.handle, "reset_totals", prompt, control.csrf)
            try:
                self.assertTrue(entered.wait(3))
                second = pool.submit(control.handle, "reset_totals", prompt, control.csrf)
                if control.lock.acquire(blocking=False):
                    control.lock.release()
                    self.fail("The pending reset was visible to a second request")
            finally:
                release.set()
            self.assertEqual(first.result(timeout=3)["message"], "done")
            with self.assertRaisesRegex(ValueError, "invalid"):
                second.result(timeout=3)
            reset.assert_called_once_with()

    # The five-minute reset code works at the deadline, expires after it and cannot be reused.
    def test_totals_confirmation_deadline_and_reuse(self):
        clock = Clock()
        engine = Engine(self.config, clock=clock)
        control = Control(engine, self.path)
        engine.s["pumps"]["pump1"]["starts"] = 4
        prompt = control.handle("reset_totals", {}, control.csrf)
        clock.t = 301
        with self.assertRaisesRegex(ValueError, "expired"):
            control.handle("reset_totals", prompt, control.csrf)
        self.assertEqual(engine.s["pumps"]["pump1"]["starts"], 4)
        prompt = control.handle("reset_totals", {}, control.csrf)
        clock.t += 300
        result = control.handle("reset_totals", prompt, control.csrf)
        self.assertIn("Pump totals", result["message"])
        self.assertEqual(engine.s["pumps"]["pump1"]["starts"], 0)
        self.assertEqual(set(engine.subscriptions.load()), {A, B, C})
        with self.assertRaisesRegex(ValueError, "invalid"):
            control.handle("reset_totals", prompt, control.csrf)

    # Keep the saved, live and repair copies intact if a settings write fails.
    def test_settings_write_failure_does_not_publish(self):
        engine = Engine(self.config)
        control = Control(engine, self.path)
        before = self.path.read_bytes()
        old_name = control.saved_config.get("site_name")
        with (
            patch.object(configuration, "write", side_effect=OSError("unavailable")),
            patch.object(engine, "publish") as publish,
        ):
            with self.assertRaisesRegex(OSError, "unavailable"):
                control.handle("save_settings", {"site_name": "New Site"}, control.csrf)
            publish.assert_not_called()
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(control.saved_config.get("site_name"), old_name)
        self.assertEqual(engine.c.get("site_name"), old_name)

    # A slow settings write must serialize edits without stopping the input poller.
    def test_settings_write_precedes_live_update_and_report(self):
        engine = Engine(self.config)
        control = Control(engine, self.path)
        before = self.path.read_bytes()
        writing, resume = Event(), Event()
        write = configuration.write

        # Pause the real write after validation and before the new name is durable.
        def pause_write(path, config):
            writing.set()
            self.assertTrue(resume.wait(5))
            write(path, config)

        with (
            patch.object(configuration, "write", pause_write),
            patch.object(engine, "publish") as publish,
            concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool,
        ):
            changes = {"site_name": "New Site"}
            task = pool.submit(control.handle, "save_settings", changes, control.csrf)
            try:
                self.assertTrue(writing.wait(5))
                self.assertFalse(control.lock.acquire(blocking=False))
                self.assertTrue(engine.lock.acquire(blocking=False))
                try:
                    self.assertNotEqual(engine.c.get("site_name"), "New Site")
                finally:
                    engine.lock.release()
                self.assertEqual(self.path.read_bytes(), before)
                publish.assert_not_called()
            finally:
                resume.set()
            self.assertEqual(task.result(5), {"saved": True, "restart_required": False})
            publish.assert_called_once_with()
        self.assertEqual(load(self.path)["site_name"], "New Site")
        self.assertEqual(control.saved_config["site_name"], "New Site")
        self.assertEqual(engine.c["site_name"], "New Site")

    # Default assignment follows top-to-bottom order and rejects duplicate channels.
    def test_native_mapping_defaults_and_edit_rejection(self):
        config = load("targets/advantech/config.json")
        for key, _, number in INPUT_CHANNELS:
            self.assertEqual(config["reader"]["mapping"][key]["offset"], number)
        self.path.write_text(json.dumps(config))
        with self.assertRaises(ValueError):
            save(self.path, config, {"reader": {"mapping": {"high_water": {"offset": 7}}}})
        with self.assertRaises(ValueError):
            save(self.path, config, {"sms_command": ["other"]})

    # A completed identity needs no manual checkmarks, but actual blockers remain visible.
    def test_readiness_and_runtime_prerequisites(self):
        config = load("targets/advantech/config.json")
        self.assertFalse(progress(config)["complete"])
        config.update(station_role="lakeside", station_number=A, setup_pending=True)
        self.assertFalse(progress(config)["complete"])
        config.pop("setup_pending")
        fault = {
            "required": True,
            "passed": False,
            "requirement": "Serial device",
            "resolution": "Check release",
        }
        state = progress(config, "paired", {"checks": [fault]})
        self.assertTrue(state["complete"])
        self.assertEqual(
            state["blockers"], [{"label": "Serial device", "resolution": "Check release"}]
        )
        self.assertNotIn("hardware_checks", config)
        self.assertIsNone(config.get("power_cycle_output_active"))
        self.assertNotIn("selector", config)

        # Configuration cannot manufacture evidence of a hardware check.
        with self.assertRaises(ValueError):
            save(self.path, self.config, {"hardware_checks": {"power_cycle_verified": True}})

    # Protected web scheduling shares the SMS dates, persistence and cancellation rules.
    def test_visit_control(self):
        from datetime import datetime, timedelta
        from core.visits import ZONE

        engine = Engine(self.config)
        control = Control(engine, self.path)
        day = datetime.now(ZONE).date() + timedelta(days=3)
        data = {"date": day.isoformat()}
        with self.assertRaises(PermissionError):
            control.handle("plumber", data)
        with self.assertRaises(ValueError):
            control.handle("plumber", {"date": "2000-01-01"}, control.csrf)
        # Sand Filter has a replicated read-only list. Scheduling is independent of list authority.
        engine.subscriptions.read_only = True
        control.handle("plumber", data, control.csrf)
        self.assertEqual(engine.visits.view()["date"], data["date"])
        self.assertEqual(Engine(self.config).visits.view()["date"], data["date"])
        control.handle("plumber", {"argument": "CANCEL"}, control.csrf)
        self.assertFalse(engine.visits.times)
