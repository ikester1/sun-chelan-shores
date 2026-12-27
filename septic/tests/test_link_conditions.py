"""Simulator-only shared percentage, independent per-part effects and clean startup."""

import copy
import json
from pathlib import Path
import tempfile
import unittest
from tests.private_station import Clock
from unittest.mock import patch
from core.configuration import load
from targets.simulator import adapter
from targets.simulator.exchange_view import (
    set_conditions,
    packet_history,
    traffic,
)


class LinkConditionTests(unittest.TestCase):
    # Exercise real corruption and delayed arrival at the external HTTP submission boundary.
    def test_independent_draws_cover_corrupt_delay_both_and_neither(self):
        from core.inter_monitor_protocol import encode, frame
        from targets.simulator.exchange_view import corrupt_text

        with tempfile.TemporaryDirectory(dir="/dev/shm") as temp:
            c = {
                "volatile_directory": temp,
                "station_number": "+12065550180",
                "simulator_peer_number": "+12065550181",
                "simulator_partner_port": 1,
            }

            class RNG:
                # Four parts exercise corrupt-only, delay-only, both, and neither.
                def __init__(self):
                    self.values = iter((0.1, 0.9, 0.9, 0.1, 0.1, 0.1, 0.9, 0.9))

                # Draw independently for each enabled effect on each part.
                def random(self):
                    return next(self.values)

            clock = Clock(origin=1800000000)
            set_conditions(c, False, True, 21, 50)
            transport = adapter.Transport(c, RNG())
            wires = [
                encode(f"{index + 1:012X}", {"kind": "event", "text": str(index)})[0]
                for index in range(4)
            ]
            received = []

            # Stand in for the remote HTTP endpoint; transport delivery remains real.
            def accept(request, timeout):
                received.append(json.loads(request.data)["message"])
                return response

            with (
                patch.object(adapter, "create_clock", return_value=clock),
                patch("urllib.request.urlopen", side_effect=accept) as http,
            ):
                response = http.return_value
                response.__enter__.return_value.status = 202
                for wire in wires:
                    transport.send(c["simulator_peer_number"], wire, 0)
                self.assertEqual(received, [corrupt_text(wires[0]), wires[3]])
                clock.t = 20
                self.assertFalse(adapter.deliver_due())
                clock.t = 21
                self.assertTrue(adapter.deliver_due())
                self.assertEqual(
                    received, [corrupt_text(wires[0]), wires[3], wires[1], corrupt_text(wires[2])]
                )
                self.assertFalse(adapter.deliver_due())
                # Corruption reaches the receiver as invalid framing, rather than a metadata flag.
                for actual, original in ((received[0], wires[0]), (received[3], wires[2])):
                    self.assertNotEqual(actual, original)
                    with self.assertRaises(ValueError):
                        frame(actual)

    # Zero percent leaves effects configured but delivers each part immediately and unchanged.
    def test_zero_percent_keeps_enabled_effects_without_affecting_parts(self):
        from core.inter_monitor_protocol import encode

        with tempfile.TemporaryDirectory(dir="/dev/shm") as temp:
            c = {
                "volatile_directory": temp,
                "station_number": "+12065550180",
                "simulator_peer_number": "+12065550181",
                "simulator_partner_port": 1,
            }
            settings = set_conditions(c, False, True, 45, 0)
            self.assertTrue(settings["corrupt"])
            transport = adapter.Transport(c)
            wire = encode("000000000001", {"kind": "event", "text": "Unchanged"})[0]
            with patch("urllib.request.urlopen") as http:
                http.return_value.__enter__.return_value.status = 202
                transport.send(c["simulator_peer_number"], wire, 0)
                self.assertEqual(json.loads(http.call_args.args[0].data)["message"], wire)
                self.assertEqual(http.call_count, 1)
                self.assertFalse(adapter.deliver_due())

    # Delay/corruption settings apply independently per SMS part, without blocking the caller.
    def test_delayed_parts_and_counts(self):
        with tempfile.TemporaryDirectory() as root:
            config = load("targets/simulator/config.json")
            config["volatile_directory"] = root
            config.update(station_number="2065550101", simulator_peer_number="2065550102")
            peerconfig = copy.deepcopy(config)
            peerconfig["volatile_directory"] = str(Path(root) / "peer")
            Path(peerconfig["volatile_directory"]).mkdir()
            received = []

            class Peer:
                c = peerconfig
                installed = True

                # Exercise the same incoming boundary without invoking a real monitor.
                def submit(self, sender, message):
                    received.append(message)

            clock = Clock(origin=1800000000)
            with (
                patch.dict(adapter.IN_PROCESS, {"2065550102": Peer()}, clear=True),
                patch.object(adapter, "PAIR_CLOCK", clock),
                patch.object(adapter, "create_clock", return_value=clock),
            ):
                self.addCleanup(adapter._DELAYED.clear)
                set_conditions(config, False, False, 45, 100)
                transport = adapter.Transport(config)
                self.assertEqual(transport.send("2065550102", "ONE PART", 0), "TEST_ONLY")
                self.assertFalse(adapter.deliver_due())
                self.assertEqual(received, [])
                pending = packet_history(config)["records"][0]
                self.assertEqual(pending["outcome"], "Delayed")
                self.assertNotIn("delivered_at", pending)
                set_conditions(config, False, False, 0, 0)
                transport.send("2065550102", "SECOND PART", 0)
                self.assertEqual(received, ["SECOND PART"])
                clock.t = 45
                self.assertTrue(adapter.deliver_due())
                self.assertEqual(received, ["SECOND PART", "ONE PART"])
                history = packet_history(config)
                self.assertFalse(history["discarded"])
                first, second = history["records"]
                self.assertEqual((first["message"], first["outcome"]), ("ONE PART", "Sent"))
                self.assertEqual(first["delivered_at"], first["time"] + 45)
                self.assertEqual(second["message"], "SECOND PART")
                self.assertEqual(traffic(config)["sent"], 2)
                self.assertEqual(traffic(peerconfig)["received"], 2)

    # Standalone HTTP delivery follows the same queued-part contract as paired hosting.
    def test_delayed_standalone_http_and_nonpeer_exclusion(self):
        from unittest.mock import MagicMock

        with tempfile.TemporaryDirectory() as root:
            c = load("targets/simulator/config.json")
            c.update(
                volatile_directory=root,
                station_number="2065550101",
                simulator_peer_number="2065550102",
                simulator_partner_port=49321,
            )
            clock = Clock(origin=1800000000)

            response = MagicMock()
            response.__enter__.return_value.status = 202
            with (
                patch.dict(adapter.IN_PROCESS, {}, clear=True),
                patch.object(adapter, "create_clock", return_value=clock),
                patch("urllib.request.urlopen", return_value=response) as opened,
            ):
                self.addCleanup(adapter._DELAYED.clear)
                set_conditions(c, False, False, 45, 100)
                t = adapter.Transport(c)
                t.send("2065550102", "ONE PART", 0)
                opened.assert_not_called()
                t.send("2065550109", "PERSONAL TEXT", 0)
                self.assertEqual(len(adapter._DELAYED), 1)
                clock.t = 45
                adapter.deliver_due()
                opened.assert_called_once()
                self.assertEqual(
                    opened.call_args.args[0].full_url, "http://127.0.0.1:49321/api/sms/message"
                )
                self.assertEqual(traffic(c)["sent"], 1)
                self.assertEqual(traffic(c)["phones_sent"], 1)
