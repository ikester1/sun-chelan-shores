"""Real simulator-child power cycles using private files and no real SMS or hardware."""

import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
from core.configuration import load
from core.monitoring_engine import Engine
from targets.simulator.adapter import SimulatorHost
from targets.simulator.simulate import simulation_action, scenario_record


class SimulatorPowerTests(unittest.TestCase):
    # Build a private installation and a durable meter baseline before starting any child.
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir="/dev/shm")
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.path = self.folder / "config.json"
        self.inputs = self.folder / "inputs.json"
        self.config = load("targets/simulator/config.json")
        self.config.update(
            station_role="standalone",
            partner={"number": ""},
            simulator_partner_port=None,
            simulator_peer_number="",
        )
        self.config.update(
            volatile_directory=str(self.folder / "ram"),
            subscriptions_file=str(self.folder / "phones"),
            counter_snapshot_directory=str(self.folder / "counters"),
            recipients=[],
            reader_command=[
                sys.executable,
                "-m",
                "core.panel_input_reader",
                "--config",
                str(self.path),
            ],
        )
        self.config["reader"]["input_file"] = str(self.inputs)
        (self.folder / "ram").mkdir()
        self.path.write_text(json.dumps(self.config))
        self.inputs.write_text(json.dumps(scenario_record("normal")))
        engine = Engine(self.config)
        engine.subscriptions.command("2065550101", "SUBSCRIBE Pat")
        engine.subscriptions.command("2065550101", "UPDATES ON")
        engine.s["pumps"]["pump1"].update(starts=7, observed_runtime_seconds=100)
        engine.checkpoint_counters(shutdown=True)
        self.host = SimulatorHost(self.path)
        self.addCleanup(self.host.close)

    # A second launch must leave the owning run's fault settings and input file alone.
    def test_contending_host_cannot_reset_link(self):
        from core.storage import lock_file
        from core.monitor_service import main
        from unittest.mock import patch

        ram = self.folder / "ram"
        fault = ram / "simulated-link-down"
        fault.touch()
        self.inputs.unlink()
        with (
            lock_file(ram / "simulator-host.lock"),
            patch.object(sys, "argv", ["monitor", "--config", str(self.path)]),
            self.assertRaises(BlockingIOError),
        ):
            main()
        self.assertTrue(fault.exists())
        self.assertFalse(self.inputs.exists())

    # Hold a reader across power removal and verify the view retires as one unit.
    def test_power_cut_waits_for_cached_view_reader(self):
        from concurrent.futures import ThreadPoolExecutor
        from contextlib import contextmanager
        import threading

        host = self.host
        host.state = {"status": {"quality": "good"}}
        host.events = ["before"]
        host.seen.add(7)
        entered = threading.Event()
        lock = host.lock

        # Observe the writer reaching the existing state lock, without relying on a sleep.
        @contextmanager
        def acquire():
            entered.set()
            with lock:
                yield

        host.lock = acquire()
        with ThreadPoolExecutor(1) as pool:
            with lock:
                cut = pool.submit(host.cut_power)
                self.assertTrue(entered.wait(3))
                self.assertIsNotNone(host.state)
                self.assertEqual(host.events, ["before"])
                self.assertEqual(host.seen, {7})
            cut.result(timeout=3)
        self.assertIsNone(host.state)
        self.assertEqual(host.events, [])
        self.assertFalse(host.seen)

    # The same incoming IPC and sender trigger a full simulated modem boot, never the host OS.
    def test_confirmed_reboot_exits_child_and_restores_durable_state(self):
        from core.subscriptions import from_config

        store = from_config(self.config)
        store.set_administrator("+12065550101", True)
        self.until(lambda: self.host.snapshot().get("quality") == "good")
        child = self.host.child
        reply = self.host.submit("+12065550101", "REBOOT").result(timeout=3)
        import re

        code = re.search(r"REBOOT CONFIRM (\d{6})", reply).group(1)
        self.host.submit("+12065550101", "REBOOT CONFIRM " + code).result(timeout=3)
        deadline = time.monotonic() + 12
        while child.poll() is None and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertEqual(child.poll(), 85)
        self.host.tick()
        self.assertIsNone(self.host.child)
        self.assertIsNone(self.host.device_boot_mono)
        self.assertGreater(self.host.next_start, time.monotonic() + 50)
        self.host.next_start = 0
        self.until(lambda: self.host.snapshot().get("quality") == "good")
        self.assertNotEqual(self.host.child.pid, child.pid)
        self.assertEqual(self.host.snapshot()["pumps"]["pump1"]["starts"], 7)
        self.assertTrue(from_config(self.config).administrator_info("+12065550101")[1])

    # Drive the host until a bounded observable condition holds, not an arbitrary delay.
    def until(self, condition, timeout=12):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.host.tick()
            if condition():
                return
            time.sleep(0.05)
        self.fail("Timed out waiting for simulated monitor state: " + repr(self.host.snapshot()))

    # Hash both durable generations; OFF must not act like graceful shutdown/checkpoint.
    def snapshots(self):
        return {p.name: p.read_bytes() for p in (self.folder / "counters").glob("counters-*.txt")}

    # Real process death discards unsaved cycles, reloads saved meters, and retains subscriptions/texts.
    def test_off_is_power_cut_and_restart_restores_only_saved_totals(self):
        self.until(lambda: self.host.snapshot().get("quality") == "good")
        first = self.host.snapshot()["session_started"]
        future = self.host.submit("2065550101", "STATUS DETAILS")
        self.until(lambda: future.done())
        self.until(lambda: bool(self.host.phone_snapshot()["messages"]))
        before = self.snapshots()
        self.assertTrue(before)
        simulation_action(self.inputs, scenario="lead")
        self.until(
            lambda: self.host.snapshot().get("pumps", {}).get("pump1", {}).get("starts") == 8
        )
        simulation_action(self.inputs, breaker="OFF")
        self.host.tick()
        self.assertIsNone(self.host.child)
        self.assertEqual(self.snapshots(), before)
        self.assertEqual(self.host.snapshot()["quality"], "off")
        self.assertTrue(self.host.phone_snapshot()["messages"])
        with self.assertRaisesRegex(ValueError, "powered OFF"):
            self.host.submit("2065550101", "STATUS")
        simulation_action(self.inputs, breaker="ON")
        self.until(lambda: self.host.snapshot().get("quality") == "good")
        restored = self.host.snapshot()
        self.assertNotEqual(restored["session_started"], first)
        self.assertEqual(restored["pumps"]["pump1"]["starts"], 7)
        self.assertEqual(restored["pumps"]["pump1"]["observed_runtime_seconds"], 100)
        self.assertIn("+12065550101", self.host.admin("state")["subscribers"])

    # Loss of monitor power is independent of the acquisition fault.
    def test_breaker_works_during_acquisition_fault(self):
        simulation_action(self.inputs, scenario="fault")
        self.assertEqual(self.host.position(), "ON")
        simulation_action(self.inputs, breaker="OFF")
        self.host.tick()
        self.assertEqual(self.host.web_admin("state")["status"]["quality"], "off")
        simulation_action(self.inputs, breaker="ON")
        simulation_action(self.inputs, scenario="normal")
        self.assertEqual(self.host.position(), "ON")
        self.until(lambda: self.host.state and self.host.state["status"]["quality"] == "good")
        with self.assertRaises(ValueError):
            self.host.web_admin("service_send", {"message": "missing token"})

    # Device-wide traffic and uptime survive a monitor crash, but reset on actual power removal.
    def test_device_counters_follow_power_not_monitor_restart(self):
        self.until(lambda: self.host.snapshot().get("quality") == "good")
        self.host.outside_traffic({"sent": 123, "received": 45})
        before = json.loads(self.host.sms_stats_path.read_text())
        self.assertGreaterEqual(before["sent"], 123)
        self.assertEqual(before["received"], 45)
        boot = self.host.device_boot_mono
        self.host.child.kill()
        self.host.child.wait()
        self.until(lambda: self.host.snapshot().get("quality") == "good")
        after = json.loads(self.host.sms_stats_path.read_text())
        self.assertEqual(self.host.device_boot_mono, boot)
        self.assertEqual(after["boot_id"], before["boot_id"])
        self.assertGreaterEqual(after["sent"], before["sent"])
        self.assertEqual(after["received"], 45)
        simulation_action(self.inputs, breaker="OFF")
        self.host.tick()
        self.assertFalse(self.host.sms_stats_path.exists())
        simulation_action(self.inputs, breaker="ON")
        self.until(lambda: self.host.snapshot().get("quality") == "good")
        after = json.loads(self.host.sms_stats_path.read_text())
        self.assertNotEqual(after["boot_id"], before["boot_id"])
        self.assertEqual(after["received"], 0)
        self.assertLess(after["sent"], 123)

    # Exercise host liveness writes while the real child continues publishing its own health.
    def test_host_and_monitor_health_have_independent_writers(self):
        self.until(lambda: self.host.snapshot().get("quality") == "good")
        first = self.host.state["last_acquisition"]["monotonic"]

        # Publish on every host tick until the child's next acquisition proves continued operation.
        def progressed():
            self.host.publish_health()
            return self.host.state["last_acquisition"]["monotonic"] > first

        self.until(progressed)
        ram = self.folder / "ram"
        self.assertTrue((ram / "health.json").exists())
        self.assertTrue((ram / "simulator-host-health.json").exists())
        self.assertIn("monotonic", json.loads((ram / "health.json").read_text()))
        self.assertIn("monotonic", json.loads((ram / "simulator-host-health.json").read_text()))
        self.assertIsNone(self.host.child.poll())

    # Run the real hosted service with a controllable outbound call and incoming fault.
    def test_threaded_service_keeps_polling_and_recovers_worker_exit(self):
        import os
        import signal
        import subprocess
        from unittest.mock import patch

        original = subprocess.Popen
        entered = self.folder / "send-entered"
        fail_worker = self.folder / "fail-worker"
        log = self.folder / "child.log"
        bootstrap = """
import os, sys
from pathlib import Path
from unittest.mock import patch
from core import monitor_service, system_information
from core.monitoring_engine import Engine

folder = Path(os.environ['THREADED_TEST_FOLDER'])
receive = Engine.receive_sms

def process(engine, sender, message, installation=None):
    if message == 'FAULT':
        raise ValueError('private exception details')
    return receive(engine, sender, message, installation)

def send(transport, *args):
    (folder/'send-entered').touch()
    while not system_information.command_stop.wait(.02):
        if (folder/'fail-worker').exists():
            raise SystemExit(44)
    raise InterruptedError('Monitor stopped')

with patch.object(Engine, 'receive_sms', process), patch('targets.simulator.adapter.Transport.send', send):
    monitor_service.main()
"""

        def launch(command, **options):
            if command[1:3] != ["-m", "core.monitor_service"]:
                return original(command, **options)
            options["env"]["THREADED_TEST_FOLDER"] = str(self.folder)
            with log.open("ab") as stderr:
                return original(
                    [sys.executable, "-c", bootstrap, *command[3:]], stderr=stderr, **options
                )

        with patch.object(subprocess, "Popen", side_effect=launch):
            self.until(lambda: self.host.snapshot().get("quality") == "good")
            self.host.submit("+12065550101", "HELP").result(timeout=3)
            self.until(entered.exists)
            first = self.host.state["last_acquisition"]["monotonic"]
            accepted = self.host.admin(
                "incoming_sms", {"sender": "+12065550101", "message": "FAULT"}
            )
            self.assertTrue(accepted["accepted"])
            self.assertTrue(self.host.submit("+12065550101", "HELP").result(timeout=3))
            self.until(lambda: self.host.state["last_acquisition"]["monotonic"] > first)
            failures = self.host.admin("diagnostics")["sms"]["incoming_processing_failures"]
            self.assertEqual(failures, {"count": 1, "last_category": "handler_exception"})
            self.assertNotIn("private exception details", log.read_text())
            first_child = self.host.child
            fail_worker.touch()
            self.assertEqual(first_child.wait(timeout=6), 1)
            self.assertIn("Monitor worker sms-sender exited: SystemExit", log.read_text())
            fail_worker.unlink()
            entered.unlink()
            self.until(
                lambda: (
                    self.host.child is not None
                    and self.host.child is not first_child
                    and self.host.snapshot().get("quality") == "good"
                )
            )
            self.host.submit("+12065550101", "HELP").result(timeout=3)
            self.until(entered.exists)
            second_child = self.host.child
            os.killpg(second_child.pid, signal.SIGTERM)
            self.assertEqual(second_child.wait(timeout=6), 0)
