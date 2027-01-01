"""Two-monitor status, notification handoff and one-way phone-list replication.

Single-word, numbered ASCII packets fit the firmware SMS hook without relying
on multipart reassembly. All traffic uses the ordinary bounded outgoing queue.
Sender-number checking is routing authorization, not cryptographic authentication;
cellular sender spoofing remains a hardware/deployment security consideration.
"""

from __future__ import annotations

import hashlib
import json
import math
import secrets
import zlib
from core import sms_text as wording
from core import request_progress
from collections import OrderedDict
from collections.abc import Callable
from functools import partial
from pathlib import Path
from core.subscriptions import phone_number, subscriber_name
from core.inter_monitor_protocol import BASE, SIGNAL_FIELDS
from core.sms_commands import is_problem_operation
from core.problem_details import PROBLEM_SECTION_BYTES, CLEAR_OPERATION


NOTICE_ACK_SECONDS = 60
STATUS_CLEAR_OPERATION = "status:clear"


# Encode a transfer with the current unreleased wire format.
def packets(identifier, payload):
    from core.inter_monitor_protocol import encode

    return encode(identifier, payload)


# Hash canonical records so no wall clock or persistent revision counter is needed.
def list_revision(records):
    normalized = {
        n: {
            "name": r["name"],
            "periodic_status": r["periodic_status"],
            "administrator": bool(r.get("administrator")),
        }
        for n, r in records.items()
    }
    return hashlib.sha256(
        json.dumps(normalized, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()[:16]


class StationLink:
    # Keep link state bounded in RAM; only the received subscription list is durable.
    def __init__(self, engine):
        self.e = engine
        self.clock = engine.clock
        self.config = engine.c.get("partner", {})
        self.enabled = bool(self.config.get("number"))
        self.number = phone_number(self.config["number"]) if self.enabled else None
        self.name = self.config.get("name", "Partner Monitor")
        self.role = engine.c.get("station_role", "standalone")
        self.service = self.config.get("service", "enabled" if self.enabled else "absent")
        self.ping_runs = {}
        self.last_ping_result = None
        self.started = self.clock.monotonic()
        self.next_check = self.started
        self.last_verified = self.last_verified_mono = None
        self.remote = None
        self.failed = False
        self.outage_notified = False
        self.outage_probe = None
        self.report_sequence = 0
        self.remote_order = None
        self.notice_check_at = float("-inf")
        self.last_admin_notice_mono = None
        self.relationship_generation = 0
        self.pending = {}
        self.incoming = {}
        self.completed = OrderedDict()
        self.remote_revision = None
        self.relay_orders = OrderedDict()
        self.report_requests = {}
        self.next_transfer_id = secrets.randbelow(BASE**4)
        self.last_list_attempt = 0
        self.last_list_sent = None
        self.last_error = None
        self.last_mode = None
        self.last_mode_report = 0
        from core.link_statistics import LinkStatistics

        self.statistics = LinkStatistics(
            self.clock, engine.c.get("display_timezone", "America/Los_Angeles")
        )
        self.last_no_reply = None
        self.last_invalid_mono = None
        self.last_invalid_kind = None

    # Participation is an administrative setting, not evidence of reachability.
    @property
    def active(self):
        return self.enabled and self.service == "enabled"

    # Add best-effort events to the existing bounded diagnostic ring.
    def trace(self, detail):
        try:
            self.e.event(self.clock.time(), "monitor_exchange", detail)
        except Exception:
            pass

    # Return only the compact septic information needed by the other station.
    def status_payload(self):
        s = self.e.snapshot()
        return {
            "episode": sum(self.e.alarm_generation.values()) or None,
            "storage_episode": self.e.storage_episode or None,
            "input_episode": self.e.alarm_generation.get("input_communication_failure") or None,
            "texts_off": s.get("texts_off") or None,
            "pump_modes": s.get("pump_modes", {}),
            "unexpected_messages": s.get("unexpected_messages", 0) or None,
            "quality": s["quality"],
            "monitor_mode": s.get("monitor_mode"),
            "pumps": {
                p: {
                    key: value
                    for key, value in fields.items()
                    if key in ("running", "last_seen_running", "last_run_time_uncertain")
                }
                for p, fields in s["pumps"].items()
            },
            "inputs": {
                key: value for key, value in (s.get("inputs") or {}).items() if key in SIGNAL_FIELDS
            },
            "alarms": {
                name: {k: a[k] for k in ("since", "notified") if k in a}
                for name, a in s["alarms"].items()
            },
            "last_abnormal": s.get("last_abnormal"),
            "counter_snapshot": {"totals_incomplete": True}
            if s.get("counter_snapshot", {}).get("totals_incomplete")
            else None,
            "high_water_condition": s.get("high_water_condition"),
            "well_signal": s.get("well_signal"),
            "pending_problems": bool(s.get("pending_problems")) or None,
            "input_age_seconds": max(0, s["input_age_seconds"])
            if s.get("input_age_seconds") is not None
            else None,
            "generated_at": s["generated_at"],
        }

    # Build a fresh exchange with the authoritative or replicated list fingerprint.
    def exchange(self):
        self.report_sequence += 1
        return {
            "status": self.status_payload(),
            "visit": self.e.visits.visit if self.e.visits.visit[0] else None,
            "order": [self.e.software_restarts, self.report_sequence],
            "revision": None
            if self.e.subscriptions.recovery_error
            else list_revision(self.e.subscriptions.cached_records()),
        }

    # Advance a random-start session counter; avoid active or recently completed IDs.
    def transfer_id(self):
        # Several workers allocate identifiers; the engine lock keeps each one unique.
        with self.e.lock:
            while True:
                self.next_transfer_id = (self.next_transfer_id + 1) % (BASE**4)
                identifier = "%012X" % self.next_transfer_id
                if identifier not in self.pending and identifier not in self.completed:
                    return identifier

    # Queue protocol texts without waiting for the modem or exposing them as commands.
    def emit(self, identifier, payload, priority=15, recipient=None, key=None, on_submitted=None):
        from core.inter_monitor_protocol import encode

        with self.e.lock:
            if payload.get("kind") == "ack" and "result" in payload:
                priority = -1  # Accept or refuse before starting the subscriber batch.
            item = self.pending.get(identifier, {})
            target = recipient or self.number
            setup = getattr(self.e, "monitor_setup", None)
            signer = setup.signer(identifier, target, payload, key) if setup else None
            frames = encode(identifier, payload, compact=True, sign=signer)
            # Publish complete frame metadata before the independent sender can select it.
            with self.e.messages.condition:
                for index, text in enumerate(frames):
                    record = self.e.queue_message(
                        self.clock.time(),
                        text,
                        target,
                        priority,
                        kind="partner",
                        on_submitted=on_submitted if index == len(frames) - 1 else None,
                        commit_guard=item.get("commit_guard"),
                        maintenance=(
                            payload["kind"] == "monitor_setup"
                            or (
                                self.e.c.get("target") == "advantech"
                                and not self.e.c.get("commissioning_enabled")
                                and not (setup and setup.out_of_service)
                                and (
                                    payload["kind"].startswith("pair_")
                                    or payload["kind"]
                                    in ("status", "status_reply", "list", "list_ack", "ack")
                                )
                            )
                            or bool(
                                setup
                                and setup.out_of_service
                                and signer
                                and payload["kind"].startswith("pair_")
                            )
                        ),
                    )
                    if payload["kind"] == "event" and record["status"] == "QUEUE_FULL":
                        self.e.messages.cancel("partner", transfer=identifier)
                        return False
                    record["_partner_transfer"] = identifier
                    if payload["kind"] != "monitor_setup" and not payload["kind"].startswith(
                        "pair_"
                    ):
                        record["_relationship_generation"] = self.relationship_generation
                    if payload["kind"] == "event":
                        record["_is_current"] = lambda: self.notice_current(identifier)
                        record["_prepare"] = lambda text=text: self.notice_frame(identifier, text)

    # Start a bounded reliable transfer; retries reuse its identity for deduplication.
    # Return the new identifier, or None, so callers never guess which entry was added.
    def start(self, kind, data=None, requester=None, ping=None, *, commit_guard=None):
        with self.e.lock:
            if not self.enabled or len(self.pending) >= 8:
                return None
            identifier = self.transfer_id()
            payload = {"kind": kind, **(data or {})}
            priority = (
                (0 if payload.get("critical") else 10)
                if kind == "event"
                else 25
                if kind == "list"
                else 15
            )
            timeout = (
                NOTICE_ACK_SECONDS
                if kind == "event"
                else 30
                if ping is not None
                else self.config.get("reply_seconds", 300)
            )
            self.pending[identifier] = {
                "payload": payload,
                "tries": 1,
                "timeout": timeout,
                "deadline": self.clock.monotonic() + timeout,
                "requester": requester,
                "priority": priority,
                "ping": ping,
            }
            if commit_guard is not None:
                self.pending[identifier]["commit_guard"] = commit_guard
            if self.emit(identifier, payload, priority) is False:
                del self.pending[identifier]
                return None
            self.trace(kind + " transfer started → " + self.name)
            return identifier

    # Run one to five sequential application round trips without changing participation.
    def ping(self, requester, message="PING"):
        words = message.strip().split()
        if len(words) > 2 or (
            len(words) == 2 and (not words[1].isdigit() or not 1 <= int(words[1]) <= 5)
        ):
            return wording.COMMUNICATION_USE_PING_OR_PING_FOLLOWED_BY_A
        count = int(words[1]) if len(words) == 2 else 1
        with self.e.lock:
            if not self.enabled:
                return wording.NO_PAIRED_MONITOR
            key = requester or "web"
            if key in self.ping_runs:
                old = self.ping_runs.pop(key)
                for identifier, item in list(self.pending.items()):
                    if item.get("ping") is old:
                        del self.pending[identifier]
                        self.e.messages.cancel("partner", transfer=identifier)
            if len(self.ping_runs) >= 8:
                return wording.COMMUNICATION_COMMUNICATION_CHECKS_ARE_BUSY_PLEASE_TRY_AGAIN
            run = {"key": key, "requester": requester, "total": count, "done": 0, "name": self.name}
            self.ping_runs[key] = run
            request_progress.begin(run, self.clock)
            if not self.start(
                "status",
                {**self.exchange(), "diagnostic_only": not self.active},
                requester,
                ping=run,
            ):
                del self.ping_runs[key]
                return wording.COMMUNICATION_COMMUNICATION_CHECKS_ARE_BUSY_PLEASE_TRY_AGAIN
            return None

    # Finish the entire PING with one concise result, never septic status.
    def finish_ping(self, run, failed=False, reason=None):
        name = run.get("name", self.name)
        outcome = reason or ("No reply" if failed else "OK")
        text = wording.link_check_result(name, outcome, run)
        self.last_ping_result = text
        self.ping_runs.pop(run["key"], None)
        if run["requester"]:
            self.e.sms(self.clock.time(), text, recipient=run["requester"])

    # Keep the direct route pending until Lift accepts this source-rendered notice.
    def notification(
        self,
        message,
        critical=False,
        event_info=None,
        on_submitted=None,
        is_current=None,
        prepare=None,
        audience="subscribers",
        purpose=None,
        family=None,
        heading=None,
        commit_guard=None,
        fallback=None,
        deadline=None,
    ):
        with self.e.lock:
            if not self.active or self.e.texts_off:
                return False
            key = (
                family
                if family is not None
                else self.e.homeowner.notice_key(event_info)[1]
                if event_info
                else purpose
            )
            if key is not None and not isinstance(key, (str, tuple)):
                raise ValueError("Invalid notification family")
            if isinstance(key, tuple):
                key = ",".join(key)
            for identifier, item in list(self.pending.items()):
                if key is not None and item.get("notice_key") == key:
                    del self.pending[identifier]
                    self.e.messages.cancel("partner", transfer=identifier)
            self.report_sequence += 1
            payload = {
                "text": wording.sms_text(message, self.e.c, heading, self.e.c["status_max_bytes"]),
                "critical": critical,
                "audience": audience,
                "notice_key": key,
                "order": [self.e.software_restarts, self.report_sequence],
            }
            if audience == "subscribers":
                payload["status"] = self.status_payload()
                payload["claim"] = self.e.homeowner.relay_claim(event_info)
            if purpose:
                payload["purpose"] = purpose
            identifier = self.start("event", payload, commit_guard=commit_guard)
            if not identifier:
                return False
            if deadline is not None:
                self.pending[identifier]["deadline"] = deadline
            self.pending[identifier].update(
                on_submitted=on_submitted,
                is_current=is_current,
                prepare=prepare,
                notice_key=key,
                heading=heading,
                fallback=fallback,
                event_info=event_info,
            )
            return True

    # Retire pending handoffs for a visit or a local texting suspension.
    def cancel_events(self, subscribers_only=False):
        for key, item in list(self.pending.items()):
            payload = item["payload"]
            if payload.get("kind") == "event" and (
                not subscribers_only or payload.get("audience") == "subscribers"
            ):
                del self.pending[key]
                self.e.messages.cancel("partner", transfer=key)

    # Do not transmit a source claim after it has become obsolete.
    def notice_current(self, identifier):
        with self.e.lock:
            item = self.pending.get(identifier)
            if not item:
                return False
            if item.get("is_current") is not None and not item["is_current"]():
                return False
            if item.get("prepare") is not None:
                text = item["prepare"]()
                if text is False:
                    return True
                if not isinstance(text, str):
                    return False
                if item.get("event_info") and item["payload"].get(
                    "claim", 0
                ) != self.e.homeowner.relay_claim(item["event_info"]):
                    return False
                return (
                    wording.sms_text(text, self.e.c, item["heading"], self.e.c["status_max_bytes"])
                    == item["payload"]["text"]
                )
            return True

    # Reuse the sender's deferral contract while the source refreshes readings.
    def notice_frame(self, identifier, text):
        with self.e.lock:
            item = self.pending.get(identifier)
            if not item:
                return None
            if item.get("prepare") and item["prepare"]() is False:
                return False
            return text if self.notice_current(identifier) else None

    def request_status_clear(self, recipient: str) -> str | None:
        """Admit the administrator's request before changing anything, under the engine lock."""
        if not self.enabled:
            return self.e.review_status()
        existing = self.report_requests.get(recipient)
        if existing and existing["operation"] == STATUS_CLEAR_OPERATION:
            return None
        if self._report_busy(recipient):
            return wording.REPORT_BUSY
        review = (self.e.c["system_name"], self.e.review_status(), self.name)
        self._start_report(
            recipient, {"operation": STATUS_CLEAR_OPERATION, "text": recipient}, review
        )
        return None

    # A requester may have only one outstanding report, including a review.
    def _report_busy(self, recipient):
        return recipient in self.report_requests or len(self.report_requests) >= 100

    # Ask for a local-only report; the existing sender and polling paths finish it asynchronously.
    def request_report(self, recipient, operation="sysinfo"):
        # The incoming worker calls this while communication progress polls the same transfers.
        if (
            operation == CLEAR_OPERATION
            and not self.e.subscriptions.administrator_info(recipient)[1]
        ):
            self.e.sms(self.clock.time(), wording.ADMINISTRATOR_REQUIRED, recipient=recipient)
            return
        with self.e.lock:
            if self._report_busy(recipient):
                if self.report_requests.get(recipient, {}).get("operation") != operation:
                    self.e.sms(self.clock.time(), wording.REPORT_BUSY, recipient=recipient)
                return
            payload = {"operation": operation}
            if operation == CLEAR_OPERATION:
                self.e.problem_details.clear()
                payload["text"] = recipient
            if operation == "sysinfo":
                baseline = self.e.snapshot().get("periodic_baseline") or {}
                payload["interval"] = (
                    [baseline["at"], baseline["unexpected"][1]]
                    if baseline.get("unexpected") and baseline.get("at") is not None
                    else None
                )
            self._start_report(recipient, payload)

    # One deadline covers the request and reply. Never repeat a review at completion.
    def _start_report(self, recipient, payload, review=None):
        identifier = self.start("status", payload) if self.active else None
        if not identifier:
            self.finish_report(recipient, operation=payload["operation"], review=review)
            return
        deadline = self.clock.monotonic() + 30
        self.pending[identifier].update(homeowner=True, deadline=deadline)
        request = {
            "id": identifier,
            "deadline": deadline,
            "operation": payload["operation"],
        }
        if review:
            request["review"] = review
        self.report_requests[recipient] = request
        request_progress.begin(request, self.clock)

    # Render local facts at completion; received prose is never parsed into operational state.
    def finish_report(
        self,
        recipient,
        report=None,
        operation="sysinfo",
        review: tuple[str, str, str] | None = None,
    ):
        from core.system_information import paired_sysinfo

        with self.e.lock:
            request = self.report_requests.pop(recipient, None)
            if request:
                operation = request["operation"]
                review = request.get("review")
                self.pending.pop(request["id"], None)
                self.e.messages.cancel("partner", transfer=request["id"])
            if report is not None:
                self.verified_contact()
            if review:
                text = wording.status_clear_report(*review, report)
            elif operation == CLEAR_OPERATION:
                text = wording.problem_clear_report(
                    self.e.c["system_name"], self.name if self.enabled else None, report
                )
            elif is_problem_operation(operation):
                text = wording.problem_report(
                    self.e.problem_details.local_text(self.e.c, operation), self.name, report
                )
            else:
                text = paired_sysinfo(self.e, report)
            self.e.sms(
                self.clock.time(), text, recipient=recipient, heading=self.e.report_heading()
            )

    # A matched report verifies communications without inventing operational readings.
    def verified_contact(self):
        self.last_verified, self.last_verified_mono = self.clock.time(), self.clock.monotonic()
        self.last_error = None
        self.failed = False
        self.e.monitor_problem("peer_outage", None)
        if not self.active and hasattr(self.e, "pairing") and not self.e.pairing.reappeared:
            self.e.pairing.reappeared = True

    # Refresh old peer observations once, using existing correlation rather than a failure ledger.
    def refresh_notice_peer(self):
        from core.homeowner_status import observations

        state = self.e.snapshot()
        value, age = observations(state)[-1]
        now = self.clock.monotonic()
        if value and age is not None and age <= 300:
            return True
        if now - self.notice_check_at >= 300:
            identifier = self.start("status", self.exchange())
            if identifier:
                self.notice_check_at = now
                self.pending[identifier].update(homeowner=True, deadline=now + 30)
        if now - self.notice_check_at < 30:
            return False
        return None

    # Persist only shared report/cooldown timestamps before attempting an administrator notice.
    def send_failure_notice(self, text, current_source=lambda: True):
        if self.role != "sand_filter":
            raise ValueError("Invalid failed-batch report destination")
        now, mono = self.clock.time(), self.clock.monotonic()
        with self.e.lock, self.e.episodes.lock:
            if not current_source() or self.e.texts_off:
                return
            state = self.e.episodes.send_failure
            previous = state["last_notice"]
            state["latest_report"] = now
            self.e.episodes.dirty = True
            if self.last_admin_notice_mono is not None:
                if mono - self.last_admin_notice_mono < 86400:
                    return
            elif previous is not None and 0 <= now - previous < 86400:
                return
            recipients = [
                n
                for n, record in self.e.subscriptions.cached_records().items()
                if record.get("administrator")
            ]
            if not recipients:
                return
            state["last_notice"] = now
            self.last_admin_notice_mono = mono
        self.e.episodes.flush()
        with self.e.lock:
            if current_source():
                self.e.broadcast(
                    text,
                    recipients=recipients,
                    kind="send_failure_admin",
                    rendered=True,
                    is_current=current_source,
                )

    # Notify administrators only; communication trouble is not a septic alarm.
    def administrator_notice(self, text, exclude=None):
        for number, record in self.e.subscriptions.cached_records().items():
            if record.get("administrator") and number != exclude:
                self.e.queue_message(self.clock.time(), text, number, 10, kind="partner_notice")

    # Refresh bounded partner observations only after a complete valid exchange.
    def accept_exchange(self, payload, verified=False):
        if "diagnostic_only" in payload and type(payload["diagnostic_only"]) is not bool:
            raise ValueError("Invalid diagnostic participation flag")
        newer = True
        order = payload.get("order")
        if order is not None:
            if (
                not isinstance(order, list)
                or len(order) != 2
                or (
                    order[0] is not None
                    and (type(order[0]) is not int or not 0 <= order[0] < 2**63)
                )
                or type(order[1]) is not int
                or not 0 < order[1] < 2**63
            ):
                raise ValueError("Invalid report order")
            if self.remote_order is not None:
                if order[0] is not None and self.remote_order[0] is not None:
                    if tuple(order) <= tuple(self.remote_order):
                        newer = False
                elif not verified:
                    newer = False
            elif order[0] is None and not verified:
                newer = False
        status = payload.get("status")
        if not isinstance(status, dict) or status.get("quality") not in (
            "good",
            "unknown",
            "stale",
            "inspection",
            "stopped",
        ):
            raise ValueError("Invalid partner status")
        if status.get("texts_off") is not None and type(status["texts_off"]) is not bool:
            raise ValueError("Invalid automatic text setting")
        count = status.get("unexpected_messages", 0)
        if count is None:
            count = 0
        status["unexpected_messages"] = count
        if type(count) is not int or not 0 <= count < 2**63:
            raise ValueError("Invalid unexpected message count")
        generated = status.get("generated_at")
        if type(generated) not in (int, float) or not math.isfinite(generated) or generated < 0:
            raise ValueError("Invalid report timestamp")
        input_age = status.get("input_age_seconds")
        if input_age is not None and (
            type(input_age) not in (int, float) or not math.isfinite(input_age) or input_age < 0
        ):
            raise ValueError("Invalid reading age")
        pumps = status.get("pumps")
        if not isinstance(pumps, dict) or set(pumps) != {"pump1", "pump2"}:
            raise ValueError("Invalid partner pump totals")
        if not isinstance(status.get("alarms"), dict):
            raise ValueError("Invalid partner condition summary")
        operational = self.active and not payload.get("diagnostic_only", False)
        for p in pumps.values():
            if (
                not isinstance(p, dict)
                or set(p) - {"running", "last_seen_running", "last_run_time_uncertain"}
                or (
                    type(p.get("running")) is not bool
                    and not (p.get("running") is None and status["quality"] != "good")
                )
            ):
                raise ValueError("Invalid pump current indication")
            seen = p.get("last_seen_running")
            if seen is not None and (
                type(seen) not in (int, float)
                or not math.isfinite(seen)
                or not 0 <= seen <= generated + 5
            ):
                raise ValueError("Invalid last-running timestamp")
            if type(p.get("last_run_time_uncertain", False)) is not bool:
                raise ValueError("Invalid running-history uncertainty")
        signals = status.get("inputs")
        if signals is not None:
            from core.inter_monitor_protocol import SIGNAL_FIELDS

            if (
                not isinstance(signals, dict)
                or set(signals) - set(SIGNAL_FIELDS)
                or any(type(v) is not bool for v in signals.values())
            ):
                raise ValueError("Invalid partner signals")
            if "stop_supply" in signals:
                status["panel_profile"] = "sand_filter"
            elif "panel_alarm" in signals:
                status["panel_profile"] = "lakeside"
        last = status.get("last_abnormal")
        if last is not None and (
            not isinstance(last, dict)
            or not isinstance(last.get("name"), str)
            or any(
                last.get(k) is not None
                and (type(last[k]) not in (int, float) or not math.isfinite(last[k]) or last[k] < 0)
                for k in ("detected_at", "cleared_at")
            )
        ):
            raise ValueError("Invalid previous partner problem")
        modes = status.get("pump_modes", {})
        if (
            not isinstance(modes, dict)
            or set(modes) - {"pump1", "pump2"}
            or any(mode not in ("auto", "off", "hand", "unknown") for mode in modes.values())
        ):
            raise ValueError("Invalid partner pump modes")
        received = {
            "status": status,
            "received_at": self.clock.time(),
            "received_mono": self.clock.monotonic(),
        }
        if operational and newer:
            if payload.get("visit") is not None:
                from core.visits import validate_visit

                validate_visit(payload["visit"])
                self.e.visits.receive(payload["visit"])
            self.remote = received
            self.remote_order = order
        if newer and "revision" in payload:
            self.remote_revision = payload["revision"]
        if not verified:
            return newer
        self.verified_contact()
        if self.outage_notified:
            # Match the direct outage audience, rather than duplicating a relayed recovery.
            from core.homeowner_status import monitoring_available

            def prepare():
                return wording.partner_restored_message(
                    self.name, monitoring_available(self.e.snapshot())
                )

            text = prepare()
            if self.e.texts_off or self.e.broadcast(
                text, is_current=lambda: self.active and not self.failed, prepare=prepare
            ):
                self.outage_notified = False
                self.outage_probe = None
        return newer

    # Notify subscribers directly once; an unavailable partner cannot relay its own warning.
    def notify_outage(self):
        with self.e.lock:
            if not self.active:
                return
            peer_role = {"lakeside": "sand_filter", "sand_filter": "lakeside"}.get(
                self.role, "partner"
            )
            self.e.monitor_problem("peer_outage", (peer_role,))
            if self.outage_notified:
                return
            text = wording.partner_outage_message(self.name, self.e.c["system_name"], self.number)

            # Source identity prevents a delayed result from an earlier outage being reused.
            def current():
                with self.e.lock:
                    return self.active and self.outage_notified and self.outage_probe is probe

            if self.e.broadcast(text, is_current=current):
                self.outage_notified = True
                result = self.e.self_text.start()
                probe = self.e.self_text.pending or {"result": result}
                self.outage_probe = probe

    # Validate the entire replica before any durable replacement; empty lists are valid.
    def install_list(self, payload):
        if self.role != "sand_filter":
            raise ValueError("Only sand filter accepts phone-list replicas")
        records = payload.get("records")
        if not isinstance(records, dict) or len(records) > self.e.subscriptions.limit:
            raise ValueError("Invalid partner phone list")
        for number, record in records.items():
            if phone_number(number) != number or not isinstance(record, dict):
                raise ValueError("Invalid replicated phone number")
            if set(record) != {"name", "periodic_status", "administrator"}:
                raise ValueError("Invalid replicated fields")
            if record["name"]:
                subscriber_name(record["name"], legacy=True)
            if any(type(record[key]) is not bool for key in ("periodic_status", "administrator")):
                raise ValueError("Invalid replicated preferences")
        if payload.get("revision") != list_revision(records):
            raise ValueError("Partner list checksum mismatch")
        store = self.e.subscriptions
        request_id = None
        with store.transaction():
            if store.pairing_busy:
                raise ValueError("Pairing list selection is in progress")
            if store.recovery_error:
                request_id = store.recovery_id
                if not store._recover_locked(request_id, records):
                    return False
            else:
                current = list_revision(store.cached_records())
                if current != payload["revision"] and payload.get("previous_revision") != current:
                    raise ValueError(
                        "Phone list base changed; waiting for a fresh authoritative copy"
                    )
                if current != payload["revision"]:
                    store.save(records)
        if request_id is not None:
            from core.phone_list_recovery import finish_requests

            finish_requests(self, request_id)
        return True

    # Consume protocol traffic here so it cannot be interpreted as a human command.
    def receive(self, sender: str, text: str) -> bool:
        if not text.startswith(("SM1:", "SM2:", "@")):
            return False
        try:
            from core.inter_monitor_protocol import assemble

            part = self._read_frame(sender, text)
            complete = self._collect_part(sender, part)
            if complete is None:
                return True

            # Decode and verify outside the engine lock. Setup and pairing can precede service.
            transfer, generation = complete
            identifier = part["id"]
            setup = self.e.monitor_setup
            verify = partial(setup.verify, sender, identifier)
            payload = assemble(identifier, transfer, verify)
            kind = payload["kind"]
            if kind == "monitor_setup":
                return setup.receive(sender, payload)
            if isinstance(kind, str) and kind.startswith("pair_"):
                return self.e.pairing.receive(sender, payload)
            if setup.out_of_service:
                return True
            return self._dispatch_partner(sender, identifier, payload, generation)
        except OSError as exc:
            self.last_error = "Storage or pairing I/O failed: " + str(exc)[:120]
            self.trace(self.last_error)
        except (ValueError, TypeError, KeyError, zlib.error, RecursionError) as exc:
            self._invalid_packet(sender, exc)
        return True

    # Count only the configured partner's frames, including damaged compact messages.
    def _read_frame(self, sender: str, text: str) -> dict:
        from core.inter_monitor_protocol import frame

        try:
            part = frame(text)
        except ValueError as exc:
            if sender == self.number and "checksum" in str(exc).lower() and text.startswith("@"):
                self.statistics.receive(corrupt=True)
            raise
        if sender == self.number:
            self.statistics.receive()
        return part

    # Detach a complete transfer with its pairing generation before verification can block.
    def _collect_part(self, sender: str, part: dict) -> tuple[dict, int] | None:
        key = (sender, part["id"])
        index, chunk = part["index"], part["chunk"]
        with self.e.lock:
            now = self.clock.monotonic()
            self.incoming = {k: v for k, v in self.incoming.items() if now - v["since"] < 600}
            if key not in self.incoming:
                if len(self.incoming) >= 4:
                    return None
                self.incoming[key] = {
                    "since": now,
                    "count": part["count"],
                    "checksum": part["checksum"],
                    "schema": part["schema"],
                    "parts": {},
                }
            transfer = self.incoming[key]
            if transfer["count"] != part["count"] or transfer["schema"] != part["schema"]:
                del self.incoming[key]
                raise ValueError("Inconsistent transfer header")
            parts = transfer["parts"]
            if index in parts and parts[index] != chunk:
                del self.incoming[key]
                raise ValueError("Conflicting transfer part")
            parts[index] = chunk
            if len(parts) != transfer["count"]:
                return None
            del self.incoming[key]
            return transfer, self.relationship_generation

    # Keep invalid partner traffic separate from unexpected messages from other numbers.
    def _invalid_packet(self, sender: str, error: Exception) -> None:
        if sender == self.number:
            self.e.sms_anomaly("invalid")
            self.last_invalid_mono = self.clock.monotonic()
            detail = str(error).lower()
            if "checksum" in detail:
                self.last_invalid_kind = "corrupt msgs"
            elif "unsupported" in detail or "unknown" in detail:
                self.last_invalid_kind = "unsupported msgs"
            else:
                self.last_invalid_kind = "invalid msgs"
        else:
            self.e.sms_anomaly("unrecognized")
        self.last_error = str(error)[:160]
        self.trace("Invalid packet from " + str(sender) + ": " + self.last_error)

    # Route verified operational traffic only after handling retries and retired relationships.
    def _dispatch_partner(
        self, sender: str, identifier: str, payload: dict, generation: int
    ) -> bool:
        kind = payload["kind"]
        if not self._admit_partner_request(sender, identifier, kind, generation):
            return True
        if kind in ("list_recovery_request", "list_recovery_reply"):
            from core.phone_list_recovery import receive

            with self.e.pairing.lock:
                if self.relationship_generation != generation:
                    return True
                return receive(self, payload)
        if kind == "event":
            self._receive_event(sender, identifier, payload, generation)
            return True
        if kind == "status" and payload.get("operation") == STATUS_CLEAR_OPERATION:
            self._receive_status_clear(sender, identifier, payload, generation)
            return True
        if kind == "list" and not self._install_replica(payload, generation):
            return True
        self._receive_exchange(sender, identifier, payload, generation)
        return True

    # Return whether new work is needed. A duplicate gets its saved reply if one is ready.
    def _admit_partner_request(
        self, sender: str, identifier: str, kind: str, generation: int
    ) -> bool:
        if not self.enabled or sender != self.number:
            if hasattr(self.e, "pairing") and self.e.pairing.admits(sender):
                return False
            self.e.sms_anomaly("unrecognized")
            return False
        self.trace(str(kind) + " transfer received ← " + self.name)
        with self.e.lock:
            if self.relationship_generation != generation or sender != self.number:
                return False
            if identifier not in self.completed:
                return True
            reply = self.completed[identifier]
            if reply is not None:
                self.emit(self.transfer_id(), reply)
            return False

    # Protect the durable replacement with the pairing lock. Polling can continue during the write.
    def _install_replica(self, payload: dict, generation: int) -> bool:
        with self.e.pairing.lock:
            if (
                self.relationship_generation != generation
                or not self.active
                or self.e.monitor_setup.out_of_service
            ):
                return False
            if not self.install_list(payload):
                return False
            with self.e.lock:
                self.remote_revision = payload["revision"]
            return True

    def _receive_status_clear(
        self, sender: str, identifier: str, payload: dict, generation: int
    ) -> None:
        """Check the original administrator and cache the local decision before releasing the lock."""
        requester = payload.get("text")
        if (
            set(payload) != {"kind", "protocol", "operation", "text"}
            or phone_number(requester) != requester
        ):
            raise ValueError("Invalid STATUS CLEAR request")
        store = self.e.subscriptions
        with self.e.monitor_setup.command_lock:
            with store.transaction():
                allowed = store.load().get(requester, {}).get("administrator")
                with self.e.lock:
                    if (
                        self.relationship_generation != generation
                        or sender != self.number
                        or not self.active
                        or not self.e.commands_available()
                        or identifier in self.completed
                    ):
                        return
                    text = self.e.review_status() if allowed else wording.CLEAR_ADMIN_REQUIRED
                    reply = {
                        "kind": "ack",
                        "operation": STATUS_CLEAR_OPERATION,
                        "reply": identifier,
                        "text": text,
                    }
                    self._cache_and_send_reply(identifier, reply)
            if allowed:
                self.e.flush_episodes()

    # Look up LOG CLEAR permission before locking, then recheck the sender before acting.
    def _receive_exchange(
        self, sender: str, identifier: str, payload: dict, generation: int
    ) -> None:
        kind = payload["kind"]
        clear_allowed = False
        if kind == "status" and payload.get("operation") == CLEAR_OPERATION and self.active:
            requester = payload.get("text")
            clear_allowed = (
                isinstance(requester, str) and self.e.subscriptions.administrator_info(requester)[1]
            )
        with self.e.lock:
            if self.relationship_generation != generation or sender != self.number:
                return
            if kind == "ack":
                self._handle_ack(payload)
                return
            if kind == "status":
                if payload.get("operation") is not None:
                    self._reply_to_report(identifier, payload, clear_allowed)
                    return
                self.accept_exchange(payload)
            elif kind != "list":
                raise ValueError("Unknown partner request")
            self._reply_to_exchange(identifier, payload)

    # Keep the first decision available for retries. None reserves an in-progress notice.
    def _cache_and_send_reply(self, identifier: str, reply: dict | None) -> None:
        self.completed[identifier] = reply
        while len(self.completed) > 64:
            self.completed.popitem(last=False)
        if reply is not None:
            self.emit(self.transfer_id(), reply)

    # Both ordinary status and an installed phone list get the current operational snapshot.
    def _reply_to_exchange(self, identifier: str, payload: dict) -> None:
        reply = {
            "kind": "ack",
            "reply": identifier,
            **self.exchange(),
            "diagnostic_only": payload.get("diagnostic_only", False) or not self.active,
        }
        self._cache_and_send_reply(identifier, reply)

    # Only a matching outstanding request can advance a round trip or trigger fallback.
    def _handle_ack(self, payload: dict) -> None:
        pending = self.pending.get(payload.get("reply"))
        if not pending:
            return
        request = pending["payload"]
        operation = request.get("operation")
        if request["kind"] == "event":
            allowed = (2,) if request.get("purpose") == "delivery_failure" else (0, 1, 3)
            if type(payload.get("result")) is not int or payload["result"] not in allowed:
                raise ValueError("Invalid notice acknowledgment")
            self.verified_contact()
        elif operation in ("sysinfo", STATUS_CLEAR_OPERATION) or is_problem_operation(operation):
            self._finish_report_ack(payload, operation)
            return
        else:
            self.accept_exchange(payload, verified=True)

        del self.pending[payload["reply"]]
        self.e.messages.cancel("partner", transfer=payload["reply"])
        if pending.get("fallback") and payload.get("result") == 3:
            pending["fallback"]()
        elif pending.get("on_submitted") and payload.get("result", 0) == 0:
            pending["on_submitted"]()
        self.trace("Round trip acknowledged ← " + self.name)
        if pending.get("ping"):
            self._advance_ping(pending["ping"])

    # Only request the next PING after the preceding check has finished.
    def _advance_ping(self, run: dict) -> None:
        run["done"] += 1
        if run["done"] >= run["total"]:
            self.finish_ping(run)
        elif not self.start(
            "status",
            {**self.exchange(), "diagnostic_only": not self.active},
            run["requester"],
            ping=run,
        ):
            self.finish_ping(run, reason="Could not start the next check")

    # A different operation cannot confirm a review. Never interpret report prose as status.
    def _finish_report_ack(self, payload: dict, operation: str) -> None:
        page = operation != "sysinfo"
        limit = PROBLEM_SECTION_BYTES if page else 24000
        text = payload.get("text")
        if page and payload.get("operation") != operation:
            text = None
        elif not isinstance(text, str) or not text.strip() or len(text.encode()) > limit:
            raise ValueError("Invalid local diagnostic report")
        elif operation == STATUS_CLEAR_OPERATION and set(payload) != {
            "kind",
            "protocol",
            "reply",
            "operation",
            "text",
        }:
            raise ValueError("Invalid STATUS CLEAR acknowledgment")
        for recipient, request in list(self.report_requests.items()):
            if request["id"] == payload["reply"]:
                self.finish_report(recipient, text)

    # Answer a diagnostic request without refreshing the partner's operational state.
    def _reply_to_report(self, identifier: str, payload: dict, clear_allowed: bool) -> None:
        operation = payload["operation"]
        page = is_problem_operation(operation)
        if operation != "sysinfo" and not page:
            raise ValueError("Unknown diagnostic operation")
        if not self.active:
            return
        from core.system_information import local_sysinfo

        interval = payload.get("interval")
        if interval is not None and (
            not isinstance(interval, list)
            or len(interval) != 2
            or type(interval[0]) not in (int, float)
            or not math.isfinite(interval[0])
            or interval[0] < 0
            or type(interval[1]) is not int
            or not 0 <= interval[1] < 2**63
        ):
            raise ValueError("Invalid diagnostic interval")
        if page and interval is not None:
            raise ValueError("Problem details have no diagnostic interval")
        if operation == CLEAR_OPERATION:
            if clear_allowed:
                self.e.problem_details.clear()
                text = wording.PROBLEM_CLEARED
            else:
                text = wording.PROBLEM_CLEAR_DENIED
        elif operation == "sysinfo":
            text = local_sysinfo(self.e, interval)
        else:
            text = self.e.problem_details.local_text(self.e.c, operation)
        reply = {"kind": "ack", "operation": operation, "reply": identifier, "text": text}
        self._cache_and_send_reply(identifier, reply)

    # Reject an invalid audience, direction or ordering record before it can change state.
    def _validate_relay(self, payload: dict) -> None:
        text = payload.get("text")
        audience = payload.get("audience")
        key = payload.get("notice_key")
        order = payload.get("order")
        if (
            not isinstance(text, str)
            or not 0 < len(text.encode()) <= 8192
            or audience not in ("subscribers", "administrators")
            or (key is not None and (not isinstance(key, str) or not 0 < len(key) <= 128))
            or not isinstance(order, list)
            or len(order) != 2
            or (order[0] is not None and (type(order[0]) is not int or not 0 <= order[0] < 2**63))
            or type(order[1]) is not int
            or not 0 < order[1] < 2**63
            or type(payload.get("critical")) is not bool
        ):
            raise ValueError("Invalid notification relay")
        purpose = payload.get("purpose")
        if self.role != "lakeside" and purpose != "delivery_failure":
            raise ValueError("Invalid notification direction")
        if purpose is not None and (purpose != "delivery_failure" or audience != "administrators"):
            raise ValueError("Invalid notification purpose")

    # Replace older queued notices only within the same source and notice family.
    def _accept_notice_order(self, key: str | None, order: list) -> bool:
        if key is None:
            return True
        previous = self.relay_orders.get(key)
        if previous is not None:
            # Compare across boots only when both boot numbers are known.
            if order[0] is not None and previous[0] is not None:
                if tuple(order) <= tuple(previous):
                    return False
            elif order[0] == previous[0] and order[1] <= previous[1]:
                return False
        self.relay_orders[key] = order
        self.relay_orders.move_to_end(key)
        while len(self.relay_orders) > 64:
            self.relay_orders.popitem(last=False)
        self.e.messages.cancel("operational", notice_key=(self.number, key))
        return True

    # Queue the source's exact wording for its chosen audience, including retries.
    def _queue_relay(
        self, payload: dict, current_source: Callable[[], bool], guard: Callable[[], bool] | None
    ) -> bool:
        key, order = payload.get("notice_key"), payload["order"]
        recipients = None
        if payload["audience"] == "administrators":
            recipients = [
                number
                for number, record in self.e.subscriptions.cached_records().items()
                if record.get("administrator")
            ]

        # The sender checks the pairing, order and original recovery claim at each attempt.
        def still_current() -> bool:
            return (
                current_source()
                and (key is None or self.relay_orders.get(key) == order)
                and (guard is None or guard())
            )

        return self.e.broadcast(
            payload["text"],
            critical=payload["critical"],
            recipients=recipients,
            notice_key=(self.number, key) if key is not None else None,
            rendered=True,
            commit_guard=still_current,
        )

    # Decide normal handoffs under the engine lock. A failure report needs storage outside it.
    def _receive_event(self, sender: str, identifier: str, payload: dict, generation: int) -> None:
        with self.e.lock:
            if (
                self.relationship_generation != generation
                or sender != self.number
                or not self.active
            ):
                return
            self._validate_relay(payload)
            guard = self.e.homeowner.relay_guard(payload)
            if "status" in payload:
                self.accept_exchange(payload)
            source_key = self.config.get("key_id")

            # Deferred work belongs to the original relationship, even after a number is reused.
            def current_source() -> bool:
                return (
                    self.active
                    and self.relationship_generation == generation
                    and self.number == sender
                    and self.config.get("key_id") == source_key
                )

            # Never acknowledge an old relationship after releasing the lock for storage.
            def acknowledge(result: int) -> None:
                with self.e.lock:
                    if current_source():
                        reply = {"kind": "ack", "reply": identifier, "result": result}
                        self._cache_and_send_reply(identifier, reply)

            self._cache_and_send_reply(identifier, None)
            if not self._accept_notice_order(payload.get("notice_key"), payload["order"]):
                acknowledge(1)
                return
            if payload.get("purpose") != "delivery_failure":
                accepted = self._queue_relay(payload, current_source, guard)
                acknowledge(0 if accepted else 3)
                return

        self.send_failure_notice(payload["text"], current_source)
        acknowledge(2)

    # Report scheduled progress instants without changing or exposing transfer records.
    def deadline_candidates(self):
        with self.e.lock:
            return [self.next_check, *(item["deadline"] for item in self.pending.values())]

    # Retry transfers, run periodic exchanges and replicate only from lakeside.
    def poll(self, mono=None):
        if not self.enabled:
            return
        mono = self.clock.monotonic() if mono is None else mono
        with self.e.lock:
            probe = self.outage_probe
            if (
                self.outage_notified
                and probe is not None
                and not probe.get("announced")
                and self.e.self_text.pending is not probe
            ):
                received = probe.get("result") == wording.SELF_TEXT_TEXT_MESSAGE_SENT_AND_RECEIVED
                text = wording.partner_probe_message(
                    self.name,
                    received,
                    probe.get("result") == wording.SELF_TEXT_COULD_NOT_SEND_THE_TEST_TEXT_MESSAGE,
                    number=self.number,
                )

                def current():
                    with self.e.lock:
                        return self.active and self.outage_notified and self.outage_probe is probe

                if self.e.broadcast(text, is_current=current):
                    probe["announced"] = True
            for identifier, item in list(self.pending.items()):
                # Skip a transfer that an earlier step in this pass has already finished.
                if self.pending.get(identifier) is not item:
                    continue
                if item.get("fallback") and mono >= item["deadline"]:
                    self.pending.pop(identifier)
                    self.e.messages.cancel("partner", transfer=identifier)
                    item["fallback"]()
                    continue
                if item["payload"]["kind"] == "event" and not self.notice_current(identifier):
                    self.pending.pop(identifier, None)
                    self.e.messages.cancel("partner", transfer=identifier)
                    # Renew changed source wording under a new identity, never mutate multipart contents.
                    if (not item.get("is_current") or item["is_current"]()) and item.get("prepare"):
                        body = item["prepare"]()
                        if isinstance(body, str):
                            requested = self.notification(
                                body,
                                item["payload"]["critical"],
                                on_submitted=item.get("on_submitted"),
                                is_current=item.get("is_current"),
                                prepare=item["prepare"],
                                audience=item["payload"]["audience"],
                                purpose=item["payload"].get("purpose"),
                                family=item["notice_key"],
                                heading=item["heading"],
                                event_info=item.get("event_info"),
                                commit_guard=item.get("commit_guard"),
                                fallback=item.get("fallback"),
                                deadline=item["deadline"],
                            )
                            if not requested and item.get("fallback"):
                                item["fallback"]()
                    continue
                if mono < item["deadline"]:
                    continue
                if item.get("homeowner"):
                    self.pending.pop(identifier, None)
                    self.e.messages.cancel("partner", transfer=identifier)
                    continue
                if item["tries"] < 3:
                    item["tries"] += 1
                    item["deadline"] = mono + item["timeout"]
                    # A slow sender may still have frames from the previous attempt.
                    # Retire that queued copy before adding the bounded retry.
                    self.e.messages.cancel("partner", transfer=identifier)
                    self.emit(identifier, item["payload"], item["priority"])
                    self.trace("Retry " + str(item["tries"]) + " → " + self.name)
                    continue
                self.pending.pop(identifier, None)
                self.e.messages.cancel("partner", transfer=identifier)
                self.trace("Transfer timed out → " + self.name)
                if self.active:
                    self.failed = True
                    self.last_no_reply = mono
                    if (
                        item["payload"]["kind"] == "status"
                        and not item.get("ping")
                        and not item["payload"].get("operation")
                    ):
                        if item.get("submission_failure"):
                            self.e.monitor_problem("sms_submission", (item["submission_failure"],))
                        self.notify_outage()
                self.next_check = min(self.next_check, mono + 3600)
                if item.get("ping"):
                    self.finish_ping(item["ping"], True)
            for key, run in list(self.ping_runs.items()):
                request_progress.poll(
                    self.e,
                    run,
                    run["requester"],
                    lambda key=key, run=run: self.ping_runs.get(key) is run,
                    ping=True,
                )
            for recipient, request in list(self.report_requests.items()):
                if mono >= request["deadline"]:
                    self.finish_report(recipient)
                else:
                    request_progress.poll(
                        self.e,
                        request,
                        recipient,
                        lambda recipient=recipient, request=request: (
                            self.report_requests.get(recipient) is request
                        ),
                    )
            if not self.active:
                return
            kinds = {p["payload"]["kind"] for p in self.pending.values()}
            quality = (
                "unknown"
                if self.e.subscriptions.recovery_error or self.e.pairing.restore_error
                else self.e.s.get("quality")
            )
            mode = (quality, self.e.s.get("monitor_mode"))
            mode_changed = mode != self.last_mode and mono - self.last_mode_report >= 5
            interval = self.config.get("interval_seconds", 7200)
            heard = self.remote.get("received_mono") if self.remote else None
            overdue = mono - (heard if heard is not None else self.started) >= interval + 300
            scheduled = mono >= self.next_check and (self.role == "lakeside" or overdue)
            if (scheduled or mode_changed) and "status" not in kinds:
                self.start("status", self.exchange())
                self.next_check = mono + self.config.get("interval_seconds", 7200)
                self.last_mode, self.last_mode_report = mode, mono
            from core.phone_list_recovery import request_copy

            request_copy(self, mono)
            revision = list_revision(self.e.subscriptions.cached_records())
            authority = self.e.subscriptions
            established = (
                bool(authority.cached_records())
                or Path(str(authority.path) + ".established").exists()
            )
            if (
                self.role == "lakeside"
                and not self.e.subscriptions.pairing_busy
                and not self.e.subscriptions.recovery_error
                and established
                and self.remote_revision is not None
                and revision != self.remote_revision
                and "list" not in kinds
                and (revision != self.last_list_sent or mono - self.last_list_attempt >= 60)
            ):
                self.start(
                    "list",
                    {
                        "records": {
                            n: {**r, "administrator": bool(r.get("administrator"))}
                            for n, r in self.e.subscriptions.cached_records().items()
                        },
                        "revision": revision,
                        "previous_revision": self.remote_revision,
                    },
                )
                self.last_list_attempt = mono
                self.last_list_sent = revision

    # State elapsed time using the shared formatter and monotonic local evidence.
    def link_line(self, reply_received=None):
        from core.sms_text import link_summary

        retrying = any(item["tries"] > 1 for item in self.pending.values())
        invalid = self.last_invalid_mono
        damaged = invalid is not None and (
            self.last_verified_mono is None or invalid > self.last_verified_mono
        )
        issue = self.last_invalid_kind or "invalid msgs"
        condition = (
            "failed_invalid"
            if self.failed and damaged
            else "failed"
            if self.failed
            else "invalid"
            if damaged
            else "retrying"
            if retrying
            else "ok"
            if self.last_verified_mono is not None
            else "unverified"
        )
        verified_age = (
            max(0, self.clock.monotonic() - self.last_verified_mono)
            if self.last_verified_mono is not None
            else None
        )
        last_contact = (
            self.last_verified_mono if self.last_verified_mono is not None else self.started
        )
        power_loss = (
            self.active
            and self.failed
            and not damaged
            and self.clock.monotonic() - last_contact >= self.config.get("interval_seconds", 7200)
        )
        problems = [
            (stamp, kind)
            for stamp, kind in ((self.last_no_reply, "no reply"), (invalid, issue))
            if stamp is not None
        ]
        history = None
        if not self.failed and not damaged and problems:
            stamp, kind = max(problems)
            age = self.clock.monotonic() - stamp
            if 0 <= age < 30 * 86400:
                history = (kind, age)
        return link_summary(
            self.name,
            condition,
            issue,
            verified_age,
            history,
            power_loss,
            reply_received if self.active else None,
        )

    # Expose partner health without presenting a cached reading as a live observation.
    def snapshot(self):
        with self.e.lock:
            return {
                "enabled": self.enabled,
                "configured": self.enabled,
                "active": self.active,
                "service": self.service,
                "ping_result": self.last_ping_result,
                "sync_problem": self.active
                and self.remote_revision is not None
                and self.remote_revision != list_revision(self.e.subscriptions.cached_records())
                and self.clock.monotonic() - self.started > 900,
                "name": self.name,
                "number": self.number,
                "role": self.role,
                "failed": self.failed,
                "last_verified_at": self.last_verified,
                "summary": self.link_line(),
                "remote": self.remote,
                "list_synchronized": self.remote_revision
                == list_revision(self.e.subscriptions.cached_records())
                if self.enabled
                else None,
                "pending": len(self.pending),
                "error": self.last_error,
                "corruption_lines": self.statistics.lines(self.name),
            }
