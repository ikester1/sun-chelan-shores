"""Offline ICR adapter, shared RTU and commissioning-path verification."""

import json
import os
from pathlib import Path
import pty
import struct
import tempfile
import threading
import unittest
from unittest.mock import patch
from core.administration import Control, LocalServer, request
from core.configuration import load
from core.modbus import crc16, rtu_read
from core.monitoring_engine import Engine
from core.panel_inputs import NAMES
from core.sms_queues import Incoming, Outgoing
from targets.advantech.adapter import Transport, receive_hook
from tests.observations import sample


class AdvantechTests(unittest.TestCase):
    # Use the documented firmware command with a bounded invocation, never a host reboot.
    def test_application_watchdog_command(self):
        from targets.advantech.adapter import watchdog_control

        with patch("shutil.which", return_value=None):
            self.assertIsNone(watchdog_control({"target": "advantech"}))
        with (
            patch("shutil.which", return_value="/bin/xbus"),
            patch("time.sleep"),
            patch(
                "core.system_information.command_output",
                return_value={"exit_code": 0, "output": ""},
            ) as command,
        ):
            control = watchdog_control({"target": "advantech"})
            control(300)
            control(0)
            self.assertEqual(
                [call.args[0] for call in command.call_args_list],
                [
                    ["xbus", "write", "watchdog/proc/septic_monitor", "Timeout:300"],
                    ["xbus", "write", "watchdog/proc/septic_monitor", "Timeout:0"],
                ],
            )
            self.assertTrue(all(call.kwargs["timeout"] == 2 for call in command.call_args_list))
            command.return_value = {"exit_code": 1, "output": "rejected"}
            with self.assertRaises(RuntimeError):
                control(300)

    # Upgrades discard legacy selector and check records.
    def test_legacy_selector_mapping_removed(self):
        config = load("targets/advantech/config.json")
        config["reader"]["mapping"]["test_mode"] = {"offset": 6}
        config["hardware_checks"] = {"selector_verified": True}
        Path(str(self.path) + ".bak").unlink()
        self.path.write_text(json.dumps(config))
        migrated = load(self.path)
        self.assertNotIn("test_mode", migrated["reader"]["mapping"])
        self.assertNotIn("hardware_checks", migrated)

    # Saved input or SMS overrides cannot change the release mapping.
    def test_native_reader_ignores_saved_acquisition_overrides(self):
        from core.configuration import save, write

        config = load("targets/advantech/config.json")
        config["reader"]["mapping"]["high_water"] = {"offset": 7, "invert": True}
        config["reader"]["baud"] = 19200
        config["sms_command"] = ["other"]
        Path(str(self.path) + ".bak").unlink()
        self.path.write_text(json.dumps(config))
        active = load(self.path)
        self.assertEqual(active["reader"]["mapping"]["high_water"], {"offset": 0})
        self.assertEqual(active["reader"]["baud"], 9600)
        self.assertEqual(active["sms_command"], ["/opt/pduSMS/bin/pduSMS"])
        with self.assertRaises(ValueError):
            save(self.path, active, {"reader": {"baud": 19200}})
        write(self.path, active)
        self.assertNotIn("reader", json.loads(self.path.read_text()))

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir="/dev/shm")
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.config = load("targets/simulator/config.json")
        self.config.update(
            station_role="standalone",
            partner={"number": ""},
            simulator_partner_port=None,
            simulator_peer_number="",
        )
        self.config.update(
            volatile_directory=str(self.folder),
            subscriptions_file=str(self.folder / "phones.txt"),
            counter_snapshot_directory=str(self.folder / "counters"),
            system_name="Test Site",
        )
        self.path = self.folder / "config.json"
        self.path.write_text(json.dumps(self.config))
        self.engine = Engine(self.config)
        self.control = Control(self.engine, self.path)

    # Exercise the real serial reader against a pseudo-terminal Modbus device.
    def test_rtu_read_crc_timeout_and_read_only_request(self):
        config = {
            "device": "",
            "baud": 9600,
            "unit": 1,
            "function": 2,
            "address": 0,
            "count": 16,
            "timeout_seconds": 0.15,
            "mapping": {name: {"offset": i} for i, name in enumerate(NAMES)},
        }
        for corrupt in (False, True):
            master, slave = pty.openpty()
            config["device"] = os.ttyname(slave)
            received = []

            # Respond only after validating the actual on-wire read request.
            def device(master=master, received=received, corrupt=corrupt):
                packet = b""
                while len(packet) < 8:
                    packet += os.read(master, 8 - len(packet))
                received.append(packet)
                body = bytes([1, 2, 2, 1, 0])
                body += struct.pack("<H", crc16(body) ^ int(corrupt))
                os.write(master, body[:2])
                os.write(master, body[2:])

            thread = threading.Thread(target=device, daemon=True)
            thread.start()
            try:
                if corrupt:
                    with self.assertRaisesRegex(ValueError, "CRC"):
                        rtu_read(config)
                else:
                    self.assertTrue(rtu_read(config)["inputs"]["high_water"])
                thread.join(1)
                self.assertEqual(received[0][:2], bytes([1, 2]))
                self.assertEqual(crc16(received[0][:-2]), struct.unpack("<H", received[0][-2:])[0])
            finally:
                os.close(slave)
                os.close(master)
        master, slave = pty.openpty()
        config["device"] = os.ttyname(slave)
        try:
            with self.assertRaises(TimeoutError):
                rtu_read(config)
        finally:
            os.close(slave)
            os.close(master)

    # Prove shell metacharacters are plain SMS text and native errors stay errors.
    def test_native_sms_argument_safety_and_timeout(self):
        config = {"commissioning_enabled": True, "sms_command": ["sms"], "sms_timeout_seconds": 3}
        transport = Transport(config)
        with patch("core.system_information.command_output") as run:
            run.return_value = {"exit_code": 0, "output": ""}
            self.assertEqual(transport.send("2065550101", '$(bad); "quoted"', 0), "SUBMITTED")
            self.assertEqual(run.call_args.args[0], ["sms", "+12065550101", '$(bad); "quoted"'])
            self.assertEqual(run.call_args.args[1], 3)
            run.return_value = {"exit_code": 1, "output": "SIM not ready"}
            with self.assertRaises(RuntimeError):
                transport.send("2065550101", "x", 0)
        with self.assertRaises(RuntimeError):
            Transport({}).send("2065550101", "x", 0)

    # Pass every supplied hook word regardless of firmware authorization flag.
    def test_receive_hook_has_no_guessed_word_cap(self):
        captured = []
        with patch(
            "core.administration.request",
            side_effect=lambda *args: captured.append(args) or {"accepted": True},
        ):
            receive_hook(self.config, ["0", "2065550101", "SUBSCRIBE"] + ["word"] * 12)
        self.assertEqual(captured[0][2]["message"].split(), ["SUBSCRIBE"] + ["word"] * 12)
        self.assertEqual(captured[0][2]["sender"], "+12065550101")

    # The old browser actions cannot inject observations or bypass monitoring.
    # A poll during state assembly cannot mix success metadata with failed inputs or vice versa.
    def test_acquisition_snapshot(self):
        control = self.control
        good, bad = sample(high_water=True), {"ok": False, "error": "lost"}
        control.process_reading(good)
        settings = control.settings
        for record in (bad, good):
            # Inject the next observation between two fields in the old state response.
            def advance(record=record):
                control.process_reading(record)
                return settings()

            with patch.object(control, "settings", advance):
                state = control.handle("state")
            self.assertEqual(state["last_acquisition"]["ok"], state["actual_inputs"] is not None)
            raw = control.handle("hardware_read", csrf=control.csrf)
            self.assertEqual(raw["last_acquisition"]["ok"], record["ok"])
            self.assertEqual(raw["inputs"] is not None, record["ok"])

    # Even an authenticated, confirmed request cannot substitute inspection readings.
    def test_retired_inspection_actions(self):
        for action in ("test_start", "test_inputs", "test_end", "verify_input", "confirm_readings"):
            with self.assertRaises(ValueError):
                self.control.handle(
                    action, {"high_water": True, "confirmed": True}, self.control.csrf
                )
        self.control.process_reading({"ok": False, "error": "timeout"})
        self.assertFalse(self.control.last_read["ok"])

    # Require a token for changes and preserve the existing subscriptions/config paths.
    def test_settings_and_direct_service_send(self):
        with self.assertRaises(PermissionError):
            self.control.handle("service_send", {"message": "hello"})
        result = self.control.handle(
            "save_settings", {"site_name": "Another Site"}, self.control.csrf
        )
        self.assertFalse(result["restart_required"])
        self.assertEqual(
            json.loads(self.path.read_text())["subscriptions_file"],
            self.config["subscriptions_file"],
        )
        with self.assertRaises(ValueError):
            self.control.handle("service_preview", {}, self.control.csrf)
        self.engine.subscriptions.command("+12065550101", "SUBSCRIBE Rowan")
        result = self.control.handle("service_send", {"message": "Testing now"}, self.control.csrf)
        self.assertTrue(result["queued"])
        self.assertEqual(result["route"], "local")
        self.assertEqual(result["recipients"], len(self.engine.messages.pending))
        self.assertEqual("SERVICE MESSAGE\nTesting now", result["message"])
        self.control.handle("service_send", {"message": "Finished"}, self.control.csrf)
        self.assertTrue(
            any("SERVICE MESSAGE\nFinished" in r["message"] for r in self.engine.outbox)
        )

    def test_service_send_refusals_and_partner_admission(self):
        """Only accepted work is queued, and a peer request is never a local phone count."""

        def send():
            """Submit the same protected request through the real service action."""
            return self.control.handle("service_send", {"message": "Checking"}, self.control.csrf)

        self.engine.subscriptions.save({})
        self.assertIn("no subscribed", send()["reason"])
        self.engine.subscriptions.command("+12065550101", "SUBSCRIBE Rowan")
        self.engine.texts_off = True
        self.assertIn("texts are off", send()["reason"])
        self.engine.texts_off = False
        with patch.object(self.engine.messages, "capacity", self.engine.messages.reserve):
            refused = send()
            self.assertFalse(refused["queued"])
            self.assertIn("queue is full", refused["reason"])
        self.engine.c["station_role"] = "sand_filter"
        link = self.engine.station_link
        link.enabled, link.service = True, "enabled"
        with patch.object(link, "notification", return_value=True):
            pending = send()
            self.assertTrue(pending["queued"])
            self.assertEqual(pending["route"], "partner")
            self.assertNotIn("recipients", pending)
        with patch.object(link, "notification", return_value=False):
            self.assertEqual(send()["route"], "local")

    # Clear ended history while retaining ongoing alarms, inputs and pump meters.
    def test_status_clear_and_high_water_timestamp(self):
        self.engine.step(sample(high_water=True), 1000, 0)
        self.engine.step(sample(high_water=True), 1001, 1)
        self.engine.subscriptions.command("2065550101", "SUBSCRIBE Administrator")
        self.engine.subscriptions.set_administrator("2065550101", True)
        self.assertIn("cleared", self.engine.receive_sms("2065550101", "STATUS CLEAR"))
        self.assertIn("high_water", self.engine.s["alarms"])
        self.engine.step(sample(), 1002, 2)
        self.assertEqual(self.engine.s["high_water_condition"]["started_at"], 1001)
        for t in range(3, 304):
            self.engine.step(sample(), 1000 + t, t)
        self.engine.clear_past_problems()
        self.assertIsNone(self.engine.s["high_water_condition"])
        self.assertFalse(self.engine.s["alarms"])

    # Exercise the actual private IPC handoff used by the firmware receive hook.
    def test_local_ipc_accepts_incoming_and_denies_unauthorized_actions(self):
        incoming = Incoming(self.engine.receive_sms)
        server = LocalServer(self.control, incoming)
        try:
            state = request(self.config, "state")
            self.assertEqual(state["settings"]["system_name"], "Test Site")
            with self.assertRaises(ValueError):
                request(self.config, "test_start", {})
            self.assertTrue(
                request(self.config, "incoming_sms", {"sender": "2065550101", "message": "HELP"})[
                    "accepted"
                ]
            )
            self.assertTrue(incoming.process_one())
        finally:
            server.close()

    # A failed long-message utility call retries the whole submission, not custom parts.
    def test_long_submission_retries_and_priority(self):
        queue = Outgoing(5, 1, retry_seconds=[0])
        lock = threading.Lock()
        attempts = []
        normal = {"recipient": "normal", "message": "a" * 400, "time": 0}
        queue.submit(normal, 30)

        # Record the entire message before simulating a transient transport failure.
        def flaky(recipient, text, stamp):
            attempts.append((recipient, text))
            if len(attempts) == 1:
                raise TimeoutError("network")
            return "SUBMITTED"

        queue.send_one(flaky, lock)
        self.assertEqual(normal["status"], "RETRY_PENDING")
        queue.submit({"recipient": "high", "message": "urgent", "time": 0}, 0)
        queue.send_one(flaky, lock)
        queue.send_one(flaky, lock)
        self.assertEqual([n for n, t in attempts], ["normal", "high", "normal"])
        self.assertEqual(attempts[0][1], attempts[2][1])
        self.assertEqual(normal["status"], "SUBMITTED")

    # A slow subscriber-file operation must not hold up high-water generation.
    def test_cached_recipients_keep_polling_independent_of_subscription_io(self):
        with patch.object(
            self.engine.subscriptions, "recipients", side_effect=AssertionError("disk lookup")
        ):
            self.engine.step(sample(high_water=True), 1000, 0)
            self.engine.step(sample(high_water=True), 1001, 1)
        self.assertTrue(
            any("A septic tank is too full." in entry["message"] for entry in self.engine.outbox)
        )

    # Real subscriber tests never accept a number outside the list.
    def test_subscriber_only(self):
        with self.assertRaises(ValueError):
            self.control.handle("sms_test", {"recipient": "2065550189"}, self.control.csrf)

    # An unauthenticated CGI invocation must fail without returning the admin page.
    def test_cgi_requires_router_authentication(self):
        from targets.advantech.adapter import cgi
        import io
        from contextlib import redirect_stdout

        output = io.StringIO()
        with patch.dict(os.environ, {}, clear=True), redirect_stdout(output):
            cgi(self.config, str(self.path))
        self.assertIn("403 Forbidden", output.getvalue())
        self.assertNotIn("<!doctype html>", output.getvalue())

    # Serve replacement PDFs through the authenticated native route, including old admin bookmarks.
    def test_cgi_current_guides_and_retired_admin_bookmark(self):
        from targets.advantech.adapter import cgi
        from contextlib import redirect_stdout
        import io

        expected = {
            "user": "hoa-system-operating-manual",
            "guest": "guest-handout",
            "administrator": "monitor_guide",
            "installer": "monitor_service_guide",
            "maintainer": "software-maintainer-reference",
        }
        for route, name in expected.items():
            with self.subTest(route=route):
                output = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
                environment = {
                    "REMOTE_USER": "root",
                    "QUERY_STRING": "guide=" + route,
                    "REQUEST_METHOD": "GET",
                }
                with patch.dict(os.environ, environment, clear=True), redirect_stdout(output):
                    cgi(self.config, str(self.path))
                output.flush()
                body = output.buffer.getvalue()
                self.assertIn(b"Content-Type: application/pdf", body)
                self.assertIn((name + ".pdf").encode(), body)
                self.assertIn(b"%PDF-", body)

    # Allow configuration through authenticated CGI even before the service can start.
    def test_stopped_cgi_exposes_only_editable_settings_and_can_save_name(self):
        from targets.advantech.adapter import cgi
        import io
        from contextlib import redirect_stdout

        output = io.StringIO()
        with (
            patch.dict(
                os.environ,
                {"REMOTE_USER": "root", "QUERY_STRING": "api=1", "REQUEST_METHOD": "GET"},
                clear=True,
            ),
            redirect_stdout(output),
        ):
            cgi(self.config, str(self.path))
        result = json.loads(output.getvalue().split("\n\n", 1)[1])
        self.assertNotIn("subscriptions_file", result["settings"])
        payload = json.dumps(
            {"action": "save_settings", "data": {"site_name": "CGI Site"}, "token": result["token"]}
        ).encode()
        environment = {
            "REMOTE_USER": "root",
            "QUERY_STRING": "api=1",
            "REQUEST_METHOD": "POST",
            "CONTENT_TYPE": "application/json",
            "CONTENT_LENGTH": str(len(payload)),
        }
        output = io.StringIO()
        with (
            patch.dict(os.environ, environment, clear=True),
            patch("sys.stdin", io.TextIOWrapper(io.BytesIO(payload))),
            redirect_stdout(output),
        ):
            cgi(self.config, str(self.path))
        self.assertTrue(json.loads(output.getvalue().split("\n\n", 1)[1])["saved"])
        self.assertEqual(json.loads(self.path.read_text())["site_name"], "CGI Site")

    # Restart a crashed private child and stop supervision deliberately without respawn.
    def test_supervisor_recovers_child_and_respects_stop(self):
        import signal
        import socket
        import subprocess
        import sys
        import time
        from core.service_control import stop_service

        with socket.socket() as port_socket:
            port_socket.bind(("127.0.0.1", 0))
            port = port_socket.getsockname()[1]
        self.config["web"]["port"] = port
        self.config["poll_seconds"] = 0.1
        inputs = self.folder / "inputs.json"
        inputs.write_text(json.dumps(sample()))
        self.config["reader"]["input_file"] = str(inputs)
        self.config["reader_command"] = [
            sys.executable,
            "-m",
            "core.panel_input_reader",
            "--config",
            str(self.path),
        ]
        # Update both checked copies and the binding so recovery cannot select a live port.
        from core.configuration import write

        write(self.path, self.config)
        self.assertEqual(load(self.path)["web"]["port"], port)
        process = subprocess.Popen(
            [sys.executable, "-m", "core.service_control", "--config", str(self.path), "supervise"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )

        # Wait only for this supervisor's own monitor child and its health file.
        def child_after(previous=None):
            deadline = time.monotonic() + 7
            while time.monotonic() < deadline:
                path = Path("/proc/%d/task/%d/children" % (process.pid, process.pid))
                if path.exists():
                    for value in path.read_text().split():
                        pid = int(value)
                        if (
                            pid != previous
                            and b"core.monitor_service"
                            in Path("/proc/%d/cmdline" % pid).read_bytes()
                            and (self.folder / "health.json").exists()
                        ):
                            return pid
                time.sleep(0.03)
            self.fail("Supervisor did not start/restart its monitor child")

        try:
            first = child_after()
            os.killpg(first, signal.SIGKILL)
            second = child_after(first)
            self.assertNotEqual(first, second)
            stop_service(self.config, self.path.resolve())
            process.wait(timeout=5)
            self.assertFalse((self.folder / "supervisor.pid").exists())
            self.assertEqual(process.returncode, 0)
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            if process.stderr:
                process.stderr.close()

    # A stop cannot return success while a start is still establishing supervisor ownership.
    def test_lifecycle_waits_for_start_acknowledgment(self):
        from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
        from threading import Event
        from unittest.mock import Mock
        from core.service_control import lifecycle

        checking, published, stopping = Event(), Event(), Event()
        child = Mock(pid=2345)
        child.poll.return_value = None

        def publisher(*_):
            if published.is_set():
                return child.pid
            return None

        def launch(*args, **kwargs):
            checking.set()
            return child

        def stop():
            stopping.set()
            return lifecycle(self.path, self.config, "stop")

        with (
            patch("core.service_control.subprocess.Popen", side_effect=launch) as spawn,
            patch("core.service_control.supervisor_pid", side_effect=publisher),
            ThreadPoolExecutor(max_workers=2) as worker,
        ):
            start = worker.submit(lifecycle, self.path, self.config, "start")
            try:
                self.assertTrue(checking.wait(2))
                self.assertFalse(start.done())
                stopped = worker.submit(stop)
                self.assertTrue(stopping.wait(2))
                with self.assertRaises(FutureTimeout):
                    stopped.result(timeout=0.1)
                self.assertFalse((self.folder / "stop.request").exists())
            finally:
                published.set()
            self.assertEqual(start.result(timeout=3), ("Monitor supervisor requested", 0))
            self.assertEqual(stopped.result(timeout=3), ("", 0))
            self.assertTrue((self.folder / "stop.request").exists())
        spawn.assert_called_once()

    # A real start acknowledgment permits immediate stop without leaving a supervisor lease behind.
    def test_lifecycle_start_and_immediate_stop_release_lease(self):
        import subprocess
        from core.service_control import lifecycle, supervisor_pid, supervisor_running

        self.path.write_text(json.dumps(self.config))
        launch = subprocess.Popen
        children = []

        def spawn(*args, **kwargs):
            child = launch(*args, **kwargs)
            children.append(child)
            return child

        with patch("core.service_control.subprocess.Popen", side_effect=spawn):
            try:
                self.assertEqual(
                    lifecycle(self.path, self.config, "start"), ("Monitor supervisor requested", 0)
                )
                self.assertEqual(
                    supervisor_pid(self.folder / "supervisor.pid", self.path), children[0].pid
                )
                self.assertEqual(lifecycle(self.path, self.config, "stop"), ("", 0))
                self.assertFalse(supervisor_running(self.folder))
                self.assertFalse((self.folder / "supervisor.pid").exists())
            finally:
                for child in children:
                    if child.poll() is None:
                        child.terminate()
                    child.wait(timeout=5)

    # A timed-out startup leaves a stop fence and terminates only the process it launched.
    def test_startup_timeout_fences_delayed_supervision(self):
        from unittest.mock import Mock
        from core.service_control import lifecycle

        child = Mock(pid=2345)
        with (
            patch("core.service_control.subprocess.Popen", return_value=child),
            patch("core.service_control.SUPERVISOR_START_SECONDS", 0),
        ):
            with self.assertRaisesRegex(TimeoutError, "did not acknowledge startup"):
                lifecycle(self.path, self.config, "start")
        child.terminate.assert_called_once()
        self.assertTrue((self.folder / "stop.request").exists())

    # A PID file disappearing early is not successful cleanup while the lifetime lease is held.
    def test_stop_refuses_to_claim_an_unverified_supervisor_stopped(self):
        from core.service_control import lifecycle
        from core.storage import lock_file

        with lock_file(self.folder / "supervisor.lock"):
            with self.assertRaisesRegex(RuntimeError, "identity could not be verified"):
                lifecycle(self.path, self.config, "stop")
        self.assertEqual(lifecycle(self.path, self.config, "stop"), ("", 0))

    # Native submission preserves the actual LIST Unicode without a parallel encoder.
    def test_native_list_symbols_pass_to_vendor_utility_unchanged(self):
        from core.sms_text import subscriber_list

        text = subscriber_list(
            {},
            {"+12065550101": {"name": "Bill", "administrator": True, "periodic_status": True}},
            "+12065550101",
        )
        with patch(
            "core.system_information.command_output", return_value={"exit_code": 0, "output": ""}
        ) as command:
            result = Transport(
                {"commissioning_enabled": True, "sms_command": ["/opt/pduSMS/bin/pduSMS"]}
            ).send("+12065550101", text, 0)
        self.assertEqual(result, "SUBMITTED")
        self.assertEqual(
            command.call_args.args[0], ["/opt/pduSMS/bin/pduSMS", "+12065550101", text]
        )

    # Drive the native reader CLI through a PTY and the removed router input.
    def test_native_reader_handles_serial_failure_without_router_input(self):
        from concurrent.futures import ThreadPoolExecutor
        import select
        import subprocess
        import sys
        import time

        config = load("targets/advantech/config.json")
        config["volatile_directory"] = str(self.folder)
        config["reader"]["timeout_seconds"] = 0.3
        path = self.folder / "native.json"
        commands = tempfile.TemporaryDirectory()
        self.addCleanup(commands.cleanup)
        selector = Path(commands.name) / "io"
        selector.write_text(
            '#!/bin/sh\n[ "$*" = "get bin0" ] || exit 2\nprintf "%s\\n" "$FIXTURE_SELECTOR"\n'
        )
        selector.chmod(0o700)
        for mode, selector_output in (("normal", "unexpected"), ("crc", "1"), ("truncated", "1")):
            with self.subTest(mode=mode):
                master, slave = pty.openpty()
                try:
                    config["reader"]["device"] = os.ttyname(slave)
                    path.write_text(json.dumps(config))
                    response = bytes([1, 2, 2, 1, 0])
                    response += struct.pack("<H", crc16(response) ^ (mode == "crc"))

                    def device(master, response, mode):
                        request_bytes = b""
                        while len(request_bytes) < 8:
                            if not select.select([master], [], [], 1)[0]:
                                raise TimeoutError("Reader did not submit the RTU request")
                            request_bytes += os.read(master, 8 - len(request_bytes))
                        os.write(master, response[:2])
                        if mode != "truncated":
                            time.sleep(0.02)
                            os.write(master, response[2:])
                        return request_bytes

                    with ThreadPoolExecutor(1) as worker:
                        reply = worker.submit(device, master, response, mode)
                        run = subprocess.run(
                            [
                                sys.executable,
                                "-m",
                                "core.panel_input_reader",
                                "--active-config",
                                json.dumps(config),
                            ],
                            env={
                                **os.environ,
                                "PATH": commands.name + os.pathsep + os.environ["PATH"],
                                "FIXTURE_SELECTOR": selector_output,
                            },
                            capture_output=True,
                            text=True,
                            timeout=4,
                        )
                        packet = reply.result(1)
                    self.assertEqual(packet[:6], bytes([1, 2, 0, 0, 0, 16]))
                    self.assertEqual(crc16(packet[:-2]), struct.unpack("<H", packet[-2:])[0])
                    record = json.loads(run.stdout)
                    if mode in ("normal", "test"):
                        self.assertEqual(run.returncode, 0)
                        self.assertTrue(record["inputs"]["high_water"])
                        self.assertNotIn("test_mode", record["inputs"])
                    else:
                        self.assertFalse(record["ok"])
                        self.assertNotIn("inputs", record)
                finally:
                    os.close(slave)
                    os.close(master)
