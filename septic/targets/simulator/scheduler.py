"""Seeded ordering of independent work at one simulated instant."""

from dataclasses import dataclass
import os
import random
import secrets
import sys


@dataclass(frozen=True)
class Schedule:
    # Direct unit fixtures use a repeatable schedule. Hosts and endurance runs log theirs.
    seed: int = 42

    # Select the seed once, before startup, so even a failed run can be reproduced.
    @classmethod
    def for_run(cls):
        override = os.environ.get("SEPTIC_SCHEDULE_SEED")
        seed = int(override) if override is not None else secrets.randbits(64)
        print(f"SEPTIC_SCHEDULE_SEED={seed}", file=sys.stderr, flush=True)
        return cls(seed)

    # Key each round by virtual time so pause, idle compression and host speed consume no draws.
    def order(self, second, jobs, turn=0):
        ready = list(jobs)
        if len(ready) > 1:
            random.Random(f"{self.seed}/{second}/{turn}").shuffle(ready)
        return ready
