"""Run the real multi-threaded monitor service and stop it during a slow send.

The paired simulator processes texts on one thread, so it cannot show how the
router's worker threads behave. This starts core.monitor_service as its own
process with the simulator target and a send that blocks in a real child
process, as pduSMS does. While that send is blocked, the poll loop must keep
running and accept more texts. SIGTERM must then end the service through its
orderly path within the shutdown budget and kill the stand-in pduSMS.
"""

import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest

from core.administration import request
from core.configuration import load
from core.shutdown import CHILD_STOP_SECONDS, MONITOR_FINAL_WRITE_SECONDS, MONITOR_SHUTDOWN_SECONDS
from tests.observations import sample

ROOT = Path(__file__).resolve().parents[1]

CHILD = r"""
import sys
from core import system_information
import targets.simulator.adapter as simulator

pidfile = sys.argv[2]
# Stand in for pduSMS: a real child process that only shutdown can end.
def send(self, recipient, message, timestamp):
    system_information.command_output(
        [sys.executable, '-c', 'import os, sys, time; open(sys.argv[1], "w").write(str(os.getpid())); time.sleep(60)', pidfile],
        timeout=90)
    return 'TEST_ONLY'
simulator.Transport.send = send
if len(sys.argv) > 3:
    import json
    from pathlib import Path
    from core.clocks import SystemClock
    from core import monitoring_engine

    clock_path, trace_path = map(Path, sys.argv[3:5])
    class Clock(SystemClock):
        # Advance the application clock from the parent without touching real I/O time.
        def monotonic(self):
            return float(clock_path.read_text())
        def time(self):
            return 1794600000 + self.monotonic()

    monitoring_engine.clock_for = lambda config: Clock()
    original = monitoring_engine.Engine.queue_message

    # Observe queue admission, not actual carrier delivery or internal deadlines.
    def queue_message(self, now, message, target, priority, *args, **kwargs):
        record = original(self, now, message, target, priority, *args, **kwargs)
        if target in ('+12065550104', '+12065550105'):
            with trace_path.open('a') as stream:
                stream.write(json.dumps({'recipient':target, 'kind':record['kind'],
                                         'status':record['status'], 'at':self.clock.monotonic()})+'\n')
        return record
    monitoring_engine.Engine.queue_message = queue_message
sys.argv = ['core.monitor_service', '--config', sys.argv[1]]
from core import monitor_service
monitor_service.main()
"""


def wait_for(condition, seconds, message):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        value = condition()
        if value:
            return value
        time.sleep(0.02)
    raise AssertionError(message)


@unittest.skipUnless(
    os.name == "posix" and Path("/dev/shm").is_dir(), "needs Linux process groups and /dev/shm"
)
class ThreadedStopTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir="/dev/shm")
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        config = load(ROOT / "targets/simulator/config.json")
        config.update(
            station_role="standalone",
            partner={"number": ""},
            simulator_partner_port=None,
            simulator_peer_number="",
            volatile_directory=str(self.folder),
            subscriptions_file=str(self.folder / "phones.txt"),
            counter_snapshot_directory=str(self.folder / "counters"),
            poll_seconds=0.1,
        )
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            config["web"]["port"] = probe.getsockname()[1]
        self.inputs = self.folder / "inputs.json"
        self.inputs.write_text(json.dumps(sample()))
        config["reader"]["input_file"] = str(self.inputs)
        self.path = self.folder / "config.json"
        config["reader_command"] = [
            sys.executable,
            "-m",
            "core.panel_input_reader",
            "--config",
            str(self.path),
        ]
        self.path.write_text(json.dumps(config))
        self.config = config

    def heartbeat(self):
        try:
            return json.loads((self.folder / "health.json").read_text())["monotonic"]
        except (OSError, ValueError, KeyError):
            return None

    def start_threaded_service(self, setup: str):
        """Start all production workers in a private process with controlled target I/O."""
        bootstrap = """
import sys
from pathlib import Path
from core import monitor_service
from core.monitoring_engine import Engine
folder = Path(sys.argv[1]).parent
checkpoint = Engine.checkpoint_counters
def record_checkpoint(self, *args, **kwargs):
    checkpoint(self, *args, **kwargs)
    if kwargs.get("shutdown"):
        (folder / "checkpoint").touch()
Engine.checkpoint_counters = record_checkpoint
"""
        child = subprocess.Popen(
            [
                sys.executable,
                "-B",
                "-c",
                bootstrap
                + setup
                + """
sys.argv = ["core.monitor_service", "--config", sys.argv[1]]
monitor_service.main()
""",
                str(self.path),
            ],
            cwd=ROOT,
            env={**os.environ, "SEPTIC_SIMULATOR_HOSTED": "1"},
            stderr=subprocess.PIPE,
            start_new_session=True,
        )

        def cleanup():
            """Reap the entire private process group even after a failed assertion."""
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()
            child.stderr.close()

        self.addCleanup(cleanup)
        wait_for(self.heartbeat, 10, "Service failed to start")
        return child

    def test_sigint_during_partial_visitor_request(self):
        """A partial browser request cannot force exit 87 or skip the final checkpoint."""
        child = self.start_threaded_service("""
from http.server import HTTPServer
from targets.advantech import local_wifi
from targets.simulator import adapter
def bind(address, handler):
    server = HTTPServer(("127.0.0.1", 0), handler)
    (folder / "port").write_text(str(server.server_port))
    return server
read = local_wifi._TimedInput.readinto
def signal_read(self, buf):
    (folder / "reading").touch()
    return read(self, buf)
local_wifi.HTTPServer = bind
local_wifi._TimedInput.readinto = signal_read
# Make both socket timeouts outlast the shutdown budget. Only explicit interruption can pass.
local_wifi.HEADER_SECONDS = local_wifi.IDLE_SECONDS = 60
adapter.start = lambda engine, incoming, run_worker: local_wifi.start_listener(
    engine.c, "192.168.1.1", run_worker)
""")
        port = int((self.folder / "port").read_text())
        with socket.create_connection(("127.0.0.1", port), timeout=2) as browser:
            browser.sendall(b"GET / HTTP/1.0\\r\\nHost: ")
            wait_for((self.folder / "reading").exists, 2, "Visitor never entered a read")
            before = self.heartbeat()
            wait_for(lambda: (self.heartbeat() or 0) > before, 3, "Polling stalled")
            child.send_signal(signal.SIGINT)
            self.assertEqual(child.wait(timeout=CHILD_STOP_SECONDS), 0, child.stderr.read())
            self.assertEqual(browser.recv(1), b"")
        self.assertTrue((self.folder / "checkpoint").exists())

    def test_worker_failure_fences_shutdown(self):
        """A failed progress worker must stop the service without publishing a clean shutdown."""
        child = self.start_threaded_service("""
import threading
progress = Engine.messaging_progress
def fail(self):
    if threading.current_thread().name == "communication-progress" and (folder / "fail").exists():
        raise RuntimeError("controlled failure")
    progress(self)
Engine.messaging_progress = fail
""")
        (self.folder / "fail").touch()
        self.assertEqual(child.wait(timeout=CHILD_STOP_SECONDS), 1)
        self.assertIn(b"communication-progress exited: RuntimeError", child.stderr.read())
        self.assertFalse((self.folder / "checkpoint").exists())

    def test_stop_during_blocked_send(self):
        pidfile = self.folder / "fake-pdusms.pid"
        child = subprocess.Popen(
            [sys.executable, "-c", CHILD, str(self.path), str(pidfile)],
            cwd=ROOT,
            env={**os.environ, "SEPTIC_SIMULATOR_HOSTED": "1"},
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        try:
            wait_for(self.heartbeat, 15, "Monitor did not start polling")
            request(self.config, "incoming_sms", {"sender": "+12065550103", "message": "HELP"})
            sender_pid = int(
                wait_for(
                    lambda: pidfile.exists() and pidfile.read_text(),
                    10,
                    "The reply never reached the blocking send",
                )
            )
            # With the sender blocked, polling continues and more texts are accepted.
            before = self.heartbeat()
            self.inputs.write_text(json.dumps(sample(high_water=True)))
            self.assertTrue(
                request(self.config, "incoming_sms", {"sender": "+12065550104", "message": "HELP"})[
                    "accepted"
                ]
            )
            wait_for(
                lambda: (self.heartbeat() or 0) > before,
                5,
                "Polling stopped while a send was blocked",
            )
            began = time.monotonic()
            os.killpg(child.pid, signal.SIGTERM)
            code = child.wait(timeout=CHILD_STOP_SECONDS)
            elapsed = time.monotonic() - began
            errors = child.stderr.read().decode("utf-8", "replace")
        finally:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()
            child.stderr.close()
        # Exit 0 means the orderly path ran: no worker failure and a final publish.
        self.assertEqual(code, 0, errors)
        self.assertNotIn("Monitor worker", errors)
        self.assertLess(elapsed, MONITOR_SHUTDOWN_SECONDS + MONITOR_FINAL_WRITE_SECONDS)

        # Shutdown ended the stand-in pduSMS instead of leaving it behind.
        def ended():
            try:
                return Path(f"/proc/{sender_pid}/stat").read_text().split()[2] == "Z"
            except FileNotFoundError:
                return True

        wait_for(ended, 2, "The blocked send command survived shutdown")

    # An ACK of admission survives SIGTERM and finishes before the final checkpoint.
    def test_stop_drains_accepted_sms_before_final_checkpoint(self):
        code = r"""
import sys, time
from pathlib import Path
from core import monitor_service
from core.monitoring_engine import Engine
from core.sms_queues import Incoming

folder = Path(sys.argv[2])
checkpoint = Engine.checkpoint_counters
close_admission = Incoming.close_admission

def trace(text):
    with (folder/'drain-trace').open('a') as stream:
        stream.write(text+'\n')

def receive(self, sender, message, installation=None):
    if message == 'FIRST':
        (folder/'receiving').touch()
        deadline = time.monotonic()+5
        while not (folder/'release-receiver').exists():
            if time.monotonic() >= deadline:
                raise TimeoutError('Receiver release was not observed')
            time.sleep(.01)
    trace(message)

def close(self):
    close_admission(self)
    (folder/'admission-closed').touch()

def save(self, *args, **kwargs):
    if kwargs.get('shutdown'):
        trace('final checkpoint')
    return checkpoint(self, *args, **kwargs)

Engine.receive_sms = receive
Incoming.close_admission = close
Engine.checkpoint_counters = save
sys.argv = ['core.monitor_service', '--config', sys.argv[1]]
monitor_service.main()
"""
        child = subprocess.Popen(
            [sys.executable, "-B", "-c", code, str(self.path), str(self.folder)],
            cwd=ROOT,
            env={**os.environ, "SEPTIC_SIMULATOR_HOSTED": "1"},
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        try:
            wait_for(self.heartbeat, 10, "Monitor did not start polling")
            self.assertTrue(
                request(
                    self.config, "incoming_sms", {"sender": "+12065550103", "message": "FIRST"}
                )["accepted"]
            )
            wait_for(
                (self.folder / "receiving").exists, 3, "First accepted command is not in progress"
            )
            self.assertTrue(
                request(
                    self.config, "incoming_sms", {"sender": "+12065550104", "message": "SECOND"}
                )["accepted"]
            )
            os.killpg(child.pid, signal.SIGTERM)
            wait_for((self.folder / "admission-closed").exists, 3, "Shutdown did not fence ingress")
            (self.folder / "release-receiver").touch()
            code = child.wait(timeout=CHILD_STOP_SECONDS)
            self.assertEqual(code, 0, child.stderr.read().decode())
            self.assertEqual(
                (self.folder / "drain-trace").read_text().splitlines(),
                ["FIRST", "SECOND", "final checkpoint"],
            )
        finally:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()
            child.stderr.close()

    # A blocked checkpoint cannot claim graceful shutdown or start a competing final write.
    def test_stop_during_blocked_checkpoint(self):
        marker = self.folder / "checkpoint-entered"
        code = """
import sys,time
from pathlib import Path
from core import monitor_service
from core.monitoring_engine import Engine
marker=Path(sys.argv[2])
def blocked(self, *args, **kwargs):
    assert not kwargs.get('shutdown'), 'competing checkpoint'
    marker.touch()
    while True:time.sleep(.1)
Engine.checkpoint_counters=blocked
monitor_service.MONITOR_SHUTDOWN_SECONDS=.5
sys.argv=['core.monitor_service','--config',sys.argv[1]]
monitor_service.main()
"""
        child = subprocess.Popen(
            [sys.executable, "-B", "-c", code, str(self.path), str(marker)],
            cwd=ROOT,
            env={**os.environ, "SEPTIC_SIMULATOR_HOSTED": "1"},
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        try:
            wait_for(
                lambda: marker.exists() and self.heartbeat(),
                10,
                "No checkpoint worker or heartbeat",
            )
            os.killpg(child.pid, signal.SIGTERM)
            self.assertEqual(child.wait(timeout=5), 87)
            self.assertIn("shutdown incomplete", child.stderr.read().decode())
        finally:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()
            child.stderr.close()

    # Real service workers must decide paired requests even while submission is blocked.
    def test_paired_request_progress_during_blocked_send(self):
        self.config.update(
            station_role="lakeside",
            station_number="+12065550180",
            partner={"number": "+12065550181", "name": "Sand Filter"},
        )
        self.path.write_text(json.dumps(self.config))
        pidfile = self.folder / "fake-pdusms.pid"
        clock_path = self.folder / "test-clock"
        trace_path = self.folder / "queue-trace.jsonl"
        clock_path.write_text("1000")
        child = subprocess.Popen(
            [
                sys.executable,
                "-c",
                CHILD,
                str(self.path),
                str(pidfile),
                str(clock_path),
                str(trace_path),
            ],
            cwd=ROOT,
            env={**os.environ, "SEPTIC_SIMULATOR_HOSTED": "1"},
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )

        # Read complete queue observations; a concurrent test write may be incomplete.
        def records():
            try:
                return [json.loads(line) for line in trace_path.read_text().splitlines()]
            except (OSError, ValueError):
                return []

        # Advance only application time, leaving the sending child and watchdog on real time.
        def advance(value):
            next_clock = clock_path.with_suffix(".next")
            next_clock.write_text(str(value))
            next_clock.replace(clock_path)

        try:
            wait_for(self.heartbeat, 15, "Monitor did not start polling")
            request(self.config, "incoming_sms", {"sender": "+12065550103", "message": "HELP"})
            sender_pid = int(
                wait_for(
                    lambda: pidfile.exists() and pidfile.read_text(),
                    10,
                    "No blocked sending process",
                )
            )
            for number, command in (("+12065550104", "STATUS DETAILS"), ("+12065550105", "STATUS")):
                accepted = request(
                    self.config,
                    "incoming_sms",
                    {"sender": number, "message": command, "wait_reply": True},
                )
                self.assertIn("reply", accepted, "Request was not processed")
            self.assertEqual(records(), [])
            advance(1005)
            wait_for(
                lambda: any(
                    r["recipient"] == "+12065550104" and r["kind"] == "request_progress"
                    for r in records()
                ),
                4,
                "Paired STATUS DETAILS did not queue its progress notice while sending was blocked",
            )
            advance(1030)
            wait_for(
                lambda: all(
                    any(r["recipient"] == number and r["kind"] == "normal" for r in records())
                    for number in ("+12065550104", "+12065550105")
                ),
                4,
                "An application reply missed its deadline while sending was blocked",
            )
            for number in ("+12065550104", "+12065550105"):
                self.assertEqual(
                    sum(r["recipient"] == number and r["kind"] == "normal" for r in records()), 1
                )
            self.assertEqual(
                sum(
                    r["recipient"] == "+12065550104" and r["kind"] == "request_progress"
                    for r in records()
                ),
                1,
            )
            self.assertTrue(Path(f"/proc/{sender_pid}").exists())
            self.assertEqual(child.poll(), None)
        finally:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGTERM)
                try:
                    child.wait(timeout=CHILD_STOP_SECONDS)
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGKILL)
                    child.wait()
            errors = child.stderr.read().decode("utf-8", "replace")
            child.stderr.close()
            self.assertEqual(child.returncode, 0, errors)


if __name__ == "__main__":
    unittest.main()
