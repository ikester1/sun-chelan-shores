"""Live panel changes against L10 and S09, including experiment ownership."""

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fixture.core.session import Session
from fixture.targets.workstation.adapter import Run
from fixture.targets.workstation.browser import Browser
from tests.bench_monitor import Receiver
from tests.test_planner import row
from tools.fixture_inputs import START, profile
from tools.sandfilter_inputs import profile as sand_profile


class SelectorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """Exercise the same controls against the two distinct electrical paths."""
        cls.lake, cls.sand = profile(), sand_profile()

    def test_live_dose(self):
        """Reroute an active S1 directly, without an intermediate command or timer reset."""
        for source, a, b, neither, both in (
            (self.lake, 0x15C, 0x16C, 0x14C, 0x17C),
            (self.sand, 0x35E, 0x39E, 0x31E, 0x3DE),
        ):
            words = []
            run = Session(
                source.parameters(),
                source.intervals(1),
                lambda _, word, output=words: output.append(word),
                station_type=source.station_type,
            )
            tank = run.station
            tank.volume = tank.rise["lead"]
            run.step()
            self.assertEqual(words[-1], a)
            for part, position, expected in (
                ("alternator", "b", b),
                ("alternator", "a", a),
                ("alternator", "b", b),
                ("switch2", "off", neither),
                ("switch2", "man", b),
                ("switch1", "man", both),
                ("switch1", "off", b),
                ("alternator", "a", b),
                ("switch2", "off", neither),
                ("switch1", "auto", a),
                ("switch2", "auto", a),
                ("alternator", "alternate", a),
            ):
                run.step(("select", part, position))
                self.assertEqual(words[-1], expected, (tank.name, part, position))
                self.assertEqual(len(words), tank.second + 1)
                self.assertEqual(tank.panel.origin, 1)
            self.assertFalse(tank.manual or tank.faults)

    def test_power_and_low_water(self):
        """Handles stay where set. Only Lakeside blocks MAN at low water."""
        for source, low, normal in ((self.lake, 0x0C0, 0x160), (self.sand, 0x084, 0x186)):
            run = Run.from_profile(source).session
            run.step(("fail", "power", "off", 0))
            run.step(("fail", "ro", "dry", 0))
            for part, setting in (("switch2", "off"), ("switch2", "man"), ("alternator", "b")):
                run.step(("select", part, setting))
                self.assertEqual(run.station.panel.word, 0)
            run.step(("restore", "power"))
            self.assertEqual(run.station.panel.word, low)
            run.step(("restore", "all"))
            self.assertEqual(run.station.panel.word, normal)
            self.assertEqual(run.station.panel.selected, 1)

    def test_override_and_later_step(self):
        """A later hold still starts, even when the operator has already picked its setting."""
        for part, first, other, default in (
            ("switch1", "off", "man", "auto"),
            ("switch2", "man", "off", "auto"),
            ("alternator", "a", "b", "alternate"),
        ):
            run = Run.from_profile(self.lake).session
            tank = run.station
            run.step(("select", part, other))
            run.begin([row(part, first, duration=3), row(part, other, "after", 6, 2)])
            run.step()
            self.assertEqual(tank.position(part), first)
            run.step(("select", part, other))
            self.assertEqual(run.planner.rows[0]["ended"], 3)
            self.assertNotIn(part, tank.expiry)
            run.step(("select", part, default))
            run.step(("select", part, other))
            run.step()
            self.assertEqual(tank.position(part), other)
            self.assertEqual(run.planner.rows[1]["state"], "pending")
            run.step()
            self.assertEqual(tank.expiry, {part: 9})
            run.step()
            run.step()
            self.assertEqual(tank.position(part), default)
            self.assertEqual(run.planner.state, "completed")

    def test_cancel_and_replay(self):
        """End an open relay lock and a timed switch hold without losing the new settings."""
        controls, words = [], []
        source = self.sand
        run = Session(
            source.parameters(),
            source.intervals(2),
            lambda _, word: words.append(word),
            record=controls.append,
            station_type=source.station_type,
        )
        run.begin(
            [
                row("alternator", "a", duration=None),
                row("switch1", "off", duration=5),
                row("power", "off", "after", 10),
            ]
        )
        run.step()
        run.step(("select", "alternator", "b"))
        run.step(("select", "switch1", "man"))
        run.step(("cancel",))
        for _ in range(8):
            run.step()
        self.assertEqual([r["state"] for r in run.planner.rows], ["done", "done", "cancelled"])
        self.assertEqual(run.station.manual, {"alternator": "b", "switch1": "man"})
        self.assertEqual(words[3:], [0x146] * 10)
        replayed = []
        replay = Session(
            source.parameters(),
            source.intervals(2),
            lambda _, word: replayed.append(word),
            events=controls,
            station_type=source.station_type,
        )
        for _ in range(12):
            replay.step()
        self.assertEqual(replayed, words)

    def test_move_at_scheduled_start(self):
        """The due step wins the same poll, so a fleeting MAN command cannot trigger a call."""
        run = Run.from_profile(self.lake).session
        run.begin([row("switch1", "off", duration=1), row(when="call")])
        run.step(("select", "switch1", "man"))
        self.assertEqual(run.station.position("switch1"), "off")
        self.assertEqual(run.station.panel.word, 0x140)
        self.assertEqual(run.planner.rows[1]["state"], "pending")
        run.step()
        self.assertEqual(run.station.position("switch1"), "auto")

    def test_standalone_override(self):
        """Replace a timed panel setting directly and leave unrelated deadlines intact."""
        run = Run.from_profile(self.lake).session
        run.step(("fail", "alternator", "a", 3))
        run.step(("fail", "cs2", "closed", 5))
        run.step(("select", "alternator", "b"))
        run.step()
        self.assertEqual(run.station.expiry, {"cs2": 7})
        self.assertEqual(run.station.panel.word, 0x160)
        self.assertEqual(run.station.position("alternator"), "b")

    def test_independent_faults(self):
        """Turning the selector does not repair failed alternation or free another pump."""
        run = Run.from_profile(self.lake).session
        run.begin([row("alternator", "stuck"), row("pump1", "no_start", "call")])
        run.step()
        run.step(("select", "alternator", "b"))
        run.step(("select", "alternator", "alternate"))
        run.step(("select", "switch1", "man"))
        self.assertEqual(run.station.faults, {"pump1": "no_start", "alternator": "stuck"})
        self.assertEqual(run.station.panel.word, 0x140)
        self.assertEqual(run.station.expiry, {"alternator": 16, "pump1": 19})
        with self.assertRaises(ValueError):
            run.step(("fail", "pump1", "no_flow", 0))
        with self.assertRaisesRegex(ValueError, "overlap"):
            run.edit(2, row("alternator", "a"))

    def test_history_and_admission(self):
        """Reject stale and invalid moves before advancing, including a move with no DAS edge."""
        run = Run.from_profile(self.lake)
        view = Browser(run)
        command = dict(op="select", revision=view.snapshot()["revision"], part="switch1")
        self.assertEqual(view.request("/api/control", dict(command, position="a"))[0], 400)
        self.assertEqual(
            view.request("/api/control", dict(command, part="power", position="off"))[0], 400
        )
        with redirect_stdout(StringIO()):
            status, state = view.request("/api/control", dict(command, position="off"))
        self.assertEqual((status, state["second"], state["word"]), (200, 1, 0x140))
        self.assertEqual(state["positions"]["switch1"], "off")
        self.assertFalse(state["faults"])
        self.assertEqual(view.request("/api/control", dict(command, position="man"))[0], 409)
        self.assertEqual(view.history[-1]["text"], "Operator set Pump 1 switch to OFF")
        self.assertEqual(run.station.second, 1)

    def test_monitor_observes_current_only(self):
        """A one-poll MAN pulse is filtered. A sustained start registers once on either station."""
        for source, name in ((self.lake, "lakeside"), (self.sand, "sand_filter")):
            with TemporaryDirectory() as folder, redirect_stdout(StringIO()):
                run = Run.from_profile(source)
                receiver = Receiver(Path(folder), START, name)
                receiver.attach(run.session)
                pump = receiver.engine.s["pumps"]["pump1"]
                run.command("select switch1 off")
                run.command("select switch1 man")
                run.command("select switch1 off")
                self.assertEqual(pump["starts"], 0)
                run.command("select switch1 man")
                run.command("select alternator b")
                self.assertEqual(pump["starts"], 1)
                self.assertIn("switch1 MAN", run.status())
                self.assertIn("alternator B", run.status())
