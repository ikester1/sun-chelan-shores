"""Approval and single-entry launcher regression checks without touching live backends."""

from contextlib import nullcontext, redirect_stdout
import io
from pathlib import Path
import runpy
import unittest
from unittest.mock import Mock, patch


class LauncherTests(unittest.TestCase):
    # Load the extensionless executable without invoking its command-line entry point.
    def setUp(self):
        self.main = runpy.run_path(str(Path(__file__).resolve().parents[1] / "start_simulator"))[
            "main"
        ]
        self.start, self.stop = Mock(), Mock()

    # Run only mocked launcher decisions, never real process operations.
    def invoke(self, args, existing):
        with (
            patch.dict(
                self.main.__globals__,
                running=lambda: existing,
                start=self.start,
                stop_existing=self.stop,
                lock_file=lambda *a, **k: nullcontext(),
            ),
            patch("sys.argv", ["start_simulator"] + args),
            redirect_stdout(io.StringIO()),
        ):
            return self.main()

    # An existing backend needs explicit approval and must remain untouched otherwise.
    def test_existing_requires_approval(self):
        self.assertEqual(self.invoke(["--non-interactive"], [123]), 2)
        self.start.assert_not_called()
        self.stop.assert_not_called()

    # Approval means stop then start, without a second question.
    def test_approved_replacement(self):
        calls = []
        self.stop.side_effect = lambda p: calls.append("stop")
        self.start.side_effect = lambda: calls.append("start")
        self.assertEqual(self.invoke(["--non-interactive", "--replace"], [123]), 0)
        self.assertEqual(calls, ["stop", "start"])

    # A fresh launch starts once without stopping unrelated processes.
    def test_fresh_start(self):
        self.assertEqual(self.invoke(["--non-interactive"], []), 0)
        self.start.assert_called_once()
        self.stop.assert_not_called()


class StopLauncherTests(unittest.TestCase):
    # Load shared stop operations without stopping any live backend.
    def setUp(self):
        self.module = runpy.run_path(str(Path(__file__).resolve().parents[1] / "stop_simulator"))

    # An idle stop is a successful no-op.
    def test_already_stopped(self):
        fn = self.module["main"]
        stop = Mock()
        with (
            patch.dict(
                fn.__globals__,
                running=lambda: [],
                stop_existing=stop,
                lock_file=lambda *a, **k: nullcontext(),
            ),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(fn([]), 0)
        stop.assert_not_called()

    # Standalone stop verifies exit before reporting success.
    def test_stop_and_verify(self):
        fn = self.module["main"]
        stop = Mock()
        check = Mock(side_effect=[[123], []])
        with (
            patch.dict(
                fn.__globals__,
                running=check,
                stop_existing=stop,
                lock_file=lambda *a, **k: nullcontext(),
            ),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(fn([]), 0)
        stop.assert_called_once_with([123])

    # Process discovery and shutdown affect only a private matching child, not unrelated Python.
    def test_private_process_shutdown(self):
        import subprocess
        import sys
        import tempfile

        with tempfile.TemporaryDirectory(dir="/dev/shm") as td:
            script = Path(td) / "start_simulator"
            script.write_text("import time; time.sleep(60)")
            children = []
            try:
                for args in (
                    [str(script), "--backend"],
                    [str(script), "--paired-configs", "a", "b"],
                    [str(script), "--config", "a"],
                    ["-c", "import time; time.sleep(60)", str(script), "--backend"],
                ):
                    children.append(subprocess.Popen([sys.executable, *args], cwd=td))
                discover = self.module["running"]
                stop = self.module["stop_existing"]
                with patch.dict(discover.__globals__, ROOT=Path(td)):
                    child = children[0]
                    self.assertEqual(discover(), [child.pid])
                    stop([child.pid])
                    self.assertEqual(discover(), [])
                    self.assertTrue(all(proc.poll() is None for proc in children[1:]))
            finally:
                for process in children:
                    if process.poll() is None:
                        process.terminate()
                    process.wait(timeout=5)
