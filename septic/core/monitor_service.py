"""Main service entry point: startup, panel polling loop and I/O worker lifecycle.

The router and standalone simulator run this threaded service. The paired simulator
drives the same RuntimeSession from its own scheduler. Cellular sends run separately
from observations in the threaded service.
"""

import argparse
from contextlib import ExitStack
import json
import os
import sys
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING, Optional, Callable
from core.installation_files import counter_directory

if TYPE_CHECKING:
    from core.interfaces import ObservationReader

from core.monitoring_engine import Engine
from core.storage import require_ram_filesystem, lock_file
from core.target_selection import target_for, default_config_path
from core import configuration
from core.administration import LocalServer
from core.service_lifecycle import HEALTH_REPORT, RECOVERY_REQUEST, MonitorExit
from core.runtime_session import RuntimeSession
from core.shutdown import SignalStop, MONITOR_SHUTDOWN_SECONDS, command_cleanup_failed
from core.target_selection import capable

PROJECT_ROOT = Path(__file__).resolve().parents[1]


# Call the standard reader directly; explicitly supplied external readers retain their contract.
def read_once(config: dict) -> dict:
    from core.panel_input_reader import acquire, assignment_unavailable

    command = config.get("reader_command")
    if (
        not command
        or command[1:3] == ["-m", "core.panel_input_reader"]
        or assignment_unavailable(config)
    ):
        return acquire(config)
    try:
        from core.system_information import command_output

        command = [sys.executable if part == "@python" else part for part in command]
        result = command_output(
            command, timeout=config["reader_timeout_seconds"], limit=65536, separate_stderr=True
        )
        record = json.loads(result["output"])
        if not isinstance(record, dict):
            raise ValueError("reader output must be a JSON object")
        if result["exit_code"] != 0:
            return {
                "ok": False,
                "error": record.get("error", "reader exit %d" % result["exit_code"]),
                "failure_category": record.get("failure_category", "unknown"),
            }
        return record
    except (OSError, ValueError, TimeoutError) as exc:
        from core.panel_input_reader import failure_category

        return {"ok": False, "error": str(exc), "failure_category": failure_category(exc)}


# Run one diagnostic poll or the shared service plus target interfaces.
def main():
    """Run one diagnostic poll or the shared service plus target interfaces.

    Relative application paths resolve from PROJECT_ROOT. The built-in reader
    uses the service's active settings; custom reader commands retain their
    existing argument and output contract.
    """
    parent = os.environ.pop("SEPTIC_MONITOR_PARENT", None)
    if parent is not None:
        from core.service_control import bind_parent

        bind_parent(int(parent))
    p = argparse.ArgumentParser()
    p.add_argument("--config", default=str(default_config_path()))
    p.add_argument("--once", action="store_true")
    args = p.parse_args()
    config_path = Path(args.config).resolve()
    # Application paths are project-relative, independent of shell working directory.
    os.chdir(PROJECT_ROOT)
    c = configuration.service_config(config_path, "monitor")
    configuration.validate(c)
    target = target_for(c)
    from core.target_protocol import hook

    run_host = hook(target, "run_host")
    if run_host is not None and not args.once and not os.environ.get("SEPTIC_SIMULATOR_HOSTED"):
        # The simulator host survives OFF; its child runs this unchanged shared service.
        return run_host(config_path, c)
    # Runtime files must really be in RAM. The lock is there too; there is no
    # database. Counter checkpoints use separate persistent files.
    runtime = require_ram_filesystem(c["volatile_directory"])
    with ExitStack() as ownership:
        try:
            ownership.enter_context(lock_file(runtime / "monitor.lock", blocking=False))
        except BlockingIOError:
            raise SystemExit("Another monitor owns this volatile directory") from None
        # Reload in case offline settings changed just before ownership was acquired.
        c = configuration.service_config(config_path, "monitor")
        configuration.validate(c)
        if Path(c["volatile_directory"]).resolve() != runtime or target_for(c) is not target:
            raise SystemExit("Installation binding changed during startup; restart the monitor")
        validate_target = hook(target, "validate_config")
        if validate_target is not None:
            validate_target(c)
        c["subscriptions_file"] = str(Path(c["subscriptions_file"]).expanduser())
        # Claim persistent counters even when separate services use different RAM directories.
        counter_dir = counter_directory(c)
        counter_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            ownership.enter_context(lock_file(counter_dir / "owner.lock", blocking=False))
        except BlockingIOError:
            raise SystemExit("Another monitor owns this counter snapshot directory") from None
        run_owned(config_path, c, target, runtime, args.once)


# Keep both installation leases held through startup, worker drain and the final checkpoint.
def run_owned(
    config_path, c, target, runtime, once, *, reader: Optional["ObservationReader"] = None
):
    read = reader or read_once
    # Remove obsolete RAM-only reports from the former separate commands.
    for name in ("floats.txt", "pumps.txt"):
        (runtime / name).unlink(missing_ok=True)
    engine = Engine(c)
    # Replace any previous-session report before starting the reader/server.
    # Until a fresh read succeeds, status must explicitly say UNKNOWN.
    engine.publish()
    if once:
        # Expose the one raw result separately. A diagnostic cannot invent a prior poll.
        record = read(c)
        engine.step(record)
        print(json.dumps({**engine.s, "acquisition": record}, indent=2))
        return
    from core.stall_watch import (
        DeadlineWatch,
        MAIN,
        READER,
        SEND,
        RECEIVE,
        DIAGNOSTICS,
        PROGRESS,
        CHECKPOINT,
    )

    # The inspector requests external recovery; abruptly exit without shutdown/checkpoint hooks.
    def stalled(reason):
        from core.storage import write_text_report

        try:
            write_text_report(runtime / RECOVERY_REQUEST, json.dumps({"reason": reason}), 1024)
        finally:
            os._exit(MonitorExit.STALLED)

    engine.deadlines = DeadlineWatch(stalled)
    # Continuous workers renew their slots; the reader and local requests arm per operation.
    continuous = (MAIN, SEND, RECEIVE, DIAGNOSTICS, PROGRESS, CHECKPOINT)
    engine.deadlines.presence = [slot in continuous for slot in range(len(engine.deadlines.slots))]
    for slot in continuous:
        engine.deadlines.arm(slot)
    engine.messages.deadlines = engine.deadlines
    # SIGINT/SIGTERM only set a flag; see core.shutdown for why not Event.set().
    stop = SignalStop().install()
    from core import system_information

    worker_failed = threading.Event()

    # A dead worker makes this monitor unhealthy even when polling still works.
    def run_worker(name, work, *args):
        try:
            work(*args)
        except BaseException as exc:
            reason = type(exc).__name__[:64]
        else:
            reason = "unexpected return"
        if not stop.is_set():
            incoming.close_admission()
            worker_failed.set()
            stop.set()
            print(f"Monitor worker {name} exited: {reason}", file=sys.stderr, flush=True)

    engine.defer_episode_writes = True
    session = RuntimeSession(engine, config_path)
    incoming = session.incoming

    # Flash writes stay independent of panel polling.
    def save_counters():
        while not stop.is_set():
            engine.deadlines.arm(CHECKPOINT)
            engine.checkpoint_counters()
            engine.episodes.flush()
            engine.deadlines.finish(CHECKPOINT)
            stop.wait(1)

    # Advance application deadlines even while the only sender is in modem I/O.
    def progress():
        while not stop.is_set():
            engine.messaging_progress()
            stop.wait(0.2)

    # Prepare the fixed worker group before exposing either local endpoint.
    workers: list[tuple[str, Callable, tuple]] = [
        ("sms-sender", engine.messages.run, (engine.transport.send, engine.lock, stop)),
        ("sms-incoming", incoming.run, (stop,)),
        ("counter-snapshots", save_counters, ()),
        ("system-diagnostics", engine.system_information.run, (stop,)),
        ("communication-progress", progress, ()),
    ]
    sender, receiver, writer, diagnostic_worker, progress_worker = [
        threading.Thread(target=run_worker, args=(name, work, *args), name=name, daemon=True)
        for name, work, args in workers
    ]
    listeners = []
    started = []
    close_target = None
    previous_command_stop = system_information.command_stop
    system_information.command_stop = stop
    try:
        engine.deadlines.start()
        # Start the receiver before exposing an endpoint that acknowledges its work.
        receiver.start()
        started.append(receiver)
        listeners.append(LocalServer(engine.control, incoming, run_worker))
        if capable(c, "separate_sms_hook"):
            listeners.append(LocalServer(engine.control, incoming, run_worker, sms_only=True))
        close_target = target.start(engine, incoming, run_worker=run_worker)
        for worker in (writer, sender, diagnostic_worker, progress_worker):
            worker.start()
            started.append(worker)
        previous_plan, plan_id = None, 0
        while not stop.is_set():
            if engine.manual_reboot.requested:
                break
            start = time.monotonic()
            planned = None
            if not engine.monitor_setup.out_of_service or engine.monitor_setup.reinitializing():
                engine.deadlines.arm(READER)
                try:
                    record = read(c)
                finally:
                    engine.deadlines.finish(READER)
                if stop.is_set():
                    break
                for now, mono, observation in engine.clock.samples(record, c["poll_seconds"]):
                    if stop.is_set():
                        break
                    planned = session.observe(observation, now, mono)
            if stop.is_set():
                break
            engine.deadlines.finish(MAIN)
            from core.storage import write_text_report

            if planned != previous_plan:
                plan_id += 1
                previous_plan = planned
            report = {
                "monotonic": time.monotonic(),
                "inspector": engine.deadlines.inspected_at,
                "planned_recovery": planned,
                "plan_id": plan_id,
            }
            write_text_report(
                Path(c["volatile_directory"]) / HEALTH_REPORT, json.dumps(report), 512
            )
            # Aim for start-to-start poll cadence, accounting for reader time.
            # An Event makes the remaining wait interruptible during shutdown.
            engine.clock.wait(stop, max(0, c["poll_seconds"] - (time.monotonic() - start)))
    finally:
        stop.set()
        incoming.close_admission()
        # Time already consumed after observing STOP counts toward the same drain budget.
        shutdown_deadline = stop.requested_at + MONITOR_SHUTDOWN_SECONDS

        def remaining():
            return max(0.0, shutdown_deadline - time.monotonic())

        if not engine.deadlines.close():
            # Recovery already owns this exit. Its RAM report is best effort.
            engine.deadlines.thread.join(timeout=remaining())
            os._exit(MonitorExit.STALLED)
        clean = True
        for listener in listeners:
            try:
                listener.stop_accepting()
            except OSError:
                clean = False
        if close_target is not None:
            try:
                clean = close_target(timeout=remaining()) and clean
            except Exception as exc:
                print(
                    "Monitor target close failed: " + type(exc).__name__,
                    file=sys.stderr,
                    flush=True,
                )
                clean = False
        for listener in reversed(listeners):
            try:
                clean = listener.close(timeout=remaining()) and clean
            except OSError:
                clean = False
        for worker in (writer, sender, receiver, diagnostic_worker, progress_worker):
            if worker in started:
                worker.join(timeout=remaining())
                clean = not worker.is_alive() and clean
        if receiver in started:
            clean = incoming.drained and clean
        if not clean:
            # The process, not a surviving daemon thread, owns these locks.
            # Do not checkpoint or publish a graceful stop with an active worker.
            print("Monitor shutdown incomplete; forced process exit", file=sys.stderr, flush=True)
            os._exit(MonitorExit.INCOMPLETE_SHUTDOWN)
        system_information.command_stop = previous_command_stop
    if worker_failed.is_set() or command_cleanup_failed.is_set():
        raise SystemExit(1)
    engine.checkpoint_counters(shutdown=True)
    engine.episodes.flush()
    # Record orderly shutdown without fabricating pump stops or alarm clears.
    with engine.lock:
        engine.s["quality"] = "stopped"
        engine.event(time.time(), "monitor_stopped", "graceful shutdown")
    engine.publish()
    if engine.manual_reboot.requested:
        # The owning service must first disarm its firmware watchdog, then reboot.
        raise SystemExit(MonitorExit.MANUAL_REBOOT)


if __name__ == "__main__":
    main()
