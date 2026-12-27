"""Shared bounded wire codec; schema codes never change meaning or get reused."""

import json
import zlib
from core.software_version import PROTOCOL_VERSION

# All symbols cost one GSM septet and survive the documented uppercase SMS hook.
ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ!#$%&()*+,-./:;<>?@_"
BASE = len(ALPHABET)
KINDS = (
    "status",
    "ack",
    "event",
    "list",
    "pair_offer",
    "pair_ready",
    "pair_confirmed",
    "pair_list",
    "pair_staged",
    "pair_activate",
    "pair_activated",
    "pair_finish",
    "pair_finished",
    "pair_abort",
    "pair_busy",
    "pair_error",
    "pair_prepare_change",
    "pair_change_ready",
    "pair_apply_change",
    "pair_changed",
    "pair_detach",
    "pair_detached",
    "pair_resume_request",
    "list_recovery_request",
    "list_recovery_reply",
)
CODES = {kind: "ABCDEFGHIJKLMNOPQRSTUVWXYZ"[i] for i, kind in enumerate(KINDS)}
CODES["monitor_setup"] = "0"
SUPPORTED = "".join(CODES.values())
MAX_PARTS = 192
HEADER = 12
CHUNK = 160 - HEADER
WIRE_VERSION = PROTOCOL_VERSION
STATUS_FIELDS = (
    "quality",
    "monitor_mode",
    "pumps",
    "alarms",
    "last_abnormal",
    "input_age_seconds",
    "generated_at",
    "high_water_condition",
    "pump_off",
    "unexpected_messages",
    "pending_problems",
    "signal_word",
    "notice_info",
    "totals_lost",
    "well_signal",
    "texts_off",
    "episode",
    "input_episode",
    "storage_episode",
)
WATER_FIELDS = (
    "active",
    "observed_seconds",
    "started_at",
    "start_observed",
    "observation_interrupted",
    "relief",
)
PUMP_FIELDS = ("running", "last_seen_running", "last_run_time_uncertain")
SIGNAL_FIELDS = (
    "high_water",
    "lag_output",
    "lead_request",
    "stop_supply",
    "redundant_off_float",
    "control_power_ok",
    "auto_supply",
    "s1_request",
    "s2_request",
    "panel_alarm",
)
QUALITY = ("good", "unknown", "stale", "inspection", "stopped")
MODES = (None, "NORMAL", "TEST", "OFF", "SETTLING", "PLUMBER")
WARNINGS = (
    "high_water",
    "lag_float",
    "float_sequence",
    "pump_response_mismatch",
    "input_communication_failure",
    "frequent_lag_float",
    "pump1_long_run",
    "pump2_long_run",
    "counter_snapshot_failure",
    "control_power_failure",
    "redundant_off_low_level",
    "pumping_recovery",
    "panel_alarm",
    "automatic_supply_failure",
    "lag_check",
    "maintenance_pump1",
    "maintenance_pump2",
    "pump_cycling",
    "pump1_idle",
    "pump2_idle",
)


# Use stable small enum values; retain an unrecognized code as unavailable/warning.
def enum_value(values, value):
    return values.index(value) if value in values else value


# Interpret future enum values conservatively without indexing outside the registry.
def enum_name(values, value, unknown):
    return values[value] if type(value) is int and 0 <= value < len(values) else unknown


# Whole-second transmission precision reduces size without changing saved meters.
def seconds(value):
    return int(value) if type(value) in (int, float) else value


# Encode an integer without case-sensitive symbols or padding characters.
def number(value, width=0):
    if type(value) is not int or value < 0:
        raise ValueError("Invalid unsigned wire number")
    out = ""
    while value:
        value, digit = divmod(value, BASE)
        out = ALPHABET[digit] + out
    out = (out or "0").rjust(width, "0")
    if width and len(out) > width:
        raise ValueError("Wire number exceeds field")
    return out


# Reject symbols outside the exact shared alphabet.
def integer(text):
    if not text:
        raise ValueError("Missing wire number")
    value = 0
    for char in text:
        value = value * BASE + ALPHABET.index(char)
    return value


# Keep two order-sensitive running sums over the complete transmitted frame.
def check(text):
    first = second = 0
    for char in text:
        first = (first + ALPHABET.index(char)) % BASE
        second = (second + first) % BASE
    return ALPHABET[first] + ALPHABET[second]


# Remove positional placeholders at the tail without changing existing positions.
def trim(values):
    while values and values[-1] is None:
        values.pop()
    return values


# Map a fixed schema to positions; added trailing values are safely ignored.
def fields(keys, values):
    if not isinstance(values, list):
        raise ValueError("Expected positional schema")
    return {key: values[i] for i, key in enumerate(keys) if i < len(values)}


# Encode only numeric/code data in the frequent septic snapshot.
def pack_status(status):
    if not isinstance(status, dict):
        return status
    s = dict(status)
    s["quality"] = enum_value(QUALITY, s.get("quality"))
    s["monitor_mode"] = enum_value(MODES, s.get("monitor_mode"))
    for key in ("generated_at", "input_age_seconds"):
        s[key] = seconds(s.get(key))
    s["pumps"] = [
        trim([seconds(s.get("pumps", {}).get(p, {}).get(k)) for k in PUMP_FIELDS])
        for p in ("pump1", "pump2")
    ]
    for pump, values in zip(("pump1", "pump2"), s["pumps"]):
        source = status.get("pumps", {}).get(pump, {})
        seen = source.get("last_seen_running")
        if seen is not None:
            values.extend([None] * (len(PUMP_FIELDS) - len(values)))
            values[1] = (
                seconds(status["generated_at"] - seen) if seen <= status["generated_at"] else None
            )
        if len(values) > 2:
            values[2] = (
                1
                if source.get("last_run_time_uncertain")
                or seen is not None
                and seen > status["generated_at"]
                else None
            )
        trim(values)
    signals = status.get("inputs") or {}
    known = up = 0
    for i, key in enumerate(SIGNAL_FIELDS):
        if type(signals.get(key)) is bool:
            known |= 1 << i
            if signals[key]:
                up |= 1 << i
    s["signal_word"] = (known << len(SIGNAL_FIELDS)) | up if known else None
    s["notice_info"] = [
        trim([enum_value(WARNINGS, name), alarm["since"]])
        for name, alarm in s.get("alarms", {}).items()
        if isinstance(alarm, dict) and alarm.get("notified") and "since" in alarm
    ] or None
    s["alarms"] = [enum_value(WARNINGS, name) for name in s.get("alarms", {})]
    last = s.get("last_abnormal")
    if last:
        s["last_abnormal"] = [
            enum_value(WARNINGS, last.get("name")),
            seconds(last.get("detected_at")),
            seconds(last.get("cleared_at")),
        ]
    condition = s.get("high_water_condition")
    if condition:
        s["high_water_condition"] = trim([condition.get(k) for k in WATER_FIELDS])
    s["pump_off"] = (
        sum(
            (1 if mode == "off" else 2 if mode == "unknown" else 0) << (2 * i)
            for i, p in enumerate(("pump1", "pump2"))
            for mode in (s.get("pump_modes", {}).get(p),)
        )
        or None
    )
    s["totals_lost"] = True if (s.get("counter_snapshot") or {}).get("totals_incomplete") else None
    return trim([s.get(k) for k in STATUS_FIELDS])


def _water_observation(values: list) -> dict:
    """Absence of the source qualification can never establish permission."""
    condition = fields(WATER_FIELDS, values)
    flag = condition.get("relief")
    if flag is not None and type(flag) is not bool:
        raise ValueError("Invalid High Water clearance")
    return condition


# Recreate readable history locally; unknown warnings never imply healthy operation.
def unpack_status(values):
    if values is None:
        return None
    s = fields(STATUS_FIELDS, values)
    for key in ("episode", "input_episode", "storage_episode"):
        if key in s and s[key] is not None and (type(s[key]) is not int or not 0 <= s[key] < 2**63):
            raise ValueError("Invalid observation episode")
    if s.get("well_signal") not in (None, "active", "ended", "unknown"):
        raise ValueError("Invalid well signal")
    s["quality"] = enum_name(QUALITY, s.get("quality"), "unknown")
    s["monitor_mode"] = enum_name(MODES, s.get("monitor_mode"), None)
    pumps = s.get("pumps", [])
    if not isinstance(pumps, list) or len(pumps) != 2:
        raise ValueError("Invalid pump schema")
    s["pumps"] = {
        p: fields(PUMP_FIELDS, value) for p, value in (("pump1", pumps[0]), ("pump2", pumps[1]))
    }
    for pump in s["pumps"].values():
        age = pump.get("last_seen_running")
        if age is not None:
            if type(age) is not int or age < 0:
                raise ValueError("Invalid last-running age")
            pump["last_seen_running"] = s["generated_at"] - age
        uncertain = pump.get("last_run_time_uncertain")
        if uncertain is not None and (type(uncertain) is not int or uncertain not in (0, 1)):
            raise ValueError("Invalid last-running uncertainty")
        pump["last_run_time_uncertain"] = bool(uncertain)
    word = s.pop("signal_word", None)
    if word is not None:
        width = len(SIGNAL_FIELDS)
        if type(word) is not int or not 0 <= word < 1 << (2 * width):
            raise ValueError("Invalid signal word")
        known, up = word >> width, word & ((1 << width) - 1)
        if up & ~known:
            raise ValueError("Unknown signal marked active")
        s["inputs"] = {
            key: bool(up & (1 << i)) for i, key in enumerate(SIGNAL_FIELDS) if known & (1 << i)
        }
    off = s.pop("pump_off", None)
    if off is not None:
        if (
            type(off) is not int
            or not 0 <= off <= 10
            or any((off >> (2 * i)) & 3 == 3 for i in (0, 1))
        ):
            raise ValueError("Invalid pump switch flags")
        s["pump_modes"] = {
            p: ("off" if value == 1 else "unknown")
            for i, p in enumerate(("pump1", "pump2"))
            for value in ((off >> (2 * i)) & 3,)
            if value
        }
    if s.pop("totals_lost", False) is True:
        s["counter_snapshot"] = {"totals_incomplete": True}
    codes = s.get("alarms")
    if not isinstance(codes, list):
        raise ValueError("Missing or invalid warning list")
    s["alarms"] = {enum_name(WARNINGS, code, "unknown_warning"): {} for code in codes}
    info = s.pop("notice_info", None)
    if info is not None:
        import math
        from core.subscriptions import subscriber_name

        if not isinstance(info, list) or len(info) > len(WARNINGS):
            raise ValueError("Invalid notice metadata")
        seen = set()
        for row in info:
            if not isinstance(row, list) or not 2 <= len(row) <= 3:
                raise ValueError("Invalid notice row")
            name = enum_name(WARNINGS, row[0], "unknown_warning")
            since = row[1]
            if (
                name not in s["alarms"]
                or name in seen
                or type(since) not in (int, float)
                or not math.isfinite(since)
                or since < 0
            ):
                raise ValueError("Invalid notice identity")
            seen.add(name)
            s["alarms"][name].update(since=since, notified=True)
            if len(row) == 3:
                subscriber_name(row[2], legacy=True)
    condition = s.get("high_water_condition")
    if condition:
        s["high_water_condition"] = _water_observation(condition)
    last = s.get("last_abnormal")
    if last:
        last = fields(("name", "detected_at", "cleared_at"), last)
        last["name"] = enum_name(WARNINGS, last.get("name"), "unknown_warning")
        s["last_abnormal"] = last
    return s


# Reduce frequent exchanges to stable positional schemas; keep management data exact.
def pack(payload):
    kind = payload["kind"]
    if kind == "event":
        return trim(
            [
                WIRE_VERSION,
                payload.get("order"),
                payload.get("text"),
                payload.get("audience"),
                payload.get("critical"),
                payload.get("notice_key"),
                payload.get("purpose"),
                pack_status(payload.get("status")),
                payload.get("claim", 0),
            ]
        )
    if kind in ("status", "ack"):
        return trim(
            [
                WIRE_VERSION,
                payload.get("reply"),
                payload.get("operation"),
                pack_status(payload.get("status")),
                payload.get("revision"),
                payload.get("diagnostic_only"),
                payload.get("order"),
                payload.get("text"),
                payload.get("result"),
                payload.get("interval"),
                payload.get("visit"),
            ]
        )
    if kind == "list":
        records = payload.get("records", {})
        return [
            WIRE_VERSION,
            list(records),
            [
                [r["name"], int(bool(r["periodic_status"])) | (2 if r.get("administrator") else 0)]
                for r in records.values()
            ],
            payload.get("revision"),
            payload.get("previous_revision"),
        ]
    if kind == "monitor_setup" and payload.get("action") in (
        "identity_sync",
        "identity_ack",
        "identity_request",
        "identity_reply",
    ):
        from core.identity_recovery import ACTIONS
        from core.configuration import IDENTITY_FIELDS

        identity = payload.get("identity")
        peer = payload.get("peer_identity")
        return trim(
            [
                WIRE_VERSION,
                ACTIONS.index(payload["action"]),
                payload["tx"],
                payload["pair"],
                payload.get("revision"),
                [identity[k] for k in IDENTITY_FIELDS] if identity else None,
                payload.get("need_pair"),
                payload.get("need_peer"),
                [peer[k] for k in IDENTITY_FIELDS] if peer else None,
            ]
        )
    return {**{k: v for k, v in payload.items() if k != "kind"}, "_v": WIRE_VERSION}


# Decode only the identified schema, with explicit unavailable optional information.
def unpack(code, values):
    kind = next((k for k, v in CODES.items() if v == code), None)
    if kind is None:
        raise ValueError("Unsupported message schema")
    if kind in ("status", "ack", "event"):
        schema = (
            (
                "protocol",
                "order",
                "text",
                "audience",
                "critical",
                "notice_key",
                "purpose",
                "status",
                "claim",
            )
            if kind == "event"
            else (
                "protocol",
                "reply",
                "operation",
                "status",
                "revision",
                "diagnostic_only",
                "order",
                "text",
                "result",
                "interval",
                "visit",
            )
        )
        p = fields(schema, values)
        if type(p.get("protocol")) is not int or p["protocol"] != WIRE_VERSION:
            raise ValueError("Unsupported protocol revision")
        p = {k: v for k, v in p.items() if v is not None}
        if "status" in p:
            p["status"] = unpack_status(p["status"])
        return {"kind": kind, **p}
    if kind == "list":
        if not isinstance(values, list) or len(values) < 4:
            raise ValueError("Incomplete list schema")
        if type(values[0]) is not int or values[0] != WIRE_VERSION:
            raise ValueError("Unsupported protocol revision")
        numbers, records, revision = values[1:4]
        if len(numbers) != len(records) or len(set(numbers)) != len(numbers):
            raise ValueError("Invalid list positions")
        result = {}
        for i, n in enumerate(numbers):
            r = records[i]
            if (
                not isinstance(r, list)
                or len(r) != 2
                or type(r[1]) is not int
                or not 0 <= r[1] <= 3
            ):
                raise ValueError("Invalid phone preferences")
            result[n] = {
                "name": r[0],
                "periodic_status": bool(r[1] & 1),
                "administrator": bool(r[1] & 2),
            }
        return {
            "kind": kind,
            "records": result,
            "revision": revision,
            "previous_revision": values[4] if len(values) > 4 else None,
        }
    if kind == "monitor_setup" and isinstance(values, list):
        from core.identity_recovery import ACTIONS
        from core.configuration import IDENTITY_FIELDS

        p = fields(
            (
                "protocol",
                "action",
                "tx",
                "pair",
                "revision",
                "identity",
                "need_pair",
                "need_peer",
                "peer_identity",
            ),
            values,
        )
        if (
            p.get("protocol") != WIRE_VERSION
            or type(p.get("action")) is not int
            or not 0 <= p["action"] < len(ACTIONS)
        ):
            raise ValueError("Invalid identity schema")
        p["action"] = ACTIONS[p["action"]]
        for name in ("identity", "peer_identity"):
            if p.get(name) is not None:
                p[name] = fields(IDENTITY_FIELDS, p[name])
        p.pop("protocol")
        return {"kind": kind, **{k: v for k, v in p.items() if v is not None}}
    if not isinstance(values, dict):
        raise ValueError("Invalid management schema")
    if type(values.get("_v")) is not int or values["_v"] != WIRE_VERSION:
        raise ValueError("Unsupported protocol revision")
    return {**{k: v for k, v in values.items() if k != "_v"}, "kind": kind}


# Encode complete logical messages into independently valid hook-safe SMS frames.
def encode(identifier, payload, compact=False, sign=None):
    raw = json.dumps(
        pack(payload), separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode()
    if len(raw) > 32768:
        raise ValueError("Partner payload is too large")
    compressed = zlib.compress(raw)
    if not 0 <= int(identifier, 16) < BASE**4:
        raise ValueError("Transfer ID exceeds four characters")
    code = CODES[payload["kind"]]
    tag = sign(code, raw) if sign else None
    envelope = b"\x02" + tag + compressed if tag else b"\x01" + compressed
    body = number(int.from_bytes(envelope, "big"))
    chunks = [body[i : i + CHUNK] for i in range(0, len(body), CHUNK)]
    if len(chunks) > MAX_PARTS:
        raise ValueError("Partner transfer has too many parts")
    frames = []
    for i, chunk in enumerate(chunks):
        head = "@" + code + number(int(identifier, 16), 4) + number(i, 2) + number(len(chunks), 2)
        # Check covers header and chunk; its fixed position is excluded from itself.
        frames.append(head + check(head + chunk) + chunk)
    return frames


# Validate frame integrity and return one uniform reassembly description.
def frame(text):
    if not isinstance(text, str) or len(text) > 160:
        raise ValueError("Invalid frame length")
    if text.startswith("@"):
        if len(text) <= HEADER or text[1] not in SUPPORTED or any(c not in ALPHABET for c in text):
            raise ValueError("Unsupported or invalid compact frame")
        head, checksum, chunk = text[:10], text[10:12], text[12:]
        if check(head + chunk) != checksum:
            raise ValueError("Invalid frame checksum")
        value = integer(text[2:6])
        if value >= BASE**4:
            raise ValueError("Invalid transfer identity")
        identifier, index, count = "%012X" % value, integer(text[6:8]), integer(text[8:10])
        code = text[1]
    else:
        raise ValueError("Unsupported message format")
    if not 1 <= count <= MAX_PARTS or not 0 <= index < count or not chunk:
        raise ValueError("Invalid transfer part")
    return {
        "id": identifier,
        "index": index,
        "count": count,
        "schema": code,
        "checksum": checksum,
        "chunk": chunk,
    }


# Bound decompression and validate the logical message before operational dispatch.
def assemble(identifier, transfer, verify=None):
    body = "".join(transfer["parts"][i] for i in range(transfer["count"]))
    value = integer(body)
    compressed = value.to_bytes((value.bit_length() + 7) // 8, "big")
    if compressed.startswith(b"\x02") and verify is not None:
        tag, compressed = compressed[1:17], compressed[17:]
    elif compressed.startswith(b"\x01"):
        tag, compressed = None, compressed[1:]
    else:
        raise ValueError("Invalid binary envelope")
    decoder = zlib.decompressobj()
    raw = decoder.decompress(compressed, 32769)
    if len(raw) > 32768 or not decoder.eof or decoder.unused_data:
        raise ValueError("Invalid or oversized partner payload")
    value = json.loads(raw)
    try:
        payload = unpack(transfer["schema"], value)
    except (IndexError, AttributeError) as exc:
        raise ValueError("Malformed message schema") from exc
    if not isinstance(payload, dict):
        raise ValueError("Invalid partner message")
    if verify is not None:
        verify(transfer["schema"], raw, tag, payload)
    return payload
