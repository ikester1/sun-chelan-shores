"""Sample the external normally open SETUP contact even without a network."""

import time


class SetupButton:
    """Require release after power-up, a blocked press or an accepted request."""

    def __init__(self, machine: object) -> None:
        """GP21 is unused on K.9. A closed switch connects it to DGND."""
        self.pin = machine.Pin(21, machine.Pin.IN, machine.Pin.PULL_UP)
        self.armed = False
        self.start = None

    def requested(self, app: object = None) -> bool:
        """Only uninterrupted standby counts. The blank-board wait has no station."""
        if self.pin.value():
            self.armed = True
            self.start = None
        elif app is not None and (
            app.plan.state == "running" or app.tank.mode != "standby" or app.run.pending is not None
        ):
            self.armed = False
        elif self.armed:
            now = time.ticks_ms()
            if self.start is None:
                self.start = now
            elif time.ticks_diff(now, self.start) >= 15000:
                self.armed = False
                return True
        return False
