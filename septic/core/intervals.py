"""One human-facing elapsed-time formatter for the entire monitor.

Uses the humanized-relative-time pattern documented by humanize/Day.js: select
one meaningful unit and omit subordinate precision. Unlike their common nearest
rounding, floor completed units so 'at least' observations are never overstated.
Weeks are fixed seven-day elapsed periods; no variable-length calendar months.
No third-party runtime dependency is needed on Advantech Python 3.
"""

import math


# Format nonnegative elapsed seconds using one unit, seconds through weeks.
def format_interval(seconds, abbreviated=False, precise=False, hours_minutes=False):
    """Format nonnegative elapsed seconds using one unit, seconds through weeks.

    Examples: 8 sec, 4 min, 2 hours, 3 days, 2 weeks. `abbreviated` retains
    compact min/sec wording used in pump/float details; other units stay natural.
    The same thresholds, truncation and singular/plural rules apply everywhere.
    Callers add tense ('ago', 'for', 'at least') and handle unknown timestamps;
    zero/subsecond intervals are described without displaying zero-valued units.
    """
    if type(seconds) not in (int, float) or not math.isfinite(seconds):
        raise ValueError("Interval must be finite numeric seconds")
    seconds = max(0, seconds)
    if seconds < 1:
        return "less than 1 sec" if abbreviated else "less than 1 second"
    if hours_minutes and seconds >= 3600:
        hours, minutes = divmod(int(seconds // 60), 60)
        text = str(hours) + (" hour" if hours == 1 else " hours")
        return text + " " + format_interval(minutes * 60) if minutes else text
    if precise and seconds >= 60:
        minutes, remainder = divmod(int(seconds), 60)
        parts = [
            format_interval(minutes * 60, abbreviated=True)
            if minutes < 60
            else str(minutes) + " min"
        ]
        if remainder:
            parts.append(str(remainder) + " sec")
        return " ".join(parts)
    for name, length in (
        ("week", 604800),
        ("day", 86400),
        ("hour", 3600),
        ("minute", 60),
        ("second", 1),
    ):
        if seconds >= length:
            count = int(seconds // length)
            unit = {"minute": "min", "second": "sec"}.get(name) if abbreviated else None
            if unit is None:
                unit = name + ("" if count == 1 else "s")
            return "%d %s" % (count, unit)
