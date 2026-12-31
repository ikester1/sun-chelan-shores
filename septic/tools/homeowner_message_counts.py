"""Repeatable short homeowner message-count scenarios; private state, no real texts."""

import sys, json, tempfile, collections
import argparse
from pathlib import Path
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.configuration import load
from core.monitoring_engine import Engine
from core.daily_status import DailyStatus
from core.panel_inputs import names_for
from core.sms_text import status_message

root = Path(__file__).resolve().parents[1]


class Clock:
    # Control both clocks without real-time waiting.
    def __init__(self):
        self.t = 0

    # Return controlled wall time.
    def time(self):
        return 1794600000 + self.t

    # Return controlled elapsed time.
    def monotonic(self):
        return self.t


phones = ["+12065550101", "+12065550102", "+12065550103", "+12065550104"]
base = dict.fromkeys(names_for(), False)
base.update(control_power_ok=True, auto_supply=True)
results = {}


def establish_standby(engine, clock):
    """Give the monitor two independent normal polls before the first event or request."""
    for clock.t in (-1, 0):
        engine.step({"ok": True, "inputs": base.copy()})
    assert engine.current_sample_valid


# Count household deliveries through actual single-station rules and queues.
def run(name, events, end):
    with tempfile.TemporaryDirectory(dir="/dev/shm") as d:
        c = load(root / "targets/simulator/config.json")
        c.update(
            station_role="standalone",
            partner={"number": ""},
            volatile_directory=d,
            subscriptions_file=d + "/phones",
            counter_snapshot_directory=d + "/counters",
            recipients=[],
            retention={"events": 200, "test_messages": 1000},
        )
        clock = Clock()
        e = Engine(c, clock=clock)
        for i, p in enumerate(phones):
            e.subscriptions.command(p, "SUBSCRIBE Owner" + str(i))
        establish_standby(e, clock)
        e.startup_status_pending = False
        e.outbox.clear()
        log = []

        # Count transport submissions, never actual handset receipts.
        def send(number, text, stamp):
            log.append({"t": clock.t, "recipient": number, "text": text})
            return "TEST_ONLY"

        while e.messages.send_one(send, e.lock):
            pass
        log.clear()
        for t in range(1, end + 1):
            clock.t = t
            x = events(t)
            e.step(
                {"ok": False, "error": "isolated failure"}
                if x is None
                else {"ok": True, "inputs": {**base, **x}}
            )
            while e.messages.send_one(send, e.lock):
                pass
        personal = [r for r in log if r["recipient"] == phones[0]]
        results[name] = {
            "per_person": len(personal),
            "messages": personal,
            "status_after": status_message(e.snapshot()),
        }


high = dict(
    lead_request=True,
    s1_request=True,
    s2_request=True,
    high_water=True,
    pump1_running=True,
    pump2_running=True,
)
lead = dict(lead_request=True, s1_request=True, pump1_running=True)
# Observe through the five-minute clearance interval and one minute of settling.
run("one_second_input_gap", lambda t: None if t == 10 else {}, 20)
run("one_second_high_water_blip", lambda t: high if t == 10 else {}, 400)
run("five_minute_high_water_alone", lambda t: high if 10 <= t < 310 else {}, 700)
run(
    "falling_before_full_clearance",
    lambda t: high if 10 <= t < 20 else lead if 20 <= t < 420 else {},
    800,
)
# Isolate alert/recovery cadence from pump/float diagnostics using the public alarm method.
with tempfile.TemporaryDirectory(dir="/dev/shm") as d:
    c = load(root / "targets/simulator/config.json")
    c.update(
        station_role="standalone",
        partner={"number": ""},
        volatile_directory=d,
        subscriptions_file=d + "/phones",
        counter_snapshot_directory=d + "/counters",
        recipients=[],
    )
    clock = Clock()
    e = Engine(c, clock=clock)
    for i, p in enumerate(phones):
        e.subscriptions.command(p, "SUBSCRIBE Owner" + str(i))
    out = []

    # Record the isolated reminder-policy submissions.
    def send(n, text, stamp):
        if n == phones[0]:
            out.append({"t": clock.t, "text": text})
        return "TEST_ONLY"

    for t in range(0, 10801):
        clock.t = t
        e.current_mono = t
        e.current_sample_valid = True
        e.alarm("high_water", t < 10800, clock.time())
        e.send_reminders(clock.time(), t)
        while e.messages.send_one(send, e.lock):
            pass
    results["three_hour_high_water_cadence"] = {"per_person": len(out), "messages": out}
start = datetime(2026, 11, 1, tzinfo=ZoneInfo("America/Los_Angeles"))
for pumping in (False, True):
    s = DailyStatus("America/Los_Angeles")
    dates = []
    for day in range(30):
        at = (start + timedelta(days=day)).replace(hour=10)
        if s.due(at.timestamp(), pumping=pumping):
            dates.append(at.isoformat())
    results["november_daily_pumping" if pumping else "november_idle"] = {
        "status_on_per_person": len(dates),
        "status_off_per_person": 0,
        "dates": dates,
    }
run(
    "twelve_high_water_crossings",
    lambda t: high if 10 <= t < 130 and t % 10 == 0 else {},
    500,
)
# Hold the pump indications steady to isolate repeated confirmed High Water.
run(
    "twelve_confirmed_high_water_returns",
    lambda t: dict(high, high_water=t % 10 < 2) if 10 <= t < 130 else {},
    500,
)
run(
    "three_hour_failure_no_pump_feedback",
    lambda t: (
        dict(lead_request=True, s1_request=True, s2_request=True, high_water=True)
        if 10 <= t < 10810
        else {}
    ),
    11200,
)

from core.sms_receive import prepare as prepare_incoming_sms


# Exercise paired supervision and delivery across controlled power/cellular outages.
def paired(name, down_b=False, down_both=False, cell_both=False):
    with tempfile.TemporaryDirectory(dir="/dev/shm") as d:
        clock = Clock()
        engines = []
        configs = []
        log = []
        on = [True, True]
        connected = [True, True]
        for i, role in enumerate(("lakeside", "sand_filter")):
            folder = Path(d) / role
            folder.mkdir()
            c = load(
                root
                / "targets/simulator"
                / ("config.json" if i == 0 else "mountainside-config.json")
            )
            c.update(
                volatile_directory=str(folder),
                subscriptions_file=str(folder / "phones"),
                counter_snapshot_directory=str(folder / "counters"),
                recipients=[],
                retention={"events": 200, "test_messages": 1000},
            )
            configs.append(c)
            e = Engine(c, clock=clock)
            engines.append(e)
        for i, p in enumerate(phones):
            engines[0].subscriptions.command(p, "SUBSCRIBE Owner" + str(i))

        # Construct a complete valid profile-specific idle observation.
        def record(e):
            x = dict.fromkeys(names_for(e.c), False)
            for k in ("redundant_off_float", "control_power_ok", "auto_supply"):
                if k in x:
                    x[k] = True
            return {"ok": True, "inputs": x}

        # Drain actual queues and route peer frames through the receive boundary.
        def flush():
            for _ in range(3000):
                progress = False
                for i, e in enumerate(engines):
                    if not on[i]:
                        continue

                    # Substitute cellular availability while retaining protocol parsing.
                    def send(number, text, stamp, i=i):
                        if not connected[i]:
                            return "FAILED"
                        j = 1 - i
                        if number == configs[j]["station_number"]:
                            if on[j] and connected[j]:
                                engines[j].receive_sms(
                                    configs[i]["station_number"],
                                    prepare_incoming_sms(text, {})["message"],
                                )
                        elif number in phones:
                            log.append(
                                {"t": clock.t, "source": i, "recipient": number, "text": text}
                            )
                        elif number == configs[i]["station_number"]:
                            engines[i].receive_sms(number, text)
                        return "TEST_ONLY"

                    progress |= e.messages.send_one(send, e.lock)
                if not progress:
                    return
            raise RuntimeError("queue failed to quiesce")

        for e in engines:
            e.step(record(e))
            e.station_link.poll()
        flush()
        for e in engines:
            e.station_link.poll()
        flush()
        log.clear()
        for t in range(1, 12601):
            clock.t = t
            if t == 10:
                if down_b:
                    on[1] = False
                if down_both:
                    on[:] = [False, False]
                if cell_both:
                    connected[:] = [False, False]
            if t == 9000:
                for i in range(2):
                    if not on[i]:
                        engines[i] = Engine(configs[i], clock=clock)
                on[:] = [True, True]
                connected[:] = [True, True]
            for i, e in enumerate(engines):
                if on[i]:
                    e.step(record(e))
                    e.messaging_progress()
            flush()
        personal = [r for r in log if r["recipient"] == phones[0]]
        return {
            "per_person": dict(collections.Counter(r["recipient"] for r in log)),
            "example_messages": personal,
            "during_outage_per_person": sum(10 <= r["t"] < 9000 for r in personal),
            "after_return_per_person": sum(r["t"] >= 9000 for r in personal),
            "scope": "No live services or phones. Both engines, real queues/protocol, default polling/cadence; transport simulates loss; private durable state. Outage t=10..8999; return t=9000; finish t=12600. No daily 8AM report occurs.",
        }


for name, kw in [
    ("one_box_power_loss", {"down_b": True}),
    ("both_boxes_power_loss", {"down_both": True}),
    ("both_cellular_links_lost", {"cell_both": True}),
]:
    results[name] = paired(name, **kw)
    print(name, results[name]["during_outage_per_person"], results[name]["after_return_per_person"])

# Exercise an on-demand standalone request through the actual asynchronous handler.
with tempfile.TemporaryDirectory(dir="/dev/shm") as d:
    c = load(root / "targets/simulator/config.json")
    c.update(
        station_role="standalone",
        partner={"number": ""},
        volatile_directory=d,
        subscriptions_file=d + "/phones",
        counter_snapshot_directory=d + "/counters",
        recipients=[],
    )
    clock = Clock()
    e = Engine(c, clock=clock)
    for i, p in enumerate(phones):
        e.subscriptions.command(p, "SUBSCRIBE Owner" + str(i))
    establish_standby(e, clock)
    e.outbox.clear()
    e.receive_sms(phones[0], "STATUS")
    idle = dict.fromkeys(names_for(c), False)
    idle.update(control_power_ok=True, auto_supply=True)
    for t in range(1, 32):
        clock.t = t
        e.step({"ok": True, "inputs": idle})
        e.messaging_progress()
        if not e.homeowner.pending:
            break
    if e.homeowner.pending or not e.outbox:
        raise AssertionError("STATUS did not complete through its normal bounded request path")
    results["healthy_arrival_STATUS"] = {
        "unsolicited": 0,
        "requested_replies": len([x for x in e.outbox if x["recipient"] == phones[0]]),
        "other_people": len([x for x in e.outbox if x["recipient"] != phones[0]]),
        "reply": e.outbox[-1]["message"],
    }
# The manual overlap trace supplies alarms, not fresh input evidence; its recovery must now drop.
# Compare fixed reboot and overlapping-warning traces on old and current implementations.
for scenario in (
    "ten_rapid_alarm_starts",
    "ten_alarm_starts_over_hour",
    "ten_healthy_starts_over_hour",
    "overlapping_pump_and_high_water",
):
    with tempfile.TemporaryDirectory(dir="/dev/shm") as d:
        c = load(root / "targets/simulator/config.json")
        c.update(
            station_role="standalone",
            partner={"number": ""},
            volatile_directory=d,
            subscriptions_file=d + "/phones",
            counter_snapshot_directory=d + "/counters",
            recipients=[],
        )
        clock = Clock()
        e = Engine(c, clock=clock)
        personal = []
        for i, p in enumerate(phones):
            e.subscriptions.command(p, "SUBSCRIBE Owner" + str(i))

        # Exercise actual successful submissions, including every household in each batch.
        def send(n, text, stamp, personal=personal, clock=clock):
            if n == phones[0]:
                personal.append({"t": clock.t, "text": text})
            return "TEST_ONLY"

        while e.messages.send_one(send, e.lock):
            pass
        personal.clear()
        end = (
            11100
            if scenario == "overlapping_pump_and_high_water"
            else 9
            if scenario == "ten_rapid_alarm_starts"
            else 3600
        )
        trace = {
            0: ("pump1_long_run", True),
            600: ("high_water", True),
            1200: ("pump2_long_run", True),
            2400: ("pump1_long_run", False),
            3000: ("pump1_long_run", True),
            3600: ("pump2_long_run", False),
            10800: ("pump1_long_run", False),
            11100: ("high_water", False),
        }
        for t in range(end + 1):
            clock.t = t
            if scenario == "overlapping_pump_and_high_water":
                e.current_mono = t
                e.current_sample_valid = True
                if t in trace:
                    e.alarm(*trace[t], clock.time())
                e.send_reminders(clock.time(), t)
            else:
                if t and ((scenario == "ten_rapid_alarm_starts") or (t % 360 == 0 and t <= 3240)):
                    e = Engine(c, clock=clock)
                x = (
                    base
                    if scenario == "ten_healthy_starts_over_hour"
                    else dict.fromkeys(base, True)
                )
                e.step({"ok": True, "inputs": x})
            while e.messages.send_one(send, e.lock):
                pass
        results[scenario] = {
            "per_person": len(personal),
            "messages": personal,
            "scope": "Fixed virtual-second trace; four phones, private durable files, actual engine and queues; ten starts means first start plus nine abrupt restarts.",
        }

# Use the second matching reading as time zero for each recovery. Direct alarm
# traces bypass input confirmation, but cannot authorize an all-clear.
stop = "STOP WATER USE"
limit = "LIMIT WATER USE"
expected = {
    "one_second_input_gap": [],
    "one_second_high_water_blip": [],
    "twelve_high_water_crossings": [],
    "five_minute_high_water_alone": [(11, stop), (311 + 300 + 60, "NORMAL")],
    "falling_before_full_clearance": [
        (11, stop),
        (21 + 300 + 60, limit),
        (421 + 300 + 60, "NORMAL"),
    ],
    "twelve_confirmed_high_water_returns": [(t, stop) for t in range(11, 122, 10)]
    + [(131 + 300 + 60, "NORMAL")],
    "three_hour_failure_no_pump_feedback": [(t, stop) for t in (11, 911, 2711, 6311, 9911)]
    + [(10811 + 300 + 60, "SERVICE NEEDED")],
    "three_hour_high_water_cadence": [(t, stop) for t in (0, 900, 2700, 6300, 9900)],
    # A restart before every poll never establishes two consecutive readings.
    "ten_rapid_alarm_starts": [],
    "ten_alarm_starts_over_hour": [(1, stop), (901, stop), (2701, stop)],
    "ten_healthy_starts_over_hour": [],
    "overlapping_pump_and_high_water": [(30, limit)]
    + [(t, stop) for t in (600, 1500, 3300, 6900, 10500)],
}
for name, timeline in expected.items():
    messages = results[name]["messages"]
    actual = [(row["t"], row["text"].splitlines()[1]) for row in messages]
    assert actual == timeline, (name, timeline, actual)
    assert all("HANDLING" not in row["text"] for row in messages), name
    for row, (_, heading) in zip(messages, timeline):
        recovery = heading in ("NORMAL", "SERVICE NEEDED")
        assert ("resume normal water use" in row["text"]) == recovery, (name, row)
falling = results["falling_before_full_clearance"]["messages"][1]["text"]
assert "only for essentials" in falling and "laundry" in falling
assert "check the pumps" in results["three_hour_failure_no_pump_feedback"]["messages"][-1]["text"]
assert results["healthy_arrival_STATUS"]["requested_replies"] == 1
assert results["healthy_arrival_STATUS"]["other_people"] == 0
assert "\nNORMAL\n" in results["healthy_arrival_STATUS"]["reply"]
for name in ("november_daily_pumping", "november_idle"):
    assert results[name]["dates"] == [
        f"2026-11-{day:02d}T10:00:00-08:00" for day in (4, 11, 18, 25)
    ], (name, results[name])
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--output", type=Path, default=root / "build/homeowner-message-counts.json")
args = parser.parse_args()
args.output.parent.mkdir(parents=True, exist_ok=True)
args.output.write_text(json.dumps(results, indent=2) + "\n")
for k, v in results.items():
    print(k, v.get("per_person", v.get("status_on_per_person", v.get("requested_replies"))))
