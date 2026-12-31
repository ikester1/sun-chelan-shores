"""Fixed, handwritten DAS expectations in docs/sandfilter-reference-cases.md."""

import json
from pathlib import Path
import unittest

from fixture.core.lakeside import FLOATS, GALLON
from fixture.core.sandfilter import SandPanel
from fixture.targets.workstation.adapter import Run
from fixture.targets.workstation.browser import Workspace
from tools.fixture_inputs import profile as lake_profile
from tools.sandfilter_inputs import profile

# F5, F4, F3, F2, F1. Use controlled contacts independently of tank travel.
ro, hold, call, lag, high, bare = "10000", "11000", "11100", "11110", "11111", "11010"


class SandCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """Read the drawing once, then start a fresh panel for each branch."""
        cls.source = profile()

    def trace(self, case, rows, selected=0, lock=None, modes=()):
        """Compare every listed word directly, without a monitor or another panel model."""
        panel = SandPanel(self.source.parameters(), selected)
        for t, contacts, expected, *fault in rows:
            wet = (
                dict(zip(FLOATS, (v == "1" for v in contacts)))
                if contacts != "off"
                else dict.fromkeys(FLOATS, False)
            )
            faults = {"switch" + str(n): state for n, state in enumerate(modes, 1) if state}
            if lock is not None:
                faults["alternator"] = "ab"[lock]
            if fault:
                faults[fault[0]] = fault[1]
            if contacts == "off":
                faults["power"] = "off"
            self.assertEqual(
                panel.evaluate(t, wet, faults), int(expected, 16), (case, t, contacts, faults)
            )

    def test_both_leads(self):
        """S01, S04, S06 and S07 with both initial selections."""
        for i, (a, b, c, g, x, y) in enumerate(
            [("35E", "39E", "37E", "3BE", "57E", "5BE"), ("39E", "35E", "3BE", "37E", "5BE", "57E")]
        ):
            self.trace(
                "S01",
                [
                    (-2, ro, "106"),
                    (-1, hold, "10E"),
                    (0, call, a),
                    (210, hold, a),
                    (539, hold, a),
                    (540, hold, "11E"),
                    (3599, hold, "11E"),
                    (3600, hold, b),
                    (3690, ro, "106"),
                    (3700, call, a),
                ],
                i,
            )
            self.trace(
                "S04",
                [
                    (0, call, a),
                    (300, lag, c),
                    (540, lag, "13E"),
                    (2159, lag, "13E"),
                    (2160, lag, x),
                    (2399, lag, x),
                    (2400, lag, "13E"),
                    (3600, lag, g),
                    (4140, lag, "13E"),
                    (5760, lag, y),
                    (6000, lag, "13E"),
                ],
                i,
            )
            self.trace(
                "S06",
                [
                    (0, bare, "12E"),
                    (1619, bare, "12E"),
                    (1620, bare, ["5AE", "56E"][i]),
                    (1860, bare, "12E"),
                    (4000, bare, "12E"),
                    (4001, "10010", "106"),
                    (4002, bare, "12E"),
                ],
                i,
            )
            self.trace(
                "S07",
                [
                    (0, call, a),
                    (300, lag, c),
                    (540, lag, "13E"),
                    (600, high, "13F"),
                    (660, lag, "13E"),
                    (750, high, "13F"),
                    (2160, high, ["57F", "5BF"][i]),
                    (2400, high, "13F"),
                    (2500, lag, "13E"),
                    (2600, call, "11E"),
                    (2650, hold, "11E"),
                    (3100, ro, "106"),
                ],
                i,
            )

    def test_interruptions(self):
        """S03 and S05 reset and truncate both timer paths."""
        self.trace(
            "S03",
            [
                (0, call, "35E"),
                (540, call, "11E"),
                (600, hold, "11E"),
                (620, ro, "106"),
                (700, hold, "10E"),
                (710, call, "39E"),
                (1250, call, "11E"),
            ],
        )
        for row in [
            [
                (600, lag, "13E"),
                (1200, call, "11E"),
                (1250, lag, "13E"),
                (2220, lag, "13E"),
                (2870, lag, "57E"),
            ],
            [(600, lag, "13E"), (2220, lag, "57E"), (2250, call, "11E")],
            [(1900, lag, "13E"), (3520, lag, "57E"), (3600, lag, "3BE")],
            [
                (2000, lag, "13E"),
                (3599, lag, "13E"),
                (3600, lag, "3BE"),
                (4140, lag, "13E"),
                (5760, lag, "5BE"),
            ],
        ]:
            self.trace("S05", [(0, call, "35E"), (540, call, "11E")] + row)

    def test_permission(self):
        """S08 distinguishes the two permission feeds."""
        self.trace(
            "S08",
            [
                (0, ro, "106"),
                (1, "00000", "004"),
                (2, "00001", "105"),
                (3, "01001", "10D"),
                (4, "10001", "107"),
                (5, ro, "106"),
            ],
        )
        self.trace(
            "S08R1",
            [
                (0, ro, "006", "r1", "open68"),
                (2, "10001", "107", "r1", "open68"),
                (3, ro, "006", "r1", "open68"),
            ],
        )
        self.trace(
            "S08R2",
            [
                (0, ro, "106", "r2", "open68"),
                (2, "10001", "007", "r2", "open68"),
                (3, "10001", "107"),
            ],
        )
        self.trace("S08F4", [(0, "10110", "106"), (1, lag, "37E")])

    def test_selectors(self):
        """S09 MAN bypasses low water while OFF suppresses an automatic call."""
        A, M, O = None, "man", "off"
        for modes, w in [((M, A), "044"), ((A, M), "084"), ((M, M), "0C4"), ((A, A), "004")]:
            self.trace("S09", [(0, "00000", w)], modes=modes)
        for j, mode, w in [(0, (A, O), "35E"), (1, (O, A), "39E")]:
            self.trace(
                "S09", [(0, call, w), (540, call, "11E"), (3600, call, w)], lock=j, modes=mode
            )

    def test_branch_current(self):
        """S10 distinguishes physical failures with the same raw indication."""
        for j in [0, 1]:
            for fault in [
                ("pump" + str(j + 1), "no_start"),
                ("contactor" + str(j + 1), "open"),
                ("cs" + str(j + 1), "open"),
            ]:
                self.trace("S10", [(0, call, "31E", *fault), (60, call, ["35E", "39E"][j])], j)

    def test_missing_contacts(self):
        """S12 holds and timed outputs can fail independently."""
        self.trace(
            "S12",
            [
                (0, call, "35E", "r3", "open"),
                (210, hold, "10E", "r3", "open"),
                (211, hold, "10E"),
                (220, call, "39E"),
            ],
        )
        self.trace(
            "S12", [(0, call, "11E", "timer", "open"), (60, call, "35E"), (540, call, "11E")]
        )
        for tr in ["tr1", "tr2"]:
            self.trace(
                "S12",
                [
                    (0, lag, "37E"),
                    (540, lag, "13E"),
                    (2160, lag, "13E", tr, "open"),
                    (3600, lag, "3BE"),
                ],
            )

    def test_power(self):
        """S13 restoration restarts timing without a prior hold."""
        for f, w in [(call, "35E"), (hold, "10E"), (high, "37F")]:
            self.trace("S13", [(0, call, "35E"), (300, "off", "000"), (330, f, w)])
        self.trace(
            "S13",
            [
                (0, bare, "12E"),
                (1620, bare, "5AE"),
                (1650, "off", "000"),
                (1680, bare, "12E"),
                (3299, bare, "12E"),
                (3300, bare, "5AE"),
            ],
        )

    def test_drawdown(self):
        """S01 counts actual current seconds through a complete dose, rest and short dose."""
        for first in (0, 1):
            tank = self.source.station(first)
            self.assertEqual(tank.panel.word, 0x106)
            tank.volume = tank.rise["lead"]
            tank.evaluate()
            seconds = [0, 0]
            for _ in range(3690):
                for i, on in enumerate(tank.panel.running):
                    seconds[i] += on
                tank.tick(0)
            self.assertEqual((seconds[first], seconds[1 - first]), (540, 90))
            self.assertEqual((tank.panel.word, tank.pumped), (0x106, 315 * GALLON))

    def test_drainage(self):
        """S02 balances a whole batch including initial pipe refill during an inlet pause."""
        for deficit in (0, 40):
            tank = self.source.station()
            water = tank.filter
            water.deficit = deficit * GALLON
            water.deliver(0, 100 * GALLON)
            for _ in range(1800):
                tank.tick(GALLON)
            self.assertEqual(tank.added, 0)
            self.assertEqual(tank.net_gpm, 0)
            for _ in range(8400):
                self.assertEqual(tank.tick(GALLON), 0x106)
            self.assertGreater(tank.net_gpm, 0)
            self.assertAlmostEqual(tank.added / GALLON, (100 - deficit) * 0.9, delta=0.01)
            self.assertEqual(tank.added + sum(water.cells) + water.refill, 100 * GALLON)

    def test_masking(self):
        """S10–S11 check both motor branches, indication, meters and independent repair."""
        for first in (0, 1):
            n = str(first + 1)
            motor, contact, cs = "pump" + n, "contactor" + n, "cs" + n
            for part, fault, coil, running, gallons in (
                (motor, "no_start", True, False, 0),
                (motor, "no_flow", True, True, 0),
                (contact, "open", False, False, 0),
                (cs, "open", True, True, 30),
            ):
                tank = self.source.station(first)
                tank.volume = tank.rise["lead"]
                tank.fail(part, fault)
                self.assertEqual(
                    (tank.panel.coils[first], tank.panel.running[first]), (coil, running)
                )
                for _ in range(60):
                    tank.tick(0)
                self.assertEqual(tank.pumped, gallons * GALLON)
            for repair in (motor, cs):
                tank = self.source.station(first)
                tank.volume = tank.rise["lead"]
                tank.fail(motor, "no_start")
                tank.fail(cs, "closed")
                good = (0x35E, 0x39E)[first]
                self.assertEqual(tank.panel.word, good)
                for _ in range(60):
                    tank.tick(0)
                tank.restore(repair)
                self.assertEqual(tank.panel.word, good if repair == motor else 0x31E)
                for _ in range(60):
                    tank.tick(0)
                self.assertEqual(tank.pumped, 30 * GALLON if repair == motor else 0)
                tank.restore("all")
                self.assertEqual(tank.panel.word, good)


class WorkstationTests(unittest.TestCase):
    def setUp(self):
        """Make a fresh owner loop without a monitor, network or live operator."""
        self.lake = Run.from_profile(lake_profile())
        self.sand = Run.from_profile(profile(), 2)
        self.views = Workspace(self.lake, self.sand)

    def test_calendar_and_edits(self):
        """Share time, reject stale changes across tabs and never import the other plan."""
        lake, sand = self.views.lake, self.views.sand
        stale = lake.snapshot()["revision"]
        status, _ = self.views.request(
            "/sandfilter/api/control",
            dict(op="rate", speed=55, revision=sand.snapshot()["revision"]),
        )
        self.assertEqual(status, 200)
        self.assertEqual(lake.snapshot()["run_speed"], 55)
        self.assertEqual(
            self.views.request("/api/control", dict(op="speed", speed=1, revision=stale))[0], 409
        )
        self.assertEqual(
            self.views.request(
                "/api/control", dict(op="speed", speed=1, revision=sand.snapshot()["revision"])
            )[0],
            409,
        )
        plan = json.loads(
            (Path(__file__).parents[1] / "experiments/sandfilter-14-day.json").read_text()
        )
        self.assertEqual(
            self.views.request(
                "/api/control", dict(plan, op="begin", revision=lake.snapshot()["revision"])
            )[0],
            400,
        )
        self.assertEqual(
            self.views.request(
                "/sandfilter/api/control",
                dict(plan, op="begin", revision=sand.snapshot()["revision"]),
            )[0],
            200,
        )
        self.assertEqual((lake.plan.state, sand.plan.state), ("idle", "running"))
        self.assertEqual((lake.tank.mode, sand.tank.mode), ("standby", "normal"))
        clock = dict(run=lake.generation, calendar=0, zone="UTC", wall=1790000000)
        status, snapshot = self.views.request("/api/inputs", clock)
        self.assertEqual(status, 200)
        self.assertEqual(snapshot["sand"]["state"]["wall"], clock["wall"])
        self.assertEqual(self.views.request("/api/inputs", clock)[0], 409)
        self.assertEqual((lake.calendar, sand.calendar), (1, 1))

    def test_independent_water(self):
        """Compare a standalone tank with the same inflow while the other station fails."""
        solo = Run.from_profile(self.sand.source, 2)
        for run in (solo, self.sand):
            run.session.mode("heavy")
        self.lake.session.mode("exercise")
        self.lake.station.fail("power", "off", 4000)
        self.lake._report = lambda *_: None
        self.lake.advance(7200)
        for _ in range(7200):
            solo.session.step()
        a, b = self.sand.station, solo.station
        self.assertGreater(a.added, 0)
        self.assertEqual((a.volume, a.pumped, a.panel.word), (b.volume, b.pumped, b.panel.word))
        self.assertEqual(a.filter.cells, b.filter.cells)
        self.assertEqual(self.lake.station.second, a.second)
