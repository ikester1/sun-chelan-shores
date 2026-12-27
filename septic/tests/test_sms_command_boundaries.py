"""Native SMS policy and command lifetime checks with no real vendor processes."""

from concurrent.futures import ThreadPoolExecutor
import io
import json
from pathlib import Path
import signal
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from core import configuration, system_information
from core.durable_records import paths, write_pair
from core.shutdown import CommandCleanupError, REAP_SECONDS, command_cleanup_failed
from targets.advantech.adapter import Transport, reboot_router


INVALID_TIMEOUTS = (None, False, True, "30", [], {}, 0, -1, float("nan"), float("inf"), 10**400)


class SubmissionTimeoutTests(unittest.TestCase):
    # Reject bad installation updates before changing either durable copy or the current settings.
    def test_invalid_save_and_write(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            config = configuration.load("targets/advantech/config.json")
            configuration.write(path, config)
            files = (*paths(path), *paths(configuration.anchor_path(path)))
            saved = [file.read_bytes() for file in files]
            for value in (*INVALID_TIMEOUTS, 90.01):
                with self.subTest(value=value):
                    changes = {"sms_timeout_seconds": value}
                    with self.assertRaisesRegex(ValueError, "sms_timeout_seconds"):
                        configuration.save(path, config, changes)
                    with self.assertRaisesRegex(ValueError, "sms_timeout_seconds"):
                        configuration.write(path, {**config, **changes})
                    self.assertEqual([file.read_bytes() for file in files], saved)
                    self.assertNotIn("_restart_required", config)
            for value in (0.5, 90):
                configuration.save(path, config, {"sms_timeout_seconds": value})
                config = configuration.load(path)
                self.assertEqual(config["sms_timeout_seconds"], value)

    # Old releases accepted malformed values. Recover that field without losing station identity.
    def test_older_generation_keeps_its_installation(self):
        raw = json.loads(Path("targets/advantech/config.json").read_text())
        raw.update(
            system_name="Established monitor", station_role="lakeside", commissioning_enabled=True
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            for value in (None, False, "90", -1, 91):
                with self.subTest(value=value):
                    write_pair(path, {**raw, "sms_timeout_seconds": value})
                    loaded = configuration.load(path)
                    self.assertEqual(loaded["system_name"], "Lift Station")
                    self.assertEqual(loaded["station_role"], "lakeside")
                    self.assertTrue(loaded["commissioning_enabled"])
                    self.assertEqual(loaded["sms_timeout_seconds"], 90)
                    configuration.validate(loaded)

    # Both commissioned and setup submissions pass through the same pre-launch check.
    def test_transport_rejects_unsafe_timeouts(self):
        config = {"commissioning_enabled": True, "sms_command": ["fixture"]}
        transport = Transport(config)
        with patch.object(
            system_information, "command_output", return_value={"exit_code": 0}
        ) as execute:
            for value in (*INVALID_TIMEOUTS, 91):
                with self.subTest(value=value):
                    config["sms_timeout_seconds"] = value
                    with self.assertRaisesRegex(ValueError, "sms_timeout_seconds"):
                        transport.send("2065550101", "test", 0)
                    with self.assertRaisesRegex(ValueError, "sms_timeout_seconds"):
                        transport.send_maintenance("2065550101", "test", 0)
            execute.assert_not_called()
            config.pop("sms_timeout_seconds")
            transport.send_maintenance("2065550101", "test", 0)
            self.assertEqual(execute.call_args.args[1], 90)


class CommandLifetimeTests(unittest.TestCase):
    # Keep every process and signal operation inside the fixture.
    def setUp(self):
        self.assertFalse(command_cleanup_failed.is_set())
        self.addCleanup(command_cleanup_failed.clear)
        self.process = Mock(pid=12345, stdout=io.BytesIO(), stderr=io.BytesIO())
        spawn = patch("subprocess.Popen", return_value=self.process)
        kill = patch("os.killpg")
        self.spawn = spawn.start()
        self.addCleanup(spawn.stop)
        self.kill = kill.start()
        self.addCleanup(kill.stop)

    # All command callers, including non-SMS firmware utilities, validate before launch.
    def test_invalid_timeout_never_spawns(self):
        for value in INVALID_TIMEOUTS:
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "timeout"):
                system_information.command_output(["fixture"], timeout=value)
        self.spawn.assert_not_called()

    # Cleanup owns both pipes even when construction of the first output buffer fails.
    def test_failure_immediately_after_spawn(self):
        with patch.object(system_information, "bytearray", create=True, side_effect=MemoryError):
            with self.assertRaises(MemoryError):
                system_information.command_output(["fixture"], separate_stderr=True)
        self.kill.assert_called_once_with(self.process.pid, signal.SIGKILL)
        self.process.wait.assert_called_once_with(timeout=REAP_SECONDS)
        self.assertTrue(self.process.stdout.closed and self.process.stderr.closed)
        self.assertFalse(command_cleanup_failed.is_set())

    # An unreaped process forces monitor shutdown and blocks even callers outside that monitor.
    def test_unreaped_command_fences_next_launch(self):
        stop = threading.Event()
        stopping, release = threading.Event(), threading.Event()
        set_stop = stop.set

        # Expose the gap between command failure and the monitor observing shutdown.
        def delayed_stop():
            stopping.set()
            release.wait(3)
            set_stop()

        self.process.wait.side_effect = subprocess.TimeoutExpired("fixture", REAP_SECONDS)
        with (
            ThreadPoolExecutor(max_workers=1) as worker,
            patch.object(stop, "set", delayed_stop),
            patch.object(system_information, "command_stop", stop),
            patch("core.stall_watch.real_time", side_effect=[10.0, 12.0]),
        ):
            result = worker.submit(
                system_information.command_output, ["fixture"], timeout=1, separate_stderr=True
            )
            try:
                self.assertTrue(stopping.wait(3))
                self.assertFalse(stop.is_set())
                with self.assertRaises(CommandCleanupError):
                    system_information.command_output(["other-worker"])
            finally:
                release.set()
            with self.assertRaises(CommandCleanupError):
                result.result(timeout=3)
        self.assertTrue(stop.is_set() and command_cleanup_failed.is_set())
        self.assertTrue(self.process.stdout.closed and self.process.stderr.closed)
        self.process.wait.assert_called_once_with(timeout=REAP_SECONDS)
        with self.assertRaises(CommandCleanupError):
            system_information.command_output(["another-command"])
        self.spawn.assert_called_once()

    # A failed group signal leaves descendants uncertain even when the leader exits.
    def test_signal_error_still_reaps_and_closes(self):
        self.kill.side_effect = PermissionError("signal rejected")
        with patch("core.stall_watch.real_time", side_effect=[0.0, 2.0]):
            with self.assertRaises(CommandCleanupError):
                system_information.command_output(["fixture"], timeout=1, separate_stderr=True)
        self.process.wait.assert_called_once_with(timeout=REAP_SECONDS)
        self.assertTrue(self.process.stdout.closed and self.process.stderr.closed)
        self.assertTrue(command_cleanup_failed.is_set())

    # A relay command with unresolved ownership must reach the supervisor without issuing another.
    def test_unreaped_relay_command_propagates(self):
        config = {
            "target": "advantech",
            "hardware_checks": {"power_cycle_verified": True},
            "power_cycle_output_active": 0,
        }
        for completed in (0, 1):
            results = [{"exit_code": 0}] * completed + [CommandCleanupError("unresolved command")]
            with (
                self.subTest(completed=completed),
                patch("time.sleep") as sleep,
                patch.object(system_information, "command_output", side_effect=results) as execute,
            ):
                with self.assertRaises(CommandCleanupError):
                    reboot_router(config)
                self.assertEqual(execute.call_count, completed + 1)
                self.assertEqual(sleep.call_count, completed)
        self.spawn.assert_not_called()
