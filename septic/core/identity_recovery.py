"""Current authenticated partner identity mirror; no key, stage or file transfer."""

import copy
from pathlib import Path
import re
import secrets

from core.durable_records import read_pair, write_pair, erase, ERRORS
from core.subscriptions import phone_number
from core.configuration import IDENTITY_FIELDS, identity, identity_revision

ACTIONS = ("identity_sync", "identity_ack", "identity_request", "identity_reply")
ROLES = ("lakeside", "sand_filter")


# Validate endpoints tied to a finalized local key, never accept routing from an unsigned reply.
def valid_context(value):
    if (
        not isinstance(value, dict)
        or set(value) != {"own", "peer", "role", "service"}
        or value["role"] not in ROLES
        or value["service"] != "enabled"
    ):
        raise ValueError("Invalid recovery relationship")
    if (
        phone_number(value["own"]) != value["own"]
        or phone_number(value["peer"]) != value["peer"]
        or value["own"] == value["peer"]
    ):
        raise ValueError("Invalid recovery endpoints")
    return value


# A pair of surviving keys must agree on trust and endpoints; a legacy key alone is insufficient.
def read_context(key_paths):
    from core.monitor_setup import checked_record

    valid = []
    keys = []
    for path in key_paths:
        try:
            record = checked_record(path)
            if not re.fullmatch("[0-9A-F]{12}", record["pair"]) or not re.fullmatch(
                "[0-9a-f]{64}", record["key"]
            ):
                raise ValueError("Invalid pairing key")
            keys.append((record["pair"], record["key"]))
            valid_context(record["context"])
            valid.append(record)
        except ERRORS:
            continue
    if (
        not valid
        or any(pair != keys[0] for pair in keys)
        or any(record != valid[0] for record in valid)
    ):
        return None
    return valid[0]


# Validate only the five permitted identity fields, never trust a remote installation path or setting.
def valid_identity(value, role, number):
    if (
        not isinstance(value, dict)
        or set(value) != set(IDENTITY_FIELDS)
        or value["station_role"] != role
        or phone_number(value["station_number"]) != number
    ):
        raise ValueError("Identity does not match authenticated station")
    if type(value["commissioning_enabled"]) is not bool:
        raise ValueError("Invalid commissioned state")
    for key in ("system_name", "site_name"):
        name = value[key]
        if (
            not isinstance(name, str)
            or len(name) > 60
            or (key == "system_name" and not name.strip())
            or any(not ch.isprintable() for ch in name)
        ):
            raise ValueError("Invalid station name")
    return value


class IdentityRecovery:
    # Keep only one peer mirror and one bounded request/sync transaction in memory.
    def __init__(self, setup):
        self.setup = setup
        self.e = setup.e
        self.path = Path(str(setup.base) + ".monitor-mirror.json")
        self.started = self.e.clock.monotonic()
        self.next_try = 0
        self.sync = None
        self.request = None
        self.acknowledged = None
        self.attempt_key = None
        self.attempts = 0

    # A recoverable relationship is tied to a surviving finalized key and its exact endpoints.
    def context(self):
        setup = self.setup
        if setup.out_of_service or setup.removal or setup.pairing.op:
            return None
        record = setup.context
        if not record:
            return None
        context = record["context"]
        if context["role"] != self.e.c.get("station_role") or context["own"] != self.e.c.get(
            "station_number"
        ):
            return None
        # Do not resume an explicitly disabled/removed relationship or a still-pending enrollment.
        partner = setup.pairing.state["partner"]
        if not setup.pairing.restore_error and (
            partner.get("key_id") != record["pair"]
            or partner.get("number") != context["peer"]
            or partner.get("service") != "enabled"
        ):
            return None
        return record

    # Read the peer's last authenticated mirror, independently of current pairing/configuration files.
    def mirror(self, context):
        def validate(value):
            if set(value) != {"pair", "revision", "identity"} or value["pair"] != context["pair"]:
                raise ValueError("Mirror belongs to another pairing")
            own = context["context"]
            role = ROLES[1 - ROLES.index(own["role"])]
            valid_identity(value["identity"], role, own["peer"])
            if value["revision"] != identity_revision(value["identity"]):
                raise ValueError("Invalid mirror fingerprint")

        try:
            return read_pair(self.path, validate, limit=8192, repair=True)[1]
        except ERRORS:
            return None

    # A fresh transaction is bound to the same finalized relationship, not a stale/unsigned endpoint.
    def send(self, action, tx, **fields):
        context = self.context()
        if context:
            self.setup.send(
                context["context"]["peer"],
                action,
                tx,
                key=context["key"],
                pair=context["pair"],
                **fields,
            )

    # Give a changed identity two short retries, then use the normal partner-check cadence.
    def retry_due(self, key, now):
        if key != self.attempt_key:
            self.attempt_key = key
            self.attempts = 0
            self.next_try = now
            self.request = self.sync = None
        if now < self.next_try:
            return False
        self.attempts = min(self.attempts + 1, 3)
        interval = self.e.c.get("partner", {}).get("interval_seconds", 7200)
        self.next_try = now + (60 if self.attempts < 3 else max(7200, interval))
        return True

    # Advance recovery and changed mirrors on the existing communication progress worker.
    def poll(self):
        now = self.e.clock.monotonic()
        context = self.context()
        if context is None:
            return
        flags = self.e.c.get("recovery_flags", [])
        if self.setup.pairing.restore_error or "identity" in flags:
            revision = self.e.c.get("recovery_identity_revision")
            need_pair = bool(self.setup.pairing.restore_error)
            if not self.retry_due((context["pair"], "recover", revision, need_pair), now):
                return
            if self.request is None:
                self.request = secrets.token_hex(6).upper()
            self.send(
                "identity_request",
                self.request,
                revision=revision,
                need_pair=need_pair,
                need_peer=need_pair and self.mirror(context) is None,
            )
            return
        if not self.setup.link.active:
            return
        current = identity(self.e.c)
        revision = identity_revision(current)
        if revision == self.acknowledged:
            return
        if not self.retry_due((context["pair"], "sync", revision), now):
            return
        # Retry the same logical identity transaction, not a new challenge after a delayed reply.
        if self.sync is None:
            self.sync = (secrets.token_hex(6).upper(), revision)
        self.send("identity_sync", self.sync[0], revision=revision, identity=current)

    # A matching copy must be authenticated and have the same current relationship ID.
    def receive(self, sender, payload):
        record = self.context()
        if (
            not record
            or sender != record["context"]["peer"]
            or payload.get("pair") != record["pair"]
        ):
            raise ValueError("Identity recovery requires the current authenticated partner")
        context = record["context"]
        role = ROLES[1 - ROLES.index(context["role"])]
        action, tx = payload["action"], payload["tx"]
        if action == "identity_sync":
            value = valid_identity(payload.get("identity"), role, sender)
            revision = identity_revision(value)
            if payload.get("revision") != revision:
                raise ValueError("Invalid identity mirror")
            # This is a mirror only, never an instruction to change the local relationship.
            body = {"pair": record["pair"], "revision": revision, "identity": value}
            write_pair(self.path, body, limit=8192)
            self.send("identity_ack", tx, revision=revision)
        elif action == "identity_ack":
            if self.sync == (tx, payload.get("revision")):
                self.acknowledged = self.sync[1]
                self.sync = None
        elif action == "identity_request":
            mirror = self.mirror(record)
            expected = payload.get("revision")
            if mirror is None or expected is not None and mirror["revision"] != expected:
                return True
            # A recovering peer can answer from its own independently validated mirror and key.
            fields = {"identity": mirror["identity"], "revision": mirror["revision"]}
            if payload.get("need_peer") is True and "identity" not in self.e.c.get(
                "recovery_flags", []
            ):
                fields["peer_identity"] = identity(self.e.c)
            self.send("identity_reply", tx, **fields)
        elif action == "identity_reply":
            if tx != self.request:
                return True
            value = valid_identity(payload.get("identity"), context["role"], context["own"])
            revision = identity_revision(value)
            if payload.get("revision") != revision:
                raise ValueError("Invalid mirror fingerprint")
            expected = self.e.c.get("recovery_identity_revision")
            if expected and expected != revision:
                raise ValueError("Partner mirror is older than saved installation identity")
            if payload.get("peer_identity") is not None:
                peer = valid_identity(payload["peer_identity"], role, sender)
                write_pair(
                    self.path,
                    {"pair": record["pair"], "revision": identity_revision(peer), "identity": peer},
                    limit=8192,
                )
            self.apply(record, value)
            if not self.setup.pairing.restore_error and "identity" not in self.e.c.get(
                "recovery_flags", []
            ):
                self.request = None
                self.attempt_key = None
                self.next_try = 0
        return True

    # Restore only the exact missing identity and finalized relationship; retain all other local recovery flags.
    def apply(self, record, value):
        from core import configuration

        setup = self.setup
        engine = self.e
        if "identity" in engine.c.get("recovery_flags", []):
            if setup.config_path is None:
                return
            with configuration.transaction(setup.config_path):
                config = configuration.load(setup.config_path)
                if (
                    config.get("station_role") != value["station_role"]
                    or config.get("station_number") != value["station_number"]
                ):
                    raise ValueError("Recovery would change the local station assignment")
                # Prior commissioning is local evidence only. A mirror never enables a fresh or retired unit.
                for key in ("system_name", "site_name"):
                    config[key] = value[key]
                configuration.station_names(config)
                flags = set(config.get("recovery_flags", []))
                flags.discard("identity")
                config["recovery_flags"] = sorted(flags)
                config.pop("recovery_identity_revision", None)
                config.pop("_identity_revision", None)
                configuration.write(setup.config_path, config)
                with engine.lock:
                    for key in ("system_name", "site_name", "recovery_flags"):
                        engine.c[key] = copy.deepcopy(config[key])
                    engine.c.pop("_configuration_lost", None)
                    engine.c.pop("recovery_identity_revision", None)
                    engine.c.pop("_identity_revision", None)
                if hasattr(engine, "control"):
                    engine.control.saved_config = config
        if setup.pairing.restore_error:
            mirror = self.mirror(record)
            if mirror is None:
                engine.publish()
                return  # No verified peer name; do not guess or revive a prior endpoint.
            context = record["context"]
            if setup.out_of_service or setup.removal:
                return
            partner = {
                "number": context["peer"],
                "name": mirror["identity"]["system_name"],
                "service": "enabled",
                "key_id": record["pair"],
            }
            setup.pairing.state = {
                "partner": partner,
                "previous": None,
                "pending": None,
                "candidate": None,
                "rollback": None,
            }
            setup.pairing.save(confirmed=True)
            setup.pairing.apply(partner)
            setup.key = record["key"]
            setup.key_fault = False
        engine.publish()

    # Deliberate removal invalidates the mirror and any outstanding transactions.
    def clear(self):
        erase(self.path)
        self.sync = self.request = self.acknowledged = self.attempt_key = None
        self.attempts = 0
