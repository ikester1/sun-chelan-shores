"""Exercise the packaged Pico entry point against independent K.9 command expectations."""

import json
import os
from pathlib import Path
import re
import runpy
import sys
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

# Load these before setUp patches sys.modules so main.py and the tests share each module.
from fixture.setup import boot, portal
from fixture.targets.pico import bench, runtime
from tests.test_planner import row
from tests.test_targets import Clock, Pin
from tools import build_appliance, build_pico, check_history, install_pico, windows_pico


class K9Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """Build each station from its reviewed drawings, without a device or network."""
        cls.enabled = build_appliance.bundle({"UTC"}, k9=True)
        cls.trial = build_appliance.bundle({"UTC"})

    def setUp(self):
        """Replace board peripherals and keep all storage private to one boot test."""
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(temp.name)
        self.clock = Clock()
        self.pins = []
        self.writes = []
        self.machine = Mock()
        self.machine.reset_cause.return_value = 1
        self.machine.unique_id.return_value = bytes([39, 58])
        self.led = Mock()
        self.machine.Pin = self.pin_type()
        self.network = Mock()
        self.network.WLAN.return_value.isconnected.return_value = False
        for ctx in (
            patch.dict(sys.modules, machine=self.machine, network=self.network),
            patch.object(sys, "platform", "rp2"),
            patch.object(os, "uname", return_value=SimpleNamespace(machine="Pico 2 W")),
            patch.multiple(
                time,
                create=True,
                ticks_ms=self.clock.ticks_ms,
                ticks_diff=self.clock.ticks_diff,
                ticks_add=self.clock.ticks_add,
            ),
        ):
            ctx.start()
            self.addCleanup(ctx.stop)

    def pin_type(self):
        """Observe real channel numbers, initial levels and each write separately."""
        pins, writes, led = self.pins, self.writes, self.led

        class Probe(Pin):
            IN = 0
            PULL_UP = 2

            def __new__(cls, number, mode, pull=None, *, value=None):
                """Keep the onboard indicator separate from fixture command pins."""
                if number == 21 and mode == cls.IN and pull == cls.PULL_UP:
                    return Mock(value=Mock(return_value=1))
                if number == "LED":
                    led.value(value)
                    return led
                return super().__new__(cls)

            def __init__(self, number, mode, *, value):
                """Capture the initial level before any command."""
                super().__init__(number, mode, value=value)
                pins.append(self)
                writes.append((number, value))

            def value(self, value):
                """Record transitions even when no other channel changes."""
                writes.append((self.number, value))
                super().value(value)

        return Probe

    def word(self):
        """Sample the twelve simulated lines independently of the command latch."""
        return sum(p.state << p.number for p in self.pins)

    def stage(self, files):
        """Populate a private board filesystem with the selected image."""
        for name, content in files.items():
            path = Path(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)

    def boot(self, files, role="lakeside"):
        """Run the boot file from the appliance image using the test peripherals."""
        self.stage(files)
        Path("role.json").write_text(json.dumps(role))
        Path("wifi.json").write_text('{"ssid":"test","password":"unavailable"}')
        runpy.run_path("main.py")

    def test_experiment_led(self) -> None:
        """Check each flash edge across clock wrap, including a pause and a mid-flash stop."""
        board = runtime.Board()
        app = Mock()
        app.run.deadline = 900
        app.plan.state = "running"
        app.tank.faults = {}
        app.tank.inflow_until = 100
        for faults in ({}, {"power": "off"}):
            app.tank.faults = faults
            for phase in (0, 74, 75, 174, 175, 249, 250, 999, 1000):
                self.clock.now = (phase - 100) % 65536
                board.heartbeat(app)
                lit = phase < 75 or (bool(faults) and 175 <= phase < 250)
                self.led.value.assert_called_with(lit)
        self.clock.now = 75
        board.heartbeat(app)
        self.led.value.assert_called_with(True)
        app.plan.state = "cancelled"
        board.heartbeat(app)
        self.led.value.assert_called_with(False)
        self.assertEqual(self.pins, [])

    def test_disconnected_and_wrong_host(self):
        """A default Pico or a K.9 image on the workstation must never open a pin."""
        with patch.object(runtime, "serve") as serve:
            self.boot(self.trial)
            app = serve.call_args.args[0]
            self.assertEqual(app.snapshot()["health"]["outputs"], "disconnected")
            self.assertEqual(app.snapshot()["setup_ssid"], "Fixture-0042")
            self.assertEqual(
                app.control(dict(op="k9", revision=app.snapshot()["revision"]))[0], 400
            )
        with patch.object(sys, "platform", "linux"), self.assertRaises(ValueError):
            self.boot(self.enabled)
        with (
            patch.object(os, "uname", return_value=SimpleNamespace(machine="Pico W")),
            self.assertRaises(ValueError),
        ):
            self.boot(self.enabled)
        self.assertEqual(self.pins, [])

    def test_lakeside_without_wifi(self):
        """Run L01 and interrupt the first motor without reopening the twelve lines."""

        def offline(app, platform, trial):
            """Use the real network retry loop and stop after the repaired pump starts."""
            self.assertFalse(trial)
            self.assertEqual(self.writes[:12], [(n, 0) for n in range(12)])
            self.assertEqual(self.word(), 0x140)
            request = dict(
                op="begin",
                rows=[row("pump1", "no_start", "after", 361, 15)],
                flow="exercise",
                revision=app.snapshot()["revision"],
            )
            self.assertEqual(app.control(request)[0], 200)
            with patch.object(time, "sleep_ms", side_effect=wait, create=True):
                serve(app, platform, trial)

        def wait(ms):
            """Check the independently calculated pump transitions in elapsed time."""
            now = len(observed)
            if now in (0, 315, 361, 376):
                self.assertEqual(self.word(), {0: 0x140, 315: 0x15C, 361: 0x14C, 376: 0x15C}[now])
            observed.append(self.word())
            if now == 376:
                raise KeyboardInterrupt
            self.clock.wait(1000)

        observed = []
        serve = runtime.serve
        with patch.object(runtime, "serve", side_effect=offline):
            self.boot(self.enabled)
        self.assertEqual(len(observed), 377)
        self.assertEqual(self.machine.WDT.return_value.feed.call_count, 376)
        self.assertTrue(all(n < 9 for n, value in self.writes if value))
        self.assertNotIn((6, 0), self.writes[24:-12])
        self.assertEqual(self.word(), 0)

    def test_sand_filter_delay(self):
        """Check S04 through the K.9 image and a streamed history download."""

        def run(app, platform, trial):
            """Follow the primary and delayed requests through the real appliance loop."""
            self.assertEqual(self.word(), 0x106)
            rows = [row(part, "wet", duration=4000) for part in ("ro", "stop", "lead", "lag")]
            request = dict(
                op="begin", rows=rows, flow="normal", revision=app.snapshot()["revision"]
            )
            self.assertEqual(app.control(request)[0], 200)
            for second, word in ((1, 0x37E), (541, 0x13E), (2161, 0x57E), (2401, 0x13E)):
                while app.tank.second < second:
                    self.clock.wait(1000)
                    app.service()
                self.assertEqual(self.word(), word)
            capture = json.loads(b"".join(app.export()))
            self.assertEqual(capture["state"]["health"]["outputs"], "K.9")
            self.assertEqual(capture["records"][0][-1], "K.9")
            self.assertIn(["word", 2161, 0x57E], capture["records"])

        with patch.object(runtime, "serve", side_effect=run):
            self.boot(self.enabled, "sandfilter")
        self.assertNotIn((11, 1), self.writes)
        self.assertEqual(self.word(), 0)

    def test_invalid_image(self):
        """A wrong station, short schedule or replay cannot emit even a standby command."""
        for bad in (
            {"station": "sandfilter"},
            {"schedule_bytes": 0},
            {"events": [[1, "mode", "heavy"]]},
            {"plan": []},
        ):
            config = json.loads(self.enabled["lakeside.json"])
            files = dict(self.enabled)
            files["lakeside.json"] = json.dumps(dict(config, **bad)).encode()
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.boot(files)
        self.assertFalse(any(value for _, value in self.writes))

    def test_missing_history(self):
        """A valid-looking download must still account for the outage and its recovery."""
        plan = dict(
            format="lakeside-plan-v2", flow="normal", rows=[row("power", "off", "after", 2, 2)]
        )
        outputs = runtime.k9_outputs("lakeside")
        self.stage(self.enabled)
        app = runtime.Appliance(False, "test reset", outputs=outputs)
        self.addCleanup(app.close)
        app.synchronize(check_history.START, "UTC")
        request = dict(plan, op="begin", revision=app.snapshot()["revision"])
        self.assertEqual(app.control(request)[0], 200)
        for _ in range(4):
            self.clock.wait(1000)
            app.service()
        data = b"".join(app.export())
        expected = [[0, 0x140], [2, 0], [4, 0x140]]
        args = expected, plan, "lakeside", app.revision_id
        with patch.object(check_history, "SPAN", 4):
            check_history.check_export(data, *args)
            for kind in ("word", "control", "plan", "clock", "Failure", "Experiment"):
                capture = json.loads(data)
                records = capture["records"]
                records.remove(next(r for r in records if kind in r))
                with self.subTest(kind=kind), self.assertRaises(ValueError):
                    check_history.check_export(json.dumps(capture).encode(), *args)

    def test_partial_startup_write(self):
        """Even an error after driving GP6 must clear it before startup fails."""
        original = self.machine.Pin.value

        def fail(pin, value):
            """Interrupt the second high command once."""
            if value and pin.number == 8:
                raise OSError("pin failed")
            original(pin, value)

        with (
            patch.object(self.machine.Pin, "value", fail),
            self.assertRaisesRegex(OSError, "pin failed"),
        ):
            self.boot(self.enabled)
        self.assertIn((6, 1), self.writes)
        self.assertEqual(self.writes[-12:], [(n, 0) for n in range(12)])
        self.assertEqual(self.word(), 0)

    def test_failed_clear(self):
        """A failed pin must not prevent clearing any of the remaining channels."""
        outputs = runtime.k9_outputs("sandfilter")
        outputs.write(0x57E)
        self.pins[1].value = Mock(side_effect=OSError("stuck"))
        with self.assertRaisesRegex(OSError, "stuck"):
            outputs.clear()
        self.assertEqual(self.word(), 2)

    def test_interrupted_install(self):
        """A failed transfer must leave no mixed boot."""
        package = Path("test.zip")
        build_pico.save(self.trial, package)
        Path("main.py").write_bytes(self.enabled["main.py"])

        def interrupt(command, **kwargs):
            """Run both USB checks on temporary files, then lose the transfer."""
            exec(command[4], {})
            if "cp" in command:
                raise OSError("USB lost")

        with patch.object(install_pico.subprocess, "run", interrupt), patch.object(time, "sleep"):
            with self.assertRaisesRegex(OSError, "USB lost"):
                install_pico.install("test", False, package, station="lakeside")
            self.assertFalse(Path("main.py").exists())
            self.assertEqual(Path("main.previous").read_bytes(), self.enabled["main.py"])

    def test_windows_installer(self) -> None:
        """Install once on a fresh board and preserve an interrupted service session on update."""
        support = Path.cwd()
        build_pico.save(self.enabled, support / "fixture-k9.zip")
        ports = [
            SimpleNamespace(device="COM3", vid=None, pid=None),
            SimpleNamespace(device="COM8", vid=0x2E8A, pid=5),
        ]

        def transfer(args: list[str], cwd: str | None = None, **kwargs) -> None:
            """Run the device checks in temporary storage and simulate the final startup copy."""
            self.assertEqual(args[:5], [sys.executable, "-m", "mpremote", "connect", "COM8"])
            exec(args[6], {})
            if cwd:
                self.assertEqual(args[-8:-3], ["cp", "main.py", ":main.new", "+", "exec"])
                if args[8] == "exec":
                    exec(args[9], {})
                Path("main.new").write_bytes((Path(cwd) / "main.py").read_bytes())
                exec(args[-3], {})

        with (
            patch.object(sys, "executable", str(support / "python.exe")),
            patch.object(install_pico.subprocess, "run", side_effect=transfer),
            patch.object(time, "sleep"),
            patch("builtins.print"),
            patch("builtins.input", return_value="YES"),
        ):
            Path("main.py").write_text("unrelated")
            with self.assertRaisesRegex(ValueError, "Unexpected program"):
                windows_pico.load(ports)
            self.assertEqual(Path("main.py").read_text(), "unrelated")
            Path("main.py").unlink()
            windows_pico.load(ports)
            self.assertEqual(json.loads(Path("role.json").read_text()), "build")
            Path("role.json").write_text('"service-sandfilter"')
            windows_pico.load(ports)
            self.assertEqual(Path("main.py").read_bytes(), self.enabled["main.py"])
            self.assertEqual(json.loads(Path("role.json").read_text()), "service-sandfilter")
            Path("role.json").unlink()
            with self.assertRaisesRegex(ValueError, "Missing"):
                windows_pico.load(ports)

    def test_printed_guide_references(self) -> None:
        """Prompts must survive repagination and still name sections a reader can find."""
        root = Path(__file__).resolve().parents[1]
        guide = (root / "pcb/assembly-and-test.md").read_text(encoding="utf-8")
        headings = set(re.findall(r"^#{2,3} (.+)$", guide, re.MULTILINE))
        for name in ("windows_pico.py", "build_windows_kit.py"):
            installer = (root / "tools" / name).read_text(encoding="utf-8")
            self.assertNotRegex(installer, r"\b[Pp]ages? (?:\d+|[A-D])\b")
            for title in re.findall(r"follow '([^']+)'", installer):
                self.assertIn(title, headings)
        for name in (
            "web/bench.html",
            "web/bench.js",
            "web/app.js",
            "web/index.html",
            "web/sand.html",
        ):
            browser = self.enabled[name].decode()
            self.assertNotRegex(browser, r"\b[Pp]ages? (?:\d+|[A-D])\b")
            if name.startswith("web/bench"):
                for title in re.findall("“([^”]+)”", browser):
                    self.assertIn(title, headings)

    def test_windows_stop_before_usb(self) -> None:
        """Refuse zero or multiple candidate boards and unconfirmed copies."""
        pico = SimpleNamespace(device="COM8", vid=0x2E8A, pid=5)
        with (
            patch.object(windows_pico, "install") as install,
            patch("builtins.print"),
            patch("builtins.input", return_value="no"),
        ):
            for ports in ([], [pico, pico]):
                with self.assertRaisesRegex(ValueError, "just one"):
                    windows_pico.load(ports)
            with self.assertRaisesRegex(ValueError, "Cancelled"):
                windows_pico.load([pico])
            install.assert_not_called()

    def test_fresh_bench(self) -> None:
        """Boot with no settings, then reuse only Wi-Fi until a station is selected."""
        self.stage(self.enabled)
        Path("role.json").write_text('"build"')

        def setup(role, k9):
            """All twelve pins must already be low before the setup radio opens."""
            self.assertIsNone(role)
            self.assertTrue(k9)
            self.assertEqual(len(self.pins), 12)
            self.assertEqual(self.word(), 0)
            Path("wifi.json").write_text('{"ssid":"lab"}')

        with (
            patch.object(portal, "run", side_effect=setup) as radio,
            patch.object(bench, "_serve") as serve,
            patch.object(runtime, "main") as station,
        ):
            runpy.run_path("main.py")
            serve.assert_not_called()
            self.pins.clear()
            runpy.run_path("main.py")
            radio.assert_called_once()
            serve.assert_called_once()
            self.assertEqual(serve.call_args.args[1].name, "fixture-build")
            station.assert_not_called()
        self.assertEqual(self.word(), 0)
        self.assertEqual(Path("role.json").read_text(), '"build"')
        with patch.object(
            install_pico.subprocess, "run", side_effect=lambda cmd, **kw: exec(cmd[4], {})
        ):
            with self.assertRaisesRegex(ValueError, "Unknown fixture role"):
                install_pico.stop_for_transfer("test", False)
        self.assertTrue(Path("main.py").exists())

    def test_bench_boot(self):
        """Boot the installed file twice without station startup or an automatic command."""
        self.stage(self.enabled)
        Path("wifi.json").write_text('{"ssid":"lab"}')
        Path("role.json").write_text('"build"')
        sessions = []

        def check(app, board):
            """A manual IN11 command must clear even on an interrupted server."""
            sessions.append(app.boot_id)
            self.assertEqual(board.name, "fixture-build")
            self.network.hostname.assert_called_with("fixture-build")
            self.assertEqual(self.word(), 0)
            self.assertEqual(app.control(dict(app.snapshot(), action="solo", channel=11)), 200)
            self.assertEqual(self.word(), 2048)
            raise KeyboardInterrupt

        with patch.object(bench, "_serve", check), patch.object(runtime, "main") as station:
            for uid in (b"\x00\x01", b"\x27\x3a"):
                self.machine.unique_id.return_value = uid
                self.pins.clear()
                with self.assertRaises(KeyboardInterrupt):
                    runpy.run_path("main.py")
                self.assertEqual(self.word(), 0)
            station.assert_not_called()
        self.assertNotEqual(sessions[0], sessions[1])
        self.assertEqual(Path("role.json").read_text(), '"build"')

    def test_service_lifecycle(self) -> None:
        """Commission once, enter from idle, lose power and return on the same bookmark."""
        self.stage(self.enabled)
        Path("wifi.json").write_text('{"ssid":"lab"}')
        Path("role.json").write_text('"build"')
        build = bench.Bench(bench.Outputs(self.machine.Pin), "first", self.clock)
        request = dict(build.snapshot(), action="commission", station="sandfilter")
        self.assertEqual(build.control(request), 400)
        self.assertEqual(
            build.control(
                dict(build.snapshot(), action="commission", station="sandfilter", confirm=True)
            ),
            200,
        )
        self.assertEqual(build.control(dict(build.snapshot(), action="solo")), 409)
        self.assertEqual(boot.current(), "sandfilter")

        def enter(app, board, trial):
            """A cancelled or blocked transition must preserve station operation."""
            self.assertEqual(board.name, "fixture-sandfilter")
            self.assertEqual(self.word(), 0x106)
            request = dict(op="service", revision=app.snapshot()["revision"])
            self.assertEqual(app.control(request)[0], 403)
            request["confirm"] = True
            for plan, mode in (("running", "standby"), ("idle", "normal")):
                with patch.object(app.plan, "state", plan), patch.object(app.tank, "mode", mode):
                    self.assertEqual(app.control(request)[0], 409)
            self.assertEqual(app.control(dict(request, revision="old"))[0], 409)
            self.assertEqual(app.control(request), (200, {"service": True}))
            self.assertEqual(app.control(request)[0], 409)
            self.clock.wait(1500)
            board.service(app, False)

        with patch.object(runtime, "serve", enter):
            runpy.run_path("main.py")
        self.assertEqual(self.word(), 0)
        self.assertEqual(Path("role.json").read_text(), '"service-sandfilter"')
        history = {p: p.read_bytes() for p in Path(".").glob("events-*")}
        self.assertTrue(history)
        for attempt in range(2):
            with patch.object(bench, "_serve") as serve:
                runpy.run_path("main.py")
            app, board = serve.call_args.args
            self.assertEqual(board.name, "fixture-sandfilter")
            self.assertTrue(app.held)
            self.assertEqual(self.word(), 0)
            self.assertEqual(app.control(dict(app.snapshot(), action="solo")), 400)
            self.assertEqual(app.control(dict(app.snapshot(), action="resume", confirm=True)), 200)
            self.assertEqual(
                app.control(
                    dict(app.snapshot(), action="commission", confirm=True, station="lakeside")
                ),
                400,
            )
            if not attempt:
                self.assertEqual(app.control(dict(app.snapshot(), action="standby")), 200)
                self.assertEqual(self.word(), 0x106)
                self.assertEqual(
                    app.control(dict(app.snapshot(), action="return", confirm=True)), 400
                )
                app.stop()
        self.assertEqual(app.control(dict(app.snapshot(), action="return", confirm=True)), 200)
        self.assertEqual(boot.current(), "sandfilter")
        self.assertEqual({p: p.read_bytes() for p in history}, history)
        self.assertEqual(json.loads(Path("wifi.json").read_text()), {"ssid": "lab"})

    def test_corrupt_state(self) -> None:
        """A missing or damaged record must never fall back to an automatic station."""
        self.stage(self.enabled)
        with patch.object(bench, "main") as test, patch.object(runtime, "main") as station:
            for mode in (None, '"unknown"', '{"torn"'):
                if mode:
                    Path("role.json").write_text(mode)
                with self.assertRaises(ValueError):
                    runpy.run_path("main.py")
                self.assertEqual(self.word(), 0)
            test.assert_not_called()
            station.assert_not_called()

    def test_prepare_bench(self):
        """Disable only the tested station's disconnected startup. Never install code."""

        def console(command, **kwargs):
            """Run both board checks on the disposable filesystem."""
            self.assertNotIn("cp", command)
            exec(command[4], {})

        self.stage(self.trial)
        Path("wifi.json").write_bytes(b"{}")
        Path("events-000000001").write_bytes(b"history")
        with patch.object(install_pico.subprocess, "run", console), patch.object(time, "sleep"):
            with self.assertRaisesRegex(ValueError, "Missing station identity"):
                install_pico.prepare_bench("test")
            Path("role.json").write_text('"unknown"')
            with self.assertRaisesRegex(ValueError, "Unknown fixture role"):
                install_pico.prepare_bench("test")
            Path("role.json").write_text('"sandfilter"')
            for wrong in (self.enabled["main.py"], b"unrelated program"):
                Path("main.py").write_bytes(wrong)
                with self.assertRaisesRegex(ValueError, "disconnected startup"):
                    install_pico.prepare_bench("test")
                self.assertEqual(Path("main.py").read_bytes(), wrong)
            Path("main.py").write_bytes(self.trial["main.py"])
            install_pico.prepare_bench("test")
        self.assertFalse(Path("main.py").exists())
        self.assertEqual(Path("main.previous").read_bytes(), self.trial["main.py"])
        self.assertEqual(Path("wifi.json").read_bytes(), b"{}")
        self.assertEqual(Path("events-000000001").read_bytes(), b"history")

    def test_installer_mode(self):
        """Require both explicit choices and reject a changed package before USB access."""
        package = Path("test.zip")
        with patch.object(install_pico.subprocess, "run") as run, patch.object(time, "sleep"):
            for files, mode in (
                (self.trial, True),
                (self.enabled, False),
                (dict(self.enabled, **{"web/app.js": b"changed"}), True),
            ):
                build_pico.save(files, package)
                with self.assertRaises(ValueError):
                    install_pico.install("test", False, package, k9=mode)
            run.assert_not_called()
            build_pico.save(self.enabled, package)
            with (
                patch.object(install_pico, "drawing_hashes", return_value=["changed"]),
                self.assertRaisesRegex(ValueError, "Drawings changed"),
            ):
                install_pico.install("test", False, package, k9=True)
            run.assert_not_called()
            install_pico.install("test", False, package, k9=True)
            self.assertEqual(run.call_count, 2)
            self.assertNotEqual(self.enabled["revision.txt"], self.trial["revision.txt"])
