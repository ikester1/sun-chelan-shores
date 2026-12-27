"""Shared Linux observations, diagnostic rules and STATUS DETAILS; no pump control.

Collection runs on a separate worker. Reports and trend baselines live in RAM.
Adapters supply only device-specific observations or simulator overrides.
"""

from core.stall_watch import monitored, DIAGNOSTICS
from core.shutdown import CommandCleanupError, REAP_SECONDS, command_cleanup_failed
import copy
import json
import math
import os
from pathlib import Path
import threading
from core.intervals import format_interval
from core.software_version import VERSION

# Public rendering imports remain compatible; this module owns observations only.
from core import sms_text as wording
from core.sms_text import (
    sysinfo_message as sysinfo_message,
    monitor_info_lines as monitor_info_lines,
    station_info_lines as station_info_lines,
)
from core.target_selection import capable


# The long-running monitor binds its shutdown event before starting workers.
command_stop = None


# Keep ownership of the leader until its group is signalled, then allow one bounded reap.
def _stop_command(process, stop):
    import signal
    import subprocess

    try:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        finally:
            process.wait(timeout=REAP_SECONDS)
    except (OSError, subprocess.TimeoutExpired) as exc:
        # Submission failures are normally retryable. An unresolved child needs its supervisor.
        command_cleanup_failed.set()
        if stop is not None:
            stop.set()
        raise CommandCleanupError(
            "Command cleanup failed. Further commands are suspended."
        ) from exc


# Bound vendor-command time and output while keeping diagnostic text in RAM only.
def command_output(command, timeout=15, limit=16384, separate_stderr=False):
    import select
    import subprocess
    from core.stall_watch import real_time

    if type(timeout) not in (int, float) or not 0 < timeout <= threading.TIMEOUT_MAX:
        raise ValueError(
            "Command timeout must be a finite positive number within the system wait limit"
        )
    stop = command_stop
    if command_cleanup_failed.is_set():
        raise CommandCleanupError(
            "Previous command cleanup failed. Further commands are suspended."
        )
    if stop is not None and stop.is_set():
        raise InterruptedError("Monitor is stopping")
    deadline = real_time() + timeout
    completed = False
    process = subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE if separate_stderr else subprocess.STDOUT,
        start_new_session=True,
    )
    try:
        active = [process.stdout] + ([process.stderr] if separate_stderr else [])
        buffers = {stream: bytearray() for stream in active}
        while True:
            if stop is not None and stop.is_set():
                raise InterruptedError("Monitor is stopping")
            remaining = deadline - real_time()
            if remaining <= 0:
                raise TimeoutError("Command timed out after %g seconds" % timeout)
            interval = min(0.2, remaining) if stop is not None else remaining
            if not active:
                try:
                    code = process.wait(timeout=interval)
                except subprocess.TimeoutExpired:
                    continue
                completed = True
                return {
                    "exit_code": code,
                    "output": buffers[process.stdout].decode("utf-8", errors="replace").strip(),
                }
            for stream in select.select(active, [], [], interval)[0]:
                chunk = os.read(stream.fileno(), 4096)
                if not chunk:
                    active.remove(stream)
                    continue
                buffers[stream].extend(chunk)
                if sum(map(len, buffers.values())) > limit:
                    raise ValueError("Command diagnostic output exceeded limit")
    finally:
        try:
            if not completed:
                _stop_command(process, stop)
        finally:
            try:
                process.stdout.close()
            finally:
                if process.stderr is not None:
                    process.stderr.close()


# Read a small pseudo-file without permitting unbounded output.
def read_small(path, limit=65536):
    with open(path) as stream:
        text = stream.read(limit + 1)
    if len(text) > limit:
        raise ValueError("Diagnostic input exceeds limit")
    return text


# Describe usable space without following a recursive directory tree.
def filesystem(path):
    path = Path(path).expanduser()
    while not path.exists() and path != path.parent:
        path = path.parent
    stat = os.statvfs(path)
    return {
        "path": str(path),
        "free_bytes": stat.f_bavail * stat.f_frsize,
        "total_bytes": stat.f_blocks * stat.f_frsize,
        "free_inodes": stat.f_favail,
        "total_inodes": stat.f_files,
    }


# Read ordinary Linux metrics identically on Ubuntu and the device.
def linux_observations(config, proc=Path("/proc")):
    result, errors = {}, {}
    try:
        result["device_uptime_seconds"] = float(read_small(proc / "uptime").split()[0])
        result["boot_id"] = read_small(proc / "sys/kernel/random/boot_id").strip()
    except (OSError, ValueError, IndexError) as exc:
        errors["device_uptime_seconds"] = str(exc)
    try:
        mem = {
            line.split(":", 1)[0]: int(line.split()[1]) * 1024
            for line in read_small(proc / "meminfo").splitlines()
            if ":" in line
        }
        result["ram"] = {"available_bytes": mem.get("MemAvailable"), "total_bytes": mem["MemTotal"]}
    except (OSError, ValueError, IndexError, KeyError) as exc:
        errors["ram"] = str(exc)
    try:
        status = dict(
            line.split(":", 1)
            for line in read_small(proc / "self/status").splitlines()
            if ":" in line
        )
        result["monitor_rss_bytes"] = int(status["VmRSS"].split()[0]) * 1024
        result["monitor_threads"] = int(status["Threads"].strip())
        result["open_files"] = len(os.listdir(proc / "self/fd"))
        result["process_count"] = sum(name.isdigit() for name in os.listdir(proc))
        result["cpu_load"] = float(read_small(proc / "loadavg").split()[0])
        cpu = list(map(int, read_small(proc / "stat").splitlines()[0].split()[1:]))
        result["cpu_ticks"] = {
            "busy": sum(cpu[:8]) - cpu[3] - (cpu[4] if len(cpu) > 4 else 0),
            "total": sum(cpu[:8]),
        }
    except (OSError, ValueError, IndexError, KeyError) as exc:
        errors["process"] = str(exc)
    for key, path in (
        ("storage", config["subscriptions_file"]),
        ("temporary", config["volatile_directory"]),
    ):
        try:
            result[key] = filesystem(path)
        except (OSError, ValueError) as exc:
            errors[key] = str(exc)
    # Fixed known files only: inspect log growth without scanning storage.
    result["files"] = {}
    for name in ("service.log", "status.txt"):
        try:
            result["files"][name] = (Path(config["volatile_directory"]) / name).stat().st_size
        except OSError:
            pass
    result["errors"] = errors
    result["source"] = "Linux host" if capable(config, "simulated_equipment") else "Device Linux"
    return result


# Keep a failed/unsupported measurement distinct from a healthy zero.
def finite(value, minimum=0):
    return type(value) in (int, float) and math.isfinite(value) and value >= minimum


# Turn observations into a small consistent set of findings for SMS and browser use.
def evaluate(observation, config):
    findings = []

    # Attach one concise, actionable problem rather than raising an operational alarm.
    def warn(code, message, action):
        findings.append({"code": code, "message": message, "action": action})

    for key, label in (("storage", "Storage"), ("temporary", "Temporary storage")):
        field = observation.get(key)
        if (
            not isinstance(field, dict)
            or not finite(field.get("total_bytes"))
            or field["total_bytes"] <= 0
            or not finite(field.get("free_bytes"))
        ):
            continue
        if field["free_bytes"] / field["total_bytes"] < 0.1:
            warn(
                key + "_low",
                wording.diagnostic_nearly_full(label),
                wording.DIAGNOSTIC_OPEN_DETAILS_TO_IDENTIFY_GROWING_FILES_ASK_THE,
            )
        if (
            finite(field.get("total_inodes"))
            and field["total_inodes"] > 0
            and finite(field.get("free_inodes"))
            and field["free_inodes"] / field["total_inodes"] < 0.05
        ):
            warn(
                key + "_inodes",
                wording.diagnostic_has_few_file_slots_left(label),
                wording.DIAGNOSTIC_ASK_THE_SOFTWARE_MAINTAINER_TO_CHECK_FOR_ACCUMULATING,
            )
    ram = observation.get("ram")
    if (
        isinstance(ram, dict)
        and finite(ram.get("available_bytes"))
        and finite(ram.get("total_bytes"))
        and ram["total_bytes"] > 0
        and ram["available_bytes"] / ram["total_bytes"] < 0.1
    ):
        warn(
            "ram_low",
            wording.DIAGNOSTIC_AVAILABLE_MEMORY_IS_LOW,
            wording.DIAGNOSTIC_REVIEW_PROCESS_MEMORY_AND_RECENT_GROWTH_IN_DETAILS,
        )
    growth = observation.get("monitor_rss_growth_bytes")
    if finite(growth) and growth > 8 * 1024 * 1024:
        warn(
            "memory_growth",
            wording.diagnostic_monitor_memory_has_grown_by(growth),
            wording.DIAGNOSTIC_COMPARE_LATER_READINGS_SUSTAINED_GROWTH_NEEDS_SOFTWARE_REVIEW,
        )
    for key, limit, label in (
        ("open_files_growth", 128, "Open file/connection count"),
        ("monitor_threads_growth", 32, "Monitor thread count"),
    ):
        if finite(observation.get(key)) and observation[key] >= limit:
            warn(
                key,
                wording.diagnostic_has_grown_substantially(label),
                wording.DIAGNOSTIC_REVIEW_THE_SOFTWARE_FOR_WORK_OR_CONNECTIONS_THAT,
            )
    if observation.get("files", {}).get("service.log", 0) > 131072:
        warn(
            "log_growth",
            wording.DIAGNOSTIC_SERVICE_LOG_EXCEEDS_ITS_EXPECTED_LIMIT,
            wording.DIAGNOSTIC_ASK_THE_SOFTWARE_MAINTAINER_TO_CHECK_LOG_TRUNCATION,
        )
    if observation.get("sustained_cpu_high"):
        warn(
            "cpu_high",
            wording.DIAGNOSTIC_CPU_USE_HAS_STAYED_HIGH,
            wording.DIAGNOSTIC_REVIEW_PROCESSES_IN_THE_DEVICE_DIAGNOSTIC_PAGES,
        )
    if finite(observation.get("temperature_c"), minimum=-100) and observation[
        "temperature_c"
    ] >= config.get("diagnostics", {}).get("temperature_warning_c", 60):
        warn(
            "temperature",
            wording.DIAGNOSTIC_DEVICE_TEMPERATURE_IS_HIGH,
            wording.DIAGNOSTIC_CHECK_ENCLOSURE_CONDITIONS_VERIFY_COMPONENT_TEMPERATURE_MARGINS,
        )
    if str(observation.get("sim_state", "")).lower() in (
        "pin required",
        "sim pin",
        "sim puk",
        "puk required",
        "not inserted",
        "absent",
        "not ready",
        "blocked",
    ):
        warn(
            "sim_not_ready",
            wording.diagnostic_sim_is_not_ready(observation),
            wording.DIAGNOSTIC_OPEN_DEVICE_SETTINGS_DIAGNOSTICS_TO_CHECK_SIM_ACTIVATION,
        )
    if observation.get("cellular", {}).get("registered") is False:
        warn(
            "cellular",
            wording.DIAGNOSTIC_NOT_REGISTERED_ON_THE_CELLULAR_NETWORK,
            wording.DIAGNOSTIC_CHECK_THE_SIM_ANTENNAS_AND_SERVICE_USING_DEVICE,
        )
    if observation.get("clock", {}).get("verified") is False:
        warn(
            "clock",
            wording.DIAGNOSTIC_CLOCK_ACCURACY_UNVERIFIED,
            wording.DIAGNOSTIC_CHECK_CLOCK_AND_TIME_RECOVERY_BEFORE_RELYING_ON,
        )
    return findings


# Format capacities compactly; do not add needless decimal precision.
def size(value):
    if not finite(value):
        return "unavailable"
    for unit, scale in (("GB", 1024**3), ("MB", 1024**2), ("KB", 1024), ("bytes", 1)):
        if value >= scale:
            return "%d %s" % (value // scale, unit)
    return "0 bytes"


class SystemInformation:
    # Bind shared diagnostics to one engine with injectable collection for safe tests.
    def __init__(self, engine, collector=linux_observations):
        self.engine, self.collector = engine, collector
        self.lock = threading.RLock()
        self.report = {
            "version": VERSION,
            "available": False,
            "findings": [],
            "note": "Waiting for diagnostic collection",
        }
        self.previous = None
        self.high_cpu_since = None
        self.baseline = None
        self.baseline_path = Path(engine.c["volatile_directory"]) / "diagnostic-baseline.json"

    # Collect without the engine lock, then atomically replace a bounded cached report.
    @monitored(DIAGNOSTICS)
    def collect(self, now=None, mono=None):
        now = self.engine.clock.time() if now is None else now
        mono = self.engine.clock.monotonic() if mono is None else mono
        self.engine.check_storage()
        observation = self.collector(self.engine.c)
        from core.target_selection import target_for
        from core.target_protocol import hook

        device = hook(target_for(self.engine.c), "system_observations")
        if device is not None:
            observation = device(self.engine.c, observation)
        if not isinstance(observation, dict):
            raise ValueError("Diagnostic collector must return an object")
        # Normalize malformed optional fields before evaluating or formatting.
        for key in (
            "cellular",
            "clock",
            "sms_totals",
            "storage",
            "temporary",
            "ram",
            "cpu_ticks",
            "files",
            "errors",
        ):
            if not isinstance(observation.get(key), dict):
                observation[key] = {}
        if not all(finite(observation["cpu_ticks"].get(k)) for k in ("busy", "total")):
            observation.pop("cpu_ticks", None)
        observation.setdefault("clock", {})["verified"] = observation["clock"].get("verified")
        boot = observation.get("boot_id")
        if self.baseline is None:
            try:
                saved = json.loads(read_small(self.baseline_path, 4096))
                if saved.get("boot_id") == boot and boot:
                    self.baseline = saved
            except (OSError, ValueError):
                pass
        if not self.baseline or self.baseline.get("boot_id") != boot:
            self.baseline = {
                "boot_id": boot,
                "storage_free": observation.get("storage", {}).get("free_bytes"),
                "temporary_free": observation.get("temporary", {}).get("free_bytes"),
            }
            if boot:
                from core.storage import write_text_report

                write_text_report(self.baseline_path, json.dumps(self.baseline), 4096)
        for key in ("storage", "temporary"):
            field = observation.get(key)
            total = field.get("total_bytes") if isinstance(field, dict) else None
            if finite(total) and total > 0 and self.baseline.get(key + "_total") != total:
                self.baseline[key + "_free"] = field.get("free_bytes")
                self.baseline[key + "_total"] = total
                if boot:
                    from core.storage import write_text_report

                    write_text_report(self.baseline_path, json.dumps(self.baseline), 4096)
            start = self.baseline.get(key + "_free")
            if isinstance(field, dict) and finite(start) and finite(field.get("free_bytes")):
                field["used_growth_bytes"] = start - field["free_bytes"]
        # Process memory baseline is deliberately per process, not device boot.
        if self.previous is None:
            self.rss_baseline = observation.get("monitor_rss_bytes")
            self.process_baseline = {
                key: observation.get(key) for key in ("open_files", "monitor_threads")
            }
        if finite(observation.get("monitor_rss_bytes")) and finite(self.rss_baseline):
            observation["monitor_rss_growth_bytes"] = (
                observation["monitor_rss_bytes"] - self.rss_baseline
            )
        for key, start in self.process_baseline.items():
            if finite(start) and finite(observation.get(key)):
                observation[key + "_growth"] = observation[key] - start
        ticks = observation.get("cpu_ticks")
        if (
            isinstance(ticks, dict)
            and self.previous
            and isinstance(self.previous.get("cpu_ticks"), dict)
        ):
            old = self.previous["cpu_ticks"]
            total = ticks.get("total", 0) - old.get("total", 0)
            if total > 0:
                observation["cpu_percent"] = max(
                    0, min(100, 100 * (ticks.get("busy", 0) - old.get("busy", 0)) / total)
                )
        if finite(observation.get("cpu_percent")) and observation["cpu_percent"] >= 90:
            if self.high_cpu_since is None:
                self.high_cpu_since = mono
        else:
            self.high_cpu_since = None
        observation["sustained_cpu_high"] = (
            self.high_cpu_since is not None and mono - self.high_cpu_since >= 60
        )
        findings = evaluate(observation, self.engine.c)
        # Use existing resource findings; missing readings cannot establish recovery.
        fields = {
            "storage_low": ("storage", "free_bytes"),
            "temporary_low": ("temporary", "free_bytes"),
            "storage_inodes": ("storage", "free_inodes"),
            "temporary_inodes": ("temporary", "free_inodes"),
            "ram_low": ("ram", "available_bytes"),
        }
        with self.engine.lock:
            prior = set(self.engine.problem_details.monitor_active.get("resource_problem", ()))
            bad = {item["code"] for item in findings}
            for code, (group, key) in fields.items():
                value = observation[group].get(key)
                total = observation[group].get(
                    "total_inodes" if key == "free_inodes" else "total_bytes"
                )
                if code in bad:
                    prior.add(code)
                elif finite(value) and finite(total) and total > 0:
                    prior.discard(code)
            clock = observation["clock"].get("verified")
            if clock is True:
                prior.discard("clock")
            elif clock is False and (self.previous or {}).get("clock", {}).get("verified") is False:
                prior.add("clock")
            self.engine.monitor_problem("resource_problem", tuple(sorted(prior)) or None, now)
        self.previous = copy.deepcopy(observation)
        report = {
            "version": VERSION,
            "available": True,
            "collected_at": now,
            "collected_mono": mono,
            "observations": observation,
            "findings": findings,
        }
        try:
            from core.durable_records import read_pair
            from core.power_cycle import ANNUAL_REASON

            recovery = read_pair(
                Path(self.engine.c["subscriptions_file"]).expanduser().parent / "recovery.json",
                legacy=True,
            )[1]
            report["annual_power_cycle_year"] = recovery.get("annual_year")
            if recovery.get("reason") and recovery["reason"] != ANNUAL_REASON:
                report["findings"].append(
                    {
                        "code": "monitor_recovery",
                        "message": wording.monitor_recovery_finding(
                            recovery["reason"], recovery.get("blocked", False)
                        ),
                        "action": wording.DIAGNOSTIC_REVIEW_MONITOR_PROGRESS_AND_REBOOT_HISTORY,
                    }
                )
        except (OSError, ValueError, KeyError, TypeError):
            pass
        try:
            error = read_small(
                Path(self.engine.c["volatile_directory"]) / "recovery-error.txt", limit=1024
            ).strip()
            if error:
                report["recovery_error"] = error
        except (OSError, ValueError):
            pass
        with self.lock:
            self.report = report
        return self.snapshot(now, mono)

    # Merge only short memory snapshots; never run hardware commands for a STATUS DETAILS request.
    def snapshot(self, now=None, mono=None):
        now = self.engine.clock.time() if now is None else now
        mono = self.engine.clock.monotonic() if mono is None else mono
        with self.lock:
            report = copy.deepcopy(self.report)
        report["software_restarts"] = self.engine.software_restarts
        report["display_timezone"] = self.engine.c.get("display_timezone", "UTC")
        report["monitor_uptime_seconds"] = max(0, mono - self.engine.started_mono)
        report["target"] = self.engine.c.get("target")
        age = (
            max(0, mono - report["collected_mono"])
            if report.get("collected_mono") is not None
            else None
        )
        report["age_seconds"] = age
        if age is None or age > 45:
            report["findings"].append(
                {
                    "code": "diagnostics_stale",
                    "message": wording.DIAGNOSTIC_DIAGNOSTIC_READINGS_UNAVAILABLE_OR_STALE,
                    "action": wording.DIAGNOSTIC_OPEN_DIAGNOSTICS_AND_CHECK_WHETHER_THE_COLLECTION_WORKER,
                }
            )
        with self.engine.lock:
            state = self.engine.s
            report["input_age_seconds"] = self.engine.input_age(mono)
            control = getattr(self.engine, "control", None)
            observed = getattr(control, "last_good_acquisition_mono", None)
            if finite(observed):
                report["input_age_seconds"] = mono - observed if mono >= observed else None
            report["input_quality"] = state.get("quality")
            report["monitor_mode"] = state.get("monitor_mode", "NORMAL")
            if report["monitor_mode"] == "PLUMBER":
                report["findings"].append(
                    {
                        "code": "inspection",
                        "message": wording.DIAGNOSTIC_INSPECTION_MODE_IS_ACTIVE,
                        "action": wording.DIAGNOSTIC_VISIT,
                    }
                )
            elif (
                report["input_age_seconds"] is None
                or report["input_age_seconds"] > self.engine.c["status_max_age_seconds"]
            ):
                report["findings"].append(
                    {
                        "code": "inputs_stale",
                        "message": wording.DIAGNOSTIC_NO_FRESH_INPUT_READINGS,
                        "action": wording.DIAGNOSTIC_CHECK_INPUT_MODULE_POWER_AND_ITS_CONNECTION_TO,
                    }
                )
            report["saved_data"] = copy.deepcopy(state.get("counter_snapshot", {}))
            saved = self.engine.counter_store.saved
            current = {
                pump: {
                    key: state["pumps"][pump][key] for key in ("starts", "observed_runtime_seconds")
                }
                for pump in ("pump1", "pump2")
            }
            previous = self.engine.counter_store.saved_activity
            rows = self.engine.activity.rows
            dirty = saved != current or (rows != previous[3:] if previous else any(rows[2]))
            report["saved_data"]["unsaved_totals"] = dirty
            report["saved_data"]["next_save_in_seconds"] = max(
                0, self.engine.counter_store.next_due - mono
            )
            if dirty and mono - self.engine.counter_store.next_due > 60:
                report["findings"].append(
                    {
                        "code": "save_overdue",
                        "message": wording.DIAGNOSTIC_CHANGED_PUMP_TOTALS_ARE_OVERDUE_FOR_SAVING,
                        "action": wording.DIAGNOSTIC_CHECK_STORAGE_WORKER_HEALTH_AND_PERSISTENT_STORAGE_DO,
                    }
                )
            if getattr(getattr(self.engine, "deadlines", None), "checkpoint_stalled", False):
                report["findings"].append(
                    {
                        "code": "checkpoint_stalled",
                        "message": wording.DIAGNOSTIC_CHECKPOINT_WORKER_STALLED,
                        "action": wording.DIAGNOSTIC_CHECK_STORAGE_WORKER_HEALTH_AND_PERSISTENT_STORAGE_DO,
                    }
                )
            if report["saved_data"].get("error"):
                report["findings"].append(
                    {
                        "code": "save_failed",
                        "message": wording.DIAGNOSTIC_PUMP_TOTALS_COULD_NOT_BE_SAVED,
                        "action": wording.DIAGNOSTIC_CHECK_PERSISTENT_STORAGE_AND_ASK_THE_SOFTWARE_MAINTAINER,
                    }
                )
            report["sms"] = self.engine.messages.diagnostics(mono)
            report["sms"]["last_received_at"] = getattr(self.engine, "last_sms_received_at", None)
            incoming = getattr(self.engine, "incoming_sms", None)
            if incoming is not None:
                report["sms"]["incoming_processing_failures"] = incoming.failure_status()
            if report["sms"]["terminal_unsent"] or report["sms"]["rejected"]:
                report["findings"].append(
                    {
                        "code": "sms_not_sent",
                        "message": wording.DIAGNOSTIC_SOME_TEXT_MESSAGES_COULD_NOT_BE_SENT,
                        "action": wording.DIAGNOSTIC_CHECK_THE_MODEM_WEB_INTERFACE_AND_QUEUE_CAPACITY,
                    }
                )
            if report["sms"]["oldest_age_seconds"] > 120:
                report["findings"].append(
                    {
                        "code": "sms_backlog",
                        "message": wording.DIAGNOSTIC_TEXT_MESSAGES_ARE_WAITING_TO_SEND,
                        "action": wording.DIAGNOSTIC_CHECK_THE_MODEM_WEB_INTERFACE,
                    }
                )
        from core.power_cycle import ANNUAL_REASON

        if (
            getattr(self.engine, "recovery_reason", None)
            and self.engine.recovery_reason != ANNUAL_REASON
        ):
            report["findings"].append(
                {
                    "code": "monitor_recovery",
                    "message": wording.monitor_recovery_finding(self.engine.recovery_reason),
                    "action": wording.DIAGNOSTIC_REVIEW_MONITOR_PROGRESS_AND_REBOOT_HISTORY,
                }
            )
        report["sections"] = diagnostic_sections(report)
        return report

    # Refresh at a modest cadence on a worker independent of alarm acquisition.
    def run(self, stop):
        while not stop.is_set():
            try:
                self.collect()
                self.engine.monitor_problem("diagnostic_exception", None)
            except Exception as exc:
                if not isinstance(exc, (OSError, TimeoutError, ValueError)):
                    self.engine.monitor_problem("diagnostic_exception", ())
                with self.lock:
                    self.report = {
                        "version": VERSION,
                        "available": False,
                        "findings": [],
                        "note": str(exc)[:512],
                    }
            stop.wait(15)


# Present supported diagnostic readings with shared labels, units and honest unknowns.
def diagnostic_sections(report, station=None):
    observation = report.get("observations", {})

    # Reject malformed compound values instead of displaying protocol structures.
    def text(value):
        return str(value) if type(value) in (str, int, float) and str(value) else "Unavailable"

    # Use the common duration formatter for every elapsed interval.
    def duration(value):
        return format_interval(value) if finite(value) else "Unavailable"

    # Distinguish missing evidence from a measured yes/no result.
    def verified(value):
        return "Verified" if value is True else "Not verified" if value is False else "Unverified"

    # Format only real timestamps; do not display zero as a real previous event.
    def timestamp(value):
        from core.sms_text import display_timestamp

        if not finite(value) or value <= 0:
            return "Not observed this session"
        return display_timestamp(value, report.get("display_timezone", "UTC"))

    cell = observation.get("cellular", {})
    sms = report.get("sms", {})
    totals = observation.get("sms_totals", {})
    counts = totals.get("scope") == "all_device_since_boot" and all(
        type(totals.get(k)) is int and totals[k] >= 0 for k in ("sent", "received")
    )
    sections = [
        {
            "title": "Software and Monitor",
            "rows": [
                ["Monitor software", report.get("version", VERSION)],
                ["Monitor software restarts", text(report.get("software_restarts"))],
                ["Program", "Stopped" if report.get("monitor_running") is False else "Running"],
                ["Monitor active for", duration(report.get("monitor_uptime_seconds"))],
                ["Device powered for", duration(observation.get("device_uptime_seconds"))],
                ["Last annual power-cycle attempt", text(report.get("annual_power_cycle_year"))],
                [
                    "Reset attempt problem",
                    text(report.get("recovery_error"))
                    if report.get("recovery_error")
                    else "None reported",
                ],
                ["Diagnostic readings age", duration(report.get("age_seconds"))],
                [
                    "Readings describe",
                    "Ubuntu simulator host unless overridden"
                    if report.get("target") == "simulator"
                    else "Installed monitor",
                ],
                ["Clock synchronization", verified(observation.get("clock", {}).get("verified"))],
            ],
        },
        {
            "title": "Input Readings",
            "rows": [
                [
                    "Latest successful read",
                    duration(report.get("input_age_seconds")) + " ago"
                    if finite(report.get("input_age_seconds"))
                    else "Unavailable",
                ],
                ["Input condition", text(report.get("input_quality"))],
                ["Monitoring mode", text(report.get("monitor_mode"))],
            ],
        },
        {
            "title": "Cellular Service",
            "rows": [
                [
                    "Network registration",
                    "Registered"
                    if cell.get("registered") is True
                    else "Not registered"
                    if cell.get("registered") is False
                    else "Unverified",
                ],
                ["Operator", text(cell.get("operator"))],
                ["Signal strength", text(cell.get("signal"))],
                ["SIM condition", text(observation.get("sim_state"))],
                [
                    "Internal temperature",
                    ("%g C" % observation["temperature_c"])
                    if finite(observation.get("temperature_c"), -100)
                    else "Unavailable",
                ],
            ],
        },
        {
            "title": "Text Messages",
            "rows": [
                [
                    "All-device SMS sent since power-up",
                    str(totals["sent"]) if counts else "Unavailable",
                ],
                [
                    "All-device SMS received since power-up",
                    str(totals["received"]) if counts else "Unavailable",
                ],
                ["Monitor messages waiting", text(sms.get("pending"))],
                ["Oldest queued message", duration(sms.get("oldest_age_seconds"))],
                ["Monitor queue rejections", text(sms.get("rejected"))],
                ["Messages not submitted since software start", text(sms.get("terminal_unsent"))],
                ["Last unsuccessful outcome", timestamp(sms.get("last_unsent_at"))],
                ["Last send attempt", timestamp(sms.get("last_attempt_at"))],
                ["Last successful submission", timestamp(sms.get("last_part_submitted_at"))],
                ["Last received request", timestamp(sms.get("last_received_at"))],
            ],
        },
    ]
    sections[-1]["rows"].append(
        ["API send failures since software start", str(sms.get("failure_count", 0))]
    )
    incoming = sms.get("incoming_processing_failures")
    if incoming is not None:
        sections[-1]["rows"].append(
            ["Incoming processing failures since software start", str(incoming["count"])]
        )
    storage = []
    for key, label in (("storage", "Storage"), ("temporary", "Temporary storage")):
        field = observation.get(key, {})
        storage.extend(
            [
                [label + " free", size(field.get("free_bytes"))],
                [label + " capacity", size(field.get("total_bytes"))],
                [label + " used growth since baseline", size(field.get("used_growth_bytes"))],
                [label + " file slots remaining", text(field.get("free_inodes"))],
            ]
        )
    saved = report.get("saved_data", {})
    storage.extend(
        [
            [
                "Pump totals awaiting save",
                "Yes"
                if saved.get("unsaved_totals") is True
                else "No"
                if saved.get("unsaved_totals") is False
                else "Unavailable",
            ],
            ["Next scheduled totals save", duration(saved.get("next_save_in_seconds"))],
            [
                "Totals save problem",
                text(saved.get("error")) if saved.get("error") else "None reported",
            ],
        ]
    )
    if station is not None:
        signals = []
        for line in wording.float_lines(station):
            label, _, value = line.partition(": ")
            signals.append([label, value])
        sections.insert(2, {"title": "Tank and Controller", "rows": signals})
        totals = [wording.pump_totals_start_line(station), *wording.pump_totals_lines(station)]
        storage.insert(0, ["Approximate Pump Totals", "\n".join(totals)])
    sections.append({"title": "Storage and Pump Totals", "rows": storage})
    ram = observation.get("ram", {})
    sections.append(
        {
            "title": "Memory and Activity",
            "rows": [
                ["Memory available", size(ram.get("available_bytes"))],
                ["Total memory", size(ram.get("total_bytes"))],
                ["Monitor memory use", size(observation.get("monitor_rss_bytes"))],
                [
                    "Monitor memory growth since program start",
                    size(observation.get("monitor_rss_growth_bytes")),
                ],
                [
                    "CPU use",
                    "%g%%" % observation["cpu_percent"]
                    if finite(observation.get("cpu_percent"))
                    else "Unavailable",
                ],
                ["Open monitor files and connections", text(observation.get("open_files"))],
                ["Monitor threads", text(observation.get("monitor_threads"))],
                ["Device processes", text(observation.get("process_count"))],
                ["Monitor service log size", size(observation.get("files", {}).get("service.log"))],
            ],
        }
    )
    return sections


# Keep system information separate from septic operation and counter reports.


# Supply a useful protected web report even when the monitoring engine cannot start.
def offline_report(config, include_device=False, collector=None):
    observation = (collector or linux_observations)(config)
    if include_device:
        from core.target_selection import target_for
        from core.target_protocol import hook

        device = hook(target_for(config), "system_observations")
        if device is not None:
            observation = device(config, observation)
    observation["diagnostic_process"] = {
        key: observation.pop(key, None)
        for key in ("monitor_rss_bytes", "monitor_threads", "open_files")
    }
    result = {
        "version": VERSION,
        "available": True,
        "monitor_running": False,
        "target": config.get("target"),
        "observations": observation,
        "findings": [
            {
                "code": "monitor_stopped",
                "message": wording.DIAGNOSTIC_MONITORING_PROGRAM_IS_NOT_RUNNING,
                "action": wording.DIAGNOSTIC_RUN_CHECK_PREREQUISITES_IN_INITIAL_SETUP_AND_FOLLOW,
            }
        ]
        + evaluate(observation, config),
    }
    result["sections"] = diagnostic_sections(result)
    result["sysinfo_text"] = sysinfo_message(result, include_findings=False)
    return result


# Gather bounded local diagnostic facts for the common report renderer.
def local_monitor_info(engine, report=None):
    if report is None:
        report = engine.system_information.snapshot()
    obs = report.get("observations", {})
    totals = obs.get("sms_totals", {})
    if not isinstance(totals, dict):
        totals = {}
    cell = obs.get("cellular", {})
    if not isinstance(cell, dict):
        cell = {}
    counts = (
        {key: totals[key] for key in ("sent", "received")}
        if totals.get("scope") == "all_device_since_boot"
        and all(type(totals.get(k)) is int and totals[k] >= 0 for k in ("sent", "received"))
        else None
    )
    return {
        "name": engine.c.get("system_name", "Monitor"),
        "number": engine.c.get("station_number", ""),
        "software_restarts": report.get("software_restarts"),
        "send_failures": engine.messages.failure_count or None,
        "version": report.get("version", VERSION),
        "uptime": report.get("monitor_uptime_seconds", 0),
        "storage": obs.get("storage", {}).get("free_bytes")
        if isinstance(obs.get("storage"), dict)
        else None,
        "ram": obs.get("ram", {}).get("available_bytes")
        if isinstance(obs.get("ram"), dict)
        else None,
        "registered": cell.get("registered"),
        "counts": counts,
        "findings": [str(item["message"])[:160] for item in report.get("findings", [])[:6]],
        "anomalies": engine.anomaly_summary(),
        "diagnostic_age": report.get("age_seconds"),
    }


# Keep the common monitor lines in identical order, including unavailable values.


# Group existing operational and diagnostic data once, without fetching or retaining more state.


# Gather cached facts; message grouping and wording belong to the status renderer.
def paired_sysinfo(
    engine, peer_report=None, local_only=False, interval=None, include_number=True, details=None
):
    from core.sms_text import sysinfo_report

    with engine.lock:
        state = engine.snapshot()
        link = state.get("station_link") or engine.station_link.snapshot()
        if not local_only:
            link["summary"] = engine.station_link.link_line(reply_received=bool(peer_report))
        state["pump_activity"] = engine.activity.summary(
            state["generated_at"], state["operational_monotonic"], state["quality"] == "good"
        )
    if interval is not None:
        state["periodic_baseline"] = {"at": interval[0], "unexpected": [interval[1], 0]}
    pairing = getattr(engine, "pairing", None)
    errors = [
        value
        for value in (
            getattr(engine.subscriptions, "recovery_error", None),
            getattr(pairing, "restore_error", None),
            getattr(pairing, "runtime_error", None),
        )
        if value
    ]
    report = engine.system_information.snapshot()
    if details is not None:
        details.extend(diagnostic_sections(report, state))
    local = local_monitor_info(engine, report)
    if not include_number:
        local.pop("number", None)
    return sysinfo_report(state, local, link, errors, peer_report, local_only)


# No partner fetch from a responding monitor: a report can never recurse.
def local_sysinfo(engine, interval=None):
    return paired_sysinfo(engine, local_only=True, interval=interval)
