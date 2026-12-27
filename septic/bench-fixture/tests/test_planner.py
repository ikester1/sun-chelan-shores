"""Station-side experiment admission, ownership, timing and the browser boundary."""

from contextlib import redirect_stdout
from datetime import datetime
from io import BytesIO, StringIO
import json
from types import SimpleNamespace
import unittest
from zoneinfo import ZoneInfo

from fixture.core.planner import FORMAT, LEGACY_FORMAT
from fixture.core.lakeside import GALLON
from fixture.core.session import Session
from fixture.targets.pico.adapter import Pico
from fixture.targets.workstation.adapter import Run, duration
from fixture.targets.workstation.browser import Browser, wall_time
from tests.test_targets import Clock
from tools import build_pico
from tools.fixture_inputs import START, ZONE, profile


def row(part="pump1", fault="no_start", when="now", value=0, duration=15):
    """Describe a portable browser choice without internal scheduling fields."""
    return dict(part=part, fault=fault, when=when, value=value, duration=duration)


class PlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """Run against the reviewed drawings and four-home inputs."""
        cls.source = profile()

    def setUp(self):
        """Capture every delivered word at the fixture boundary."""
        self.words = []
        self.session = Session(
            self.source.parameters(),
            self.source.intervals(1),
            lambda _, word: self.words.append(word),
        )
        self.tank = self.session.station
        self.plan = self.session.planner

    def advance(self, seconds):
        """Use one ordinary observation per elapsed second."""
        for _ in range(seconds):
            self.session.step()

    def test_next_call(self):
        """The first dose must lack current from its first poll and recover after exactly 15."""
        self.session.begin([row(when="call")], flow="exercise")
        self.assertEqual(self.tank.mode, "exercise")
        self.advance(330)
        self.assertEqual(self.words[314:], [0x140] + [0x14C] * 15 + [0x15C])
        self.assertEqual(self.plan.state, "completed")
        self.assertEqual(self.tank.mode, "normal")
        self.assertEqual(self.plan.rows[0]["ended"], 330)
        self.session.begin([row(when="call")])
        self.advance(2)
        self.assertEqual(self.plan.rows[0]["state"], "pending")
        self.assertEqual(self.words[-1], 0x15C)

    def test_standalone_selection(self):
        """Changing a rate never opens the manual switch or starts an experiment."""
        self.session.select_flow("exercise")
        self.advance(30)
        self.assertEqual((self.tank.added, self.tank.mode, self.plan.state), (0, "standby", "idle"))
        self.session.inflow(False)
        self.advance(315)
        self.assertEqual(self.words[-1], 0x15C)
        self.assertEqual(self.tank.panel.origin, 345)
        self.session.select_flow("heavy")
        self.advance(60)
        self.assertEqual((self.tank.added, self.tank.panel.origin), (325 * GALLON, 345))
        self.session.inflow(True)
        self.advance(10)
        self.assertEqual(self.tank.added, 325 * GALLON)
        self.session.inflow(False)
        self.assertEqual((self.tank.mode, self.tank.second), ("heavy", 415))

    def test_heavy_through_failures(self):
        """With both pumps failed, 35 gal/in at 10 gpm gives exact float and reserve times."""
        self.session.begin([row(duration=None), row("pump2", duration=None)], flow="heavy")
        for second, contact in ((1890, "lead"), (3150, "lag"), (3780, "high")):
            self.advance(second - self.tank.second - 1)
            self.assertFalse(self.tank.contacts[contact])
            self.advance(1)
            self.assertTrue(self.tank.contacts[contact])
        self.assertEqual((self.tank.panel.origin, self.tank.pumped), (1890, 0))
        self.assertTrue(self.tank.panel.high)
        self.advance(780)
        self.assertEqual((self.tank.reserve, self.tank.added), (0, 760 * GALLON))
        self.advance(30)
        self.assertEqual(self.tank.added, 760 * GALLON)

    def test_override_and_pause(self):
        """Live edits preserve the pause and deadlines. On completion the prior choice returns."""
        self.session.mode("exercise")
        self.session.begin([row("inflow", "pause", duration=20), row(duration=79)], flow="normal")
        self.advance(4)
        self.session.select_flow("heavy", confirmed=True)
        self.assertEqual((self.tank.inflow_until, self.tank.expiry["pump1"]), (20, 80))
        self.advance(16)
        self.assertEqual(self.tank.added, 0)
        self.advance(60)
        self.assertEqual(
            (self.tank.mode, self.tank.added, self.plan.flow), ("exercise", 10 * GALLON, "heavy")
        )
        self.assertTrue(self.tank.recovering)
        self.session.begin([row(when="after", value=90)], flow="heavy")
        self.session.inflow(True, confirmed=True)
        self.session.step(("cancel",))
        self.assertEqual((self.session.flow, self.tank.mode), ("exercise", "standby"))

    def test_flow_admission(self):
        """Check a stale tab while off, malformed plans and explicit heavy usage on the Pico."""
        run = Run.from_profile(self.source)
        view = Browser(run)
        old = view.snapshot()["revision"]
        payload = dict(revision=old, op="flow", flow="heavy")
        status, after = view.request("/api/control", payload)
        self.assertEqual((status, after["flow"], after["mode"]), (200, "heavy", "standby"))
        self.assertEqual(view.request("/api/control", dict(payload, flow="normal"))[0], 409)
        self.assertEqual(
            view.request("/api/control", dict(payload, flow="invalid", revision=after["revision"]))[
                0
            ],
            400,
        )
        self.assertEqual(view.snapshot(), after)
        plan = dict(format=FORMAT, flow="heavy", rows=[row(when="call")])
        for bad in (
            dict(plan, flow="invalid"),
            dict(plan, exercise=True),
            dict(plan, format=LEGACY_FORMAT),
        ):
            with self.assertRaises(ValueError):
                build_pico.prepare(self.source, bad)
        files = build_pico.prepare(self.source, plan)
        board = Pico(json.loads(files["lakeside.json"]), BytesIO(files["households.bin"]), Clock())
        self.addCleanup(board.close)
        for _ in range(1890):
            board.session.step()
        self.assertEqual((board.station.mode, board.outputs.word), ("heavy", 0x14C))

    def test_inflow_confirmation(self):
        """Require a fresh, explicit choice to stop or change a running experiment."""
        run = Run.from_profile(self.source)
        view = Browser(run)
        path = "/api/control"
        before = view.snapshot()
        start = dict(revision=before["revision"], op="begin", flow="heavy")
        self.assertEqual(view.request(path, dict(start, rows=[row(duration=0)]))[0], 400)
        self.assertEqual(view.snapshot(), before)
        status, active = view.request(path, dict(start, rows=[row(when="after", value=300)]))
        self.assertEqual((status, active["mode"], active["second"]), (200, "heavy", 0))
        stop = dict(op="inflow", paused=True, revision=active["revision"])
        change = dict(op="flow", flow="normal", revision=active["revision"])
        for action in (
            stop,
            change,
            dict(op="mode", mode="standby"),
            dict(op="mode", mode="normal"),
        ):
            for invalid in (None, False, 1, "true"):
                payload = dict(action, revision=active["revision"], confirmed=invalid)
                self.assertEqual(view.request(path, payload)[0], 400)
        self.assertEqual(view.snapshot(), active)
        status, changed = view.request(path, dict(change, confirmed=True))
        self.assertEqual((status, changed["mode"]), (200, "normal"))
        self.assertEqual(view.request(path, dict(stop, confirmed=True))[0], 409)
        self.assertEqual(view.snapshot(), changed)
        status, off = view.request(path, dict(stop, confirmed=True, revision=changed["revision"]))
        self.assertEqual((status, off["mode"], off["plan"]["state"]), (200, "standby", "running"))
        status, on = view.request(path, dict(stop, paused=False, revision=off["revision"]))
        self.assertEqual((status, on["mode"]), (200, "normal"))
        with self.assertRaisesRegex(ValueError, "confirm"):
            run.command("exercise")
        with redirect_stdout(StringIO()):
            run.command("exercise confirm")
        self.assertEqual(run.session.station.mode, "exercise")

    def test_start_with_pause(self):
        """An immediate pause blocks the first interval, then restores the accepted plan rate."""
        self.session.begin([row("inflow", "pause"), row(when="after", value=100)], flow="heavy")
        self.advance(15)
        self.assertEqual(
            (self.tank.mode, self.tank.added, self.tank.inflow_until), ("heavy", 0, None)
        )
        self.advance(60)
        self.assertEqual(self.tank.added, 10 * GALLON)

    def test_pause_inflow_during_dose(self):
        """Water still leaves the tank, timers advance and the next household interval resumes."""
        self.session.mode("exercise")
        self.advance(315)
        self.assertEqual(self.words[-1], 0x15C)
        before = self.tank.volume
        added = self.tank.added
        self.session.begin([row("inflow", "pause", duration=60)])
        self.assertEqual(self.tank.inflow_until, 375)
        self.assertFalse(self.tank.faults or self.tank.recovering)
        self.advance(60)
        self.assertEqual(self.tank.volume, before - 60 * self.tank.rates[1])
        self.assertEqual(self.tank.added, added)
        self.assertEqual(self.tank.second - self.tank.panel.origin, 60)
        self.assertIsNone(self.tank.inflow_until)
        self.assertEqual((self.plan.state, self.plan.end), ("completed", 375))
        self.assertEqual(self.tank.mode, "exercise")

    def test_pause_boundaries(self):
        """Skip every missed household interval without storing or replaying its water."""
        self.session.intervals = iter([(3, 10), (5, 100), (5, 20)])
        self.session.mode("normal")
        self.session.begin(
            [row("inflow", "pause", "after", 2, 6), row("power", "off", "after", 3, 2)]
        )
        self.advance(3)
        self.assertEqual(self.tank.faults, {"power": "off"})
        self.advance(2)
        self.assertFalse(self.tank.faults)
        self.assertEqual(self.tank.inflow_until, 8)
        self.advance(3)
        self.assertEqual(self.tank.added, 20)
        self.assertEqual(self.plan.end, 8)
        self.advance(1)
        self.assertEqual(self.tank.added, 40)

    def test_pause_ownership(self):
        """Keep manual pauses, unrelated faults and scheduled pauses independently controlled."""
        pause = row("inflow", "pause")
        self.session.begin([pause, row()], flow="exercise")
        self.assertEqual((self.tank.mode, self.tank.inflow_until), ("exercise", 15))
        self.session.step()
        self.session.inflow(True, confirmed=True)
        self.session.step(("cancel",))
        self.assertEqual(
            (self.tank.mode, self.tank.inflow_until, self.tank.added), ("standby", None, 0)
        )
        self.session.inflow(False)
        self.session.begin([row("inflow", "pause", "after", 20)])
        self.session.inflow(True, confirmed=True)
        self.session.edit(0, pause)
        self.assertEqual(self.tank.inflow_until, 17)
        self.session.step(("restore", "all"))
        self.assertEqual(self.tank.inflow_until, 17)
        self.session.inflow(False)
        self.assertEqual(self.tank.inflow_until, 17)
        self.session.end_pause()
        self.assertEqual((self.plan.state, self.plan.end), ("completed", 3))
        self.session.step(("fail", "pump2", "no_flow", 0))
        self.session.begin([pause])
        self.session.step(("cancel",))
        self.assertIsNone(self.tank.inflow_until)
        self.assertEqual(self.tank.faults, {"pump2": "no_flow"})

    def test_pause_on_pico(self):
        """A ten-second pause from Standby delays L01 by ten seconds on the board and replay."""
        rows = [row("inflow", "pause", duration=10), row(when="after", value=3600)]
        data = build_pico.prepare(self.source, {"format": LEGACY_FORMAT, "rows": rows})
        events = []
        pico = Pico(
            json.loads(data["lakeside.json"]),
            BytesIO(data["households.bin"]),
            Clock(),
            trace=events.append,
        )
        for _ in range(325):
            pico.session.step()
        pico.close()
        expected = [[0, 0x140], [325, 0x15C]]
        self.assertEqual([r[1:] for r in events if r[0] == "word"], expected)
        controls = [r[1] for r in events if r[0] == "control"]
        self.assertEqual(controls, [[0, "mode", "exercise"], [0, "pause_inflow", 10]])
        replay = build_pico.prepare(self.source, {"seed": 1, "events": controls})
        with redirect_stdout(StringIO()):
            self.assertEqual(build_pico.preview(replay, 325), expected)

    def test_order(self):
        """A simultaneous selector change that requests a motor must trigger either row order."""
        rows = [row(when="call"), row("switch1", "man")]
        for order in (rows, list(reversed(rows))):
            session = Session(self.source.parameters(), self.source.intervals(1), lambda *_: None)
            session.begin(order)
            session.step()
            self.assertEqual(session.station.faults, {"pump1": "no_start", "switch1": "man"})
            self.assertEqual(session.station.panel.word, 0x140)

    def test_long_holds(self):
        """Retire independent deadlines on the exact elapsed second, including on the Pico."""
        day = 86400
        self.assertEqual((duration("2w"), duration("3d")), (14 * day, 3 * day))
        rows = [
            row("inflow", "pause", duration=91 * day),
            row(duration=14 * day),
            row("pump2", "no_flow", duration=None),
        ]
        files = build_pico.prepare(
            self.source, dict(format=LEGACY_FORMAT, rows=rows, exercise=False)
        )
        pico = Pico(json.loads(files["lakeside.json"]), BytesIO(files["households.bin"]), Clock())
        self.addCleanup(pico.close)
        self.session.begin(rows)
        for session in (self.session, pico.session):
            session.step()
            tank = session.station
            self.assertEqual(tank.expiry, {"pump1": 1 + 14 * day})
            self.assertEqual(tank.inflow_until, 91 * day)
            # Skip only idle time with no inflow. Check both sides of each deadline.
            tank.second = 14 * day - 1
            session.step()
            self.assertIn("pump1", tank.faults)
            session.step()
            self.assertEqual(tank.faults, {"pump2": "no_flow"})
            tank.second = 91 * day - 2
            session.step()
            self.assertIsNotNone(tank.inflow_until)
            session.step()
            self.assertIsNone(tank.inflow_until)
            self.assertIn("pump2", tank.faults)
            self.assertEqual(session.planner.state, "running")
            session.step(("restore", "pump2"))
            self.assertEqual(session.planner.state, "completed")

    def test_until_cleared(self):
        """Reserve only the requested equipment and free it on manual repair."""
        held = row(when="after", value=16, duration=None)
        self.session.begin([held, row(), row("pump2", "no_flow", duration=60)])
        self.advance(16)
        self.assertEqual(self.tank.expiry, {"pump2": 61})
        with self.assertRaisesRegex(ValueError, "overlap"):
            self.session.edit(3, row(when="after", value=91 * 86400))
        self.session.step(("restore", "pump1"))
        self.assertEqual(self.plan.rows[0]["ended"], 17)
        self.assertEqual(self.tank.expiry, {"pump2": 61})
        self.session.edit(3, row(when="call", duration=None))
        self.session.step(("cancel",))
        self.assertFalse(self.tank.faults)
        self.assertEqual(self.plan.state, "cancelled")

    def test_cancel(self):
        """Release only experiment-owned components, leaving prior mode, volume and manual timers."""
        self.session.mode("normal")
        self.session.step(("fail", "cs1", "closed", 60))
        self.session.begin([row(), row("power", "off", "after", 2)])
        self.session.step()
        self.assertIn("pump1", self.tank.faults)
        volume = self.tank.volume
        self.session.step(("cancel",))
        self.assertEqual(self.tank.mode, "normal")
        self.assertGreaterEqual(self.tank.volume, volume)
        self.assertEqual(self.plan.state, "cancelled")
        self.assertEqual(self.tank.faults, {"cs1": "closed"})
        self.assertEqual(self.tank.expiry, {"cs1": 61})
        self.assertEqual(self.tank.second, 3)
        self.assertNotIn(0, self.words)

    def test_pending(self):
        """Preserve original elapsed delays, unrelated deadlines and timed ownership."""
        self.session.begin([row(), row("pump2", "no_flow", "after", 10)])
        self.advance(5)
        with self.assertRaises(ValueError):
            self.session.step(("fail", "pump2", "no_flow", 5))
        for index, spec in [(0, None), (1, row(when="after", value=5)), (1, row())]:
            with self.assertRaises(ValueError):
                self.plan.edit(index, spec)
        self.assertEqual(self.plan.rows[1]["due"], 10)
        self.plan.edit(1, row("power", "off", "after", 9))
        self.plan.edit(2, row("high", "wet", "after", 7))
        self.plan.edit(2, None)
        self.session.step(("restore", "pump1"))
        self.assertEqual(self.plan.rows[0]["state"], "done")
        self.assertEqual(self.tank.second, 6)
        self.advance(3)
        self.assertEqual(self.tank.faults, {"power": "off"})
        self.assertEqual(self.tank.expiry, {"power": 24})
        self.advance(15)
        self.assertEqual(self.plan.state, "completed")
        self.assertEqual(self.plan.end, 24)

    def test_atomic_validation(self):
        """Leave Standby unchanged on incomplete, excessive, ambiguous or unsupported rows."""
        invalid = [
            [],
            [row(when="after", value=i * 60) for i in range(1, 34)],
            [row(), row(when="call")],
            [row(), row(when="after", value=15)],
            [row(), row(duration=True)],
            [row(when="at", value=86400)],
            [row(part="high", fault="wet", when="call")],
            [row(), {}],
            [row(fault="missing")],
            [row(duration=0)],
            [row(duration=91 * 86400 + 1)],
            [row("inflow", "pause", duration=None)],
            [row(duration=None), row(when="after", value=200)],
            [row(when="call", duration=None), row(when="after", value=200)],
            [row(when="after", value=0)],
            [row("inflow", "pause", "call")],
            [row("inflow", "off")],
            [row("inflow", "pause"), row("inflow", "pause", "after", 14)],
        ]
        for rows in invalid:
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                self.session.begin(rows)
            self.assertEqual((self.tank.second, self.tank.mode, self.plan.rows), (0, "standby", []))
        self.session.begin([row(), row(fault="no_flow", when="after", value=16)])
        self.advance(16)
        self.assertEqual(self.tank.faults, {"pump1": "no_flow"})
        self.assertEqual(self.tank.expiry, {"pump1": 31})

    def test_concurrent_equipment(self):
        """Allow concurrent failures of different equipment, including current indication."""
        self.session.begin(
            [
                row(),
                row("pump2", "no_flow"),
                row("cs1", "closed"),
                row("lag", "wet"),
                row("stop", "wet"),
            ]
        )
        self.plan.edit(5, row("high", "wet"))
        self.advance(1)
        self.assertEqual(len(self.tank.faults), 6)
        self.advance(15)
        self.assertEqual(self.plan.state, "completed")
        self.assertFalse(self.tank.faults)

    def test_full_plan(self):
        """Admit 32, reject a live 33rd, and execute every step on both targets."""
        rows = [row("power", "off", "after", i * 3, 1) for i in range(1, 33)]
        self.session.begin(rows[:-1])
        self.session.edit(31, rows[-1])
        with self.assertRaisesRegex(ValueError, "32"):
            self.session.edit(32, row("high", "wet"))
        self.advance(97)
        self.assertEqual(self.tank.mode, "normal")
        self.assertEqual(self.plan.end, 97)
        self.assertEqual([i for i, w in enumerate(self.words) if w == 0], list(range(3, 97, 3)))
        files = build_pico.prepare(
            self.source, dict(format=LEGACY_FORMAT, rows=rows, exercise=False)
        )
        pico = Pico(json.loads(files["lakeside.json"]), BytesIO(files["households.bin"]), Clock())
        self.assertEqual(pico.session.station.mode, "normal")
        for i in range(1, 98):
            pico.session.step()
            self.assertEqual(pico.session.station.panel.word, self.words[i])
        pico.close()

    def test_manual_off_outlasts_pause(self):
        """A confirmed stop survives the end of the pause until a new experiment starts."""
        self.session.intervals = iter([(100, 70)])
        self.session.begin([row("inflow", "pause", "after", 2, 3)])
        self.session.inflow(True, confirmed=True)
        self.advance(6)
        self.assertEqual((self.plan.end, self.tank.added, self.tank.mode), (5, 0, "standby"))
        self.session.begin([row(when="call")])
        self.advance(1)
        self.assertEqual(self.tank.added, 70)

    def test_handoff(self):
        """Only future calendar choices and household intervals follow a new local clock."""
        run = Run.from_profile(self.source, seed=9)
        view = Browser(run, seed=9)
        run.web = SimpleNamespace(view=view)
        run.session.mode("normal")
        run.session.begin([row(when="at", value=22200)], flow="exercise")
        run.set_speed(13.875)
        run.set_speed(0)
        view.observe()
        prior = list(view.history)
        zone = ZoneInfo("America/New_York")
        wall = int(datetime(2027, 2, 2, 14, tzinfo=zone).timestamp())
        align = dict(wall=wall, zone=zone.key, calendar=0, run=view.generation)
        for bad in (dict(wall=True), dict(zone="Bad/Zone"), dict(calendar=1), dict(run="retired")):
            self.assertGreaterEqual(view.request("/api/inputs", dict(align, **bad))[0], 400)
        self.assertEqual(view.snapshot()["wall"], START)
        status, response = view.request("/api/inputs", align)
        self.assertEqual((status, response["state"]["wall"]), (200, wall))
        self.assertEqual((run.speed, run.deadline, run.station.second), (13.875, None, 0))
        self.assertEqual(view.request("/api/inputs", align)[0], 409)
        self.assertEqual(list(view.history)[:-1], prior)
        self.assertIn("America/Los_Angeles", view.history[-1]["text"])
        self.assertIn("America/New_York", view.history[-1]["text"])
        run.session.edit(0, row(when="at", value=22200, duration=30))
        run.session.edit(1, row("power", "off", "at", 14 * 3600 + 300))
        self.assertEqual([r["due"] for r in view.plan.rows], [600, 300])
        with redirect_stdout(StringIO()):
            run.advance(300)
            self.assertEqual(run.station.faults, {"power": "off"})
            run.advance(300)
        self.assertEqual(run.station.faults, {"pump1": "no_start"})
        self.assertEqual(view.snapshot()["wall"], wall + 600)
        self.assertIn("2027-02-02 14:10:00 EST", run.summary())

    def test_calendar_during_dose(self):
        """Align across midnight during a real dose without a phantom poll or inflow burst."""
        run = Run.from_profile(self.source, seed=1)
        view = Browser(run)
        run.web = SimpleNamespace(view=view)
        run.session.mode("exercise")
        with redirect_stdout(StringIO()):
            run.advance(320)
        run.session.begin([row("cs2", "open", duration=35)])
        with redirect_stdout(StringIO()):
            run.advance(1)
        before = view.snapshot()
        self.assertEqual(before["timer"], 6)
        zone = ZoneInfo("America/New_York")
        wall = int(datetime(2027, 1, 17, 23, 59, 58, tzinfo=zone).timestamp())
        _, data = view.request(
            "/api/inputs", dict(run=view.generation, calendar=0, wall=wall, zone=zone.key)
        )
        self.assertNotIn("plan", data["state"])
        after = view.snapshot()
        self.assertEqual((after["date"], after["clock"]), ("Sun, Jan 17, 2027", "11:59:58 PM EST"))
        for field in ("timer", "selected", "second", "added", "level", "word", "expiry", "plan"):
            self.assertEqual(after[field], before[field])
        run.session.edit(1, row("inflow", "pause", "at", 0, 2))
        self.assertEqual(view.plan.rows[1]["due"], 323)
        with redirect_stdout(StringIO()):
            run.advance(2)
        self.assertEqual((run.station.inflow_until, run.session.boundary), (325, 323))
        self.assertEqual(view.snapshot()["time"], "Jan 18, 2027 12:00:00 AM EST")
        self.assertEqual(view.snapshot()["date"], "Mon, Jan 18, 2027")
        self.assertEqual(view.snapshot()["second"], 323)
        self.assertEqual(run.station.expiry["cs2"] - run.station.second, 33)
        self.assertEqual(view.snapshot()["timer"], 8)

    def test_calendar(self):
        """Use the next local occurrence, even across midnight or the Pacific clock change."""
        self.session.begin([row(when="at", value=21660)])
        self.advance(60)
        self.assertEqual(self.plan.rows[0]["state"], "active")
        self.assertEqual(wall_time(0, 21600), 86400)
        self.assertEqual(wall_time(600, 0), 64800)
        march = int(datetime(2026, 3, 8, 1, 30, tzinfo=ZONE).timestamp()) - START
        self.assertEqual(wall_time(march, 9000), march + 86400)
        fall = int(datetime(2026, 11, 1, 1, 30, tzinfo=ZONE).timestamp()) - START
        self.assertEqual(wall_time(fall, 5400), fall + 3600)

    def test_transfer(self):
        """Package the browser format and compare the disconnected command transition trace."""
        data = build_pico.prepare(
            self.source, {"format": FORMAT, "flow": "exercise", "rows": [row(when="call")]}
        )
        trace = []
        pico = Pico(
            json.loads(data["lakeside.json"]),
            BytesIO(data["households.bin"]),
            Clock(),
            trace=trace.append,
        )
        for _ in range(330):
            pico.session.step()
        pico.close()
        self.assertEqual(
            [r[1:] for r in trace if r[0] == "word"], [[0, 0x140], [315, 0x14C], [330, 0x15C]]
        )
        with redirect_stdout(StringIO()):
            self.assertEqual(
                build_pico.preview(data, 330), [[0, 0x140], [315, 0x14C], [330, 0x15C]]
            )

    def test_ownership(self):
        """One accepted submission wins. Reads, an obsolete tab and failed edits do no work."""
        with redirect_stdout(StringIO()):
            run = Run.from_profile(self.source)
            view = Browser(run)
            run.web = SimpleNamespace(view=view)
            run.session.inflow(False)
            view.observe()
            rev = view.snapshot()["revision"]
            submission = {
                "revision": rev,
                "op": "begin",
                "rows": [row(when="call")],
                "exercise": True,
            }
            self.assertEqual(view.request("/api/control", submission)[0], 200)
            self.assertEqual(view.request("/api/control", dict(submission, op="cancel"))[0], 409)
            run.advance(315)
            self.assertEqual(run.station.second, 315)
            self.assertEqual(run.station.panel.word, 0x14C)
            snapshot = view.snapshot()
            self.assertTrue(snapshot["calls"][0])
            self.assertFalse(snapshot["running"][0])
            self.assertEqual(snapshot["starts"], [1, 0])
            self.assertEqual(snapshot["seconds"], [0, 0])
            self.assertEqual(
                view.request(
                    "/api/control",
                    dict(revision=snapshot["revision"], op="edit", index=0, row=None),
                )[0],
                400,
            )
            self.assertEqual(view.request("/api/history", None)[1]["state"], snapshot)
            run.advance(15)
            view.observe()
            repaired = view.snapshot()
            self.assertTrue(repaired["running"][0])
            self.assertEqual(repaired["starts"], [1, 0])
            self.assertEqual(repaired["seconds"], [15, 0])
            events = view.request("/api/history", None)[1]["events"]
            self.assertFalse(any(e["kind"] in ("Monitor", "Test message") for e in events))
            self.assertNotIn("monitor", snapshot)
            self.assertFalse(hasattr(run, "receiver"))
            self.assertEqual([e["second"] for e in events if e["kind"] == "Failure"], [315, 330])
            self.assertEqual(view.plan.state, "completed")
            self.assertEqual(run.station.second, 330)
