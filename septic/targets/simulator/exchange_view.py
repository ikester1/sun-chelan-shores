"""Simulator-only transport faults and bounded, observational exchange history.

No recorded event participates in monitor decisions. Lost history is never
interpreted as a failed transaction; grouping uses existing wire identifiers.
"""

import json
import time
import threading
import zlib
from pathlib import Path
from typing import TypedDict
from core.storage import write_text_report

_PacketRecord = dict[str, str | float | None]


class _PacketHistory(TypedDict):
    """One station's bounded diagnostic history, including delayed arrivals."""

    records: list[_PacketRecord]
    discarded: bool


HISTORY_LIMIT = 400
STATES = ("working", "blocked", "corrupted")
_memory: dict[str, _PacketHistory] = {}
_lock = threading.Lock()


# Keep station colors stable across both simulator hosts and all their pages.
def station_color(config):
    role = config.get("station_role")
    if role == "standalone":
        role = config.get("panel_profile")
    return "sand" if role == "sand_filter" else "lake"


# One percentage selects corruption and delay independently for each outgoing SMS part.
def direction_settings(config):
    path = Path(config["volatile_directory"]) / "exchange-conditions.json"
    try:
        body = json.loads(path.read_text())
        validate_conditions(
            body["blocked"], body["corrupt"], body["delay_seconds"], body["percent"]
        )
        return body
    except FileNotFoundError:
        return {"blocked": False, "corrupt": False, "delay_seconds": 0, "percent": 100}


# Reject invalid controls before storing a complete direction setting.
def validate_conditions(blocked, corrupt, delay_seconds, percent):
    if type(blocked) is not bool or type(corrupt) is not bool:
        raise ValueError("Choose Blocked and Corrupt on or off")
    if (
        any(type(v) not in (int, float) for v in (delay_seconds, percent))
        or not 0 <= delay_seconds <= 45
        or not 0 <= percent <= 100
    ):
        raise ValueError("Choose delay 0–45 seconds and messages 0–100 percent")


# Keep diagnostic state derived from effective conditions, never another stored fault state.
def direction_state(config):
    state = direction_settings(config)
    return (
        "blocked"
        if state["blocked"]
        else "corrupted"
        if state["corrupt"] and state["percent"] == 100
        else "working"
    )


# Change only this station's outgoing simulated inter-monitor path.
def set_conditions(config, blocked, corrupt=False, delay_seconds=0, percent=100):
    validate_conditions(blocked, corrupt, delay_seconds, percent)
    write_text_report(
        Path(config["volatile_directory"]) / "exchange-conditions.json",
        json.dumps(
            {
                "blocked": blocked,
                "corrupt": corrupt,
                "delay_seconds": delay_seconds,
                "percent": percent,
            }
        ),
        256,
    )
    return direction_settings(config)


# Deterministic endpoint controls use the same four-field condition set.
def set_direction(config, state):
    if state not in STATES:
        raise ValueError("Choose Working, Blocked, or Corrupted")
    set_conditions(config, state == "blocked", state == "corrupted")
    return {"state": state}


# Maintain simulator-only cumulative counts and real-time activity flashes.
def traffic(config, received=False, increment=False, phones=False):
    path = Path(config["volatile_directory"]) / "link-traffic.json"
    with _lock:
        try:
            body = json.loads(path.read_text())
        except FileNotFoundError:
            body = {"sent": 0, "received": 0, "sent_at": 0, "received_at": 0}
        if increment:
            key = "phones_sent" if phones else "received" if received else "sent"
            body[key] = body.get(key, 0) + 1
            body[key + "_at"] = time.time()
            write_text_report(path, json.dumps(body), 1024)
        return body


# Return bounded diagnostic data; unavailable history cannot affect delivery.
def packet_history(config):
    try:
        key = str(Path(config["volatile_directory"]).resolve())
        if key in _memory:
            return _memory[key]
        path = Path(config["volatile_directory"]) / "exchange-history.json"
        if path.stat().st_size > 262144:
            return {"records": [], "discarded": True}
        body = json.loads(path.read_text())
        if not isinstance(body, dict) or not isinstance(body.get("records"), list):
            return {"records": [], "discarded": True}
        return body
    except (OSError, ValueError):
        return {"records": [], "discarded": False}


# Observe attempts without allowing diagnostics, files or counters to drive delivery.
def observe_packet(
    config: dict,
    recipient: str,
    message: str,
    outcome: str,
    error: str | None = None,
    count: bool = True,
) -> None:
    try:
        from targets.simulator.adapter import create_clock, IN_PROCESS

        stamp = create_clock(config).time()
        record: _PacketRecord = {
            "time": stamp,
            "source": config.get("station_number", ""),
            "monitor": config.get("system_name", "Monitor"),
            "color": station_color(config),
            "recipient": recipient,
            "message": message,
            "outcome": outcome,
            "error": error,
        }
        if count:
            traffic(config, increment=True)
        with _lock:
            history = packet_history(config)
            pending = (
                next(
                    (
                        item
                        for item in history["records"]
                        if item.get("outcome") == "Delayed"
                        and item.get("recipient") == recipient
                        and item.get("message") == message
                    ),
                    None,
                )
                if not count
                else None
            )
            if pending is not None:
                pending.update(outcome=outcome, error=error, delivered_at=stamp)
                records = history["records"]
            else:
                records = (history["records"] + [record])[-HISTORY_LIMIT:]
            updated: _PacketHistory = {
                "records": records,
                "discarded": bool(history.get("discarded"))
                or len(history["records"]) >= HISTORY_LIMIT,
            }
            if IN_PROCESS:
                _memory[str(Path(config["volatile_directory"]).resolve())] = updated
            else:
                write_text_report(
                    Path(config["volatile_directory"]) / "exchange-history.json",
                    json.dumps(updated),
                    262144,
                )
    except Exception:
        pass


# Describe both directional controls without depending on operational pairing.
def local_view(engine):
    return {
        "name": engine.c.get("system_name", "Monitor"),
        "number": engine.c.get("station_number", ""),
        "installed": getattr(engine, "installed", True),
        "color": station_color(engine.c),
        "state": direction_state(engine.c),
        "history": packet_history(engine.c),
        "events": engine.recent("events"),
        "conditions": direction_settings(engine.c),
        "traffic": traffic(engine.c),
    }


# Inspect an exact wire copy with the production validator, never operational state.
def inspect_text(text):
    from core.inter_monitor_protocol import frame

    result = {"text": text, "characters": len(text), "septets": len(text), "valid": False}
    try:
        part = frame(text)
        result.update(
            valid=True,
            schema=part["schema"],
            transfer=part["id"],
            transfer_wire=text[2:6],
            part=part["index"] + 1,
            count=part["count"],
            checksum=part["checksum"],
        )
    except (ValueError, TypeError) as exc:
        result["error"] = str(exc)
        # Damaged checks can leave readable header fields; mark them explicitly unverified.
        if isinstance(text, str) and text.startswith("@") and 12 < len(text) <= 160:
            try:
                from core.inter_monitor_protocol import check

                part = frame(text[:10] + check(text[:10] + text[12:]) + text[12:])
                result.update(
                    schema=part["schema"],
                    transfer=part["id"],
                    part=part["index"] + 1,
                    count=part["count"],
                    header_unverified=True,
                )
            except (ValueError, TypeError):
                pass
    return result


# Reassemble an observational copy with the same bounded codec as installed monitors.
def decode_transfer(identifier, parts):
    from core.inter_monitor_protocol import frame, assemble

    transfer = None
    for record in parts:
        part = frame(record["message"])
        if part["id"] != identifier:
            raise ValueError("Conflicting transfer identity")
        if transfer is None:
            transfer = {**part, "parts": {}}
        if part["schema"] != transfer["schema"] or part["count"] != transfer["count"]:
            raise ValueError("Conflicting transfer schema/count")
        old = transfer["parts"].get(part["index"])
        if old is not None and old != part["chunk"]:
            raise ValueError("Conflicting duplicate frame")
        transfer["parts"][part["index"]] = part["chunk"]
    if transfer is None or len(transfer["parts"]) != transfer["count"]:
        return None
    return assemble(identifier, transfer)


# Reconstruct groups only from existing transfer, reply, and pairing identifiers.
def grouped_history(views):
    transfers = {}
    for view in views:
        for record in view["history"]["records"]:
            try:
                text = record["message"]
                if not text.startswith(("@",)):
                    continue
                from core.inter_monitor_protocol import frame

                try:
                    identifier = frame(text)["id"]
                except (ValueError, TypeError):
                    # Retain malformed transmissions for inspection without trusting their headers.
                    identifier = "invalid:" + str(record["time"]) + ":" + str(len(transfers))
                key = (view["number"], identifier)
                entry = transfers.setdefault(
                    key,
                    {
                        "id": identifier,
                        "monitor": view["name"],
                        "source": view["number"],
                        "recipient": record["recipient"],
                        "color": view["color"],
                        "records": [],
                    },
                )
                entry["records"].append(record)
            except (KeyError, ValueError, TypeError):
                continue
    names = {v["number"]: v["name"] for v in views}
    groups = {}
    for transfer in transfers.values():
        records = transfer["records"]
        try:
            payload = decode_transfer(transfer["id"], records)
        except (ValueError, KeyError, TypeError, zlib.error, RecursionError, OverflowError) as exc:
            payload = None
            transfer["decode_error"] = str(exc)
        transfer["payload"] = payload
    for transfer in transfers.values():
        payload = transfer["payload"] or {}
        tx = payload.get("tx")
        reply = payload.get("reply")
        # Scope identifiers by endpoint as well as ID; random ID collisions cannot merge stations.
        group_key = (
            ("pair", tx)
            if isinstance(tx, str)
            else (transfer["recipient"], reply)
            if isinstance(reply, str)
            else (transfer["source"], transfer["id"])
        )
        records = transfer["records"]
        latest = max(r["time"] for r in records)
        group = groups.setdefault(
            group_key,
            {
                "id": str(group_key),
                "time": latest,
                "title": (
                    "Pairing · " + tx
                    if isinstance(tx, str)
                    else "Round trip · " + str(reply or transfer["id"])
                ),
                "color": transfer["color"],
                "steps": [],
                "incomplete": False,
                "direction": transfer["monitor"]
                + " → "
                + names.get(transfer["recipient"], "Other station"),
            },
        )
        kind = payload.get("kind", "Partial transfer")
        caption = kind.replace("pair_", "").replace("_", " ").capitalize()
        outcomes = list(dict.fromkeys(r["outcome"] for r in records))
        group["steps"].append(
            {
                "time": min(r["time"] for r in records),
                "monitor": transfer["monitor"],
                "color": transfer["color"],
                "transmissions": [
                    {
                        **inspect_text(r["message"]),
                        **(
                            {"valid": False, "error": transfer["decode_error"]}
                            if r["message"].startswith("SM2:")
                            and "checksum" in transfer.get("decode_error", "").lower()
                            else {}
                        ),
                    }
                    for r in records
                ],
                "decoded": transfer["payload"],
                "detail": caption
                + " · "
                + ", ".join(outcomes)
                + " · "
                + str(len(records))
                + " packet attempts",
            }
        )
        group["time"] = max(group["time"], latest)
        group["incomplete"] |= not payload
        if reply and (transfer["recipient"], reply) not in transfers:
            group["incomplete"] = True
    # High-level events remain independent unless their actual packet identity is available.
    events = [
        {**e, "monitor": v["name"], "color": v["color"]}
        for v in views
        for e in v["events"]
        if e["kind"] in ("monitor_exchange", "pairing")
    ]
    events.sort(key=lambda e: e["time"], reverse=True)
    for group in groups.values():
        group["steps"].sort(key=lambda s: s["time"])
    return {
        "groups": sorted(groups.values(), key=lambda g: g["time"], reverse=True)[:400],
        "events": events[:400],
        "history_incomplete": any(v["history"].get("discarded") for v in views),
        "capacity": HISTORY_LIMIT,
        "directions": [
            {
                **{k: v[k] for k in ("name", "number", "color", "state")},
                "installed": v.get("installed", True),
                "conditions": v.get(
                    "conditions",
                    {
                        "blocked": v["state"] == "blocked",
                        "corrupt": v["state"] == "corrupted",
                        "delay_seconds": 0,
                        "percent": 100,
                    },
                ),
                "traffic": v.get("traffic", {}),
            }
            for v in views
        ],
    }


# Show an established reciprocal pair even when one engine loses power.
def link_view():
    from targets.simulator.adapter import PAIR_CLOCK

    stations = getattr(PAIR_CLOCK, "stations", ())
    review = getattr(PAIR_CLOCK, "cancelled_pairing", None)
    if len(stations) != 2 or not all(station.installed for station in stations):
        return {"available": False, "cancelled": review}
    engines = [station.engine for station in stations]
    operations = [engine.pairing.op for engine in engines if engine is not None]
    pairing = any(op is not None and op["tx"] != review for op in operations)
    numbers = [station.c.get("station_number") for station in stations]
    partners = [
        station.link_before_power_cut
        if engine is None
        else engine.station_link.number
        if engine.station_link.active
        else None
        for station, engine in zip(stations, engines)
    ]
    return {
        "available": pairing or bool(all(numbers) and partners == numbers[::-1]),
        "cancelled": review,
    }


# Retain one canceled transaction as a bounded, read-only snapshot for this run.
def pairing_review(transaction, stations):
    views = [
        {
            "name": station.c.get("system_name", "Monitor"),
            "number": station.c.get("station_number", ""),
            "color": station_color(station.c),
            "state": "working",
            "history": packet_history(station.c),
            "events": [],
        }
        for station in stations
    ]
    groups = grouped_history(views)
    identifier = str(("pair", transaction))
    return {
        "groups": [group for group in groups["groups"] if group["id"] == identifier],
        "events": [],
        "directions": groups["directions"],
        "history_incomplete": groups["history_incomplete"],
    }


# Damage only integrity metadata so either wire schema exercises rejection/recovery.
def corrupt_text(text):
    if text.startswith("@") and len(text) > 12:
        return text[:10] + ("0" if text[10] != "0" else "1") + text[11:]
    return text
