"""Process ownership and recovery under interrupted progress or shutdown."""

import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from core import service_control as service
from core.storage import lock_file


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux process supervision")
class SupervisorRecoveryTests(unittest.TestCase):
    # Use an isolated boot directory for every supervisor and its locks.
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(dir="/dev/shm")
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.config = {"target": "advantech", "volatile_directory": temporary.name}
        self.path = self.folder / "config.json"

    # A missing or regressing publication neither forgets progress nor renews its deadline.
    def test_missed_progress_retains_previous_observation(self):
        health = self.folder / "health.json"
        with patch.object(time, "monotonic", return_value=100):
            health.write_text(json.dumps({"monotonic": 99, "inspector": 95}))
            last, _ = service.progress_since(health, 10)
            self.assertEqual(last, 95)
            for bad in (
                None,
                "{",
                "[]",
                '{"monotonic":99,"inspector":88}',
                '{"monotonic":101,"inspector":98}',
                '{"monotonic":100}',
            ):
                if bad is None:
                    health.unlink()
                else:
                    health.write_text(bad)
                self.assertEqual(service.progress_since(health, last), (95, None))
            health.write_text('{"monotonic":99,"inspector":98}')
            self.assertEqual(service.progress_since(health, last)[0], 98)

    # Unknown ownership is never an invitation to signal, replace or uninstall.
    def test_unverified_monitor_blocks_lifecycle(self):
        with (
            lock_file(self.folder / "monitor.lock", blocking=False),
            patch.object(subprocess, "Popen") as launch,
        ):
            self.assertIn("owned", service.service_status(self.config, self.path)[0])
            with self.assertRaisesRegex(RuntimeError, "still owned"):
                service.stop_service(self.config, self.path)
            with self.assertRaisesRegex(RuntimeError, "still owned"):
                service.start_service(self.folder, self.path)
            launch.assert_not_called()

    # A real SIGKILL of the owner must release the child's monitor lease too.
    def test_parent_death_releases_monitor(self):
        source = """
from core.service_control import bind_parent
from core.storage import lock_file
import os, sys, time
from pathlib import Path
parent = os.getpid()
if os.fork() == 0:
    bind_parent(parent)
    with lock_file(Path(sys.argv[1])/'monitor.lock', blocking=False):
        print('ready', flush=True)
        time.sleep(10)
else:
    time.sleep(10)
"""
        import select

        with subprocess.Popen(
            [sys.executable, "-B", "-c", source, str(self.folder)],
            stdout=subprocess.PIPE,
            start_new_session=True,
        ) as owner:
            try:
                self.assertTrue(select.select([owner.stdout], [], [], 4)[0])
                self.assertEqual(owner.stdout.readline(), b"ready\n")
                self.assertTrue(service.monitor_running(self.folder))
                owner.kill()
                owner.wait(timeout=2)
                self.assertTrue(select.select([owner.stdout], [], [], 2)[0])
                self.assertEqual(owner.stdout.read(), b"")
                self.assertFalse(service.monitor_running(self.folder))
            finally:
                try:
                    os.killpg(owner.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass

    # The post-registration identity check closes the fork-to-prctl race.
    def test_already_reparented_child_exits(self):
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                "-c",
                "from core.service_control import bind_parent;bind_parent(-1)",
            ],
            capture_output=True,
            timeout=4,
        )
        self.assertIn(b"supervisor exited", result.stderr)

    # A late SIGKILL or reap succeeds without losing ownership or requesting a reset.
    def test_bounded_wait_and_delayed_cleanup(self):
        child = Mock(pid=77)
        child.poll.return_value = None
        child.wait.side_effect = [
            subprocess.TimeoutExpired("monitor", 20),
            subprocess.TimeoutExpired("monitor", 2),
            0,
            0,
        ]
        with (
            patch.object(os, "killpg") as signal_group,
            patch.object(time, "sleep"),
            patch.object(service, "reap_monitor_children", side_effect=[TimeoutError(), None]),
            patch.object(service, "recover_router") as reboot,
        ):
            self.assertFalse(
                service.cleanup_monitor(
                    child, None, self.folder, None, lambda: False, None, self.config, None
                )
            )
        reboot.assert_not_called()
        self.assertEqual(
            [c.kwargs["timeout"] for c in child.wait.call_args_list],
            [service.CHILD_STOP_SECONDS] + [service.REAP_SECONDS] * 3,
        )
        self.assertEqual(
            [c.args[1] for c in signal_group.call_args_list],
            [signal.SIGTERM] + [signal.SIGKILL] * 3,
        )

    # Re-evaluate denied recovery after the cooldown, never during maintenance.
    def test_stuck_cleanup_rechecks_recovery_unless_stopping(self):
        for stopping in (False, True):
            timer = Mock()
            with (
                patch.object(
                    service, "wait_child", side_effect=[TimeoutError(), TimeoutError(), None]
                ),
                patch.object(service, "reap_monitor_children"),
                patch.object(time, "sleep"),
                patch.object(time, "monotonic", side_effect=range(0, 10000, 100)),
                patch.object(service, "recover_router", side_effect=[False, True]) as reboot,
            ):
                self.assertEqual(
                    service.cleanup_monitor(
                        Mock(),
                        None,
                        self.folder,
                        "stall",
                        lambda stopping=stopping: stopping,
                        timer,
                        self.config,
                        None,
                    ),
                    not stopping,
                )
            self.assertEqual(reboot.call_count, 0 if stopping else 2)
            self.assertEqual(timer.close.called, stopping)

    # An unexpected supervisor exception must not send a disarm command.
    def test_unexpected_exit_preserves_watchdog(self):
        timer = Mock()
        with (
            patch.object(service, "monitor_children"),
            patch.object(signal, "signal"),
            patch("targets.advantech.adapter.watchdog_control", return_value=timer),
            patch.object(subprocess, "Popen", side_effect=OSError("fork failure")),
            self.assertRaisesRegex(OSError, "fork failure"),
        ):
            service.supervise(self.path, self.config)
        timer.assert_called_once_with(360)
        self.assertTrue((self.folder / "watchdog.active").exists())

    # Supervisor-owned vendor commands must also finish before a replacement may launch.
    def test_vendor_fence_clears_only_after_reap(self):
        from core.shutdown import command_cleanup_failed

        command_cleanup_failed.set()
        self.addCleanup(command_cleanup_failed.clear)
        children = Mock()
        children.read_text.return_value = ""
        with (
            patch.object(os, "waitpid", return_value=(0, 0)),
            patch.object(service, "REAP_SECONDS", 0),
        ):
            with self.assertRaises(TimeoutError):
                service.reap_monitor_children(children)
        self.assertTrue(command_cleanup_failed.is_set())
        with patch.object(os, "waitpid", side_effect=ChildProcessError):
            service.reap_monitor_children(children)
        self.assertFalse(command_cleanup_failed.is_set())

    # STOP arriving during automatic authorization must prevent a physical reset.
    def test_stop_during_reset_authorization(self):
        from threading import Event

        stopping = Event()

        # Simulate a durable reservation that completed just as STOP arrived.
        def charge(*args, **kwargs):
            stopping.set()
            return True

        with (
            patch.object(service, "authorize_recovery", side_effect=charge),
            patch("targets.advantech.adapter.reboot_router") as reboot,
        ):
            self.assertFalse(service.recover_router(self.config, "stall", stopping=stopping.is_set))
        reboot.assert_not_called()


class LifecycleTests(unittest.TestCase):
    def test_only_explicit_requests_escalate_and_reasons_are_bounded(self):
        """A stale or malformed marker cannot convert an ordinary failure into a reset."""
        from core.service_lifecycle import exit_request, MonitorExit, RECOVERY_REQUEST

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            marker = folder / RECOVERY_REQUEST
            marker.write_text('{"reason":"reader"}')
            self.assertEqual(exit_request(86, folder), (False, "reader"))
            self.assertEqual(exit_request(85, folder), (True, None))
            for code in (0, 1, -9, MonitorExit.INCOMPLETE_SHUTDOWN):
                self.assertEqual(exit_request(code, folder), (False, None))
                self.assertEqual(exit_request(code, folder, "deadline"), (False, "deadline"))
            marker.unlink()
            for bad in (None, "{", "[]", '{"reason":null}', '{"reason":"' + "x" * 1024 + '"}'):
                if bad:
                    marker.write_text(bad)
                self.assertEqual(exit_request(86, folder), (False, "Monitor requested recovery"))

    def test_restart_delay_caps_and_resets_only_after_sustained_progress(self):
        """Long stalls must not be mistaken for a healthy run."""
        from core.service_lifecycle import restart_delays

        delay = 1
        for expected in (1, 2, 4, 8, 16, 32, 60, 60):
            wait, delay = restart_delays(delay, 1, stalled=False)
            self.assertEqual(wait, expected)
        self.assertEqual(restart_delays(delay, 301, stalled=True), (60, 60))
        self.assertEqual(restart_delays(delay, 61, stalled=False), (1, 2))
