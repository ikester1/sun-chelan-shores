"""Check the Windows host contract without starting a desktop app or using installed state."""

from contextlib import nullcontext
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from targets.simulator.windows import launch, runtime, storage


class WindowsLauncherTests(unittest.TestCase):
    def setUp(self):
        """Keep the launcher's process globals and instance files private to each test."""
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.data = Path(directory.name).resolve()
        self.control = self.data / "instance.json"
        self.url = "http://127.0.0.1:19080"
        self.record = {"url": self.url, "token": "private-test-token"}
        self.replace(patch.dict(os.environ, LOCALAPPDATA=str(self.data)))
        self.replace(patch.object(launch, "DATA", None, create=True))
        self.replace(patch.object(launch, "sys", SimpleNamespace(platform="win32")))
        self.replace(patch.object(launch, "os"))
        self.lock = self.replace(patch.object(storage, "lock_file", return_value=nullcontext()))
        self.sleep = self.replace(patch.object(launch, "time", Mock())).sleep
        self.open = self.replace(patch.object(launch, "open_simulator"))
        self.backend = self.replace(patch("targets.simulator.interactive_pair.run"))

    def replace(self, change):
        """Restore a substituted host dependency even if startup fails."""
        self.addCleanup(change.stop)
        return change.start()

    def start(self, *options):
        """Use the installed program's command-line entry point and explicit test folder."""
        args = ["launch.py", "--data-dir", str(self.data), *options]
        with patch("sys.argv", args):
            return launch.main()

    def test_both_stations_must_be_ready(self):
        """An unavailable peer defers opening, and shutdown cancels a pending open."""
        peer = "http://127.0.0.1:19081"
        stop = Mock()
        stop.wait.return_value = False
        with patch("urllib.request.urlopen") as get:
            get.side_effect = [BytesIO(b"{}"), OSError(), BytesIO(b"{}"), BytesIO(b"{}")]
            launch.open_when_ready(self.url, peer, stop, "simulator")
            self.assertEqual(
                [call.args[0] for call in get.call_args_list],
                [base + "/api/simulation-control" for base in (self.url, peer) * 2],
            )
            stop.wait.return_value = True
            launch.open_when_ready(self.url, peer, stop)
            self.open.assert_called_once_with(self.url, "simulator")

    def test_backend_lifetime(self):
        """Advertise the owned pair until shutdown and remove its file even on failure."""
        with (
            patch.object(runtime, "ports", return_value=(19080, 19081)),
            patch.object(storage, "replace_durable", side_effect=Path.write_text),
            patch.object(launch, "threading") as threads,
        ):

            def run(paths, *, stop_event, handler_factory, on_stop):
                """Inspect the live and stopping records while the launcher owns its lock."""
                self.assertEqual(len(paths), 2)
                record = json.loads(self.control.read_text())
                self.assertEqual(record["url"], self.url)
                self.assertTrue(record["token"])
                self.assertNotIn("stopping", record)
                on_stop()
                self.assertEqual(json.loads(self.control.read_text()), dict(record, stopping=True))
                raise RuntimeError("backend unavailable")

            self.backend.side_effect = run
            with self.assertRaisesRegex(RuntimeError, "backend unavailable"):
                self.start("--page", "simulator")
            launch.sys.stdout.close()
            self.assertFalse(self.control.exists())
            thread = threads.Thread.call_args.kwargs
            self.assertIs(thread["target"], launch.open_when_ready)
            self.assertEqual(thread["args"][:2], (self.url, "http://127.0.0.1:19081"))
            self.assertEqual(thread["args"][-1], "simulator")
            threads.Thread.return_value.start.assert_called_once()

    def test_second_launch_reuses_owner(self):
        """A second shortcut can open the existing pair but never starts a second backend."""
        self.lock.side_effect = BlockingIOError
        self.control.write_text(json.dumps(self.record))
        self.assertEqual(self.start("--page", "simulator"), 0)
        self.assertEqual(self.start("--no-browser"), 0)
        self.open.assert_called_once_with(self.url, "simulator")
        self.backend.assert_not_called()
        self.assertEqual(json.loads(self.control.read_text()), self.record)

    def test_busy_shutdown_is_bounded(self):
        """Do not reuse a closing pair or remove an instance still owned by another process."""
        self.lock.side_effect = BlockingIOError
        self.control.write_text(json.dumps(dict(self.record, stopping=True)))
        with self.assertRaisesRegex(RuntimeError, "still closing"):
            self.start()
        self.assertEqual(self.sleep.call_count, 100)
        self.open.assert_not_called()
        self.backend.assert_not_called()
        self.assertTrue(self.control.exists())

    def test_stop_waits_for_ownership(self):
        """A dropped HTTP response can mean the pair exited during the request."""
        self.control.write_text(json.dumps(self.record))
        self.lock.side_effect = [BlockingIOError, nullcontext()]
        with patch("urllib.request.urlopen", side_effect=OSError) as post:
            self.assertEqual(self.start("--stop"), 0)
        request = post.call_args.args[0]
        self.assertEqual(request.full_url, self.url + "/api/windows-exit")
        self.assertEqual(json.loads(request.data), {"token": self.record["token"]})
        self.sleep.assert_called_once_with(0.1)
        self.backend.assert_not_called()

    def test_stop_acknowledgement_alone_does_not_release_the_lock(self):
        """A successful exit request cannot substitute for actual owner shutdown."""
        self.control.write_text(json.dumps(self.record))
        self.lock.side_effect = BlockingIOError
        with patch("urllib.request.urlopen", return_value=BytesIO(b"{}")):
            with self.assertRaisesRegex(RuntimeError, "still closing"):
                self.start("--stop")
        self.assertEqual(self.sleep.call_count, 100)
        self.assertTrue(self.control.exists())

    def test_unattended_failures_never_open_dialogs(self):
        """Show a startup error to an interactive user only."""
        with patch.object(launch.ctypes, "windll", create=True) as dll:
            launch.sys.argv = ["launch.py", "--no-browser"]
            launch._show_startup_error(OSError("startup failed"))
            dll.user32.MessageBoxW.assert_not_called()
            launch.sys.argv = ["launch.py"]
            launch._show_startup_error(OSError("startup failed"))
            self.assertIn("startup failed", dll.user32.MessageBoxW.call_args.args[1])

    def test_guide_and_idle_stop_need_no_backend(self):
        """Both guide shortcuts work without a running pair or an instance token."""
        for option, name in (("hoa", "hoa-system-operating-manual"), ("monitor", "monitor_guide")):
            self.assertEqual(self.start("--guide", option), 0)
            launch.os.startfile.assert_called_with(launch.ROOT / "docs/guides" / (name + ".pdf"))
        self.assertEqual(self.start("--stop"), 0)
        self.lock.assert_not_called()
        self.backend.assert_not_called()


class WindowsHostTests(unittest.TestCase):
    def test_private_storage_limits_and_durability(self):
        """Keep bounded scratch reports separate from durable settings and counters."""
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(storage, "replace_bytes") as replace,
        ):
            root = Path(directory).resolve()
            scratch = storage.require_ram_filesystem(root / "scratch")
            self.assertTrue(scratch.is_dir())
            report = scratch / "status"
            with self.assertRaises(ValueError):
                storage.write_text_report(report, "é", 1)
            replace.assert_not_called()
            storage.write_text_report(report, "é", 2)
            replace.assert_called_once_with(report, "é".encode(), durable=False)
            storage.replace_durable(root / "settings", "saved")
            replace.assert_called_with(root / "settings", b"saved")
            counter = root / "meters" / "snapshot"
            storage.write_fixed_snapshot(counter, b"counter")
            self.assertTrue(counter.parent.is_dir())
            replace.assert_called_with(counter, b"counter")

    def test_browser_helper_fallback(self):
        """Keep the requested page when the native browser helper times out."""
        url = "http://127.0.0.1:19080"
        with (
            patch.object(subprocess, "CREATE_NO_WINDOW", 0, create=True),
            patch("subprocess.run", side_effect=subprocess.TimeoutExpired("launcher", 15)),
            patch("webbrowser.open_new") as opened,
        ):
            launch.open_simulator(url, "simulator")
            opened.assert_called_once_with(url + "/simulator")

    def test_ports_release_half_pair(self):
        """Skip an occupied second port and release all probes, including successful ones."""
        probes = [Mock() for _ in range(4)]
        probes[1].bind.side_effect = OSError
        with patch.object(runtime.socket, "socket", side_effect=probes):
            self.assertEqual(runtime.ports(), (18090, 18091))
        for probe in probes:
            probe.close.assert_called_once()

    def test_shutdown_authorization(self):
        """Only the local owner with a valid token can signal shutdown."""
        stop = threading.Event()
        handler = runtime.handler_factory(None, None, stop, "test-token")(object)()
        handler.path = "/api/windows-exit"
        handler.server = SimpleNamespace(server_port=19080)
        handler.send_body = Mock()
        local = "127.0.0.1:19080"
        valid = b'{"token":"test-token"}'
        with patch("targets.simulator.adapter.PAIR_CLOCK", None):
            for host, origin, data, status in (
                ("localhost:19081", None, valid, 403),
                (local, "http://localhost:19081", valid, 403),
                (local, None, b"", 400),
                (local, None, b"{", 400),
                (local, None, b'{"token":"different"}', 403),
                (local, "http://" + local, valid, 200),
            ):
                with self.subTest(host=host, origin=origin, data=data):
                    handler.headers = {"Host": host, "Content-Length": str(len(data))}
                    if origin:
                        handler.headers["Origin"] = origin
                    handler.rfile = BytesIO(data)
                    handler.do_POST()
                    if status == 200:
                        handler.send_body.assert_called_once_with("{}")
                    else:
                        handler.send_body.assert_called_once_with("{}", status)
                    handler.send_body.reset_mock()
                    self.assertEqual(stop.is_set(), status == 200)
