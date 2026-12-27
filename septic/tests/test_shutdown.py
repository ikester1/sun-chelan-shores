"""Signal-safe stop requests, nested shutdown budgets and supervised listeners."""

import json
import os
from pathlib import Path
import signal
import socket
import sys
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from core import shutdown
from core.shutdown import SignalStop

ROOT = Path(__file__).resolve().parents[1]


class SignalStopTests(unittest.TestCase):
    # The handler itself only records the request; ordinary code forwards it.
    def test_handler_only_sets_flag(self):
        stop = SignalStop()
        stop._handle(signal.SIGTERM, None)
        self.assertTrue(stop.signalled)
        self.assertFalse(stop._event.is_set())
        self.assertIsNone(stop.requested_at)
        self.assertTrue(stop.is_set())
        self.assertTrue(stop._event.is_set())

    # Later workers observing the same signal cannot renew the shutdown budget.
    def test_stop_timestamp_is_first_observation(self):
        stop = SignalStop()
        stop._handle(signal.SIGTERM, None)
        with patch("core.shutdown._monotonic", return_value=10.0):
            self.assertTrue(stop.is_set())
        with patch("core.shutdown._monotonic", return_value=20.0):
            stop.set()
        self.assertEqual(stop.requested_at, 10.0)

    # A wait notices a handler request within one slice, without any wake-up call.
    def test_wait_notices_request(self):
        stop = SignalStop(slice_seconds=0.02)
        threading.Timer(0.05, stop._handle, (signal.SIGTERM, None)).start()
        began = time.monotonic()
        self.assertTrue(stop.wait(5))
        self.assertLess(time.monotonic() - began, 1)

    def test_wait_times_out_and_set_wakes(self):
        stop = SignalStop(slice_seconds=0.02)
        self.assertFalse(stop.wait(0.05))
        threading.Timer(0.05, stop.set).start()
        self.assertTrue(stop.wait(5))

    # A real SIGTERM delivered to this process while waiting ends the wait.
    def test_real_signal_while_waiting(self):
        previous = signal.getsignal(signal.SIGTERM)
        self.addCleanup(signal.signal, signal.SIGTERM, previous)
        stop = SignalStop(slice_seconds=0.02).install(signals=(signal.SIGTERM,))
        threading.Timer(0.05, os.kill, (os.getpid(), signal.SIGTERM)).start()
        began = time.monotonic()
        self.assertTrue(stop.wait(5))
        self.assertLess(time.monotonic() - began, 1)

    # Long-running entry points must not set an Event from a signal handler.
    def test_entry_points_use_signal_stop(self):
        for name in (
            "core/monitor_service.py",
            "targets/simulator/adapter.py",
            "targets/simulator/interactive_pair.py",
        ):
            source = (ROOT / name).read_text(encoding="utf-8")
            self.assertNotIn("signal.signal(", source, name)
            self.assertIn("SignalStop", source, name)


class BudgetTests(unittest.TestCase):
    # Each waiter outlasts the one it waits for.
    def test_budgets_nest(self):
        self.assertGreater(
            shutdown.CHILD_STOP_SECONDS,
            shutdown.MONITOR_READER_STOP_SECONDS
            + shutdown.MONITOR_SHUTDOWN_SECONDS
            + shutdown.MONITOR_FINAL_WRITE_SECONDS,
        )
        self.assertGreater(
            shutdown.STOP_SERVICE_SECONDS,
            shutdown.SUPERVISOR_POLL_SECONDS + shutdown.CHILD_STOP_SECONDS + shutdown.REAP_SECONDS,
        )


class SupervisedListenerTests(unittest.TestCase):
    # A target startup error closes acquired listeners and leaves both leases reusable.
    @unittest.skipUnless(Path("/dev/shm").is_dir(), "needs a RAM filesystem")
    def test_monitor_startup_error_unwinds_listeners_and_leases(self):
        from core import monitor_service
        from core.configuration import load
        from core.storage import lock_file

        with tempfile.TemporaryDirectory(dir="/dev/shm") as folder:
            runtime = Path(folder)
            counters = runtime / "counters"
            path = runtime / "config.json"
            config = load(ROOT / "targets/simulator/config.json")
            config.update(
                volatile_directory=folder,
                subscriptions_file=str(runtime / "phones"),
                counter_snapshot_directory=str(counters),
            )
            path.write_text(json.dumps(config))
            with (
                patch.dict(os.environ, {"SEPTIC_SIMULATOR_HOSTED": "1"}),
                patch.object(sys, "argv", ["core.monitor_service", "--config", str(path)]),
                patch.object(SignalStop, "install", lambda stop: stop),
                patch.object(monitor_service, "LocalServer") as listener,
                patch("targets.simulator.adapter.start", side_effect=RuntimeError("target failed")),
                patch("core.monitoring_engine.Engine.checkpoint_counters") as checkpoint,
            ):
                listener.return_value.close.return_value = True
                with self.assertRaisesRegex(RuntimeError, "target failed"):
                    monitor_service.main()
                listener.return_value.stop_accepting.assert_called_once_with()
                listener.return_value.close.assert_called_once()
                checkpoint.assert_not_called()
            with (
                lock_file(runtime / "monitor.lock", blocking=False),
                lock_file(counters / "owner.lock", blocking=False),
            ):
                self.assertTrue((runtime / "monitor.lock").is_file())

    # Local administration requests hold their own stall slot only while handled.
    def test_local_request_arms_its_slot(self):
        from core.administration import LocalServer
        from core.stall_watch import ADMIN_REQUESTS, HOOK_REQUESTS

        calls = []
        armed_during = []
        watch = SimpleNamespace(
            arm=lambda slot: calls.append(("arm", slot)),
            finish=lambda slot: calls.append(("finish", slot)),
        )

        def handle(action, data, token):
            armed_during.append(list(calls))
            return {"handled": action}

        parent = "/dev/shm" if Path("/dev/shm").is_dir() else None
        with tempfile.TemporaryDirectory(dir=parent) as folder:
            engine = SimpleNamespace(
                c={"volatile_directory": folder, "target": "simulator"}, deadlines=watch
            )
            control = SimpleNamespace(engine=engine, handle=handle, end_test=lambda announce: None)
            server = LocalServer(control, SimpleNamespace())
            try:
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
                    client.settimeout(5)
                    client.connect(str(server.path))
                    client.sendall(json.dumps({"action": "state"}).encode() + b"\n")
                    reply = client.makefile().readline()
                self.assertEqual(json.loads(reply), {"handled": "state"})
                deadline = time.monotonic() + 2
                while ("finish", ADMIN_REQUESTS) not in calls and time.monotonic() < deadline:
                    time.sleep(0.01)
            finally:
                server.close()
        self.assertEqual(armed_during, [[("arm", ADMIN_REQUESTS)]])
        self.assertEqual(calls, [("arm", ADMIN_REQUESTS), ("finish", ADMIN_REQUESTS)])
        self.assertNotEqual(ADMIN_REQUESTS, HOOK_REQUESTS)

    # The visitor listener loop runs through the monitor's worker supervision.
    def test_local_wifi_runs_through_run_worker(self):
        from targets.advantech.local_wifi import start_listener

        fake = SimpleNamespace(timeout=0, server_close=lambda: None)
        run_worker = object()
        with (
            patch("targets.advantech.local_wifi.HTTPServer", return_value=fake),
            patch("targets.advantech.local_wifi.Thread") as thread,
        ):
            start_listener({}, "192.168.1.1", run_worker)
        kwargs = thread.call_args.kwargs
        self.assertIs(kwargs["target"], run_worker)
        self.assertEqual(kwargs["args"][0], "local-wifi")
        self.assertTrue(callable(kwargs["args"][1]))

    # A listener whose worker cannot start must release its already-bound HTTP socket.
    def test_local_wifi_closes_socket_when_thread_start_fails(self):
        from targets.advantech.local_wifi import start_listener

        with (
            patch("targets.advantech.local_wifi.HTTPServer") as server,
            patch("targets.advantech.local_wifi.Thread") as thread,
        ):
            thread.return_value.start.side_effect = RuntimeError("no worker")
            with self.assertRaisesRegex(RuntimeError, "no worker"):
                start_listener({}, "192.168.1.1")
        server.return_value.server_close.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
