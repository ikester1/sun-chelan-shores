"""Cross-target checks with no connected board, device, production files or live transport."""

import ast
from contextlib import redirect_stdout
from io import BytesIO, StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from fixture.core.session import intervals, validate
from fixture.targets.pico.adapter import Outputs, Pico
from fixture.targets.workstation.adapter import Run
from tests.bench_monitor import Receiver, decode_word
from tools import build_pico, sandfilter_inputs
from tools.fixture_inputs import START, profile


class Clock:
    """A short tick ring forces multiple wraps during the 381-second example."""

    def __init__(self):
        """Start just before a wrap."""
        self.now = 65500

    def ticks_ms(self):
        """Return the simulated device clock."""
        return self.now

    def ticks_diff(self, left, right):
        """Return the signed distance within half the test ring."""
        return (left - right + 32768) % 65536 - 32768

    def ticks_add(self, tick, duration):
        """Advance a deadline in the test ring."""
        return (tick + duration) % 65536

    def wait(self, ms):
        """Simulate a delay independently of the model."""
        self.now = (self.now + ms) % 65536


class Pin:
    """Retain the state driven on each simulated physical channel."""

    OUT = 1

    def __init__(self, number, mode, *, value):
        """Record the initial command without assuming the board is connected."""
        self.number = number
        self.mode = mode
        self.state = value

    def value(self, value):
        """Apply one command to this channel alone."""
        self.state = value


class TargetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """Build the same reviewed package as the development command."""
        cls.source = profile()
        example = Path(__file__).parent / "examples/pump1.json"
        cls.plan = json.loads(example.read_text())
        cls.files = build_pico.prepare(cls.source, cls.plan)

    def setUp(self):
        """Create an isolated clock, Pico target and test-only monitor."""
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.config = json.loads(self.files["lakeside.json"])
        self.clock = Clock()
        self.trace = []
        self.device = Pico(
            self.config,
            BytesIO(self.files["households.bin"]),
            self.clock,
            Outputs(Pin),
            self.trace.append,
        )
        self.run = Run(
            self.source.parameters(),
            self.source.intervals(1),
            events=self.plan["events"],
        )
        self.rx = Receiver(self.root, START)
        self.rx.attach(self.run.session)

    def pins(self):
        """Read the fake pins by physical number, independently of the latched word."""
        return sum(pin.state << pin.number for pin in self.device.outputs.pins)

    def test_all_words(self):
        """Check every possible nine-input pattern through both adapters, including L01–L13."""
        outputs = self.device.outputs
        self.assertEqual([(p.number, p.mode) for p in outputs.pins], [(i, 1) for i in range(12)])
        names = (
            "high_water",
            "s2_request",
            "lead_request",
            "s1_request",
            "pump1_running",
            "pump2_running",
            "control_power_ok",
            "panel_alarm",
            "auto_supply",
        )
        for word in range(512):
            outputs.write(word)
            self.assertEqual(self.pins(), word)
            actual = decode_word(self.rx.reader, word)["inputs"]
            self.assertEqual(actual, {name: bool(word & (1 << i)) for i, name in enumerate(names)})
        for invalid in (-1, 512, 4096):
            with self.assertRaises(ValueError):
                outputs.write(invalid)
            self.assertEqual(self.pins(), 511)
        self.device.close()
        self.assertEqual(self.pins(), 0)

    def exercise(self):
        """Run an entire experiment with wraparound and compare each settled sample."""
        with redirect_stdout(StringIO()) as output:
            for second in range(1, 397):
                self.clock.wait(999)
                self.device.service()
                self.assertEqual(self.device.session.station.second, second - 1)
                self.clock.wait(1)
                self.device.service()
                self.run.advance(1, background=True)
                station = self.device.session.station
                self.assertEqual(
                    (station.second, station.volume, self.pins(), station.faults),
                    (
                        second,
                        self.run.station.volume,
                        self.run.station.panel.word,
                        self.run.station.faults,
                    ),
                )
                self.assertEqual(
                    "pump_response_mismatch" in self.rx.engine.s["alarms"], second >= 366
                )
                if 366 <= second < 396:
                    self.assertFalse(self.rx.texts)
                if second == 396:
                    self.assertIn("LIMIT WATER USE", self.rx.texts[0])
        self.assertNotIn("LIMIT WATER USE", output.getvalue())
        self.assertIn("DAS=0x14C", output.getvalue())
        self.assertEqual(self.device.missed, 0)
        self.device.close()

    def replay(self, rows):
        """Read the capture through the same file interface used for reverse replay."""
        path = self.root / "record.jsonl"
        path.write_text("".join(json.dumps(row) + "\n" for row in rows))
        with redirect_stdout(StringIO()) as output:
            build_pico.replay(self.source, path)
        return output.getvalue()

    def test_round_trip(self):
        """Reconstruct a MicroPython-style trace and reject missing, stale or changed evidence."""
        self.exercise()
        self.assertEqual(
            [row[1:] for row in self.trace if row[0] == "word"],
            [[0, 0x140], [315, 0x15C], [361, 0x14C], [376, 0x15C]],
        )
        replay = self.replay(self.trace)
        self.assertIn("All commanded word transitions match", replay)
        self.assertNotIn("LIMIT WATER USE", replay)
        with self.assertRaisesRegex(ValueError, "complete"):
            self.replay(self.trace[:-1])
        with self.assertRaisesRegex(ValueError, "gap"):
            self.replay(self.trace[:1] + self.trace[2:])
        with self.assertRaisesRegex(ValueError, "revision"):
            self.replay([["start", "different", 1]] + self.trace[1:])
        with self.assertRaisesRegex(ValueError, "transitions"):
            self.replay(self.trace[:-2] + [["word", 376, 0x16C], self.trace[-1]])

    def test_late_service(self):
        """Missed physical edges leave a gap, even if both models end up in the same state."""
        self.clock.wait(3300)
        self.device.service()
        self.assertEqual(self.device.missed, 2)
        self.assertEqual(self.device.session.station.second, 3)
        self.device.close()
        with self.assertRaisesRegex(ValueError, "gap"):
            self.replay(self.trace)

    def test_schedule(self):
        """Compare all sixteen weeks to desktop household inputs, including the final interval."""
        packed = intervals(BytesIO(self.files["households.bin"]))
        live = self.source.intervals(1)
        remaining = build_pico.PERIOD
        while remaining:
            duration, rate = next(live)
            seconds = min(duration, remaining)
            self.assertEqual(next(packed), (seconds, rate))
            remaining -= seconds
        self.assertEqual(next(packed), next(self.source.intervals(1)))

    def test_invalid_events(self):
        """Reject out-of-order, contradictory and impossible controls before emitting standby."""
        for events in (
            [[0, "fail", "power", "off", 0]],
            [[2, "mode", "normal"], [1, "mode", "exercise"]],
            [[1, "fail", "ro", "wet", 10], [3, "fail", "ro", "dry", 0]],
            [[0, "mode", "invalid"]],
        ):
            with self.assertRaises(ValueError):
                validate(self.config["params"], events)
        validate(
            self.config["params"], [[1, "fail", "ro", "wet", 10], [11, "fail", "ro", "dry", 0]]
        )

    def test_package(self):
        """Inspect archive contents and imports, including byte identity of both core sources."""
        path = self.root / "test.zip"
        sand = build_pico.prepare(sandfilter_inputs.profile(), {"seed": 2, "events": []})
        build_pico.save(build_pico.combine(self.files, sand), path)
        with ZipFile(path) as package:
            self.assertEqual(package.read("sand-households.bin"), sand["households.bin"])
            self.assertEqual(package.read("households.bin"), self.files["households.bin"])
            self.assertEqual(
                set(package.namelist()),
                set(build_pico.SOURCES)
                | {
                    "lakeside.json",
                    "households.bin",
                    "sandfilter.json",
                    "sand-households.bin",
                    "fixture/core/sandfilter.py",
                },
            )
            for name in build_pico.SOURCES:
                source = package.read(name)
                self.assertEqual(source, (build_pico.ROOT / name).read_bytes())
                for node in ast.walk(ast.parse(source)):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            self.assertIn(alias.name, ("time", "struct", "json"))
                    if isinstance(node, ast.ImportFrom):
                        self.assertIn(
                            node.module,
                            (
                                "fixture.core.lakeside",
                                "fixture.core.session",
                                "fixture.core.sandfilter",
                                "fixture.core.planner",
                            ),
                        )
            self.assertNotIn("mapping", self.config["params"])
            self.assertEqual(self.config["params"]["rates"], [0, 26856, 52186])
