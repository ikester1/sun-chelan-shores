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


def check_fault_messages(delivered: list[tuple[int, str]]) -> None:
    """Require the planned warning, service advisory, gradual advice and eventual recovery."""
    headings = [text.splitlines()[1] for _, text in delivered]
    for heading in ("STOP WATER USE", "PUMP CHECK", "NORMAL"):
        if heading not in headings:
            raise AssertionError(f"No household {heading} during the paired fault trial")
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
        initial = [
            (at, text.partition("\n")[2].partition("\n")[0]) for at, text in delivered if at <= 14
        ]
        if sorted(initial) != [(13, "FRESH WATER SHUTOFF"), (13, "STOP WATER USE")]:
            raise AssertionError(f"Unexpected household warnings through second 14: {initial}")
        if any("STOP WATER USE" not in text for at, text in delivered if at == 15):
            raise AssertionError("The household must still stop water use during recovery")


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
