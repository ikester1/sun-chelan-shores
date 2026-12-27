"""Bounded, compact observations of existing septic and monitor problem episodes."""

from collections import namedtuple
import re
from core import sms_text as wording

HISTORY_LIMIT = 50
PROBLEM_SECTION_BYTES = 6144
MAX_PAGE = HISTORY_LIMIT
CLEAR_OPERATION = "problem:clear"
# The family key is the shared problem identifier; evidence contains only observations.
Problem = namedtuple(
    "Problem",
    "family first_at first latest_at latest ended dismissed",
    defaults=(None, None, None, False),
)

GROUPS = {
    "water": wording.PROBLEM_WATER_NAMES,
    "permission": ("automatic_supply_failure", "panel_alarm"),
}
for name in (
    "control_power_failure",
    "pump_response_mismatch",
    "float_sequence",
    "pumping_recovery",
    *wording.IDLE_PUMP_ALARMS,
    "pump1_long_run",
    "pump2_long_run",
    "maintenance_pump1",
    "maintenance_pump2",
    "pump_cycling",
    "redundant_off_low_level",
):
    GROUPS[name] = (name,)


# Retain identities of evicted active incidents, without retaining their history.
def update(records, active, family, signature, evidence, now):
    previous = active.get(family)
    if evidence is None:
        if family not in active:
            return
        del active[family]
    elif signature == previous:
        return
    else:
        active[family] = signature
    index = next(
        (
            i
            for i in range(len(records) - 1, -1, -1)
            if records[i].family == family and records[i].ended is None
        ),
        None,
    )
    if evidence is None:
        if index is not None:
            records[index] = records[index]._replace(ended=now)
    elif index is None:
        records.append(Problem(family, now, evidence))
        del records[:-HISTORY_LIMIT]
    else:
        records[index] = records[index]._replace(latest_at=now, latest=evidence)


class ProblemDetails:
    # Independent caps protect useful septic history during recurrent monitor problems.
    def __init__(self):
        self.records, self.monitor_records = [], []
        self.active, self.monitor_active = {}, {}

    # Observe settled alarm decisions, never missing or inspection readings.
    def observe(self, state, config, now):
        alarms = state["alarms"]
        if state["quality"] != "good" or not (alarms or self.active):
            return
        for family, names in GROUPS.items():
            current = tuple(name for name in names if name in alarms)
            if not current:
                update(self.records, self.active, family, None, None, now)
            else:
                detail = wording.problem_observation(family, current, state, config)
                if detail is not None:
                    signature, evidence = detail
                    update(self.records, self.active, family, signature, evidence, now)

    # Existing health owners supply a qualified observation or positive recovery.
    def set_monitor(self, family, evidence, now):
        update(self.monitor_records, self.monitor_active, family, evidence, evidence, now)

    def dismiss(self, family: str, since: float, now: float) -> None:
        """Close the local LOG entry without claiming observed recovery or recreating erased evidence."""
        if family not in self.active:
            # A restored warning can predate this boot's RAM-only LOG.
            self.records.append(Problem(family, since, None, ended=now, dismissed=True))
            del self.records[:-HISTORY_LIMIT]
            return
        self.active.pop(family)
        for i in range(len(self.records) - 1, -1, -1):
            record = self.records[i]
            if record.family == family and record.ended is None:
                self.records[i] = record._replace(ended=now, dismissed=True)
                return

    # Clear retained incidents, not active identities or alarm decisions.
    def clear(self):
        self.records.clear()
        self.monitor_records.clear()

    # Startup is a point event (not an unresolved warning).
    def note(self, family, evidence, now):
        self.set_monitor(family, evidence, now)
        self.set_monitor(family, None, now)

    # Render selected records independently from each pool.
    def local_text(self, config, operation="problem:a:1"):
        category, numbers = problem_selection(operation)
        return wording.problem_history(
            config, self.records, self.monitor_records, category, numbers, PROBLEM_SECTION_BYTES
        )


# Validate the shared operation selector; no requester session or new wire field.
def problem_selection(operation):
    if not isinstance(operation, str) or len(operation) > 1600:
        return None
    parts = operation.split(":")
    if len(parts) != 3 or parts[0] != "problem" or parts[1] not in ("a", "s", "m"):
        return None
    if parts[2] == "all":
        return parts[1], "all"
    words = parts[2].split(",")
    if len(words) not in (1, 2) or any(not re.fullmatch(r"-?[1-9][0-9]*", w) for w in words):
        return None
    numbers = tuple(map(int, words))
    if abs(numbers[0]) > HISTORY_LIMIT:
        return None
    # Excessive second endpoints are equivalent to the retained pool's limit.
    if len(numbers) == 2:
        numbers = (numbers[0], max(-HISTORY_LIMIT, min(HISTORY_LIMIT, numbers[1])))
    return parts[1], numbers


# Resolve the inclusive range independently in each pool; the start must exist.
def selected(records, numbers):
    count = len(records)
    if numbers == "all":
        positions = range(1, count + 1)
    else:
        start = numbers[0]
        if abs(start) > count:
            return []
        first = start if start > 0 else count + start + 1
        end = numbers[-1]
        last = min(end, count) if end > 0 else max(1, count + end + 1)
        lo, hi = sorted((first, last))
        positions = range(lo, hi + 1)
    return [(i, records[-i]) for i in positions]
