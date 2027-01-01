"""Station-owned timers for equipment failures and household inflow pauses."""

from fixture.core.lakeside import FAULTS, FLOWS, Station

LEGACY_FORMAT = "lakeside-plan-v1"
FORMAT = "lakeside-plan-v2"
LIMIT = 32
FIELDS = ("part", "fault", "when", "value", "duration")
WEEK = 7 * 86400
MAX_SPAN = 13 * WEEK


def plan_flow(data: dict) -> str:
    """Accept old faster-fill flags while keeping heavy usage an explicit choice."""
    if "flow" in data:
        if "exercise" in data or data["flow"] not in FLOWS:
            raise ValueError("Choose one inflow setting.")
        return data["flow"]
    fast = data.get("exercise", data.get("format") == LEGACY_FORMAT)
    if type(fast) is not bool or data.get("format") == FORMAT:
        raise ValueError("Choose an inflow setting.")
    return "exercise" if fast else "normal"


def check_row(spec: dict, choices: dict = FAULTS) -> None:
    """Validate an entire portable row before admitting any change."""
    if not isinstance(spec, dict) or len(spec) != len(FIELDS) or any(k not in spec for k in FIELDS):
        raise ValueError("Choose equipment, failure, start and duration.")
    part, fault, when, value, duration = (spec[k] for k in FIELDS)
    if part == "inflow":
        if fault != "pause":
            raise ValueError("Choose Pause inflow.")
    elif not isinstance(part, str) or fault not in choices.get(part, ()):
        raise ValueError("Choose a failure available for this equipment.")
    # Only an explicit null on an equipment row means "Until cleared".
    if duration is not None or part == "inflow":
        if type(duration) is not int or not 1 <= duration <= MAX_SPAN:
            raise ValueError("Choose a duration from one second to thirteen weeks.")
    _check_start(part, when, value)


def _check_start(part, when, value):
    """Only pump failures may wait for a pump call. All steps support clock starts."""
    if type(value) is not int or when not in ("now", "after", "at", "call"):
        raise ValueError("Choose a valid start condition.")
    if when == "after" and not 1 <= value <= MAX_SPAN:
        raise ValueError("Choose a delay from one second to thirteen weeks.")
    if when == "at" and not 0 <= value < 86400:
        raise ValueError("Choose a simulation time.")
    if when == "call" and part not in ("pump1", "pump2"):
        raise ValueError("Next call is available for pumps only.")
    if when in ("call", "now") and value != 0:
        raise ValueError("This start condition needs no delay.")


def next_time(second: int, value: int) -> int:
    """Resolve a time of day on the fixture's initial 06:00 clock."""
    return second + ((value - 21600 - second) % 86400 or 86400)


def conflict(a: dict, b: dict) -> bool:
    """Reserve uncertain call times exclusively and allow consecutive timed holds."""
    if a["part"] != b["part"] or b["state"] == "done":
        return False
    if a["due"] is None or b["due"] is None:
        return True
    if a["due"] > b["due"]:
        a, b = b, a
    return a["duration"] is None or b["due"] < a["due"] + a["duration"]


class Planner:
    """Apply a bounded plan in place, preserving the rest of the physical run."""

    def __init__(self, station: Station) -> None:
        """Begin with no active or retained plan."""
        self.station = station
        self.state = "idle"
        self.flow = "normal"
        self.start = self.end = None
        self.rows = []
        self.at = next_time

    def _deadline(self, spec, base):
        """Keep every delay relative to the original start, including after an edit."""
        when, value = spec["when"], spec["value"]
        now = self.station.second
        if when == "call":
            return None
        if when == "at":
            return self.at(now, value)
        if when == "now":
            # Block the next second's water before integrating it. Electrical changes
            # still belong to the next published observation.
            return now if spec["part"] == "inflow" else now + 1
        if base + value <= now:
            raise ValueError("That delay has passed. Choose Now or a later start.")
        return base + value

    def _pending(self, spec, base, others, previous=None):
        """Resolve a candidate without mutating the currently running plan."""
        check_row(spec, self.station.fault_options)
        part = spec["part"]
        if part in self.station.faults and not any(
            r["part"] == part and r["state"] == "active" for r in others
        ):
            raise ValueError("This equipment already has a fault. Clear it first.")
        row = dict(spec)
        # Editing the duration after a clock correction is not a new choice of start time.
        if (
            previous
            and spec["when"] == previous["when"] == "at"
            and spec["value"] == previous["value"]
        ):
            due = previous["due"]
        else:
            due = self._deadline(spec, base)
        row.update(state="pending", due=due)
        if spec["when"] == "call":
            row["was_on"] = self.station.panel.coils[int(part[-1]) - 1]
        if any(conflict(row, r) for r in others):
            if part == "inflow":
                raise ValueError("Inflow pauses overlap. Change their times.")
            raise ValueError(
                "Two failures on the same equipment could overlap. Change their times."
            )
        return row

    def begin(self, specs: list, flow: str = "normal") -> None:
        """Validate all rows together before replacing the last finished plan."""
        if self.state == "running":
            raise ValueError("An experiment is already running.")
        if not isinstance(specs, list) or not 1 <= len(specs) <= LIMIT:
            raise ValueError("Choose 1 to %d steps." % LIMIT)
        if flow not in FLOWS:
            raise ValueError("Choose an inflow setting.")
        base = self.station.second
        rows = []
        for spec in specs:
            rows.append(self._pending(spec, base, rows))
        self.flow = flow
        self.rows, self.start, self.end, self.state = rows, base, None, "running"

    def edit(self, index: int, spec) -> None:
        """Add, remove or replace a pending row without disturbing other deadlines."""
        if self.state != "running" or type(index) is not int or not 0 <= index <= len(self.rows):
            raise ValueError("This experiment has changed. Check the current plan.")
        if index == len(self.rows):
            if index == LIMIT:
                raise ValueError("A plan can have at most %d steps." % LIMIT)
            self.rows.append(self._pending(spec, self.start, self.rows))
            return
        if self.rows[index]["state"] != "pending":
            raise ValueError("Only pending steps can be edited.")
        if spec is None:
            self.rows.pop(index)
            self._finish()
        else:
            others = self.rows[:index] + self.rows[index + 1 :]
            self.rows[index] = self._pending(spec, self.start, others, self.rows[index])

    def _finish(self):
        """Finish after the last hold clears and leave the station running."""
        if all(r["state"] == "done" for r in self.rows):
            self.end = self.station.second
            self.state = "completed"

    def _ready(self, row):
        """A pump call is a fresh contactor request even if the motor fails to start."""
        if row["when"] != "call":
            return self.station.second >= row["due"]
        on = self.station.panel.coils[int(row["part"][-1]) - 1]
        rising = on and not row["was_on"]
        row["was_on"] = on
        return rising

    def step(self, apply) -> None:
        """Retire expired holds before resolving new calls and delivering one settled word."""
        if self.state != "running":
            return
        for row in self.rows:
            if row["state"] != "active":
                continue
            if row["part"] == "inflow":
                ended = self.station.inflow_until is None
            else:
                ended = row["part"] not in self.station.faults
            if ended:
                row.update(state="done", ended=self.station.second)
        # Settle timed selector or power changes before looking for fresh pump calls.
        self._activate(apply, False)
        self._activate(apply, True)
        self._finish()

    def _activate(self, apply, calls):
        """Apply like triggers together so the order of the form does not mask a call."""
        for row in self.rows:
            if row["state"] == "pending" and (row["when"] == "call") == calls and self._ready(row):
                if row["part"] == "inflow":
                    apply(("pause_inflow", row["duration"]))
                else:
                    apply(("fail", row["part"], row["fault"], row["duration"] or 0))
                row.update(state="active", due=self.station.second)

    def cancel(self, apply) -> None:
        """Release only faults owned by the experiment on this observation edge."""
        for row in self.rows:
            if row["state"] == "active":
                apply(("resume_inflow",) if row["part"] == "inflow" else ("restore", row["part"]))
            if row["state"] != "done":
                row.update(state="cancelled", ended=self.station.second)
        self.state = "cancelled"
        self.end = self.station.second
