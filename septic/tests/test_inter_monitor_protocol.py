"""Dense wire schemas, old/new interoperability and failure-before-mutation checks."""

import copy
import random
import string
import unittest
from unittest.mock import patch
from core.inter_monitor_protocol import BASE, ALPHABET, CODES, encode, frame, assemble, pack, unpack
from tests.station_fixture import StationPair


# Assemble frames in any arrival order through the shared standalone codec.
def decode(frames):
    pieces = [frame(text) for text in frames]
    transfer = {**pieces[0], "parts": {p["index"]: p["chunk"] for p in pieces}}
    return assemble(pieces[0]["id"], transfer)


class CompactProtocolTests(StationPair):
    # Reuse private real engines without adding imported test cases to discovery.
    def setUp(self):

        # Keep wire-size fixtures reproducible: wall-clock bytes affect compression.
        wall = patch("time.time", return_value=1000)
        wall.start()
        self.addCleanup(wall.stop)
        super().setUp()
        self.identifier = "0000001234AB"

    # Legacy names never become assignments, and malformed trip evidence cannot pass as ended.
    def test_optional_well_signal_and_legacy_notice(self):
        from core.inter_monitor_protocol import STATUS_FIELDS, pack_status, unpack_status

        state = self.a.snapshot()
        state["alarms"] = {"high_water": {"since": 1000, "notified": True, "handled_by": "Pat"}}
        packed = pack_status(state)
        notice = packed[STATUS_FIELDS.index("notice_info")][0]
        self.assertEqual(len(notice), 2)
        notice.append("Pat")
        old = unpack_status(packed)
        self.assertNotIn("handled_by", old["alarms"]["high_water"])
        self.assertIsNone(old.get("well_signal"))
        for signal in ("active", "ended", "unknown"):
            fields = pack_status(dict(state, well_signal=signal))
            self.assertEqual(unpack_status(fields)["well_signal"], signal)
        fields[STATUS_FIELDS.index("well_signal")] = "restored"
        with self.assertRaises(ValueError):
            unpack_status(fields)

    def test_relief_requires_explicit_qualified_peer_observation(self):
        """An older snapshot, missing flag or nonboolean cannot relax STOP."""
        from core.inter_monitor_protocol import STATUS_FIELDS, pack_status, unpack_status
        from core.homeowner_status import status_advice

        state = self.a.station_link.status_payload()
        state.update(
            alarms={"high_water": {}},
            quality="good",
            input_age_seconds=0,
            inputs={
                "high_water": False,
                "s2_request": False,
                "control_power_ok": True,
                "auto_supply": True,
            },
            high_water_condition={"active": False, "relief": True},
        )
        fields = pack_status(state)
        self.assertEqual(status_advice(unpack_status(fields)), "gradual")
        water = fields[STATUS_FIELDS.index("high_water_condition")]
        water[-1] = 1
        with self.assertRaises(ValueError):
            unpack_status(fields)
        water.pop()
        self.assertEqual(status_advice(unpack_status(fields)), "stop")

    # A quiet current status fits one GSM segment with dense uppercase-safe symbols.
    def test_status_budget_and_hook_alphabet(self):
        message = {"kind": "status", **self.a.station_link.exchange()}
        frames = encode(self.identifier, message, True)
        self.assertEqual(len(frames), 1)
        self.assertLessEqual(len(frames[0]), 160)
        self.assertEqual(len(ALPHABET), 56)
        from targets.simulator.adapter import prepare_incoming_sms

        self.assertEqual(prepare_incoming_sms(frames[0], {})["message"], frames[0])
        restored = decode(frames)
        self.assertFalse(restored["status"]["pumps"]["pump1"]["running"])
        self.assertNotIn("sysinfo", restored)
        self.assertNotIn("schemas", restored)
        self.assertNotIn("starts", restored["status"]["pumps"]["pump1"])

    # A supported schema preserves warning identity and generates descriptions locally.
    def test_warning_and_history_round_trip(self):
        self.a.step({"ok": False, "error": "missing"}, 1001, 1001)
        self.a.step({"ok": False, "error": "missing"}, 1031, 1031)
        message = {"kind": "status", **self.a.station_link.exchange()}
        result = decode(encode(self.identifier, message, True))
        self.assertIn("input_communication_failure", result["status"]["alarms"])
        self.assertNotIn("description", str(pack(message)))
        self.assertIn("name", result["status"]["last_abnormal"])
        self.assertNotIn("description", result["status"]["last_abnormal"])

    # Unknown optional trailing positions are ignored; unknown warning codes remain warnings.
    def test_future_optional_data_and_warning_code(self):
        message = {"kind": "status", **self.a.station_link.exchange()}
        values = pack(message)
        values[3][3] = [999]
        values.append({"future_optional": 42})
        restored = unpack(CODES["status"], values)
        self.assertIn("unknown_warning", restored["status"]["alarms"])
        self.assertEqual(restored["status"]["quality"], "good")
        with self.assertRaises(ValueError):
            unpack("?", values)
        values[3][3] = False
        with self.assertRaises(ValueError):
            unpack(CODES["status"], values)
        self.assertEqual(
            unpack(CODES["pair_offer"], {"_v": 1, "kind": "pair_finish"})["kind"], "pair_offer"
        )

    # Optional integrity windows survive new peers and are ignored safely by older schemas.

    # New OFF/evidence tails preserve old positions; older decoders ignore optional additions.

    # A checksum failure and an unsupported schema have different integrity/health meanings.
    def test_damage_and_unsupported_remain_distinct(self):
        from targets.simulator.exchange_view import corrupt_text

        self.connect()
        peer = self.b.c["station_number"]
        wire = encode(self.identifier, {"kind": "status", **self.b.station_link.exchange()}, True)[
            0
        ]
        self.mono.return_value += 1
        self.a.receive_sms(peer, corrupt_text(wire))
        self.assertEqual(self.a.station_link.statistics.snapshot()["today"]["corrupt"], 1)
        self.assertIn("corrupt msgs", self.a.station_link.link_line())
        self.mono.return_value += 1
        self.a.receive_sms(peer, "@?" + wire[2:])
        self.assertIn("unsupported msgs", self.a.station_link.link_line())
        self.assertEqual(self.a.station_link.statistics.snapshot()["today"]["corrupt"], 1)
        self.mono.return_value += 1
        self.a.station_link.ping(None)
        self.flush()
        self.assertIn("working", self.a.station_link.link_line())
        self.assertIn("unsupported msgs 1 second ago", self.a.station_link.link_line())
        self.assertTrue(self.a.station_link.snapshot()["corruption_lines"])

    # Every individual transmitted-symbol substitution is rejected by syntax or checksum.
    def test_single_symbol_damage_is_rejected(self):
        text = encode(self.identifier, {"kind": "status", **self.a.station_link.exchange()}, True)[
            0
        ]
        for i, char in enumerate(text):
            replacement = "0" if char != "0" else "1"
            with self.subTest(position=i), self.assertRaises(ValueError):
                frame(text[:i] + replacement + text[i + 1 :])

    # Full directories remain exact after out-of-order multipart assembly.
    def test_full_directory_and_bounds(self):
        rng = random.Random(42)
        records = {
            "+1206%07d" % i: {
                "name": "".join(rng.choice(string.ascii_letters) for _ in range(40)),
                "periodic_status": bool(i % 2),
                "administrator": i == 0,
            }
            for i in range(100)
        }
        message = {
            "kind": "list",
            "records": records,
            "revision": "0" * 16,
            "previous_revision": "1" * 16,
        }
        frames = encode(self.identifier, message, True)
        self.assertTrue(1 < len(frames) <= 192)
        self.assertTrue(all(len(text) <= 160 for text in frames))
        self.assertEqual(decode(list(reversed(frames)))["records"], records)
        with self.assertRaises(ValueError):
            encode(self.identifier, {"kind": "event", "text": "x" * 40000}, True)

    # The current framing exchanges status and rejects corrupted packets without mutating it.
    def test_pair_status_exchange_and_corruption_cannot_mutate(self):
        self.connect()
        self.a.station_link.start("status", self.a.station_link.exchange())
        self.assertTrue(any(r[2]["message"].startswith("@") for r in self.a.messages.pending))
        self.flush()
        before = copy.deepcopy(self.b.station_link.remote)
        from targets.simulator.exchange_view import corrupt_text

        for text in encode(
            self.identifier, {"kind": "status", **self.a.station_link.exchange()}, True
        ):
            self.b.receive_sms(self.a.c["station_number"], corrupt_text(text))
        self.assertEqual(self.b.station_link.remote, before)
        self.assertGreater(self.b.anomaly_summary()["invalid"]["count"], 0)

    # The current schema preserves panel-alarm identity without a development fallback.
    def test_panel_alarm_identity_survives_current_schema_round_trip(self):
        message = {"kind": "status", **self.a.station_link.exchange()}
        message["status"]["alarms"]["panel_alarm"] = {}
        received = decode(encode(self.identifier, message))
        self.assertIn("panel_alarm", received["status"]["alarms"])
        self.assertNotIn("unknown_warning", received["status"]["alarms"])

    def test_protocol_revision_and_explicit_session_order(self):
        message = {"kind": "status", **self.a.station_link.exchange()}
        message["order"] = [3, 9]
        message["status"]["unexpected_messages"] = 7
        values = pack(message)
        restored = unpack("A", values)
        self.assertEqual(restored["order"], [3, 9])
        self.assertEqual(restored["status"]["unexpected_messages"], 7)
        values[0] = 99
        with self.assertRaisesRegex(ValueError, "protocol revision"):
            unpack("A", values)

    # A missing or malformed claim cannot silently become a regular subscriber notice.
    def test_relay_claim_schema(self):
        event = {
            "kind": "event",
            "audience": "subscribers",
            "status": self.b.station_link.status_payload(),
            "order": [0, 1],
            "claim": ["water", "normal", 0],
        }
        self.assertEqual(unpack("C", pack(event))["claim"], event["claim"])
        limit = dict(event, claim="limit")
        self.assertEqual(decode(encode(self.identifier, limit))["claim"], "limit")
        for invalid in (dict(limit, status=None), dict(limit, audience="administrators")):
            with self.assertRaises(ValueError):
                self.a.homeowner.relay_guard(invalid)
        for claim in (
            None,
            True,
            "unknown",
            ["water"],
            ["invalid", "normal", 0],
            ["monitor", "normal", 0],
            ["water", "normal", -1],
        ):
            with self.assertRaises(ValueError):
                self.a.homeowner.relay_guard(dict(event, claim=claim))
        with self.assertRaises(ValueError):
            self.a.homeowner.relay_guard(unpack("C", pack(event)[:-1]))

    # Keep the ordinary handoff and diagnostic exchanges within their SMS budgets.
    def test_literal_notice_and_request_reply_budgets(self):
        from core.sms_text import HIGH_FELL

        self.b.station_link.notification(
            HIGH_FELL, True, {"names": ["high_water"], "phase": "high_fell"}
        )
        message = next(reversed(self.b.station_link.pending.values()))["payload"]
        frames = encode(self.identifier, message)
        result = decode(frames)
        self.assertIn(HIGH_FELL, result["text"])
        self.assertEqual(result["status"]["quality"], "good")
        self.assertNotIn("alarm_event", result)
        self.assertLessEqual(len(frames), 3)
        query = encode(self.identifier, {"kind": "status", "operation": "sysinfo"})
        self.assertEqual(len(query), 1)
        from core.system_information import local_sysinfo

        answer = encode(
            self.identifier,
            {
                "kind": "ack",
                "reply": self.identifier,
                "operation": "sysinfo",
                "text": local_sysinfo(self.b),
            },
        )
        self.assertLessEqual(len(answer), 15)
        self.assertTrue(all(len(part) <= 160 for part in frames + query + answer))


class TransferIdentityTests(unittest.TestCase):
    # Four fixed ID symbols leave a twelve-character total header.
    def test_short_wire_id_and_overflow(self):
        wire = encode("000000123456", {"kind": "event", "text": "hello"}, True)[0]
        self.assertEqual(frame(wire)["id"], "000000123456")
        self.assertEqual(len(wire[2:6]), 4)
        with self.assertRaises(ValueError):
            encode("%012X" % (BASE**4), {"kind": "event"}, True)

    # A wrapping session sequence skips IDs still belonging to in-flight work.
    def test_id_wrap_and_active_collision(self):
        from core.station_link import StationLink
        from types import SimpleNamespace
        import threading

        owner = SimpleNamespace(
            e=SimpleNamespace(lock=threading.RLock()),
            next_transfer_id=BASE**4 - 1,
            pending={"000000000000": {}},
            completed={},
        )
        self.assertEqual(StationLink.transfer_id(owner), "000000000001")
        self.assertEqual(StationLink.transfer_id(owner), "000000000002")
