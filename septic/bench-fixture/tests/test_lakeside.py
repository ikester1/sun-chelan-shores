"""Hand-entered expectations from lakeside-reference-cases.md, independent of monitor logic."""

import unittest

from tools.fixture_inputs import profile
from fixture.core.lakeside import GALLON


def level(n: int) -> dict:
    """Close the lowest n floats in their physical order for controlled contact histories."""
    return dict(ro=n >= 1, stop=n >= 2, lead=n >= 3, lag=n >= 4, high=n >= 5)


class ReferenceCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """Load drawing inputs once and override only the one-pump reference rate."""
        cls.source = profile()._replace(rates=(0, 27, 52))

    def call(self, selected=0):
        """Establish L01's controlled Lead crossing with no household inflow."""
        tank = self.source.station(selected)
        self.assertEqual(tank.panel.word, 0x140)
        tank.volume = 44 * 35 * GALLON
        tank.evaluate()
        return tank

    def trace(self, rows, selected=0):
        """Compare every specified settled word while retaining the same electrical state."""
        panel = self.source.station(selected).panel
        for second, height, faults, expected in rows:
            self.assertEqual(
                panel.evaluate(second, level(height), faults), expected, (second, height, faults)
            )
        return panel

    def test_l01_drawdown(self):
        """Check the complete edge train, hysteresis and hydraulic balance from either lead."""
        for first, start, other in ((0, 0x15C, 0x16C), (1, 0x16C, 0x15C)):
            tank = self.call(first)
            tank.mode = "exercise"
            transitions = [(0, tank.panel.word)]
            for second in range(1, 7361):
                word = tank.tick(0)
                if word != transitions[-1][1]:
                    transitions.append((second, word))
                if second in (233, 234):
                    self.assertEqual(tank.wet["lead"], second == 233)
            self.assertEqual(
                transitions,
                [
                    (0, start),
                    (270, 0x144),
                    (3600, other),
                    (3870, 0x144),
                    (7200, start),
                    (7360, 0x140),
                ],
            )
            self.assertEqual(
                (tank.added, tank.pumped, tank.volume), (0, 315 * GALLON, 35 * 35 * GALLON)
            )
            self.assertTrue(tank.recovered())
            tank.volume = 44 * 35 * GALLON
            self.assertEqual(tank.evaluate(), other)

    def test_tank_net_flow(self):
        """Report actual inflow less delivered flow and spill, even with false indications."""
        tank = self.call()
        tank.mode = "normal"
        self.assertEqual(tank.net_gpm, 0)
        tank.tick(10000)
        self.assertEqual(tank.net_gpm, -17)
        tank.select("switch2", "man")
        tank.tick(10000)
        self.assertEqual(tank.net_gpm, -42)
        tank.fail("pump1", "no_flow")
        tank.fail("pump2", "no_start")
        tank.tick(10000)
        self.assertEqual(tank.net_gpm, 10)
        tank.volume = tank.capacity - 500
        tank.tick(10000)
        self.assertEqual((tank.net_gpm, tank.overflow), (0.5, 9500))
        tank.tick(10000)
        self.assertEqual(tank.net_gpm, 0)

    def test_l02_end_rest(self):
        """Stop resets timing without a second change of lead."""
        self.trace(
            [
                (0, 3, {}, 0x15C),
                (270, 3, {}, 0x144),
                (300, 2, {}, 0x144),
                (330, 1, {}, 0x140),
                (400, 2, {}, 0x140),
                (410, 3, {}, 0x16C),
                (679, 3, {}, 0x16C),
                (680, 3, {}, 0x144),
            ]
        )

    def test_l03_lag(self):
        """Check the complementary motor on both sides of the falling S1 edge."""
        for first, start, solo, next_dose in ((0, 0x15C, 0x156, 0x16C), (1, 0x16C, 0x166, 0x15C)):
            self.trace(
                [
                    (0, 3, {}, start),
                    (240, 4, {}, 0x17E),
                    (270, 4, {}, solo),
                    (300, 3, {}, 0x144),
                    (360, 4, {}, solo),
                    (420, 3, {}, 0x144),
                    (3600, 3, {}, next_dose),
                ],
                first,
            )

    def test_l04_high_and_reserve(self):
        """Honor alarm before silence and bound inflow while the simulated well is off."""
        p = self.trace([(0, 4, {}, 0x17E), (1, 5, {}, 0x1FF)])
        p.silence()
        self.assertEqual(p.evaluate(2, level(5), {}), 0x1FF)
        self.assertTrue(p.silenced)
        for height, word in [(4, 0x17E), (3, 0x15C), (2, 0x15C), (1, 0x140)]:
            self.assertEqual(p.evaluate(10 - height, level(height), {}), word)
        self.assertFalse(p.silenced)
        tank = self.source.station()
        tank.mode = "normal"
        tank.fail("high", "wet")
        for _ in range(150):
            tank.tick(GALLON)
        self.assertEqual((tank.added, tank.reserve), (130 * GALLON, 0))
        tank.restore("high")
        tank.tick(0)
        self.assertEqual((tank.added, tank.reserve), (130 * GALLON, 130 * GALLON))

    def test_l05_manual_cutoff(self):
        """Both manual paths depend on IR4 permission."""
        for name, word in (("switch1", 0x150), ("switch2", 0x160)):
            man = {name: "man"}
            self.trace(
                [(0, 1, man, word), (1, 0, man, 0x0C0), (2, 1, man, word), (3, 1, {}, 0x140)]
            )
        tank = self.source.station()
        tank.fail("ro", "dry")
        self.assertEqual(tank.panel.word, 0x0C0)
        tank.restore("ro")
        self.assertEqual(tank.panel.word, 0x140)

    def test_l06_feed(self):
        """An isolated spare bridge does not interrupt the IR4 feed."""
        spare = {"r1": "open13"}
        self.trace([(0, 1, spare, 0x140), (1, 3, spare, 0x15C)])
        for fault, high in (
            ({"r1": "absent"}, 0x040),
            ({"r1": "open68"}, 0x040),
            ({"ir4": "open"}, 0x0C1),
        ):
            self.trace(
                [
                    (0, 1, fault, 0x040),
                    (1, 3, fault, 0x040),
                    (2, 4, fault, 0x040),
                    (3, 5, fault, high),
                    (4, 1, fault, 0x040),
                    (5, 1, {}, 0x140),
                ]
            )

    def test_l07_demand_failures(self):
        """Distinguish lost demand, missing timer contact and a welded contact."""
        ir3 = {"ir3": "open"}
        self.trace([(0, 3, ir3, 0x140), (1, 4, ir3, 0x162), (2, 3, ir3, 0x140), (3, 3, {}, 0x15C)])
        self.trace([(0, 3, {"timer": "open"}, 0x144), (60, 3, {}, 0x15C), (270, 3, {}, 0x144)])
        welded = {"timer": "closed"}
        self.trace(
            [
                (0, 3, welded, 0x15C),
                (271, 3, welded, 0x15C),
                (272, 2, welded, 0x15C),
                (273, 1, welded, 0x140),
            ]
        )

    def test_l08_motor_and_sensor(self):
        """Use volume and real branch current to distinguish electrically identical faults."""
        for first, word in ((0, 0x15C), (1, 0x16C)):
            for component, hold, expected, current, gallons in (
                (None, None, word, True, 27),
                ("pump", "no_start", 0x14C, False, 0),
                ("pump", "no_flow", word, True, 0),
                ("cs", "open", 0x14C, True, 27),
            ):
                tank = self.call(first)
                if component:
                    tank.fail(component + str(first + 1), hold, 60)
                start = tank.volume
                self.assertTrue(tank.panel.coils[first])
                self.assertEqual(tank.panel.running[first], current)
                self.assertEqual(tank.panel.word, expected)
                for _ in range(60):
                    tank.tick(0)
                self.assertEqual(tank.pumped, gallons * GALLON)
                self.assertEqual(start - tank.volume, gallons * GALLON)
                self.assertEqual(tank.panel.word, word)
                for _ in range(60):
                    tank.tick(0)
                self.assertEqual(tank.pumped, (gallons + 27) * GALLON)
                self.assertEqual(start - tank.volume, (gallons + 27) * GALLON)

    def test_l09_false_current(self):
        """A stuck current contact still loses L1."""
        for key, word in (("cs1", 0x150), ("cs2", 0x160)):
            stuck = {key: "closed"}
            p = self.trace(
                [(0, 1, stuck, word), (1, 1, {**stuck, "power": "off"}, 0), (2, 1, stuck, word)]
            )
            self.assertFalse(any(p.coils))
            self.assertEqual(p.evaluate(3, level(1), {}), 0x140)

    def test_l10_lock(self):
        """Lock the working pump, then separately fail and repair alternation."""
        for lock, off, word in (("b", "switch1", 0x16C), ("a", "switch2", 0x15C)):
            setting = {"alternator": lock, off: "off"}
            self.trace([(0, 3, setting, word), (270, 3, setting, 0x144), (3600, 3, setting, word)])
        stuck = {"alternator": "stuck"}
        self.trace(
            [
                (0, 3, stuck, 0x15C),
                (270, 3, stuck, 0x144),
                (3600, 3, stuck, 0x15C),
                (3601, 3, {}, 0x15C),
                (3870, 3, {}, 0x144),
                (7200, 3, {}, 0x16C),
            ]
        )

    def test_l11_power(self):
        """Restoration starts a new dose only with present demand. Allow either lead."""
        p = self.trace([(0, 3, {}, 0x15C), (60, 3, {"power": "off"}, 0)])
        self.assertIn(p.evaluate(90, level(3), {}), (0x15C, 0x16C))
        self.assertEqual(p.evaluate(360, level(3), {}), 0x144)
        self.trace(
            [
                (0, 3, {}, 0x15C),
                (234, 2, {}, 0x15C),
                (240, 2, {"power": "off"}, 0),
                (270, 2, {}, 0x140),
            ]
        )
        self.trace([(0, 3, {}, 0x15C), (60, 3, {"power": "off"}, 0), (7200, 5, {}, 0x1FF)])
        tank = self.source.station()
        tank.mode = "normal"
        tank.fail("power", "off", 30)
        for _ in range(30):
            tank.tick(2000)
        self.assertEqual((tank.added, tank.pumped, tank.panel.word), (GALLON, 0, 0x140))

    def test_l12_hold(self):
        """Held contacts survive level crossings and rejoin the physical float on release."""
        tank = self.source.station()
        tank.fail("lead", "dry", 3)
        for second, inches, word in [(0, 44, 0x140), (1, 50, 0x162), (2, 46, 0x140)]:
            tank.volume = inches * 35 * GALLON
            self.assertEqual(tank.second, second)
            self.assertEqual(tank.evaluate(), word)
            tank.tick(0)
        self.assertEqual(tank.panel.word, 0x15C)
        tank = self.source.station()
        tank.volume = 40 * 35 * GALLON
        tank.fail("lag", "wet")
        self.assertEqual(tank.panel.word, 0x162)
        tank.restore("all")
        self.assertEqual(tank.panel.word, 0x140)
        tank.fail("high", "wet")
        self.assertEqual(tank.panel.word, 0x1C1)
        tank.restore("all")
        self.assertEqual(tank.panel.word, 0x140)

    def test_l13_partial_repair(self):
        """A false current contact can mask the entire first minute of a failed start."""
        for repair, word, volume in (("cs1", 0x14C, 0), ("pump1", 0x15C, 27), ("all", 0x15C, 27)):
            tank = self.call()
            tank.mode = "exercise"
            tank.fail("pump1", "no_start")
            tank.fail("cs1", "closed")
            self.assertEqual(tank.panel.word, 0x15C)
            for _ in range(60):
                tank.tick(0)
            self.assertEqual(tank.pumped, 0)
            tank.restore(repair)
            self.assertEqual(tank.panel.word, word)
            for _ in range(60):
                tank.tick(0)
            self.assertEqual(tank.pumped, volume * GALLON)
            self.assertEqual(tank.added, 0)
            tank.restore("all")
            self.assertEqual(tank.panel.word, 0x15C)
