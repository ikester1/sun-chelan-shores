"""Wednesday 10 AM station-local routine messages; warning delivery has no dependency here."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo


# Validate the small scheduling record carried in counter snapshots.
def validate_schedule(state):
    """Validate the small scheduling record carried in counter snapshots."""
    if (
        not isinstance(state, dict)
        or set(state) - {"checked_date", "activity", "baseline"}
        or not {"checked_date", "activity"} <= set(state)
    ):
        raise ValueError("Invalid periodic status state")
    if type(state["activity"]) is not bool:
        raise ValueError("Invalid periodic activity flag")
    if state["checked_date"] is not None:
        if not isinstance(state["checked_date"], str):
            raise ValueError("Invalid periodic status date")
        parsed = date.fromisoformat(state["checked_date"])
        if parsed.isoformat() != state["checked_date"]:
            raise ValueError("Invalid periodic status date")

    baseline = state.get("baseline")
    if baseline is not None:
        import math

        if (
            not isinstance(baseline, dict)
            or set(baseline) - {"at", "local", "peer", "number", "unexpected"}
            or not {"at", "local", "peer", "number"} <= set(baseline)
        ):
            raise ValueError("Invalid periodic baseline")
        if (
            type(baseline["at"]) not in (int, float)
            or not math.isfinite(baseline["at"])
            or baseline["at"] < 0
        ):
            raise ValueError("Invalid baseline time")
        if not isinstance(baseline["number"], str) or len(baseline["number"]) > 20:
            raise ValueError("Invalid baseline partner")
        if "unexpected" in baseline and (
            not isinstance(baseline["unexpected"], list)
            or len(baseline["unexpected"]) != 2
            or any(type(v) is not int or not 0 <= v < 2**63 for v in baseline["unexpected"])
        ):
            raise ValueError("Invalid unexpected message baseline")
        for key in ("local", "peer"):
            values = baseline[key]
            if values is None and key == "peer":
                continue
            if not isinstance(values, list) or len(values) != 5:
                raise ValueError("Invalid baseline meters")
            if values[0] is not None and (
                type(values[0]) not in (int, float) or not math.isfinite(values[0]) or values[0] < 0
            ):
                raise ValueError("Invalid baseline origin")
            for i, v in enumerate(values[1:]):
                if (
                    type(v) not in (int, float)
                    or not math.isfinite(v)
                    or not 0 <= v <= 1e20
                    or (i % 2 == 0 and type(v) is not int)
                ):
                    raise ValueError("Invalid baseline count/runtime")


class DailyStatus:
    """Issue one optional weekly check-in, preserving readable legacy schedule state.

    Check only during the 10:00 minute, once per local date. Missed messages are
    not sent later in the day. Local dates prevent DST or backward clock changes
    from causing duplicates. Wednesday supplies a weekly check-in even while idle.
    """

    # Restore activity and date tracking for scheduled status messages.
    def __init__(self, timezone, state=None):
        self.timezone = ZoneInfo(timezone)
        self.state = dict(state) if state is not None else {"checked_date": None, "activity": False}
        validate_schedule(self.state)

    # Return the next scheduled calendar check, including idle days and DST transitions.
    def next_check_after(self, wall):
        morning = datetime.fromtimestamp(wall, self.timezone).replace(
            hour=10, minute=0, second=0, microsecond=0
        )
        if morning.timestamp() <= wall:
            morning += timedelta(days=1)
        return morning.timestamp()

    # Decide whether a scheduled status message is due.
    def due(self, now, pumping=False):
        self.state["activity"] |= pumping
        local = datetime.fromtimestamp(now, self.timezone)
        today = local.date().isoformat()
        if (
            local.hour != 10
            or local.minute != 0
            or (self.state["checked_date"] is not None and today <= self.state["checked_date"])
        ):
            return False
        self.state["checked_date"] = today
        if local.weekday() == 2:
            self.state["activity"] = False
            return True
        return False
