"""Enrollment and decommissioning over the bounded station SMS link."""

import hashlib
import hmac
import json
import os
from pathlib import Path
from core.installation_files import counter_directory, SNAPSHOT_FILES
import re
import secrets
import threading

from core import sms_text as wording
from core.counter_snapshots import checksum
from core.durable_records import read_pair, write_pair, present, erase, ERRORS
from core.storage import replace_durable
from core.subscriptions import phone_number

from core.configuration import STATION_NAMES as ROLES

APPROVAL_SECONDS = 600
PROBE_SECONDS = 90
UNSIGNED = {"probe", "ready", "refused"}


def checked_record(path):
    with path.open("rb") as source:
        raw = source.read(16385)
        if len(raw) > 16384:
            raise ValueError("Oversized monitor record")
        value = json.loads(raw)
    if not isinstance(value, dict) or value.pop("crc32", None) != checksum(value):
        raise ValueError("Invalid saved monitor record")
    return value


def save_record(path, value):
    replace_durable(path, json.dumps({**value, "crc32": checksum(value)}, sort_keys=True))


# Reject malformed lifecycle records before they can enable or erase a station.
def validate_retirement(state):
    if state.get("phase") not in ("erase", "quiet", "activating"):
        raise ValueError("Invalid retirement phase")
    if state["phase"] != "activating" and not isinstance(state.get("tx"), str):
        raise ValueError("Invalid retirement identity")
    if "receipt_key" in state and (
        not isinstance(state["receipt_key"], str)
        or not re.fullmatch("[0-9a-f]{64}", state["receipt_key"])
        or not isinstance(state.get("deadline"), (int, float))
    ):
        raise ValueError("Invalid retirement receipt")


# A missing or damaged remote transaction never authorizes a removal.
def validate_removal(state):
    for key in ("tx", "peer", "receipt_key", "request_key"):
        if not isinstance(state.get(key), str) or not state[key]:
            raise ValueError("Invalid removal transaction")
    for key in ("deadline", "next"):
        if type(state.get(key)) not in (int, float):
            raise ValueError("Invalid removal deadline")


def durable_unlink(path):
    if path.exists():
        path.unlink()
        descriptor = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def message_tag(key, source, target, identifier, schema, raw):
    context = "\n".join(("septic-link-v1", source, target, identifier, schema)).encode()
    return hmac.new(bytes.fromhex(key), context + b"\n" + raw, hashlib.sha256).digest()[:16]


class MonitorSetup:
    def __init__(self, engine):
        self.e = engine
        self.link = engine.station_link
        self.pairing = engine.pairing
        self.lock = self.pairing.lock
        # Only ordinary command execution and installation transitions share this gate.
        self.command_lock = threading.Lock()
        self._installation = object()
        self.base = engine.subscriptions.path
        self.key_paths = [Path(str(self.base) + f".monitor-key-{slot}.json") for slot in ("a", "b")]
        self.retirement_path = Path(str(self.base) + ".monitor-retirement.json")
        self.removal_path = Path(str(self.base) + ".monitor-removal.json")
        self.audit_path = Path(str(self.base) + ".monitor-audit.json")
        self.readiness_path = Path(str(self.base) + ".monitor-readiness.json")
        self.ready_number = ""
        try:
            self.ready_number = phone_number(
                read_pair(self.readiness_path, repair=True)[1]["number"]
            )
        except ERRORS:
            pass
        self.key = None
        self.context = None
        self.config_path = None
        self.request = self.invitation = None
        self.removal = self.retirement = None
        self.result = ""
        self.retry_at = self.next_receipt = 0
        self.reject_at = float("-inf")
        self.next_probe = {}
        self.key_fault = False
        self.out_of_service = present(self.retirement_path)
        try:
            if self.out_of_service:
                self.retirement = read_pair(self.retirement_path, validate_retirement, repair=True)[
                    1
                ]
            if present(self.removal_path):
                self.removal = read_pair(self.removal_path, validate_removal, repair=True)[1]
        except ERRORS:
            self.result = (
                "Saved removal information is unreadable. Service confirmation is required."
            )
        if self.removal and self.link.number == self.removal.get("peer"):
            self.forget_partner()
        completing = (
            self.retirement
            and self.retirement.get("phase") == "activating"
            and self.retirement.get("pair") == self.pairing.state["partner"].get("key_id")
        )
        if not self.out_of_service or completing:
            self.check_keys()
        if completing and self.key:
            self.resume_service()
        from core.identity_recovery import IdentityRecovery

        self.identity_recovery = IdentityRecovery(self)

    # Capture an opaque identity, independent of changes to this installation's partner.
    def installation(self):
        with self.e.lock:
            return self._installation

    # A deliberately erased unit may run setup checks after its new station is chosen.
    def reinitializing(self):
        return bool(
            self.out_of_service
            and self.retirement
            and self.retirement.get("phase") == "quiet"
            and self.e.c.get("station_role") in ROLES
            and not self.e.c.get("commissioning_enabled")
        )

    def allow_first_setup(self) -> bool:
        """Only a completed erase followed by deliberate station assignment permits reuse."""
        return self.reinitializing() and bool(self.e.c.get("setup_pending"))

    def prepare_first_activation(self) -> None:
        """The installer holds both setup gates and has saved the new administrator.

        Clear the old marker before commissioning. An interruption leaves setup pending,
        so the same administrator can retry without replacing a subscriber list.
        """
        if self.out_of_service:
            if not self.allow_first_setup():
                raise ValueError("Finish reinitializing this monitor before setup")
            erase(self.retirement_path)
            with self.e.lock:
                self._installation = object()
                self.retirement = None
                self.out_of_service = False
                self.result = ""

    # Validate both key copies and bind recovery to a finalized current relationship.
    def check_keys(self):
        from core.identity_recovery import read_context, valid_context

        identifier = self.pairing.state["partner"].get("key_id")
        self.context = None
        if not identifier:
            self.key = None
            if self.pairing.restore_error and not self.out_of_service and not self.removal:
                self.context = read_context(self.key_paths)
            return
        valid = []
        for path in self.key_paths:
            try:
                record = checked_record(path)
                if record["pair"] != identifier or not re.fullmatch("[0-9a-f]{64}", record["key"]):
                    raise ValueError("Key belongs to a different pairing")
                valid.append((path, record))
            except ERRORS:
                continue
        if not valid or any(record["key"] != valid[0][1]["key"] for _, record in valid):
            self.key = None
            self.key_fault = True
            self.link.enabled = False
            self.link.remote = None
            return
        self.key = valid[0][1]["key"]
        self.key_fault = False
        self.link.enabled = bool(self.link.number)
        record = {"pair": identifier, "key": self.key}
        if (
            not self.out_of_service
            and not self.pairing.restore_error
            and not self.pairing.op
            and self.link.active
        ):
            try:
                context = valid_context(
                    {
                        "own": phone_number(self.e.c["station_number"]),
                        "peer": self.link.number,
                        "role": self.e.c.get("station_role"),
                        "service": "enabled",
                    }
                )
                record["context"] = context
                self.context = record
            except ERRORS:
                pass
        elif not self.out_of_service and not self.pairing.restore_error and self.link.active:
            # A prior finalized context may survive a non-destructive in-progress transaction.
            old = read_context(self.key_paths)
            if old and old["pair"] == identifier and old["key"] == self.key:
                self.context = old
                record = old
        # Repair or upgrade both only when bytes differ; valid good generations are retained.
        for path in self.key_paths:
            if not any(slot == path and saved == record for slot, saved in valid):
                try:
                    save_record(path, record)
                except OSError:
                    self.result = "Only one copy of the pairing key is readable."

    def accept_key(self, identifier, key):
        # A staged key must match the relationship ID before it can be used on restart.
        record = {"pair": identifier, "key": key}
        for path in self.key_paths:
            save_record(path, record)
            if checked_record(path) != record:
                raise OSError("Could not verify saved pairing key")
        self.key = key
        self.key_fault = False

    def current_key(self, peer, payload):
        action = payload.get("action")
        if payload["kind"] == "monitor_setup":
            from core.identity_recovery import ACTIONS

            if action in ACTIONS:
                context = getattr(self, "identity_recovery", None)
                record = context.context() if context is not None else None
                return record["key"] if record and peer == record["context"]["peer"] else None
            if action in UNSIGNED:
                return None
            if (
                action == "remove"
                and peer == self.link.number
                and self.key
                and isinstance(payload.get("tx"), str)
            ):
                return self.removal_key(self.key, payload["tx"], b"request")
            if (
                action == "removed"
                and self.removal
                and self.removal["peer"] == peer
                and self.removal["tx"] == payload.get("tx")
            ):
                return self.removal["receipt_key"]
        op = self.pairing.op
        if payload["kind"].startswith("pair_"):
            if payload["kind"] == "pair_offer" and payload.get("enrollment"):
                return None
            if (
                op
                and op.get("tx") == payload.get("tx")
                and op.get("target") == peer
                and op.get("key")
            ):
                return op["key"]
        return self.key if peer == self.link.number else None

    def signer(self, identifier, peer, payload, key=None):
        key = key or self.current_key(peer, payload)
        if key:
            own = phone_number(self.e.c["station_number"])
            return lambda schema, raw: message_tag(key, own, peer, identifier, schema, raw)
        return None

    def verify(self, sender, identifier, schema, raw, tag, payload):
        key = self.current_key(sender, payload)
        if key:
            expected = message_tag(
                key, sender, phone_number(self.e.c["station_number"]), identifier, schema, raw
            )
            if tag is None or not hmac.compare_digest(tag, expected):
                self.audit_rejected(sender, payload)
                raise ValueError("Partner message authentication failed")
            return
        setup = payload["kind"] == "monitor_setup"
        if tag is not None or (setup and payload.get("action") not in UNSIGNED):
            self.audit_rejected(sender, payload)
            raise ValueError("Partner authentication is unavailable")
        if sender == self.link.number and self.pairing.state["partner"].get("key_id"):
            if not setup and not (payload["kind"] == "pair_offer" and payload.get("enrollment")):
                raise ValueError("Partner authentication is unavailable")

    def send(self, peer, action, tx, key=None, on_submitted=None, **fields):
        self.link.emit(
            self.link.transfer_id(),
            {"kind": "monitor_setup", "action": action, "tx": tx, **fields},
            recipient=peer,
            key=key,
            on_submitted=on_submitted,
        )

    def begin(self, number, join):
        with self.lock:
            if self.out_of_service and (
                not self.retirement or self.retirement.get("phase") != "quiet"
            ):
                raise ValueError("Finish reinitializing this monitor before setup")
            number = phone_number(number)
            own = phone_number(self.e.c.get("station_number", ""))
            if number == own or self.e.c.get("station_role") not in ROLES:
                raise ValueError("Set the station role and enter the other monitor’s number")
            if join and (self.link.number or self.e.subscriptions.cached_records()):
                raise ValueError("Use a fresh monitor for Initial Setup")
            if self.request and self.request["expires"] > self.e.clock.monotonic():
                raise ValueError("A setup check is already in progress")
            tx = secrets.token_hex(6).upper()
            self.request = {
                "target": number,
                "tx": tx,
                "join": join,
                "expires": self.e.clock.monotonic() + PROBE_SECONDS,
            }
            self.result = "Waiting for the other monitor."
            self.send(number, "probe", tx, identity=self.pairing.identity(), join=join)
            return self.view()

    def view(self):
        request = self.request or {}
        message = wording.MONITOR_REINITIALIZE_REQUIRED if self.key_fault else self.result
        result = {
            "message": message,
            "out_of_service": self.out_of_service,
            "allow_first_setup": self.allow_first_setup(),
            "active": self.link.active,
            "joining": bool(request.get("join")),
            "approved": bool(
                request and self.pairing.op and self.pairing.op.get("tx") == request.get("tx")
            ),
            "partner": self.link.name if self.link.number else "",
            "own_name": self.e.c.get("system_name", "This monitor"),
            "number": request.get("target", self.ready_number),
            "approval": request.get("code", ""),
        }
        if request.get("identity"):
            result["role"] = ROLES[self.e.c["station_role"]]
        return result

    def approve(self, sender, words):
        if len(words) != 3 or words[1] != "APPROVE":
            return "Initial Setup and Remove Monitor are available through Service Sign-In."
        with self.lock:
            if not self.e.subscriptions.administrator_info(sender)[1]:
                return "Only a registered administrator can approve adding a monitor."
            invite = self.invitation
            if (
                not invite
                or invite["expires"] <= self.e.clock.monotonic()
                or not hmac.compare_digest(words[2], invite["code"])
            ):
                return "The setup approval is invalid or has expired."
            if self.link.number or self.pairing.op:
                return (
                    "The current partner needs to be removed or the pending setup completed first."
                )
            self.invitation = None
            key = secrets.token_hex(32)
            self.pairing.op = {
                "tx": invite["tx"],
                "action": "ADD",
                "target": invite["target"],
                "initiator": sender,
                "expires": invite["expires"],
                "old": {},
                "identity": invite["identity"],
                "incoming": False,
                "key": key,
            }
            self.pairing.stage(
                "offer",
                "pair_offer",
                {
                    "identity": self.pairing.identity(),
                    "initiator": sender,
                    "code": invite["code"],
                    "enrollment": key,
                    "site": self.e.c.get("site_name", ""),
                },
            )
            return "Approval received. The monitors are connecting."

    def accept_offer(self, sender, payload):
        request = self.request
        key = payload["enrollment"]
        if (
            not request
            or request["target"] != sender
            or request["tx"] != payload["tx"]
            or request["expires"] <= self.e.clock.monotonic()
            or not request.get("code")
            or request["code"] != payload.get("code")
            or not isinstance(key, str)
            or not re.fullmatch("[0-9a-f]{64}", key)
            or self.e.subscriptions.cached_records()
            or self.link.number
        ):
            raise ValueError("No matching approved installation")
        if self.pairing.op:
            return True
        identity = self.pairing.peer_identity(payload.get("identity"), sender)
        if identity != request["identity"]:
            raise ValueError("The responding monitor identity changed during setup")
        site = payload.get("site", "")
        if not isinstance(site, str) or len(site) > 60 or any(ord(c) < 32 for c in site):
            raise ValueError("Invalid site name")
        self.pairing.op = {
            "tx": request["tx"],
            "action": "ADD",
            "target": sender,
            "initiator": phone_number(payload["initiator"]),
            "expires": request["expires"],
            "identity": identity,
            "incoming": True,
            "key": key,
            "site": site,
        }
        self.pairing.approve_list()
        self.result = "Approval received. Copying settings and subscribers."
        return True

    def install_enrollment(self, op, partner):
        if not op.get("key"):
            return
        self.accept_key(op["tx"], op["key"])
        partner["key_id"] = op["tx"]
        if "site" in op and not self.config_path:
            with self.e.lock:
                self.e.c["site_name"] = op["site"]
        if "site" in op and self.config_path:
            from core.configuration import load, write, transaction

            with transaction(self.config_path):
                c = load(self.config_path)
                c["site_name"] = op["site"]
                c.pop("setup_pending", None)
                c["commissioning_enabled"] = True
                write(self.config_path, c)
                with self.e.lock:
                    self.e.c["site_name"] = op["site"]
                    self.e.c.pop("setup_pending", None)
                    self.e.c["commissioning_enabled"] = True
                if hasattr(self.e, "control"):
                    self.e.control.saved_config = c
        if self.out_of_service:
            self.retirement = {"phase": "activating", "pair": op["tx"]}
            write_pair(self.retirement_path, self.retirement)

    def resume_service(self):
        erase(self.retirement_path)
        with self.command_lock, self.e.lock:
            if self.out_of_service:
                self._installation = object()
            self.retirement = None
            self.out_of_service = False
        if self.removal:
            erase(self.removal_path)
            self.removal = None
        self.result = "The monitors are connected."
        self.request = None
        self.check_keys()

    def connected(self, recipient, tx):
        if self.link.role == "lakeside":
            names = (self.e.c["system_name"], self.link.name)
            self.e.homeowner.request(
                recipient, prefix=f"The {names[0]} and {names[1]} monitors are connected."
            )
        else:
            self.send(self.link.number, "connected", tx, recipient=recipient)

    def receive(self, sender, payload):
        tx, action = payload.get("tx"), payload.get("action")
        if not isinstance(tx, str) or not re.fullmatch("[0-9A-F]{12}", tx):
            raise ValueError("Invalid monitor request")
        with self.lock:
            from core.identity_recovery import ACTIONS

            if action in ACTIONS:
                return self.identity_recovery.receive(sender, payload)
            now = self.e.clock.monotonic()
            if action == "probe":
                if self.out_of_service or now < self.next_probe.get(sender, 0):
                    return True
                self.next_probe = {n: t for n, t in self.next_probe.items() if t > now}
                if len(self.next_probe) >= 8:
                    return True
                self.next_probe[sender] = now + 15
                try:
                    identity = self.pairing.peer_identity(payload.get("identity"), sender)
                except ValueError:
                    self.send(
                        sender, "refused", tx, reason="The monitors must have complementary roles."
                    )
                    return True
                if payload.get("join") is True:
                    if (
                        self.link.number
                        or self.pairing.op
                        or (self.invitation and self.invitation["expires"] > now)
                    ):
                        self.send(
                            sender,
                            "refused",
                            tx,
                            reason="The current partner needs to be removed or the pending setup completed first.",
                        )
                        return True
                    code = secrets.token_hex(8).upper()
                    self.invitation = {
                        "tx": tx,
                        "target": sender,
                        "identity": identity,
                        "code": code,
                        "expires": now + APPROVAL_SECONDS,
                    }
                else:
                    code = ""
                self.send(sender, "ready", tx, identity=self.pairing.identity(), code=code)
            elif action in ("ready", "refused"):
                request = self.request
                if (
                    not request
                    or request["tx"] != tx
                    or request["target"] != sender
                    or request["expires"] <= now
                ):
                    return True
                if action == "refused":
                    self.result = str(
                        payload.get("reason", "The other monitor could not start setup.")
                    )[:160]
                    self.request = None
                    return True
                identity = self.pairing.peer_identity(payload.get("identity"), sender)
                code = payload.get("code", "")
                if request["join"] and (
                    not isinstance(code, str) or not re.fullmatch("[0-9A-F]{16}", code)
                ):
                    raise ValueError("Invalid approval code")
                request.update(identity=identity, code=code, expires=now + APPROVAL_SECONDS)
                if request["join"]:
                    self.result = f"Join {identity['name']} as {ROLES[self.e.c['station_role']]}."
                else:
                    self.ready_number = sender
                    write_pair(self.readiness_path, {"number": sender}, limit=16384)
                    self.result = f"Two-way texting works with {identity['name']}. The station roles match the installation."
                    self.request = None
            elif action == "connected":
                if (
                    sender == self.link.number
                    and self.link.role == "lakeside"
                    and tx == self.pairing.state["partner"].get("key_id")
                    and tx != self.pairing.state.get("status_sent")
                ):
                    self.pairing.state["status_sent"] = tx
                    self.pairing.save()
                    self.connected(phone_number(payload["recipient"]), tx)
            elif action == "remove":
                self.receive_remove(sender, tx, payload)
            elif (
                action == "removed"
                and self.removal
                and self.removal["tx"] == tx
                and self.removal["peer"] == sender
            ):
                self.audit("Remote shutdown and erasure confirmed.", sender, tx)
                self.result = "Shutdown and erasure confirmed."
                erase(self.removal_path)
                self.removal = None
            return True

    def audit_rejected(self, sender, payload):
        now = self.e.clock.monotonic()
        if (
            payload["kind"] != "monitor_setup"
            or payload.get("action") != "remove"
            or sender != self.link.number
            or now < self.reject_at + 300
        ):
            return
        self.reject_at = now
        try:
            self.audit("Removal authentication rejected.", sender, str(payload.get("tx", ""))[:12])
        except OSError:
            pass

    def audit(self, result, sender, tx):
        # Keep a single bounded, private record outside the erased configuration.
        try:
            previous = checked_record(self.audit_path).get("records", [])
            if not isinstance(previous, list):
                raise ValueError("Invalid audit record")
        except (OSError, ValueError, TypeError):
            previous = []
        entry = {"time": self.e.clock.time(), "sender": sender, "request": tx, "result": result}
        save_record(self.audit_path, {"records": (previous + [entry])[-8:]})

    def forget_partner(self):
        self.pairing.op = None
        self.pairing.state.update(previous=None, pending=None, rollback=None)
        self.pairing.commit({"service": "absent"}, retain_previous=False)
        self.key = None
        self.context = None
        self.key_fault = False
        recovery = getattr(self, "identity_recovery", None)
        if recovery:
            recovery.clear()
        else:
            erase(Path(str(self.base) + ".monitor-mirror.json"))
        for path in self.key_paths:
            durable_unlink(path)
        # The receive and progress workers change this link state under the engine lock.
        with self.e.lock:
            self.link.incoming.clear()
            self.link.completed.clear()
            self.link.relay_orders.clear()
            self.link.remote_order = None
            self.link.last_verified = self.link.last_verified_mono = None

    @staticmethod
    def removal_key(key, tx, purpose):
        return hmac.new(
            bytes.fromhex(key), b"removal:" + purpose + b":" + tx.encode(), hashlib.sha256
        ).hexdigest()

    def remove(self, which):
        with self.lock:
            remote = self.link.number
            if which not in ("local", "partner") or (which == "partner" and not remote):
                raise ValueError("Choose the monitor to remove")
            tx = secrets.token_hex(6).upper()
            key = self.key
            self.audit("Service Sign-In removal requested.", remote, tx)
            if remote and key:
                receipt = self.removal_key(key, tx, b"receipt")
                request_key = self.removal_key(key, tx, b"request")
                if which == "partner":
                    self.removal = {
                        "peer": remote,
                        "tx": tx,
                        "receipt_key": receipt,
                        "request_key": request_key,
                        "deadline": self.e.clock.time() + 180,
                        "next": self.e.clock.time() + 30,
                    }
                    write_pair(self.removal_path, self.removal)
                self.send(
                    remote,
                    "remove",
                    tx,
                    key=request_key,
                    which="remote" if which == "partner" else "sender",
                )
            if which == "local":
                self.retire({"tx": tx})
                self.result = "This monitor is out of service. Its setup has been erased."
            else:
                self.forget_partner()
                self.result = "This monitor is operating independently. Remote shutdown and erasure are unconfirmed."
            return self.view()

    def receive_remove(self, sender, tx, payload):
        if (
            sender != self.link.number
            or not self.key
            or payload.get("which") not in ("remote", "sender")
        ):
            return
        if payload["which"] == "sender":
            self.audit("Authenticated partner took itself out of service.", sender, tx)
            self.forget_partner()
            return
        state = {
            "tx": tx,
            "peer": sender,
            "receipt_key": self.removal_key(self.key, tx, b"receipt"),
            "deadline": self.e.clock.time() + 180,
        }
        self.audit("Authenticated removal received.", sender, tx)
        self.retire(state)

    def retire(self, state):
        # Finish an in-flight command before erasure. Never wait for it under the engine lock.
        with self.command_lock, self.e.lock:
            self._installation = object()
            self.out_of_service = True
            self.retirement = {**state, "phase": "erase"}
            self.e.messages.retire()
        # Suspend admission before committing retirement; do not hold the observation lock over flash.
        write_pair(self.retirement_path, self.retirement)
        self.finish_retirement()

    def finish_retirement(self):
        if not self.config_path or not self.retirement or self.retirement.get("phase") != "erase":
            return
        from core.configuration import load, write, profile_defaults, materialize, transaction

        # Ensure an earlier failed retirement marker is committed before erasing data.
        write_pair(self.retirement_path, self.retirement)
        with transaction(self.config_path):
            c = load(self.config_path)
            role = c.get("panel_profile", "lakeside")
            c.update(profile_defaults(role))
            # Restore the release defaults, including both pump switches, for RAM and disk.
            c = materialize(c)
            c["partner"] = {"service": "absent"}
            c.update(
                station_role="standalone",
                system_name="New Monitor",
                site_name="",
                recipients=[],
                power_cycle_output_active=None,
                commissioning_enabled=False,
            )
            for field in (
                "setup_pending",
                "recovery_flags",
                "recovery_identity_revision",
                "_configuration_lost",
                "_identity_revision",
            ):
                c.pop(field, None)
            write(self.config_path, c)
            if hasattr(self.e, "control"):
                self.e.control.saved_config = c
        self.forget_partner()
        self.e.visits.retire()
        erase(self.e.texts_path)
        with self.e.lock:
            self.e.texts_off = False
            self.e.text_generation += 1
        erase(self.readiness_path)
        self.ready_number = ""
        with self.e.subscriptions.transaction():
            self.e.subscriptions.save({}, confirmed=True)
            self.e.subscriptions.pending_admin.clear()
            self.e.subscriptions.admin_notices.clear()
            for suffix in (".bak", ".recovery.json"):
                durable_unlink(Path(str(self.base) + suffix))
        with self.e.counter_store.lock, self.e.episodes.writer:
            self.e.counter_store.retired = True
            self.e.episodes.enabled = False
            directory = counter_directory(c)
            for name in SNAPSHOT_FILES:
                (directory / name).unlink(missing_ok=True)
            if directory.exists():
                descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(descriptor)
                finally:
                    os.close(descriptor)
        with self.e.lock:
            self.e.household.reset()
            self.e.homeowner.pending.clear()
            self.e.homeowner.web_result = None
            self.e.manual_reboot.pending = None
            self.e.c["panel"]["pump_modes"] = dict(c["panel"]["pump_modes"])
            self.e.outbox.clear()
            self.e.events.clear()
            self.e.s.update(
                alarms={},
                last_abnormal=None,
                high_water_condition=None,
                inputs=None,
                quality="stopped",
            )
            for stats in self.e.s["pumps"].values():
                stats.update(
                    starts=0, observed_runtime_seconds=0, last_seen_running=None, running=None
                )
            self.e.c.update(
                system_name="New Monitor",
                site_name="",
                station_role="standalone",
                commissioning_enabled=False,
            )
            for field in (
                "setup_pending",
                "recovery_flags",
                "recovery_identity_revision",
                "_configuration_lost",
                "_identity_revision",
            ):
                self.e.c.pop(field, None)
            self.link.role = "standalone"
        self.e.publish()
        self.retirement["phase"] = "quiet"
        write_pair(self.retirement_path, self.retirement)
        self.audit(
            "Shutdown and erasure completed.", self.retirement.get("peer"), self.retirement["tx"]
        )

    def progress(self):
        if self.e.clock.monotonic() < self.retry_at:
            return
        try:
            self.poll()
        except OSError:
            self.result = "Could not update saved setup information. Retrying."
            self.retry_at = self.e.clock.monotonic() + 30

    def receipt_submitted(self, state):
        with self.lock:
            if self.retirement is state and "receipt_key" in state:
                cleaned = {key: value for key, value in state.items() if key != "receipt_key"}
                try:
                    write_pair(self.retirement_path, cleaned)
                except OSError:
                    return
                self.retirement = cleaned

    def poll(self):
        now = self.e.clock.monotonic()
        with self.lock:
            if self.request and self.request["expires"] <= now:
                self.request = None
                self.result = "The setup request timed out. Check the number, cellular service, and monitor software."
            if self.out_of_service:
                self.e.self_text.poll()
                if self.reinitializing():
                    self.e.communication_tests.poll()
                self.finish_retirement()
                state = self.retirement or {}
                if state.get("phase") == "quiet" and state.get("receipt_key"):
                    if self.e.clock.time() >= state["deadline"]:
                        self.receipt_submitted(state)
                    elif now >= self.next_receipt:
                        self.next_receipt = now + 30
                        self.send(
                            state["peer"],
                            "removed",
                            state["tx"],
                            key=state["receipt_key"],
                            on_submitted=lambda: self.receipt_submitted(state),
                        )
                return
            if self.removal:
                item = self.removal
                wall = self.e.clock.time()
                if wall >= item["deadline"]:
                    self.removal = None
                    erase(self.removal_path)
                elif wall >= item["next"]:
                    item["next"] = wall + 30
                    self.send(
                        item["peer"], "remove", item["tx"], key=item["request_key"], which="remote"
                    )
            if not self.removal:
                if self.context is None and self.link.active and not self.pairing.op and self.key:
                    self.check_keys()
                self.identity_recovery.poll()
