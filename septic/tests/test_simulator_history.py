"""Private capped history, frame integrity and random transport boundaries."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from core.clocks import SystemClock
from targets.simulator import exchange_view
from targets.simulator.adapter import Transport
from core.inter_monitor_protocol import encode


class SimulatorHistoryTests(unittest.TestCase):
    # Keep all observational files separate from live simulator records.
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(dir="/dev/shm")
        self.addCleanup(self.folder.cleanup)
        self.c = {
            "volatile_directory": self.folder.name,
            "station_number": "+12065550180",
            "system_name": "Lake",
            "subscriptions_file": self.folder.name + "/phones",
            "simulator_peer_number": "+12065550181",
        }

    # Each individual send draws afresh; endpoints are exact and blocked sends never arrive.
    def test_probability_and_attempt_counts(self):
        class RNG:
            # Produce repeatable draws independent of process-global randomness.
            def __init__(self):
                self.values = iter((0.1, 0.9, 0.1, 0.1))

            # Expose the same random boundary as the production simulator transport.
            def random(self):
                return next(self.values)

        sent = []

        class Peer:
            c = {"volatile_directory": self.folder.name + "/peer"}
            installed = True

            # Record the actual hook-limited text, never decoded synthetic state.
            def submit(self, sender, message):
                sent.append(message)

        from targets.simulator import adapter

        Path(Peer.c["volatile_directory"]).mkdir()
        with (
            patch.dict(adapter.IN_PROCESS, {self.c["simulator_peer_number"]: Peer()}),
            patch.object(adapter, "PAIR_CLOCK", SystemClock()),
        ):
            transport = Transport(self.c, RNG())
            wire = encode("000000123456", {"kind": "status"}, compact=True)[0]
            exchange_view.set_conditions(self.c, False, True, percent=50)
            transport.send(self.c["simulator_peer_number"], wire, 1)
            transport.send(self.c["simulator_peer_number"], wire, 1)
            self.assertNotEqual(sent[0], wire)
            self.assertEqual(sent[1], wire)
            exchange_view.set_conditions(self.c, True, False)
            transport.send(self.c["simulator_peer_number"], wire, 1)
            self.assertEqual(len(sent), 2)
            exchange_view.set_conditions(self.c, False, True)
            transport.send(self.c["simulator_peer_number"], wire, 1)
            self.assertNotEqual(sent[-1], wire)
            self.assertEqual(exchange_view.traffic(self.c)["sent"], 4)
            self.assertEqual(exchange_view.traffic(Peer.c)["received"], 3)
            transport.send("+12065550101", "STATUS reply", 1)
            counts = exchange_view.traffic(self.c)
            self.assertEqual(counts["phones_sent"], 1)
            self.assertEqual(counts["sent"], 4)
            self.assertEqual(exchange_view.traffic(Peer.c)["received"], 3)
            Path(self.folder.name + "/diagnostic-overrides.json").write_text(
                '{"sms_send_error":"failure"}'
            )
            with self.assertRaises(RuntimeError):
                transport.send("+12065550101", "reply", 1)
            self.assertEqual(exchange_view.traffic(self.c)["phones_sent"], 1)
        self.assertEqual(len(exchange_view.packet_history(self.c)["records"]), 4)
