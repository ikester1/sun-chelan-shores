"""Lakeside fixture logic. No monitor, workstation, filesystem or GPIO dependencies."""

# One second of flow at 0.001 gallon/minute. Integer volume keeps threshold
# crossings deterministic even on targets with single-precision floats.
GALLON = 60000
HEAVY_GPM = 10
FLOWS = ("normal", "exercise", "heavy")
FLOATS = ("ro", "stop", "lead", "lag", "high")
SELECTORS = {
    "switch1": ("auto", "off", "man"),
    "switch2": ("auto", "off", "man"),
    "alternator": ("alternate", "a", "b"),
}
FAULTS = {
    "power": ("off",),
    "r1": ("absent", "open13", "open68"),
    "ir3": ("open",),
    "ir4": ("open",),
    "timer": ("open", "closed"),
    "alternator": ("stuck",) + SELECTORS["alternator"][1:],
    "pump1": ("no_start", "no_flow"),
    "pump2": ("no_start", "no_flow"),
    "switch1": SELECTORS["switch1"][1:],
    "switch2": SELECTORS["switch2"][1:],
    "cs1": ("open", "closed"),
    "cs2": ("open", "closed"),
}
for key in FLOATS:
    FAULTS[key] = ("wet", "dry")


def check_position(part: str, position: str) -> None:
    """Only the three panel selectors accept direct changes."""
    if not isinstance(part, str) or position not in SELECTORS.get(part, ()):
        raise ValueError("Choose a valid pump switch or alternating relay position.")


class Panel:
    """Line-side observations in the order of the fixture's drawn contact paths."""

    def __init__(self, bits: tuple, on: int, period: int, selected: int = 0) -> None:
        """Start with a known selection for a controlled trial."""
        self.bits = bits
        self.on = on
        self.period = period
        self.selected = selected
        self.held = False
        self.origin = None
        self.s1 = False
        self.s2 = False
        self.high = self.trip = False
        self.alarm = self.silenced = False
        self.permission = False
        self.coils = (False, False)
        self.running = (False, False)
        self.word = 0

    def silence(self) -> None:
        """Silence only the horn. The DAS observes the upstream common alarm bus."""
        self.silenced = self.alarm

    def _timer(self, now, demand, fault):
        """A failed output contact does not stop the powered timing mechanism."""
        if not demand:
            self.origin = None
            return False
        if self.origin is None:
            self.origin = now
        if fault:
            return fault == "closed"
        return (now - self.origin) % self.period < self.on

    def _route(self, feed, s1, faults):
        """Alternate at the falling S1 edge while the supply remains present."""
        lock = faults.get("alternator")
        if not feed:
            # Selection after power loss remains unverified. Choose A for repeatability.
            self.selected = 0
        elif lock in ("a", "b"):
            self.selected = int(lock == "b")
        elif self.s1 and not s1 and not lock:
            self.selected = 1 - self.selected
        self.s1 = s1
        # Follow the reviewed provisional routing for a locked selector during Lag.
        other = self.s2 and lock not in ("a", "b")
        return (other, s1) if self.selected else (s1, other)

    def _motor(self, automatic, switch):
        """HAND bypasses requests but retains the Lakeside low-level cutoff."""
        return self.permission and (switch == "man" or (not switch and automatic))

    def _indication(self, actual, contact):
        """The current switch can misreport an energized or a stopped branch."""
        return actual if not contact else contact == "closed"

    def evaluate(self, now: int, wet: dict, faults: dict) -> int:
        """Resolve contacts and motor current, then issue one complete raw DAS word."""
        power = "power" not in faults
        feed = power and faults.get("r1") not in ("absent", "open68")
        low = feed and not wet["ro"]
        self.high = feed and wet["high"]
        # K3 switches a separately protected supply. Its voltage is not breaker feedback.
        self.trip = self.high and "cb4" not in faults
        self.alarm = self.high or low
        self.silenced = self.silenced and self.alarm
        self.permission = feed and not low and "ir4" not in faults
        # The shared sensing return uses Stop priority for contradictory inputs.
        stop = self.permission and wet["stop"]
        # IR3 can still hold in while its normally open output contact has failed.
        self.held = stop and (wet["lead"] or self.held)
        demand = self.held and "ir3" not in faults
        self.s2 = stop and wet["lag"]
        requests = self._route(feed, self._timer(now, demand, faults.get("timer")), faults)
        self.coils = (
            self._motor(requests[0], faults.get("switch1")),
            self._motor(requests[1], faults.get("switch2")),
        )
        a = self.coils[0] and faults.get("pump1") != "no_start"
        b = self.coils[1] and faults.get("pump2") != "no_start"
        self.running = (a, b)
        # CS1 and CS2 use fused L1 upstream of the plug and permission contact.
        contacts = (
            self.high,
            self.s2,
            demand,
            self.s1,
            power and self._indication(a, faults.get("cs1")),
            power and self._indication(b, faults.get("cs2")),
            power,
            self.alarm,
            self.permission,
            self.trip,
        )
        self.word = sum(bit for bit, live in zip(self.bits, contacts) if live)
        return self.word


class Station:
    """One evolving tank with independent physical, electrical and sensed states."""

    fault_options = FAULTS
    name = "lakeside"

    def _make_panel(self, params, selected):
        """Keep station-specific wiring outside the common tank loop."""
        return Panel(params["bits"], params["on"], params["period"], selected)

    def __init__(self, params: dict, selected: int = 0) -> None:
        """Start at Stop release using identical integer quantities on both targets."""
        self.panel = self._make_panel(params, selected)
        if len(self.panel.bits) == 10:
            self.fault_options = dict(FAULTS, cb4=("open",))
        self.per_inch = params["per_inch"]
        self.capacity = params["capacity"]
        self.rise = params["rise"]
        self.fall = {k: v - params["travel"] for k, v in self.rise.items()}
        self.volume = self.fall["stop"]
        self.net_gpm = 0
        self.wet = dict.fromkeys(FLOATS, False)
        self.contacts = {}
        self.rates = params["rates"]
        self.full_reserve = self.reserve = params["reserve"]
        self.faults = {}
        self.expiry = {}
        self.manual = {}
        self.last_selection = None
        self.mode = "standby"
        # None admits household water, zero holds it manually, a deadline holds it until then.
        self.inflow_until = None
        self.second = self.pumped = self.overflow = self.added = 0
        self.recovering = False
        self.evaluate()

    def evaluate(self) -> int:
        """Track real float travel behind any held contact, including during outages."""
        for key in FLOATS:
            if self.wet[key]:
                self.wet[key] = self.volume > self.fall[key]
            else:
                self.wet[key] = self.volume >= self.rise[key]
            self.contacts[key] = (
                self.faults.get(key) == "wet" if key in self.faults else self.wet[key]
            )
        # A hand setting uses the same contacts as a timed setting. Locking A or B
        # can mask a stuck alternator without repairing it.
        inputs = self.faults
        if self.manual:
            inputs = self.faults.copy()
            inputs.update(self.manual)
        word = self.panel.evaluate(self.second, self.contacts, inputs)
        if not self.panel.trip:
            self.reserve = self.full_reserve
        if self.recovered():
            self.recovering = False
        return word

    def recovered(self) -> bool:
        """An idle timer rest above Stop cannot finish a recovery."""
        return (
            not self.faults
            and not self.manual
            and self.volume <= self.fall["stop"]
            and not any(self.panel.running)
        )

    def position(self, part: str) -> str:
        """Report the handle position even without supply or with failed alternation."""
        positions = SELECTORS[part]
        hold = self.faults.get(part)
        return hold if hold in positions else self.manual.get(part, positions[0])

    def select(self, part: str, position: str) -> None:
        """Move one handle directly, retiring only a hold on that position."""
        check_position(part, position)
        if position == self.position(part):
            return
        if self.faults.get(part) in SELECTORS[part]:
            self.faults.pop(part)
            self.expiry.pop(part, None)
        if position == SELECTORS[part][0]:
            self.manual.pop(part, None)
        else:
            self.manual[part] = position
            self.recovering = True
        self.last_selection = (self.second, part, position)
        self.evaluate()

    def check_fault(self, part: str, state: str, seconds: int = 0) -> None:
        """Validate a change before the workstation advances to its next poll."""
        if state not in self.fault_options.get(part, ()) or type(seconds) is not int or seconds < 0:
            raise ValueError("Unknown component, invalid fault or invalid duration")
        if part in self.faults and self.faults[part] != state:
            raise ValueError("Restore " + part + " before changing its fault")

    def fail(self, part: str, state: str, seconds: int = 0) -> None:
        """Keep existing deadlines on repeated requests."""
        self.check_fault(part, state, seconds)
        if part in self.faults:
            return
        if state in SELECTORS.get(part, ()):
            # A scheduled position takes over at its start, even for the same setting.
            self.manual.pop(part, None)
        self.faults[part] = state
        if seconds:
            self.expiry[part] = self.second + seconds
        self.recovering = True
        self.evaluate()

    def restore(self, part: str) -> None:
        """Repair in place, with no intermediate commands during a group repair."""
        if part == "all":
            self.faults.clear()
            self.expiry.clear()
        elif part in self.fault_options:
            self.faults.pop(part, None)
            self.expiry.pop(part, None)
        else:
            raise ValueError("Specify a component or all")
        self.evaluate()

    def _incoming(self, household):
        """Apply sustained demand upstream of the well reserve and the panel logic."""
        if self.mode == "standby" or self.inflow_until is not None:
            return 0
        if self.mode == "heavy":
            household = HEAVY_GPM * GALLON // 60
        if self.panel.trip:
            used = min(household, self.reserve)
            self.reserve -= used
            return used
        if (
            self.mode != "exercise"
            or self.recovering
            or self.panel.origin is not None
            or not self.panel.permission
            or self.panel.s2
        ):
            return household
        # Stop at each rising boundary. A quiet household hour still makes progress.
        for key in FLOATS:
            if self.volume < self.rise[key]:
                return max(household, min(GALLON, self.rise[key] - self.volume))
        return household

    def tick(self, household: int) -> int:
        """Integrate one elapsed second before resolving simultaneous edges and repairs."""
        incoming = self._incoming(household)
        a, b = self.panel.running
        flowing = int(a and self.faults.get("pump1") != "no_flow") + int(
            b and self.faults.get("pump2") != "no_flow"
        )
        discharged = min(self.volume, self.rates[flowing])
        self.added += incoming
        self.pumped += discharged
        previous = self.volume
        self.volume += incoming - discharged
        self.overflow += max(0, self.volume - self.capacity)
        self.volume = min(self.volume, self.capacity)
        # Last completed station second, including any spill. Browser refreshes
        # and catch-up polls must not change the interval used for this rate.
        self.net_gpm = (self.volume - previous) * 60 / GALLON
        self.second += 1
        self.expire()
        return self.evaluate()

    def expire(self) -> None:
        """Remove all due holds together, including when checking planned control times."""
        if self.inflow_until and self.second >= self.inflow_until:
            self.inflow_until = None
        if self.expiry:
            for key in tuple(self.expiry):
                if self.second >= self.expiry[key]:
                    del self.faults[key]
                    del self.expiry[key]
