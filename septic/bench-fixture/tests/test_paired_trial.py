"""Check delivered texts using hand-entered station words and the written trial rules."""

from array import array
import unittest

from tools.check_paired import check_messages, check_water_clearance, replay_words


class PairedTrialTests(unittest.TestCase):
    def test_lag_clearance_interrupted_by_fresh_dose(self) -> None:
        """Repeat the Lift Station's 316 clear seconds before the new automatic request."""
        lift = array("H", [0x140] * 10 + [0x17E] * 1250 + [0x140] * 316)
        lift.extend([0x15C] * 60)
        clear = len(lift)
        lift.extend([0x140] * 370)
        traces = lift, array("H", [0x106]) * len(lift)
        delivered = replay_words(traces)
        headings = [(at, text.splitlines()[1]) for at, text in delivered]
        self.assertEqual([h for _, h in headings], ["LIMIT WATER USE", "LIMIT WATER USE", "NORMAL"])
        self.assertGreaterEqual(headings[-1][0], clear + 361)
        check_water_clearance(traces, delivered)

    def test_reject_early_or_interrupted_recovery(self) -> None:
        """Reject a false recovery even if another station really has recovered."""
        for name, index, demand in (("Lift Station", 0, 0x15C), ("Sand Filter", 1, 0x10E)):
            traces = array("H", [0x140]) * 362, array("H", [0x106]) * 362
            text = name + "\nNORMAL\nThe tank level is back to normal."
            with self.assertRaises(AssertionError):
                check_water_clearance(traces, [(360, text)])
            traces[index][316] = demand
            check_water_clearance(traces, [(361, text)])
            traces[index][317] = demand
            with self.assertRaises(AssertionError):
                check_water_clearance(traces, [(361, text)])

    def test_fault_message_review(self) -> None:
        """A single successful STOP cannot hide changed headings or missing instructions."""
        texts = [
            "Lift Station\nSTOP WATER USE",
            "Lift Station\nPUMP CHECK\nPump 2 started repeatedly.",
            "Sand Filter\nLIMIT WATER USE\nSpace out showers and laundry. Wait for the all-clear.",
            "Lift Station\nNORMAL",
        ]
        check_messages("faults", list(enumerate(texts)))
        for original, changed in (
            ("PUMP CHECK", "MONITOR PROBLEM"),
            ("Wait for the all-clear.", ""),
            ("NORMAL", "LIMIT WATER USE"),
        ):
            with self.subTest(original=original), self.assertRaises(AssertionError):
                check_messages(
                    "faults", list(enumerate(t.replace(original, changed) for t in texts))
                )
        for mode in ("normal", "exercise"):
            with self.assertRaises(AssertionError):
                check_messages(mode, [(0, texts[0])])
