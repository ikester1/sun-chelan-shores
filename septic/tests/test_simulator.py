"""Exercise browser API edits with isolated files, never live simulated inputs."""

from concurrent.futures import ThreadPoolExecutor, TimeoutError
from types import SimpleNamespace
from unittest.mock import Mock, patch
from tests.private_station import private_root, standalone
from http.client import HTTPConnection
import json
import threading
import unittest
from tests.status_expectations import REASSURANCE
from http.server import ThreadingHTTPServer
from targets.simulator.web_server import handler
from core.monitoring_engine import Engine
from core.sms_queues import Incoming
from targets.simulator.simulate import scenario_record, simulation_action
from targets.simulator.adapter import prepare_incoming_sms


class SimulatorHTTP(unittest.TestCase):
    simulation = True

    # Run a private loopback server and propagate worker failures even after a failed assertion.
    def setUp(self):
        self.root = private_root(self)
        config = standalone(self.root)
        # The phone simulator starts with a test recipient and no persistent subscriber file.
        config["recipients"] = ["TEST_RECIPIENT"]
        config.pop("subscriptions_file")
        self.engine = Engine(config)
        self.path = self.root / "inputs.json"
        self.incoming = Incoming(self.engine.receive_sms)
        if self.simulation:
            self.path.write_text(json.dumps(scenario_record("normal")))
        endpoint = (
            handler(self.engine, self.path, self.incoming)
            if self.simulation
            else handler(self.engine)
        )
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), endpoint)
        self.addCleanup(self.server.server_close)
        self.workers = ThreadPoolExecutor(max_workers=2)
        self.addCleanup(self.workers.shutdown)
        serving = self.workers.submit(self.server.serve_forever, 0.02)
        self.addCleanup(serving.result, timeout=3)
        self.addCleanup(self.server.shutdown)

    # Read the first response, including redirects and errors, without following external URLs.
    def _exchange(self, method, path, headers, body=None):
        client = HTTPConnection("127.0.0.1", self.server.server_port, timeout=4)
        try:
            client.request(method, path, body=body, headers=headers)
            with client.getresponse() as response:
                self.assertEqual(response.headers["Cache-Control"], "no-store")
                return response.status, response.headers, response.read()
        finally:
            client.close()

    # Expose raw download bytes and redirect headers.
    def _get(self, path, cookie=""):
        return self._exchange("GET", path, {"Cookie": cookie})

    # Preserve raw request-size probes and expose session changes alongside JSON responses.
    def _post(self, path, payload, cookie="", content_type="application/json", *, origin=None):
        data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        headers = {"Content-Type": content_type, "Cookie": cookie}
        if origin:
            headers["Origin"] = origin
        status, reply, body = self._exchange("POST", "/api/" + path, headers, data)
        return status, json.loads(body), reply.get("Set-Cookie", "").split(";")[0]

    # Read or change the simulated panel using the same HTTP transport as other controls.
    def request(self, payload=None, origin=None):
        if payload is not None:
            return self._post("simulation", payload, origin=origin)[:2]
        status, _, body = self._get("/api/simulation")
        return status, json.loads(body)


class MonitorOnlyTests(SimulatorHTTP):
    simulation = False

    # Neither reads nor writes can enable simulation on a monitor without an input file.
    def test_simulation_disabled_without_file(self):
        self.assertEqual(self.request({"scenario": "normal"})[0], 403)
        self.assertEqual(self.request()[0], 403)
        self.assertEqual(self._get("/api/phone")[0], 403)


class SimulatorTests(SimulatorHTTP):
    # A practice session opens known sections only and expires on monitor replacement.
    def test_get_service_redirects(self):
        self.engine.engine = object()
        status, headers, body = self._get("/admin")
        self.assertEqual((status, headers["Location"], body), (302, "/service", b""))
        self.assertEqual(self._get("/service?next=setup")[0], 200)
        self.assertEqual(self._get("/api/service")[0], 403)
        _, _, cookie = self._post("service-sign-in", {})
        for query, destination in (
            ("", "overview"),
            ("?next=pairing&next=setup", "pairing"),
            ("?next=subscriber-test", "subscriber-test"),
            ("?next=https://example.test", "overview"),
        ):
            status, headers, body = self._get("/service" + query, cookie)
            self.assertEqual(
                (status, headers["Location"], body), (302, "/admin#" + destination, b"")
            )
        self.assertIn(b"/pairing-review.js", self._get("/admin", cookie)[2])
        self.assertEqual(json.loads(self._get("/api/access", cookie)[2]), {"signed_in": True})
        with patch("targets.simulator.web_server.admin_request", return_value={"ok": True}) as read:
            self.assertEqual(self._get("/api/service", cookie)[0], 200)
            self.assertEqual(self._get("/api/admin")[0], 200)
            read.assert_called_with(self.engine.c, "state")
            self.engine.engine = object()
            self.assertEqual(self._get("/api/service", cookie)[0], 403)
            self.assertEqual(read.call_count, 2)

    # Polling a snapshot never starts a visitor status request or writes a simulation input.
    def test_get_status_and_visitor_access(self):
        original = self.path.read_bytes()
        self.engine.admin = True
        self.engine.web_admin = Mock(return_value={"visitor": True})
        with patch.object(self.engine, "snapshot", return_value={"quality": "good"}):
            self.assertEqual(json.loads(self._get("/api/status?refresh=1")[2]), {"quality": "good"})
        self.engine.web_admin.assert_not_called()
        self.assertEqual(json.loads(self._get("/api/visitor")[2]), {"visitor": True})
        self.engine.web_admin.assert_called_once_with("visitor_state")
        self.engine.web_admin.side_effect = OSError("unavailable")
        self.assertEqual(self._get("/api/visitor")[0], 503)
        self.engine.web_admin.reset_mock()
        self.assertEqual(self.request({"wifi_available": False})[0], 200)
        for path in ("/wifi", "/api/visitor"):
            status, _, body = self._get(path)
            self.assertEqual((status, body), (503, b"{}"))
        self.engine.web_admin.assert_not_called()
        self.assertEqual(self.path.read_bytes(), original)

    # A monitor outage leaves the physical panel visible. Loss of station power masks all inputs.
    def test_get_panel_inputs_are_display_only(self):
        original = self.path.read_bytes()
        lake = SimpleNamespace(prefix="lake", alarm_meter={"count": 2, "seconds": 60})
        sand = SimpleNamespace(prefix="sand", alarm_meter={"count": 7, "seconds": 120})
        signals = Mock(return_value={"pump1_running": True})
        physical = SimpleNamespace(lake=lake, sand=sand, signals=signals)
        clock = SimpleNamespace(physical=physical)
        self.engine.position = Mock(return_value="OFF")
        with (
            patch("targets.simulator.adapter.PAIR_CLOCK", clock),
            patch(
                "targets.simulator.web_server.simulation_clock_view",
                return_value={"activity": True},
            ) as view,
        ):
            for profile, panel in (("lakeside", lake), ("sand_filter", sand)):
                self.engine.c["panel_profile"] = profile
                code, state = self.request()
                self.assertEqual(code, 200)
                self.assertEqual(state["panel_alarm"]["count"], panel.alarm_meter["count"])
                self.assertNotIn("duration", panel.alarm_meter)
                self.assertTrue(state["record"]["inputs"]["pump1_running"])
                signals.assert_called_with(panel.prefix)
            view.return_value = {}
            self.assertFalse(self.request()[1]["record"]["inputs"]["pump1_running"])
            view.return_value = {"manual_physics": True}
            self.engine.position.return_value = "NORMAL"
            self.engine.installed = False
            self.assertTrue(self.request()[1]["record"]["inputs"]["pump1_running"])
            self.engine.station_power = False
            self.assertFalse(any(self.request()[1]["record"]["inputs"].values()))
        self.assertEqual(self.path.read_bytes(), original)

    # Only named guides are public. The Guides dialog opens a copy inline.
    def test_get_guide_disposition_and_unknown_paths(self):
        root = self.root
        guide = root / "docs/guides/monitor_guide.pdf"
        guide.parent.mkdir(parents=True)
        guide.write_bytes(b"%PDF-test")
        with patch(
            "targets.simulator.web_server.__file__", str(root / "targets/simulator/web_server.py")
        ):
            for query, disposition in (
                ("", "attachment"),
                ("?view=1", "inline"),
                ("?view=0", "attachment"),
            ):
                status, headers, body = self._get("/guides/" + guide.name + query)
                self.assertEqual(
                    (status, headers["Content-Type"], body), (200, "application/pdf", b"%PDF-test")
                )
                self.assertEqual(
                    headers["Content-Disposition"], f'{disposition}; filename="{guide.name}"'
                )
            status, _, body = self._get("/guides/inputs.json")
            self.assertEqual((status, body), (404, b"Guide unavailable"))
        status, _, body = self._get("/inputs.json?view=1")
        self.assertEqual((status, json.loads(body)), (404, {"error": "not found"}))

    # Keep the bounded event export, CSV quoting and the power-off text fallback intact.
    def test_get_event_download_and_power_off_status(self):
        event = {"id": 7, "time": 42, "kind": "test", "detail": 'one, "two"'}
        with patch.object(self.engine, "recent", return_value=[event]) as recent:
            status, headers, body = self._get("/history.csv?download=1")
            recent.assert_called_once_with("events")
        self.assertEqual((status, headers["Content-Type"]), (200, "text/csv; charset=utf-8"))
        self.assertEqual(headers["Content-Disposition"], 'attachment; filename="septic-events.csv"')
        self.assertEqual(body, b'id,unix_time_utc,kind,detail\r\n7,42,test,"one, ""two"""\r\n')
        self.engine.position = Mock(return_value="OFF")
        with patch("core.volatile_status.read_status") as read:
            status, headers, body = self._get("/status.txt")
            self.assertEqual((status, headers["Content-Type"]), (200, "text/plain; charset=utf-8"))
            self.assertEqual(body, b"Monitor power is OFF. Current conditions are unavailable.\n")
            read.assert_not_called()

    # Only the first query value is used. A bad argument is distinct from an unavailable peer.
    def test_get_queries_and_peer_fallbacks(self):
        self.engine.resolve_phone = Mock(return_value="+12065550100")
        status, _, body = self._get("/api/resolve-phone?value=Test+Person&value=Other")
        self.engine.resolve_phone.assert_called_once_with("Test Person")
        self.assertEqual((status, json.loads(body)), (200, {"number": "+12065550100"}))
        self.engine.resolve_phone.side_effect = ValueError("unknown phone")
        self.assertEqual(self._get("/api/resolve-phone")[0], 400)
        for seconds in ("0", "86400", "1.5"):
            self.assertEqual(self._get("/api/format-interval?seconds=" + seconds)[0], 200)
        for seconds in ("nan", "86401", "-1", "abc", ""):
            self.assertEqual(self._get("/api/format-interval?seconds=" + seconds)[0], 400)
        with patch("targets.simulator.adapter.PAIR_CLOCK", None):
            self.assertEqual(self._get("/api/pairing-review")[0], 404)
            self.assertFalse(json.loads(self._get("/api/exchanges")[2])["peer_available"])

    # The byte limit applies before parsing, sign-in or any operation-specific validation.
    def test_post_request_limits(self):
        self.assertEqual(self._post("simulation?other", {})[0], 404)
        self.assertEqual(self._post("simulation", {}, content_type="text/plain")[0], 415)
        self.assertEqual(self._post("simulation", b"")[1], {"error": "Invalid request size"})
        for path, limit in (
            ("simulation", 4096),
            ("virtual-system", 16384),
            ("service", 32768),
            ("admin", 32768),
            ("sms/message", 262144),
        ):
            with self.subTest(path=path):
                body = b"[]".ljust(limit)
                self.assertEqual(
                    self._post(path, body)[:2], (400, {"error": "Expected a JSON object"})
                )
                self.assertEqual(
                    self._post(path, body + b" ")[:2], (400, {"error": "Invalid request size"})
                )

    # Only the signed-in service page may configure a monitor. The replacement gets a new cookie.
    def test_service_access_follows_monitor_replacement(self):
        self.engine.engine = object()
        self.engine.admin = True
        configure = {"action": "configure_new_monitor", "data": {"name": "Test"}, "token": "one"}

        # Model the station swapping its live engine before the configuration reply.
        def replace(action, data, token):
            self.engine.engine = object()
            return {"saved": True}

        self.engine.web_admin = Mock(side_effect=replace)
        denied = (403, {"error": "Service Sign-In is required"}, "")
        self.assertEqual(self._post("service", configure), denied)
        self.assertEqual(self._post("service-sign-in", {"extra": True})[0], 400)
        status, body, old = self._post("service-sign-in", {})
        self.assertEqual((status, body), (200, {}))
        self.assertTrue(old.startswith(f"monitor_service_{self.server.server_port}="))
        self.assertEqual(self._post("admin", configure, old), denied)
        self.assertEqual(self._post("admin", {"action": "monitor_settings"}, old), denied)
        self.engine.web_admin.assert_not_called()
        status, body, new = self._post("service", configure, old)
        self.assertEqual((status, body), (200, {"saved": True}))
        self.engine.web_admin.assert_called_once_with(
            "configure_new_monitor", {"name": "Test"}, "one"
        )
        self.assertEqual(self._post("service", {}, old), denied)
        self.engine.web_admin.side_effect = None
        self.engine.web_admin.return_value = {"ok": True}
        self.assertEqual(self._post("service", {}, new), (200, {"ok": True}, ""))
        self.assertEqual(self._post("admin", {"action": "status"}), (200, {"ok": True}, ""))

    # Visitor paths select their own actions regardless of the payload and require simulated Wi-Fi.
    def test_visitor_actions_and_wifi(self):
        with patch(
            "targets.simulator.web_server.admin_request", return_value={"ok": True}
        ) as admin:
            for path, action in (
                ("visitor", "visitor_ping"),
                ("self-text", "visitor_self_text"),
                ("status", "visitor_status"),
            ):
                self.assertEqual(
                    self._post(path, {"action": "monitor_settings"}), (200, {"ok": True}, "")
                )
                admin.assert_called_with(self.engine.c, action)
            self.assertEqual(self.request({"wifi_available": False})[0], 200)
            admin.reset_mock()
            self.assertEqual(self._post("status", {}), (503, {}, ""))
            admin.assert_not_called()

    # A start changes just the introduction flags, and invalid requests leave the file alone.
    def test_start_preserves_other_preferences(self):
        path = self.path.with_name("preferences.json")
        self.engine.c["simulator_preferences_file"] = str(path)
        original = {"other": 42, "introduction_pending": True}
        path.write_text(json.dumps(original))
        self.assertEqual(self._post("simulator-start", {"seen": False})[0], 400)
        self.assertEqual(json.loads(path.read_text()), original)
        self.assertEqual(self._post("simulator-start", {"seen": True}), (200, {}, ""))
        self.assertEqual(
            json.loads(path.read_text()), {"other": 42, "seen": True, "introduction_pending": False}
        )

    # Another thread cannot step the pair between saving a smaller site and capping occupancy.
    def test_virtual_settings_and_occupancy_share_pair_lock(self):
        from core.storage import replace_durable
        from targets.simulator.virtual_system import defaults

        path = self.path.with_name("virtual.json")
        clock = SimpleNamespace(lock=threading.Lock())
        entered, release = threading.Event(), threading.Event()
        locked_at_write = []

        # Check the first write on the server thread without replacing the storage logic.
        def observe_save(filename, text):
            locked_at_write.append(clock.lock.locked())
            replace_durable(filename, text)

        # Hold the second write until the test can observe the first one on disk.
        def pause_update(config, changes):
            entered.set()
            release.wait(5)

        with (
            patch.dict("os.environ", SEPTIC_VIRTUAL_SYSTEM=str(path)),
            patch("targets.simulator.adapter.PAIR_CLOCK", clock),
            patch(
                "targets.simulator.virtual_system.replace_durable", side_effect=observe_save
            ) as save,
            patch(
                "targets.simulator.web_server.simulation_clock_view",
                return_value={"occupied_homes": 4},
            ),
            patch(
                "targets.simulator.web_server.update_control", side_effect=pause_update
            ) as update,
            ThreadPoolExecutor(max_workers=1) as worker,
        ):
            result = worker.submit(self._post, "virtual-system", {**defaults(), "homes": 2})
            try:
                self.assertTrue(entered.wait(2))
                self.assertEqual(locked_at_write, [True])
                self.assertEqual(json.loads(path.read_text())["homes"], 2)
                self.assertTrue(clock.lock.locked())
                update.assert_called_once_with(self.engine.c, {"occupied_homes": 2})
            finally:
                release.set()
            self.assertEqual(result.result(timeout=3), (200, {"saved": True}, ""))
            self.assertFalse(clock.lock.locked())
            save.side_effect = OSError("write failed")
            self.assertEqual(
                self._post("virtual-system", defaults()), (400, {"error": "write failed"}, "")
            )
            self.assertEqual(json.loads(path.read_text())["homes"], 2)
            update.assert_called_once()
            self.assertFalse(clock.lock.locked())

    # Standalone forwarding passes just the phone request to the configured sibling.
    def test_sms_destination_and_delivery(self):
        self.engine.c["simulator_peer_number"] = "peer"
        status = {"sender": "test", "destination": "peer"}
        with patch(
            "targets.simulator.web_server.sibling_view", return_value={"status": "peer"}
        ) as send:
            self.assertEqual(self._post("sms/status", status), (200, {"status": "peer"}, ""))
            send.assert_called_once_with(self.engine, "/api/sms/status", {"sender": "test"})
            self.assertEqual(self._post("sms/status", {**status, "destination": "other"})[0], 400)
        peer = SimpleNamespace(c=self.engine.c, installed=False, submit=Mock())
        self.engine.index = 0
        self.engine.session = SimpleNamespace(active=SimpleNamespace(stations=[self.engine, peer]))
        self.assertEqual(self._post("sms/status", status), (202, {"status": "NOT_DELIVERED"}, ""))
        peer.submit.assert_not_called()
        peer.installed = True
        peer.submit.return_value.result.side_effect = TimeoutError
        received = prepare_incoming_sms("STATUS", peer.c)
        self.assertEqual(
            self._post("sms/status", status),
            (202, {"status": "QUEUED", "sms_receive": received}, ""),
        )
        peer.submit.assert_called_once_with("test", "STATUS")
        peer.submit.return_value.result.assert_called_once_with(timeout=1)
        peer.submit.side_effect = PermissionError("denied")
        self.assertEqual(self._post("sms/status", status), (403, {"error": "denied"}, ""))

    # Phone text has a UTF-8 byte limit separate from the JSON request limit.
    def test_sms_text_byte_limit(self):
        message = {"sender": "test", "message": "é" * 32768}
        with patch.object(self.incoming, "submit") as submit:
            submit.return_value.result.return_value = "reply"
            self.assertEqual(self._post("sms/message", message)[1]["status"], "TEST_ONLY")
            message["message"] += "a"
            self.assertEqual(self._post("sms/message", message)[0], 400)
            submit.assert_called_once()

    # Browser launch uses only a fixed local URL and the OS default, never a caller-supplied command.
    def test_external_browser_launch(self):

        with (
            patch("shutil.which", return_value="/mock/powershell.exe"),
            patch(
                "subprocess.check_output",
                return_value="\\wsl.localhost\\Ubuntu\\open-browser.ps1\n",
            ),
            patch("subprocess.run") as run,
        ):
            run.return_value.returncode = 0
            status, body, _ = self._post("open-browser", {})
            self.assertEqual(status, 200)
            self.assertTrue(body["opened"])
            call = next(c for c in run.call_args_list if "-File" in c.args[0])
            self.assertTrue(any("open-browser.ps1" in arg for arg in call.args[0]))
            self.assertIn("localhost", call.args[0][-1])
            self.assertEqual(call.kwargs["timeout"], 15)

    # Shared stop returns success only for an owned pair, with the same browser-write protections.
    def test_shared_stop_and_origin_validation(self):

        calls = []
        stopped = threading.Event()

        def stop():
            # Signal actual completion after the response has been sent.
            calls.append(True)
            stopped.set()

        # Keep the stop callback distinct from the ordinary simulation endpoint.
        def request(payload, origin=None):
            return self._post("simulator-stop", payload, origin=origin)[:2]

        with patch("targets.simulator.adapter.PAIR_CLOCK", SimpleNamespace(stop_simulator=stop)):
            self.assertEqual(request({}, "https://example.test")[0], 403)
            self.assertEqual(request({"unexpected": True})[0], 400)
            self.assertFalse(calls)
            self.assertEqual(request({}), (200, {"stopped": True}))
            self.assertTrue(stopped.wait(2), "Shutdown callback did not finish")
            self.assertEqual(calls, [True])
        with patch("targets.simulator.adapter.PAIR_CLOCK", None):
            self.assertEqual(request({})[0], 400)

    # A successful write must be visible to the next HTTP reader.
    def test_panel_snapshot_after_edit(self):
        code, body = self.request()
        self.assertEqual(code, 200)
        self.assertTrue(body["enabled"])
        self.assertEqual(body["record"], scenario_record("normal"))
        self.assertEqual(self.request({"inputs": {"pump1_running": True}})[0], 200)
        self.assertTrue(self.request()[1]["record"]["inputs"]["pump1_running"])

    # Check invalid edits are atomic.
    def test_invalid_edits_are_atomic(self):
        for payload in (
            {"inputs": {"high_water": True, "bad": True}},
            {"inputs": {"high_water": "off"}},
            {"inputs": {"stop_float": None}},
            {"inputs": {"s1_request": None}},
            {"scenario": "bad"},
            {"scenario": None},
            {"inputs": None},
            {"inputs": {}},
            {"scenario": "normal", "inputs": {"high_water": True}},
        ):
            code, _ = self.request(payload)
            self.assertEqual(code, 400, payload)
            self.assertEqual(json.loads(self.path.read_text()), scenario_record("normal"))

    # Check cross origin write rejected.
    def test_cross_origin_write_rejected(self):
        code, _ = self.request({"inputs": {"high_water": True}}, "https://example.com")
        self.assertEqual(code, 403)
        self.assertFalse(json.loads(self.path.read_text())["inputs"]["high_water"])

    # Check phone uses bounded monitor message ring.
    def test_phone_uses_bounded_monitor_message_ring(self):
        from collections import deque

        self.engine.subscriptions.command("+12065550102", "SUBSCRIBE TestMember")
        self.engine.outbox = deque(maxlen=3)
        self.engine.sms(1000, "ALARM: high_water")
        self.engine.sms(1001, "REMINDER: high_water")
        self.engine.send_pending_sms()
        inbox = json.loads(self._get("/api/phone")[2])
        self.assertEqual(inbox["sms_mode"], "TEST_ONLY")
        self.assertEqual(inbox["session_id"], self.engine.s["session_started"])
        self.assertEqual(inbox["sms_receive"]["profile"], "advantech_6_words")
        self.assertEqual(len(inbox["messages"]), 3)
        self.assertEqual(inbox["capacity"], 3)
        self.assertEqual(inbox["discarded"], 1)
        self.assertEqual(inbox["recipients"], ["TEST_RECIPIENT", "+12065550102"])
        self.assertIn("+12065550102", inbox["subscribers"])
        self.assertTrue(all(m["status"] == "TEST_ONLY" for m in inbox["messages"]))
        for name in ("events", "outbox"):
            status, _, body = self._get("/api/" + name)
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body), self.engine.recent(name))

    # Check idle restores physical redundant float without exposing it.
    def test_idle_restores_physical_redundant_float_without_exposing_it(self):
        from targets.simulator.adapter import monitored_simulation_record

        self.request({"scenario": "low"})
        self.assertFalse(json.loads(self.path.read_text())["inputs"]["auto_supply"])
        code, physical = self.request({"scenario": "normal"})
        self.assertEqual(code, 200)
        self.assertTrue(physical["inputs"]["auto_supply"])
        self.assertTrue(
            all(
                not value
                for key, value in physical["inputs"].items()
                if key not in ("control_power_ok", "auto_supply")
            )
        )
        monitored = monitored_simulation_record(physical)
        self.assertNotIn("redundant_off_float", monitored["inputs"])
        self.assertTrue(physical["inputs"]["auto_supply"])
        self.engine.step(monitored)
        self.engine.step(monitored)
        self.assertNotIn("redundant_off_float", self.engine.s["inputs"])
        self.assertNotIn("redundant_off_low_level", self.engine.s["alarms"])
        self.assertNotIn("Redundant", self.engine.status_path.read_text())

    # Transport-direction faults cannot disable or replace the physical input simulation.
    def test_physical_inputs_remain_editable_during_interstation_faults(self):
        from targets.simulator.exchange_view import direction_state

        for state in ("blocked", "corrupted", "working"):
            code, _ = self.request({"direction": self.engine.c["station_number"], "state": state})
            self.assertEqual(code, 200)
            high = state == "blocked"
            code, record = self.request({"inputs": {"high_water": high, "pump1_running": high}})
            self.assertEqual(code, 200)
            self.assertIs(record["inputs"]["high_water"], high)
            self.assertIs(record["inputs"]["pump1_running"], high)
            self.assertEqual(direction_state(self.engine.c), state)


class PhoneDeliveryTests(SimulatorHTTP):
    # Only end-to-end SMS requests consume a live receiver thread.
    def setUp(self):
        super().setUp()
        stop = threading.Event()
        receiver = self.workers.submit(self.incoming.run, stop)
        self.addCleanup(receiver.result, timeout=3)
        self.addCleanup(stop.set)

    # Long user input reaches the boundary without an artificial 160-character composer cap.
    def test_long_phone_input_obeys_documented_hook(self):
        text = "HELP " + ("extra " * 2000)
        code, body, _ = self._post("sms/message", {"sender": "2065550111", "message": text})
        self.assertEqual(code, 200)
        self.assertTrue(body["sms_receive"]["truncated"])
        self.assertEqual(body["sms_receive"]["message"], "HELP EXTRA EXTRA EXTRA EXTRA EXTRA")
        self.assertNotIn("+12065550111", self.engine.subscriptions.load())

    # Check invalid hook profile does not reach command queue.
    def test_invalid_hook_profile_does_not_reach_command_queue(self):
        code, _, _ = self._post(
            "sms/message",
            {
                "sender": "2065550111",
                "message": "SUBSCRIBE Invalid",
                "receive_profile": "invented",
            },
        )
        self.assertEqual(code, 400)
        self.assertNotIn("+12065550111", self.engine.subscriptions.load())

    # Confirm the baseline before the phone asks. No further poll is necessary.
    def test_status_reply_api_uses_latest_confirmed_reading(self):
        self.engine.step(scenario_record("normal"))
        self.engine.step(scenario_record("normal"))
        code, reply, _ = self._post("sms/status", {"sender": "TEST_RECIPIENT"})
        self.assertEqual(code, 200)
        self.assertEqual(reply["status"], "TEST_ONLY")
        self.assertEqual(reply["message"], "")
        self.assertFalse(self.engine.homeowner.pending)
        self.assertIn(REASSURANCE, self.engine.outbox[-1]["message"])
        self.assertEqual(self.engine.outbox[-1]["recipient"], "TEST_RECIPIENT")
        self.assertEqual(self._post("sms/status", {"sender": "UNAUTHORIZED"})[0], 400)

    # Validate routing, rejection and the test-only queue once through the phone endpoint.
    def test_phone_command_delivery(self):
        message = {"sender": "TEST_RECIPIENT", "message": "  help  "}
        code, body, _ = self._post("sms/message", message)
        self.assertEqual((code, body["status"]), (200, "TEST_ONLY"))
        self.assertIn("STATUS", body["message"])
        self.assertEqual(self.engine.outbox[-1]["recipient"], message["sender"])
        before = len(self.engine.outbox)
        message["sender"] = "UNAUTHORIZED"
        self.assertEqual(self._post("sms/message", message)[0], 400)
        self.assertEqual(len(self.engine.outbox), before)


class HookTests(unittest.TestCase):
    # Apply only documented receiving behavior, independently of long phone input.
    def test_documented_hook_transform(self):
        six = prepare_incoming_sms(" subscribe= a b c d e f g h i j k l ", {})
        self.assertEqual(six["message"], "SUBSCRIBE A B C D E")
        self.assertTrue(six["truncated"])
        self.assertFalse(prepare_incoming_sms("SUBSCRIBE a b c d e", {})["truncated"])
        self.assertEqual(prepare_incoming_sms(" == ", {})["message"], "")


class InputTransactionTests(unittest.TestCase):
    # Exercise the common CLI and web file transaction without a server or monitor.
    def setUp(self):
        self.path = private_root(self) / "inputs.json"
        self.path.write_text(json.dumps(scenario_record("normal")))

    # Successive edits preserve unrelated panel signals.
    def test_independent_float_and_pump_edits(self):
        state = simulation_action(self.path, updates={"pump1_running": True, "s1_request": False})
        self.assertIs(state["inputs"]["s1_request"], False)
        for high in (True, False):
            state = simulation_action(self.path, updates={"high_water": high})
            self.assertIs(state["inputs"]["high_water"], high)
            self.assertTrue(state["inputs"]["pump1_running"])
            self.assertTrue(state["inputs"]["auto_supply"])

    # Check fault requires reset before individual edits.
    def test_fault_requires_reset_before_individual_edits(self):
        simulation_action(self.path, scenario="fault")
        with self.assertRaisesRegex(ValueError, "Reset to a preset"):
            simulation_action(self.path, updates={"high_water": True})
        body = simulation_action(self.path, scenario="normal")
        self.assertTrue(body["ok"])


if __name__ == "__main__":
    unittest.main()
