"""Build the independent Sand Filter workstation profile from the reviewed drawings."""

from decimal import Decimal
import re

from fixture.core.sandfilter import GALLON, SandStation
from tools.fixture_inputs import BOARD, HERE, Profile, check_board, reviewed
from tools.electrical.connectivity import Drawing
from targets.simulator.virtual_system import defaults, flow_gpm

CONTROLLER = HERE.parent / "docs/engineering/sandfilter-schematic/sandfilter-controller.kicad_sch"


def pickoffs(drawing: Drawing) -> tuple[int, ...]:
    """Follow physical output terminals to the IN labels, leaving IN11 unused."""
    pins = (
        "F1.1",
        "F5.2",
        "U1.2",
        "F4.1",
        "F3.2",
        "F2.2",
        "CS1.B",
        "CS2.B",
        "F4.2",
        "Alternating_Relay1.1",
        "Alternating_Relay1.2",
    )
    taps = {
        drawing.terminal_nets[pin]: 1 << int(label[2:])
        for label, pin in drawing.pickoff_terminals.items()
        if label != "IN.COM1"
    }
    bits = tuple(
        taps[drawing.terminal_nets[drawing.terminal(ref, number=pin)]]
        for ref, pin in (item.split(".") for item in pins)
    )
    if len(taps) != 11 or set(bits) != {1 << i for i in range(11)}:
        raise ValueError("Review the Sand Filter output terminals")
    return bits


def timing(drawing: Drawing) -> tuple[int, int, int, int]:
    """Read the primary duty and each auxiliary selector, range and dial setting."""
    pin = drawing.terminal("Time_Delay_Relay", number="1")
    description = drawing.instance_fields[pin.instance]["Description"]
    duty = re.fullmatch(r"(\d+)% of (\d+) Min \(~(\d+) min\)", description)
    if not duty:
        raise ValueError("Review the Sand Filter primary timer")
    pct, minutes, on = map(int, duty.groups())
    if minutes * pct != on * 100 or not 0 < on < minutes:
        raise ValueError("Inconsistent Sand Filter duty")
    text = CONTROLLER.read_text().replace("\\n", "\n")
    values = []
    for selector in ("A (On Delay)", "C (1 Shot)"):
        match = re.findall(
            "Selector: "
            + re.escape(selector)
            + r"\nTime Frame: (\d+) min\nTime:\s*([\d.]+) \(~ (\d+) min\)",
            text,
        )
        if len(match) != 1:
            raise ValueError("Review the Sand Filter auxiliary timers")
        frame, dial, nominal = map(Decimal, match[0])
        if frame * dial != 10 * nominal:
            raise ValueError("Inconsistent Sand Filter timer setting")
        values.append(int(nominal * 60))
    return on * 60, minutes * 60, values[0], values[1]


class SandProfile(Profile):
    """Use the shared household generator with independent physical parameters."""

    @property
    def station_type(self) -> type[SandStation]:
        """Select the Sand Filter contacts and hydraulic model."""
        return SandStation

    def parameters(self) -> dict:
        """Freeze drainage as an integer fraction per second."""
        p = self.tank("sand")
        s = self.settings
        seconds = 60 * s["filter_delay_minutes"]
        p.update(
            reserve=0,
            delay=s["tr1"],
            shot=s["tr2"],
            transit=round(60 * s["filter_transit_minutes"]),
            drain=round(1e9 * (1 - 0.1 ** (1 / seconds))),
            cell_capacity=round(GALLON * s["filter_cell_capacity"]),
        )
        return p


def profile() -> SandProfile:
    """Refuse changed sources until the independent cases have been reviewed."""
    drawing = reviewed(
        CONTROLLER,
        "[Mountainside Sand Filter controller, December 18, 2026](../../docs/engineering/sandfilter-schematic/sandfilter-controller.kicad_sch)",
        "SandFilter",
    )
    check_board(reviewed(BOARD, "[Fixture K.9](../pcb/das-fixture.kicad_sch)", "SandFilter"))
    on, period, delay, shot = timing(drawing)
    settings = dict(defaults(), tr1=delay, tr2=shot)
    rates = tuple(flow_gpm(settings, "sand", n) for n in range(3))
    return SandProfile(pickoffs(drawing), on, period, settings, rates)
