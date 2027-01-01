"""Record independent DAS words before replaying them into isolated paired test monitors."""

import argparse
from array import array
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path[:0] = [str(ROOT), str(ROOT.parent)]

from tests.bench_monitor import OfflineEngine
from fixture.core.lakeside import GALLON
from fixture.core.session import Session
from simulator_link.fixture_input import Channel
from tests.delivery_fixture import PairedDelivery
from tools.fixture_inputs import START, profile
from tools.sandfilter_inputs import profile as sand_profile


def trial(source, seed: int, mode: str) -> Session:
    """Keep the initial water and the library plans identical to a fresh workstation."""
    session = Session(
        source.parameters(),
        source.intervals(seed),
        lambda *_: None,
        station_type=source.station_type,
    )
    if mode in ("faults", "confirmation"):
        suffix = "14-day" if mode == "faults" else "input-confirmation"
        path = ROOT / "experiments" / f"{session.station.name}-{suffix}.json"
        plan = json.loads(path.read_bytes())
        session.begin(plan["rows"], plan["flow"])
    else:
        session.mode(mode)
    return session


def _report_day(day: int, sessions: tuple[Session, Session]) -> None:
    """Report both stations at the same elapsed day boundary, including startup."""
    for session in sessions:
        tank = session.station
        print(
            "Day",
            day,
            tank.name,
            session.planner.state,
            round(tank.volume / tank.per_inch, 1),
            "in",
            round(tank.overflow / GALLON, 1),
            "gal spilled",
            flush=True,
        )


def record(mode: str) -> tuple[array, array]:
    """Finish both trials before creating any monitors. Only two raw words per second survive."""
    short = mode == "confirmation"
    sessions = (
        trial(profile(shunt_trip=True), 1, mode),
        trial(sand_profile(), 2, "normal" if short else mode),
    )
    traces = (array("H"), array("H"))
    for second in range(16 if short else 14 * 86400 + 1):
        for session, trace in zip(sessions, traces):
            if second:
                session.step()
            trace.append(session.station.panel.word)
        if not second % 86400:
            _report_day(second // 86400, sessions)
    return traces


def replay(
    pair: PairedDelivery, traces: tuple[array, array], *, outage: range = range(0)
) -> list[tuple[int, str]]:
    """Drive each monitor once per second, starting at zero. Observe only delivered texts."""
    if len(traces[0]) != len(traces[1]):
        raise ValueError("Station recordings must cover the same seconds")
    channels = (Channel("lakeside", shunt_trip=True), Channel("sand_filter"))
    if any(engine.transport.SMS_MODE != "TEST_ONLY" for engine in pair.engines):
        raise RuntimeError("Requires two private simulator monitors")
    delivered = []
    for second, words in enumerate(zip(*traces)):
        pair.clock.t = second
        for word, channel, engine in zip(words, channels, pair.engines):
            channel.word = word
            engine.step(channel.record())
            engine.messaging_progress()
        pair.flush(disconnected=second in outage)
        for engine in pair.engines:
            engine.homeowner.poll()
        pair.flush(disconnected=second in outage)
        delivered.extend((second, message) for message in pair.delivered)
        pair.delivered.clear()
    return delivered


def run(mode: str) -> list[tuple[int, str]]:
    """Subscribe in a fresh workspace without priming the input filters with local samples."""
    traces = record(mode)
    messages = replay_words(traces)
    if mode == "faults":
        check_water_clearance(traces, messages)
        check_high_water(traces, messages)
    return messages


def replay_words(traces: tuple[array, array], *, outage: range = range(0)) -> list[tuple[int, str]]:
    """Drop peer messages only during a preselected interval independent of either station."""
    pair = PairedDelivery()
    try:
        pair.engine_type = OfflineEngine
        pair.prepare_pair(START)
        pair.b.subscriptions.save(pair.a.subscriptions.cached_records())
        with patch("time.time", pair.clock.time), patch("time.monotonic", pair.clock.monotonic):
            return replay(pair, traces, outage=outage)
    finally:
        pair.doCleanups()


def check_water_clearance(traces: tuple[array, array], delivered: list[tuple[int, str]]) -> None:
    """Check the source's raw terminal evidence independently of monitor state and timers."""
    for at, message in delivered:
        station, heading = message.splitlines()[:2]
        if heading not in ("NORMAL", "SEPTIC LEVEL NORMAL"):
            continue
        # Lakeside IN0/1/2 off, IN6/8 on. Sand IN0/3/4/5 off, IN1/2/8 on.
        if station.endswith("Lift Station"):
            words, mask, expected = traces[0], 0x147, 0x140
        elif station.endswith("Sand Filter"):
            words, mask, expected = traces[1], 0x13F, 0x106
        else:
            raise AssertionError(f"Unknown all-clear source at {at}: {station}")
        # The fixed plans poll every second. Two matching readings establish clearance,
        # followed by five minutes of evidence and one minute before delivery.
        if at < 361 or at >= len(words) or words[at] & mask != expected:
            raise AssertionError(f"{station} lacks current clearance at {at}")
        previous = 0
        for second in range(at - 361, at + 1):
            contrary = (words[second] ^ expected) & mask
            if previous & contrary:
                raise AssertionError(f"{station} all-clear at {at} lost evidence at {second}")
            previous = contrary


STATIONS = ("Lift Station", "Sand Filter")
STOP = "STOP WATER USE"


def household_message(text: str) -> tuple[str, str, str]:
    """Read the station and instruction from the delivered text, independently of its sender."""
    lines = text.splitlines()
    if len(lines) < 2:
        raise AssertionError(f"Missing station or instruction: {text!r}")
    station = lines[0].rsplit(" - ", 1)[-1]
    return station, lines[1], " ".join(lines[2:]).lower()


def check_stop_advice(body: str, at: int) -> None:
    """A STOP heading cannot grant permission to resume or spread out water use."""
    for phrase in (
        "resume normal",
        "use water normally",
        "showers and laundry",
        "limit water use",
        "essential use",
    ):
        if phrase in body:
            raise AssertionError(f"Contradictory STOP advice at {at}: {phrase}")


def check_overlap(first: int, delivered: list[tuple[int, str]]) -> None:
    """Apply the written two-station schedule. Allow one poll for a fresh partner reply."""
    early, late = STATIONS[first], STATIONS[1 - first]
    expected = [
        (11, 11, early, STOP, "stop all water use"),
        (61, 61, early, STOP, "stop all water use"),
        (332, 332, late, STOP, "stop all water use"),
        (424, 425, early, STOP, "high water warning at " + late.lower()),
        (695, 696, late, "NORMAL", "resume normal water use"),
    ]
    if len(delivered) != len(expected):
        raise AssertionError(f"Expected five household reports, received {len(delivered)}")
    for (at, text), (start, end, name, instruction, advice) in zip(delivered, expected):
        source, heading, body = household_message(text)
        if (source, heading) != (name, instruction) or not start <= at <= end or advice not in body:
            raise AssertionError(
                f"Expected {name} {instruction} at {start}–{end}, got {at}: {text}"
            )
        if heading == STOP:
            check_stop_advice(body, at)


def check_high_water(traces: tuple[array, array], delivered: list[tuple[int, str]]) -> None:
    """Require a timely STOP for each new powered High Water rise in the fixed trials."""
    warnings = set()
    previous = -1
    for at, text in delivered:
        source, heading, body = household_message(text)
        if at < previous or at < 0 or at >= len(traces[0]):
            raise AssertionError(f"Out-of-order or out-of-range message at {at}")
        previous = at
        if heading == STOP:
            check_stop_advice(body, at)
            warnings.add((source, at))
        elif heading in ("LIMIT WATER USE", "NORMAL", "SEPTIC LEVEL NORMAL"):
            if at and any(words[at] & words[at - 1] & 1 for words in traces):
                raise AssertionError(f"Water use allowed during confirmed High Water at {at}")
    for station, words, power in zip(STATIONS, traces, (0x40, 0x04)):
        for at in range(3, len(words)):
            if not words[at] & words[at - 1] & 1:
                continue
            # IN0 low while control power is absent cannot establish a fresh rise.
            before = words[at - 3 : at - 1]
            if (
                all(word & (power | 1) == power for word in before)
                and (station, at) not in warnings
            ):
                raise AssertionError(f"Missing {station} STOP at {at}")


def check_fault_messages(delivered: list[tuple[int, str]]) -> None:
    """Require the planned warning, service advisory, gradual advice and eventual recovery."""
    reports = [household_message(text) for _, text in delivered]
    if not any(heading == "PUMP CHECK" for _, heading, _ in reports):
        raise AssertionError("Missing PUMP CHECK during the paired fault trial")
    for station in STATIONS:
        headings = [heading for name, heading, _ in reports if name == station]
        if STOP not in headings or "NORMAL" not in headings[headings.index(STOP) + 1 :]:
            raise AssertionError(f"Missing {station} STOP or subsequent recovery")
    gradual = [
        (at, text.lower()) for at, text in delivered if "showers and laundry" in text.lower()
    ]
    if not gradual:
        raise AssertionError("Missing gradual-use advice during the paired fault trial")
    for at, body in gradual:
        if "wait for the all-clear" not in body:
            raise AssertionError(f"Missing all-clear instruction at {at}")
    for at, text in delivered:
        if "started repeatedly" in text and "MONITOR PROBLEM" in text:
            raise AssertionError(f"Pump activity reported as a monitor fault at {at}")


def check_messages(mode: str, delivered: list[tuple[int, str]]) -> None:
    """Use the written trial expectations, independently of any engine or fixture state."""
    if mode in ("normal", "exercise") and delivered:
        raise AssertionError(f"Unexpected household message during {mode}: {delivered[0]}")
    if mode == "faults":
        check_fault_messages(delivered)
    if mode == "confirmation":
        initial = [(at, *household_message(text)[:2]) for at, text in delivered if at <= 14]
        if sorted(initial) != [(13, STATIONS[0], "FRESH WATER SHUTOFF"), (13, STATIONS[0], STOP)]:
            raise AssertionError(f"Unexpected household warnings through second 14: {initial}")
        for at, text in delivered:
            source, heading, body = household_message(text)
            if at > 14 and (at != 15 or source != STATIONS[0] or heading != STOP):
                raise AssertionError("The household must still stop water use during recovery")
            if heading == STOP:
                check_stop_advice(body, at)


def main() -> None:
    """Print the external record for comparison against the trial instructions."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("normal", "exercise", "faults", "confirmation"))
    mode = parser.parse_args().mode
    messages = run(mode)
    for second, message in messages:
        print(second, message)
    check_messages(mode, messages)


if __name__ == "__main__":
    main()
