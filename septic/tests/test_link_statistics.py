"""Bounded integrity windows, directional wording and calendar recovery."""

from datetime import datetime
from zoneinfo import ZoneInfo
from types import SimpleNamespace
import unittest
from core.link_statistics import LinkStatistics, integrity_lines


class LinkStatisticsTests(unittest.TestCase):
    # Start each test on a known local day without real clock waits.
    def setUp(self):
        self.now = datetime(2026, 1, 30, 12, tzinfo=ZoneInfo("America/Los_Angeles")).timestamp()
        self.clock = SimpleNamespace(time=lambda: self.now, monotonic=lambda: self.now)
        self.stats = LinkStatistics(self.clock, "America/Los_Angeles")

    # Count damaged/valid attempts in overlapping periods and expire old errors.
    def test_windows_and_expiration(self):
        self.stats.receive(True)
        self.stats.receive(count=9)
        self.assertEqual(self.stats.snapshot()["today"]["received"], 10)
        self.assertIn("  Today: 1 of 10 (10%)", self.stats.lines("Lakeside"))
        self.now += 86400 * 6
        self.stats.receive(count=90)
        self.assertEqual(self.stats.snapshot()["7 days"]["received"], 100)
        self.now += 86400
        self.assertEqual(self.stats.snapshot()["7 days"]["corrupt"], 0)
        self.assertIn("no messages received", self.stats.lines()[1])
        self.now += 86400 * 23
        self.assertEqual(self.stats.lines(), [])
        self.assertLessEqual(len(self.stats.days), 30)

    # Never report no observations as perfect communication; ignore malformed remote counts.
    def test_empty_and_unknown(self):
        self.assertEqual(self.stats.lines(), [])
        for counts in (None, [], [[1, 2]] * 3, [[True, 0]] * 3, [[1, -1]] * 3, "bad"):
            self.assertEqual(integrity_lines(counts), [])
        self.assertIn("no messages received", integrity_lines([[0, 0], [0, 0], [1, 1]])[1])
        self.assertIn("<0.1%", integrity_lines([[10000, 1]] * 3)[1])
        self.assertEqual(integrity_lines([[10, 1]] * 3, "Lakeside", 86400), [])
        self.assertIn("reported 1 hour ago", integrity_lines([[10, 1]] * 3, "Lakeside", 3600)[0])

    # Reset calendar buckets after a backward date correction without retaining future samples.
    def test_backward_clock_and_bounded_days(self):
        for _ in range(45):
            self.stats.receive()
            self.now += 86400
        self.assertLessEqual(len(self.stats.snapshot()), 3)
        self.assertLessEqual(len(self.stats.days), 30)
        self.now -= 86400 * 60
        self.stats.receive(True)
        self.assertEqual(self.stats.wire_counts(), [[1, 1]] * 3)
