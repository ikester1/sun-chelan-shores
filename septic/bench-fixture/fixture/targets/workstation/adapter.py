"""Generate independent station inputs for the browser simulator."""

import argparse
import copy
from datetime import datetime
from pathlib import Path
import select
import subprocess
import sys
import time
from zoneinfo import ZoneInfo

# Load the source checkout only. No installation or service startup is required.
if __name__ == "__main__":
    root = Path(__file__).resolve().parents[3]
    sys.path[:0] = [str(root), str(root.parent)]

from fixture.targets.workstation.browser import Workspace
from fixture.targets.workstation.http_server import LocalServer
from tools.fixture_inputs import Profile, START, ZONE, profile
from fixture.core.lakeside import FLOWS, GALLON, SELECTORS, Station
from tools.sandfilter_inputs import profile as sand_profile
from fixture.core.planner import WEEK
from fixture.core.session import Session

PROMPT = "Lakeside> "
HELP = """Commands
  normal | exercise | heavy  Start or change inflow without resetting the tank
  heavy confirm              Confirm a rate change during a running experiment
  manual | realtime          Pause or resume automatic one-second polls
  advance 15m                Run ahead once in either clock mode (s, m, h, d, w)
  select switch1 man         Set switch1 or switch2 to auto, off or man
  select alternator b        Set the relay to alternate, a or b
  fail pump1 no_start [2h]   Apply a fault, optionally for a duration
  restore pump1 | restore all
  faults                     List the available components and faults
  status                     Show the tank, controller and DAS inputs
  detach                     Leave the run open for ./start_fixture
  quit                       End the run and discard its state
  help                       Show these commands
Fault changes take effect at the next poll. Try exercise then detach."""


def duration(value: str) -> int:
    """Accept positive whole time units with an explicit suffix."""
    scale = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": WEEK}.get(value[-1:])
    if not scale or not value[:-1].isdecimal() or int(value[:-1]) < 1:
        raise ValueError("Use a positive duration such as 30s, 5m, 4h, 1d or 2w")
    return int(value[:-1]) * scale


class Run:
    """Drive one station and publish its raw DAS inputs on a single timeline."""

    def __init__(
        self,
        params: dict,
        intervals,
        *,
        realtime: bool = False,
        events=(),
        record=None,
        station_type=Station,
    ) -> None:
        """Prepare a repeatable four-house day, initially in healthy Standby."""
        self.parameters = copy.deepcopy(params)
        self.initial_events = copy.deepcopy(events)
        self.web = None
        self.origin, self.zone = START, ZONE
        self.source = None
        self.seed = 1
        self.owner = self
        self.companion = None
        self.session = Session(
            copy.deepcopy(self.parameters),
            intervals,
            self._publish,
            copy.deepcopy(self.initial_events),
            record,
            station_type,
        )
        self.station = self.session.station
        self.deadline = time.monotonic() + 1 if realtime else None
        self.speed = 1

    @property
    def speed(self) -> float:
        """One pace for the simulator's single clock."""
        return self.owner._speed

    @speed.setter
    def speed(self, value: float) -> None:
        """Keep the selected speed even while paused."""
        self.owner._speed = value

    @property
    def deadline(self) -> float | None:
        """Read the next poll from the owner of this workstation clock."""
        return self.owner._deadline

    @deadline.setter
    def deadline(self, value: float | None) -> None:
        """Schedule the next joint poll on the console thread."""
        self.owner._deadline = value

    def _publish(self, second: int, word: int) -> None:
        """The simulator reads the station history over the local connection."""
        if self.web:
            self.web.view.observe()

    @classmethod
    def from_profile(cls, source: Profile, seed: int = 1, *, realtime: bool = False):
        """Use the unrestricted desktop household stream for an interactive workstation."""
        source = source._replace(settings=copy.deepcopy(source.settings))
        run = cls(
            source.parameters(),
            source.intervals(seed),
            realtime=realtime,
            station_type=source.station_type,
        )
        run.source, run.seed = source, seed
        return run

    def local_time(self) -> datetime:
        """Use the same elapsed-to-local mapping for the console, planner and web page."""
        return datetime.fromtimestamp(self.origin + self.station.second, self.zone)

    def align(self, wall: int, zone: ZoneInfo) -> None:
        """Retarget only future household intervals. Never integrate skipped water."""
        if self.source is None or type(wall) is not int or not 0 <= wall < 253370764800:
            raise ValueError("Invalid workstation calendar.")
        self.origin, self.zone = wall - self.station.second, zone
        self.session.intervals = self.source.intervals(self.seed, wall, zone)
        self.session.boundary = self.station.second

    def summary(self) -> str:
        """Show modeled motor operation alongside the twelve commanded DAS bits."""
        tank = self.station
        panel = tank.panel
        motors = "".join(str(int(x)) for x in panel.running)
        stamp = self.local_time()
        inflow = tank.mode if tank.inflow_until is None else tank.mode + " (inflow paused)"
        pace = (
            "manual"
            if self.deadline is None
            else ("realtime" if self.speed == 1 else f"{self.speed}×")
        )
        return (
            f"{stamp:%Y-%m-%d %H:%M:%S %Z} +{tank.second}s  {inflow}  {pace}  "
            f"{tank.volume / tank.per_inch:.2f} in  running P1/P2={motors}  "
            f"DAS=0x{panel.word:03X}"
        )

    def status(self) -> str:
        """Describe physical conditions and the simulated controller independently of the monitor."""
        tank = self.station
        faults = []
        for part, hold in tank.faults.items():
            until = f" ({tank.expiry[part] - tank.second}s left)" if part in tank.expiry else ""
            faults.append(f"{part} {hold}{until}")
        panel = tank.panel
        age = (
            "idle"
            if panel.origin is None
            else f"{(tank.second - panel.origin) % panel.period}s into cycle"
        )
        wet = ", ".join(k for k, v in tank.wet.items() if v) or "none"
        closed = ", ".join(k for k, v in tank.contacts.items() if v) or "none"
        well = "tripped" if panel.trip else "available"
        supply = (
            f"Filter: {tank.filter.in_transit / GALLON:.1f} gal in transit, {sum(tank.filter.cells) / GALLON:.1f} gal draining"
            if tank.name == "sandfilter"
            else f"Simulated well: {well}   Reserve: {tank.reserve / GALLON:.1f} gal"
        )
        return "\n".join(
            [
                self.summary(),
                "Panel: " + ", ".join(f"{k} {tank.position(k).upper()}" for k in SELECTORS),
                f"Fixture faults: {', '.join(faults) or 'none'}",
                f"Floats wet: {wet}   Panel senses wet: {closed}",
                f"{supply}   Recovery pending: {tank.recovering}",
                f"Timer: {age}, S1={int(panel.s1)}, S2={int(panel.s2)}, selected={'AB'[panel.selected]}",
                f"Water added {tank.added / GALLON:.1f} gal, pumped {tank.pumped / GALLON:.1f} gal, overflow {tank.overflow / GALLON:.1f} gal",
            ]
        )

    def advance(
        self, seconds: int, change: tuple | None = None, *, background: bool = False, target=None
    ) -> None:
        """Publish one complete station sample for each elapsed or requested second."""
        tank = self.station
        target = target or self
        for step in range(seconds):
            old = tank.panel.word
            tripped = tank.panel.trip
            fault_count = len(tank.faults)
            if self.companion:
                self.companion.session.step(
                    change if target is self.companion else None, deliver=False
                )
            self.session.step(change if target is self else None)
            change = None
            word = tank.panel.word
            if (
                (not background and step == seconds - 1)
                or word != old
                or len(tank.faults) != fault_count
            ):
                self._report(tripped, background and self.deadline is not None)

    def _report(self, tripped, background):
        """Keep the terminal quiet between transitions and restore the waiting prompt."""
        print(("\n" if background else "") + self.summary())
        if tripped != self.station.panel.trip:
            print("Simulated well breaker", "tripped" if self.station.panel.trip else "reset")
        if background:
            print(PROMPT, end="", flush=True)

    def read_command(self) -> str:
        """Wait for input or the next deadline in one loop, even with no terminal attached."""
        if self.deadline is None and not self.web:
            return input(PROMPT)
        print(PROMPT, end="", flush=True)
        inputs = [sys.stdin, self.web.fd] if self.web else [sys.stdin]
        while True:
            timeout = None if self.deadline is None else max(0, self.deadline - time.monotonic())
            ready, _, _ = select.select(inputs, [], [], timeout)
            now = time.monotonic()
            if self.deadline is not None and now >= self.deadline:
                # Charge elapsed time once, retaining every one-second observation.
                due = min(600, 1 + int((now - self.deadline) * self.speed))
                self.deadline += due / self.speed
                self.advance(due, background=True)
            if self.web and self.web.fd in ready:
                self.web.handle()
            if ready and (not self.web or sys.stdin in ready):
                return input()

    def change(self, action: tuple) -> None:
        """In real time a fault uses the next scheduled poll without adding an extra second."""
        self.session.prepare(action)
        if self.deadline is not None:
            time.sleep(max(0, self.deadline - time.monotonic()))
            self.deadline += 1 / self.speed
        self.owner.advance(1, action, background=bool(self.owner.web), target=self)

    def set_speed(self, speed: float) -> None:
        """Preserve elapsed history and exclude time spent paused."""
        if not speed:
            self.deadline = None
        elif self.deadline is None or self.speed != speed:
            self.speed = speed
            self.deadline = time.monotonic() + 1 / speed

    def command(self, line: str) -> None:
        """Apply one console action in this session without an experiment interpreter."""
        args = line.lower().split()
        if args and args[0] in FLOWS and args[1:] in ([], ["confirm"]):
            if (
                self.session.planner.state == "running"
                and args[0] != self.session.flow
                and len(args) == 1
            ):
                raise ValueError(
                    f"An experiment is running. To change inflow, type {args[0]} confirm."
                )
            self.session.mode(args[0], confirmed=len(args) == 2)
            print(self.summary())
        elif args in (["manual"], ["realtime"]):
            self.set_speed(0 if args[0] == "manual" else 1)
            print(self.summary())
        elif len(args) == 2 and args[0] == "advance":
            started = time.monotonic()
            self.advance(duration(args[1]))
            if self.deadline is not None:
                # Fast-forward already accounted for the interval spent replaying polls.
                self.deadline += time.monotonic() - started
        elif len(args) == 3 and args[0] == "select":
            self.change(tuple(args))
        elif len(args) in (3, 4) and args[0] == "fail":
            fault = (args[1], args[2], duration(args[3]) if len(args) == 4 else 0)
            self.change(("fail", *fault))
        elif len(args) == 2 and args[0] == "restore":
            self.change(("restore", args[1]))
        else:
            self._inspect(args)
        if self.web:
            self.web.view.observe()

    def _inspect(self, args):
        """Handle read-only requests while preserving the station clock."""
        if args == ["status"]:
            print(self.status())
        elif args == ["faults"]:
            for name, choices in self.station.fault_options.items():
                print(f"{name:12} {' | '.join(choices)}")
        elif args == ["help"]:
            print(HELP)
        elif args:
            raise ValueError("Unknown command. Type help.")


def detach(socket: str | None) -> None:
    """Disconnect only a launcher-managed console, preserving the current experiment."""
    if not socket:
        print("Detach requires a session started with ./start_fixture. This run is still open.")
        return
    try:
        subprocess.run(["tmux", "-S", socket, "detach-client"], check=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"Could not detach. The fixture is still running. {exc}")


def main() -> None:
    """Offer a quick demonstration or a continuous interactive session."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--demo", action="store_true", help="Interrupt Pump 1 current during a dose"
    )
    parser.add_argument("--seed", type=int, default=1, help="Four-home household seed")
    parser.add_argument("--web-port", type=int)
    parser.add_argument("--console-socket", help=argparse.SUPPRESS)
    options = parser.parse_args()
    run = Run.from_profile(profile(shunt_trip=True), options.seed, realtime=not options.demo)
    sand = None if options.demo else Run.from_profile(sand_profile(), options.seed + 1)
    print("Lakeside | Station inputs only | View messages on the simulator cellphone")
    print(run.summary())
    if options.demo:
        for line in (
            "exercise",
            "advance 6m",
            "fail pump1 no_start 15s",
            "advance 20s",
            "status",
        ):
            print(">", line)
            run.command(line)
        return
    if options.web_port is not None:
        run.web = LocalServer(options.web_port, Workspace(run, sand))
        print(
            "Console controls Lakeside. Open Sand Filter in the browser. Clock controls apply to both."
        )
        print(run.web.url)
    try:
        console(run, options.console_socket)
    finally:
        if run.web:
            run.web.close()


def console(run: Run, socket: str | None) -> None:
    """Keep both controls on the station's owner thread until an explicit stop."""
    print(HELP)
    while True:
        try:
            line = run.read_command().strip().lower()
            if line == "quit":
                break
            if line == "detach":
                detach(socket)
            else:
                run.command(line)
        except ValueError as exc:
            print(exc)
        except (EOFError, KeyboardInterrupt):
            break


if __name__ == "__main__":
    main()
