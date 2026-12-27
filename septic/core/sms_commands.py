#!/usr/bin/env python3
"""Prepare SMS command replies without issuing Modbus reads.

Any valid sender can request STATUS/HELP; subscriptions control broadcasts only.
CLI: python3 -m core.sms_commands --sender +12065550101 --message HELP
This helper prints a reply for the transport; it does not send SMS itself.
"""

import re

from core import sms_text as wording
from core.subscriptions import from_config, phone_number, display_numbers


# Restrict shorthand and punctuation to complete requests.
READ_ONLY = {
    "?": "HELP",
    "HELP": "HELP",
    "STAT": "STATUS",
    "STATUS": "STATUS",
    "SUBSCRIBERS": "LIST",
    "LIST": "LIST",
    "PLUMB": "PLUMBER",
    "PLUMBER": "PLUMBER",
    "ADMIN": "ADMIN",
    "ADMIN LIST": "ADMIN LIST",
    "SERVICE": "SERVICE",
    "PUMPS": "PUMPS",
}
DETAILS = re.compile(r"STAT(?:US)? (?:D|DET|DETAILS?|ALL|FULL)")
COURTESY = re.compile(r"(?:OK(?:AY)?|GOT IT|THANK(?:S| YOU))", re.IGNORECASE)


# Only accept complete topic names. Their arguments never enter the command dispatcher.
HELP_TOPICS = frozenset(
    (
        "HELP",
        "STATUS",
        "STATUS DETAILS",
        "STATUS CLEAR",
        "LOG",
        "LOG CLEAR",
        "LIST",
        "SUBSCRIBE",
        "UNSUBSCRIBE",
        "UPDATES",
        "PLUMBER",
        "ADMIN",
        "ADMIN LIST",
        "ADMIN GRANT",
        "ADMIN REVOKE",
        "REMOVE",
        "SERVICE",
        "PUMP",
        "PUMPS",
        "TEXTS",
        "TEST",
        "PING",
        "REBOOT",
    )
)
TOPIC_ALIASES = {"LOGS": "LOG", "SUB": "SUBSCRIBE", "UNSUB": "UNSUBSCRIBE", "UPDATE": "UPDATES"}


# Keep names intact and never turn a punctuated or partial command into a write.
def canonical_message(message):
    message = message.strip()
    request = " ".join(message.upper().split())
    read = request.rstrip(".!?").rstrip() or request
    if read.startswith(("HELP ", "? ")):
        topic = read.split(" ", 1)[1]
        if DETAILS.fullmatch(topic):
            topic = "STATUS DETAILS"
        return "HELP " + TOPIC_ALIASES.get(topic, READ_ONLY.get(topic, topic))
    if read in READ_ONLY:
        return READ_ONLY[read]
    if DETAILS.fullmatch(read):
        return "STATUS DETAILS"
    if read.split(" ")[0] in ("LOG", "LOGS") and read != "LOG CLEAR" and read != "LOGS CLEAR":
        return read
    if request == "UNSUB":
        return "UNSUBSCRIBE"
    if request.split()[:1] == ["STOP"]:
        return "UNSUBSCRIBE" + message[4:]
    if request in ("UPDATE ON", "UPDATE OFF"):
        return "UPDATES " + request.split()[1]
    parts = message.split(maxsplit=1)
    if len(parts) == 2 and parts[0].upper() == "SUB":
        return "SUBSCRIBE " + parts[1]
    return message


def is_acknowledgment(message):
    normalized = " ".join(message.strip().rstrip(".!?").split())
    return bool(COURTESY.fullmatch(normalized))


# Offline command helpers cannot complete a fresh-reading exchange.
def status_reply(config, sender, now=None):
    """Return uncertainty when no running engine can acquire requested fresh readings."""
    from core.homeowner_status import UNKNOWN

    return UNKNOWN + "\n"


# Normalize public LOG and LOGS requests to the existing bounded operation field.
def problem_operation(message):
    from core.problem_details import problem_selection, CLEAR_OPERATION

    words = message.strip().upper().split()
    if not words or words[0] not in ("LOG", "LOGS"):
        return None
    words = words[1:]
    if words == ["CLEAR"]:
        return CLEAR_OPERATION
    category = "a"
    if words and words[0].startswith(("S", "M")):
        category = words.pop(0)[0].lower()
    if len(words) > 2:
        return None
    selector = "all" if words == ["ALL"] else ",".join(words or ["1"])
    operation = "problem:" + category + ":" + selector
    return operation if problem_selection(operation) else None


# Identify history operations (including administrator CLEAR) on the paired path.
def is_problem_operation(operation):
    from core.problem_details import problem_selection, CLEAR_OPERATION

    return operation == CLEAR_OPERATION or bool(problem_selection(operation))


# Classify malformed human commands without counting permissions or subscription conflicts.
def valid_command_syntax(message):
    words = canonical_message(message).split()
    if not words:
        return False
    command = words[0].upper()
    if command == "UNSUBSCRIBE":
        return len(words) == 1
    if command == "REMOVE":
        return len(words) == 2
    if command == "PLUMBER":
        return True
    if command == "REBOOT":
        return len(words) == 1 or (
            len(words) == 3
            and words[1].upper() == "CONFIRM"
            and words[2].isdigit()
            and len(words[2]) == 6
        )
    if is_acknowledgment(message):
        return True
    if command in ("LOG", "LOGS"):
        return problem_operation(message) is not None
    if command == "HELP":
        return len(words) == 1 or " ".join(words[1:]) in HELP_TOPICS
    if command in ("STATUS", "LIST", "SERVICE", "PUMPS") or (
        command == "ADMIN" and len(words) == 1
    ):
        return len(words) == 1 or (
            command == "STATUS" and len(words) == 2 and words[1].upper() in ("CLEAR", "DETAILS")
        )
    if command in ("UPDATES", "TEXTS"):
        return len(words) == 2 and words[1].upper() in ("ON", "OFF")
    if command == "PUMP":
        return len(words) == 3 and words[1] in ("1", "2") and words[2].upper() in ("OFF", "AUTO")
    if command == "SUBSCRIBE":
        return 2 <= len(words) <= 5
    if command == "PING":
        return len(words) == 1 or (
            len(words) == 2 and words[1].isdigit() and 1 <= int(words[1]) <= 5
        )
    if command == "TEST":
        return True
    if command == "ADMIN":
        return len(words) >= 2 and words[1].upper() in ("LIST", "GRANT", "REVOKE", "CONFIRM")
    if command == "MONITOR":
        return len(words) == 3 and words[1].upper() == "APPROVE"
    if command == "PAIR":
        return len(words) == 1 or words[1].upper() in (
            "ADD",
            "CONFIRM",
            "ENABLE",
            "DISABLE",
            "REMOVE",
        )
    return False


# Only successful SUBSCRIBE replies include the configured station name.
def incoming_reply(
    config,
    sender,
    message,
    subscriptions=None,
    clear_history=None,
    test_handler=None,
    sysinfo_handler=None,
):
    """Only successful SUBSCRIBE replies include the configured station name."""
    if is_acknowledgment(message):
        return None
    if message.strip().split()[:1] and message.split()[0].upper() == "REBOOT":
        return wording.REBOOT_OFFLINE
    message = canonical_message(message)
    if problem_operation(message) is not None:
        return wording.PROBLEM_SERVICE_REQUIRED
    if canonical_message(message) == "STATUS DETAILS":
        return sysinfo_handler() if sysinfo_handler else wording.DETAILS_SERVICE_REQUIRED
    if message.strip().split(maxsplit=1) and message.strip().split(maxsplit=1)[0].upper() == "TEST":
        return test_handler(sender, message) if test_handler else wording.TEST_SERVICE_REQUIRED
    if message.strip().upper() == "STATUS CLEAR":
        return (subscriptions or from_config(config)).clear_as_administrator(sender, clear_history)
    text = _command_reply(config, sender, message, subscriptions)
    return display_numbers(text) if text is not None else None


# Handle one SMS command; case/outer whitespace are ignored.
def _command_reply(config, sender, message, subscriptions=None):
    """Handle one SMS command; case/outer whitespace are ignored.

    HELP needs no status
    file or Modbus access. Unknown commands receive a short route back to HELP.
    """
    sender = phone_number(sender)
    message = canonical_message(message)
    parts = message.strip().split(maxsplit=1)
    command = parts[0].upper() if parts else ""
    if command == "HELP" and len(parts) == 2 and parts[1] not in HELP_TOPICS:
        return wording.UNKNOWN_COMMAND
    if command == "HELP" or (command in ("ADMIN", "SERVICE", "PUMPS") and len(parts) == 1):
        store = subscriptions or from_config(config)
        member, admin, _ = store.administrator_info(sender)
        row = store.cached_records().get(sender, {})
        return wording.help_reply(
            config,
            member=member,
            admin=admin,
            recovering=store.recovery_error,
            replica=store.read_only,
            name=row.get("name"),
            menu=command,
            updates=row.get("periodic_status", True),
            topic=parts[1] if len(parts) == 2 else None,
        )
    if command in ("SUBSCRIBE", "UNSUBSCRIBE", "STOP", "REMOVE", "LIST", "ADMIN", "UPDATES"):
        reply = (subscriptions or from_config(config)).command(sender, message)
        return reply + "\n"
    if command == "STATUS" and len(parts) == 1:
        return status_reply(config, sender)
    return wording.UNKNOWN_COMMAND


# Offline reply diagnostic; does not send SMS or contact the running service.
def main():
    """Offline reply diagnostic; does not send SMS or contact the running service."""
    import argparse
    from core.configuration import load
    from core.target_selection import default_config_path

    p = argparse.ArgumentParser(description="Offline SMS command/reply diagnostic")
    p.add_argument("--config", default=str(default_config_path()))
    p.add_argument("--sender", required=True)
    p.add_argument(
        "--message",
        default="STATUS",
        help="Incoming command, e.g. STATUS, UPDATES OFF, UPDATES ON or HELP",
    )
    args = p.parse_args()
    try:
        config = load(args.config)
        print(incoming_reply(config, args.sender, args.message), end="")
    except (OSError, ValueError, PermissionError) as exc:
        p.exit(1, str(exc) + "\n")


if __name__ == "__main__":
    main()
