"""Run a packaged station on Unix MicroPython with a synthetic clock and twelve test pins."""

import json
import time

from fixture.targets.pico.adapter import Outputs
from fixture.targets.pico.appliance import Appliance


class Clock:
    """Issue each elapsed second in order, including tick wrap."""

    now = 0
    ticks_add = staticmethod(time.ticks_add)
    ticks_diff = staticmethod(time.ticks_diff)

    def ticks_ms(self):
        """Read the current simulated deadline."""
        return self.now


class Pin:
    """Record the levels written to individual pins independently of the fixture log."""

    OUT = 1
    word = 0

    def __init__(self, number, mode, *, value):
        """Require the outputs to start low."""
        if mode != self.OUT or value != 0:
            raise ValueError("Invalid pin startup")
        self.mask = 1 << number

    def value(self, value):
        """Change just this pin."""
        if value:
            Pin.word |= self.mask
        else:
            Pin.word &= ~self.mask


def exercise(app, start, zone, seconds, request):
    """Sample the outputs every second and stream an ordinary history download."""
    clock = Clock()
    app.run.clock = clock
    app.run.deadline = 1000
    app.synchronize(start, zone)
    request["revision"] = app.snapshot()["revision"]
    status, state = app.control(request)
    if status != 200:
        raise ValueError(state)
    del request, state
    with open("observed.txt", "w") as observations:
        previous = Pin.word
        observations.write("0 %d\n" % previous)
        for second in range(1, seconds + 1):
            clock.now = time.ticks_add(clock.now, 1000)
            if not app.service():
                raise ValueError("Missed second %d" % second)
            if second % 3600 == 0:
                app.synchronize(start + second, zone)
            if Pin.word != previous:
                previous = Pin.word
                observations.write("%d %d\n" % (second, previous))
    with open("download.json", "wb") as out:
        for part in app.export():
            out.write(part)


def main():
    """Use only the temporary package and private files supplied by check_history."""
    with open("case.json") as src:
        name, start, zone, seconds, request = json.load(src)
    app = Appliance(False, "test reset", name, Outputs(Pin, sand=name == "sandfilter"))
    try:
        exercise(app, start, zone, seconds, request)
    finally:
        app.close()
    if Pin.word:
        raise ValueError("Pin still high after shutdown")


if __name__ == "__main__":
    main()
