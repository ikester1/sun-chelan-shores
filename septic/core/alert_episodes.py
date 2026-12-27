"""Bounded reboot continuity for notifications; never restore old readings as fresh."""

import copy
import json
import math
import threading
from pathlib import Path
from core.counter_snapshots import checksum
from core.sms_text import ALARM_TEXT, IDLE_PUMP_ALARMS

STORAGE_EPISODE = "storage_recovery"


# Pump and common-panel warnings share the local high-water notification cover.
def pump_warning(name):
    return name.startswith(("pump1_", "pump2_")) or name in (
        "pump_response_mismatch",
        "pumping_recovery",
        "pump_cycling",
        "lag_float",
        "lag_check",
        "frequent_lag_float",
        "dose_activity_missing",
        "automatic_supply_failure",
        "panel_alarm",
    )


class AlertEpisodes:
    """One checksummed record, written by existing I/O workers after submission."""

    # Restore only a complete, plausible record; uncertainty favors a new alert.
    def __init__(self, config, storage, clock, enabled=True):
        self.path = (
            Path(
                config.get(
                    "counter_snapshot_directory",
                    str(Path(config["volatile_directory"]) / "counter-snapshots"),
                )
            ).expanduser()
            / "alert-episodes.json"
        )
        self.storage, self.clock, self.enabled = storage, clock, enabled
        self.identity = [config.get("station_role"), config.get("panel_profile")]
        self.lock, self.writer = threading.Lock(), threading.Lock()
        self.records, self.versions = {}, {}
        self.send_failure = {"latest_report": None, "last_notice": None}
        self.dirty = False
        self.error = None
        self.retry_at = 0
        if not enabled:
            return
        try:
            with self.path.open("rb") as stream:
                raw = stream.read(16385)
            if len(raw) > 16384:
                raise ValueError("Oversized alert record")
            record = json.loads(raw)
            payload = record["payload"]
            now = clock.time()
            if (
                set(record) != {"payload", "crc32"}
                or not {"version", "saved_at", "alarms", "identity"} <= set(payload)
                or set(payload) - {"version", "saved_at", "alarms", "identity", "send_failure"}
                or payload["version"] not in (1, 2)
                or checksum(payload) != record["crc32"]
                or payload["identity"] != self.identity
                or not 946684800 <= payload["saved_at"] <= now <= 253402300799
            ):
                raise ValueError("Uncertain alert record or clock")
            alarms = payload["alarms"]
            if not isinstance(alarms, dict) or len(alarms) > len(ALARM_TEXT) + 1:
                raise ValueError("Invalid alert list")
            for name, alarm in alarms.items():
                if not isinstance(alarm, dict):
                    raise ValueError("Invalid alert record")
                evidence = alarm.get("evidence")
                if (
                    name not in (*ALARM_TEXT, STORAGE_EPISODE)
                    or not {
                        "since",
                        "last_notice",
                        "reminders_sent",
                        "next_reminder_at",
                        "notified",
                        "evidence",
                    }
                    <= set(alarm)
                    or set(alarm)
                    - {
                        "since",
                        "last_notice",
                        "reminders_sent",
                        "next_reminder_at",
                        "notified",
                        "evidence",
                        "handled_by",
                        "repeat_count",
                        "repeat_signature",
                    }
                    or (
                        evidence is not None
                        and (
                            not isinstance(evidence, list)
                            or len(evidence) != 2
                            or type(evidence[0]) is not int
                            or evidence[0] not in (0, 1, 2)
                            or type(evidence[1]) is not int
                            or evidence[1] not in (0, 1, 2)
                        )
                    )
                    or type(alarm["notified"]) is not bool
                    or type(alarm["reminders_sent"]) is not int
                    or not 0 <= alarm["reminders_sent"] < 2**31
                    or any(
                        type(alarm[k]) not in (int, float)
                        or not math.isfinite(alarm[k])
                        or not 0 <= alarm[k] <= 253402300799
                        for k in ("since", "last_notice", "next_reminder_at")
                    )
                    or alarm["since"] > payload["saved_at"]
                    or alarm["last_notice"] > payload["saved_at"]
                    or alarm["next_reminder_at"]
                    > payload["saved_at"]
                    + max(
                        14400,
                        *config["reminders"]["critical_intervals_seconds"],
                        *config["reminders"]["warning_intervals_seconds"],
                    )
                ):
                    raise ValueError("Invalid alert timing")
                handler = alarm.pop("handled_by", None)  # Discard legacy coordination metadata.
                if handler is not None:
                    from core.subscriptions import subscriber_name

                    subscriber_name(handler, legacy=True)
                signature = alarm.get("repeat_signature")
                if signature is not None and (
                    not isinstance(signature, str)
                    or len(signature) != 16
                    or any(c not in "0123456789abcdef" for c in signature)
                ):
                    raise ValueError("Invalid reminder signature")
                if (
                    type(alarm.get("repeat_count", 0)) is not int
                    or not 0 <= alarm.get("repeat_count", 0) <= 3
                ):
                    raise ValueError("Invalid reminder repeat count")
            notice = payload.get("send_failure", self.send_failure)
            if (
                not isinstance(notice, dict)
                or set(notice) != {"latest_report", "last_notice"}
                or any(
                    value is not None
                    and (
                        type(value) not in (int, float)
                        or not math.isfinite(value)
                        or not 0 <= value <= payload["saved_at"]
                    )
                    for value in notice.values()
                )
            ):
                raise ValueError("Invalid administrator notice timing")
            self.send_failure = dict(notice)
            # Earlier builds saved the active motor as [2, motor] under the demand warning.
            evidence = alarms.get("pumping_recovery", {}).get("evidence")
            if evidence in ([2, 1], [2, 2]):
                alarms[IDLE_PUMP_ALARMS[2 - evidence[1]]] = alarms.pop("pumping_recovery")
                self.dirty = True
            self.records = alarms
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError) as exc:
            self.error = str(exc)[:256]

    # Translate saved deadlines to this boot's monotonic clock, without catch-up lists.
    def restored(self):
        now, mono = self.clock.time(), self.clock.monotonic()
        # High water can rebase its cadence from fresh evidence; retain its actual overdue interval.
        return {
            name: {
                **alarm,
                "resumed": True,
                "next_reminder_mono": mono
                + (
                    alarm["next_reminder_at"] - now
                    if name == "high_water"
                    else max(0, alarm["next_reminder_at"] - now)
                ),
                "past_description": "Earlier warning; current readings are being checked.",
            }
            for name, alarm in self.records.items()
            if name != STORAGE_EPISODE
        }

    def reported(self, name: str, alarm: dict) -> bool:
        """Distinguish actual submission or acknowledged handoff from queue admission."""
        with self.lock:
            record = self.records.get(name, {})
            return record.get("since") == alarm["since"] and bool(record.get("notified"))

    def close(self, names: list[str]) -> None:
        """Retire these episodes now and invalidate any outstanding submission callback."""
        self.receipt(names, "clear", {})()

    def resume(self, name: str, alarms: dict) -> None:
        """Carry a reported warning across an interruption too brief to announce."""
        alarms[name]["notified"] = True
        self.receipt([name], "raise", alarms)()

    # Capture a transition; a later transition invalidates an older queued callback.
    def receipt(self, names, phase, alarms):
        with self.lock:
            updates = {}
            for name in names:
                if name not in (*ALARM_TEXT, STORAGE_EPISODE):
                    continue
                version = self.versions.get(name, 0) + 1
                self.versions[name] = version
                alarm = alarms.get(name)
                value = (
                    {
                        k: alarm[k]
                        for k in (
                            "since",
                            "last_notice",
                            "reminders_sent",
                            "next_reminder_at",
                            "notified",
                            "evidence",
                        )
                    }
                    | {k: alarm[k] for k in ("repeat_count", "repeat_signature") if k in alarm}
                    if phase != "clear" and alarm
                    else None
                )
                updates[name] = (version, value)

        # Confirm queue ownership/submission, never handset receipt.
        def confirm():
            with self.lock:
                for name, (version, value) in updates.items():
                    if self.versions.get(name) != version or self.records.get(name) == value:
                        continue
                    if value is None:
                        del self.records[name]
                    else:
                        self.records[name] = copy.deepcopy(value)
                    self.dirty = True

        return confirm

    # Under the engine lock, keep a pending receipt's evidence current without
    # confirming it. Only an already submitted episode may change on disk.
    def update_evidence(self, name, alarm, evidence):
        with self.lock:
            if alarm["evidence"] is None:
                alarm["evidence"] = evidence
            else:
                alarm["evidence"][:] = evidence
            record = self.records.get(name)
            if record and record["since"] == alarm["since"]:
                record["evidence"] = list(evidence)
                self.dirty = True

    # Flush off the input thread; a failed save leaves reboot suppression uncertain.
    def flush(self):
        if not self.enabled:
            return
        with self.writer:
            if not self.enabled:
                return
            with self.lock:
                if not self.dirty or self.clock.monotonic() < self.retry_at:
                    return
                payload = {
                    "version": 2,
                    "identity": self.identity,
                    "saved_at": self.clock.time(),
                    "alarms": copy.deepcopy(self.records),
                    "send_failure": dict(self.send_failure),
                }
                self.dirty = False
            try:
                text = (
                    json.dumps(
                        {"payload": payload, "crc32": checksum(payload)},
                        separators=(",", ":"),
                        allow_nan=False,
                    )
                    + "\n"
                )
                if len(text.encode()) > 16384:
                    raise ValueError("Oversized alert record")
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self.storage.replace_durable(self.path, text)
                self.error = None
            except (OSError, ValueError) as exc:
                # An older valid receipt must not masquerade as the failed update.
                try:
                    self.path.unlink(missing_ok=True)
                except OSError:
                    pass  # A wholly failed filesystem cannot promise durable invalidation.
                with self.lock:
                    self.dirty = True
                    self.retry_at = self.clock.monotonic() + 60
                self.error = str(exc)[:256]
