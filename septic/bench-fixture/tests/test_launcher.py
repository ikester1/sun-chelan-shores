"""Exercise real fixture commands on private tmux sockets, never the owner's session."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
from threading import Barrier
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from pathlib import Path
import pty
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from tools import launcher, pico_trial

HERE = Path(__file__).resolve().parents[1]


class TrialLaunchTests(unittest.TestCase):
    def test_trial_identity(self):
        """Use the station name for launch and reconnect even after copying the last file."""
        files = {"zones.txt": b"UTC 0", "revision.txt": b"test"}
        with (
            tempfile.TemporaryDirectory() as root,
            patch("tools.build_appliance.bundle", return_value=files) as build,
            patch.object(pico_trial, "command", return_value=["micropython", "main.py"]),
            patch.object(pico_trial.subprocess, "run") as run,
        ):
            run.return_value.stdout = "sandfilter ready at http://localhost:8093/"
            pico_trial.start_trial(launcher.tmux, Path(root), "sandfilter", 8093)
            build.assert_called_once_with()
            self.assertEqual(
                json.loads((Path(root) / "appliance/role.json").read_text()), "sandfilter"
            )
            launch, probe = run.call_args_list
            self.assertIn("sandfilter", launch.args[0])
            self.assertIn("=sandfilter:0.0", probe.args[0])


class ShutdownTests(unittest.TestCase):
    def test_confirm_exit_after_interrupted_probe(self):
        """A transient tmux reply alone neither fails a stop nor permits a replacement."""
        for message in ("server exited unexpectedly", "no current target"):
            with self.subTest(message=message), patch.object(launcher.subprocess, "run") as send:
                with patch.object(
                    launcher, "running", side_effect=[RuntimeError(message), True, False]
                ) as probe:
                    launcher.stop()
                self.assertEqual(probe.call_count, 3)
                send.assert_called_once()

    def test_persistent_failure_prevents_replacement(self):
        """A lost connection must not count as proof that the existing station stopped."""
        with (
            patch.object(launcher.subprocess, "run"),
            patch.object(launcher, "running", side_effect=RuntimeError("cannot verify session")),
            patch.object(launcher.time, "monotonic", side_effect=[0, 6]),
        ):
            with self.assertRaisesRegex(RuntimeError, "cannot verify session"):
                launcher.stop()


@unittest.skipUnless(shutil.which("tmux"), "The detached fixture requires tmux")
class FixtureLaunchTests(unittest.TestCase):
    def checkout(self, name):
        """Give a copy of the commands a private runtime directory and the real console."""
        temp = tempfile.TemporaryDirectory(prefix=name)
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        fixture = root / "bench-fixture"
        (fixture / "tools").mkdir(parents=True)
        for cmd in ("start_fixture", "stop_fixture"):
            shutil.copy2(HERE.parent / cmd, root / cmd)
        shutil.copy2(HERE / "tools/launcher.py", fixture / "tools")
        (fixture / "fixture").symlink_to(HERE / "fixture", target_is_directory=True)
        self.addCleanup(self.invoke, root, "stop_fixture")
        return root

    def invoke(self, root, tool, *args, expected=0):
        """Require the documented process status and surface launch errors in a failure."""
        if tool == "start_fixture":
            args = (*args, "--port", "0")
        result = subprocess.run(
            [str(root / tool), *args], cwd=root, capture_output=True, text=True, timeout=25
        )
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result.stdout

    def console(self, root, *args):
        """Drive only the test console through its private terminal."""
        return subprocess.check_output(
            ["tmux", "-S", str(root / ".local/fixture/console"), *args], text=True, timeout=5
        )

    def test_browser_race(self):
        """Race two tabs off one snapshot. A stale or foreign edit must never reach the station."""
        root = self.checkout("browser")
        result = self.invoke(root, "start_fixture", "--non-interactive")
        url = next(line for line in result.splitlines() if line.startswith("http://"))
        with urlopen(url + "api/state", timeout=4) as response:
            initial = json.load(response)
        self.assertEqual(initial["mode"], "standby")
        gate = Barrier(2)

        def change(mode, origin=None):
            """Use the original revision for all attempts, including one after reconnection."""
            req = Request(
                url + "api/control",
                json.dumps(dict(op="mode", mode=mode, revision=initial["revision"])).encode(),
                {"Origin": origin or url.rstrip("/"), "Content-Type": "application/json"},
            )
            if not origin:
                gate.wait(timeout=3)
            try:
                with urlopen(req, timeout=5) as response:
                    return response.status
            except HTTPError as error:
                error.close()
                return error.code

        self.assertEqual(change("normal", "http://example.invalid"), 403)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(change, ["exercise", "normal"]))
        self.assertEqual(sorted(results), [200, 409])
        with urlopen(url + "api/history", timeout=4) as response:
            data = json.load(response)
        self.assertEqual(data["state"]["mode"], ["exercise", "normal"][results.index(200)])
        self.assertEqual(len([e for e in data["events"] if e["kind"] == "Station"]), 2)

    def test_lifecycle(self):
        """Duplicate starts preserve faults, replacement resets and stop leaves a peer intact."""
        root = self.checkout("fixture")
        peer = self.checkout("peer")
        for folder in (root, peer):
            self.assertIn("STARTED:", self.invoke(folder, "start_fixture", "--non-interactive"))
        self.assertIn("detach to keep", self.console(root, "show-options", "-v", "status-right"))
        self.console(root, "send-keys", "fail pump1 no_start", "Enter", "status", "Enter")
        result = self.invoke(root, "start_fixture", "--non-interactive", expected=2)
        self.assertIn("APPROVAL_REQUIRED:", result)
        deadline = time.monotonic() + 3
        while "Fixture faults: pump1 no_start" not in self.console(root, "capture-pane", "-p"):
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.05)
        self.assertIn(
            "seed 57",
            self.invoke(root, "start_fixture", "--non-interactive", "--replace", "--seed", "57"),
        )
        pane = self.console(root, "capture-pane", "-p")
        self.assertIn("+0s  standby", pane)
        self.assertNotIn("Fixture faults: pump1 no_start", pane)
        self.assertTrue(self.invoke(root, "stop_fixture").startswith("STOPPED:"))
        self.assertIn("ALREADY_STOPPED:", self.invoke(root, "stop_fixture"))
        self.assertIn("Lakeside>", self.console(peer, "capture-pane", "-p"))

    def test_realtime_detached(self):
        """Verify a missed start and automatic repair before any client reconnects."""
        root = self.checkout("live")
        self.invoke(root, "start_fixture", "--non-interactive")
        self.console(
            root,
            "send-keys",
            "exercise",
            "Enter",
            "advance 6m",
            "Enter",
            "fail pump1 no_start 7s",
            "Enter",
        )
        deadline = time.monotonic() + 13
        while True:
            pane = self.console(root, "capture-pane", "-p", "-S", "-50")
            if "DAS=0x14C" in pane and "DAS=0x15C" in pane.split("DAS=0x14C")[-1]:
                break
            self.assertLess(time.monotonic(), deadline, pane)
            time.sleep(0.1)
        self.assertIn("exercise  realtime", pane)
        self.assertNotIn("TEST SMS:", pane)
        self.assertEqual(
            self.console(root, "display-message", "-p", "#{session_attached}").strip(), "0"
        )

    def test_manual_detach(self):
        """Manual time preserves a fault's exact remaining duration when reattaching."""
        root = self.checkout("detach")
        self.invoke(root, "start_fixture", "--non-interactive")
        master, slave = pty.openpty()
        self.addCleanup(os.close, slave)
        self.addCleanup(os.close, master)
        for commands in (
            "manual\nexercise\nadvance 6m\nfail pump1 no_start 15s\nadvance 5s\ndetach\n",
            "status\ndetach\n",
        ):
            client = subprocess.Popen(
                ["./start_fixture"],
                cwd=root,
                stdin=slave,
                stdout=slave,
                stderr=slave,
                env={**os.environ, "TERM": "xterm"},
            )
            try:
                deadline = time.monotonic() + 5
                while (
                    self.console(root, "display-message", "-p", "#{session_attached}").strip()
                    != "1"
                ):
                    self.assertIsNone(client.poll())
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(0.05)
                os.write(master, commands.encode())
                self.assertEqual(client.wait(timeout=5), 0)
            finally:
                if client.poll() is None:
                    client.terminate()
                    client.wait(timeout=5)
        pane = self.console(root, "capture-pane", "-p", "-S", "-50")
        self.assertIn("Fixture faults: pump1 no_start (10s left)", pane)
        self.assertIn("exercise  manual", pane)
        self.assertIn("DAS=0x14C", pane)
