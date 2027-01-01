"""Exercise provisioning on disposable flash without bringing up any real access point."""

import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch

from fixture.setup import boot, button, portal
from fixture.targets.pico import runtime
from fixture.targets.pico.storage import read, replace, segments
from tools import build_appliance, build_pico, install_pico


class SetupTests(unittest.TestCase):
    def setUp(self) -> None:
        """Give each test an independent configured Lakeside board."""
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(tmp.name)
        replace("role.json", "lakeside")
        replace("wifi.json", {"ssid": "original", "password": "old test key"})
        replace("last.json", {"rows": [1]})
        Path("events-000000001").write_bytes(b"previous run")
        self.form = portal.Portal("lakeside", ["<test>"], False)

    def test_switch(self) -> None:
        """A stale form or missing consent must never erase a run or reverse a switch."""
        fields = {b"token": self.form.token, b"action": "switch"}
        self.form.page(fields)
        self.assertEqual(boot.current(), "lakeside")
        self.assertTrue(segments())
        fields[b"confirm"] = "yes"
        self.form.page(fields)
        self.form.page(fields)
        self.assertEqual(boot.current(), "sandfilter")
        self.assertFalse(segments())
        self.assertIsNone(read("last.json"))
        self.assertEqual(read("wifi.json")["ssid"], "original")

    def test_interrupted_reset(self) -> None:
        """A power cut during cleanup must not mix the two histories."""
        Path("events-000000002").touch()
        Path("last.json.new").touch()
        with (
            patch.object(boot, "_remove", side_effect=OSError("power lost")),
            self.assertRaises(OSError),
        ):
            boot.switch("sandfilter")
        self.assertEqual(read("role.json"), "lakeside")
        self.assertEqual(boot.current(), "sandfilter")
        self.assertEqual(set(os.listdir()), {"role.json", "wifi.json"})
        replace("switch.json", "other")
        with self.assertRaises(ValueError):
            boot.current()

    def test_forget(self) -> None:
        """Delete pending and committed network secrets independently of history."""
        for path in ("wifi.new", "wifi.json.new", "zone.json", "zone.json.new"):
            Path(path).touch()
        self.form.page({b"token": self.form.token, b"action": "forget", b"confirm": "yes"})
        self.assertEqual(set(os.listdir()), {"role.json", "last.json", *segments()})
        self.assertTrue(segments())

    def test_credentials(self) -> None:
        """Cover encoded names, hidden networks, wrong passwords and DHCP failure."""
        data = (
            b"action=join&network=&manual=Lab+%26+More&access=hidden%2Bkey&token="
            + self.form.token.encode()
        )
        html = self.form.page(portal._fields(data))
        self.assertNotIn("hidden+key", html)
        self.assertEqual(self.form.pending, dict(ssid="Lab & More", password="hidden+key"))
        self.assertIn("Checking Wi-Fi", html)

    def verify_network(self, sta: Mock) -> list:
        """Supply a disposable clock and observe the same status pages as the phone."""
        network = SimpleNamespace(STAT_WRONG_PASSWORD=-3, STAT_NO_AP_FOUND=-2)
        now = 0
        pages = []

        def service():
            """Read progress once per simulated second."""
            nonlocal now
            now += 100
            if now % 1000 == 0:
                pages.append(self.form.page())

        with (
            patch.dict(sys.modules, network=network),
            patch.object(portal.time, "ticks_ms", new=lambda: now, create=True),
            patch.object(portal.time, "ticks_diff", new=lambda a, b: a - b, create=True),
        ):
            portal._join(sta, self.form, service)
        return pages

    def test_join_errors(self) -> None:
        """Never replace settings on failed authentication, DHCP or flash commit."""
        sta = Mock()
        sta.isconnected.return_value = False
        for status, message in (
            (-3, "authentication failed"),
            (-2, "not found"),
            (1, "Could not connect"),
            (2, "did not assign"),
        ):
            sta.status.return_value = status
            self.form.pending = dict(ssid="new", password="hidden+key")
            self.verify_network(sta)
            self.assertIn(message, self.form.page())
            self.assertIsNone(self.form.pending)
            self.assertNotIn("hidden+key", self.form.page())
        sta.isconnected.return_value = True
        sta.ifconfig.return_value = ("192.0.2.8",)
        self.form.pending = dict(ssid="new", password="hidden+key")
        with patch.object(portal, "replace", side_effect=OSError()):
            self.verify_network(sta)
        self.assertIn("free storage", self.form.page())
        self.assertEqual(read("wifi.json")["ssid"], "original")

    def test_bench_wifi(self) -> None:
        """The loose board can only verify Wi-Fi, even with a forged station form."""
        self.form = portal.Portal(None, ["Lab"], False)
        html = self.form.page()
        self.assertIn("Bench Test Wi-Fi setup", html)
        self.assertIn("Connect and restart", html)
        for hidden in ("Lakeside", "Sand Filter", "Forget Wi-Fi", "Restart with saved Wi-Fi"):
            self.assertNotIn(hidden, html)
        for action in ("switch", "forget", "exit"):
            self.form.page({b"token": self.form.token, b"action": action, b"confirm": "yes"})
            self.assertIsNone(self.form.pending)
        self.assertEqual(boot.current(), "lakeside")
        self.assertEqual(read("wifi.json")["ssid"], "original")
        self.assertTrue(segments())
        Path("role.json").unlink()
        boot.forget()
        self.form.page(
            {
                b"token": self.form.token,
                b"action": "join",
                b"network": "Lab",
                b"access": "test only",
            }
        )
        sta = Mock()
        sta.isconnected.return_value = True
        sta.ifconfig.return_value = ("192.0.2.8",)
        self.verify_network(sta)
        self.assertIn(
            '<a href="http://fixture-build.local/">fixture-build.local</a>', self.form.page()
        )
        self.assertEqual(read("wifi.json")["ssid"], "Lab")
        self.assertFalse(Path("role.json").exists())

    def test_station_setup_language(self) -> None:
        """Check both parts of the unplug instruction without exposing board identifiers."""
        for station in boot.ROLES:
            html = portal.Portal(station, ["Lab"], True).page()
            self.assertIn("rear power adapter and the input module unplugged", html)
            self.assertIn("Standby signals", html)
            self.assertNotRegex(html, r"\b(?:DAS|K\.9|J1|Pico)\b")

    def test_restart_address(self) -> None:
        """Show the same short bookmark after setup for operation and service."""
        for name in ("liftstation", "sandfilter"):
            role = "lakeside" if name == "liftstation" else name
            address = f"fixture-{name}.local"
            for mode in (role, "service-" + role):
                form = portal.Portal(mode, [], True)
                form.pending = {}
                html = form.page()
                self.assertIn(f'<a href="http://{address}/">{address}</a>', html)
                self.assertIn("type <b>http://</b> before the address", html)

    def test_service_wifi(self) -> None:
        """The service portal cannot reassign, forget or resume a station."""
        self.form = portal.Portal("service-lakeside", ["Lab"], True)
        html = self.form.page()
        self.assertIn("Testing paused", html)
        self.assertIn("rear power adapter", html)
        self.assertNotRegex(html, r"\b(?:DAS|K\.9|J1|Pico)\b")
        self.assertNotIn("Switch to", html)
        for action in ("switch", "forget", "exit"):
            self.form.page({b"token": self.form.token, b"action": action, b"confirm": "yes"})
            self.assertIsNone(self.form.pending)
        self.assertEqual(read("wifi.json")["ssid"], "original")
        self.assertTrue(segments())

    def test_retry_authentication(self) -> None:
        """A single failed handshake should not send the user back to the form."""
        sta = Mock()
        sta.status.side_effect = [-3, 3]
        sta.isconnected.side_effect = [False, True]
        sta.ifconfig.return_value = ("192.0.2.8",)
        self.form.pending = dict(ssid="replacement", password="test only")
        pages = self.verify_network(sta)
        self.assertIn("Retrying", "".join(pages))
        self.assertEqual(sta.connect.call_args_list, [call("replacement", "test only")] * 2)
        self.assertIn("Wi-Fi verified", self.form.page())

    def test_retry_after_setup(self) -> None:
        """The phone sees progress during retry and the assigned address on success."""
        sta = Mock()
        sta.isconnected.side_effect = [False] * 200 + [True]
        sta.status.return_value = 2
        sta.ifconfig.return_value = ("192.0.2.8",)
        config = dict(ssid="replacement", password="test only")
        self.form.pending = config
        pages = self.verify_network(sta)
        self.assertIn("Waiting for an address", "".join(pages))
        self.assertIn("Retrying", "".join(pages))
        self.assertNotIn("test only", "".join(pages))
        self.assertIn("Wi-Fi verified", self.form.page())
        self.assertIn("192.0.2.8", self.form.page())
        self.assertEqual(sta.active.call_args_list, [call(True), call(False)] * 2)
        self.assertEqual(sta.connect.call_count, 2)
        self.assertEqual(read("wifi.json"), config)

    def test_saved_network(self) -> None:
        """An unchanged network needs no password entry or disclosure."""
        html = self.form.page()
        self.assertNotIn('type="password"', html)
        self.assertNotIn("-webkit-text-security", html)
        self.assertIn('<textarea id="entry"', html)
        self.assertIn(
            "line break",
            self.form.page(
                {
                    b"action": "join",
                    b"token": self.form.token,
                    b"network": "lab",
                    b"access": "line\nbreak",
                }
            ),
        )
        self.assertIsNone(self.form.pending)
        self.assertIn('name="access" autocomplete="off"', html)
        self.assertNotIn("old test key", html)
        self.assertIn("Restart with saved Wi-Fi", html)
        self.form.page({b"token": self.form.token, b"action": "exit"})
        self.assertEqual(self.form.pending, {})
        boot.forget()
        blank = portal.Portal("lakeside", [], False)
        self.assertNotIn("Restart with saved Wi-Fi", blank.page())
        fields = {b"token": blank.token, b"action": "join", b"manual": "A", b"network": "B"}
        self.assertIn("Use only one field", blank.page(fields))
        self.assertIsNone(blank.pending)

    def test_dns_and_admission(self) -> None:
        """Respond to captive probes without opening the station or accepting foreign forms."""
        query = bytes.fromhex("123401000001000000000000") + b"\x03www\x04test\0\0\1\0\1"
        reply = portal.dns_answer(query)
        self.assertEqual(reply[:2], query[:2])
        self.assertEqual(reply[-4:], bytes([192, 168, 4, 1]))
        self.assertFalse(portal.dns_answer(reply))
        self.assertFalse(portal.dns_answer(query[:-2]))
        self.assertFalse(portal.dns_answer(query[:12] + b"\xc0\x0c\0\1\0\1"))
        self.assertIn("&lt;test&gt;", self.form.page())
        hosts = (portal.IP,)
        status, path, _ = portal._headers(
            b"GET /hotspot-detect.html HTTP/1.1\r\nHost: captive.apple.com", hosts
        )
        self.assertEqual((status, path), (200, "/probe"))
        self.assertIn(portal.IP.encode(), next(portal._response(self.form, path, b"")[2]))
        bad = b"POST /apply HTTP/1.1\r\nHost: 192.168.4.1\r\nOrigin: http://other"
        self.assertEqual(portal._headers(bad, hosts)[0], 403)

    def test_offline_button(self) -> None:
        """A configured offline board can request setup once through normal cleanup."""
        machine = Mock()
        board = runtime.Board.__new__(runtime.Board)
        board.heartbeat = Mock()
        board._reconnect = Mock()
        board.wlan = Mock()
        board.wlan.isconnected.return_value = False
        app = Mock()
        app.setup_at = None
        app.tank.mode = "standby"
        app.plan.state = "idle"
        app.run.pending = None
        pin = machine.Pin.return_value

        def offline(name, k9, setup_button):
            """Advance a disconnected board across the hold threshold."""
            board.setup_button = setup_button
            for now, level in ((0, 1), (50, 0), (15049, 0), (15050, 0)):
                clock.return_value = now
                pin.value.return_value = level
                board.service(app, False)

        self.assertFalse(boot._requested())
        with (
            patch.dict(sys.modules, machine=machine),
            patch.object(sys, "platform", "rp2"),
            patch.object(runtime, "main", side_effect=offline),
            patch.object(button.time, "ticks_ms", create=True) as clock,
            patch.object(button.time, "ticks_diff", new=lambda a, b: a - b, create=True),
        ):
            boot.boot()
        machine.Pin.assert_called_once_with(21, machine.Pin.IN, machine.Pin.PULL_UP)
        self.assertEqual(board._reconnect.call_count, 3)
        machine.reset.assert_called_once()
        self.assertTrue(boot._requested())
        self.assertFalse(boot._requested())
        self.assertTrue(segments())
        boot.forget()
        self.assertTrue(boot._requested())

    def test_blocked_hold(self) -> None:
        """Stuck switches and presses spanning a run must be released before retry."""
        machine, app = Mock(), Mock()
        key = button.SetupButton(machine)
        app.tank.mode = "standby"
        app.run.pending = None
        with (
            patch.object(button.time, "ticks_ms", create=True) as clock,
            patch.object(button.time, "ticks_diff", new=lambda a, b: a - b, create=True),
        ):
            for now, level in ((0, 0), (16000, 0), (17000, 1), (18000, 0), (19000, 0), (40000, 0)):
                clock.return_value = now
                key.pin.value.return_value = level
                app.plan.state = "running" if now == 19000 else "idle"
                self.assertFalse(key.requested(app))

    def test_idle_window(self) -> None:
        """Routine page reads cannot hold the open network up beyond five minutes."""
        with (
            patch.object(portal.socket, "socket") as socket,
            patch.object(portal, "SetupServer") as server,
            patch.object(portal.time, "ticks_ms", side_effect=[0, 0, 299999, 300000], create=True),
            patch.object(portal.time, "ticks_diff", new=lambda a, b: a - b, create=True),
            patch.object(portal.time, "sleep_ms", create=True),
        ):
            socket.return_value.recvfrom.side_effect = OSError()
            server.return_value.service.side_effect = lambda form: form.page()
            portal._serve(self.form, Mock())
        self.assertEqual(server.return_value.service.call_count, 2)
        server.return_value.close.assert_called_once()
        socket.return_value.close.assert_called_once()

    def test_timeout(self) -> None:
        """Without credentials the open network stays down until another press."""
        boot.forget()
        machine = Mock()
        with (
            patch.object(button.SetupButton, "requested", side_effect=[False, True]),
            patch.object(portal.time, "sleep_ms", create=True) as sleep,
        ):
            portal._timeout(machine)
        sleep.assert_called_once_with(50)
        machine.reset.assert_called_once()

    def test_setup_radio(self) -> None:
        """Only installed stations use a device suffix. Bench Test always has one name."""
        radio, machine, sta, ap = Mock(), Mock(), Mock(), Mock()
        machine.unique_id.return_value = bytes([39, 58])
        sta.scan.return_value = []
        ap.ifconfig.return_value = (portal.IP,)
        radio.WLAN.side_effect = [sta, ap] * 3
        with (
            patch.dict(sys.modules, network=radio, machine=machine),
            patch.object(portal, "_serve"),
        ):
            portal.run(None, False)
            for name in boot.ROLES:
                portal.run(name, True)
        self.assertEqual(
            ap.config.call_args_list,
            [call(ssid="fixture-build", security=radio.WLAN.SEC_OPEN)]
            + [call(ssid="Fixture-0042", security=radio.WLAN.SEC_OPEN)] * 2,
        )
        self.assertEqual(ap.active.call_args_list, [call(True), call(False)] * 3)
        self.assertEqual(machine.reset.call_count, 3)

    def test_fixture_image(self) -> None:
        """Require both stations, even when the revision matches the incomplete file set."""
        files = build_appliance.bundle({"UTC"})
        package = Path("test.zip")
        build_pico.save(files, package)
        install_pico.unpack(package, Path("dst"), False)
        for missing in ("lakeside.json", "sandfilter.json", "sand-days.bin", "web/sand.html"):
            incomplete = files.copy()
            del incomplete[missing]
            incomplete["revision.txt"] = build_appliance.revision(incomplete)
            build_pico.save(incomplete, package)
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                install_pico.unpack(package, Path("dst"), False)
        self.assertNotIn("setup.json", files)
        self.assertNotIn("wifi.json", files)
        self.assertEqual(
            files["sand-days.bin"], build_appliance.day_index(files["sand-households.bin"])
        )

    def test_k9_setup(self) -> None:
        """Clear K.9 pins before any setup activity and never start the station on timeout."""
        machine = Mock()
        with (
            patch.dict(sys.modules, machine=machine),
            patch.object(sys, "platform", "rp2"),
            patch.object(os, "uname", return_value=SimpleNamespace(machine="Pico 2 W")),
            patch.object(boot, "_requested", return_value=True),
            patch.object(portal, "run") as run,
        ):
            boot.boot(k9=True)
        run.assert_called_once_with("lakeside", True)
        self.assertEqual(
            machine.Pin.call_args_list, [call(n, machine.Pin.OUT, value=0) for n in range(12)]
        )

    def test_no_key(self) -> None:
        """Installation needs no label password and activates startup last."""
        files = build_appliance.bundle({"UTC"})
        package = Path("test.zip")
        build_pico.save(files, package)
        with (
            patch.object(install_pico.subprocess, "run") as run,
            patch.object(install_pico, "getpass", side_effect=AssertionError),
            patch.object(install_pico.time, "sleep"),
        ):
            install_pico.install("test", False, package)
        args = run.call_args.args[0]
        self.assertNotIn(":setup.new", args)
        self.assertFalse(Path(run.call_args.kwargs["cwd"]).exists())
        self.assertEqual(args[-8:-3], ["cp", "main.py", ":main.new", "+", "exec"])

    def test_install_role(self) -> None:
        """Select either first station explicitly. An update cannot switch a used fixture."""
        for station in boot.ROLES:
            Path("role.json").unlink()
            with self.assertRaisesRegex(ValueError, "Choose --station"):
                exec(install_pico._initialize_role(None)[1], {})
            exec(install_pico._initialize_role(station)[1], {})
            exec(install_pico._initialize_role(None)[1], {})
            other = "lakeside" if station == "sandfilter" else "sandfilter"
            with self.assertRaisesRegex(ValueError, "Use fixture setup"):
                exec(install_pico._initialize_role(other)[1], {})
            self.assertEqual(boot.current(), station)
            self.assertEqual(read("wifi.json")["ssid"], "original")
