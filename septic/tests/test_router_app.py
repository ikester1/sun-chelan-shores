"""Run the v3 wrappers and SDK port convention against disposable Linux fixtures."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from core.panel_input_reader import acquire
from targets.advantech import serial_port

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / "targets/advantech"


class InstallationTests(unittest.TestCase):
    # Redirect every installed path and use a deliberately failing prerequisite check.
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.data = self.root / "data"
        self.app = self.root / "app"
        self.auth = self.root / "passwords"
        self.auth.touch()
        (self.app / "targets").mkdir(parents=True)
        (self.app / "targets/advantech").symlink_to(NATIVE)
        (self.app / "core").symlink_to(ROOT / "core")
        for name in ("etc/install", "etc/init", "etc/run", "www/index.cgi"):
            script = self.app / name
            script.parent.mkdir(exist_ok=True)
            text = (NATIVE / name).read_text()
            for key, value in (
                ("/opt/septic_monitor", self.app),
                ("/var/data/septic-monitor", self.data),
                ("/tmp/septic-monitor", self.root / "ram"),
                ("/etc/htpasswd", self.auth),
                ("/opt/python3/bin/python3", sys.executable),
            ):
                text = text.replace(key, str(value))
            script.write_text(text)
            script.chmod(0o755)
        check = self.app / "etc/check"
        check.write_text("#!/bin/sh\nexit 1\n")
        check.chmod(0o755)

    # Run the actual relocated shell entry point and preserve diagnostics on failure.
    def invoke(self, entry, *args, ok=True):
        result = subprocess.run(
            [self.app / entry, *args], capture_output=True, text=True, timeout=10
        )
        self.assertEqual(result.returncode == 0, ok, result)
        return result.stdout

    # Exercise add, update and reset defaults without a service start or loss of site data.
    def test_firmware_sequence(self):
        self.invoke("etc/install")
        self.invoke("etc/init", "defaults")
        config = self.data / "config.json"
        self.assertEqual(config.read_bytes(), (NATIVE / "config.json").read_bytes())
        self.assertEqual(config.stat().st_mode & 0o777, 0o600)
        self.invoke("etc/init", "start", ok=False)
        self.invoke("etc/init", "unknown", ok=False)
        config.write_text("existing site")
        (self.data / "counters").mkdir()
        meter = self.data / "counters/meter"
        meter.write_text("existing meter")
        link = self.app / "www/.htpasswd"
        self.assertEqual(link.readlink(), self.auth)
        link.unlink()
        self.invoke("etc/install")
        self.invoke("etc/init", "defaults")
        self.assertEqual(config.read_text(), "existing site")
        self.assertEqual(link.readlink(), self.auth)
        config.unlink()
        self.invoke("etc/install")
        self.invoke("etc/init", "defaults")
        self.assertFalse(config.exists())
        self.assertEqual(meter.read_text(), "existing meter")

    # Refuse to publish a page with a missing, wrong or non-link authentication file.
    def test_authentication_link(self):
        link = self.app / "www/.htpasswd"
        self.assertIn("403 Forbidden", self.invoke("www/index.cgi"))
        for symlink in (True, False):
            if symlink:
                link.symlink_to(self.app / "etc/init")
            else:
                link.write_text("other")
            self.invoke("etc/install", ok=False)
            self.assertIn("403 Forbidden", self.invoke("www/index.cgi"))
            link.unlink()
        self.invoke("etc/install")
        self.auth.unlink()
        self.assertIn("403 Forbidden", self.invoke("www/index.cgi"))

    # Remove the system and site-package fallbacks before importing the visit scheduler.
    def test_offline_pacific_time(self):
        self.invoke(
            "etc/run",
            "-S",
            "-c",
            """
import sys, zoneinfo
from datetime import datetime
assert sys.dont_write_bytecode and sys.flags.utf8_mode
zoneinfo.reset_tzpath(zoneinfo.TZPATH[:1])
from core.visits import ZONE
assert zoneinfo.ZoneInfo('UTC').key == 'UTC'
assert [datetime(2026,m,1,tzinfo=ZONE).utcoffset().total_seconds() for m in (1,7)] == [-28800,-25200]
""",
        )


class SerialOwnershipTests(unittest.TestCase):
    # Never claim a host serial device or use the real firmware lock directory.
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(dir="/dev/shm")
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.claim = self.directory / "LCK..ttyFixture"
        self.device = "/dev/ttyFixture"
        override = patch.object(serial_port, "LOCK_DIR", self.directory)
        override.start()
        self.addCleanup(override.stop)
        serial_port.lock_directory.cache_clear()
        self.addCleanup(serial_port.lock_directory.cache_clear)

    # Hold the monitor lease over the complete shared transaction, including failure.
    def test_read_ownership(self):
        config = {"target": "advantech", "reader": {"mode": "rtu", "device": self.device}}

        # Neither another monitor nor another app can claim the same port mid-transaction.
        def read(settings):
            self.assertEqual(self.claim.read_text(), f"{os.getpid():10d}\n")
            with self.assertRaises(BlockingIOError), serial_port.serial_lease(self.device):
                self.fail("Second read admitted")
            raise TimeoutError("no reply")

        with patch("core.panel_input_reader.rtu_read", side_effect=read) as reader:
            self.assertEqual(acquire(config)["failure_category"], "timeout")
            self.assertFalse(self.claim.exists())
            reader.assert_called_once()
            for owner in (f"{os.getpid():10d}\n", "malformed", "  99999999\n"):
                self.claim.write_text(owner)
                result = acquire(config)
                self.assertFalse(result["ok"])
                self.assertEqual(result["failure_source"], "das")
                self.assertEqual(self.claim.read_text(), owner)
            reader.assert_called_once()

    # Each POSIX terminal failure must reach the sustained DAS recovery timer.
    def test_terminal_setup_errors_are_das_failures(self):
        import pty
        import termios
        from types import SimpleNamespace
        from core.power_cycle import DAS_REASON, Planner
        from targets.advantech.bindings import release_reader

        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        reader = release_reader({}, {})
        reader["device"] = os.ttyname(slave)
        config = dict(
            target="advantech",
            reader=reader,
            commissioning_enabled=True,
            power_cycle_output_active=1,
        )
        engine = SimpleNamespace(
            c=config,
            monitor_setup=SimpleNamespace(out_of_service=False),
            visits=SimpleNamespace(active=lambda wall: False),
        )
        for operation in ("tcgetattr", "tcsetattr", "tcflush"):
            with (
                self.subTest(operation=operation),
                patch.object(
                    termios, operation, side_effect=termios.error(5, "terminal unavailable")
                ),
            ):
                record = acquire(config)
                self.assertEqual(record["failure_category"], "io")
                self.assertEqual(record["failure_source"], "das")
                planner = Planner()
                self.assertIsNone(planner.observe(engine, record, 1700000000, 0))
                self.assertEqual(
                    planner.observe(engine, record, 1700000300, 300), {"reason": DAS_REASON}
                )

    # A killed worker leaves a recognizable hard link. Never remove a replacement.
    def test_worker_death_and_replaced_claim(self):
        child = """
import os, sys
from pathlib import Path
from targets.advantech import serial_port
serial_port.LOCK_DIR = Path(sys.argv[1])
with serial_port.serial_lease(sys.argv[2]):
    os._exit(0)
"""
        subprocess.run(
            [sys.executable, "-B", "-c", child, self.directory, self.device],
            check=True,
            cwd=ROOT,
            timeout=10,
        )
        self.assertTrue(self.claim.exists())
        with serial_port.serial_lease(self.device):
            self.assertEqual(int(self.claim.read_text()), os.getpid())
            self.claim.unlink()
            self.claim.write_text("another owner")
        self.assertEqual(self.claim.read_text(), "another owner")
