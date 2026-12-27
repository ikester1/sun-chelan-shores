"""Administrator-managed pairing, independent of transient communication health.

A staged phone list and activation intent survive restart in one durable JSON
text file. Wire exchanges use StationLink framing and the existing SMS workers.
No monitor output controls pumps. Source-number checks are not cryptographic SMS
identity verification; codes bind approval to the initiating administrator phone.
"""

import copy
from core import sms_text as wording
from pathlib import Path
import secrets
import threading
from core.subscriptions import phone_number, display_phone, subscriber_name
from core.station_link import list_revision


# Validate finalized/staged state before trusting any endpoint or transaction.
def validate_pairing(saved):
    if "format" in saved and saved["format"] != 1:
        raise ValueError("Unsupported saved pairing record")
    partner = saved.get("partner")
    if not isinstance(partner, dict) or partner.get("service", "enabled") not in (
        "enabled",
        "disabled",
        "absent",
        "removed",
    ):
        raise ValueError("Invalid saved pairing record")
    if partner.get("number"):
        phone_number(partner["number"])
    for key in ("pending", "candidate", "previous", "rollback"):
        if saved.get(key) is not None and not isinstance(saved[key], dict):
            raise ValueError("Invalid saved pairing stage")
    for key in ("pending", "candidate"):
        op = saved.get(key)
        if op and not {"tx", "target", "phase", "initiator", "action"} <= set(op):
            raise ValueError("Incomplete saved pairing stage")
    return saved


# Select a complete local pairing generation, repairing one damaged copy automatically.
def read_pairing(path, require_checksum=False):
    from core.durable_records import read_pair

    _, saved = read_pair(path, validate_pairing, legacy=not require_checksum, repair=True)
    return saved


class Pairing:
    # Restore saved participation independently of package defaults or link failures.
    def __init__(self, engine):
        self.clock = engine.clock
        self.lock = threading.RLock()
        self.e = engine
        self.path = Path(str(engine.subscriptions.path) + ".pairing.json")
        self.op = None
        self.wait = None
        self.reappeared = False
        partner = copy.deepcopy(engine.c.get("partner", {}))
        self.state = {"partner": partner, "previous": None, "candidate": None, "pending": None}
        self.restore_error = None
        self.restore_notified = False
        self.runtime_error = None
        self.storage_retry_at = 0
        try:
            marked = engine.subscriptions.integrity_marked("pairing=crc32")
            prior_start = engine.software_restarts != 0
            from core.durable_records import present

            if present(self.path) or marked or prior_start:
                saved = read_pairing(self.path, marked)
                if saved.get("epoch") == engine.c.get("pairing_epoch"):
                    self.state.update(saved)
                    if saved.get("recovery_required"):
                        self.restore_error = "Saved pairing needs service confirmation. Local monitoring continues independently."
                elif partner.get("number") and partner.get("service", "enabled") == "enabled":
                    raise ValueError("Pairing identity no longer matches this installation")
            self.apply(self.state["partner"])
            if (
                not marked
                or self.state.get("epoch") != engine.c.get("pairing_epoch")
                or not Path(str(self.path) + ".bak").exists()
            ):
                self.save()
        except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
            self.degrade(exc)
        pending = self.state.get("pending")
        if pending:
            self.op = pending
            self.op["expires"] = self.clock.monotonic() + 600
            self.op["deadline"] = 0
            self.op["tries"] = 0
        elif self.state.get("candidate"):
            candidate = self.state["candidate"]
            self.op = {
                **candidate,
                "incoming": True,
                "phase": "prepared",
                "expires": self.clock.monotonic() + 600,
            }
        engine.subscriptions.pairing_busy = bool(
            self.op and self.op.get("phase") not in ("offer", "approval", "confirmation")
        )

    # Latch damaged relationship state; never guess an old/default partner or resume a transaction.
    def degrade(self, error):
        self.restore_error = (
            "Saved pairing needs service confirmation. Local monitoring continues independently. "
            "Use Settings > Pairing over Wi-Fi. " + str(error)[:120]
        )
        self.state = {
            "partner": {"service": "absent"},
            "previous": None,
            "candidate": None,
            "pending": None,
            "recovery_required": True,
        }
        self.op = self.wait = None
        self.e.subscriptions.pairing_busy = False
        self.apply(self.state["partner"])

    # Check through existing I/O-worker progress; damaged settings remain latched for confirmation.
    def check(self):
        if self.restore_error:
            return
        try:
            saved = read_pairing(self.path, self.e.subscriptions.integrity_marked("pairing=crc32"))
        except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
            try:
                self.save()
            except (OSError, ValueError):
                self.degrade(exc)
        else:
            if saved.get("partner") != self.state["partner"]:
                self.degrade("Saved relationship changed unexpectedly")

    # Persist a complete checksummed record, retaining first-install/missing-file evidence.
    def save(self, confirmed=False):
        if confirmed:
            self.state.pop("recovery_required", None)
        self.state["epoch"] = self.e.c.get("pairing_epoch")
        self.state["format"] = 1
        from core.durable_records import write_pair

        with self.e.subscriptions.transaction():
            write_pair(self.path, self.state, validate_pairing, legacy=True)
            self.e.subscriptions.mark_integrity("pairing=crc32")
        if confirmed:
            self.restore_error = None
        self.runtime_error = None

    # Apply participation in memory without changing the acquisition profile.
    def apply(self, partner):
        with self.e.lock:
            link = self.e.station_link
            changed = (
                partner.get("number"),
                partner.get("service", "enabled"),
                partner.get("key_id"),
            ) != (
                link.config.get("number"),
                link.config.get("service", "enabled"),
                link.config.get("key_id"),
            )
            if changed:
                self.retire_relationship()
                self.e.visits.peer = self.e.visits.pending = self.e.visits.reply = None
                self.e.visits.dirty = bool(self.e.visits.visit[0])
            link = self.e.station_link
            if (
                partner.get("number") != link.number
                or partner.get("service", "enabled") != link.service
            ):
                link.outage_notified = False
            from core.configuration import station_names

            self.e.c["partner"] = copy.deepcopy(partner)
            station_names(self.e.c)
            link.config = self.e.c["partner"]
            if partner.get("service", "enabled") not in (
                "enabled",
                "disabled",
                "absent",
                "removed",
            ):
                raise ValueError("Invalid saved pairing service setting")
            number = partner.get("number")
            link.enabled = bool(number)
            link.number = phone_number(number) if number else None
            link.name = link.config.get("name", "Partner Monitor")
            link.service = partner.get("service", "enabled" if number else "absent")
            self.e.subscriptions.read_only = (
                self.e.c.get("station_role") == "sand_filter"
                and (bool(number) or bool(self.restore_error))
            ) or (
                self.e.c.get("station_role") == "standalone"
                and "commissioning" in self.e.c.get("recovery_flags", [])
            )
            self.e.subscriptions.primary_number = link.number or ""
            self.e.subscriptions.primary_name = link.name
            self.reappeared = False

    # Identify this monitor for discovery without requiring a browser at its sibling.
    def identity(self):
        return {
            "name": self.e.c.get("system_name", "Monitor"),
            "number": phone_number(self.e.c["station_number"])
            if self.e.c.get("station_number")
            else "",
            "role": self.e.c.get("station_role", "standalone"),
        }

    # Admit only bounded discovery or messages from the current transaction endpoint.
    def admits(self, sender):
        return sender == self.e.station_link.number or bool(
            self.op and sender in (self.op.get("target"), self.op.get("endpoint"))
        )

    # Keep management storage failures from stopping the shared SMS sender.
    def storage_failure(self, error):
        message = wording.PAIRING_PAIRING_STORAGE_FAILED
        if self.runtime_error != message:
            self.runtime_error = message
            self.tell(message)
            if self.op and self.op.get("incoming"):
                self.reply(self.op["target"], "pair_error", self.op["tx"], reason=message)
        self.storage_retry_at = self.clock.monotonic() + 30
        self.event("Storage failure: " + str(error)[:120])

    # Send progress solely to the phone responsible for this operation.
    def tell(self, text):
        if self.op and self.op.get("initiator"):
            from core.sms_text import named_partner

            self.e.sms(
                self.clock.time(), named_partner(text, self.e.c), recipient=self.op["initiator"]
            )

    # Trace management progress without making diagnostic logging operational state.
    def event(self, text):
        try:
            self.e.event(self.clock.time(), "pairing", text)
        except Exception:
            pass

    # Send one management packet set through the production sender queue.
    def send(self, target, kind, data):
        payload = {"kind": kind, **data}
        self.e.station_link.emit(self.e.station_link.transfer_id(), payload, recipient=target)
        self.event(kind.replace("pair_", "").replace("_", " ") + " → " + display_phone(target))

    # Move to a bounded reliable stage, recording activation intent before commit.
    def stage(self, phase, kind, data=None, target=None, durable=False):
        op = self.op
        if phase != "offer":
            op["expires"] = self.clock.monotonic() + 600
        op.update(
            phase=phase,
            kind=kind,
            body={"tx": op["tx"], **(data or {})},
            endpoint=target or op["target"],
            tries=1,
            deadline=self.clock.monotonic() + 30,
        )
        if durable:
            self.state["pending"] = copy.deepcopy(op)
            self.save()
        self.send(op["endpoint"], kind, op["body"])

    # Reply to a duplicate phase safely using the same transaction identity.
    def reply(self, sender, kind, tx, **fields):
        self.send(sender, kind, {"tx": tx, **fields})

    # Describe the saved relationship separately from whether messages currently work.
    def summary(self):
        link = self.e.station_link
        if self.restore_error:
            return "Pairing needs service confirmation; local monitoring continues"
        if not link.number:
            return "No sibling monitor is configured"
        return (
            link.name
            + " "
            + display_phone(link.number)
            + "\nPairing "
            + link.service
            + "\n"
            + link.link_line()
        )

    # Bind an administrator request to one short-lived operation or confirmation code.
    def command(self, sender, message, web=False):
        if not web:
            return wording.PAIRING_REQUIRES_WIFI
        from core.sms_text import named_partner

        with self.lock:
            try:
                result = self._command(sender, message, web)
            except OSError as exc:
                self.storage_failure(exc)
                return self.runtime_error
            return named_partner(result, self.e.c) if result else result

    # Serialize command state transitions while keeping modem I/O queued.
    def _command(self, sender, message, web=False):
        parts = message.strip().split(maxsplit=2)
        operation = parts[1].upper() if len(parts) > 1 else ""
        if operation in ("OFFLINE", "ONLINE"):
            operation = {"OFFLINE": "DISABLE", "ONLINE": "ENABLE"}[operation]
        elif len(parts) >= 2 and operation not in ("ADD", "ENABLE", "DISABLE", "REMOVE", "CONFIRM"):
            try:
                target = phone_number(" ".join(parts[1:]))
            except ValueError:
                target = None
            if target:
                parts = [parts[0], "ADD", target]
                operation = "ADD"
        if operation == "CONFIRM" and len(parts) == 3:
            op = self.op
            if (
                not op
                or sender != op.get("initiator")
                or self.clock.monotonic() > op["expires"]
                or not secrets.compare_digest(parts[2].upper(), op.get("code", ""))
            ):
                return "Pairing confirmation invalid or expired. Open Settings > Pairing to retry"
            if op.get("incoming") and op["phase"] == "approval":
                self.approve_list()
                return "Confirmation received. Checking both subscriber lists."
            if (
                not self.e.subscriptions.cached_records().get(sender, {}).get("administrator")
                and not web
            ):
                return "Administrator permission required; no pairing change made"
            if op["phase"] == "confirmation" and op.get("repair"):
                self.commit({"service": "removed"})
                self.complete(
                    "The sibling could not be updated because its saved identity was unreadable."
                )
                return None
            if op["phase"] == "confirmation":
                self.tell(wording.PAIRING_APPLYING_PAIRING_CHANGE_CHECKING_THE_SIBLING_MONITOR)
                self.stage(
                    "prepare_change",
                    "pair_prepare_change",
                    {"action": op["action"], "initiator": sender},
                )
                return None
            return "Pairing is already in progress"
        if not web and not self.e.subscriptions.cached_records().get(sender, {}).get(
            "administrator"
        ):
            return "Administrator permission required"
        if len(parts) == 1:
            return self.summary()
        if (
            operation not in ("ADD", "ENABLE", "DISABLE", "REMOVE")
            or len(parts) > 3
            or (operation != "ADD" and len(parts) != 2)
        ):
            return "Use the controls in Settings > Pairing"
        if self.op:
            return "A pairing change is already in progress. Please try again shortly"
        link = self.e.station_link
        if operation == "REMOVE" and not link.number and self.restore_error:
            self.op = {
                "tx": secrets.token_hex(6).upper(),
                "action": "REMOVE",
                "initiator": sender,
                "target": None,
                "code": str(secrets.randbelow(900000) + 100000),
                "expires": self.clock.monotonic() + 300,
                "old": {},
                "phase": "confirmation",
                "repair": True,
            }
            return (
                "Remove the unreadable pairing record? In Settings > Pairing, enter code "
                + self.op["code"]
                + " within 5 minutes"
            )
        if operation in ("DISABLE", "REMOVE") and not link.number:
            return "No sibling monitor is configured"
        if operation == "ENABLE" and not link.number:
            return "Enter the sibling phone number in Settings > Pairing first"
        if operation == "ENABLE" and self.e.c.get("station_role") == "sand_filter" and link.number:
            self.send(
                link.number,
                "pair_resume_request",
                {"tx": secrets.token_hex(6).upper(), "initiator": sender},
            )
            return "Resume requested at " + link.name
        if operation == "ENABLE" and link.service == "enabled":
            return "Pairing is already enabled. Use PING to check communications"
        try:
            saved = self.state.get("previous") or {}
            target = (
                phone_number(parts[2]) if len(parts) == 3 else link.number or saved.get("number")
            )
            if not target:
                return "Enter the sibling cellular phone number in Settings > Pairing"
            own = phone_number(self.e.c.get("station_number", ""))
            if target == own:
                raise ValueError("The sibling must have a different phone number")
            if operation == "ADD" and self.e.c.get("station_role") != "lakeside":
                return (
                    "Start pairing at "
                    + (link.name if link.number else "the lift-station monitor")
                    + "; it maintains the phone list"
                )
        except ValueError as exc:
            return str(exc)
        self.op = {
            "tx": secrets.token_hex(6).upper(),
            "action": operation,
            "initiator": sender,
            "target": target,
            "code": str(secrets.randbelow(900000) + 100000),
            "expires": self.clock.monotonic() + (1800 if operation == "ADD" else 300),
            "old": copy.deepcopy(self.e.c.get("partner", {})),
            "incoming": False,
        }
        if operation in ("DISABLE", "REMOVE"):
            self.op["phase"] = "confirmation"
            return (
                "This will "
                + (
                    "suspend paired monitoring"
                    if operation == "DISABLE"
                    else "end pairing and return to independent monitoring"
                )
                + " with "
                + link.name
                + ".\nIn Settings > Pairing, enter code "
                + self.op["code"]
                + " within 5 minutes"
            )
        self.tell(wording.pairing_waiting_for_it_to_respond(target))
        self.stage(
            "offer",
            "pair_offer",
            {
                "identity": self.identity(),
                "initiator": sender,
                "code": self.op["code"],
                "resume": operation == "ENABLE",
            },
        )
        return None

    # Freeze list edits only after approval, without holding a lock across network waits.
    def freeze_list(self):
        store = self.e.subscriptions
        with store.transaction():
            records = store.load()
            if store.recovery_error:
                raise ValueError("Wait for subscriber recovery before pairing")
            store.pairing_busy = True
            return records

    # Return the candidate's complete list in the existing approved handshake.
    def approve_list(self):
        records = self.freeze_list()
        self.op["local_revision"] = list_revision(records)
        self.stage(
            "confirmed",
            "pair_confirmed",
            {"records": records, "revision": self.op["local_revision"]},
            durable=True,
        )

    # Abort safely if a reviewed source changed outside ordinary guarded commands.
    def unchanged_list(self, revision, accepted=None):
        store = self.e.subscriptions
        with store.transaction():
            records = store.load()
            if not store.recovery_error and list_revision(records) in (revision, accepted):
                return True
        self.fail(wording.PAIRING_SUBSCRIBER_LIST_CHANGED_DURING_PAIRING_REVIEW_BOTH)
        return False

    # Expose choices only through the protected service page, never homeowner STATUS.
    def list_choices(self):
        op = self.op
        if not op or op.get("incoming") or op["phase"] != "list_choice":
            return None
        return {"lakeside": op["local_records"], "sand_filter": op["peer_records"]}

    # Choose one whole list and stage it on both units before the lift station takes authority.
    def choose_list(self, source):
        op = self.op
        if source == "cancel" and self.list_choices():
            self.fail(wording.PAIRING_PAIRING_CANCELED)
            return "Pairing canceled; both lists retained."
        if (
            not op
            or op.get("incoming")
            or not {"local_records", "peer_records"} <= set(op)
            or source not in ("lakeside", "sand_filter")
        ):
            raise ValueError("No subscriber list choice is waiting")
        if not self.unchanged_list(op["local_revision"]):
            return "Pairing stopped because a list changed."
        records = op.pop("local_records") if source == "lakeside" else op.pop("peer_records")
        op.pop("local_records", None)
        op.pop("peer_records", None)
        op["records"] = records
        self.stage(
            "list",
            "pair_list",
            {
                "records": records,
                "revision": list_revision(records),
                "identity": self.identity(),
                "base_revision": op["peer_revision"],
            },
            durable=True,
        )
        return "Selected subscriber list is being copied to both monitors."

    # Validate a full staged audience without changing the current committed list.
    def validate_records(self, payload):
        records = payload.get("records")
        if not isinstance(records, dict) or len(records) > self.e.subscriptions.limit:
            raise ValueError("Invalid staged phone list")
        for number, record in records.items():
            if (
                phone_number(number) != number
                or not isinstance(record, dict)
                or set(record) != {"name", "periodic_status", "administrator"}
            ):
                raise ValueError("Invalid staged subscriber")
            if record["name"]:
                subscriber_name(record["name"], legacy=True)
            if any(type(record[key]) is not bool for key in ("periodic_status", "administrator")):
                raise ValueError("Invalid staged preference")
        if payload.get("revision") != list_revision(records):
            raise ValueError("Staged list checksum failed")
        return records

    # Validate discovery metadata before retaining it or replying with instructions.
    def peer_identity(self, value, sender):
        if not isinstance(value, dict) or value.get("role") not in ("lakeside", "sand_filter"):
            raise ValueError("Unsupported sibling role")
        if phone_number(value.get("number", "")) != sender:
            raise ValueError("Sibling identity does not match sender")
        name = value.get("name")
        if (
            not isinstance(name, str)
            or not 1 <= len(name) <= 60
            or not all(c.isprintable() for c in name)
        ):
            raise ValueError("Invalid sibling name")
        if value["role"] == self.e.c.get("station_role"):
            raise ValueError("Choose complementary station profiles")
        return {**value, "number": phone_number(value["number"])}

    # Commit a confirmed local relationship and retain the prior identity for restoration.
    def commit(self, partner, records=None, *, retain_previous=True):
        with self.lock:
            partner = dict(partner)
            if partner.get("number"):
                partner["number"] = phone_number(partner["number"])
            old = self.e.c.get("partner", {})
            if records is not None:
                store = self.e.subscriptions
                with store.transaction():
                    if list_revision(store.cached_records()) != list_revision(records):
                        store.save(records, confirmed=True)
            self.state["previous"] = (
                copy.deepcopy(old if old.get("number") else self.state.get("previous"))
                if retain_previous
                else None
            )
            self.state["partner"] = partner
            self.state["candidate"] = None
            self.save(confirmed=True)
            with self.e.lock:
                # Retire any remaining operational work even on explicit same-partner recommit.
                generation = self.e.station_link.relationship_generation
                self.apply(partner)
                if self.e.station_link.relationship_generation == generation:
                    self.retire_relationship()

    # Replace relationship-scoped volatile state as one engine-lock transition.
    def retire_relationship(self):
        link = self.e.station_link
        self.e.messages.retire_relationship(link.relationship_generation)
        link.relationship_generation += 1
        for run in list(link.ping_runs.values()):
            link.finish_ping(run, reason="interrupted by pairing change")
        for recipient in list(link.report_requests):
            link.finish_report(recipient)
        link.pending.clear()
        link.incoming.clear()
        link.completed.clear()
        link.relay_orders.clear()
        link.remote = link.remote_revision = link.remote_order = None
        link.last_verified = link.last_verified_mono = None
        link.failed = False
        link.outage_notified = False
        link.outage_probe = None
        link.last_mode = None
        link.next_check = self.clock.monotonic()
        self.e.homeowner.transfer = None

    # Complete one coordinated operation and announce its outcome only after commit.
    def complete(self, warning=""):
        op = self.op
        action = op["action"]
        text = wording.pairing_pairing_completion(action)
        if warning:
            text += "\n" + warning
        self.tell(text)
        name = self.e.subscriptions.describe(op["initiator"])
        affected = op.get("identity", op.get("old", {})).get("name", "sibling")
        target = " " + display_phone(op["target"]) if op.get("target") else ""
        self.e.station_link.administrator_notice(
            wording.pairing_use_settings_pairing_over_wi_fi_to(
                action, affected, name, target, text
            ),
            exclude=op["initiator"],
        )
        self.state["pending"] = None
        self.state["completed_tx"] = op["tx"]
        self.save()
        self.event("Completed " + action)
        self.e.subscriptions.pairing_busy = False
        self.op = None

    # Fail a pre-activation attempt without replacing the existing relationship.
    def fail(self, reason):
        if not self.op.get("incoming") and self.op["action"] in ("ADD", "ENABLE"):
            self.send(self.op["target"], "pair_abort", {"tx": self.op["tx"]})
        self.tell(wording.pairing_pairing_change_did_not_complete_existing_monitoring(reason))
        self.event("Failed " + self.op["action"] + ": " + reason)
        self.state["candidate"] = None
        self.state["pending"] = None
        self.save()
        self.e.subscriptions.pairing_busy = False
        self.op = None

    # Process management phases using source and transaction checks before mutation.
    def receive(self, sender: str, payload: dict) -> bool:
        with self.lock:
            try:
                return self._receive(sender, payload)
            except OSError as exc:
                self.storage_failure(exc)
                return True

    # Handle messages that can arrive without a live operation before matching later steps.
    def _receive(self, sender: str, payload: dict) -> bool:
        kind = payload.get("kind", "")
        if not kind.startswith("pair_"):
            return False
        tx = payload.get("tx")
        if not isinstance(tx, str) or len(tx) != 12 or any(c not in "0123456789ABCDEF" for c in tx):
            raise ValueError("Invalid pairing transaction")

        if kind == "pair_abort":
            self._receive_abort(sender, tx)
        elif kind == "pair_resume_request":
            self._receive_resume_request(sender, payload)
        elif kind == "pair_offer":
            return self._receive_offer(sender, payload)
        elif kind == "pair_prepare_change":
            self._receive_prepare_change(sender, payload)
        elif kind == "pair_detach":
            self._receive_detach(sender, tx)
        else:
            self._receive_progress(sender, payload)
        return True

    # A final reply can be lost even after a restart. Replay it without repeating the commit.
    def _receive_progress(self, sender: str, payload: dict) -> None:
        kind, tx = payload["kind"], payload["tx"]
        if kind in ("pair_finish", "pair_apply_change") and tx == self.state.get("completed_tx"):
            self.reply(sender, "pair_finished" if kind == "pair_finish" else "pair_changed", tx)
            return

        # During replacement the endpoint changes to the former sibling for the detach step.
        op = self.op
        if not op or tx != op["tx"] or sender != op.get("endpoint", op["target"]):
            return
        if kind in ("pair_busy", "pair_error"):
            self.fail(
                payload.get(
                    "reason",
                    "A pairing change is already in progress at the sibling. Try again shortly",
                )
            )
        elif kind == "pair_detached" and op["phase"] == "detach":
            self.complete()
        elif op["incoming"]:
            self._advance_responder(sender, payload, op)
        else:
            self._advance_initiator(sender, payload, op)

    # The responder stages a proposed list and waits for the initiator to request commitment.
    def _advance_responder(self, sender: str, payload: dict, op: dict) -> None:
        kind, phase = payload["kind"], op["phase"]
        if kind == "pair_ready" and phase == "confirmed" and payload.get("list_choice") is True:
            op.pop("kind", None)
            self.state["pending"] = copy.deepcopy(op)
            self.save()
        elif kind == "pair_list":
            self._stage_candidate_list(sender, payload, op)
        elif kind == "pair_activate" and phase == "prepared":
            self.reply(sender, "pair_activated", op["tx"])
        elif kind == "pair_finish" and phase == "prepared":
            self._finish_candidate(sender, op)
        elif kind == "pair_apply_change" and phase == "change":
            self._apply_service_change(sender, op)

    # The initiator drives each step and saves its next request before sending it.
    def _advance_initiator(self, sender: str, payload: dict, op: dict) -> None:
        kind, phase = payload["kind"], op["phase"]
        if kind == "pair_ready":
            op["identity"] = self.peer_identity(payload.get("identity"), sender)
            if phase == "offer" and op["action"] == "ADD":
                op["phase"] = "approval"
                op.pop("kind", None)
                self.tell(wording.pairing_within_30_minutes(op))
        elif kind == "pair_confirmed":
            self._receive_confirmation(sender, payload, op)
        elif kind == "pair_staged" and phase == "list":
            if not self.unchanged_list(op["local_revision"]):
                return
            self.tell(wording.PAIRING_PHONE_LIST_COPIED_CHECKING_THAT_BOTH_MONITORS)
            self.stage("activate", "pair_activate", durable=True)
        elif kind == "pair_activated" and phase == "activate":
            self.stage("finish", "pair_finish", durable=True)
        elif kind == "pair_finished" and phase == "finish":
            self._finish_initiator(op)
        elif kind == "pair_change_ready" and phase == "prepare_change":
            self.stage("apply_change", "pair_apply_change", {"action": op["action"]}, durable=True)
        elif kind == "pair_changed" and phase == "apply_change":
            self._apply_service_change(sender, op)

    # Both sides use the action approved during preparation. Only the responder sends a receipt.
    def _apply_service_change(self, sender: str, op: dict) -> None:
        if op["action"] == "DISABLE":
            previous = self.e.c["partner"] if op["incoming"] else op["old"]
            partner = {**previous, "service": "disabled"}
        else:
            partner = {"service": "removed", "name": self.e.station_link.name}
        self.commit(partner)
        if op["incoming"]:
            self.state["completed_tx"] = op["tx"]
            self.save()
            self.reply(sender, "pair_changed", op["tx"])
            self.op = None
        else:
            self.complete()

    # A retry can continue its own operation. A competing transaction must wait.
    def _reject_conflict(self, sender: str, tx: str) -> bool:
        if not self.op or self.op["tx"] == tx:
            return False
        self.reply(sender, "pair_busy", tx)
        return True

    # An abort can undo the last activation or cancel an incoming operation still in progress.
    def _receive_abort(self, sender: str, tx: str) -> None:
        rollback = self.state.get("rollback")
        op = self.op
        if (
            rollback
            and rollback.get("tx") == tx
            and rollback.get("peer") == sender
            and self.state.get("completed_tx") == tx
        ):
            self.commit(rollback["partner"], rollback["records"])
            self.state["rollback"] = None
            self.save()
            self.op = None
        elif op and op["incoming"] and op["tx"] == tx and op["target"] == sender:
            self.state["candidate"] = None
            self.state["pending"] = None
            self.save()
            self.op = None
            self.e.subscriptions.pairing_busy = False

    # Lift Station coordinates resumption even when Sand Filter requests it.
    def _receive_resume_request(self, sender: str, payload: dict) -> None:
        if sender != self.e.station_link.number or self.e.c.get("station_role") != "lakeside":
            return
        initiator = phone_number(payload.get("initiator", ""))
        reply = self.command(initiator, "PAIR ENABLE", web=True)
        if reply:
            self.e.sms(self.clock.time(), reply, recipient=initiator)

    # Guided enrollment has its own approval checks. Only unkeyed partners use the older offer.
    def _receive_offer(self, sender: str, payload: dict) -> bool:
        if "enrollment" in payload:
            return self.e.monitor_setup.accept_offer(sender, payload)
        if self.e.monitor_setup.out_of_service or self.state["partner"].get("key_id"):
            return True
        tx = payload["tx"]
        identity = self.peer_identity(payload.get("identity"), sender)
        initiator = phone_number(payload.get("initiator", ""))
        code = payload.get("code")
        if not isinstance(code, str) or len(code) != 6 or not code.isdigit():
            raise ValueError("Invalid approval code")
        if self._reject_conflict(sender, tx):
            return True
        if self.e.station_link.number not in (None, sender) and not (
            self.e.subscriptions.cached_records().get(initiator, {}).get("administrator")
        ):
            self.reply(
                sender,
                "pair_error",
                tx,
                reason="Candidate is already paired; its administrator must approve replacement",
            )
            return True
        if not self.op:
            self.op = {
                "tx": tx,
                "incoming": True,
                "target": sender,
                "initiator": initiator,
                "code": code,
                "identity": identity,
                "phase": "approval",
                "expires": self.clock.monotonic() + 1800,
                "action": "ADD",
            }
        self.reply(sender, "pair_ready", tx, identity=self.identity())
        if payload.get("resume") and self.e.station_link.number == sender:
            self.approve_list()
        return True

    # Check the current partner and local administrator before preparing DISABLE or REMOVE.
    def _receive_prepare_change(self, sender: str, payload: dict) -> None:
        if sender != self.e.station_link.number:
            return
        tx = payload["tx"]
        initiator = phone_number(payload.get("initiator", ""))
        if not self.e.subscriptions.cached_records().get(initiator, {}).get("administrator"):
            raise ValueError("Pair change requester is not an administrator")
        if self._reject_conflict(sender, tx):
            return
        action = payload.get("action")
        if action not in ("DISABLE", "REMOVE"):
            raise ValueError("Invalid pairing change")
        if not self.op:
            self.op = {
                "tx": tx,
                "incoming": True,
                "target": sender,
                "initiator": initiator,
                "action": action,
                "phase": "change",
                "expires": self.clock.monotonic() + 600,
            }
        self.reply(sender, "pair_change_ready", tx)

    # The former sibling must record removal before acknowledging its replacement.
    def _receive_detach(self, sender: str, tx: str) -> None:
        if sender != self.e.station_link.number or self._reject_conflict(sender, tx):
            return
        self.commit({"service": "removed", "name": self.e.station_link.name})
        self.reply(sender, "pair_detached", tx)

    # Freeze both lists once. A repeated confirmation must not restart the choice timer.
    def _receive_confirmation(self, sender: str, payload: dict, op: dict) -> None:
        tx = op["tx"]
        if op["phase"] == "list_choice":
            self.reply(sender, "pair_ready", tx, identity=self.identity(), list_choice=True)
            return
        if op["phase"] not in ("offer", "approval"):
            return
        peer = self.validate_records(payload)
        local = self.freeze_list()
        op.update(
            local_records=local,
            peer_records=peer,
            local_revision=list_revision(local),
            peer_revision=list_revision(peer),
        )
        if op["action"] == "ADD" and local and peer:
            op["phase"] = "list_choice"
            op["expires"] = self.clock.monotonic() + 600
            op.pop("kind", None)
            op.pop("body", None)
            self.state["pending"] = copy.deepcopy(op)
            self.save()
            self.reply(sender, "pair_ready", tx, identity=self.identity(), list_choice=True)
        else:
            self.choose_list("lakeside" if op["action"] == "ENABLE" or local else "sand_filter")

    # Save the candidate's copy before telling the initiator it is ready for activation.
    def _stage_candidate_list(self, sender: str, payload: dict, op: dict) -> None:
        tx = op["tx"]
        if op["phase"] not in ("confirmed", "prepared"):
            raise ValueError("Pairing has not been approved")
        records = self.validate_records(payload)
        if payload.get("base_revision") != op.get("local_revision"):
            self.fail(wording.PAIRING_SUBSCRIBER_LIST_REVIEW_DOES_NOT_MATCH_START)
            return
        if not self.unchanged_list(op["local_revision"]):
            return
        op["records"] = records
        op["phase"] = "prepared"
        op.pop("kind", None)
        op.pop("body", None)
        self.state["pending"] = None
        self.state["candidate"] = copy.deepcopy(op)
        self.save()
        self.reply(sender, "pair_staged", tx)

    # Keep the prior relationship for rollback if the initiator never gets our final reply.
    def _finish_candidate(self, sender: str, op: dict) -> None:
        tx = op["tx"]
        if not self.unchanged_list(op["local_revision"]):
            return
        identity = op["identity"]
        self.state["rollback"] = {
            "tx": tx,
            "peer": sender,
            "partner": copy.deepcopy(self.e.c.get("partner", {})),
            "records": self.e.subscriptions.cached_records(),
        }
        partner = {"name": identity["name"], "number": sender, "service": "enabled"}
        self.e.monitor_setup.install_enrollment(op, partner)
        self.state["completed_tx"] = tx
        self.commit(partner, op["records"])
        if op.get("key"):
            self.e.monitor_setup.resume_service()
        self.reply(sender, "pair_finished", tx)
        self.op = None
        self.e.subscriptions.pairing_busy = False

    # Switch only after the candidate confirms. Replacement can still need a detach reply.
    def _finish_initiator(self, op: dict) -> None:
        tx = op["tx"]
        if not self.unchanged_list(op["local_revision"], list_revision(op["records"])):
            return
        identity = op["identity"]
        partner = {
            **op["old"],
            "name": identity["name"],
            "number": identity["number"],
            "service": "enabled",
        }
        self.e.monitor_setup.install_enrollment(op, partner)
        self.commit(partner, op["records"])
        if op.get("key"):
            self.e.monitor_setup.resume_service()
            self.state["pending"] = None
            self.state["completed_tx"] = tx
            self.save()
            self.e.subscriptions.pairing_busy = False
            self.op = None
            self.e.monitor_setup.connected(op["initiator"], tx)
            return
        old = op["old"].get("number")
        if old and old != op["target"]:
            self.stage("detach", "pair_detach", target=old, durable=True)
        else:
            self.complete()

    # Retry management independently of sampling; abandon only pre-commit attempts.
    def poll(self):
        with self.lock:
            try:
                if self.runtime_error and self.op:
                    if self.clock.monotonic() > self.op["expires"]:
                        self.tell(wording.PAIRING_PAIRING_STOPPED_BECAUSE_SETTINGS_COULD_NOT_BE)
                        self.op = None
                        self.state["pending"] = None
                        self.state["candidate"] = None
                        self.e.subscriptions.pairing_busy = False
                        return
                    if self.clock.monotonic() < self.storage_retry_at:
                        return
                    self.save()
                return self._poll()
            except (OSError, ValueError, TypeError, KeyError) as exc:
                self.storage_failure(exc)

    # Serialize poll state transitions while keeping modem I/O queued.
    def _poll(self):
        op = self.op
        if not op:
            return
        mono = self.clock.monotonic()
        if mono > op["expires"]:
            self.fail(wording.pairing_timed_out_while(op))
            return
        if (
            (op.get("incoming") and op.get("kind") != "pair_confirmed")
            or not op.get("kind")
            or mono < op.get("deadline", 0)
        ):
            return
        if op["tries"] >= 3:
            if op["action"] in ("DISABLE", "REMOVE"):
                partner = (
                    {**op["old"], "service": "disabled"}
                    if op["action"] == "DISABLE"
                    else {"service": "removed", "name": self.e.station_link.name}
                )
                self.commit(partner)
                self.complete(
                    "The sibling could not be updated. Apply the same change there before testing it in the shop."
                )
                return
            if op["phase"] == "detach":
                self.complete(
                    "Previous sibling removal could not be confirmed. Mark it out of service separately."
                )
                return
            self.event(wording.pairing_timed_out_while(op))
            name = (op.get("identity") or {}).get("name")
            if not name and op["target"] == self.e.station_link.number:
                name = self.e.station_link.name
            self.fail(wording.pairing_no_response(name or display_phone(op["target"])))
            return
        op["tries"] += 1
        op["deadline"] = mono + 30
        self.send(op["endpoint"], op["kind"], op["body"])
