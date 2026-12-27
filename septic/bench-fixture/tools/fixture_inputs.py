"""Workstation preparation of reviewed Lakeside parameters without a monitor mapping."""

import hashlib
import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import NamedTuple
from zoneinfo import ZoneInfo

from tools.electrical.connectivity import Drawing, read
from targets.simulator.virtual_system import Households, defaults, flow_gpm
from targets.simulator.physical_system import FRESH_WATER_RESERVE_GALLONS
from fixture.core.lakeside import FLOATS, GALLON, Station

HERE = Path(__file__).resolve().parents[1]
CONTROLLER = HERE.parent / "docs/engineering/lakeside-schematic/lakeside-controller.kicad_sch"
BOARD = HERE / "pcb/das-fixture.kicad_sch"
ZONE = ZoneInfo("America/Los_Angeles")
START = int(datetime(2026, 1, 5, 6, tzinfo=ZONE).timestamp())


def reviewed(path: Path, title: str, station: str = "Lakeside") -> Drawing:
    """Require the exact source reviewed for the handwritten cases, including untapped nets."""
    cases = (HERE / f"docs/{station.lower()}-reference-cases.md").read_text(encoding="utf-8")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if f"| {title} | `{digest}` |" not in cases:
        raise ValueError(f"Review the {station} reference cases before using changed {path.name}")
    return read(path)


def check_board(board: Drawing) -> None:
    """Check each GP, driver, relay and connector against the K.9 channel worksheet."""
    outputs = set()
    connectors = (
        "J4.2",
        "J4.3",
        "J4.4",
        "J3.1",
        "J3.2",
        "J3.3",
        "J3.4",
        "J2.1",
        "J2.2",
        "J2.3",
        "J2.4",
        "J6.1",
    )
    for i, terminal in enumerate(connectors):
        jack, pin = terminal.split(".")
        gp = board.terminal("U2", name=f"GP{i}")
        driver = "U3" if i < 6 else "U4"
        channel = str(1 + i % 6)
        source = board.terminal(driver, name=channel + "B")
        sink = board.terminal(driver, name=channel + "C")
        relay = f"K{i + 1}"
        nets = board.terminal_nets
        output = nets[board.terminal(relay, number="3")]
        if (
            nets[gp] != nets[source]
            or nets[sink] != nets[board.terminal(relay, number="2")]
            or output != board.by_label(f"IN{i}")
            or output != nets[board.terminal(jack, number=pin)]
            or output in outputs
        ):
            raise ValueError(f"Unverified K.9 path from GP{i}")
        outputs.add(output)


def pickoffs(drawing: Drawing, shunt_trip: bool = False) -> tuple[int, ...]:
    """Include K3 terminal 5 only in the commissioned workstation model."""
    terminals = (
        drawing.terminal("IR1", name="NO"),
        drawing.terminal("IR2", name="NO"),
        drawing.terminal("IR3", name="NO"),
        drawing.terminal("Time_Delay_Relay", number="1"),
        drawing.terminal("CS1", number="B"),
        drawing.terminal("CS2", number="B"),
        drawing.terminal("R4", number="8"),
        drawing.terminal("R3", number="1"),
        drawing.terminal("IR4", name="NC"),
    )
    if shunt_trip:
        terminals += (drawing.terminal("K3", number="5"),)
    taps = {
        drawing.terminal_nets[terminal]: 1 << int(name[2:])
        for name, terminal in drawing.pickoff_terminals.items()
        if name != "IN.COM1"
    }
    bits = tuple(taps[drawing.terminal_nets[pin]] for pin in terminals)
    if set(bits) != {1 << i for i in range(len(terminals))} or len(taps) != 10:
        raise ValueError("Missing, shorted or unreviewed Lakeside pickoff")
    return bits


def timing(drawing: Drawing) -> tuple[int, int]:
    """Convert the timer's own annotation to whole seconds, independently of core."""
    pin = drawing.terminal("Time_Delay_Relay", number="1")
    description = drawing.instance_fields[pin.instance]["Description"]
    match = re.fullmatch(
        r"([\d.]+) min total cycle time, start with ([\d.]+) minutes ON", description
    )
    if not match:
        raise ValueError("Unrecognized Lakeside timer annotation")
    period, on = (Decimal(n) * 60 for n in match.groups())
    if not 0 < on < period or int(on) != on or int(period) != period:
        raise ValueError("Unsupported timer interval")
    return int(on), int(period)


class Profile(NamedTuple):
    """Keep host-derived data separate from the small station state."""

    bits: tuple[int, ...]
    on: int
    period: int
    settings: dict
    rates: tuple[float, ...]

    @property
    def station_type(self) -> type[Station]:
        """Default to the original Lakeside model for standalone packages."""
        return Station

    def parameters(self) -> dict:
        """Freeze only physical data and reviewed drawing settings, without desktop timing."""
        return self.tank("lake")

    def tank(self, site: str) -> dict:
        """Use only the selected physical geometry and pump operating points."""
        settings = self.settings
        per_inch = round(settings[site + "_gallons_per_inch"] * GALLON)
        return {
            "bits": self.bits,
            "on": self.on,
            "period": self.period,
            "per_inch": per_inch,
            "capacity": round(settings[site + "_depth_inches"] * per_inch),
            "rise": {k: round(settings[site + "_" + k + "_inches"] * per_inch) for k in FLOATS},
            "travel": round(settings[site + "_float_differential_inches"] * per_inch),
            "rates": tuple(round(rate * 1000) for rate in self.rates),
            "reserve": round(FRESH_WATER_RESERVE_GALLONS * GALLON),
        }

    def station(self, selected: int = 0) -> Station:
        """Create a fresh station without loading installed or live simulator settings."""
        return self.station_type(self.parameters(), selected)

    def intervals(self, seed: int, wall: int = START, zone: ZoneInfo = ZONE):
        """Yield successive four-home durations and volume per second from the desktop solver."""
        homes = Households(self.settings, zone, seed)
        state = {"occupancy_mode": "fixed", "occupied_homes": 4}
        while True:
            rate, boundary = homes.rate(wall, state)
            yield int(boundary - wall), round(rate * GALLON)
            wall = boundary


def profile(*, shunt_trip: bool = False) -> Profile:
    """Read both drawings and solve the one- and two-pump operating points once."""
    drawing = reviewed(CONTROLLER, "Lakeside 1H")
    check_board(reviewed(BOARD, "Fixture K.9"))
    settings = defaults()
    rates = tuple(flow_gpm(settings, "lake", n) for n in range(3))
    return Profile(pickoffs(drawing, shunt_trip), *timing(drawing), settings, rates)
