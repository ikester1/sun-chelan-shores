"""Monitor-only supervision and explicit start/stop/restart operations."""

import argparse
from typing import Callable, Optional
from contextlib import ExitStack
import json
import os
from pathlib import Path
from core.installation_files import recovery_path
import signal
import subprocess
import sys
import time
from core.service_lifecycle import (
    HEALTH_REPORT,
    HOST_HEALTH_REPORT,
    RECOVERY_REQUEST,
    PROGRESS_STOPPED,
    PLAN_CHECK_SECONDS,
    MAX_RESTART_SECONDS,
    exit_request,
    restart_delays,
)
from core.configuration import load
from core.storage import lock_file, require_ram_filesystem, write_text_report
from core.shutdown import (
    command_cleanup_failed,
    CHILD_STOP_SECONDS,
    REAP_SECONDS,
    STOP_SERVICE_SECONDS,
    SUPERVISOR_POLL_SECONDS,
)
from core.stall_watch import HEALTH_TIMEOUT_SECONDS
from core.target_selection import capable

SUPERVISOR_START_SECONDS = 3
# Allow two five-second inspector periods, independent of the five-minute stall threshold.
PLAN_FRESH_SECONDS = 10
LIFECYCLE_ADMISSION_SECONDS = SUPERVISOR_START_SECONDS + 1
LIFECYCLE_REQUEST_SECONDS = (
    LIFECYCLE_ADMISSION_SECONDS + STOP_SERVICE_SECONDS + SUPERVISOR_START_SECONDS + 2
)
WATCHDOG_STOP_FAILURE = "Firmware watchdog disarm unconfirmed; router may restart"


# Load the existing durable reboot budget; a corrupt record or clock is not permission.
def recovery_state(config, now=None, clock_offset=None):
    from core.durable_records import read_pair, present, ERRORS

    now = time.time() if now is None else now
    folder = Path(config["volatile_directory"]) if "volatile_directory" in config else None
    path = recovery_path(config)
    try:
        previous = read_pair(path, legacy=True, repair=True)[1] if present(path) else {}
    except ERRORS:
        previous = None
    attempts = previous.get("attempts") if isinstance(previous, dict) else None
    if previous == {}:
        attempts = []
    stepped = clock_offset is not None and abs(now - time.monotonic() - clock_offset) > 120
    if (
        stepped
        or not 1577836800 <= now < 4102444800
        or not isinstance(attempts, list)
        or len(attempts) > 3
        or any(type(t) not in (int, float) or not 0 <= t <= now for t in attempts)
        or (
            "annual_year" in previous
            and (
                type(previous["annual_year"]) is not int
                or not 2020 <= previous["annual_year"] < 2100
            )
        )
    ):
        if folder is not None:
            write_text_report(
                folder / "recovery-error.txt",
                "Automatic router reboot deferred: clock or reboot history is untrustworthy",
                1024,
            )
        return None
    recent = [t for t in attempts if t > now - 86400]
    return path, previous, recent, now


# Use the same reboot eligibility in the actual and simulated monitors.
def reboot_allowed(recent, now):
    return not recent or (now - max(recent) >= 3600 and len(recent) < 3)


# Charge only software-initiated attempts. Old watchdog_pending fields have no budget effect.
def authorize_recovery(
    config, reason, now=None, clock_offset=None, annual_year=None, still_requested=None
):
    from core.durable_records import write_pair

    state = recovery_state(config, now, clock_offset)
    if state is None:
        return False
    path, previous, recent, now = state
    if annual_year is not None and previous.get("annual_year", 0) >= annual_year:
        return False
    allowed = reboot_allowed(recent, now)
    record = {
        "reason": reason,
        "at": now,
        "attempts": (recent + [now])[-3:] if allowed else recent,
        "blocked": not allowed,
    }
    if "annual_year" in previous:
        record["annual_year"] = previous["annual_year"]
    if allowed and annual_year is not None:
        record["annual_year"] = annual_year
    if allowed or not previous.get("blocked") or previous.get("reason") != reason:
        if still_requested is not None and not still_requested():
            return False
        write_pair(path, record, legacy=True)
    return allowed


# Recheck deployment eligibility without consulting or spending the recovery allowance.
def plan_eligible(config, request, now=None):
    from core.power_cycle import ANNUAL_REASON, DAS_REASON, annual_window, ready_for_plan

    if not ready_for_plan(config) or not isinstance(request, dict):
        return False
    native = config.get("target") == "advantech"
    if request == {"reason": DAS_REASON}:
        return True
    year = request.get("annual_year")
    return (
        request == {"reason": ANNUAL_REASON, "annual_year": year}
        and type(year) is int
        and 2020 <= year < 2100
        and (not native or (annual_window(config, time.time() if now is None else now) == year))
    )


# Check the software quota and annual record without reserving an attempt.
def planned_available(config, request, now=None, clock_offset=None):
    if not plan_eligible(config, request, now):
        return False
    state = recovery_state(config, now, clock_offset)
    if state is None:
        return False
    _, previous, recent, wall = state
    year = request.get("annual_year")
    return (year is None or previous.get("annual_year", 0) < year) and reboot_allowed(recent, wall)


# Require a recent full report from this uninterrupted period of eligibility.
def live_plan(path, report):
    try:
        heartbeat, latest = health_report(path)
    except (OSError, ValueError, OverflowError, RecursionError):
        return False
    serial = report.get("plan_id")
    return (
        type(serial) is int
        and serial > 0
        and type(latest.get("plan_id")) is int
        and latest["plan_id"] == serial
        and latest["monotonic"] >= report["monotonic"]
        and latest.get("planned_recovery") == report.get("planned_recovery")
        and time.monotonic() - heartbeat <= PLAN_FRESH_SECONDS
    )


# A superseded request must not spend a slot after a slow config or history read.
def reserve_plan(config, path, report, stopping, clock_offset=None):
    return reserve_request(
        config,
        report.get("planned_recovery"),
        lambda: not stopping() and live_plan(path, report),
        clock_offset,
    )


def reserve_request(
    config: dict,
    request: dict,
    still_requested: Callable[[], bool],
    clock_offset: Optional[float] = None,
) -> bool:
    """Check the shared allowance around a caller's live request, including paired stations."""

    # Recheck just before durable reservation and after it, before asking the child to stop.
    def current():
        return still_requested() and plan_eligible(config, request)

    if not current() or not planned_available(config, request, clock_offset=clock_offset):
        return False
    return (
        authorize_recovery(
            config,
            request["reason"],
            clock_offset=clock_offset,
            annual_year=request.get("annual_year"),
            still_requested=current,
        )
        and current()
    )


# Bound rare automatic reboots across boots: at most one per hour and three per day.
def recover_router(config, reason, now=None, clock_offset=None, stopping=None):
    from core.target_selection import target_for

    if not capable(config, "automatic_reboot"):
        return False
    if not authorize_recovery(
        config,
        reason,
        now,
        clock_offset,
        still_requested=(lambda: not stopping()) if stopping else None,
    ):
        return False
    if stopping and stopping():
        return False
    target_for(config).reboot_router(config)
    return True


class FirmwareWatchdog:
    """One supervisor owns the firmware timer independently of flash and civil time."""

    TIMEOUT = 360
    REFRESH = 15

    # Establish startup coverage once, even before a stalled child can publish progress.
    def __init__(self, config, control):
        self.folder = Path(config["volatile_directory"])
        self.marker = self.folder / "watchdog.active"
        self.control = control
        self.last_heartbeat = time.monotonic()
        self.next_refresh = self.last_heartbeat + self.REFRESH
        self.armed = self.marker.exists()
        if control is None:
            if self.armed:
                self.failed("xbus missing with a previous registration")
            return
        self.arm()

    # Preserve a boot-local warning if firmware accepted a command before the utility failed.
    def arm(self):
        self.armed = True
        try:
            if not self.marker.exists():
                self.marker.touch()
        except OSError as exc:
            self.failed(exc)
        try:
            self.control(self.TIMEOUT)
        except (OSError, ValueError, RuntimeError) as exc:
            self.failed(exc)

    # Report command failures without erasing a live registration or disabling later attempts.
    def failed(self, exc):
        try:
            write_text_report(
                self.folder / "recovery-error.txt",
                "Firmware watchdog unavailable: " + str(exc)[:768],
                1024,
            )
        except OSError:
            pass

    # Consume each advancing observation at most once, even after an ambiguous command outcome.
    def refresh(self, heartbeat):
        now = time.monotonic()
        if (
            self.control is None
            or now < self.next_refresh
            or not self.last_heartbeat < heartbeat <= now
        ):
            return
        self.next_refresh = now + self.REFRESH
        self.last_heartbeat = heartbeat
        self.arm()

    # Only intentional maintenance may cancel the independent fallback.
    def close(self):
        if not self.armed:
            return True
        if self.control is None:
            return False
        try:
            self.control(0)
            self.marker.unlink(missing_ok=True)
            self.armed = False
            return True
        except (OSError, ValueError, RuntimeError) as exc:
            self.failed(exc)
            return False


# Bind a supervised Linux child before loading settings or taking installation leases.
def bind_parent(parent):
    import ctypes

    libc = ctypes.CDLL(None, use_errno=True)
    # PR_SET_PDEATHSIG. A child reparented before registration must also exit.
    if libc.prctl(1, signal.SIGKILL, 0, 0, 0) != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))
    if os.getppid() != parent:
        raise SystemExit("Monitor supervisor exited during startup")


# Check the Linux facilities needed to own an exiting monitor's process tree.
def monitor_children(adopt=False):
    import ctypes

    children = Path(f"/proc/self/task/{os.getpid()}/children")
    children.read_text()
    libc = ctypes.CDLL(None, use_errno=True)
    enabled = ctypes.c_int()
    # PR_SET_CHILD_SUBREAPER and PR_GET_CHILD_SUBREAPER, respectively.
    result = libc.prctl(36, 1, 0, 0, 0) if adopt else libc.prctl(37, ctypes.byref(enabled), 0, 0, 0)
    if result != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))
    return children


# Kill and reap only this supervisor's adopted children before another monitor starts.
def reap_monitor_children(children):
    deadline = time.monotonic() + REAP_SECONDS
    while True:
        for pid in children.read_text().split():
            try:
                os.kill(int(pid), signal.SIGKILL)
            except ProcessLookupError:
                pass
        try:
            pid, _ = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            command_cleanup_failed.clear()
            return
        if time.monotonic() >= deadline:
            raise TimeoutError("Previous monitor commands did not exit; restart aborted")
        if pid == 0:
            time.sleep(0.02)


# Treat missing, malformed, old or regressing markers as no new evidence.
def progress_since(path, last):
    try:
        heartbeat, report = health_report(path)
    except (ValueError, OSError, OverflowError, RecursionError):
        return last, None
    return (heartbeat, report) if heartbeat > last else (last, None)


# Signal only the owned process group, then give its leader one bounded wait.
def wait_child(child, sig, seconds):
    if child is None or child.poll() is not None:
        return
    try:
        os.killpg(child.pid, sig)
    except ProcessLookupError:
        pass
    child.wait(timeout=seconds)


# Keep ownership through repeated bounded attempts. Never launch a second monitor on timeout.
def cleanup_monitor(child, children, folder, stalled, stopping, watchdog, config, clock_offset):
    force = bool(stalled)
    next_recovery = time.monotonic() + 2 * REAP_SECONDS
    requested = False
    while True:
        if stopping() and watchdog:
            watchdog.close()
        try:
            wait_child(
                child,
                signal.SIGKILL if force else signal.SIGTERM,
                REAP_SECONDS if force else CHILD_STOP_SECONDS,
            )
            reap_monitor_children(children)
            return requested
        except (subprocess.TimeoutExpired, OSError, TimeoutError) as exc:
            write_text_report(
                folder / "supervisor-status.txt", "Monitor cleanup pending: " + str(exc)[:768], 1024
            )
            if not force:
                force = True
                continue
        # A live supervisor can recover even after a previous quota denial. Leave firmware armed.
        if (
            not stopping()
            and not requested
            and not command_cleanup_failed.is_set()
            and time.monotonic() >= next_recovery
        ):
            next_recovery = time.monotonic() + 60
            try:
                requested = recover_router(
                    config, "Monitor cleanup stalled", clock_offset=clock_offset, stopping=stopping
                )
            except (OSError, ValueError, RuntimeError) as exc:
                write_text_report(folder / "recovery-error.txt", str(exc)[:768], 1024)
        time.sleep(0.2)


# Run one supervisor, restarting only its own monitor child after failure/stall.
def supervise(config_path, config):
    from core.target_protocol import hook
    from core.target_selection import target_for

    folder = require_ram_filesystem(config["volatile_directory"])
    with lock_file(folder / "supervisor.lock", blocking=False):
        require_idle_monitor(folder)
        children = monitor_children(adopt=True)
        health = health_path(config)
        health.unlink(missing_ok=True)
        (folder / "supervisor-status.txt").unlink(missing_ok=True)
        stopping = False

        # Turn process signals into an orderly supervisor shutdown request.
        def stop(*_):
            nonlocal stopping
            stopping = True

        # Check both admission paths between bounded cleanup attempts.
        def stop_requested():
            return stopping or (folder / "stop.request").exists()

        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, stop)
        write_text_report(folder / "supervisor.pid", str(os.getpid()), 32)
        delay = 1
        clock_offset = time.time() - time.monotonic()
        watchdog = None
        try:
            control_factory = hook(target_for(config), "watchdog_control")
            if control_factory is not None:
                watchdog = FirmwareWatchdog(config, control_factory(config))
            while not stopping and not (folder / "stop.request").exists():
                # A failed xbus or reset utility may itself have left an adopted child.
                if command_cleanup_failed.is_set():
                    cleanup_monitor(
                        None, children, folder, True, stop_requested, watchdog, config, clock_offset
                    )
                    if stop_requested():
                        break
                began = heartbeat = time.monotonic()
                stalled = None
                planned = None
                planned_config = None
                next_plan_check = 0
                (folder / RECOVERY_REQUEST).unlink(missing_ok=True)
                health.unlink(missing_ok=True)
                with (folder / "service.log").open("ab") as log:
                    child = subprocess.Popen(
                        [
                            sys.executable,
                            "-m",
                            "core.monitor_service",
                            "--config",
                            str(config_path),
                        ],
                        cwd=Path(__file__).resolve().parents[1],
                        stdout=log,
                        stderr=log,
                        start_new_session=True,
                        env={**os.environ, "SEPTIC_MONITOR_PARENT": str(os.getpid())},
                    )
                try:
                    while (
                        child.poll() is None
                        and not stopping
                        and not (folder / "stop.request").exists()
                    ):
                        time.sleep(SUPERVISOR_POLL_SECONDS)
                        if stopping or (folder / "stop.request").exists():
                            break
                        if (folder / "service.log").stat().st_size > 65536:
                            os.truncate(folder / "service.log", 0)
                        heartbeat, report = progress_since(health, heartbeat)
                        if report is not None:
                            if watchdog and time.monotonic() - heartbeat <= config.get(
                                "health_timeout_seconds", HEALTH_TIMEOUT_SECONDS
                            ):
                                watchdog.refresh(heartbeat)
                            if command_cleanup_failed.is_set():
                                break
                            if (
                                report.get("planned_recovery")
                                and time.monotonic() >= next_plan_check
                            ):
                                next_plan_check = time.monotonic() + PLAN_CHECK_SECONDS
                                try:
                                    current = load(config_path, repair=False, blocking=False)
                                    if current.get("target") == config.get(
                                        "target"
                                    ) and reserve_plan(
                                        current, health, report, stop_requested, clock_offset
                                    ):
                                        planned, planned_config = report, current
                                        break
                                except (OSError, ValueError, RuntimeError) as exc:
                                    write_text_report(folder / "recovery-error.txt", str(exc), 1024)
                        if time.monotonic() - max(began, heartbeat) > config.get(
                            "health_timeout_seconds", HEALTH_TIMEOUT_SECONDS
                        ):
                            stalled = PROGRESS_STOPPED
                            break
                finally:
                    recovering = cleanup_monitor(
                        child,
                        children,
                        folder,
                        stalled,
                        stop_requested,
                        watchdog,
                        config,
                        clock_offset,
                    )
                    # A final publication during shutdown can still revoke a reserved reset.
                    if planned and not live_plan(health, planned):
                        planned = None
                    health.unlink(missing_ok=True)
                manual, stalled = exit_request(child.returncode, folder, stalled)
                manual = manual and capable(config, "automatic_reboot")
                if (stalled or manual or planned) and not recovering and not stop_requested():
                    try:
                        if manual or planned:
                            current = load(
                                config_path,
                                fallback=None if planned else config,
                                repair=False,
                                blocking=False,
                            )
                            if planned and (
                                not plan_eligible(current, planned["planned_recovery"])
                                or any(
                                    current.get(k) != planned_config.get(k)
                                    for k in (
                                        "target",
                                        "station_role",
                                        "power_cycle_output_active",
                                        "volatile_directory",
                                        "subscriptions_file",
                                    )
                                )
                            ):
                                raise RuntimeError("Power-cycle permission changed during shutdown")
                            if stop_requested():
                                break
                            target_for(current).reboot_router(current)
                            requested = True
                        else:
                            requested = recover_router(
                                load(config_path, fallback=config, repair=False, blocking=False),
                                stalled,
                                clock_offset=clock_offset,
                                stopping=stop_requested,
                            )
                        if requested:
                            for _ in range(600):
                                if stopping or (folder / "stop.request").exists():
                                    break
                                time.sleep(0.1)
                    except Exception as exc:
                        write_text_report(folder / "recovery-error.txt", str(exc), 1024)
                    delay = MAX_RESTART_SECONDS
                write_text_report(
                    folder / "supervisor-status.txt",
                    "Last child exit: %s\n" % child.returncode,
                    1024,
                )
                wait, delay = restart_delays(delay, time.monotonic() - began, stalled=bool(stalled))
                for _ in range(wait * 10):
                    if stopping or (folder / "stop.request").exists():
                        break
                    time.sleep(0.1)
        finally:
            try:
                if stop_requested() and watchdog and not watchdog.close():
                    write_text_report(folder / "supervisor-status.txt", WATCHDOG_STOP_FAILURE, 1024)
                if command_cleanup_failed.is_set():
                    cleanup_monitor(
                        None, children, folder, True, stop_requested, watchdog, config, clock_offset
                    )
            finally:
                (folder / "supervisor.pid").unlink(missing_ok=True)


# Find the heartbeat written by the active target.
def health_path(config):
    name = HOST_HEALTH_REPORT if capable(config, "simulated_equipment") else HEALTH_REPORT
    return Path(config["volatile_directory"]) / name


# Read both native progress markers and reject impossible monotonic values.
def health_report(path):
    report = json.loads(path.read_text())
    if not isinstance(report, dict):
        raise ValueError("Invalid monitor heartbeat")
    # Only the outer simulator host has one marker; a monitor must report both.
    first = report.get("monotonic")
    values = (
        first,
        first if path.name == HOST_HEALTH_REPORT else report.get("inspector"),
    )
    if any(
        type(value) not in (float, int) or not 0 < value <= time.monotonic() for value in values
    ):
        raise ValueError("Invalid monitor heartbeat")
    return min(values), report


# Status consumers need only the last verified common progress point.
def health_timestamp(path):
    return health_report(path)[0]


# Validate the exact supervisor invocation before using a stored PID.
def supervisor_pid(pidfile, config_path):
    try:
        pid = int(pidfile.read_text())
        if pid <= 1:
            return None
        args = (Path("/proc") / str(pid) / "cmdline").read_bytes().rstrip(b"\0").split(b"\0")
    except (FileNotFoundError, ValueError):
        return None
    expected = [
        b"-m",
        b"core.service_control",
        b"--config",
        os.fsencode(str(config_path)),
        b"supervise",
    ]
    return pid if args[1:] == expected else None


# Firmware expects a nonzero status until a live supervisor has fresh monitor progress.
def service_status(config, config_path):
    folder = Path(config["volatile_directory"])
    if supervisor_pid(folder / "supervisor.pid", config_path) is None:
        if supervisor_running(folder) or monitor_running(folder):
            return "Monitor runtime owned without verified supervision", 1
        if (folder / "watchdog.active").exists():
            return WATCHDOG_STOP_FAILURE, 1
        return "Stopped", 1
    if (folder / "stop.request").exists():
        return "Stopping", 1
    try:
        heartbeat = health_timestamp(health_path(config))
    except (OSError, ValueError, OverflowError, RecursionError):
        return "Starting or recovering", 1
    if time.monotonic() - heartbeat > config.get("health_timeout_seconds", HEALTH_TIMEOUT_SECONDS):
        return "Monitor health is stale", 1
    return "Running", 0


# Check the supervisor's actual lifetime lease, including its process-tree cleanup.
def supervisor_running(folder):
    if not folder.exists():
        return False
    try:
        with lock_file(folder / "supervisor.lock", blocking=False):
            return False
    except BlockingIOError:
        return True


# Independently check the service and offline-operation lease, without trusting a PID.
def monitor_running(folder):
    if not folder.exists():
        return False
    try:
        with lock_file(folder / "monitor.lock", blocking=False):
            return False
    except BlockingIOError:
        return True


# Block stop acknowledgment, uninstall and replacement while any monitor owns this runtime.
def require_idle_monitor(folder):
    if monitor_running(folder):
        raise RuntimeError("Monitor runtime is still owned without verified supervision")


# Report an earlier failed stop even if the process has since exited.
def confirm_watchdog_stopped(folder, config):
    try:
        status = (folder / "supervisor-status.txt").read_text()
    except FileNotFoundError:
        status = ""
    require_idle_monitor(folder)
    if status == WATCHDOG_STOP_FAILURE or (folder / "watchdog.active").exists():
        raise RuntimeError(WATCHDOG_STOP_FAILURE)


# A separate deliberate STOP can clear a registration left by a dead supervisor.
def retry_watchdog_stop(folder, config):
    from core.target_protocol import hook
    from core.target_selection import target_for

    require_idle_monitor(folder)
    marker = folder / "watchdog.active"
    if not marker.exists():
        return
    factory = hook(target_for(config), "watchdog_control")
    control = factory(config) if factory else None
    if control is None:
        raise RuntimeError(WATCHDOG_STOP_FAILURE)
    try:
        # Respect the rate limit even if the previous owner died during an xbus call.
        time.sleep(1)
        control(0)
        marker.unlink(missing_ok=True)
        (folder / "supervisor-status.txt").unlink(missing_ok=True)
    except (OSError, ValueError, RuntimeError) as exc:
        raise RuntimeError(WATCHDOG_STOP_FAILURE) from exc


# Request shutdown and wait for the verified supervisor to release its lifetime lease.
def stop_service(config, config_path):
    folder = require_ram_filesystem(config["volatile_directory"])
    pidfile = folder / "supervisor.pid"
    pid = supervisor_pid(pidfile, config_path)
    if pid is None:
        if supervisor_running(folder):
            raise RuntimeError(
                "A monitor supervisor holds this runtime, but its identity could not be verified"
            )
        retry_watchdog_stop(folder, config)
        confirm_watchdog_stopped(folder, config)
        return
    # The supervisor checks this marker itself, so a reused PID cannot be signalled.
    (folder / "stop.request").touch()
    # Outlast the supervisor's poll, child wait and reap (core.shutdown).
    deadline = time.monotonic() + STOP_SERVICE_SECONDS
    while time.monotonic() < deadline:
        if not supervisor_running(folder):
            confirm_watchdog_stopped(folder, config)
            return
        time.sleep(0.1)
    raise TimeoutError("Monitor did not stop; inspect RAM service.log before retrying")


# Launch one supervisor and wait for it to publish its own PID under the lifetime lease.
def start_service(folder, config_path):
    pidfile = folder / "supervisor.pid"
    if supervisor_running(folder):
        raise RuntimeError("Another monitor supervisor already owns this runtime")
    require_idle_monitor(folder)
    pidfile.unlink(missing_ok=True)
    (folder / "stop.request").unlink(missing_ok=True)
    child = subprocess.Popen(
        [sys.executable, "-m", "core.service_control", "--config", str(config_path), "supervise"],
        cwd=Path(__file__).resolve().parents[1],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    deadline = time.monotonic() + SUPERVISOR_START_SECONDS
    while time.monotonic() < deadline:
        code = child.poll()
        if code is not None:
            raise RuntimeError(f"Monitor supervisor exited during startup (exit {code})")
        if supervisor_pid(pidfile, config_path) == child.pid:
            return
        time.sleep(0.05)
    # Fence delayed work even if the child has only just acquired the supervisor lease.
    (folder / "stop.request").touch()
    try:
        child.terminate()
    except ProcessLookupError:
        pass
    try:
        child.wait(timeout=1)
    except subprocess.TimeoutExpired:
        pass  # Leave its normal shutdown and child reaping intact.
    raise TimeoutError("Monitor supervisor did not acknowledge startup")


# Serialize caller commands independently of the supervisor and monitor worker leases.
def lifecycle(config_path, config, operation, before_start=None, after_stop=None):
    folder = require_ram_filesystem(config["volatile_directory"])
    if operation == "status":
        return service_status(config, config_path)
    deadline = time.monotonic() + LIFECYCLE_ADMISSION_SECONDS
    with ExitStack() as scope:
        while True:
            try:
                scope.enter_context(lock_file(folder / "lifecycle.lock", blocking=False))
                break
            except BlockingIOError:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return (
                        "Another monitor lifecycle command is in progress; check status before retrying",
                        1,
                    )
                time.sleep(min(0.05, remaining))
        if operation in ("stop", "restart"):
            stop_service(config, config_path)
            if after_stop is not None:
                after_stop()
        if operation in ("start", "restart"):
            from core.target_selection import target_for
            from core.target_protocol import hook

            validate_target = hook(target_for(config), "validate_config")
            if validate_target is not None:
                validate_target(config)
            if supervisor_pid(folder / "supervisor.pid", config_path) is not None:
                return service_status(config, config_path)
            require_idle_monitor(folder)
            if before_start is not None:
                before_start()
            start_service(folder, config_path)
            return "Monitor supervisor requested", 0
    return "", 0


# Dispatch lifecycle requests without depending on a systemd installation.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("operation", choices=("start", "stop", "restart", "status", "supervise"))
    args = parser.parse_args()
    path = Path(args.config).resolve()
    from core.configuration import service_config

    try:
        config = service_config(path, args.operation)
    except (OSError, ValueError) as exc:
        raise SystemExit(str(exc)) from None
    if args.operation == "supervise":
        supervise(path, config)
    else:
        status, code = lifecycle(path, config, args.operation)
        if status:
            print(status)
        raise SystemExit(code)


if __name__ == "__main__":
    main()
