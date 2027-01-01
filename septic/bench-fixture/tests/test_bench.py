"""Simulate the supervised relay checks without touching physical equipment."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fixture.targets.pico import bench
from tests.test_targets import Clock, Pin
from tools import build_appliance, build_pico, install_pico


class BenchTests(unittest.TestCase):
    def setUp(self):
        """Use a short clock ring and independent simulated electrical pins."""
        self.clock = Clock()
        self.outputs = bench.Outputs(Pin)
        self.app = bench.Bench(self.outputs, "first", self.clock)

    def word(self):
        """Read the pins rather than trusting the reported command."""
        return sum(p.state << p.number for p in self.outputs.pins)

    def command(self, action, n=0):
        """Capture the browser's precondition at tap time."""
        return dict(self.app.snapshot(), action=action, channel=n)

    def test_all_channels(self):
        """Check each channel, inverse and full mask, including IN11 and wraparound."""
        for n in range(12):
            for action, word in (("solo", 1 << n), ("others", 4095 - (1 << n)), ("all", 4095)):
                self.assertEqual(self.word(), 0)
                self.assertEqual(self.app.control(self.command(action, n)), 200)
                self.clock.wait(29999)
                self.assertEqual(self.app.remaining(), 1)
                self.assertEqual(self.word(), word)
                self.clock.wait(1)
                self.assertEqual(self.app.remaining(), 0)
                self.assertEqual(self.word(), 0)

    def test_stale_taps(self):
        """STOP cancels in-flight starts and retries cannot extend a hold."""
        cmd = self.command("solo")
        self.app.control(dict(action="stop"))
        self.assertEqual(self.app.control(cmd), 409)
        cmd = self.command("all")
        self.clock.wait(3100)
        self.assertEqual(self.app.control(cmd), 409)
        self.assertEqual(self.app.control(dict(self.command("all"), boot="other")), 409)
        self.assertEqual(self.word(), 0)
        cmd = self.command("others")
        self.assertEqual(self.app.control(cmd), 200)
        self.assertEqual(self.app.control(cmd), 409)
        self.assertEqual(self.app.control(self.command("all")), 400)
        self.app.control(dict(action="stop"))
        self.assertEqual(self.word(), 0)

    def test_manual_transitions(self):
        """Require each specific Lakeside tap and preserve both base inputs."""
        self.assertEqual(self.app.control(self.command("add")), 400)
        for action, word in (("base", 320), ("add", 321), ("remove", 320)):
            self.assertEqual(self.app.control(self.command(action)), 200)
            self.clock.wait(15000)
            self.assertEqual(self.app.remaining(), 15000)
            self.assertEqual(self.word(), word)
        self.app.stop()
        self.assertEqual(self.word(), 0)

    def test_invalid(self):
        """Reject raw words, invalid channels, and station routes."""
        for action, n in (("all", 12), ("solo", True), ("others", -1), ("write", 0)):
            self.assertEqual(self.app.control(self.command(action, n)), 400)
        self.assertEqual(bench._response(self.app, "/api/state", b"")[0], 404)
        self.assertEqual(self.word(), 0)

    def test_radio_loss(self):
        """Drop the radio while driving outputs and inspect the pins before retry."""
        from unittest.mock import Mock

        board = Mock()
        board.setup_button = None
        board.name = "fixture-build"
        board.wlan.isconnected.side_effect = [True, False]
        board.wlan.ifconfig.return_value = ("192.0.2.1",)

        def connect(second):
            """Check the pins inside the retry path before ending the trial."""
            self.assertEqual(self.word(), 0)
            raise KeyboardInterrupt

        board._reconnect.side_effect = connect
        with (
            patch.object(bench, "time", self.clock),
            patch.object(self.clock, "sleep_ms", self.clock.wait, create=True),
            patch.object(bench, "BenchServer") as server,
        ):
            server.return_value.service.side_effect = lambda app: app.control(self.command("all"))
            with self.assertRaises(KeyboardInterrupt):
                bench._serve(self.app, board)
            server.assert_called_once_with(
                "192.0.2.1", 80, ("192.0.2.1", "fixture-build", "fixture-build.local")
            )
        self.assertEqual(self.word(), 0)

    def test_image(self):
        """Ship both stations and supervised tests in the one hardware image only."""
        files = build_appliance.bundle({"UTC"}, k9=True)
        self.assertTrue(
            {
                "web/bench.js",
                "web/bench.html",
                "web/index.html",
                "web/sand.html",
                "lakeside.json",
                "sandfilter.json",
                "fixture/targets/pico/das.py",
            }
            <= files.keys()
        )
        self.assertNotIn("role.json", files)
        self.assertNotIn("web/bench.js", build_appliance.bundle({"UTC"}))
        with TemporaryDirectory() as temp:
            archive = Path(temp) / "fixture.zip"
            build_pico.save(files, archive)
            with self.assertRaises(ValueError):
                install_pico.unpack(archive, Path(temp), False)
            install_pico.unpack(archive, Path(temp), True)
            for options in ({"station": "sandfilter"}, {"configure": True}):
                with self.assertRaisesRegex(ValueError, "commissioning"):
                    install_pico.install(
                        "test",
                        options.get("configure", False),
                        archive,
                        k9=True,
                        station=options.get("station"),
                    )

    def test_das_guide(self) -> None:
        """A fresh operator match clears the word and requires independent release."""
        for role, standby in ((None, 0), ("lakeside", 320), ("sandfilter", 262)):
            self.app = bench.Bench(self.outputs, "trial", self.clock, role)
            if role:
                self.assertEqual(self.app.control(dict(self.command("resume"), confirm=True)), 200)
            self.assertEqual(self.app.control(self.command("begin")), 200)
            self.assertEqual(self.app.control(self.command("send")), 400)
            self.assertEqual(self.app.control(self.command("dark")), 200)
            words = [1 << n for n in range(12)] + [4095] + ([standby] if role else [])
            for word in words:
                self.assertEqual(self.app.control(self.command("send")), 200)
                self.assertEqual(self.word(), word)
                self.assertEqual(self.app.control(self.command("matches")), 200)
                self.assertEqual(self.word(), 0)
                self.assertEqual(self.app.control(self.command("send")), 400)
                self.assertEqual(self.app.control(self.command("dark")), 200)
            self.assertEqual(self.app.snapshot()["guide"]["phase"], "complete")

    def test_das_retry(self) -> None:
        """Mismatches and expired holds never count as verified inputs."""
        for action in ("begin", "dark", "send", "mismatch"):
            self.assertEqual(self.app.control(self.command(action)), 200)
        self.assertEqual(self.word(), 0)
        self.assertEqual(self.app.control(self.command("dark")), 400)
        for action in ("repeat", "send"):
            self.assertEqual(self.app.control(self.command(action)), 200)
        self.clock.wait(30000)
        self.assertEqual(self.app.control(self.command("matches")), 400)
        self.assertEqual(self.app.snapshot()["guide"], dict(step=1, phase="retry", target=1))
        self.assertEqual(self.word(), 0)

    def test_late_mismatch(self) -> None:
        """A delayed mismatch can stop a signal but cannot verify an input."""
        for action in ("begin", "dark", "send"):
            self.assertEqual(self.app.control(self.command(action)), 200)
        report = self.command("mismatch")
        self.clock.wait(3100)
        self.assertEqual(self.app.control(report), 409)
        self.assertEqual(self.word(), 0)
        self.assertEqual(self.app.snapshot()["guide"]["phase"], "retry")

    def test_service_radio_loss(self) -> None:
        """Resume explicitly after reconnection, with no old guide or queued test."""
        self.app = bench.Bench(self.outputs, "service", self.clock, "lakeside")
        self.assertEqual(self.app.control(dict(self.command("resume"), confirm=True)), 200)
        for action in ("begin", "dark", "send"):
            self.assertEqual(self.app.control(self.command(action)), 200)
        old = self.command("matches")
        self.app.link_changed()
        self.assertEqual(self.word(), 0)
        self.assertIsNone(self.app.guide)
        self.assertTrue(self.app.held)
        self.assertEqual(self.app.control(old), 409)
        self.assertEqual(self.app.control(self.command("solo")), 400)

    def test_one_pass(self) -> None:
        """Check all 24 edges across tick wrap and no restart after expiry or STOP."""
        self.assertEqual(self.app.control(self.command("walk")), 400)
        for _ in range(2):
            self.assertEqual(self.app.control(dict(self.command("walk"), confirm=True)), 200)
            for i in range(12):
                self.assertEqual(self.app.snapshot()["word"], 1 << i)
                self.clock.wait(1500)
                self.assertEqual(self.app.snapshot()["word"], 0)
                self.clock.wait(500)
            self.assertEqual(self.app.snapshot()["phase"], "off")
        self.app.control(dict(self.command("walk"), confirm=True))
        self.app.stop()
        self.clock.wait(2100)
        self.assertEqual(self.app.snapshot()["word"], 0)
