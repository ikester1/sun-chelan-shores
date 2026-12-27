"""Simulator diagnostics are observations, never a new operational dependency."""

import json
import tempfile
import unittest
from unittest.mock import patch
from core.station_link import packets
from targets.simulator.adapter import Transport
from targets.simulator.exchange_view import (
    set_direction,
    direction_state,
    observe_packet,
    packet_history,
    grouped_history,
)

A, B = "+12065550180", "+12065550181"


class ExchangeViewTests(unittest.TestCase):
    # Use private RAM files; no test contacts either live simulator.
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(dir="/dev/shm")
        self.addCleanup(self.folder.cleanup)
        self.config = {
            "volatile_directory": self.folder.name,
            "station_number": A,
            "simulator_peer_number": B,
            "simulator_partner_port": 12345,
        }

    # Both directional faults preserve ordinary cellphone transport.
    def test_faults_apply_only_to_inter_monitor_messages(self):
        wire = packets("000000123456", {"kind": "pair_offer", "tx": "123456ABCDEF"})[0]
        transport = Transport(self.config)
        with patch("urllib.request.urlopen") as request:
            request.return_value.__enter__.return_value.status = 200
            set_direction(self.config, "blocked")
            self.assertEqual(transport.send(B, wire, 0), "TEST_ONLY")
            request.assert_not_called()
            self.assertEqual(transport.send("+12065550101", "hello", 0), "TEST_ONLY")
            request.assert_not_called()
            set_direction(self.config, "corrupted")
            transport.send(B, wire, 0)
            damaged = json.loads(request.call_args.args[0].data)["message"]
            self.assertNotEqual(damaged, wire)
            self.assertEqual(damaged[12:], wire[12:])
            set_direction(self.config, "working")
            transport.send(B, wire, 0)
            self.assertEqual(json.loads(request.call_args.args[0].data)["message"], wire)
        self.assertEqual(
            [r["outcome"] for r in packet_history(self.config)["records"]],
            ["Blocked", "Corrupted", "Sent"],
        )

    # Viewer write failures cannot turn an accepted transport operation into failure.
    def test_observation_failure_is_non_operational(self):
        with patch(
            "targets.simulator.exchange_view.write_text_report",
            side_effect=OSError("storage error"),
        ):
            observe_packet(self.config, B, "wire", "Sent")
        self.assertEqual(packet_history(self.config)["records"], [])
        with self.assertRaises(ValueError):
            set_direction(self.config, "invented")
        self.assertEqual(direction_state(self.config), "working")

    # Preserve transport failures for the common retry queue to handle.
    def test_transport_timeout_is_not_hidden_by_viewer(self):
        with patch("urllib.request.urlopen", side_effect=TimeoutError("no reply")):
            with self.assertRaises(TimeoutError):
                Transport(self.config).send(B, packets("000000123456", {"kind": "status"})[0], 0)
        self.assertEqual(packet_history(self.config)["records"][0]["outcome"], "Send failed")

    # Request/reply references group round trips, while unrelated PING rounds stay separate.
    def test_existing_wire_ids_group_requests_and_replies(self):
        views = []
        for number, name, color in ((A, "Lakeside", "lake"), (B, "Sand Filter", "sand")):
            views.append(
                {
                    "number": number,
                    "name": name,
                    "color": color,
                    "state": "working",
                    "events": [],
                    "history": {"records": [], "discarded": False},
                }
            )

        # Append bounded packet observations as the simulator transport would.
        def add(i, identifier, payload):
            for text in packets(identifier, payload):
                views[i]["history"]["records"].append(
                    {"time": 10 + i, "message": text, "recipient": (B, A)[i], "outcome": "Sent"}
                )

        add(0, "000000111111", {"kind": "status"})
        add(1, "000000222222", {"kind": "ack", "reply": "000000111111"})
        add(0, "000000333333", {"kind": "status"})
        add(0, "000000444444", {"kind": "pair_offer", "tx": "AAAAAAAAAAAA"})
        add(1, "000000555555", {"kind": "pair_ready", "tx": "AAAAAAAAAAAA"})
        body = grouped_history(views)
        self.assertEqual(len(body["groups"]), 3)
        self.assertEqual(sorted(len(g["steps"]) for g in body["groups"]), [1, 2, 2])
        self.assertFalse(body["history_incomplete"])
        self.assertFalse(any(g["incomplete"] for g in body["groups"]))
        views[0]["history"]["records"] = views[0]["history"]["records"][1:]
        views[0]["history"]["discarded"] = True
        body = grouped_history(views)
        self.assertTrue(body["history_incomplete"])
        self.assertTrue(any(g["incomplete"] for g in body["groups"]))

    # A partial multipart transfer is displayed without inventing completion.
    def test_partial_history_and_invalid_encoding_are_safe(self):
        text = packets(
            "000000123456", {"kind": "status", "text": "".join(chr(i) for i in range(500))}
        )[0]
        view = {
            "number": A,
            "name": "Lakeside",
            "color": "lake",
            "state": "working",
            "events": [],
            "history": {
                "discarded": False,
                "records": [{"time": 0, "recipient": B, "message": text, "outcome": "Sent"}],
            },
        }
        self.assertTrue(grouped_history([view])["groups"][0]["incomplete"])
        view["history"]["records"][0]["message"] = "@A0000000000INVALID!"
        self.assertTrue(grouped_history([view])["groups"][0]["incomplete"])

    # A configured reciprocal pair stays visible across power loss, while a canceled attempt stops counting.
    def test_link_view_distinguishes_pairing_from_absence(self):
        from types import SimpleNamespace
        from targets.simulator.exchange_view import link_view

        def station(number, partner):
            engine = SimpleNamespace(
                pairing=SimpleNamespace(op=None),
                station_link=SimpleNamespace(active=True, number=partner),
            )
            return SimpleNamespace(
                c={"station_number": number},
                installed=True,
                engine=engine,
                link_before_power_cut=partner,
            )

        left, right = station(A, B), station(B, A)
        clock = SimpleNamespace(stations=[left, right], cancelled_pairing=None)
        with patch("targets.simulator.adapter.PAIR_CLOCK", clock):
            self.assertTrue(link_view()["available"])
            right.engine = None
            self.assertTrue(link_view()["available"])
            right.installed = False
            self.assertFalse(link_view()["available"])
            right = clock.stations[1] = station(B, A)
            right.engine.station_link.active = False
            self.assertFalse(link_view()["available"])
            right.engine.pairing.op = {"tx": "123456ABCDEF"}
            self.assertTrue(link_view()["available"])
            clock.cancelled_pairing = "123456ABCDEF"
            self.assertEqual(link_view(), {"available": False, "cancelled": "123456ABCDEF"})
