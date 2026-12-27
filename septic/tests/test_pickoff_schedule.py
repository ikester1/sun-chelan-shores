"""Both station worklists use pickoff terminals generated from KiCad."""

import unittest

from tools import generate_pickoff_schedule as schedule


class PickoffScheduleTests(unittest.TestCase):
    def test_worklist_table_matches_the_drawing(self):
        for station, (_, path, _) in schedule.STATIONS.items():
            with self.subTest(station=station):
                current = path.read_text(encoding="utf-8")
                expected, missing = schedule.render(current, station)
                self.assertEqual(expected, current, "Regenerate and review the worklist")
                self.assertEqual(missing, [])

    def test_every_drawn_tap_is_listed(self):
        taps = [row[0] for row in schedule.drawn_rows()]
        self.assertEqual(taps, [f"IN{i}" for i in range(11)] + ["IN.COM1"])
        lakeside = schedule.drawn_rows("lakeside")
        self.assertEqual([row[0] for row in lakeside], [f"IN{i}" for i in range(10)] + ["IN.COM1"])
        self.assertIn("(K3) terminal 5", dict(lakeside)["IN9"])
        self.assertEqual(
            [schedule.input_common(i) for i in range(16)], ["IN.COM1"] * 12 + ["IN.COM2"] * 4
        )

    # Each printed row must retain both the drawn endpoints and the hand-verified field hints.
    def test_printed_installation_worksheets(self):
        try:
            import pymupdf
        except ImportError:
            self.skipTest("Requires the document environment")
        for station, (_, worklist, _) in schedule.STATIONS.items():
            with self.subTest(station=station):
                path = (
                    schedule.ROOT.parent
                    / "docs/field-guides"
                    / f"{station}-monitor-installation-worksheet.pdf"
                )
                with pymupdf.open(path) as pdf:
                    self.assertEqual(len(pdf), 2)
                    self.assertIn("Hardwired 120 VAC", pdf[0].get_text())
                    rows = pdf[1].get_text()
                field = schedule.hand_cells(
                    worklist.read_text().split(schedule.BEGIN)[1].split(schedule.END)[0]
                )
                for tap, terminals in schedule.drawn_rows(station, compact=True):
                    self.assertIn(tap, rows.splitlines())
                    for value in (terminals, *field[tap]):
                        self.assertIn("".join(value.split()), "".join(rows.split()))

    # Regeneration replaces drawn terminals but keeps the field records by tap.
    def test_hand_cells_survive_and_blanks_are_reported(self):
        current = schedule.WORKLIST.read_text(encoding="utf-8")
        row = next(line for line in current.splitlines() if line.startswith("| IN0 |"))
        tap, _, field, signal = schedule.cells(row)
        edited = current.replace(row, f"| {tap} | hand edit | {field} | |")
        regenerated, missing = schedule.render(edited)
        self.assertNotIn("hand edit", regenerated)
        self.assertIn(f"| {field} |  |", regenerated)
        self.assertEqual(missing, ["IN0"])


if __name__ == "__main__":
    unittest.main()
