"""Stateful Lakeside IR3 and IR4 control-circuit pilot."""

from dataclasses import dataclass
from enum import Enum

from tools.electrical.connectivity import Drawing, Point
from core.lakeside_r1 import R1Plug


class Mode(str, Enum):
    AUTO = "AUTO"
    OFF = "OFF"
    MAN = "MAN"


class FaultMode(str, Enum):
    NO_ACTUATION = "no-actuation"
    NO_OPEN = "no-contact-open"
    NO_CLOSED = "no-contact-closed"
    NC_OPEN = "nc-contact-open"
    NC_CLOSED = "nc-contact-closed"


@dataclass(frozen=True)
class Fault:
    reference: str
    mode: FaultMode | R1Plug

    def __post_init__(self):
        if (
            self.reference == "R1"
            and isinstance(self.mode, R1Plug)
            and self.mode != R1Plug.INSTALLED
        ):
            return
        if self.reference not in ("IR3", "IR4") or not isinstance(self.mode, FaultMode):
            raise ValueError("Fault must identify an installed Lakeside component behavior")


@dataclass(frozen=True)
class Inputs:
    second: int
    redundant_off_wet: bool
    stop_wet: bool
    lead_wet: bool
    lag_wet: bool = False
    high_wet: bool = False
    control_power: bool = True
    modes: tuple[Mode, Mode] = (Mode.AUTO, Mode.AUTO)
    lock: int | None = None
    reset: bool = False
    silence: bool = False


@dataclass(frozen=True)
class Contact:
    label: str
    terminals: tuple[Point, Point]


@dataclass(frozen=True)
class Snapshot:
    second: int
    selected: int
    lead_latch: bool
    timer_phase: str
    powered_coils: tuple[str, ...]
    closed_contacts: tuple[str, ...]
    energized_nets: frozenset[Point]
    inputs: dict[str, bool]
    local_alarms: dict[str, bool]
    uncertainties: tuple[str, ...]


class LakePanel:
    """Model ideal line-side switching. Time steps include caller-supplied events."""

    def __init__(self, drawing: Drawing, on_seconds: int, period: int, selected: int = 0):
        if not 0 < on_seconds < period or selected not in (0, 1):
            raise ValueError("Invalid initial Lakeside timing or pump selection")
        self.drawing = drawing
        self.on_seconds = on_seconds
        self.period = period
        self.selected = selected
        self.lead_latch = False
        self.origin = None
        self.prior_s1 = False
        self.last = None
        self.high_latched = self.low_latched = self.silenced = False

        net = drawing.by_label
        self.line = net("IN6")
        self.stub_output = net("L1 after R1 plug")
        r1 = drawing.terminal("R1", number="8", value="Passive Octal Jumper Plug")
        fields = drawing.instance_fields[r1.instance]
        bridges = tuple(
            sorted(
                tuple(map(int, value.split(",")))
                for field, value in fields.items()
                if field.startswith("Bridge.")
            )
        )
        if bridges != ((1, 3), (6, 8)):
            raise ValueError("Lakeside R1 module differs from the reviewed installed pin bridges")
        self.r1_bridges = {pair: self.contact("R1", *map(str, pair)) for pair in bridges}
        self.require_net(self.line, self.pin("R1", number="1"), self.pin("R1", number="6"))
        self.require_net(self.stub_output, self.pin("R1", number="8"))
        self.neutral = net("NEUT")
        self.pickoffs = {
            name: net(name)
            for name in ("IN8", "IN2", "IN1", "IN0", "IN3", "IN7", "IN6", "IN4", "IN5")
        }
        self.floats = {
            "stop": self.contact("F?", "1", "2", value="Pumps Off"),
            "lead": self.contact("F?", "1", "2", value="Lead Pump On"),
            "lag": self.contact("F?", "1", "2", value="Lag Pump On"),
            "high": self.contact("F?", "1", "2", value="High Water Alarm"),
            "redundant_off": self.contact("F?", "1", "2", value="Redundant Off & Low Level Alarm"),
        }
        self.interface = {ref: self.warrick(ref) for ref in ("IR1", "IR2", "IR3", "IR4")}
        ir2_grounds, ir3_grounds = (
            {
                drawing.terminal_nets[key]
                for key, pin in drawing.pins.items()
                if pin.reference == ref and pin.name == "G"
            }
            for ref in ("IR2", "IR3")
        )
        joined_grounds = ir2_grounds & ir3_grounds
        if len(joined_grounds) != 1:
            raise ValueError("Lakeside IR2 to IR3 sensing ground jumper must resolve uniquely")
        ir2_ground = joined_grounds.pop()
        self.ir3_ground_bridge = Contact(
            "IR3:internal sensing G-G", (ir2_ground, self.floats["stop"].terminals[0])
        )
        self.sensing = {
            ref: (self.pin(ref, name="H"), self.pin(ref, name="G", net=ground))
            for ref, ground in (
                ("IR1", self.floats["high"].terminals[0]),
                ("IR2", ir2_ground),
                ("IR3", self.floats["stop"].terminals[0]),
                ("IR4", self.floats["redundant_off"].terminals[0]),
            )
        }
        self.lead_low_terminal = self.pin("IR3", name="L")
        self.require_net(
            self.lead_low_terminal,
            self.floats["stop"].terminals[1],
            self.floats["lead"].terminals[0],
            self.floats["lag"].terminals[0],
        )
        for ref, key in (
            ("IR1", "high"),
            ("IR2", "lag"),
            ("IR3", "lead"),
            ("IR4", "redundant_off"),
        ):
            self.require_net(self.sensing[ref][0], self.floats[key].terminals[1])
        self.timer_output = self.contact("Time_Delay_Relay", "3", "1")
        self.timer_supply = self.pin("Time_Delay_Relay", number="2")
        self.alternator_supply = self.pin("Alternating_Relay", name="L1")
        self.alternator_outputs = tuple(
            self.pin("Alternating_Relay", name=name) for name in ("LA", "LB")
        )
        self.switches = {
            mode: tuple(self.contact("SW?", pin, "3", value=f"P{i}") for i in (1, 2))
            for mode, pin in ((Mode.AUTO, "1"), (Mode.MAN, "4"))
        }
        self.motor_coils = tuple(
            self.pin("M?", number="2", value=f"P{i} Contactor Coil") for i in (1, 2)
        )
        self.aux_contacts = tuple(
            self.contact(f"Contactor{i}", "13NO", "14NO", names=True) for i in (1, 2)
        )
        self.current_switches = tuple(
            self.contact(f"CS{i}", "A", "B", value="ACSN100-AE-F") for i in (1, 2)
        )
        self.alarm_relays = {ref: self.pin(ref, number="7") for ref in ("R3", "R4")}
        self.alarm_contacts = {ref: self.contact(ref, "3", "1") for ref in self.alarm_relays}

        for reference, number, value in (
            ("Time_Delay_Relay", "7", None),
            ("R3", "2", None),
            ("R4", "2", None),
            ("M?", "1", "P1 Contactor Coil"),
            ("M?", "1", "P2 Contactor Coil"),
            ("Alternating_Relay", "6", None),
        ):
            self.require_net(self.neutral, self.pin(reference, number=number, value=value))
        for i, output in enumerate(self.alternator_outputs):
            self.require_net(output, self.switches[Mode.AUTO][i].terminals[0])
            self.require_net(self.motor_coils[i], self.switches[Mode.AUTO][i].terminals[1])
            self.require_net(self.pickoffs["IN8"], self.switches[Mode.MAN][i].terminals[0])
            self.require_net(self.line, self.aux_contacts[i].terminals[0])
            self.require_net(self.line, self.current_switches[i].terminals[0])
            output = self.pickoffs[f"IN{i + 4}"]
            self.require_net(output, self.current_switches[i].terminals[1])
            if output in (self.line, self.neutral, *(c.terminals[1] for c in self.aux_contacts)):
                raise ValueError(
                    "Current switch output must be independent of the meter and lamp wiring"
                )
        self.require_net(self.pickoffs["IN2"], self.timer_supply, self.timer_output.terminals[0])
        self.require_net(self.pickoffs["IN3"], self.timer_output.terminals[1])
        for ref, pickoff in (("IR1", "IN0"), ("IR2", "IN1"), ("IR3", "IN2")):
            self.require_net(self.pickoffs[pickoff], self.interface[ref]["NO"].terminals[1])
        self.require_net(self.pickoffs["IN8"], self.interface["IR4"]["NC"].terminals[1])
        self.require_net(self.alarm_relays["R4"], self.interface["IR4"]["NO"].terminals[1])
        self.require_net(self.alarm_relays["R3"], self.pickoffs["IN0"])
        for contact in self.alarm_contacts.values():
            self.require_net(self.line, contact.terminals[0])
            self.require_net(self.pickoffs["IN7"], contact.terminals[1])

    @staticmethod
    def require_net(expected, *terminals):
        if any(net != expected for net in terminals):
            raise ValueError(f"Lakeside model binding changed at native net {expected}")

    def pin(self, reference, **criteria):
        return self.drawing.terminal_nets[self.drawing.terminal(reference, **criteria)]

    def contact(self, reference, first, second, value=None, *, names=False):
        identity = "name" if names else "number"
        terminals = tuple(
            self.pin(reference, value=value, **{identity: pin}) for pin in (first, second)
        )
        return Contact(f"{value or reference}:{first}-{second}", terminals)

    def warrick(self, reference):
        source = self.stub_output if reference in ("IR1", "IR4") else self.pickoffs["IN8"]
        # The two AC pins share a drawn name. Identify them by the independently
        # documented source and neutral connections.
        self.pin(reference, name="AC", net=self.neutral)
        self.pin(reference, name="AC", net=source)
        common = self.pin(reference, name="C")
        self.require_net(source, common)
        return {
            "supply": source,
            **{
                pole: Contact(f"{reference}:C-{pole}", (common, self.pin(reference, name=pole)))
                for pole in ("NO", "NC")
            },
        }

    @staticmethod
    def walk(seeds, contacts):
        energized = set(seeds)
        while True:
            added = {
                finish
                for contact in contacts
                for start, finish in (contact.terminals, contact.terminals[::-1])
                if start in energized
            }
            if added <= energized:
                return energized
            energized.update(added)

    @staticmethod
    def output_contacts(ref, actuated, fault):
        states = {"NO": actuated, "NC": not actuated}
        if fault and fault.reference == ref:
            override = {
                FaultMode.NO_OPEN: ("NO", False),
                FaultMode.NO_CLOSED: ("NO", True),
                FaultMode.NC_OPEN: ("NC", False),
                FaultMode.NC_CLOSED: ("NC", True),
            }.get(fault.mode)
            if override:
                pole, state = override
                states[pole] = state
        return [pole for pole, state in states.items() if state]

    def step(self, event: Inputs, fault: Fault | None = None, *, motor_paths=(True, True)):
        if (self.last is not None and event.second < self.last) or event.lock not in (None, 0, 1):
            raise ValueError("Out-of-order input or invalid alternator lock")
        if len(event.modes) != 2 or not all(isinstance(mode, Mode) for mode in event.modes):
            raise ValueError("Two valid pump switch positions are required")
        self.last = event.second
        coils = []
        contacts = []
        uncertainties = []
        seeds = {self.line} if event.control_power else set()
        plug = fault.mode if fault and fault.reference == "R1" else R1Plug.INSTALLED
        contacts.extend(contact for pair, contact in self.r1_bridges.items() if plug.closes(pair))
        r1_feed = self.stub_output in self.walk(seeds, contacts)
        float_states = {
            "stop": event.stop_wet,
            "lead": event.lead_wet,
            "lag": event.lag_wet,
            "high": event.high_wet,
            "redundant_off": not event.redundant_off_wet,
        }

        def responds(reference, sensed):
            powered = self.interface[reference]["supply"] in self.walk(seeds, contacts)
            failed = (
                fault is not None
                and fault.reference == reference
                and fault.mode == FaultMode.NO_ACTUATION
            )
            actuated = powered and sensed and not failed
            if actuated:
                coils.append(reference)
            contacts.extend(
                self.interface[reference][pole]
                for pole in self.output_contacts(reference, actuated, fault)
            )
            return actuated

        sensor_contacts = [
            self.ir3_ground_bridge,
            *(self.floats[key] for key, closed in float_states.items() if closed),
        ]

        def continuity(ref):
            high, ground = self.sensing[ref]
            return high in self.walk({ground}, sensor_contacts)

        responds("IR4", continuity("IR4"))
        responds("IR1", continuity("IR1"))
        lead, ground = self.sensing["IR3"]
        stop_closed = self.lead_low_terminal in self.walk({ground}, sensor_contacts)
        if lead in self.walk({self.lead_low_terminal}, sensor_contacts) and not stop_closed:
            uncertainties.append("IR3 contradictory sensing uses provisional Stop priority")
        self.lead_latch = responds("IR3", stop_closed and (continuity("IR3") or self.lead_latch))
        if event.lag_wet and not stop_closed:
            uncertainties.append("IR2 pickup with Lag wet and Stop open is unverified")
        responds("IR2", continuity("IR2"))

        if self.timer_supply not in self.walk(seeds, contacts):
            self.origin = None
        elif self.origin is None:
            self.origin = event.second
        phase = "unpowered"
        if self.origin is not None:
            coils.append("Time_Delay_Relay")
            elapsed = (event.second - self.origin) % self.period
            phase = "dose" if elapsed < self.on_seconds else "rest"
            if phase == "dose":
                contacts.append(self.timer_output)
        energized = self.walk(seeds, contacts)
        s1 = self.pickoffs["IN3"] in energized
        s2 = self.pickoffs["IN1"] in energized
        if event.lock is not None:
            self.selected = event.lock
        elif r1_feed and self.prior_s1 and not s1:
            self.selected = 1 - self.selected
        if not r1_feed:
            uncertainties.append(
                "Alternator selection after supply loss requires field verification"
            )
        if event.lock is not None and s2:
            uncertainties.append("Locked-selector Lag routing requires field verification")
        self.prior_s1 = s1
        if self.alternator_supply in energized:
            if s1:
                contacts.append(
                    Contact(
                        "Alternating_Relay:S1 output",
                        (self.alternator_supply, self.alternator_outputs[self.selected]),
                    )
                )
            if s2 and event.lock is None:
                contacts.append(
                    Contact(
                        "Alternating_Relay:S2 output",
                        (self.alternator_supply, self.alternator_outputs[1 - self.selected]),
                    )
                )
        contacts.extend(
            self.switches[mode][index] for index, mode in enumerate(event.modes) if mode != Mode.OFF
        )
        for ref, supply in self.alarm_relays.items():
            if supply in energized:
                coils.append(ref)
                contacts.append(self.alarm_contacts[ref])
        energized = self.walk(seeds, contacts)
        for index, supply in enumerate(self.motor_coils):
            if supply in energized:
                coils.append(f"P{index + 1} contactor")
                contacts.append(self.aux_contacts[index])
                # A healthy motor branch draws current. A lost motor feed leaves the panel lamp on.
                if motor_paths[index]:
                    contacts.append(self.current_switches[index])
        energized = self.walk(seeds, contacts)
        high, low = (self.alarm_relays[ref] in energized for ref in ("R3", "R4"))
        common_alarm = self.pickoffs["IN7"] in energized
        # Holding circuit behavior is documented in the panel fidelity review.
        self.high_latched = event.control_power and (high or self.high_latched and not event.reset)
        self.low_latched = event.control_power and (low or self.low_latched and not event.reset)
        self.silenced = common_alarm and (event.silence or self.silenced)
        local = {
            "high_lamp": self.high_latched,
            "low_lamp": self.low_latched,
            "common_alarm": common_alarm,
            "horn": common_alarm and not self.silenced,
        }
        contacts.extend(sensor_contacts)
        return Snapshot(
            event.second,
            self.selected,
            self.lead_latch,
            phase,
            tuple(coils),
            tuple(sorted(contact.label for contact in contacts)),
            frozenset(energized),
            {name: supply in energized for name, supply in self.pickoffs.items()},
            local,
            tuple(uncertainties),
        )
