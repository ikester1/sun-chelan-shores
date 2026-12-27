"""The router service-page policy in core, tested without CGI framing."""

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
from threading import Event
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from core import administration, service_requests


def completed(code=0, out="", err=""):
    return SimpleNamespace(returncode=code, stdout=out, stderr=err)


class ServiceRequestTests(unittest.TestCase):
    def setUp(self):
        parent = "/dev/shm" if Path("/dev/shm").is_dir() else None
        self.temp = tempfile.TemporaryDirectory(dir=parent)
        self.addCleanup(self.temp.cleanup)
        self.config = {"volatile_directory": self.temp.name, "target": "advantech"}
        self.token = administration.token(self.config)

    def post(self, action, data=None, length=100, run_init=None, token=None):
        payload = {
            "token": self.token if token is None else token,
            "action": action,
            "data": data or {},
        }
        return service_requests.post(
            self.config,
            Path(self.temp.name) / "config.json",
            payload,
            length,
            run_init or (lambda op: completed()),
        )

    def test_token_and_size_are_checked_first(self):
        with patch("core.administration.request") as request:
            with self.assertRaises(PermissionError):
                self.post("state", token="stale")
            with self.assertRaisesRegex(ValueError, "normal size"):
                self.post("state", length=administration.REQUEST_LIMIT + 1)
            request.assert_not_called()
        with patch("core.administration.request", return_value={"ok": True}):
            with self.assertRaises(ValueError):
                self.post("backup_preview", length=administration.REQUEST_LIMIT + 1)

    def test_lifecycle_runs_only_known_operations(self):
        calls = []
        self.assertEqual(
            self.post(
                "lifecycle",
                {"operation": "restart"},
                run_init=lambda op: calls.append(op) or completed(1, "out", "err"),
            ),
            {"passed": False, "report": "outerr"},
        )
        with self.assertRaises(ValueError):
            self.post("lifecycle", {"operation": "reboot"}, run_init=lambda op: calls.append(op))
        self.assertEqual(calls, ["restart"])

    # Offline changes apply only when the monitor is provably not running.
    def test_offline_changes_require_an_absent_monitor(self):
        for error, applies in (
            (FileNotFoundError("no socket"), True),
            (ConnectionRefusedError("refused"), True),
            (socket.timeout("slow"), False),
            (OSError("reset"), False),
        ):
            with (
                self.subTest(error=type(error).__name__),
                patch("core.administration.request", side_effect=error),
                patch("core.configuration.save", return_value={"saved": True}) as save,
                patch(
                    "core.configuration.configure_station", return_value={"message": "Saved"}
                ) as role,
            ):
                for action in ("save_settings", "configure_new_monitor"):
                    if applies:
                        self.assertIn(self.post(action), ({"saved": True}, {"message": "Saved"}))
                    else:
                        with self.assertRaisesRegex(ValueError, "interrupted"):
                            self.post(action)
                self.assertEqual(save.called, applies)
                self.assertEqual(role.called, applies)

    # A settings writer can also arrive after CGI authentication and the absent IPC check.
    def test_offline_edit_refuses_late_writer(self):
        from core import configuration

        with (
            patch("core.administration.request", side_effect=FileNotFoundError()),
            configuration.transaction(Path(self.temp.name) / "config.json"),
            ThreadPoolExecutor(max_workers=1) as worker,
        ):
            for action in ("save_settings", "configure_new_monitor"):
                with self.assertRaises(BlockingIOError):
                    worker.submit(self.post, action).result(timeout=2)

    # Return the authenticated raw reading even while evaluated state is paused.
    def test_hardware_read_uses_raw_sample(self):
        raw = {"inputs": None, "quality": "unknown", "last_acquisition": {"ok": False}}
        with patch("core.administration.request", return_value=raw) as request:
            self.assertEqual(self.post("hardware_read"), raw)
            request.assert_called_once_with(self.config, "hardware_read", {}, self.token)

    # Timeout and a startup-owned lease must never trigger independent acquisition.
    def test_hardware_fallback_requires_ownership(self):
        from core.storage import lock_file

        with patch("core.monitor_service.read_once", return_value={"ok": True}) as read:
            with patch("core.administration.request", side_effect=socket.timeout("slow")):
                self.assertFalse(self.post("hardware_read")["ok"])
                read.assert_not_called()
            with patch("core.administration.request", side_effect=FileNotFoundError("absent")):
                with lock_file(Path(self.temp.name) / "monitor.lock"):
                    self.assertFalse(self.post("hardware_read")["ok"])
                    read.assert_not_called()
                self.assertTrue(self.post("hardware_read")["ok"])
                read.assert_called_once()

    def test_read_only_fallbacks_and_state(self):
        with (
            patch("core.administration.request", side_effect=OSError("stopped")),
            patch("core.system_information.offline_report", return_value={"offline": True}),
            patch("core.diagnostics.preflight", return_value={"passed": False}),
            patch("core.setup_status.progress", return_value={"complete": False}),
        ):
            self.assertEqual(self.post("diagnostics"), {"offline": True})
            state = service_requests.current_state(self.config)
            self.assertEqual(state["status"]["quality"], "unknown")
            self.assertEqual(state["token"], self.token)
            self.assertEqual(state["setup"], {"complete": False})


class LocalServiceStartupTests(unittest.TestCase):
    # Keep process and listener tests away from installed state.
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(
            dir="/dev/shm" if Path("/dev/shm").is_dir() else None
        )
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.config = {"volatile_directory": str(self.folder), "target": "advantech"}

    # A previous interrupted writer cannot leave the service using an empty token.
    def test_repairs_partial_token_and_preserves_the_complete_value(self):
        path = self.folder / "admin-token"
        path.write_text("ab")
        value = administration.token(self.config)
        self.assertRegex(value, r"^[a-f0-9]{48}$")
        self.assertEqual(path.read_text(), value)
        self.assertEqual(administration.token(self.config), value)
        if os.name == "posix":
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    # Two starting processes see one complete value even during publication.
    def test_token_publication_is_atomic_across_processes(self):
        from core.storage import write_text_report

        writing, finish = Event(), Event()
        path = self.folder / "admin-token"

        def publish(*args):
            writing.set()
            if not finish.wait(5):
                raise TimeoutError("Token test did not release the writer")
            write_text_report(*args)

        child_code = """
import sys
from pathlib import Path
from core.administration import token
from core.storage import lock_file
folder = Path(sys.argv[1])
try:
    with lock_file(folder / 'admin-token.lock', blocking=False):
        print('unlocked', flush=True)
except BlockingIOError:
    print('locked', flush=True)
print(token({'volatile_directory': str(folder)}))
"""
        with (
            patch("core.storage.write_text_report", side_effect=publish),
            ThreadPoolExecutor(2) as workers,
        ):
            writer = workers.submit(administration.token, self.config)
            child = None
            try:
                self.assertTrue(writing.wait(3))
                self.assertFalse(path.exists())
                child = subprocess.Popen(
                    [sys.executable, "-B", "-c", child_code, str(self.folder)],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                )
                self.assertEqual(
                    workers.submit(child.stdout.readline).result(timeout=3).strip(), "locked"
                )
                self.assertFalse(path.exists())
                finish.set()
                value = writer.result(timeout=3)
                output, error = child.communicate(timeout=3)
                self.assertEqual(child.returncode, 0, error)
                self.assertEqual(output.strip(), value)
                self.assertEqual(path.read_text(), value)
            finally:
                finish.set()
                if child is not None:
                    if child.poll() is None:
                        child.kill()
                    child.communicate()

    # Bind succeeded but a listener setup error must release the socket it acquired.
    def test_listener_setup_failure_releases_bound_socket(self):
        control = SimpleNamespace(engine=SimpleNamespace(c=self.config))
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.addCleanup(listener.close)
        with (
            patch("core.administration.socket.socket", return_value=listener),
            patch(
                "core.administration.os.chmod",
                side_effect=OSError("simulated listener setup failure"),
            ),
        ):
            with self.assertRaisesRegex(OSError, "simulated listener setup failure"):
                administration.LocalServer(control, None)
        self.assertEqual(listener.fileno(), -1)
        self.assertFalse((self.folder / "admin.sock").exists())


if __name__ == "__main__":
    unittest.main()
