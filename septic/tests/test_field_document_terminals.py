"""Terminals that field documents state in prose are checked against KiCad.

Each claim quotes the document text a technician reads and states what the
drawing must show for it to be true. If the wording changes, the quote no
longer matches and the claim must be reviewed; if the drawing changes, the
connection check fails. Generated tables and the troubleshooting TOML
checkpoints have their own checks.
"""

from functools import lru_cache
from pathlib import Path
import unittest

from tools import build_service_set
from tools.electrical.connectivity import read

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent


@lru_cache(maxsize=None)
def drawing(station):
    return read(
        ROOT
        / (build_service_set.LAKESIDE if station == "lakeside" else build_service_set.SANDFILTER)
    )


def net(station, ref, pin=None, *, name=None, value=None):
    """Resolve a terminal by number, falling back to its drawn pin name."""
    plan = drawing(station)
    try:
        return plan.terminal_nets[plan.terminal(ref, number=pin, name=name, value=value)]
    except ValueError:
        if pin is None or name is not None:
            raise
        return plan.terminal_nets[plan.terminal(ref, name=pin, value=value)]


def label(station, name):
    return drawing(station).by_label(name)


# (document, quoted text, station, [(terminal, terminal or 'net=LABEL'), ...] that must share a net)
CLAIMS = [
    (
        "septic/docs/sources/notebook/monitor_service.txt",
        "CS1 and CS2 report motor current at IN4 and IN5.",
        "lakeside",
        [(("CS1", "B"), "net=IN4"), (("CS2", "B"), "net=IN5")],
    ),
    (
        "septic/docs/sources/notebook/monitor_service.txt",
        "CS1 and CS2 outputs at IN6 and IN7 follow motor current",
        "sandfilter",
        [(("CS1", "B"), "net=IN6"), (("CS2", "B"), "net=IN7")],
    ),
    (
        "septic/docs/sources/notebook/electrical.txt",
        "The SR holding contact uses terminals 9–5. The Horn Silence button uses 9–14.",
        "lakeside",
        [(("SR", "5"), ("AS", "14")), (("SR", "9"), ("AS", "9")), (("SR", "9"), "net=IN7")],
    ),
    (
        "septic/docs/engineering/lakeside-schematic/README.md",
        "The SR holding contact uses 9–5 and the Horn Silence switch uses terminals 9–14.",
        "lakeside",
        [(("SR", "5"), ("AS", "14")), (("SR", "9"), ("AS", "9"))],
    ),
    (
        "septic/docs/sources/notebook/monitor_service.txt",
        "IN3 senses S1",
        "lakeside",
        [
            (("Alternating_Relay", "S1"), ("Time_Delay_Relay", "1")),
            (("Time_Delay_Relay", "1"), "net=IN3"),
        ],
    ),
    (
        "septic/docs/sources/notebook/monitor_service.txt",
        "IN6 fused control power at R4 pin 8",
        "lakeside",
        [
            (("R4", "8"), "net=IN6"),
            (("F?", "2", "5 A glass fuse"), "net=IN6"),
            (("F?", "1", "5 A glass fuse"), "net=L1 120VAC"),
        ],
    ),
    (
        "septic/docs/sources/notebook/monitor_service.txt",
        "There is no tap at R1:8 upstream of IR4.",
        "lakeside",
        [(("R1", "8"), "net=L1 after R1 plug"), (("IR4", "C"), "net=L1 after R1 plug")],
    ),
    (
        "septic/docs/engineering/lakeside-float-wiring.md",
        "Panel jumpers connect H to L at IR1, IR2 and IR4",
        "lakeside",
        [(("IR1", "H"), ("IR1", "L")), (("IR2", "H"), ("IR2", "L")), (("IR4", "H"), ("IR4", "L"))],
    ),
    (
        "septic/docs/engineering/monitor-schematic/README.md",
        "R4:8 fused control L1 and IR4 NC common pumping permission",
        "lakeside",
        [(("R4", "8"), "net=IN6"), (("IR4", "NC"), "net=IN8")],
    ),
    (
        "septic/docs/requirements/requirements.md",
        "fused L1 at R4:8",
        "lakeside",
        [(("R4", "8"), "net=IN6")],
    ),
    (
        "septic/docs/engineering/panel-monitor-interconnect.md",
        "IN6 at R4:8",
        "lakeside",
        [(("R4", "8"), "net=IN6")],
    ),
    (
        "septic/docs/sources/field-troubleshooting/LK-LEAD-NO-RUN.md",
        "Time_Delay_Relay socket **7** (neutral), red on **2** (timer supply)",
        "lakeside",
        [(("Time_Delay_Relay", "7"), "net=NEUT"), (("Time_Delay_Relay", "2"), "net=IN2")],
    ),
    (
        "septic/docs/sources/field-troubleshooting/LK-LEAD-NO-RUN.md",
        "**ARP43S pin 8 (A) or 7 (B)** to its **pin 6 (neutral)**",
        "lakeside",
        [
            (("Alternating_Relay", "8"), ("Alternating_Relay", "LA")),
            (("Alternating_Relay", "7"), ("Alternating_Relay", "LB")),
            (("Alternating_Relay", "6"), "net=NEUT"),
        ],
    ),
    (
        "septic/docs/sources/field-troubleshooting/LK-R1-FEED.md",
        "| R1 socket 6 | Nominal 120 VAC with fused control power on",
        "lakeside",
        [(("R1", "6"), "net=IN6")],
    ),
    (
        "septic/docs/sources/field-troubleshooting/LK-R1-FEED.md",
        "| R1 socket 8 | Nominal 120 VAC with pin 6 live and bridge installed",
        "lakeside",
        [(("R1", "8"), "net=L1 after R1 plug")],
    ),
    (
        "septic/docs/sources/field-troubleshooting/SF-AUTO-NO-PERMISSION.md",
        "Black on **R1 socket 7** (IN.COM1)",
        "sandfilter",
        [(("R1", "7"), "net=IN.COM1")],
    ),
    (
        "septic/docs/sources/field-troubleshooting/SF-AUTO-NO-PERMISSION.md",
        "| R1 **6** (IN2) |",
        "sandfilter",
        [(("R1", "6"), "net=IN2")],
    ),
    (
        "septic/docs/sources/field-troubleshooting/SF-AUTO-NO-PERMISSION.md",
        "Check the R2 NC path 1–4 and the connection to R1 2.",
        "sandfilter",
        [(("R2", "4"), ("R1", "2")), (("R2", "1"), "net=IN1")],
    ),
    (
        "septic/docs/sources/field-troubleshooting/SF-AUTO-NO-PERMISSION.md",
        "| R1 **8** and then R3 **6** |",
        "sandfilter",
        [(("R1", "8"), "net=IN8"), (("R3", "6"), "net=IN3")],
    ),
    (
        "septic/docs/sources/field-troubleshooting/SF-AUTO-NO-PERMISSION.md",
        "**Time_Delay_Relay 2 to 7** (timer input) and **3 to 7** (timed output)",
        "sandfilter",
        [
            (("Time_Delay_Relay", "2"), "net=IN4"),
            (("Time_Delay_Relay", "3"), "net=IN9"),
            (("Time_Delay_Relay", "7"), "net=IN.COM1"),
        ],
    ),
    (
        "septic/docs/sources/field-troubleshooting/SF-RUN-NO-FLOW.md",
        "Contactor1 or 2 **1L1 to 3L2**",
        "sandfilter",
        [
            (("Contactor1", "1L1"), "net=L2M"),
            (("Contactor1", "3L2"), "net=L1M"),
            (("Contactor2", "1L1"), "net=L2M"),
            (("Contactor2", "3L2"), "net=L1M"),
        ],
    ),
    (
        "septic/docs/sources/field-troubleshooting/SF-RUN-NO-FLOW.md",
        "Matching MS1 or 2 **T1 (2) to T3 (6)**",
        "sandfilter",
        [
            (("MS1", "2"), ("MS1", "T1")),
            (("MS1", "6"), ("MS1", "T3")),
            (("MS2", "2"), ("MS2", "T1")),
            (("MS2", "6"), ("MS2", "T3")),
        ],
    ),
]


def resolve(station, end):
    if isinstance(end, str):
        return label(station, end.removeprefix("net="))
    ref, pin, *value = end
    return net(station, ref, pin, value=value[0] if value else None)


class FieldDocumentTerminalTests(unittest.TestCase):
    def test_quoted_claims_match_the_drawing(self):
        for document, quote, station, pairs in CLAIMS:
            with self.subTest(document=document, quote=quote):
                text = (REPO / document).read_text(encoding="utf-8")
                self.assertIn(
                    quote,
                    text,
                    "Wording changed; review the claim against KiCad and update this test",
                )
                for left, right in pairs:
                    self.assertEqual(
                        resolve(station, left), resolve(station, right), f"{left} and {right}"
                    )

    # The comparison can fail: a wrong claim resolves to a different net.
    def test_wrong_claim_is_detected(self):
        self.assertNotEqual(resolve("lakeside", ("R4", "8")), resolve("lakeside", "net=IN8"))
        self.assertNotEqual(
            resolve("sandfilter", ("R1", "6")), resolve("sandfilter", "net=IN.COM1")
        )


if __name__ == "__main__":
    unittest.main()
