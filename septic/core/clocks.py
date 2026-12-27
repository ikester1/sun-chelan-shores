"""Operational clock interface; blocking I/O and process supervision use real time."""

import time


class SystemClock:
    # Read ordinary UTC wall time without cached baselines.
    def time(self):
        return time.time()

    # Read elapsed time independently of wall-clock adjustments.
    def monotonic(self):
        return time.monotonic()

    # Hardware acquires and evaluates exactly one observation per poll.
    def samples(self, record, interval):
        yield self.time(), self.monotonic(), record

    # Hardware retains its normal interruptible polling cadence.
    def wait(self, stop, interval):
        stop.wait(interval)


# Choose once per engine; common rules never test whether time is simulated.
def clock_for(config):
    from core.target_selection import target_for
    from core.target_protocol import hook, check_provider

    factory = hook(target_for(config), "create_clock")
    return check_provider(
        factory(config) if factory else SystemClock(), ("time", "monotonic"), "Operational clock"
    )
