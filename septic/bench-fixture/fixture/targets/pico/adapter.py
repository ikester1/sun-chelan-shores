"""Explicitly started MicroPython target. Importing this module never opens a pin."""

import json
import time

from fixture.core.lakeside import Station
from fixture.core.session import Session, intervals


def data_file(name: str, filename: str) -> str:
    """Pair a station with its own household schedule and matching day index."""
    return ("sand-" if name == "sandfilter" else "") + filename


def station_type(name):
    """Load the additional contact paths and filter cells only on Sand Filter."""
    if name == "lakeside":
        return Station
    if name == "sandfilter":
        from fixture.core.sandfilter import SandStation

        return SandStation
    raise ValueError("Unknown fixture role")


class Outputs:
    """The K.9 command latch defaults to disconnected operation."""

    def __init__(self, pin_type=None, *, sand=False):
        """Initialize only GP0 through GP11 low when a pin provider is explicitly supplied."""
        self.limit = 2048 if sand else 512
        self.word = 0
        self.pins = ()
        if pin_type is not None:
            self.pins = tuple(pin_type(n, pin_type.OUT, value=0) for n in range(12))

    @property
    def mode(self):
        """Describe the command destination, never the electrical result."""
        return "K.9" if self.pins else "disconnected"

    def write(self, word):
        """Keep unused outputs low. Only Sand Filter uses IN9 and IN10."""
        if type(word) is not int or not 0 <= word < self.limit:
            raise ValueError("Invalid station command word")
        changed = self.word ^ word
        for n, pin in enumerate(self.pins):
            if changed & (1 << n):
                pin.value((word >> n) & 1)
        self.word = word

    def clear(self):
        """Attempt every channel even if one pin cannot be cleared."""
        error = None
        for pin in self.pins:
            try:
                pin.value(0)
            except Exception as exc:
                error = exc
        if error is not None:
            raise error
        self.word = 0


class Pico:
    """One owner of elapsed ticks and output delivery. No network or monitor imports."""

    def __init__(self, config, stream, clock=time, outputs=None, trace=None):
        """Accept a reviewed station configuration, with optional event capture for host replay."""
        self.clock = clock
        model = station_type(config["station"])
        self.outputs = Outputs(sand=model.name == "sandfilter") if outputs is None else outputs
        self.trace = trace
        self.records = 0
        self.trace_failed = False
        self.missed = 0
        self.worst_ms = 0
        self.pending = None
        self.speed = 1
        self.stream = stream
        self._log(["start", config["identity"], config["seed"]])
        self.session = Session(
            config["params"],
            intervals(stream),
            self._emit,
            config["events"],
            self._record if trace is not None else None,
            model,
        )
        if "plan" in config:
            self.session.begin(config["plan"], config["flow"])
        self.deadline = clock.ticks_add(clock.ticks_ms(), 1000)

    def _log(self, row):
        """An interrupted capture must not stop the station or look like a complete run."""
        if self.trace is not None:
            try:
                self.trace(row)
                self.records += 1
            except OSError:
                self.trace = None
                self.trace_failed = True

    def _record(self, event):
        """Capture the control that actually took effect, including its elapsed second."""
        self._log(["control", event])

    def _emit(self, second, word):
        """Keep a record of commanded changes separate from any physical measurement."""
        if word != self.outputs.word:
            self.outputs.write(word)
            self._log(["word", second, word])

    @property
    def station(self):
        """Expose the same station to both browser targets."""
        return self.session.station

    def change(self, action):
        """Reserve the next observation for one validated electrical change."""
        if self.pending is not None:
            raise ValueError("A change is waiting for the next simulation reading.")
        self.session.prepare(action)
        self.pending = action

    def service(self):
        """Advance on wrap-safe deadlines. Never send missed historical edges as a burst."""
        late = self.clock.ticks_diff(self.clock.ticks_ms(), self.deadline)
        if late < 0:
            return False
        self.worst_ms = max(self.worst_ms, late)
        due = 1 + late // 1000
        self.deadline = self.clock.ticks_add(self.deadline, due * 1000)
        if due > 1:
            self.missed += due - 1
            self._log(["gap", self.session.station.second + 1, due - 1])
        for index in range(due):
            self.session.step(self.pending, deliver=index == due - 1)
            self.pending = None
        return True

    def run(self):
        """Service the clock until interrupted, then release the fixture."""
        try:
            while True:
                self.service()
                self.clock.sleep_ms(50)
        finally:
            self.close()

    def close(self):
        """End capture after disconnecting outputs and closing the schedule."""
        try:
            self.outputs.clear()
        finally:
            self.stream.close()
        self._log(["end", self.session.station.second, self.records])


def open_fixture(trace=None, name="lakeside", outputs=None):
    """Keep boot-relative development scenarios out of the physical command path."""
    with open(name + ".json") as source:
        config = json.load(source)
    if config["station"] != name:
        raise ValueError("Station configuration does not match the selected role")
    if outputs is not None and (config["events"] or "plan" in config):
        raise ValueError("An appliance must boot without an experiment")
    stream = open(data_file(name, "households.bin"), "rb")
    try:
        if stream.seek(0, 2) != config["schedule_bytes"]:
            raise ValueError("Unexpected four-home schedule length")
        stream.seek(0)
        return Pico(config, stream, outputs=outputs, trace=trace)
    except BaseException:
        stream.close()
        raise
