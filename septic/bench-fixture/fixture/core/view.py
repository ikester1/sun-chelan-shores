"""The same station observations, meter edges and graphical controls on both targets."""

from fixture.core.lakeside import GALLON, HEAVY_GPM, SELECTORS
from fixture.core.planner import FORMAT, LIMIT, MAX_SPAN, plan_flow

FLOW_NAMES = {"normal": "Normal", "exercise": "Accelerated", "heavy": "Heavy usage"}
HANDLES = {
    "switch1": "Pump 1 switch",
    "switch2": "Pump 2 switch",
    "alternator": "Alternating relay",
}


def label(value):
    """Capitalize a station name on ports without str.title."""
    return value[:1].upper() + value[1:]


def inflow(tank) -> str:
    """Explain the model's current filling rule, including recovery between doses."""
    if tank.inflow_until is not None:
        return "Inflow paused"
    if tank.mode == "standby":
        return "No inflow"
    if tank.panel.trip:
        return "Reserve only" if tank.reserve else "Well tripped · no inflow"
    if tank.mode == "heavy":
        return "%d gal/min · stress test" % HEAVY_GPM
    if tank.faults:
        return "Normal inflow during failure"
    if tank.manual:
        return "Normal inflow with manual settings"
    if tank.recovering:
        return "Normal inflow during recovery"
    if (
        tank.mode == "exercise"
        and tank.panel.origin is None
        and tank.panel.permission
        and not tank.panel.s2
    ):
        return "Faster filling"
    return "Normal inflow"


def station(tank) -> dict:
    """Keep physical state, sensed contacts and command bits individually visible."""
    panel = tank.panel
    return dict(
        second=tank.second,
        mode=tank.mode,
        inflow=inflow(tank),
        inflow_until=tank.inflow_until,
        level=round(tank.volume / tank.per_inch, 2),
        net_gpm=tank.net_gpm,
        depth=tank.capacity / tank.per_inch,
        rise={k: v / tank.per_inch for k, v in tank.rise.items()},
        fall={k: v / tank.per_inch for k, v in tank.fall.items()},
        wet=tank.wet,
        contacts=tank.contacts,
        running=panel.running,
        calls=panel.coils,
        positions={part: tank.position(part) for part in SELECTORS},
        faults=tank.faults,
        expiry=tank.expiry,
        word=panel.word,
        selected="AB"[panel.selected],
        s1=panel.s1,
        s2=panel.s2,
        alarm=panel.alarm,
        well=panel.trip,
        latched=panel.held,
        timer_on=panel.on,
        timer_period=panel.period,
        timer=None if panel.origin is None else (tank.second - panel.origin) % panel.period,
        reserve=round(tank.reserve / GALLON, 1),
        pumped=round(tank.pumped / GALLON, 1),
        added=round(tank.added / GALLON, 1),
        overflow=round(tank.overflow / GALLON, 1),
    )


class StationView:
    """Observe a single owner session. The target supplies wall time, history and pacing."""

    def __init__(self, run, generation: str) -> None:
        """Prepare counters without changing the station or admitting an operator command."""
        self.run = run
        self.tank = run.station
        self.plan = run.session.planner
        self.count = 0
        self.last_poll = -1
        self.last_added = self.tank.added
        self.incoming = 0
        self.previous = {}
        self.rises = dict.fromkeys(self.tank.contacts, 0)
        self.starts = [0, 0]
        self.seconds = [0, 0]
        self.coils = (False, False)
        self.contacts = {}
        self.generation = generation
        self.revision = 0

    def _meters(self) -> None:
        """Count panel contactor operation and float closures, including a failed motor start."""
        tank = self.tank
        for index, on in enumerate(tank.panel.coils):
            if self.coils[index]:
                self.seconds[index] += tank.second - self.last_poll
            if on and not self.coils[index]:
                self.starts[index] += 1
        self.coils = tank.panel.coils
        for key, wet in tank.contacts.items():
            if wet and not self.contacts.get(key):
                self.rises[key] += 1
        self.contacts = dict(tank.contacts)

    def observe(self) -> None:
        """Observe each poll including short failures that occur between two page refreshes."""
        tank, plan = self.tank, self.plan
        speed = self.run.speed if self.run.deadline is not None else 0
        changes = dict(
            mode=tank.mode,
            flow=self.run.session.flow,
            inflow_until=tank.inflow_until,
            speed=speed,
            run_speed=self.run.speed,
            selection=tank.last_selection,
            faults=dict(tank.faults),
            plan=plan.state,
            rows=[r.copy() for r in plan.rows],
            word=tank.panel.word,
            well=tank.panel.trip,
            wet=dict(tank.wet),
        )
        # A coil may fall while waiting for the next call. This is not an operator edit.
        for row in changes["rows"]:
            row.pop("was_on", None)
        before = self.previous
        controls = (
            "mode",
            "flow",
            "inflow_until",
            "speed",
            "run_speed",
            "selection",
            "faults",
            "rows",
            "plan",
        )
        if any(before.get(k) != changes[k] for k in controls):
            self.revision += 1
        if changes != before:
            self._changes(before, changes)
        self.previous = changes
        if self.last_poll != tank.second:
            self._meters()
            self.last_poll = tank.second
            self.incoming = tank.added - self.last_added
            self.last_added = tank.added

    def _changes(self, before, now):
        """Record separate causes even when several changes share one DAS observation."""
        if not before:
            self._event("Station", "Started in Standby")
        elif before["mode"] != now["mode"]:
            self._event(
                "Station",
                "Inflow off"
                if now["mode"] == "standby"
                else "Inflow on · " + FLOW_NAMES[now["mode"]],
            )
        elif before["flow"] != now["flow"]:
            self._event("Station", FLOW_NAMES[now["flow"]] + " selected · inflow off")
        if before.get("inflow_until") != now["inflow_until"]:
            until = now["inflow_until"]
            text = "Scheduled pause ended" if until is None else "Inflow paused"
            if until:
                text += f" for {until - self.tank.second} s"
            self._event("Station", text)
        if before.get("speed") != now["speed"]:
            self._event("Clock", str(now["speed"]) + "×" if now["speed"] else "Paused")
        if before.get("well", False) != now["well"]:
            self._event("Station", "Well breaker tripped" if now["well"] else "Well breaker reset")
        if before.get("word") != now["word"]:
            self._event("DAS", f"Command 0x{now['word']:03X}")
        self._transitions(before, now)

    def _transitions(self, before, now):
        """Keep fault and float transitions independent of the monitor's diagnostics."""
        if before.get("selection") != now["selection"]:
            _, part, position = now["selection"]
            self._event("Station", "Operator set " + HANDLES[part] + " to " + position.upper())
        for key in ("wet", "faults"):
            old = before.get(key, {})
            for part in sorted(set(old) | set(now[key])):
                val = now[key].get(part)
                if val == old.get(part):
                    continue
                if key == "wet":
                    self._event("Float", label(part) + (" wet" if val else " dry"))
                else:
                    self._event("Failure", part + " " + (val or "cleared"))
        if before and before["rows"] != now["rows"]:
            self._plan_event(now)

    def _filter_state(self) -> dict:
        """Show delayed drainage and distinguish Lag demand from an actual shot."""
        if self.tank.name != "sandfilter":
            return {}
        panel, water = self.tank.panel, self.tank.filter
        now = self.tank.second
        delay = None if panel.delay_start is None else max(0, panel.delay_start + panel.delay - now)
        shot = None if panel.shot_start is None else max(0, panel.shot_start + panel.shot - now)
        return dict(
            lag=panel.lag,
            delay=delay,
            shot=shot,
            transit=round(water.in_transit / GALLON, 1),
            retained=round(sum(water.cells) / GALLON, 1),
            spill=round(water.spill / GALLON, 1),
        )

    def state(self) -> dict:
        """Keep clock and device capabilities out of the portable station fields."""
        return dict(
            station(self.tank),
            revision=self.generation + "-" + str(self.revision),
            time=self._time(),
            run=self.generation,
            incoming=self.incoming,
            flow=self.run.session.flow,
            base_flow=self.run.session.base_flow,
            heavy_gpm=HEAVY_GPM,
            rises=self.rises.copy(),
            starts=self.starts.copy(),
            seconds=self.seconds.copy(),
            choices=self.tank.fault_options,
            format=getattr(self.tank, "plan_format", FORMAT),
            limit=LIMIT,
            max_span=MAX_SPAN,
            plan=dict(
                state=self.plan.state,
                start=self.plan.start,
                end=self.plan.end,
                rows=self.plan.rows,
                flow=self.plan.flow,
            ),
            history=self.count,
            **self._filter_state(),
        )

    def _control(self, data):
        """Only named actions can reach the session. No terminal commands or files are accepted."""
        op = data["op"]
        if op in ("mode", "inflow", "end_pause", "flow"):
            self._inflow(op, data)
        elif op == "begin":
            if "format" in data and data["format"] != getattr(self.tank, "plan_format", FORMAT):
                raise ValueError("Choose a plan for this simulation.")
            self.run.session.begin(data["rows"], plan_flow(data))
        elif op == "edit":
            self.run.session.edit(data["index"], data["row"])
        elif op == "cancel":
            self.run.change(("cancel",))
        elif op == "select":
            self.run.change(("select", data["part"], data["position"]))
        elif op == "restore":
            self.run.change(("restore", data["part"]))
        elif op == "fail":
            self._fail(data)
        else:
            raise ValueError("Choose a listed control.")

    def _inflow(self, op, data):
        """Separate manual permission from the timed pause owned by an experiment."""
        confirmed = data.get("confirmed") is True
        if op == "inflow":
            self.run.session.inflow(data["paused"], confirmed=confirmed)
        elif op == "flow":
            self.run.session.select_flow(data["flow"], confirmed=confirmed)
        elif op == "end_pause":
            self.run.session.end_pause()
        else:
            self.run.session.mode(data["mode"], confirmed=confirmed)

    def _fail(self, data):
        """Keep manual holds separate from reserved equipment and other deadlines."""
        if data["part"] in self.tank.faults:
            raise ValueError("Clear the existing failure first.")
        if data["duration"] > MAX_SPAN:
            raise ValueError("Choose up to thirteen weeks.")
        self.run.change(("fail", data["part"], data["fault"], data["duration"]))
