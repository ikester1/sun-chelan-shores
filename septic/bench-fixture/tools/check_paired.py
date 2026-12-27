"""Run two weeks of independent workstation inputs through isolated paired test monitors."""

import argparse
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path[:0] = [str(ROOT), str(ROOT.parent)]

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
    if mode == "faults":
        plan = json.loads(
            (ROOT / "experiments" / (session.station.name + "-14-day.json")).read_bytes()
        )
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


def replay(pair: PairedDelivery, mode: str, days: int = 14) -> None:
    """Present every second. Only the test SMS transport connects the monitors."""
    pair.clock.origin = START
    sessions = (trial(profile(shunt_trip=True), 1, mode), trial(sand_profile(), 2, mode))
    channels = (Channel("lakeside", shunt_trip=True), Channel("sand_filter"))
    for engine in pair.engines:
        if engine.transport.SMS_MODE != "TEST_ONLY":
            raise RuntimeError("Requires two private simulator monitors")
        # Skip the web report file. Keep observation, timers, protocol and queues.
        engine.publish = lambda: None
    for second in range(days * 86400 + 1):
        pair.clock.t = second + 1
        for session, channel, engine in zip(sessions, channels, pair.engines):
            if second:
                session.step()
            channel.word = session.station.panel.word
            engine.step(channel.record())
            if not engine.current_sample_valid:
                raise ValueError(f"Missing observation at {second}")
            engine.messaging_progress()
        pair.flush()
        for engine in pair.engines:
            engine.homeowner.poll()
        pair.flush()
        for message in pair.delivered:
            print(second, message, flush=True)
        pair.delivered.clear()
        if not second % 86400:
            _report_day(second // 86400, sessions)


def main() -> None:
    """Use a fresh subscribed test household and remove all temporary files afterward."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("normal", "exercise", "faults"))
    mode = parser.parse_args().mode
    pair = PairedDelivery()
    try:
        pair.setUp()
        with patch("time.time", pair.clock.time), patch("time.monotonic", pair.clock.monotonic):
            replay(pair, mode)
    finally:
        pair.doCleanups()


if __name__ == "__main__":
    main()
