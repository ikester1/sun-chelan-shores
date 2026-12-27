"""Subscription storage and commands; no SMS transport or alarm logic lives here.

One number, name, status preference and optional admin=on field per tab-separated line.
Routine status preferences share the same durable file; warnings always reach members.
Legacy number-only lines remain subscribed until their owners supply a name. Updates use fsync + atomic rename on the
same filesystem. Keep this file outside the software installation directory.
A separate lock serializes command-line helpers and the running monitor.
"""

from core import sms_text as wording
from pathlib import Path
from contextlib import contextmanager
import re
import hashlib
import threading
import secrets

# Kept as a compatibility patch target for existing clock-injection tests.
import time  # noqa: F401
from core.clocks import SystemClock


DEFAULT_SUBSCRIBER_LIMIT = 100
MAX_NAME_CHARACTERS = 40
MAX_NAME_BYTES = 80


# Normalize phone punctuation; default numbers without a country code to USA.
def phone_number(value):
    """Normalize phone punctuation; default numbers without a country code to USA.

    TEST_RECIPIENT remains accepted solely for the existing local simulator.
    """
    if value == "TEST_RECIPIENT":
        return value
    if not isinstance(value, str):
        raise ValueError(wording.PHONE_NUMBER_REQUIRED)
    value = re.sub(r"[\s().-]", "", value)
    if re.fullmatch(r"[0-9]{10}", value):
        value = "+1" + value
    elif re.fullmatch(r"1[0-9]{10}", value):
        value = "+" + value
    if not re.fullmatch(r"\+[1-9][0-9]{6,14}", value):
        raise ValueError(wording.PHONE_NUMBER_SYNTAX)
    return value


# Present US numbers consistently without changing routing or stored identifiers.
def display_phone(value):
    try:
        number = phone_number(value)
    except ValueError:
        return str(value or "unknown")
    return (
        "(" + number[2:5] + ") " + number[5:8] + "-" + number[8:]
        if number.startswith("+1") and len(number) == 12
        else number
    )


# Format canonical telephone numbers in human messages, leaving protocol packets intact.
def display_numbers(text):
    text = re.sub(r"\((\+1[0-9]{10})\)", lambda match: display_phone(match.group(1)), text)
    return re.sub(
        r"(?<![\w+])\+1[0-9]{10}(?![0-9])", lambda match: display_phone(match.group()), text
    )


# Join bounded name words for enrollment; preserve legacy spelling on load.
def subscriber_name(value, legacy=False):
    """Join up to four words, preserving deliberate mixed case and legacy records."""
    if not value or not all(c.isprintable() for c in value):
        raise ValueError(wording.SUBSCRIBER_NAME_SYNTAX)
    value = " ".join(value.split())
    if not value:
        raise ValueError(wording.SUBSCRIBER_NAME_SYNTAX)
    if not legacy and (len(value.split()) > 4 or value.upper() == "TEST_RECIPIENT"):
        raise ValueError(wording.SUBSCRIBER_NAME_SYNTAX)
    if not legacy:
        try:
            phone_number(value)
        except ValueError:
            pass
        else:
            raise ValueError(wording.SUBSCRIBER_NAME_NOT_NUMBER)
    if not legacy:
        value = "".join(
            word if word[0].isupper() and any(c.islower() for c in word[1:]) else word.capitalize()
            for word in value.split()
        )
    if len(value) > MAX_NAME_CHARACTERS or len(value.encode("utf-8")) > MAX_NAME_BYTES:
        raise ValueError(wording.SUBSCRIBER_NAME_TOO_LONG)
    return value


# Keep readable rows with an integrity header, including an intentionally empty list.
def encode_records(records):
    body = ""
    for number, record in records.items():
        if (
            phone_number(number) != number
            or not isinstance(record, dict)
            or not {"name", "periodic_status"} <= set(record)
            or set(record) - {"name", "periodic_status", "administrator"}
            or type(record["periodic_status"]) is not bool
            or type(record.get("administrator", False)) is not bool
        ):
            raise ValueError("Invalid subscription record")
        name = subscriber_name(record["name"], legacy=True) if record["name"] else ""
        body += (
            number
            + "\t"
            + name
            + "\tstatus="
            + ("on" if record["periodic_status"] else "off")
            + ("\tadmin=on" if record.get("administrator") else "")
            + "\n"
        )
    text = "# subscribers-sha256:" + hashlib.sha256(body.encode()).hexdigest() + "\n" + body
    if len(text.encode()) > 16384:
        raise ValueError("Subscription file is too large")
    return text


# Validate a bounded complete file without changing it; old readable lists migrate once.
def read_records(path, limit, require_checksum=False):
    with Path(path).open("rb") as stream:
        raw = stream.read(16385)
    if len(raw) > 16384:
        raise ValueError("Subscription file is too large")
    text = raw.decode("utf-8")
    if text.startswith("# subscribers-sha256:"):
        header, separator, text = text.partition("\n")
        if (
            not separator
            or header != "# subscribers-sha256:" + hashlib.sha256(text.encode()).hexdigest()
        ):
            raise ValueError("Subscription checksum failed")
    elif require_checksum:
        raise ValueError("Subscription integrity header missing")
    records = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        fields = line.split("\t")
        if (
            len(fields) > 4
            or (len(fields) >= 3 and fields[2] not in ("status=on", "status=off"))
            or (len(fields) == 4 and fields[3] != "admin=on")
        ):
            raise ValueError("Invalid subscription preference")
        number = phone_number(fields[0])
        if number in records:
            raise ValueError("Duplicate subscription")
        name = fields[1] if len(fields) > 1 else ""
        records[number] = {
            "name": subscriber_name(name, legacy=True) if name else "",
            "periodic_status": len(fields) < 3 or fields[2] == "status=on",
            "administrator": len(fields) == 4,
        }
    if len(records) > limit:
        raise ValueError("Invalid subscription file")
    return records


class Subscriptions:
    """Own all access to subscriptions, including recipients used for broadcasts."""

    # Open the persistent subscription list and publish its committed recipients.
    def __init__(
        self,
        path,
        initial=(),
        limit=DEFAULT_SUBSCRIBER_LIMIT,
        storage=None,
        clock=None,
        known_installation=False,
    ):
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("Subscriber limit must be between 1 and 100")
        if storage is None:
            from core.target_selection import storage_for

            storage = storage_for({})
        self.clock = clock or SystemClock()
        self.storage = storage
        self.limit = limit
        self.path = Path(path).expanduser()
        self.lock = threading.RLock()
        self.read_only = False
        self.primary_number = ""
        self.primary_name = "paired lift-station monitor"
        self.pending_admin = {}
        self.admin_notices = []
        self._initializing = True
        self.recovery_error = None
        self.recovery_records = None
        self.recovery_pending = False
        self.recovery_deadline = None
        self.recovery_source = None
        self.recovery_id = None
        self.pairing_busy = False
        self._set_audience({})
        self._last_good = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.transaction():
                established = Path(str(self.path) + ".established")
                if (
                    not known_installation
                    and not self.path.exists()
                    and not any(
                        p.exists()
                        for p in (
                            established,
                            Path(str(self.path) + ".bak"),
                            Path(str(self.path) + ".pairing.json"),
                            Path(str(self.path) + ".pairing.json.bak"),
                            Path(str(self.path) + ".monitor-key-a.json"),
                            Path(str(self.path) + ".monitor-key-b.json"),
                        )
                    )
                ):
                    self.save(
                        {phone_number(n): {"name": "", "periodic_status": True} for n in initial}
                    )
                records = self.load()
                if not self.recovery_error:
                    self._set_audience(records)
                    if not self.integrity_marked("checksum=sha256"):
                        self.save(records)
                    else:
                        self.mark_integrity("checksum=sha256")
        except (OSError, ValueError) as exc:
            self.degrade(exc)
        self._initializing = False

    # Derive integrity flags from independently checked files if the small marker is lost or damaged.
    def integrity_marked(self, flag):
        marker = Path(str(self.path) + ".established")
        try:
            with marker.open() as stream:
                text = stream.read(257)
            if (
                len(text) <= 256
                and text.startswith("Phone list intentionally maintained\n")
                and flag in text.splitlines()
            ):
                return True
        except (OSError, ValueError, UnicodeError):
            pass
        if flag == "checksum=sha256":
            for path in (self.path, Path(str(self.path) + ".bak")):
                try:
                    read_records(path, self.limit, True)
                    return True
                except (OSError, ValueError):
                    continue
        if flag == "pairing=crc32":
            from core.durable_records import read_pair, ERRORS

            try:
                read_pair(str(self.path) + ".pairing.json")
                return True
            except ERRORS:
                pass
        return False

    # Reconstruct a damaged marker from the verified records rather than letting the marker veto them.
    def mark_integrity(self, flag):
        marker = Path(str(self.path) + ".established")
        flags = {flag}
        for known in ("checksum=sha256", "pairing=crc32"):
            if self.integrity_marked(known):
                flags.add(known)
        text = "Phone list intentionally maintained\n" + "\n".join(sorted(flags)) + "\n"
        try:
            if marker.read_text() == text:
                return
        except (OSError, ValueError, UnicodeError):
            pass
        self.replace(marker, text)

    # Retain one intact whole copy while automatic repair selects a trusted source.
    def degrade(self, error):
        with self.lock:
            if self.recovery_error:
                return
            self.recovery_pending = True
            self.recovery_error = "Subscriber list could not be recovered. " + str(error)[:160]
            self.recovery_source = "ram" if self._last_good is not None else "backup"
            records = self._last_good
            if records is None:
                try:
                    records = read_records(Path(str(self.path) + ".bak"), self.limit, True)
                except (OSError, ValueError):
                    records = None
            self.recovery_records = records
            self._set_audience(records or {})
            self.recovery_id = secrets.token_hex(8)

    # Serialize subscription changes across threads and processes.
    # Lock order: enter this before the engine lock, never while holding it.
    @contextmanager
    def transaction(self):
        with self.lock, self.storage.lock_file(str(self.path) + ".lock"):
            yield

    # A corrupt file cannot stop monitoring or silently replace a known warning audience.
    def load(self):
        if getattr(self, "recovery_error", None):
            return self.cached_records()
        try:
            records = read_records(self.path, self.limit, self.integrity_marked("checksum=sha256"))
            if hasattr(self, "_last_good"):
                self._last_good = {n: dict(r) for n, r in records.items()}
            return records
        except (OSError, ValueError) as exc:
            if not hasattr(self, "_last_good"):
                raise
            self.degrade(exc)
            return self.cached_records()

    # Write the complete subscription list durably.
    def save(self, records, confirmed=False):
        if self.pairing_busy and not confirmed:
            raise ValueError("Pairing is in progress; retry when setup finishes")
        if self.recovery_error and not confirmed:
            raise ValueError(
                "Subscriber list is recovering; retry later or arrange a monitor check"
            )
        if len(records) > self.limit:
            raise ValueError("Subscription limit is " + str(self.limit))
        text = encode_records(records)
        if self.path.exists():
            try:
                old = read_records(self.path, self.limit, self.integrity_marked("checksum=sha256"))
            except (OSError, ValueError) as exc:
                old = None
                if not confirmed:
                    self.degrade(exc)
                    raise ValueError(
                        "Subscriber list is recovering; retry later or arrange a monitor check"
                    ) from exc
            if old is not None:
                self.replace(Path(str(self.path) + ".bak"), encode_records(old))
        self.replace(self.path, text)
        self.mark_integrity("checksum=sha256")
        self._last_good = {
            n: {**r, "administrator": bool(r.get("administrator"))} for n, r in records.items()
        }
        self._set_audience(self._last_good)
        self.recovery_id = None
        self.recovery_source = None
        self.recovery_error = None
        self.recovery_records = None
        self.recovery_pending = False
        self.recovery_deadline = None

    # Restore only the generation still damaged when the transaction begins.
    def recover(self, records=None, *, expected_id=None, wait_for_peer_at=None):
        request_id = self.recovery_id if expected_id is None else expected_id
        if request_id is None:
            return False
        try:
            with self.transaction():
                return self._recover_locked(request_id, records, wait_for_peer_at=wait_for_peer_at)
        except (OSError, ValueError) as exc:
            with self.lock:
                if self.recovery_id == request_id and not self.pairing_busy:
                    if records is not None:
                        self.recovery_records = records
                    self._recovery_failed(exc)
            return False

    # Choose and persist the candidate while the caller holds the subscription transaction.
    def _recover_locked(self, request_id, records=None, *, wait_for_peer_at=None):
        if (
            request_id is None
            or request_id != self.recovery_id
            or not self.recovery_error
            or self.pairing_busy
        ):
            return False
        if wait_for_peer_at is not None and self.recovery_source != "ram":
            if self.recovery_deadline is None:
                self.recovery_deadline = wait_for_peer_at + 30
            if wait_for_peer_at < self.recovery_deadline:
                return False
        records = self.recovery_records if records is None else records
        if records is None:
            self.recovery_pending = False
            return False
        self.recovery_records = records
        try:
            self.save(records, confirmed=True)
        except (OSError, ValueError) as exc:
            self._recovery_failed(exc)
            return False
        return True

    # Keep the validated candidate and generation for a later retry.
    def _recovery_failed(self, error):
        self.recovery_error = "Subscriber list could not be saved. " + str(error)[:160]
        self.recovery_pending = False

    # Publish immutable recipient snapshots only after a successful validation/commit.
    def _set_audience(self, records):
        self._audience = (
            tuple(records),
            tuple(n for n, r in records.items() if r["periodic_status"]),
        )
        self._cached_records = {n: dict(r) for n, r in records.items()}

    # Return committed names/preferences for the administration page without file I/O.
    def cached_records(self):
        return {n: dict(r) for n, r in self._cached_records.items()}

    # Check a single weekly recipient against the current committed RAM snapshot.
    def weekly_recipient(self, number):
        return number in self._audience[1]

    # Read committed recipients from RAM without waiting for subscription-file I/O.
    def cached_recipients(self, routine_status=False):
        return list(self._audience[1 if routine_status else 0])

    # Replace a subscription text file durably.
    def replace(self, target, text):
        self.storage.replace_durable(target, text)

    # Filter only routine broadcasts, never warnings or direct command replies.
    def recipients(self, routine_status=False):
        """Filter only routine broadcasts, never warnings or direct command replies."""
        with self.transaction():
            self._set_audience(self.load())
            return self.cached_recipients(routine_status)

    # Resolve an exact case-insensitive name or a number, rejecting ambiguous legacy names.
    def resolve(self, value, records=None, require_member=True):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(wording.SUBSCRIBER_REQUIRED)
        if records is None:
            with self.transaction():
                return self.resolve(value, self.load(), require_member)
        value = value.strip()
        try:
            number = phone_number(value)
        except ValueError:
            name = subscriber_name(value, legacy=True)
            matches = [n for n, r in records.items() if r["name"].casefold() == name.casefold()]
            if len(matches) > 1:
                raise ValueError(wording.SUBSCRIBER_NAME_AMBIGUOUS) from None
            if not matches:
                raise ValueError(wording.SUBSCRIBER_NAME_NOT_FOUND) from None
            number = matches[0]
        if require_member and number not in records:
            raise ValueError(wording.SUBSCRIBER_NOT_FOUND)
        return number

    # Show a resolved subscriber with a display-formatted phone number.
    def describe(self, number):
        record = self._cached_records.get(number, {})
        shown = display_phone(number)
        return record["name"] + " " + shown if record.get("name") else shown

    # Flag old labels for correction without deleting their memberships or roles.
    def name_issues(self, records=None):
        records = self.cached_records() if records is None else records
        counts = {}
        for record in records.values():
            folded = record["name"].casefold()
            counts[folded] = counts.get(folded, 0) + 1
        issues = {}
        for number, record in records.items():
            try:
                subscriber_name(record["name"])
                if counts[record["name"].casefold()] > 1:
                    raise ValueError(wording.SUBSCRIBER_NAME_CORRECTION)
            except ValueError:
                issues[number] = wording.SUBSCRIBER_NAME_CORRECTION
        return issues

    # Read role information without exposing mutable subscription records.
    def administrator_info(self, sender):
        sender = phone_number(sender)
        with self.transaction():
            records = self.load()
            return (
                sender in records,
                bool(records.get(sender, {}).get("administrator")),
                any(r.get("administrator") for r in records.values()),
            )

    # Clear history only while the sender still has persisted administrator permission.
    def clear_as_administrator(self, sender, callback):
        with self.transaction():
            records = self.load()
            if not records.get(phone_number(sender), {}).get("administrator"):
                return wording.CLEAR_ADMIN_REQUIRED
            return callback() if callback else wording.CLEAR_SERVICE_REQUIRED

    # Apply a role change to an existing subscriber without changing membership/preferences.
    def _change_administrator(self, records, target, granted):
        if target not in records:
            raise ValueError(wording.SUBSCRIBER_NOT_FOUND)
        if bool(records[target].get("administrator")) == granted:
            return wording.administrator_unchanged_reply(granted, target)
        records[target]["administrator"] = granted
        self.save(records)
        self.admin_notices.append((target, wording.administrator_notice(granted)))
        self.admin_notices = self.admin_notices[-100:]
        return wording.administrator_change_reply(granted, target)

    # Commit membership and permission together. Only the same assignment can retry after a write failure.
    def first_administrator(self, number, name):
        with self.transaction():
            records = self.load()
            if self.read_only or self.recovery_error or self.pairing_busy:
                raise ValueError(wording.SUBSCRIBER_CHANGES_BUSY)
            if records:
                existing = records.get(number, {})
                if (
                    len(records) == 1
                    and existing.get("administrator")
                    and existing.get("name") == name
                ):
                    return False
                raise ValueError(
                    "This monitor already has subscribers. Review the phone list in Service access."
                )
            self.save({number: {"name": name, "periodic_status": True, "administrator": True}})
            self.admin_notices.append((number, wording.administrator_notice(True)))
            return True

    # Let authenticated browser users grant/revoke roles without creating phone records.
    def set_administrator(self, target, granted, confirmed=False):
        if self.recovery_error or self.pairing_busy:
            raise ValueError(wording.SUBSCRIBER_CHANGES_BUSY)
        if self.read_only:
            raise ValueError(wording.administrator_redirect(self.primary_name, self.primary_number))
        if type(granted) is not bool:
            raise ValueError(wording.ADMINISTRATOR_OPERATION_REQUIRED)
        with self.transaction():
            records = self.load()
            target = self.resolve(target, records)
            warning = self._last_administrator(records, target) if not granted else False
            if warning and not confirmed:
                return {
                    "confirmation_required": True,
                    "message": wording.LAST_ADMINISTRATOR_WARNING,
                }
            return self._change_administrator(records, target, granted)

    # Identify the last role holder from current committed records.
    def _last_administrator(self, records, target):
        return bool(
            records.get(target, {}).get("administrator")
            and sum(bool(r.get("administrator")) for r in records.values()) == 1
        )

    # Remove membership and role atomically, retaining only a bounded delivery notice.
    def _unsubscribe(self, records, target, sender=None):
        name = records.get(target, {}).get("name") or display_phone(target)
        text = wording.unsubscribed_reply(name)
        if target in records:
            del records[target]
            self.save(records)
            if target != sender:
                self.admin_notices.append((target, text))
                self.admin_notices = self.admin_notices[-100:]
        self.pending_admin = {
            n: p for n, p in self.pending_admin.items() if n != target and p["target"] != target
        }
        return text

    # Service-authenticated removal uses the same last-administrator safeguard.
    def unsubscribe_service(self, target, confirmed=False):
        if self.recovery_error or self.pairing_busy:
            raise ValueError(wording.SUBSCRIBER_CHANGES_BUSY)
        if self.read_only:
            raise ValueError(wording.administrator_redirect(self.primary_name, self.primary_number))
        with self.transaction():
            records = self.load()
            target = self.resolve(target, records)
            if self._last_administrator(records, target) and not confirmed:
                return {
                    "confirmation_required": True,
                    "message": wording.LAST_ADMINISTRATOR_WARNING,
                }
            return self._unsubscribe(records, target)

    # Reuse one expiring confirmation per initiator for permission and removal requests.
    def _confirmation(self, records, sender, target, operation):
        code = secrets.token_hex(3).upper()
        self.pending_admin[sender] = dict(
            code=code,
            target=target,
            operation=operation,
            expires=self.clock.monotonic() + 300,
            last_warning=self._last_administrator(records, target),
        )
        self.pending_admin = {
            n: p
            for n, p in self.pending_admin.items()
            if n in records and p["expires"] > self.clock.monotonic()
        }
        warning = (
            wording.LAST_ADMINISTRATOR_WARNING
            if operation != "GRANT" and self._last_administrator(records, target)
            else ""
        )
        return wording.administrator_confirmation(code, self.describe(target), operation, warning)

    # Drain bounded role-change notices for delivery through the common SMS queue.
    def take_admin_notices(self):
        with self.lock:
            notices, self.admin_notices = self.admin_notices, []
            return notices

    # Check current roles on every SMS request, including confirmation and bootstrap races.
    def administrator_command(self, sender, message):
        sender = phone_number(sender)
        parts = message.strip().split(maxsplit=2)
        operation = parts[1].upper() if len(parts) > 1 else ""
        try:
            with self.transaction():
                records = self.load()
                if self.recovery_error or self.pairing_busy:
                    return wording.SUBSCRIBER_CHANGES_BUSY
                is_admin = bool(records.get(sender, {}).get("administrator"))
                if operation == "CONFIRM" and len(parts) == 3:
                    pending = self.pending_admin.pop(sender, None)
                    if (
                        not pending
                        or self.clock.monotonic() > pending["expires"]
                        or not secrets.compare_digest(parts[2].upper(), pending["code"])
                    ):
                        return wording.ADMINISTRATOR_CONFIRMATION_EXPIRED
                    operation, target = pending["operation"], pending["target"]
                    self_removal = (
                        operation == "UNSUBSCRIBE" and sender == target and sender in records
                    )
                    if not is_admin and not self_removal:
                        return wording.ADMINISTRATOR_NO_CHANGE
                    if target not in records:
                        return wording.SUBSCRIBER_NOT_FOUND
                    if operation == "REMOVE" and target == sender:
                        return wording.REMOVE_SELF
                    # A second admin may have left while this confirmation was pending.
                    if (
                        operation != "GRANT"
                        and self._last_administrator(records, target)
                        and not pending.get("last_warning")
                    ):
                        return self._confirmation(records, sender, target, operation)
                    if operation in ("UNSUBSCRIBE", "REMOVE"):
                        return self._unsubscribe(records, target, sender)
                    return self._change_administrator(records, target, operation == "GRANT")
                if not is_admin:
                    if sender in records and not any(
                        r.get("administrator") for r in records.values()
                    ):
                        return wording.FIRST_ADMINISTRATOR_SERVICE_REQUIRED
                    return wording.administrator_required_reply(records, sender)
                if operation == "LIST" and len(parts) == 2:
                    return wording.administrator_list_reply(
                        wording.administrator_list_rows(records)
                    )
                if operation not in ("GRANT", "REVOKE") or len(parts) != 3:
                    return wording.ADMINISTRATOR_SYNTAX
                target = self.resolve(parts[2], records)
                granted = operation == "GRANT"
                if bool(records[target].get("administrator")) == granted:
                    return wording.administrator_unchanged_reply(granted, target)
                return self._confirmation(records, sender, target, operation)
        except (OSError, ValueError) as exc:
            return wording.administrator_change_failed(exc)

    # Manage enrollment and authorized departures; names never replace sender authorization.
    def command(self, sender, message):
        """Manage enrollment and departures with current-role confirmation checks."""
        from core.sms_commands import canonical_message

        parts = canonical_message(message).split(maxsplit=1)
        command = parts[0].upper() if parts else ""
        if self.pairing_busy and command != "LIST":
            return wording.SUBSCRIPTIONS_PAIRING_BUSY
        if (
            self.read_only
            and not self.recovery_error
            and (command in ("SUBSCRIBE", "UNSUBSCRIBE", "REMOVE", "ADMIN") or command == "UPDATES")
        ):
            return wording.subscription_redirect(self.primary_name, self.primary_number)
        if command == "ADMIN":
            return self.administrator_command(sender, message)
        if command not in ("SUBSCRIBE", "UNSUBSCRIBE", "REMOVE", "LIST", "UPDATES"):
            return None
        sender = phone_number(sender)
        name = ""
        if command == "UNSUBSCRIBE" and len(parts) > 1:
            return wording.UNSUBSCRIBE_TARGET_GUIDANCE
        if command == "REMOVE" and len(parts) != 2:
            return wording.REMOVE_SYNTAX
        if command == "UPDATES":
            if len(parts) != 2 or parts[1].upper() not in ("ON", "OFF"):
                return wording.UPDATES_SYNTAX
        elif command == "SUBSCRIBE":
            try:
                name = subscriber_name(parts[1] if len(parts) > 1 else "")
            except ValueError as exc:
                return str(exc)
        elif command not in ("UNSUBSCRIBE", "REMOVE") and len(parts) > 1:
            return wording.command_without_arguments(command)
        try:
            with self.transaction():
                records = self.load()
                if self.recovery_error and command != "LIST":
                    return wording.SUBSCRIBER_LIST_RECOVERING
                if command == "UPDATES":
                    if sender not in records:
                        return wording.SUBSCRIBE_FIRST
                    enabled = parts[1].upper() == "ON"
                    if records[sender]["periodic_status"] != enabled:
                        records[sender]["periodic_status"] = enabled
                        self.save(records)
                    return wording.weekly_preference_reply(enabled)
                if command == "LIST":
                    issues = self.name_issues(records)
                    listing = wording.subscriber_list(issues, records, sender)
                    if sender not in records:
                        listing += "\n" + wording.NOT_SUBSCRIBED
                    return wording.subscriber_list_reply(listing, self.recovery_error)
                if command in ("UNSUBSCRIBE", "REMOVE"):
                    target = sender
                    if command == "REMOVE":
                        if not records.get(sender, {}).get("administrator"):
                            return wording.REMOVE_ADMIN_REQUIRED
                        target = self.resolve(parts[1], records)
                        if target == sender:
                            return wording.REMOVE_SELF
                        return self._confirmation(records, sender, target, "REMOVE")
                    if self._last_administrator(records, target):
                        return self._confirmation(records, sender, target, "UNSUBSCRIBE")
                    return self._unsubscribe(records, target, sender)
                if any(
                    n != sender and r["name"].casefold() == name.casefold()
                    for n, r in records.items()
                ):
                    return wording.SUBSCRIBER_NAME_IN_USE
                if sender in records:
                    if records[sender]["name"].casefold() == name.casefold():
                        return wording.subscription_unchanged(records, sender)
                    records[sender]["name"] = name
                    self.save(records)
                    return wording.subscription_renamed(name)
                if len(records) >= self.limit:
                    return wording.subscription_full(self.limit)
                records[sender] = {"name": name, "periodic_status": True}
                self.save(records)
                return wording.subscribed_reply(name)
        except (OSError, ValueError):
            return wording.SUBSCRIPTION_SAVE_FAILED


# Create the subscription store for this installation.
def from_config(config, storage=None, clock=None):
    from core.target_selection import storage_for

    # Fallback keeps isolated test configurations independent of live subscribers.
    counters = Path(
        config.get(
            "counter_snapshot_directory",
            str(Path(config["volatile_directory"]) / "counter-snapshots"),
        )
    ).expanduser()
    store = Subscriptions(
        config.get(
            "subscriptions_file", str(Path(config["volatile_directory"]) / "subscriptions.txt")
        ),
        config.get("recipients", ()),
        config.get("subscriber_limit", DEFAULT_SUBSCRIBER_LIMIT),
        storage=storage or storage_for(config),
        clock=clock,
        known_installation=(counters / "software-starts.json").exists()
        or (counters / "software-starts.json.bak").exists()
        or bool(config.get("recovery_flags")),
    )
    store.read_only = config.get("station_role") == "sand_filter"
    store.primary_number = config.get("partner", {}).get("number", "not configured")
    store.primary_name = config.get("partner", {}).get("name", "paired lift-station monitor")
    return store
