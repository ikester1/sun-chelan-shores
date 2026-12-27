"""Private paired simulator with normal input files and a controlled clock."""

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from core.configuration import load
from tests.private_station import private_root, standalone
from targets.simulator.interactive_pair import Pair, initialize_sources
from targets.simulator.simulation_clock import read_control
from targets.simulator.simulate import scenario_record


class SimulatorPair(unittest.TestCase):
    # Build a completely private pair with the normal physical input files and engines.
    def setUp(self):
        self.root = private_root(self)
        environment = patch.dict(
            os.environ,
            {
                "SEPTIC_SIMULATION_PUMP_SEED": "42",
                "SEPTIC_SIMULATION_CONTROL": str(self.root / "clock.json"),
            },
        )
        environment.start()
        self.addCleanup(environment.stop)
        self.configure_pair(self.root)
        self.start_pair()
        for _ in range(4):
            self.step(1)

    # Give each run independent inputs, subscriptions and counters.
    def configure_pair(self, base: Path) -> None:
        self.paths = []
        for i, name in enumerate(("config.json", "mountainside-config.json")):
            c = load("targets/simulator/" + name)
            sub = base / str(i)
            sub.mkdir(parents=True)
            c.update(
                volatile_directory=str(sub / "ram"),
                subscriptions_file=str(sub / "phones"),
                counter_snapshot_directory=str(sub / "counters"),
                recipients=[],
            )
            c["partner"]["number"] = c["simulator_peer_number"]
            c["partner"]["service"] = "enabled"
            c["reader"]["input_file"] = str(sub / "inputs.json")
            path = sub / "config.json"
            path.write_text(json.dumps(c))
            self.paths.append(str(path))
        initialize_sources(self.paths)

    # Start from the selected files without advancing the clock.
    def start_pair(self) -> None:
        self.pair = Pair(self.paths)
        self.addCleanup(self.pair.close)
        self.c = self.pair.stations[0].c

    # Evaluate selected instants through the shared control and queue processing.
    def step(self, seconds):
        self.pair.clock.mono += seconds
        self.pair.clock.wall += seconds
        self.pair.drain(read_control(self.c))


class PrivateClock(unittest.TestCase):
    # Allocate only private RAM; never inherit the running paired simulator clock.
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir="/dev/shm")
        self.addCleanup(self.temp.cleanup)
        environment = patch.dict(
            os.environ, {"SEPTIC_SIMULATION_CONTROL": self.temp.name + "/clock.json"}
        )
        environment.start()
        self.addCleanup(environment.stop)
        monotonic = patch("time.monotonic", return_value=1000)
        self.real = monotonic.start()
        self.addCleanup(monotonic.stop)
        wall = patch("time.time", return_value=1793552400)
        self.wall = wall.start()
        self.addCleanup(wall.stop)
        self.config = standalone(Path(self.temp.name))
        self.config["volatile_directory"] = self.temp.name
        self.config["reader"]["input_file"] = self.temp.name + "/inputs.json"
        Path(self.config["reader"]["input_file"]).write_text(json.dumps(scenario_record("normal")))
