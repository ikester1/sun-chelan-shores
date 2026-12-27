"""Small, replace-in-place status text file on a verified RAM filesystem.

This is a current report, not an event log or restart checkpoint. The monitor
acts on inputs before publishing it. A status-request handler may read it without
polling Modbus or depending on the monitor process being available. Freshness is
checked when reading: an old healthy-looking report must be labeled stale.
"""

from datetime import datetime, timezone
import os
from core.sms_text import STATUS_HEADER, status_report, unavailable_message


# Human-readable UTC time; explicit timezone avoids Windows/WSL differences.
def utc(timestamp):
    """Human-readable UTC time; explicit timezone avoids Windows/WSL differences."""
    return datetime.fromtimestamp(timestamp, timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


# User-facing report; detailed timestamps/counters stay in web diagnostics.
def format_status(s):
    """User-facing report; detailed timestamps/counters stay in web diagnostics."""
    return STATUS_HEADER + "\n" + status_report(s)


# Delegate volatile replacement to the selected target's storage adapter.
def write_text_report(path, text, max_bytes, storage=None):
    """Delegate volatile replacement to the selected target's storage adapter."""
    if storage is None:
        from core.target_selection import storage_for

        storage = storage_for({})
    storage.write_text_report(path, text, max_bytes)


# Replace the bounded RAM-only STATUS report.
def write_status(path, state, max_bytes, storage=None):
    """Replace the bounded RAM-only STATUS report."""
    write_text_report(path, format_status(state), max_bytes, storage)


# Read bounded text for an SMS reply; flag stopped/old monitor reports.
def read_status(path, max_age_seconds, max_bytes, now):
    """Read bounded text for an SMS reply; flag stopped/old monitor reports.

    fstat on the open file checks the same generation that supplied the text,
    even if the monitor replaces the path concurrently. A substantial backwards
    clock correction makes freshness uncertain and is labeled stale too.
    """
    try:
        with open(path, "rb") as f:
            modified = os.fstat(f.fileno()).st_mtime
            payload = f.read(max_bytes + 1)
        if len(payload) > max_bytes:
            return unavailable_message()
        text = payload.decode("utf-8")
        if not text.startswith(STATUS_HEADER + "\n"):
            return unavailable_message()
        age = now - modified
        if age > max_age_seconds or age < -max_age_seconds:
            return unavailable_message(stale=True)
        return text
    except (OSError, UnicodeError):
        return unavailable_message()
