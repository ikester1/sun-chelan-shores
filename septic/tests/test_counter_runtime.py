"""Exercise the real service lifecycle using private inputs and persistent data."""

from core.configuration import load
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from core.counter_snapshots import CounterSnapshots
from core import linux_storage as storage
from targets.simulator.simulate import scenario_record

ROOT = Path(__file__).resolve().parents[1]


class CounterRuntimeTests(unittest.TestCase):
    # Check totals survive service restart and directory has one owner.
    def test_totals_survive_service_restart_and_directory_has_one_owner(self):
        with (
            tempfile.TemporaryDirectory() as temp,
            tempfile.TemporaryDirectory(dir="/dev/shm") as ram,
        ):
            folder = Path(temp)
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            c = load(ROOT / "targets/simulator/config.json")
            c.update(
                station_role="standalone",
                partner={"number": ""},
                simulator_partner_port=None,
                simulator_peer_number="",
            )
            c.update(
                volatile_directory=ram,
                subscriptions_file=str(folder / "subscriptions.txt"),
                counter_snapshot_directory=str(folder / "counters"),
                counter_snapshot_seconds=0.4,
                poll_seconds=0.1,
            )
            c["web"]["port"] = port
            inputs = folder / "inputs.json"
            inputs.write_text(json.dumps(scenario_record("normal")))
            c["reader"]["input_file"] = str(inputs)
            config = folder / "config.json"
            c["reader_command"] = [
                sys.executable,
                "-m",
                "core.panel_input_reader",
                "--config",
                str(config),
            ]
            config.write_text(json.dumps(c))
            processes = []

            # Track both service lifetimes for cleanup if a check fails.
            def start():
                process = subprocess.Popen(
                    [sys.executable, str(ROOT / "start_simulator"), "--config", str(config)],
                    cwd=ROOT,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                )
                processes.append(process)
                return process

            # Allow bounded startup and delivery delays on the private HTTP server.
            def wait_for(predicate, endpoint="status", timeout=6):
                deadline = time.monotonic() + timeout
                while time.monotonic() < deadline:
                    try:
                        with urllib.request.urlopen(
                            f"http://127.0.0.1:{port}/api/{endpoint}", timeout=0.5
                        ) as r:
                            state = json.load(r)
                        if predicate(state):
                            return state
                    except OSError:
                        pass
                    time.sleep(0.03)
                self.fail(f"Timed out waiting for /api/{endpoint}")

            try:
                first = start()
                wait_for(lambda s: s["quality"] == "good")
                req = urllib.request.Request(
                    "http://127.0.0.1:%d/api/simulation" % port,
                    data=json.dumps({"scenario": "lead"}).encode(),
                    headers={"Content-Type": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=2) as r:
                    self.assertEqual(r.status, 200)
                wait_for(
                    lambda s: (
                        s["pumps"]["pump1"]["starts"] == 1
                        and s["pumps"]["pump1"]["observed_runtime_seconds"] >= 0.2
                    )
                )
                # A second RAM directory must not permit sharing the same meters.
                other = load(config)
                other["volatile_directory"] = ram + "/other"
                other_cfg = folder / "other.json"
                other_cfg.write_text(json.dumps(other))
                # Probe the monitor lease directly. A second browser host would compete
                # for the same TCP port and could exit before its child checks the meters.
                second = subprocess.run(
                    [sys.executable, "-m", "core.monitor_service", "--config", str(other_cfg)],
                    cwd=ROOT,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    timeout=4,
                    env={**os.environ, "SEPTIC_SIMULATOR_HOSTED": "1"},
                )
                self.assertNotEqual(second.returncode, 0)
                self.assertIn(
                    b"Another monitor owns this counter snapshot directory", second.stderr
                )
                first.terminate()
                first.wait(timeout=5)
                saved = CounterSnapshots(folder / "counters", storage).totals["pump1"]
                self.assertEqual(saved["starts"], 1)
                # The simulated pump stays ON. A monitor restart must not add a cycle.
                start()
                state = wait_for(lambda s: s["quality"] == "good")
                self.assertEqual(state["pumps"]["pump1"]["starts"], 1)
                self.assertGreaterEqual(
                    state["pumps"]["pump1"]["observed_runtime_seconds"],
                    saved["observed_runtime_seconds"],
                )
                self.assertLess(
                    state["pumps"]["pump1"]["observed_runtime_seconds"]
                    - saved["observed_runtime_seconds"],
                    1,
                )
                self.assertFalse(state["pumps"]["pump1"]["run_start_observed"])
                request = urllib.request.Request(
                    "http://127.0.0.1:%d/api/sms/message" % port,
                    data=json.dumps({"sender": "2065550101", "message": "STATUS DETAILS"}).encode(),
                    headers={"Content-Type": "application/json"},
                )
                with urllib.request.urlopen(request, timeout=2) as response:
                    text = json.load(response)["message"]
                self.assertIn("Regular Pumping", text)
                self.assertIn("Today: once", text)
                self.assertNotIn("Average per start:", text)
                # A reply accepted by HTTP must traverse the service's sender
                # worker before it appears on the simulated phone.
                from core.sms_text import sms_text

                text = sms_text(text, c)
                wait_for(
                    lambda phone: any(
                        m["recipient"] == "+12065550101"
                        and m["message"] == text
                        and m["status"] == "TEST_ONLY"
                        for m in phone["messages"]
                    ),
                    endpoint="phone",
                    timeout=3,
                )
            finally:
                for p in processes:
                    if p.poll() is None:
                        p.terminate()
                        try:
                            p.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            p.kill()
                            p.wait()
                    if p.stderr:
                        p.stderr.close()
