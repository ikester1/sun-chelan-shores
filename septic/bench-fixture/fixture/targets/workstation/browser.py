"""Translate station snapshots and validated browser controls on the simulation thread."""

from collections import deque
from datetime import datetime, timedelta
from secrets import token_hex
from zoneinfo import ZoneInfo

from fixture.core.view import StationView
from tools.fixture_inputs import START, ZONE
from fixture.targets.workstation.provenance import generating_inputs, source_id

SPEEDS = (1, 600)


def wall_time(second: int, value: int, origin: int = START, zone: ZoneInfo = ZONE) -> int:
    """Resolve the next real local occurrence including DST folds."""
    local = datetime.fromtimestamp(origin + second, zone)
    h, rem = divmod(value, 3600)
    today = local.replace(hour=h, minute=rem // 60, second=rem % 60)
    for day in (today, today + timedelta(days=1), today + timedelta(days=2)):
        for fold in (0, 1):
            epoch = int(day.replace(fold=fold).timestamp())
            if epoch > origin + second and datetime.fromtimestamp(epoch, zone) == day:
                return epoch - origin
    raise ValueError("Choose a later time.")


class Browser(StationView):
    """Keep a bounded transition history and reject edits based on obsolete operator state."""

    def __init__(self, run, seed: int | None = None) -> None:
        """Bind the planner to the same local calendar as the four-household schedule."""
        seed = run.seed if seed is None else seed
        if run.source is not None and seed != run.seed:
            raise ValueError("The history seed must match the running household generator.")
        super().__init__(run, token_hex(8))
        self.plan.at = lambda second, value: wall_time(second, value, run.origin, run.zone)
        self.calendar = 0
        self.input_format = (
            "lakeside-inputs-v2"
            if "cb4" in self.tank.fault_options
            else self.tank.name + "-inputs-v1"
        )
        self.history = deque(maxlen=8192)
        self.das_changes = deque(maxlen=512)
        self.das_count = 0
        inputs = generating_inputs(run, seed)
        self.metadata = dict(
            station=self.tank.name,
            format=self.tank.name + "-history-v1",
            run=self.generation,
            fixture_sha256=source_id(inputs),
            generating_inputs=inputs,
            inputs=self.input_format,
            household_seed=seed,
            origin=datetime.fromtimestamp(START, ZONE).isoformat(),
            zone=ZONE.key,
            units=dict(level="in", second="elapsed seconds", word="commanded DAS bits IN0–IN11"),
            target="Workstation",
        )
        self.observe()

    def _time(self):
        """Derive the displayed clock without consulting monitor observations."""
        return self.run.local_time().strftime("%b %d, %Y %I:%M:%S %p %Z")

    def _inputs(self, data):
        """Adopt the simulator calendar once and return that exact first DAS sample."""
        if data is not None:
            if set(data) != {"run", "calendar", "wall", "zone"}:
                return 400, {"error": "Only clock synchronization is allowed."}
            if (
                data.get("run") != self.generation
                or type(data.get("calendar")) is not int
                or data["calendar"] != self.calendar
            ):
                return 409, {"error": "The fixture clock or run changed."}
            before, old_zone = self.run.local_time(), self.run.zone.key
            try:
                zone = ZoneInfo(data["zone"])
                self.run.align(data["wall"], zone)
            except (OSError, KeyError, TypeError, ValueError, OverflowError):
                return 400, {"error": "Check the simulator date and time zone."}
            self.calendar += 1
            self.revision += 1
            self._event(
                "Clock",
                f"Simulator time adopted · {before.isoformat()} ({old_zone}) → {self.run.local_time().isoformat()} ({zone.key})",
            )
        # Even sequence numbers must be independent of operator actions and hidden faults.
        return 200, dict(
            metadata={"format": self.input_format, "run": self.generation},
            total=self.das_count,
            state=dict(
                run=self.generation,
                calendar=self.calendar,
                zone=self.run.zone.key,
                wall=self.run.origin + self.tank.second,
                second=self.tank.second,
                word=self.tank.panel.word,
                speed=self.previous["speed"],
            ),
            events=[edge.copy() for edge in self.das_changes],
        )

    def _event(self, kind, text):
        """Keep each observed transition in elapsed order even over a calendar correction."""
        if kind == "DAS":
            self.das_count += 1
            self.das_changes.append(
                dict(id=self.das_count, second=self.tank.second, word=self.tank.panel.word)
            )
        self.count += 1
        self.history.append(
            dict(
                id=self.count,
                second=self.tank.second,
                time=self._time(),
                kind=kind,
                text=text,
                word=self.tank.panel.word,
                level=round(self.tank.volume / self.tank.per_inch, 2),
                faults=dict(self.tank.faults),
                expiry=dict(self.tank.expiry),
            )
        )

    def _plan_event(self, now):
        """Include the editable rows with each workstation plan change."""
        self._event(
            "Experiment",
            now["plan"].title()
            + " · "
            + ", ".join(f"{r['part']} {r['state']}" for r in now["rows"]),
        )
        self.history[-1]["rows"] = now["rows"]

    def snapshot(self) -> dict:
        """Publish only this station’s inputs, clock and controls."""
        local = self.run.local_time()
        return dict(
            self.state(),
            date=f"{local:%a, %b} {local.day}, {local.year}",
            clock=local.strftime("%I:%M:%S %p %Z").lstrip("0"),
            wall=self.run.origin + self.tank.second,
            zone=self.run.zone.key,
            calendar=self.calendar,
            speed=self.previous["speed"],
            run_speed=self.run.speed,
            speeds=SPEEDS,
        )

    def request(self, path: str, data: dict | None) -> tuple:
        """Validate once on the owner loop. Failed requests never clear or replace a plan."""
        if path == "/api/inputs":
            return self._inputs(data)
        if path == "/api/history":
            return 200, dict(
                metadata=dict(
                    self.metadata, current_origin=self.run.origin, current_zone=self.run.zone.key
                ),
                events=list(self.history),
                total=self.count,
                state=self.snapshot(),
            )
        if data is not None:
            if data.get("revision") != self.snapshot()["revision"]:
                return 409, {"error": "The fixture changed. Review the live state and try again."}
            try:
                self._control(data)
            except (KeyError, TypeError, OverflowError):
                return 400, {"error": "Check the equipment and time settings."}
            except ValueError as exc:
                return 400, {"error": str(exc)}
            self.observe()
        return 200, self.snapshot()

    def _clock(self, op, speed):
        """Changing the slider while paused selects the next pace without starting the clock."""
        if type(speed) not in (int, float) or not (
            SPEEDS[0] <= speed <= SPEEDS[1] or (op == "speed" and speed == 0)
        ):
            raise ValueError("Choose an available clock speed.")
        if op == "rate" and self.run.deadline is None:
            self.run.speed = speed
        else:
            self.run.set_speed(speed)

    def _control(self, data):
        """Only desktop sessions can pause or accelerate their clock."""
        if data["op"] in ("speed", "rate"):
            self._clock(data["op"], data["speed"])
            return
        super()._control(data)
        if data["op"] == "begin" and self.run.deadline is None:
            self.run.set_speed(self.run.speed)


class Workspace:
    """Serve two distinct planners and histories on one console-owned time base."""

    def __init__(self, lake, sand) -> None:
        """Join fresh runs before either clock can advance."""
        lake.companion = sand
        sand.owner = lake
        self.lake = Browser(lake, lake.seed)
        self.sand = Browser(sand, sand.seed)

    def observe(self) -> None:
        """Capture both settled words before the next poll or browser request."""
        self.lake.observe()
        self.sand.observe()

    def request(self, path: str, data: dict | None) -> tuple:
        """Route an edit to exactly one run and publish any shared clock change."""
        if path == "/api/inputs":
            return self._inputs(data)
        sand = path.startswith("/sandfilter/")
        view = self.sand if sand else self.lake
        result = view.request(path.removeprefix("/sandfilter"), data)
        if data is not None:
            (self.lake if sand else self.sand).observe()
        return result

    def _inputs(self, data):
        """One admission token guards calendar adoption for both stations."""
        status, lake = self.lake.request("/api/inputs", data)
        if status != 200:
            return status, lake
        if data is not None:
            data = dict(data, run=self.sand.generation, calendar=self.sand.calendar)
        status, sand = self.sand.request("/api/inputs", data)
        if status != 200:
            return status, sand
        lake["sand"] = sand
        return 200, lake
