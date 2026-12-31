#!/usr/bin/env python3
"""Accelerate the real engine through years of normal, intermittent pumping.

Isolated files and a virtual clock only: no server, hardware or real SMS.
Stable idle polls may be compressed; every active poll, daily message decision,
snapshot deadline and restart still runs through the production engine.
"""

import argparse
import csv
from datetime import date, datetime, time as daytime, timedelta
import html
import json
from pathlib import Path
import random
import shutil
import sys
import tempfile
import time
from unittest.mock import patch
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.configuration import load as load_template
from core.counter_snapshots import decode
from targets.simulator.scheduler import Schedule
from core.panel_inputs import NAMES
from core.monitoring_engine import Engine

ZONE = ZoneInfo("America/Los_Angeles")


class Clock:
    # Initialize this object and its working state.
    def __init__(self, epoch):
        self.epoch, self.seconds = epoch, 0

    # Run time.
    def time(self):
        return self.epoch + self.seconds

    # Run monotonic.
    def monotonic(self):
        return self.seconds


# Use only monitored inputs; do not invent the unreadable redundant float.
def inputs(**changes):
    """Use only monitored inputs; do not invent the unreadable redundant float."""
    values = dict.fromkeys(NAMES, False)
    values.update(control_power_ok=True, auto_supply=True)
    stop = changes.pop("stop_float", False)
    lead = changes.pop("lead_float", False)
    lag = changes.pop("lag_float", False)
    values.update(
        lead_request=stop or lead,
        s1_request=lead
        or changes.get("pump1_running", False)
        or changes.get("pump2_running", False),
        s2_request=lag,
    )
    values.update(changes)
    return {"ok": True, "inputs": values}


class QuietEngine(Engine):
    # Skip per-poll report-file rewrites, not alarm/counter/message logic.
    def publish(self):
        """Skip per-poll report-file rewrites, not alarm/counter/message logic.

        The real publisher is exercised once at the end. Production file I/O,
        Modbus, modem delivery and flash lifetime are outside this test's scope.
        """


class Messages:
    SMS_MODE = "TEST_ONLY"

    # Initialize this object and its working state.
    def __init__(self, stream):
        self.stream = stream
        self.counts = {"startup": 0, "periodic": 0, "warning": 0}
        self.periodic_dates = []
        self.samples = {}
        self.wrong_recipient = 0
        self.unexpected_destinations = set()

    # Run send.
    def send(self, recipient, message, timestamp):
        import re

        if recipient not in ("+12065550101", "+12065550102"):
            self.unexpected_destinations.add(recipient)
        match = re.match(r"^(?:TEST |SERVICE )?\[(\d+)/(\d+)\] ", message)
        if match:
            index, total = map(int, match.groups())
            if not hasattr(self, "parts"):
                self.parts = {}
            key = (recipient, timestamp)
            if index == 1:
                self.parts[key] = ""
            self.parts[key] = self.parts.get(key, "") + message[match.end() :]
            if index < total:
                return "TEST_ONLY"
            message = self.parts.pop(key)
        body = message.partition("\n")[2]
        kind = (
            "startup"
            if body.endswith("Monitor has started.")
            else "periodic"
            if message.partition("\n")[0].endswith("Weekly Update")
            or body.startswith(
                (
                    "Weekly update",
                    "Activity Since",
                    "Pump Totals",
                    "Septic system operating normally",
                    "Septic system status",
                    "Septic readings look normal.",
                    "Everything looks normal.",
                    "Current conditions cannot be confirmed.",
                )
            )
            or "Routine monitoring check." in message
            else "warning"
        )
        local = datetime.fromtimestamp(timestamp, ZONE)
        self.counts[kind] += 1
        self.samples.setdefault(kind, message)
        if kind == "periodic" and recipient != "+12065550101":
            self.wrong_recipient += 1
        if kind == "periodic":
            self.periodic_dates.append(local.isoformat())
        self.stream.write(
            json.dumps(
                {
                    "time": local.isoformat(),
                    "recipient": recipient,
                    "kind": kind,
                    "message": message,
                }
            )
            + "\n"
        )
        return "TEST_ONLY"


# Return independently checked counters, schedules and bounded-state results.
def run(
    output,
    days,
    seed=42,
    active_probability=0.5,
    max_cycles=10,
    restart_days=365,
    compress_idle=True,
    start=date(2026, 1, 1),
    progress=False,
    *,
    schedule=None,
):
    """Return independently checked counters, schedules and bounded-state results.

    Output must be a NEW directory. Work files live in a temporary RAM directory;
    the live simulator's configuration, inputs and subscribers are never changed.
    """
    if (
        days < 1
        or not 0 <= active_probability <= 1
        or not 1 <= max_cycles <= 20
        or restart_days < 0
    ):
        raise ValueError("Invalid simulation settings")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    schedule = schedule or Schedule.for_run()
    rng = random.Random(seed)
    epoch = datetime.combine(start, daytime(), ZONE).timestamp()
    clock = Clock(epoch)
    expected = {p: {"starts": 0, "observed_runtime_seconds": 0.0} for p in ("pump1", "pump2")}
    expected_dates, daily, years = [], [], {}
    month_cycles = year_cycles = 0
    polls = skipped = restarts = max_events = max_outbox = 0
    began = time.perf_counter()
    with (
        tempfile.TemporaryDirectory(prefix="septic-long-run-", dir="/dev/shm") as scratch,
        (output / "messages.jsonl").open("w") as message_file,
        patch("core.monitoring_engine.time", clock),
    ):
        config = load_template(ROOT / "targets/simulator/config.json")
        # Keep the installed Lift Station role while commissioning without a peer.
        config.update(
            partner={"service": "absent"},
            volatile_directory=scratch,
            subscriptions_file=scratch + "/subscribers.txt",
            counter_snapshot_directory=scratch + "/counters",
            recipients=[],
        )
        messages = Messages(message_file)
        engine = QuietEngine(config, clock=clock)
        engine.subscriptions.command("2065550101", "SUBSCRIBE DailyStatus")
        engine.subscriptions.command("2065550101", "UPDATES ON")
        engine.subscriptions.command("2065550102", "SUBSCRIBE WarningsOnly")
        engine.subscriptions.command("2065550102", "UPDATES OFF")
        engine.transport = messages
        record = inputs()

        # Run step.
        def step(when, sample):
            nonlocal polls, max_events, max_outbox
            clock.seconds = when
            # Exercise deadline checks on both sides of an observation, then flush new work.
            for job in schedule.order(when, ("poll", "progress")):
                if job == "poll":
                    engine.step(sample, clock.time(), when)
                else:
                    engine.messaging_progress()
            engine.send_pending_sms()
            polls += 1
            max_events = max(max_events, len(engine.events))
            max_outbox = max(max_outbox, len(engine.outbox))
            if when >= engine.counter_store.next_due:
                engine.checkpoint_counters(clock.time(), when)

        # Coalesce ONLY proven, unchanged, fully idle input observations.
        def advance(target, next_record):
            """Coalesce ONLY proven, unchanged, fully idle input observations.

            No pump is running, no float is active and no alarm or grace period
            is pending. All omitted samples are known identical in this synthetic
            workload. Move the last observation to the preceding one-second poll
            so the engine does not mistake this optimization for an input outage.
            Do not skip scheduled daily decisions (explicit events) or saves.
            """
            nonlocal record, skipped
            while clock.seconds < target - 1:
                finish = min(target - 1, engine.counter_store.next_due)
                safe = (
                    compress_idle
                    and record == inputs()
                    and engine.previous is not None
                    and not engine.confirmation.pending
                    and not engine.s["alarms"]
                    and not engine.pending_rules
                    and not engine.homeowner.pending
                )
                if safe:
                    skipped += int(finish - clock.seconds - 1)
                    engine.last_mono = finish - 1
                    step(finish, record)
                else:
                    step(clock.seconds + 1, record)
            if clock.seconds < target or engine.previous is None:
                step(target, next_record)
            record = next_record

        step(0, record)
        pump_index = 0
        for offset in range(days):
            day = start + timedelta(days=offset)
            midnight = int(datetime.combine(day, daytime(), ZONE).timestamp() - epoch)
            next_midnight = int(
                datetime.combine(day + timedelta(days=1), daytime(), ZONE).timestamp() - epoch
            )
            advance(midnight, inputs())
            if restart_days and offset and offset % restart_days == 0:
                engine.checkpoint_counters(clock.time(), clock.seconds, shutdown=True)
                engine = QuietEngine(config, clock=clock)
                engine.transport = messages
                step(clock.seconds, record)
                restarts += 1
            active = rng.random() < active_probability
            cycles = rng.randint(1, max_cycles) if active else 0
            ten = int(datetime.combine(day, daytime(10), ZONE).timestamp() - epoch)
            events = [(ten, inputs())]
            if day.weekday() == 2:
                expected_dates.append(datetime.combine(day, daytime(10), ZONE).isoformat())
            for cycle in range(cycles):
                # Separate slots prevent overlaps. Both pump identities alternate;
                # each cycle finishes before the panel's 270-second timer expires.
                slot = 10 * 3600 + cycle * (10 * 3600 // max_cycles) + rng.randint(0, 300)
                fill = int(datetime.combine(day, daytime(), ZONE).timestamp() - epoch) + slot
                duration = rng.randint(60, 240)
                pump = "pump" + str(pump_index % 2 + 1)
                pump_index += 1
                running = {pump + "_running": True, "stop_float": True}
                events.extend(
                    [
                        (fill, inputs(stop_float=True)),
                        (fill + 2, inputs(lead_float=True, **running)),
                        (fill + 2 + duration // 2, inputs(**running)),
                        (fill + 2 + duration, inputs()),
                    ]
                )
                expected[pump]["starts"] += 1
                # Counter policy excludes the unconfirmed last running interval.
                expected[pump]["observed_runtime_seconds"] += duration - 1
            for when, sample in sorted(events, key=lambda event: event[0]):
                advance(when, sample)
            advance(next_midnight - 1, inputs())
            month_cycles = cycles if day.day == 1 else month_cycles + cycles
            year_cycles = cycles if (day.month, day.day) == (1, 1) else year_cycles + cycles
            if engine.activity.rows != [[n, 0, 0] for n in (cycles, month_cycles, year_cycles)]:
                raise AssertionError(
                    "Unexpected pumping calendar on " + str(day) + ": " + str(engine.activity.rows)
                )
            counts = {p: engine.s["pumps"][p]["starts"] for p in expected}
            daily.append(
                {
                    "date": day.isoformat(),
                    "active": active,
                    "cycles": cycles,
                    "pump1_total_cycles": counts["pump1"],
                    "pump2_total_cycles": counts["pump2"],
                }
            )
            annual = years.setdefault(
                str(day.year), {"active_days": 0, "idle_days": 0, "cycles": 0}
            )
            annual["active_days" if active else "idle_days"] += 1
            annual["cycles"] += cycles
            if progress and ((offset + 1) % 90 == 0 or offset == days - 1):
                print(
                    f"{offset + 1}/{days} days; {sum(counts.values())} cycles; {polls:,} engine polls",
                    flush=True,
                )
        engine.checkpoint_counters(clock.time(), clock.seconds, shutdown=True)
        # Exercise the actual bounded status-file publisher after the full run.
        Engine.publish(engine)
        final = {p: {key: engine.s["pumps"][p][key] for key in expected[p]} for p in expected}
        snapshots = sorted(Path(scratch + "/counters").glob("counters-*.txt"))
        saved = max(
            (decode(path.read_bytes()) for path in snapshots),
            key=lambda payload: payload["sequence"],
        )
        issues = []
        if final != expected:
            issues.append("Pump totals differ from generated, independently calculated totals")
        if saved["totals"] != final:
            issues.append("Saved totals differ from final in-memory totals")
        if [d[:16] for d in messages.periodic_dates] != [d[:16] for d in expected_dates]:
            issues.append("Scheduled messages differ from Wednesday/10 AM expectations")
        if messages.counts["startup"] != 0:
            issues.append("Startup status count differs from process starts")
        if messages.wrong_recipient:
            issues.append("Routine message reached a warnings-only subscriber")
        if (engine.c["station_role"], engine.c["panel_profile"]) != ("lakeside", "lakeside"):
            issues.append("The test did not use the installed Lift Station role and panel profile")
        if (
            messages.unexpected_destinations
            or engine.station_link.enabled
            or engine.station_link.pending
        ):
            issues.append("An unpaired Lift Station attempted partner traffic")
        if messages.counts["warning"]:
            issues.append("Normal pump workload generated warning messages")
        if engine.s["status_file_error"] or engine.counter_store.error:
            issues.append("Status or snapshot storage reported an error")
        if saved["totals_started_at"] != epoch:
            issues.append("Counter history origin changed across restarts")
        if (
            max_events > config["retention"]["events"]
            or max_outbox > config["retention"]["test_messages"]
        ):
            issues.append("An engine retention buffer exceeded its configured limit")
        for path in snapshots:
            shutil.copyfile(path, output / path.name)
        shutil.copyfile(engine.status_path, output / "final-status.txt")
        result = {
            "passed": not issues,
            "issues": issues,
            "start": start.isoformat(),
            "end_exclusive": (start + timedelta(days=days)).isoformat(),
            "days": days,
            "seed": seed,
            "schedule_seed": schedule.seed,
            "active_probability": active_probability,
            "max_cycles_per_active_day": max_cycles,
            "active_days": sum(row["active"] for row in daily),
            "idle_days": sum(not row["active"] for row in daily),
            "years": years,
            "pump_totals": final,
            "expected_pump_totals": expected,
            "messages": messages.counts,
            "message_samples": messages.samples,
            "restarts": restarts,
            "snapshot_writes": saved["sequence"],
            "snapshot_files": len(snapshots),
            "snapshot_bytes_each": 1024,
            "max_retained_events": max_events,
            "max_retained_messages": max_outbox,
            "engine_polls": polls,
            "compressed_idle_polls": skipped,
            "elapsed_real_seconds": round(time.perf_counter() - began, 2),
        }
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    with (output / "daily.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(daily[0]))
        writer.writeheader()
        writer.writerows(daily)
    write_report(output, result, daily)
    return result


# Make the long run inspectable without reading code or thousands of messages.
def write_report(output, result, daily):
    """Make the long run inspectable without reading code or thousands of messages."""
    esc = html.escape
    rows = "".join(
        f"<tr><td>{year}</td><td>{stats['active_days']}</td><td>{stats['idle_days']}</td><td>{stats['cycles']}</td></tr>"
        for year, stats in result["years"].items()
    )
    calendar = ""
    for year in result["years"]:
        squares = "".join(
            '<span class="'
            + ("active" if row["active"] else "idle")
            + '" title="'
            + esc(row["date"] + ": " + str(row["cycles"]) + " cycles")
            + '"></span>'
            for row in daily
            if row["date"].startswith(year)
        )
        calendar += "<h3>" + year + '</h3><div class="calendar">' + squares + "</div>"
    status = esc((output / "final-status.txt").read_text())
    examples = "".join(
        "<h3>" + kind.title() + "</h3><pre>" + esc(message) + "</pre>"
        for kind, message in result["message_samples"].items()
    )
    body = f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Long-run monitor simulation</title><style>
body{{font:17px/1.5 system-ui,sans-serif;max-width:1000px;margin:32px auto;padding:0 20px;color:#193339}}
h1,h2{{color:#125c61}}table{{border-collapse:collapse;width:100%}}td,th{{padding:8px;text-align:left;border-bottom:1px solid #ccd8d6}}
pre{{white-space:pre-wrap;background:#edf5f3;padding:18px;border-radius:10px}}.calendar{{display:grid;grid-template-columns:repeat(53,1fr);gap:3px}}
.calendar span{{aspect-ratio:1}}.active{{background:#168573}}.idle{{background:#dce4e7}}a{{color:#125c61}}</style>
<h1>Long-Run Monitor Simulation</h1><p><strong>{"PASS" if result["passed"] else "ISSUES FOUND"}</strong> · {result["days"]:,} simulated days · seed {result["seed"]}</p>
<p>{result["start"]} through {result["end_exclusive"]} (end exclusive). {result["active_days"]:,} active days and {result["idle_days"]:,} idle days.</p>
<p>{sum(p["starts"] for p in result["pump_totals"].values()):,} pump cycles; {result["messages"]["periodic"]:,} scheduled messages; {result["messages"]["startup"]} startup messages; {result["messages"]["warning"]} warning messages. {result["restarts"]} clean restarts.</p>
<h2>Checks</h2><p>Compares pump counts and observed running times with generated activity; checks every periodic message against the independent 10 AM/activity/Wednesday schedule; checks subscriber routing, restored totals and history origin, fixed-size snapshots, and bounded message/event buffers.</p>
<pre>{esc(json.dumps(result["issues"], indent=2)) if result["issues"] else "All checks passed"}</pre>
<h2>Activity by Year</h2><table><tr><th>Year</th><th>Active Days</th><th>Idle Days</th><th>Pump Cycles</th></tr>{rows}</table>
<h2>Daily Activity</h2><p>Green: pumping. Gray: no pumping. Hover over a square for its date and cycle count.</p>{calendar}
<h2>Final Status</h2><pre>{status}</pre><h2>Message Examples</h2>{examples}
<h2>Files</h2><p><a href="daily.csv">Daily activity CSV</a> · <a href="messages.jsonl">All simulated messages</a> · <a href="summary.json">Detailed results</a> · <a href="final-status.txt">Final status</a></p>
<h2>Scope</h2><p>This is a normal-operation software simulation, not ten years of physical operation. The real engine processes every one-second active poll. Stable idle polls are compressed; daily decisions and snapshot deadlines are visited. Work files are isolated in RAM. Per-poll status-file writes are omitted; the real publisher runs at the end. Snapshots are written and read using the real storage code. Annual restarts are orderly, not power failures.</p>
<p>No real SMS, Modbus, motor failures, cellular outages, flash wear, clock synchronization, operating-system uptime or physical pump performance are tested. Retention limits are checked; this is not a memory-leak proof.</p>
<p>Real execution time: {result["elapsed_real_seconds"]} seconds. Snapshot writes: {result["snapshot_writes"]:,}; final storage: {result["snapshot_files"]} × 1024-byte files.</p></html>"""
    (output / "report.html").write_text(body, encoding="utf-8")


# Run this module’s command-line entry point.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    duration = parser.add_mutually_exclusive_group()
    duration.add_argument("--years", type=int, default=None)
    duration.add_argument("--days", type=int)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--active-probability", type=float, default=0.5)
    parser.add_argument("--max-cycles", type=int, default=10)
    parser.add_argument("--restart-days", type=int, default=365)
    parser.add_argument(
        "--output", type=Path, required=True, help="New output directory; never overwritten"
    )
    args = parser.parse_args()
    start = date(2026, 1, 1)
    days = (
        args.days
        if args.days is not None
        else (
            start.replace(year=start.year + (10 if args.years is None else args.years)) - start
        ).days
    )
    result = run(
        args.output,
        days,
        args.seed,
        args.active_probability,
        args.max_cycles,
        args.restart_days,
        progress=True,
    )
    print(
        json.dumps(
            {
                key: result[key]
                for key in (
                    "passed",
                    "issues",
                    "days",
                    "active_days",
                    "idle_days",
                    "pump_totals",
                    "messages",
                    "elapsed_real_seconds",
                )
            },
            indent=2,
        )
    )
    print("Report:", args.output / "report.html")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
