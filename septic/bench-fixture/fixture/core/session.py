"""The same single-owner station loop on the workstation and Pico."""

import struct

from fixture.core.lakeside import FLOWS, Station, check_position
from fixture.core.planner import MAX_SPAN, Planner


def intervals(stream):
    """Stream one (duration, rate) pair at a time and repeat only at the end of the file."""
    while True:
        row = stream.read(4)
        if not row:
            stream.seek(0)
            row = stream.read(4)
        if len(row) != 4:
            raise ValueError("Incomplete four-home schedule")
        yield struct.unpack("<HH", row)


def check(station, action):
    """Reject invalid controls before a clock or output change."""
    if len(action) == 2 and action[0] == "mode" and action[1] in ("standby",) + FLOWS:
        return
    if len(action) == 2 and action[0] == "pause_inflow":
        if type(action[1]) is not int or not 0 <= action[1] <= MAX_SPAN:
            raise ValueError("Choose an inflow pause of up to thirteen weeks.")
        if station.inflow_until is not None:
            raise ValueError("An inflow pause is already active.")
        return
    if len(action) == 1 and action[0] == "resume_inflow":
        return
    if len(action) == 3 and action[0] == "select":
        check_position(action[1], action[2])
        return
    if len(action) == 4 and action[0] == "fail":
        station.check_fault(action[1], action[2], action[3])
        return
    if (
        len(action) == 2
        and action[0] == "restore"
        and (action[1] in station.fault_options or action[1] == "all")
    ):
        return
    raise ValueError("Invalid station control")


def apply(station, action):
    """Apply one validated request without reporting intermediate output words."""
    if action[0] == "mode":
        station.mode = action[1]
    elif action[0] == "pause_inflow":
        station.inflow_until = station.second + action[1] if action[1] else 0
    elif action[0] == "resume_inflow":
        station.inflow_until = None
    elif action[0] == "select":
        station.select(action[1], action[2])
    elif action[0] == "fail":
        station.fail(action[1], action[2], action[3])
    else:
        station.restore(action[1])


def validate(params, events, station_type=Station):
    """Check a boot-relative control sequence on a disposable station before starting."""
    trial = station_type(params)
    for event in events:
        if not isinstance(event, (list, tuple)) or len(event) < 2:
            raise ValueError("Expected elapsed seconds and a station control")
        second, action = event[0], event[1:]
        if (
            type(second) is not int
            or second < trial.second
            or (second == 0 and action[0] not in ("mode", "pause_inflow", "resume_inflow"))
        ):
            raise ValueError("Keep controls in time order. Only inflow controls may start at zero.")
        trial.second = second
        trial.expire()
        check(trial, action)
        apply(trial, action)


class Session:
    """Consume an inflow interval stream and emit only (elapsed second, raw word)."""

    def __init__(self, params, intervals, emit, events=(), record=None, station_type=Station):
        """Boot in healthy Standby and keep all simulation state in this session."""
        if events:
            validate(params, events, station_type)
        self.station = station_type(params)
        self.planner = Planner(self.station)
        self.base_flow = "normal"
        self.intervals = intervals
        self.boundary = 0
        self.rate = 0
        self.emit = emit
        self.events = events
        self.index = 0
        self.record = record
        self._scheduled()
        self.emit(0, self.station.panel.word)

    def _apply(self, action):
        """Optionally record accepted controls in elapsed time, independent of operator pacing."""
        apply(self.station, action)
        if self.record is not None:
            self.record([self.station.second] + list(action))

    def _scheduled(self):
        """Keep the recorded order of all controls at one boundary."""
        while self.index < len(self.events) and self.events[self.index][0] == self.station.second:
            self._apply(self.events[self.index][1:])
            self.index += 1

    def prepare(self, action):
        """Keep live edits out of a pending replay and reject conflicting holds in place."""
        if self.index < len(self.events):
            raise ValueError("Scheduled controls are still pending")
        if action == ("cancel",) and self.planner.state == "running":
            return
        check(self.station, action)
        if action[0] == "pause_inflow" and any(
            r["part"] == "inflow" and r["state"] == "pending" for r in self.planner.rows
        ):
            raise ValueError("An inflow pause is scheduled. Edit or remove it on Experiment first.")
        if action[0] == "fail" and any(
            r["part"] == action[1] and r["state"] in ("active", "pending")
            for r in self.planner.rows
        ):
            raise ValueError("An experiment has reserved this equipment. Edit its row first.")

    @property
    def flow(self) -> str:
        """Remember the operator's selection even when the manual switch is off."""
        return self.planner.flow if self.planner.state == "running" else self.base_flow

    def select_flow(self, flow: str, *, confirmed: bool = False) -> None:
        """Apply a live selection to the current experiment or the standalone station."""
        if flow not in FLOWS:
            raise ValueError("Choose Normal, Accelerated or Heavy usage.")
        self.prepare(("mode", flow))
        if self.planner.state == "running":
            if flow != self.flow and confirmed is not True:
                raise ValueError("Confirm the inflow change during this experiment.")
            self.planner.flow = flow
        else:
            self.base_flow = flow
        self._sync_flow()

    def _sync_flow(self) -> None:
        """Keep a closed inlet closed and leave scheduled pauses on their own timer."""
        if self.station.mode not in ("standby", self.flow):
            self._apply(("mode", self.flow))

    def begin(self, rows: list, flow: str = "normal") -> None:
        """Enable the accepted rate and settle immediate pauses before the next water interval."""
        self.prepare(("mode", flow))
        self.planner.begin(rows, flow)
        self.inflow(False)
        self._settle()

    def edit(self, index: int, row: dict | None) -> None:
        """Allow an immediate inflow pause before the next water interval."""
        self.planner.edit(index, row)
        self._settle()

    def inflow(self, paused: bool, *, confirmed: bool = False) -> None:
        """Protect manual stops during a run. Scheduled pauses use their own deadlines."""
        if type(paused) is not bool:
            raise ValueError("Choose Inflow ON or OFF.")
        action = ("mode", "standby" if paused else self.flow)
        self.prepare(action)
        if self.station.mode != action[1]:
            if paused and self.planner.state == "running" and confirmed is not True:
                raise ValueError("Confirm stopping inflow during this experiment.")
            self._apply(action)

    def end_pause(self) -> None:
        """End only the active scheduled pause, leaving the manual switch alone."""
        if not self.station.inflow_until:
            raise ValueError("No scheduled inflow pause is active.")
        self.prepare(("resume_inflow",))
        self._apply(("resume_inflow",))
        self._settle()

    def _settle(self):
        """Restore standalone filling on completion, cancellation or last-row removal."""
        self.planner.step(self._apply)
        if self.planner.end == self.station.second:
            self._sync_flow()

    def mode(self, name: str, *, confirmed: bool = False) -> None:
        """Preserve the console shortcut for selecting a rate and enabling inflow."""
        if name != "standby":
            self.select_flow(name, confirmed=confirmed)
        self.inflow(name == "standby", confirmed=confirmed)

    def step(self, action=None, deliver=True):
        """Integrate the prior second and settle all repairs and controls before one delivery."""
        if action is not None:
            self.prepare(action)
        if self.station.second >= self.boundary:
            duration, self.rate = next(self.intervals)
            if duration <= 0 or self.rate < 0:
                raise ValueError("Invalid household interval")
            self.boundary += duration
        self.station.tick(self.rate)
        self._scheduled()
        if action == ("cancel",):
            self.planner.cancel(self._apply)
        elif action is not None:
            self._apply(action)
        self._settle()
        if deliver:
            self.emit(self.station.second, self.station.panel.word)
