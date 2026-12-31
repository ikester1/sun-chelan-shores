#!/usr/bin/env python3
"""Opt-in two-monitor endurance scenario with directional SMS faults.

Real engines, queues, protocol, meters, schedules and snapshot recovery; virtual
clock and input/transport boundaries only. No servers, real texts or live data.
"""

import argparse
from datetime import date, datetime, time as daytime, timedelta
import json
from pathlib import Path
import random
import tempfile
import time
from unittest.mock import patch
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from core.configuration import merge
from core.monitoring_engine import Engine
from core.sms_text import (
    ALARM_TEXT,
    HIGH_FELL,
    HIGH_RECOVERING,
    LIMIT_WATER_USE,
    REQUEST_PROGRESS,
    STOP_WATER_USE,
)
from targets.simulator.exchange_view import corrupt_text
from targets.simulator.scheduler import Schedule
from tests.status_expectations import BOTH_HEALTHY
from tools.long_run_simulation import Clock, QuietEngine, ZONE

OWNER = "+12065550101"


# Construct only the real readable inputs for the selected panel profile.
def sample(role, **changes):
    if role == "lakeside":
        from tools.long_run_simulation import inputs

        return inputs(**changes)
    values = dict(
        high_water=False,
        redundant_off_float=True,
        control_power_ok=True,
        auto_supply=True,
        stop_supply=False,
        lead_request=False,
        lag_output=False,
        pump1_running=False,
        pump2_running=False,
        s1_request=False,
        s2_request=False,
    )
    values.update(changes)
    if "s1_request" not in changes:
        values["s1_request"] = values["pump1_running"] or values["pump2_running"]
    return {"ok": True, "inputs": values}


# A high-water protocol fixture must also supply the lower wet demands and the requested motor current.
def sand_alarm_record(pump, active):
    return (
        sample(
            "sand_filter",
            high_water=True,
            stop_supply=True,
            lead_request=True,
            lag_output=True,
            **{pump + "_running": True},
        )
        if active
        else sample("sand_filter")
    )


def _count_household_part(totals: dict, role: str, text: str) -> None:
    """Count household traffic separately from packets exchanged between monitors."""
    totals["homeowner_messages"] += 1
    if role == "sand_filter" and any(
        advice in text
        for advice in (
            ALARM_TEXT["high_water"][1].splitlines()[0],
            STOP_WATER_USE,
            LIMIT_WATER_USE,
            HIGH_FELL,
            HIGH_RECOVERING,
        )
    ):
        totals["fallback_parts"] += 1
    if "communications unavailable" in text:
        totals["failure_notice_parts"] += 1
    if "communications restored" in text:
        totals["restoration_notice_parts"] += 1


def _healthy_report(text: str) -> bool:
    """Require the heading and explicit reassurance about both stations, allowing recent history."""
    return text.splitlines()[1:3] == ["NORMAL", "  " + BOTH_HEALTHY]


def _final_status(engines, clock, tick, replies, issues) -> int | None:
    """Check one subscriber request through the ordinary queues and the whole reply window."""
    previous = [engine.station_link.remote for engine in engines]
    start = clock.seconds
    engines[0].receive_sms(OWNER, "STATUS")
    for second in range(start + 1, start + 31):
        tick(second)
    for engine, cached in zip(engines, previous):
        if engine.station_link.remote is None or engine.station_link.remote is cached:
            issues.append(f"{engine.c['station_role']} did not refresh its partner readings")
    if len(replies) != 1:
        issues.append(f"Expected one final STATUS reply, received {len(replies)}")
        return None
    source, recipient, text, sent = replies[0]
    if source != 0 or recipient != OWNER or not _healthy_report(text):
        issues.append("Final STATUS did not deliver a healthy two-station reply to the requester")
    return sent - start


def _save_status(engine, destination: Path, issues: list[str]) -> None:
    """Check each published report against the subscriber's expected final result."""
    Engine.publish(engine)
    report = engine.status_path.read_text()
    destination.write_text(report)
    if not _healthy_report(report):
        issues.append(f"{engine.c['station_role']} final report did not confirm both stations")


# Exercise years only on explicit invocation; short tests use the same scenario.
def run(output, days, seed=42, restart_days=365, start=date(2026, 1, 1), *, schedule=None):
    if type(days) is not int or days < 1 or restart_days < 0:
        raise ValueError("Invalid duration")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    schedule = schedule or Schedule.for_run()
    began = time.perf_counter()
    rng = random.Random(seed)
    clock = Clock(datetime.combine(start, daytime(), ZONE).timestamp())
    issues = []
    roles = ("lakeside", "sand_filter")
    numbers = ("+12065550180", "+12065550181")
    counters = {
        role: {p: {"starts": 0, "observed_runtime_seconds": 0.0} for p in ("pump1", "pump2")}
        for role in roles
    }
    totals = {
        "packet_attempts": 0,
        "blocked_packets": 0,
        "corrupted_packets": 0,
        "homeowner_messages": 0,
        "restarts": 0,
        "fault_windows": 0,
        "recovered_windows": 0,
        "fallback_parts": 0,
        "failure_notice_parts": 0,
        "restoration_notice_parts": 0,
    }
    faults = ["working", "working"]
    daily = []
    with (
        tempfile.TemporaryDirectory(prefix="septic-paired-long-", dir="/dev/shm") as directory,
        patch("time.monotonic", side_effect=clock.monotonic),
        patch("time.time", side_effect=clock.time),
    ):
        defaults = json.loads(
            Path(__file__).resolve().parents[1].joinpath("core/defaults.json").read_text()
        )
        from core.configuration import profile_defaults

        configs = []
        for i, role in enumerate(roles):
            base = Path(directory) / role
            (base / "ram").mkdir(parents=True)
            configs.append(
                merge(
                    defaults,
                    dict(
                        target="simulator",
                        station_role=role,
                        panel_profile=role,
                        system_name=("Lakeside", "Sand Filter")[i],
                        station_number=numbers[i],
                        partner={
                            "number": numbers[1 - i],
                            "name": ("Sand Filter", "Lakeside")[i],
                            "interval_seconds": 3600,
                            "reply_seconds": 30,
                        },
                        volatile_directory=str(base / "ram"),
                        subscriptions_file=str(base / "phones.txt"),
                        counter_snapshot_directory=str(base / "counters"),
                        display_timezone="America/Los_Angeles",
                        **profile_defaults(role),
                        status_max_bytes=8192,
                        sms_segment_messages=True,
                        sms_retry_seconds=[5, 15],
                        sms_max_age_seconds=7200,
                        recipients=[],
                    ),
                )
            )
        engines = [QuietEngine(c, clock=clock) for c in configs]
        engines[0].subscriptions.command(OWNER, "SUBSCRIBE Owner")
        engines[0].subscriptions.command(OWNER, "UPDATES ON")
        engines[0].subscriptions.set_administrator(OWNER, True)
        records = [sample(r) for r in roles]
        status_replies = None

        # Keep modem submission atomic and let the production queue choose its next message.
        def send_one(i):
            engine = engines[i]

            # Deliver one ordinary queue submission, including faults at the boundary.
            def send(number, text, stamp):
                if number != numbers[1 - i]:
                    _count_household_part(totals, engine.c["station_role"], text)
                    if status_replies is not None and REQUEST_PROGRESS not in text:
                        status_replies.append((i, number, text, clock.seconds))
                    return "TEST_ONLY"
                totals["packet_attempts"] += 1
                if faults[i] == "blocked":
                    totals["blocked_packets"] += 1
                    return "TEST_ONLY"
                if faults[i] == "corrupted":
                    totals["corrupted_packets"] += 1
                    text = corrupt_text(text)
                engines[1 - i].receive_sms(numbers[i], text)
                return "TEST_ONLY"

            return engine.messages.send_one(send, engine.lock)

        # Poll, check deadlines and submit ready traffic in either order at each station.
        def tick(second):
            clock.seconds = second
            jobs = [(i, job) for i in range(2) for job in ("poll", "progress", "send")]
            for i, job in schedule.order(second, jobs):
                engine = engines[i]
                if job == "send":
                    send_one(i)
                elif job == "progress":
                    engine.messaging_progress()
                else:
                    if (
                        engine.previous == sample(roles[i])["inputs"]
                        and not engine.s["alarms"]
                        and not engine.pending_rules
                    ):
                        engine.last_mono = second - 1
                    engine.step(records[i], clock.time(), second)
                    engine.checkpoint_counters(clock.time(), second)
            # Replies created by this round are eligible before the next time advance.
            for turn in range(1, 4001):
                progress = False
                for i in schedule.order(second, range(2), turn):
                    progress |= send_one(i)
                if not progress:
                    return
            raise AssertionError("Message exchange failed to quiesce")

        tick(0)
        for offset in range(days):
            day = start + timedelta(days=offset)
            midnight = int(datetime.combine(day, daytime(), ZONE).timestamp() - clock.epoch)
            end = int(
                datetime.combine(day + timedelta(days=1), daytime(), ZONE).timestamp() - clock.epoch
            )
            changes = {}

            # Add a deterministic input, fault, or restart event without bypassing the engine.
            def event(when, kind, value, changes=changes):
                changes.setdefault(when, []).append((kind, value))

            event(
                int(datetime.combine(day, daytime(8), ZONE).timestamp() - clock.epoch),
                "check",
                None,
            )
            event(end - 1, "check", None)
            if offset and restart_days and offset % restart_days == 0:
                event(midnight, "restart", None)
            choice = offset % 7
            states = (
                ("working", "working"),
                ("blocked", "working"),
                ("working", "blocked"),
                ("blocked", "blocked"),
                ("corrupted", "working"),
                ("working", "corrupted"),
                ("working", "working"),
            )[choice]
            event(midnight + 10 * 3600, "fault", states)
            event(midnight + 10 * 3600 + 600, "fault", ("working", "working"))
            if choice not in (0, 6):
                alarm_seconds = 12
                alarm_pump = "pump" + str(
                    sum(p["starts"] for p in counters["sand_filter"].values()) % 2 + 1
                )
                event(midnight + 10 * 3600 + 20, "alarm", True)
                event(midnight + 10 * 3600 + 20 + alarm_seconds, "alarm", False)
                counters["sand_filter"][alarm_pump]["starts"] += 1
                counters["sand_filter"][alarm_pump]["observed_runtime_seconds"] += alarm_seconds - 1
            cycles = []
            for i, role in enumerate(roles):
                count = rng.randint(1, 3) if rng.random() < 0.5 else 0
                cycles.append(count)
                for cycle in range(count):
                    fill = midnight + 12 * 3600 + cycle * 900 + i * 300
                    duration = rng.randint(60, 240)
                    pump = "pump" + str(
                        (counters[role]["pump1"]["starts"] + counters[role]["pump2"]["starts"]) % 2
                        + 1
                    )
                    wet = (
                        {"stop_float": True, "lead_float": True}
                        if not i
                        else {"stop_supply": True, "lead_request": True}
                    )
                    event(fill, "input", (i, sample(role, **wet, **{pump + "_running": True})))
                    event(fill + duration, "input", (i, sample(role)))
                    counters[role][pump]["starts"] += 1
                    counters[role][pump]["observed_runtime_seconds"] += duration - 1
            boundaries = sorted(changes)
            while boundaries:
                next_event = boundaries[0]
                deadlines = [next_event]
                for i, engine in enumerate(engines):
                    if (
                        records[i] != sample(roles[i])
                        or engine.s["alarms"]
                        or engine.pending_rules
                        or engine.confirmation.pending
                    ):
                        deadlines.append(clock.seconds + 1)
                    deadlines.extend(
                        item["deadline"] for item in engine.station_link.pending.values()
                    )
                    deadlines.append(engine.station_link.next_check)
                    deadlines.append(engine.counter_store.next_due)
                    with engine.messages.condition:
                        deadlines.extend(
                            item[2].get("_due", clock.seconds + 1)
                            for item in engine.messages.pending
                        )
                when = max(clock.seconds + 1, min(t for t in deadlines if t > clock.seconds))
                if when >= next_event:
                    when = next_event
                    boundaries.pop(0)
                    clock.seconds = when
                    for kind, value in changes[when]:
                        if kind == "fault":
                            faults[:] = value
                            for engine in engines:
                                engine.station_link.ping(None)
                            if value != ("working", "working"):
                                totals["fault_windows"] += 1
                        elif kind == "alarm":
                            records[1] = sand_alarm_record(alarm_pump, value)
                        elif kind == "input":
                            records[value[0]] = value[1]
                        elif kind == "restart":
                            for engine in engines:
                                engine.checkpoint_counters(
                                    clock.time(), clock.seconds, shutdown=True
                                )
                            engines[:] = [QuietEngine(c, clock=clock) for c in configs]
                            totals["restarts"] += 2
                tick(when)
            if states != ("working", "working") and all(
                not e.station_link.failed and not e.station_link.pending for e in engines
            ):
                totals["recovered_windows"] += 1
            for role, engine in zip(roles, engines):
                actual = {
                    p: {k: engine.s["pumps"][p][k] for k in counters[role][p]}
                    for p in counters[role]
                }
                if actual != counters[role] and "Pump totals differ" not in issues:
                    issues.append("Pump totals differ")
                if (
                    engine.s["alarms"]
                    and "Healthy end-of-day inputs retained warnings" not in issues
                ):
                    issues.append("Healthy end-of-day inputs retained warnings")
                if len(engine.station_link.incoming) > 4 or len(engine.station_link.completed) > 64:
                    issues.append("Protocol buffer exceeded limit")
            daily.append(
                {
                    "date": day.isoformat(),
                    "lakeside_cycles": cycles[0],
                    "sand_filter_cycles": cycles[1],
                    "faults": states,
                }
            )
        if totals["recovered_windows"] != totals["fault_windows"]:
            issues.append("Not all fault windows recovered")
        if days >= 7 and totals["fallback_parts"] == 0:
            issues.append("Expected septic-warning fallback was missing")
        # Check the link after scoring every fault window, before taking the final reports.
        status_replies = []
        reply_seconds = _final_status(engines, clock, tick, status_replies, issues)
        for role, engine in zip(roles, engines):
            engine.checkpoint_counters(clock.time(), clock.seconds, shutdown=True)
            restored = QuietEngine(engine.c, clock=clock)
            for p, expected in counters[role].items():
                if any(restored.s["pumps"][p][k] != v for k, v in expected.items()):
                    issues.append("Restored totals differ")
            _save_status(engine, output / (role + "-status.txt"), issues)
        result = {
            "passed": not issues,
            "issues": issues,
            "days": days,
            "seed": seed,
            "schedule_seed": schedule.seed,
            "pump_totals": counters,
            "final_status_seconds": reply_seconds,
            **totals,
            "elapsed_real_seconds": round(time.perf_counter() - began, 2),
        }
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    (output / "daily.json").write_text(json.dumps(daily, indent=2) + "\n")
    return result


# Require an explicit CLI invocation and never overwrite an existing report directory.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, required=True)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = run(args.output, args.days, args.seed)
    print(json.dumps(result, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    import sys

    sys.exit(main())
