"""A scheduling seed controls only the order of coexisting simulated work."""

from contextlib import redirect_stderr
from io import StringIO
import os
import random
import unittest
from unittest.mock import patch

from targets.simulator.scheduler import Schedule


class SimulatorScheduleTests(unittest.TestCase):
    # Extra idle passes and skipped time must not shift any later scheduling decision.
    def test_replay_uses_virtual_time_and_round(self):
        jobs = ["receive", "send", "poll", "progress"]
        first = Schedule(144)
        state = random.getstate()
        trace = [first.order(second, jobs, turn) for second in range(12) for turn in range(3)]
        self.assertEqual(random.getstate(), state)
        self.assertEqual(jobs, ["receive", "send", "poll", "progress"])
        self.assertGreater(len({tuple(row) for row in trace}), 4)
        self.assertNotEqual(trace[::3], trace[1::3])
        replay = Schedule(144)
        for _ in range(20):
            replay.order(0, jobs)
        self.assertEqual([replay.order(second, jobs) for second in range(0, 12, 2)], trace[::6])
        self.assertNotEqual([Schedule(145).order(t, jobs) for t in range(12)], trace[::3])

    # Record the seed before any observations and honor it without drawing a replacement.
    def test_seed_is_logged_and_reusable(self):
        output = StringIO()
        with (
            patch.dict(os.environ, {}, clear=True),
            redirect_stderr(output),
            patch("targets.simulator.scheduler.secrets.randbits", return_value=87654) as draw,
        ):
            fresh = Schedule.for_run()
            self.assertEqual(output.getvalue().strip(), "SEPTIC_SCHEDULE_SEED=87654")
            os.environ["SEPTIC_SCHEDULE_SEED"] = str(fresh.seed)
            self.assertEqual(Schedule.for_run(), fresh)
            draw.assert_called_once_with(64)
