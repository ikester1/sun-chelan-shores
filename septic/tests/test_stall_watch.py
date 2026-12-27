"""Real-clock deadlines and bounded subprocess recovery without rebooting this host."""

import gc
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from core.stall_watch import (
    DeadlineWatch,
    MAIN,
    READER,
    SEND,
    PROGRESS,
    CHECKPOINT,
    monitored,
    real_time,
)
from core.system_information import command_output
from core.monitor_service import read_once
from core.service_control import recover_router


class StallTests(unittest.TestCase):
    # Expiry uses fresh scalar reads, startup grace, and a single recovery notification.
    def test_slots_and_grace(self):
        now = [0.0]
        reasons = []
        watch = DeadlineWatch(reasons.append, clock=lambda: now[0], limit=10, grace=20)
        watch.arm(READER)
        now[0] = 15
        watch.inspect()
        self.assertEqual(reasons, [])
        watch.finish(READER)
        now[0] = 21
        watch.inspect()
        self.assertEqual(reasons, [])
        watch.presence[MAIN] = True
        watch.arm(MAIN)
        now[0] = 32
        watch.inspect()
        watch.inspect()
        self.assertEqual(reasons, ["monitoring loop stalled"])
        watch.close()
        watch.reason = None
        watch.inspect()
        self.assertIsNone(watch.reason)

    # Close can win after expiry is sampled but before recovery is committed.
    def test_close_wins_before_recovery_claim(self):
        expired, release = threading.Event(), threading.Event()
        reasons = []
        watch = DeadlineWatch(reasons.append, grace=0)

        def delayed_expiry():
            expired.set()
            return "monitoring loop" if release.wait(3) else None

        with patch.object(watch, "expired", side_effect=delayed_expiry):
            inspector = threading.Thread(target=watch.inspect, daemon=True)
            inspector.start()
            try:
                self.assertTrue(expired.wait(2))
                self.assertTrue(watch.close())
                self.assertTrue(watch.close())
            finally:
                release.set()
                inspector.join(3)
        self.assertFalse(inspector.is_alive())
        self.assertEqual(reasons, [])
        self.assertIsNone(watch.reason)

    # Once recovery commits, close returns without blocking on the recovery callback.
    def test_recovery_claim_wins_before_close(self):
        called, release = threading.Event(), threading.Event()
        reasons = []
        now = [10.0]

        def recover(reason):
            reasons.append(reason)
            called.set()
            release.wait(3)

        watch = DeadlineWatch(recover, clock=lambda: now[0], limit=1, grace=0)
        watch.arm(MAIN)
        now[0] += 2
        inspector = threading.Thread(target=watch.inspect, daemon=True)
        inspector.start()
        try:
            self.assertTrue(called.wait(2))
            self.assertFalse(watch.close())
            watch.inspect()
        finally:
            release.set()
            inspector.join(3)
        self.assertFalse(inspector.is_alive())
        self.assertEqual(reasons, ["monitoring loop stalled"])

    # A responsive sender does not mask a stalled communication progress worker.
    def test_independent_communication_progress_deadline(self):
        now = [0.0]
        reasons = []
        watch = DeadlineWatch(reasons.append, clock=lambda: now[0], limit=10, grace=0)
        for slot in (SEND, PROGRESS):
            watch.presence[slot] = True
            watch.arm(slot)
        now[0] = 8
        watch.finish(SEND)
        now[0] = 11
        watch.inspect()
        self.assertEqual(reasons, ["communication progress stalled"])

    # Checkpoint-only expiry is diagnostic and never masks an essential stall.
    def test_checkpoint_stall_is_degraded_persistence(self):
        now = [0.0]
        reasons = []
        watch = DeadlineWatch(reasons.append, clock=lambda: now[0], limit=10, grace=0)
        watch.presence[CHECKPOINT] = True
        watch.arm(CHECKPOINT)
        now[0] = 11
        watch.inspect()
        self.assertTrue(watch.checkpoint_stalled)
        self.assertEqual(reasons, [])
        watch.finish(CHECKPOINT)
        self.assertFalse(watch.checkpoint_stalled)
        watch.arm(MAIN)
        now[0] = 22
        watch.inspect()
        self.assertTrue(watch.checkpoint_stalled)
        self.assertEqual(reasons, ["monitoring loop stalled"])

    # Virtual monotonic patches cannot consume actual I/O deadlines.
    def test_real_clock_and_slow_success(self):
        with patch("time.monotonic", return_value=10**20):
            before = real_time()
            result = command_output(
                [sys.executable, "-c", 'import time;time.sleep(.03);print("ok")'], timeout=1
            )
            self.assertEqual(result["output"], "ok")
            self.assertLess(real_time() - before, 1)

    # Handled failures release their deadline instead of provoking a router reboot loop.
    def test_handled_failure(self):
        watch = DeadlineWatch(self.fail, grace=0)

        class Worker:
            deadlines = watch

            # Fail an ordinary operation under a shared deadline.
            @monitored(SEND)
            def work(self):
                raise OSError("Network unavailable")

        with self.assertRaises(OSError):
            Worker().work()
        self.assertEqual(watch.slots[SEND], 0)
        watch.inspect()

    # Noisy stderr is separately bounded and never contaminates a reader's JSON stdout.
    def test_reader_output_and_exit(self):
        c = {
            "reader_command": [
                sys.executable,
                "-c",
                'import sys;print("notice",file=sys.stderr);print(\'{"ok":true}\')',
            ],
            "reader_timeout_seconds": 1,
        }
        self.assertTrue(read_once(c)["ok"])
        c["reader_command"] = [sys.executable, "-c", 'print("x"*70000)']
        self.assertFalse(read_once(c)["ok"])
        with self.assertRaises(ValueError):
            command_output(c["reader_command"], limit=100)

    # A real stuck descendant is killed with its process group at the parent deadline.
    def test_timeout_kills_descendant(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "pid"
            source = (
                'import subprocess,time;from pathlib import Path;p=subprocess.Popen(["sleep","60"]);Path('
                + repr(str(path))
                + ").write_text(str(p.pid));time.sleep(60)"
            )
            with self.assertRaises(TimeoutError):
                command_output([sys.executable, "-c", source], timeout=0.3)
            pid = int(path.read_text())
            state = Path("/proc/%d/stat" % pid)
            # Delivery of the group kill can precede the descendant's exit under load.
            deadline = time.monotonic() + 1
            while True:
                try:
                    if state.read_text().split()[2] == "Z":
                        break
                # procfs may report ENOENT or ESRCH when the killed child vanishes during a read.
                except (FileNotFoundError, ProcessLookupError):
                    break
                self.assertLess(time.monotonic(), deadline, "Timed-out descendant is still running")
                time.sleep(0.01)

    # Reboot limits survive process replacement and suppress loops; simulator never reboots its host.
    def test_recovery_limits(self):
        with (
            tempfile.TemporaryDirectory() as td,
            patch("targets.advantech.adapter.reboot_router") as reboot,
        ):
            c = {"target": "advantech", "subscriptions_file": td + "/phones"}
            self.assertTrue(recover_router(c, "reader stalled", now=1700100000))
            self.assertFalse(recover_router(c, "reader stalled", now=1700100001))
            self.assertTrue(recover_router(c, "reader stalled", now=1700104000))
            self.assertTrue(recover_router(c, "reader stalled", now=1700108000))
            self.assertFalse(recover_router(c, "reader stalled", now=1700112000))
            self.assertEqual(reboot.call_count, 3)
            self.assertTrue(json.loads((Path(td) / "recovery.json").read_text())["blocked"])
            self.assertFalse(recover_router({**c, "target": "simulator"}, "stall"))

    # An independent inspector runs while the main Python thread waits indefinitely.
    def test_real_process_stall(self):
        code = "from core.stall_watch import DeadlineWatch,MAIN;import os,time;w=DeadlineWatch(lambda reason:os._exit(86),limit=.05,grace=0,period=.01);w.arm(MAIN);w.start();time.sleep(20)"
        process = subprocess.Popen([sys.executable, "-c", code], start_new_session=True)
        try:
            self.assertEqual(process.wait(timeout=3), 86)
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
        gc.collect()

    # The real external supervisor kills an unresponsive child before requesting system recovery.
    def test_external_supervisor_stuck_process(self):
        with tempfile.TemporaryDirectory(dir="/dev/shm") as td:
            source = """import sys,subprocess,json
from pathlib import Path
from unittest.mock import patch
from core.service_control import supervise
base=Path(sys.argv[1]);original=subprocess.Popen
# Launch a genuine stuck process under the existing supervisor.
def launch(*args,**kwargs):
    child=original([sys.executable,'-c','import time;time.sleep(60)'],start_new_session=True,stdout=kwargs['stdout'],stderr=kwargs['stderr'])
    (base/'child.pid').write_text(str(child.pid));return child
# Replace only the dangerous platform reboot boundary with an observable test action.
def recover(config,reason,**_):
    (base/'recovered').write_text(reason);(base/'stop.request').touch();return False
with patch('core.service_control.subprocess.Popen',side_effect=launch),patch('core.service_control.recover_router',side_effect=recover),patch('targets.advantech.adapter.watchdog_control',return_value=None):
    supervise(base/'config.json',{'target':'advantech','volatile_directory':str(base),'health_timeout_seconds':.05})
"""
            process = subprocess.Popen([sys.executable, "-c", source, td], start_new_session=True)
            try:
                self.assertEqual(process.wait(timeout=5), 0)
                self.assertIn("progress stopped", (Path(td) / "recovered").read_text())
                pid = int((Path(td) / "child.pid").read_text())
                self.assertFalse(Path("/proc/%d" % pid).exists())
            finally:
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()

    # The real supervisor keeps firmware protection through a confirmed manual reboot.
    def test_supervisor_firmware_watchdog_and_manual_reboot_order(self):
        with tempfile.TemporaryDirectory(dir="/dev/shm") as td:
            source = """import json,os,signal,subprocess,sys,time
from pathlib import Path
from unittest.mock import patch
from core.service_control import supervise
from core.durable_records import read_pair
base=Path(sys.argv[1]);original=subprocess.Popen;commands=[]
def control(timeout):commands.append(timeout)
def launch(*args,**kwargs):
    code="import json,sys,time;from pathlib import Path;now=time.monotonic();Path(sys.argv[1]).write_text(json.dumps({'monotonic':now,'inspector':now}));time.sleep(2.5);sys.exit(85)"
    return original([sys.executable,'-c',code,str(base/'health.json')],**kwargs)
def reboot(config):
    assert commands==[360],commands
    assert not (base/'recovery.json').exists()
    (base/'rebooted').touch();os.kill(os.getpid(),signal.SIGTERM)
with patch('core.service_control.subprocess.Popen',side_effect=launch),patch('targets.advantech.adapter.watchdog_control',return_value=control),patch('targets.advantech.adapter.reboot_router',side_effect=reboot):
    supervise(base/'config.json',{'target':'advantech','volatile_directory':str(base),'subscriptions_file':str(base/'phones')})
"""
            result = subprocess.run(
                [sys.executable, "-c", source, td], capture_output=True, text=True, timeout=10
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((Path(td) / "rebooted").exists(), result.stderr)

    # A live acquisition-recovery request charges the software budget and stops the child first.
    def test_supervisor_planned_reset_preserves_watchdog_and_charges_budget(self):
        with tempfile.TemporaryDirectory(dir="/dev/shm") as td:
            source = """import json,os,signal,subprocess,sys,time
from pathlib import Path
from unittest.mock import patch
from core.service_control import supervise
from core.durable_records import read_pair
base=Path(sys.argv[1]);original=subprocess.Popen;commands=[];children=[]
config={'target':'advantech','volatile_directory':str(base),'subscriptions_file':str(base/'phones'),'hardware_checks':{'power_cycle_verified':True},'power_cycle_output_active':0,'commissioning_enabled':True}
def control(timeout):commands.append(timeout)
def launch(*args,**kwargs):
    code="import json,sys,time;from pathlib import Path;now=time.monotonic();Path(sys.argv[1]).write_text(json.dumps({'monotonic':now,'inspector':now,'plan_id':1,'planned_recovery':{'reason':'Persistent DAS acquisition failure'}}));time.sleep(60)"
    child=original([sys.executable,'-c',code,str(base/'health.json')],**kwargs);children.append(child);return child
def reboot(c):
    assert children[0].poll() is not None
    assert commands==[360],commands
    record=read_pair(base/'recovery.json',legacy=True)[1]
    assert len(record['attempts'])==1 and not record.get('watchdog_pending'),record
    (base/'rebooted').touch();os.kill(os.getpid(),signal.SIGTERM)
with patch('core.service_control.subprocess.Popen',side_effect=launch),patch('core.service_control.load',return_value=config),patch('targets.advantech.adapter.watchdog_control',return_value=control),patch('targets.advantech.adapter.reboot_router',side_effect=reboot):
    supervise(base/'config.json',config)
"""
            result = subprocess.run(
                [sys.executable, "-c", source, td], capture_output=True, text=True, timeout=12
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((Path(td) / "rebooted").exists(), result.stderr)

    # EOF on both pipes does not allow a live command to evade its real-time limit.
    def test_closed_output_still_bounded(self):
        c = {
            "reader_command": [
                sys.executable,
                "-c",
                "import os,time;os.close(1);os.close(2);time.sleep(30)",
            ],
            "reader_timeout_seconds": 0.1,
        }
        self.assertFalse(read_once(c)["ok"])

    # A replaced monitor cannot leave a detached command or helper behind.
    def test_supervisor_reaps_command_tree_before_replacement(self):
        with tempfile.TemporaryDirectory(dir="/dev/shm") as td:
            source = r'''
import os, signal, subprocess, sys, time
from pathlib import Path
from unittest.mock import patch
from core.service_control import supervise

base = Path(sys.argv[1])
mode = sys.argv[2]
original = subprocess.Popen
command = """import os, subprocess, sys, time
from pathlib import Path
helper = subprocess.Popen([sys.executable, '-c', 'import time;time.sleep(30)'], start_new_session=True)
Path(sys.argv[1]).write_text(f'{os.getpid()} {helper.pid}')
time.sleep(30)
"""
monitor = """import sys
from core import system_information
from core.shutdown import SignalStop
stop = SignalStop().install()
system_information.command_stop = stop
try:
    system_information.command_output([sys.executable, '-c', sys.argv[1], sys.argv[2]])
except InterruptedError:
    pass
"""
# Trigger each exit only after the independent command and its helper exist.
def launch(*args, **kwargs):
    if (base/'pids').exists():
        for pid in (base/'pids').read_text().split():
            assert not Path('/proc', pid).exists(), pid
        (base/'replacement').touch()
        (base/'stop.request').touch()
        return original([sys.executable, '-c', 'pass'], **kwargs)
    child = original([sys.executable, '-c', monitor, command, str(base/'pids')], **kwargs)
    until = time.monotonic() + 3
    while not (base/'pids').exists() and time.monotonic() < until:
        time.sleep(.01)
    assert (base/'pids').exists()
    if mode == 'stop':
        os.kill(os.getpid(), signal.SIGTERM)
    else:
        child.kill()
    return child

with patch('core.service_control.subprocess.Popen', side_effect=launch):
    supervise(base/'config.json', {'target':'simulator','volatile_directory':str(base)})
for pid in (base/'pids').read_text().split():
    assert not Path('/proc', pid).exists(), pid
assert (base/'replacement').exists() == (mode == 'replace')
'''
            for mode in ("stop", "replace"):
                with self.subTest(mode=mode):
                    folder = Path(td) / mode
                    folder.mkdir()
                    result = subprocess.run(
                        [sys.executable, "-c", source, str(folder), mode],
                        capture_output=True,
                        text=True,
                        timeout=12,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
