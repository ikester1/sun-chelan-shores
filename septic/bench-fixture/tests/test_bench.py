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
        """Require explicit bench flags during both build and installation."""
        files = build_appliance.bundle({"UTC"}, bench=True)
        self.assertNotIn("bench-code.json", files)
        self.assertFalse(
            {"role.json", "lakeside.json", "sandfilter.json", "households.bin"} & files.keys()
        )
        with TemporaryDirectory() as temp:
            root = Path(temp)
            archive = root / "bench.zip"
            build_pico.save(files, archive)
            for k9 in (False, True):
                with self.assertRaises(ValueError):
                    install_pico.unpack(archive, root, k9)
            install_pico.unpack(archive, root, False, True)
            self.assertIn("bench import main", (root / "main.py").read_text())
            with (
                patch.object(install_pico.subprocess, "run"),
                patch.object(install_pico.time, "sleep"),
                patch("builtins.print") as message,
            ):
                install_pico.install("test", False, archive, bench=True)
                for options in ({"station": "sandfilter"}, {"configure": True}):
                    with self.assertRaisesRegex(ValueError, "without a station"):
                        install_pico.install(
                            "test",
                            options.get("configure", False),
                            archive,
                            bench=True,
                            station=options.get("station"),
                        )
            message.assert_called_once_with("On private Wi-Fi, open http://fixture-build.local/")
