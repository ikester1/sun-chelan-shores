"""Authoritative cellphone wording and report assembly, grouped by message family.

Start here when locating a text. Status/warnings, STATUS DETAILS, command replies, HELP,
operator notices, diagnostic findings and pairing/communication results follow.
See docs/engineering/cellphone-message-presentation.md for boundaries and preview.
No translation catalogue: reuse complete statements, not sentence fragments.

Never infer a failed motor, completed repair or notified contractor from sensor
feedback alone. A clear message describes only the named warning, not the whole
station. Station identification follows each message family, rather than being
prepended indiscriminately. Technical identifiers remain in service references;
no cellphone recipient needs to know relay jargon.
"""

from __future__ import annotations

from core.panel_inputs import lag_input
from core.intervals import format_interval
from datetime import date, datetime, timezone
from core.software_version import VERSION


# Keep human report continuation lines at one level without parsing protocol frames or HELP syntax.
def report_text(lines):
    output = []
    heading = True
    for line in lines:
        for part in str(line).split("\n"):
            if not part.strip():
                output.append("")
                heading = True
            else:
                output.append(("" if heading else "  ") + part.lstrip())
                heading = False
    return "\n".join(output)


# Station-local display only; durable timestamps remain UTC instants.
def display_timestamp(value, zone="UTC"):
    try:
        from zoneinfo import ZoneInfo

        try:
            tz = ZoneInfo(zone)
        except (KeyError, ValueError, TypeError):
            tz = timezone.utc
        instant = datetime.fromtimestamp(value, tz)
        return (
            instant.strftime("%b")
            + " "
            + str(instant.day)
            + ", "
            + str(instant.year)
            + " at "
            + str(instant.hour % 12 or 12)
            + instant.strftime(":%M %p %Z")
        )
    except (ValueError, TypeError, OverflowError, OSError):
        return "Unavailable"


UNKNOWN = "The monitor can't check conditions right now. You can try STATUS again shortly."
MONITOR_CHECK = "Please ask a homeowner on site to arrange a monitor check."
UNAVAILABLE = (
    "The monitor can't get current readings. "
    + MONITOR_CHECK
    + "\n\nDetails: No current panel-input readings."
)
PARTIAL = "Some readings are still unavailable. STATUS shows which station needs checking."
STORAGE_PROBLEM = (
    "Some saved subscriber or pairing settings are unavailable. "
    + MONITOR_CHECK
    + "\n\nDetails: Saved settings could not be recovered."
)
STORAGE_RESTORED = (
    "Saved monitor settings are available again. STATUS shows current septic conditions."
)
CONFIG_STORAGE_PROBLEM = "Some saved monitor settings are unavailable. An on-site check is needed to verify the monitor and record both pump switch positions."
RESTORED = "Septic readings are available again. STATUS shows current conditions."
RECOVERED = "NORMAL\n  The septic tank level is back to normal. You can resume normal water use unless the plumber or homeowners have advised otherwise."
LIMIT_WATER_USE = "Please limit water use."
KEEP_LIMITING = "Please keep limiting water use."
KEEP_RESTRICTIONS = "Keep any water restrictions in place."
CHECKING_LEVEL = "The monitor is checking whether the water stays down."
AUTOMATIC_AGAIN = "The pumps can start automatically again."
USE_NORMALLY = "You can use water normally unless a plumber has told you otherwise."
STOP_WATER_USE = "Please stop all water use now."
FRESH_WATER_OFF = "The well shutoff signal is still active. Please do not restart the well pump."
FRESH_WATER_SHUTOFF = (
    "FRESH WATER SHUTOFF\nThe septic system has signaled the well pump to shut off. "
    "Water may still flow briefly. Please do not restart the well pump."
)
WELL_ENDED = (
    "SEPTIC LEVEL NORMAL\n  The septic tank level is back to normal. The well shutoff signal has ended. "
    "If the septic problem is resolved and no restrictions remain, the well pump may be restarted. "
    "Please let the other homes know first and follow the instructions at the well breaker box."
)
WELL_HOLD = "Please leave the well pump off for now."
WELL_ACTIVE = "The well shutoff signal is still active. Please do not restart the well pump. An electrical check is needed."
WELL_UNKNOWN = "The monitor cannot confirm that the well shutoff signal has ended. Please do not restart the well pump."
FRESH_WATER_HIGH_WATER = FRESH_WATER_OFF + " The septic tank is still too full and needs attention."
HIGH_FELL = "The septic tank level has dropped below the alarm level. Please use water only for essentials. Showers, laundry and dishwashing should wait."
HIGH_RECOVERING = "The septic tank level is below the alarm level. Please use water only for essentials. Showers, laundry and dishwashing should wait."
LAG_CLEARED = "The tank level has dropped. Space out showers and laundry. Wait for the all-clear before normal use."
_LAG_LEVEL = "The septic tank level is higher than usual."
_LAG_CHECK = "The septic tank level is still high and the system needs checking now."
_ADVICE_TEXT = {
    "gradual": LAG_CLEARED,
    "stop": STOP_WATER_USE,
    "essential": HIGH_RECOVERING,
    "lag_check": LIMIT_WATER_USE + " " + _LAG_CHECK,
    "lag": _LAG_LEVEL + " Please limit water use and put off showers, laundry and dishwashing.",
    "septic": (LIMIT_WATER_USE + " A septic warning still needs a plumber's attention."),
    "unknown": UNKNOWN,
    "monitor": UNAVAILABLE,
    "well_active": WELL_ACTIVE,
    "well_unknown": WELL_UNKNOWN,
    "pending": "The monitor is checking a possible problem. You can try STATUS again shortly.",
    "off": "No water-level warnings.",
    "normal": "Septic readings look normal.",
    "service": "The tank level is normal. Please arrange for a plumber to check the pumps.",
}


STATION = "Septic System Monitor"
STATUS_HEADER = "Septic System Status"
SHARED_SYSTEM_HEADING = "Septic System"
REQUEST_PROGRESS = "Still checking. If no result arrives within 30 seconds, you can try again."
PING_PROGRESS = "Still checking communication between the monitors. If no result arrives within 10 minutes, you can try again."

PUMP_CHECK = "A plumber should check the septic pump."
PUMPING_PROBLEM_ENDED = "The pump warning has cleared."
PUMP_RESPONSE_PROBLEM = "A septic pump did not respond as expected and should be checked."
POWER_LOSS = "{station} has lost power. The pumps will not run until power returns."
POWER_RETURN = "Power is back on at {station}."

# Each entry: short plain-language status, initial warning, condition-ended text.
# Legacy per-pump response names remain for durable-episode migration only;
# evaluate_panel folds them into the current shared concern before new observation-based notices.
ALARM_TEXT = {
    "panel_alarm": (
        "Septic control alarm",
        "The septic system needs a plumber's attention.",
        "The alarm on the control panel has stopped.",
    ),
    "unknown_warning": (
        "A monitor warning needs a check",
        "The monitor can't identify a warning. " + MONITOR_CHECK,
        "The unidentified warning has ended.",
    ),
    "control_power_failure": (
        "Station power is off",
        POWER_LOSS.format(station="This station"),
        POWER_RETURN.format(station="this station"),
    ),
    "automatic_supply_failure": (
        "Automatic pumping was blocked",
        "The pumps could not start automatically. A plumber should check the system.",
        AUTOMATIC_AGAIN,
    ),
    "dose_activity_missing": (
        "A septic pump did not run when needed",
        PUMP_CHECK,
        PUMPING_PROBLEM_ENDED,
    ),
    "counter_snapshot_failure": (
        "Pump totals could not be saved or restored",
        "Pump totals are unavailable or incomplete. Monitoring continues.",
        "Pump totals are saving again. Earlier totals may still be incomplete.",
    ),
    "pump_cycling": (
        "Frequent pump starts need checking",
        "A plumber should check the pumps and controls.",
        "The pumps are no longer starting so often.",
    ),
    "pumping_recovery": ("Sustained abnormal pumping", PUMP_CHECK, PUMPING_PROBLEM_ENDED),
    "high_water": (
        "Septic tank level too high",
        "Please stop all water use, including flushing toilets. A septic tank is too full.\nPlease alert the other homes and agree who will call the plumber now.",
        RECOVERED,
    ),
    "lag_float": (
        "Additional pumping has continued longer than usual",
        _ADVICE_TEXT["lag"],
        RECOVERED,
    ),
    "lag_check": ("Septic tank level remains high", _ADVICE_TEXT["lag_check"], RECOVERED),
    "float_sequence": (
        "The monitor can't reliably tell how full the septic tank is",
        "The monitor can't reliably tell how full the septic tank is. The septic system should be checked.",
        "The tank sensors agree again.",
    ),
    "redundant_off_low_level": (
        "Septic tank level unusually low",
        "The septic tank level is unusually low. A plumber should check it.",
        "The water is above the low-level warning point again.",
    ),
    "pump_response_mismatch": (
        "Unexpected pump response",
        PUMP_RESPONSE_PROBLEM,
        PUMPING_PROBLEM_ENDED,
    ),
    "input_communication_failure": ("Current septic conditions unknown", UNAVAILABLE, RESTORED),
    "frequent_lag_float": (
        "Repeated rises in septic tank level",
        "The septic tank level has risen above normal several times. A plumber should check the system.",
        "The warning about repeated rises in the septic tank level has ended.",
    ),
}
for number in (1, 2):
    pump = "Pump %d" % number
    ALARM_TEXT["maintenance_pump%d" % number] = (
        pump + " may need attention",
        pump
        + " appears to be moving too little wastewater. A plumber should check the pump and its discharge piping.",
        pump + " appears to be helping lower the septic tank level again.",
    )
    ALARM_TEXT["pump%d_long_run" % number] = (
        pump + " running longer than expected",
        "A septic pump is running longer than usual. A plumber should check it.",
        PUMPING_PROBLEM_ENDED,
    )
    ALARM_TEXT["pump%d_unexpected_running" % number] = (
        pump + " running unexpectedly",
        PUMP_CHECK,
        PUMPING_PROBLEM_ENDED,
    )
    ALARM_TEXT["pump%d_failed_to_run" % number] = (
        pump + " should be running but isn't",
        PUMP_CHECK,
        PUMPING_PROBLEM_ENDED,
    )

# Keep the idle motor identifiable in a compact peer snapshot and after a restart.
IDLE_PUMP_ALARMS = ("pump1_idle", "pump2_idle")
for idle, family in enumerate(IDLE_PUMP_ALARMS, 1):
    ALARM_TEXT[family] = (
        "Repeated Pump %d starts, no Pump %d starts detected" % (3 - idle, idle),
        "Please check the pump switches and alternating relay.",
        "The warning about Pump %d inactivity has ended." % idle,
    )


# These detections retain separate diagnostics but share one household recovery.
PUMPING_PROBLEM_ALARMS = frozenset(
    name for name, (_, _, clear) in ALARM_TEXT.items() if clear == PUMPING_PROBLEM_ENDED
)


# Service and monitor-health concerns remain visible without imposing water-use restrictions.
NONRESTRICTING_ALARMS = frozenset(
    (
        "counter_snapshot_failure",
        "maintenance_pump1",
        "maintenance_pump2",
        "pump_cycling",
        *IDLE_PUMP_ALARMS,
    )
)


# Describe measured starts without inferring a float fault or a pump's assigned role.
def cycling_text(levels):
    rows = [
        "Pump %d started %s"
        % (i, "4 times in 10 minutes" if level == 1 else "50 times in 24 hours")
        for i, level in enumerate(levels or (), 1)
        if level
    ]
    return ". ".join(rows) or ALARM_TEXT["pump_cycling"][0]


# Share the unresolved-condition label between requested status and brief weekly notes.
def outstanding_condition(name, state=None):
    if name.endswith("_long_run"):
        pump = name.removesuffix("_long_run")
        if (state or {}).get("pumps", {}).get(pump, {}).get("running") is False:
            return "Pump " + pump[-1] + " ran longer than usual"
    if name == "pump_cycling":
        return description(name, state)
    if name in ("maintenance_pump1", "maintenance_pump2"):
        return "Pump %s still needs checking" % name[-1]
    return ALARM_TEXT.get(name, ("A condition needs attention",))[0]


# Use 'because' only for a definite modeled cause, not an ambiguous role.
def run_reason_clause(reason):
    """Use 'because' only for a definite modeled cause, not an ambiguous role."""
    if not reason:
        return ""
    causes = {
        "Lead Float ON.": "; Lead Float ON",
        "Lag Float ON.": "; Lag Float ON",
        "Lead Float OFF; Stop Float ON (lead cycle continuing).": "; Stop Float ON, lead cycle continuing",
        "Manual operation; float controls bypassed.": "; manual operation",
    }
    return causes.get(reason, "; " + reason.rstrip("."))


# Report current observed runtime; unknown starts remain explicitly uncertain.
def running_sentence(title, stats, reason=None):
    """Report current observed runtime; unknown starts remain explicitly uncertain."""
    seconds = stats.get("current_observed_run_seconds")
    cause = run_reason_clause(reason)
    if seconds is None:
        return title + ": running" + cause + "; running time unavailable."
    if int(seconds) <= 0:
        return (
            title + ": just started" + cause + "."
            if stats.get("run_start_observed", False)
            else title + ": running" + cause + "; start time unknown."
        )
    minimum = "" if stats.get("run_start_observed", False) else "≥"
    return title + ": running " + minimum + format_interval(seconds, abbreviated=True) + cause + "."


# Use the largest useful unit, with honest limits on observation history.
def stopped_sentence(title, stats, now, abbreviated=False):
    """Use the largest useful unit, with honest limits on observation history.

    Last-running time exists only in this RAM session. A gap may hide a more
    recent run, so use 'last seen running' until running is observed again.
    All unit selection is delegated to the shared interval formatter.
    """
    last = stats.get("last_seen_running")
    if last is None:
        if stats.get("starts", 0) or stats.get("observed_runtime_seconds", 0):
            return title + ": stopped; last run unknown after restart"
        return title + ": stopped; no run observed"
    if now is None or now < last:
        return title + ": stopped; last run unknown"
    age = now - last
    when = "just now" if age < 1 else format_interval(age, abbreviated=abbreviated) + " ago"
    verb = "last seen running" if stats.get("last_run_time_uncertain") else "last ran"
    return "%s: stopped, %s %s" % (title, verb, when)


# Explain only what the current model/feedback can establish.
def pump_mismatch_detail(state):
    """Describe measured requests and motor current, never shaft rotation or flow."""
    state = state or {}
    choices = state.get("panel", {}).get("possible_motor_states", [])
    stats = state.get("pumps", {})
    if not choices or any(
        type(stats.get(p, {}).get("running")) is not bool for p in ("pump1", "pump2")
    ):
        return "Pump response cannot be confirmed from the current readings."
    actual = [stats[p]["running"] for p in ("pump1", "pump2")]
    if actual in [list(pair) for pair in choices]:
        if not any(actual):
            return "Between pumping intervals. The earlier pump warning still needs checking."
        return "The pump response looks normal this time. The earlier pump warning still needs checking."
    counts = sorted({sum(pair) for pair in choices})
    if not any(actual):
        return (
            "The controller called for both pumps. Neither pump is running."
            if counts == [2]
            else "The controller called for a pump. Neither pump is running."
        )
    if counts == [0]:
        return "A pump is running when it should be stopped. Check whether a switch is set to MAN."
    missing = [i + 1 for i in (0, 1) if not actual[i] and all(pair[i] for pair in choices)]
    if missing:
        return "The controller called for Pump %d. It is stopped." % missing[0]
    return "The pumps did not respond as expected. The switches and alternating relay should be checked."


# Name conflicting adjacent floats using the same normalized ON/OFF states
def float_disagreement(state, past=False):
    """Name conflicting adjacent floats using the same normalized ON/OFF states
    as the simulator. These are wet/active levels, not raw NC contact polarity.
    At most four pairs can conflict, so the explanation remains bounded.
    """
    if not past and (state or {}).get("float_conflicts_observable") is False:
        return "An earlier panel-signal disagreement is unresolved; comparable readings are unavailable."
    pairs = (state or {}).get("float_conflicts", [])
    if not pairs:
        return SENSOR_CONFLICT if past else "A panel-signal warning needs checking."
    verb = "was" if past else "is"
    return (
        "; ".join("%s %s ON while %s %s OFF" % (p["higher"], verb, p["lower"], verb) for p in pairs)
        + "."
    )


# Short issue label; pump durations belong only in the pump status lines.
def description(name, state=None):
    """Short issue label; pump durations belong only in the pump status lines."""
    if name == "high_water" and state is not None:
        x = state.get("inputs") or {}
        if (
            state.get("quality") == "good"
            and x.get("control_power_ok") is True
            and x.get("high_water") is False
            and (state.get("high_water_condition") or {}).get("active") is False
        ):
            return "Septic tank level has dropped. " + CHECKING_LEVEL.rstrip(".")
        timing = high_water_timing(state)
        if timing:
            if (state.get("high_water_condition") or {}).get("observation_interrupted"):
                return timing.rstrip(".")
            return "Septic tank level too high for " + timing
    if name == "pump_cycling" and state is not None:
        return cycling_text(state.get("alarms", {}).get(name, {}).get("evidence"))
    if name == "pumping_recovery" and state is not None:
        from core.pumping_watch import recovery_reason

        return recovery_reason(state.get("pumping_recovery_evidence")).rstrip(".")
    if name == "float_sequence" and state is not None:
        return float_disagreement(state).rstrip(".")
    if name == "pump_response_mismatch" and state is not None:
        return pump_mismatch_detail(state).rstrip(".")
    return ALARM_TEXT.get(name, ("A condition needs attention", "", ""))[0]


# One shared duration phrase for warnings, recovery and retained STATUS.
def high_water_timing(state, ended=False):
    """One shared duration phrase for warnings, recovery and retained STATUS.

    No wall-clock subtraction and no inferred continuity through missing reads.
    Zero at initial detection adds no misleading measured duration to an urgent
    message. Older/synthetic states without timing retain their existing wording.
    """
    condition = (state or {}).get("high_water_condition")
    if not condition:
        return None
    seconds = condition.get("observed_seconds", 0)
    if seconds <= 0:
        return "Duration of the septic tank alarm is unknown." if ended else None
    interval = format_interval(seconds, abbreviated=True)
    if condition.get("observation_interrupted"):
        return (
            "Septic tank level was too high for at least "
            + interval
            + ". Monitoring was interrupted."
        )
    duration = ("" if condition.get("start_observed") else "≥") + interval
    return "Septic tank alarm lasted " + duration + "." if ended else duration


# Omit the general pump warning when a specific pump warning explains it.
def status_alarm_names(alarms):
    """Omit the general pump warning when a specific pump warning explains it.

    Keep unrelated water-level/monitoring warnings. A long-running pump alone
    does not explain a command/feedback mismatch, so that combination is kept.
    This only changes SMS presentation, never alarm detection or diagnostic data.
    """
    specific = any(
        name.endswith(("_unexpected_running", "_failed_to_run"))
        and name.startswith(("pump1_", "pump2_"))
        for name in alarms
    )
    return [
        name
        for name in alarms
        if (name != "pump_response_mismatch" or not specific)
        and not (name == "panel_alarm" and "automatic_supply_failure" in alarms)
    ]


def pump_response_text(state: dict) -> str:
    """Distinguish a lost running indication from a pump that never answered this call."""
    from core.pumping_watch import missed_start

    panel = state.get("panel") or {}
    choices = panel.get("possible_motor_states") or []
    inputs = state.get("inputs") or {}
    if not missed_start(inputs, choices):
        return ALARM_TEXT["pump_response_mismatch"][1]
    actual = [inputs.get(key) for key in ("pump1_running", "pump2_running")]
    responses = panel.get("request_responses", 0)
    if any(responses & (1 << i) and not active for i, active in enumerate(actual)):
        return (
            "A pump started, but the monitor can no longer tell if it's running. Have it checked."
        )
    missing = [
        i + 1 for i, active in enumerate(actual) if not active and all(pair[i] for pair in choices)
    ]
    if len(missing) == 2:
        return "Neither pump started. Both pumps need checking."
    pump = "Pump " + str(missing[0]) if missing else "A pump"
    return pump + " didn't start and should be checked."


def pump_update(mask: int) -> str:
    """Report the response to a request without claiming the tank level fell."""
    observed = {
        1: "Pump 1 has started.",
        2: "Pump 2 has started.",
        3: "Both pumps have started.",
    }[mask]
    return report_text(
        [
            "PUMP UPDATE",
            LIMIT_WATER_USE
            + " "
            + observed
            + " The monitor is checking whether the water level drops.",
        ]
    )


def _power_conflict(state: dict) -> bool:
    """Check for powered outputs or pump current in the same unpowered station sample."""
    inputs = state.get("inputs") or {}
    return inputs.get("control_power_ok") is False and any(
        inputs.get(key) is True
        for key in ("auto_supply", "s1_request", "s2_request", "pump1_running", "pump2_running")
    )


POWER_CONFLICT = "The septic power readings disagree. A plumber should check the system."


def _power_loss(state: dict) -> str:
    """Name the affected station even when the other monitor sends the message."""
    from core.homeowner_status import observations

    names = []
    for index, (station, _) in enumerate(observations(state)):
        if not station or "control_power_failure" not in station.get("alarms", {}):
            continue
        if _power_conflict(station):
            return POWER_CONFLICT
        name = (state.get("station_link") or {}).get("name") if index else state.get("system_name")
        names.append(name or station.get("system_name") or "This station")
    if len(names) == 2:
        return "Both stations have lost power. The pumps will not run until power returns."
    return POWER_LOSS.format(station=names[0] if names else "This station")


def _power_return(state: dict) -> str:
    """Keep station power distinct from permission to resume household water use."""
    from core.homeowner_status import power_restoration_advice

    advice = power_restoration_advice(state)
    text = POWER_RETURN.format(station=state.get("system_name") or "this station")
    if advice == "power_normal":
        return (
            text
            + " The septic system appears to be operating normally. You can resume normal water use."
        )
    if advice == "power_stop":
        return report_text(["STOP WATER USE", text + " The high water warning is still in effect."])
    if advice == "power_check":
        return f"{KEEP_LIMITING} {text} The monitor is still checking the tank level."
    if advice == "power_supply":
        return f"{KEEP_LIMITING} {text} The pumps still can't start automatically."
    if advice == "power_tank":
        return f"{KEEP_LIMITING} {text} " + _pending_lag(state)
    if advice == "power_limit":
        return f"{KEEP_LIMITING} {text} Another septic warning is still in effect."
    if advice == "power_unknown":
        return f"{KEEP_RESTRICTIONS} {text} The monitor doesn't have all the current readings. Text STATUS for an update."
    return f"{KEEP_RESTRICTIONS} {text} Text STATUS for an update."


def _stop_required(state: dict | None) -> bool:
    """Use the same household decision as the warning heading, including the other station."""
    from core.homeowner_status import status_advice

    return state is not None and status_advice(state) == "stop"


def _limit_unless_stopped(state: dict | None, detail: str) -> str:
    """Keep the local problem under a STOP heading without adding weaker instructions."""
    return detail if _stop_required(state) else LIMIT_WATER_USE + " " + detail


def unresolved_septic(state: dict | None, verified: bool = False) -> str:
    """Distinguish earlier warnings from new observations during a gap or restart."""
    text = "An earlier septic warning still needs attention. " + _limit_unless_stopped(
        state, "A plumber is needed."
    )
    return text if verified else text + " Current readings are unavailable."


def _lag_warning(name: str, state: dict | None, verified: bool) -> str:
    """Keep both local Lag stages visible without relaxing a household STOP."""
    from core.homeowner_status import status_water_condition

    if not verified:
        detail = "An earlier septic tank warning still needs checking."
        if _stop_required(state):
            return detail + " " + STOP_WATER_USE
        return detail + " Please limit water use while readings are checked."
    # Lag can drop while a qualified warning waits for the partner to reply.
    if state and name in state.get("alarms", {}) and status_water_condition(state) != "elevated":
        if not _stop_required(state):
            return LIMIT_WATER_USE + " " + _pending_lag(state)
        detail = "The monitor is still checking the tank level here."
    elif not state or not _stop_required(state):
        return ALARM_TEXT[name][1]
    else:
        detail = _LAG_LEVEL if name == "lag_float" else _LAG_CHECK
    if "high_water" not in state.get("alarms", {}):
        detail += " " + _partner_warning(state)
    return detail + " " + STOP_WATER_USE


def _pump_warning(name: str, phase: str, state: dict | None, default: str, action: str) -> str:
    """Keep a current long run distinct from an earlier one awaiting full clearance."""
    if name.endswith("_long_run"):
        pump = (state or {}).get("pumps", {}).get(name.removesuffix("_long_run"), {})
        if pump.get("running") is True or (action != "service" and pump.get("running") is None):
            return default
        default = PUMP_CHECK
    if action == "service":
        if name == "pump_response_mismatch":
            return _ADVICE_TEXT["service"] if phase == "reminder" else PUMP_RESPONSE_PROBLEM
        return (
            "The tank level is back to normal. Pumping took longer than usual. "
            "Please arrange for a plumber to check the pumps."
        )
    if name == "pump_response_mismatch" and state:
        default = pump_response_text(state)
    return LIMIT_WATER_USE + " " + default if action == "limit" else default


def _observed_alarm(
    name: str, phase: str, state: dict | None, default: str, verified: bool, monitor_problem: bool
) -> str:
    """Use fresh household advice even when a pump concern predates a restart."""
    from core.homeowner_status import warning_action

    alarms = (state or {}).get("alarms", {})
    action = warning_action(state, [name]) if state else "limit"
    if not verified or (alarms.get(name, {}).get("resumed") and action != "service"):
        return default if monitor_problem else unresolved_septic(state, verified)
    if name in PUMPING_PROBLEM_ALARMS:
        text = _pump_warning(name, phase, state, default, action)
    elif name == "automatic_supply_failure":
        text = _limit_unless_stopped(state, default)
    elif state and name == "control_power_failure":
        text = (
            POWER_CONFLICT
            if _power_conflict(state)
            else POWER_LOSS.format(station=state.get("system_name") or "This station")
        )
    else:
        text = default
    return "Reminder: " + text if phase == "reminder" and not monitor_problem else text


def _idle_pump_activity(name: str, state: dict | None) -> str:
    """Include a duration only when it belongs to the pump that actually started."""
    idle = IDLE_PUMP_ALARMS.index(name) + 1
    evidence = (state or {}).get("single_pump_evidence")
    duration = ""
    if evidence and evidence["pump"] == 3 - idle:
        duration = " over at least " + format_interval(evidence["seconds"])
    return "Pump %d started repeatedly%s. No Pump %d starts were detected." % (
        3 - idle,
        duration,
        idle,
    )


def _cleared_alarm(name: str, state: dict, default: str) -> str:
    """Describe the local change. Only established pump recovery supports reassurance."""
    from core.homeowner_status import clearance_advice

    if name == "control_power_failure":
        return _power_return(state)
    advice = clearance_advice(state)
    here = state.get("system_name") or "this station"
    change = default
    if name == "pump_response_mismatch" and advice in ("normal", "slow_drawdown"):
        change = f"Pumping at {here} looks normal now."
    elif name in PUMPING_PROBLEM_ALARMS:
        change = f"The pump warning at {here} has cleared."
    elif name == "panel_alarm" and state.get("system_name"):
        change = f"The alarm on the {here} control panel has stopped."
    elif name == "redundant_off_low_level":
        change = f"The water at {here} is above the low-level warning point again."
    if advice == "normal" and (
        name in PUMPING_PROBLEM_ALARMS or name == "automatic_supply_failure"
    ):
        return f"{change} {USE_NORMALLY}"
    return _remaining_advice(change, advice, state)


def _remaining_advice(change: str, advice: str, state: dict) -> str:
    """Never grant normal use from a quiet panel or agreement between sensors alone."""
    if advice == "normal":
        return change
    if advice == "service":
        return f"{change} A plumber still needs to check a pump. {KEEP_RESTRICTIONS}"
    if advice == "lag_pending":
        return f"{KEEP_LIMITING} {change} {_pending_lag(state)}"
    if advice == "slow_drawdown":
        other = state["station_link"].get("name") or "The other station"
        return (
            f"{KEEP_LIMITING} {other} is taking longer than usual to pump the tank down. {change}"
        )
    if advice.startswith("peer"):
        return f"{KEEP_LIMITING} {change} " + _partner_action(state["station_link"], advice)
    if advice == "septic":
        return f"{KEEP_LIMITING} {change} Please arrange for a plumber to check the septic system."
    if advice == "power":
        return f"{KEEP_LIMITING} {change} {_power_loss(state)}"
    if advice in ("unknown", "pending", "unconfirmed", "monitor"):
        return f"{KEEP_RESTRICTIONS} {change} Text STATUS for an update."
    return advice_text(advice, state) + " " + change


def alarm_message(name, phase, verified=True, state=None):
    """Format one warning/reminder/recovery without implying all faults cleared."""
    entry = ALARM_TEXT.get(
        name,
        (
            "A condition needs attention",
            "The monitor detected a problem that needs a plumber's attention.",
            "A previously reported warning has ended.",
        ),
    )
    monitor_problem = name.startswith("maintenance_pump") or name in (
        "input_communication_failure",
        "counter_snapshot_failure",
        "unknown_warning",
    )
    if phase == "clear":
        from core.homeowner_status import ADVISED_CLEARS

        if state is not None and (name in PUMPING_PROBLEM_ALARMS or name in ADVISED_CLEARS):
            return _cleared_alarm(name, state, entry[2])
        text = entry[2]
        if name in ("lag_float", "lag_check") and state is None:
            text = "The extra-pumping warning has ended."
    elif name == "float_sequence" and (state or {}).get("float_conflicts_observable") is False:
        text = "An earlier tank sensor warning is still unresolved. The septic system should be checked."
    elif name in IDLE_PUMP_ALARMS:
        text = _idle_pump_activity(name, state) + " " + entry[1]
    elif name == "pump_cycling":
        text = description(name, state) + ". " + entry[1]
    elif name.startswith("maintenance_pump"):
        from core.pumping_watch import normal_water_level

        current = state or {}
        text = entry[1]
        if (
            verified
            and current.get("quality") == "good"
            and not {"high_water", "lag_float", "lag_check"} & set(current.get("alarms", {}))
            and normal_water_level(
                current.get("inputs") or {}, current.get("panel_profile") == "sand_filter"
            )
        ):
            first, rest = text.split(". ", 1)
            text = first + ". The tank level is normal. " + rest
    elif name == "high_water":
        text = high_water_reminder(state, verified) if phase == "reminder" else entry[1]
    elif name in ("lag_float", "lag_check"):
        text = _lag_warning(name, state, verified)
    else:
        text = _observed_alarm(name, phase, state, entry[1], verified, monitor_problem)
    if name in ("lag_float", "lag_check") and state and pump_off_text(state):
        text += " " + pump_off_text(state)
    return text


# Bundle due reminders while preserving existing plain-language detail.
def reminder_digest(state, names, verified):
    """Bundle due reminders while preserving existing plain-language detail.

    Each component knows whether its condition is currently verified. In a
    communication gap, past warnings must not be phrased as present facts.
    """
    if len(names) == 1:
        return alarm_message(names[0], "reminder", verified=verified, state=state)
    bodies, details = [], []
    for name in names:
        body = alarm_message(name, "reminder", verified=verified, state=state)
        body, separator, detail = body.partition("\n\nDetails: ")
        bodies.append(body.removeprefix("Reminder: "))
        if separator:
            details.append(detail)
    return (
        "Reminder - unresolved warnings:\n\n"
        + "\n\n".join(bodies)
        + ("\n\nDetails: " + " ".join(details) if details else "")
    )


# Record a short observation a member can describe to a plumber later.
def past_problem(name, state):
    """Record a short observation a member can describe to a plumber later.

    Capture this while the problem is active; after it clears, current pump
    states no longer explain what was wrong. Describe symptoms, not a diagnosis
    such as a failed motor, blockage, repair, or a specific contractor action.
    """
    if (
        name == "high_water"
        and state.get("high_water_condition")
        and not state["high_water_condition"]["active"]
        and high_water_timing(state, ended=True)
    ):
        return high_water_timing(state, ended=True)
    known = {
        "pump_cycling": "A pump started frequently.",
        "control_power_failure": "Control panel power was absent.",
        "dose_activity_missing": "Pumping was requested through a full pumping-and-rest period without pump activity.",
        "high_water": "The wastewater level rose unusually high.",
        "lag_float": "Extra pumping continued longer than usual.",
        "float_sequence": SENSOR_CONFLICT,
        "redundant_off_low_level": "The wastewater level dropped lower than expected.",
        "input_communication_failure": "Float and pump readings were unavailable.",
        "frequent_lag_float": "The water level repeatedly rose enough to need extra pumping.",
    }
    if name == "float_sequence":
        return float_disagreement(state, past=True)
    if name in known:
        return known[name]
    if name in IDLE_PUMP_ALARMS:
        return ALARM_TEXT[name][0] + "."
    for number in (1, 2):
        if name == "pump%d_long_run" % number:
            return "Pump %d ran longer than expected." % number
        if name == "pump%d_unexpected_running" % number:
            return "Pump %d was running when it should have been stopped." % number
        if name == "pump%d_failed_to_run" % number:
            return "Pump %d was not running when pumping was needed." % number
    if name == "pump_response_mismatch":
        pumps = state.get("pumps", {})
        count = sum(bool(pumps.get(p, {}).get("running")) for p in ("pump1", "pump2"))
        counts = state.get("panel", {}).get("expected_running_counts", [])
        if count == 0:
            return "Neither pump was running when pumping was needed."
        if count == 2:
            return "Both pumps were running when at least one should have been off."
        if counts == [0]:
            return "A pump was running when both should have been stopped."
        if counts == [2]:
            return "Only one pump was running when both should have."
        if 1 in counts:
            return "The wrong pump was running."
        return "One pump was running when both or neither were expected."
    return "An unexpected condition was detected at the pump station."


# Shared pump wording for STATUS and PUMPS; never present stale feedback.
def pump_lines(state, abbreviated=False):
    """Shared pump wording for STATUS and PUMPS; never present stale feedback."""
    lines = []
    for p, title in (("pump1", "Pump 1"), ("pump2", "Pump 2")):
        if state.get("pump_modes", {}).get(p) == "unknown":
            lines.append(title + " switch position not recorded.")
        if state.get("pump_modes", {}).get(p) == "off":
            lines.append(
                manually_off(int(p[-1]))
                + (
                    " It is running."
                    if state.get("pumps", {}).get(p, {}).get("running")
                    and state.get("quality") == "good"
                    else ""
                )
            )
            continue
        if state.get("quality") != "good":
            lines.append(title + ": current state unknown.")
            continue
        stats = state.get("pumps", {}).get(p, {})
        lines.append(
            running_sentence(title, stats)
            if stats.get("running")
            else stopped_sentence(title, stats, state.get("generated_at"), abbreviated)
        )
    return lines


# Show the counter history's origin, never the latest process/save time.
def pump_totals_start_line(state):
    """Show the counter history's origin, never the latest process/save time.

    A missing legacy origin stays unknown. Convert the persisted UTC instant to
    the configured station timezone; if unavailable on a target, label UTC.
    """
    origin = state.get("counter_snapshot", {}).get("totals_started_at")
    if origin is None or (state.get("generated_at") is not None and origin > state["generated_at"]):
        return "Start time unknown"
    return "Since " + display_timestamp(origin, state.get("display_timezone", "UTC"))


# Historical observed totals remain useful when current inputs are unknown.
def pump_totals_lines(state):
    """Historical observed totals remain useful when current inputs are unknown.

    Use the same coarse interval formatter as the rest of the monitor. Never
    substitute zero for missing counters or imply continuous observation.
    """
    lines = []
    for pump, title in (("pump1", "Pump 1"), ("pump2", "Pump 2")):
        stats = state.get("pumps", {}).get(pump, {})
        count = stats.get("starts")
        seconds = stats.get("observed_runtime_seconds")
        if count is None or seconds is None:
            lines.append(title + ": totals unavailable")
            continue
        runtime = format_interval(seconds, abbreviated=True) if seconds else "0 hours"
        average = seconds / count if count else None
        per_start = (
            ("%.1f" % (average / 60)).rstrip("0").rstrip(".") + " min"
            if average is not None and average >= 6
            else (format_interval(average, abbreviated=True) if average is not None else None)
        )
        lines.extend([title, "  Starts: " + format(count, ",") + "; Runtime: " + runtime])
        if per_start:
            lines.append("  Average per start: " + per_start)

    return lines


# Keep count and elapsed extra pumping separate when an interval spans midnight.
def activity_lines(state):
    activity = state.get("pump_activity")
    if not activity:
        return ["", "Regular Pumping", "Activity unavailable."]
    lines = []
    for index, heading in enumerate(("Regular Pumping", "Extra Pumping (Lag)")):
        active = activity["active"][index]
        rows = activity["rows"]
        if index and not active and not any(rows[2][1:]):
            continue
        lines.extend(["", heading])
        if not index:
            if activity.get("since") is not None:
                lines.append(
                    "Counting since "
                    + display_timestamp(activity["since"], state.get("display_timezone", "UTC"))
                )
            if activity.get("partial"):
                lines.append("Some activity may be missing.")
        for label, row in zip(("Today", "This month", "This year"), rows):
            count = row[index]
            if index and not count and not row[2]:
                continue
            times = {1: "once", 2: "twice"}.get(count, format(count, ",") + " times")
            if index and row[2]:
                duration = format_interval(row[2] / 1000, hours_minutes=True)
                times = times + ", " + duration if count else duration + " observed, no new start"
            lines.append(label + ": " + times)
        age = activity["ages"][index]
        if active:
            elapsed = activity["elapsed"][index]
            minimum = "" if activity["start_seen"][index] else "at least "
            lines.append(
                "Currently active for " + minimum + format_interval(elapsed) + "."
                if elapsed >= 1
                else "Pumping now."
            )
        elif age is not None:
            lines.append("Last pumped " + format_interval(age) + " ago.")
    return lines


# Summarize current observations for users, without engineering data.
def local_status_message(
    state, heartbeat=False, startup=False, include_floats=True, include_message_counts=True
):
    """Summarize current observations for users, without engineering data.

    Keep the activity calendar separate from lifetime per-motor diagnostics.
    """
    if state.get("monitor_mode") == "PLUMBER":
        text = "Plumber visit. Septic monitoring is suspended until 8 PM."
        return (
            report_text(
                [
                    STATUS_HEADER,
                    text,
                    "Normal conditions cannot be confirmed.",
                    *activity_lines(state),
                ]
            )
            + "\n"
        )
    good = state.get("quality") == "good"
    alarms = status_alarm_names(list(state.get("alarms", {})))
    pending_names = state.get("pending_problems") or []
    pending = (
        status_alarm_names([n for n in pending_names if n not in state.get("alarms", {})])
        if isinstance(pending_names, list)
        else []
    )
    last = state.get("last_abnormal")
    last_resolved = last is not None and last["name"] not in state.get("alarms", {})
    # Keep septic status independent of contact naming and monitor diagnostics.
    header = STATUS_HEADER
    lines = [header, ""]
    if startup:
        lines.append(MONITOR_STARTED)
    elif heartbeat:
        lines.append("Routine monitoring check.")
    if not good:
        lines.append("Float and pump readings unavailable")
        other_alarms = [n for n in alarms if n != "input_communication_failure"]
        if other_alarms:
            lines.append(
                "These problems may still need attention: "
                + "; ".join(description(n) for n in other_alarms)
                + "."
            )
    elif alarms:
        lines.append("WARNING: " + "; ".join(description(n, state) for n in alarms) + ".")
    elif not pending and last is None:
        off_count = sum(mode == "off" for mode in state.get("pump_modes", {}).values())
        if off_count == 0:
            lines.append("System operating normally.")
        elif off_count == 1:
            lines.append("Operating with one pump OFF.")
    if good and pending:
        lines.append(
            "Checking a possible problem: "
            + "; ".join(description(n, state) for n in pending)
            + "."
        )
    elif good and pending_names:
        lines.append("Checking a possible problem.")
    if last_resolved and not (last["name"] == "high_water" and state.get("high_water_condition")):
        # Retain the recorded symptom without implying a repair or claiming
        # current recovery when communication is unavailable.
        detected = last.get("detected_at")
        now = state.get("generated_at")
        age = (
            " (detected " + format_interval(now - detected) + " ago)"
            if detected is not None and now is not None and now >= detected
            else ""
        )
        label = "Previous problem" + age
        lines.append(label + ("; has ended:" if good else "; had ended at last check:"))
        lines.append(last["description"])
    high_water = state.get("high_water_condition")
    if high_water:
        history = high_water_timing(state, ended=True) if not high_water["active"] else None
        stamp = high_water.get("started_at")
        if stamp is not None:
            try:
                date = display_timestamp(stamp, state.get("display_timezone", "UTC"))
                label = "Began: " if high_water.get("start_observed") else "First seen: "
                lines.append(
                    history + " " + label + date
                    if history
                    else "Septic tank alarm " + label.lower() + date
                )
                history = None
            except (ValueError, OSError, OverflowError, KeyError):
                pass
        if history:
            lines.append(history)
    if state.get("counter_snapshot", {}).get("totals_incomplete"):
        lines.append("Earlier pump totals unavailable; new history began at restart.")
    if sum(mode == "off" for mode in state.get("pump_modes", {}).values()) == 2:
        lines.append("WARNING: Both pumps are OFF.")
    if not heartbeat:
        lines.extend(activity_lines(state))
    if good and not heartbeat:
        lines.extend(["", "Pumps"])
        lines.extend(pump_lines(state))
        if include_message_counts:
            lines.extend(unexpected_line(state, state.get("periodic_baseline")))
    if not heartbeat and include_floats:
        lines.extend(["", "Tank and Controller"])
        lines.extend(float_lines(state))
    return report_text(lines) + "\n"


# Describe observed controller signals without equating held demand to raw float position.
def float_lines(state):
    """Current signal states and observed durations; no timer reconstruction."""
    sand = state.get("panel_profile") == "sand_filter"
    inputs = state.get("inputs") or {}
    good = state.get("quality") == "good"
    fields = [
        ("high_water", "High Water alarm", "ON", "OFF"),
        (lag_input(sand), "Lag demand", "ON", "OFF"),
        ("lead_request", "Pumping cycle", "ACTIVE", "IDLE"),
        ("s1_request", "Scheduled pumping signal", "ON", "OFF"),
    ]
    if sand:
        fields += [
            ("s2_request", "Additional pumping signal", "ON", "OFF"),
            ("stop_supply", "Stop circuit", "ON", "OFF"),
            ("redundant_off_float", "Redundant Off float", "UP", "DOWN"),
        ]
    fields += [
        ("control_power_ok", "Control panel power", "ON", "OFF"),
        (
            "auto_supply",
            "Pumping safety circuit" if sand else "Pumping permitted",
            "ENABLED" if sand else "YES",
            "DISABLED" if sand else "NO",
        ),
    ]
    if not sand and "panel_alarm" in inputs:
        fields.append(("panel_alarm", "Panel alarm", "ON", "OFF"))
    lines = []
    for key, label, on, off in fields:
        value = inputs.get(key)
        if not good or type(value) is not bool:
            lines.append(label + ": UNKNOWN")
            continue
        line = label + ": " + (on if value else off)
        observed = state.get("float_states", {}).get(key)
        if observed and observed.get("value") == value and observed.get("age_seconds", 0) >= 1:
            line += (
                " for "
                + ("" if observed.get("change_observed") else "≥")
                + format_interval(observed["age_seconds"], abbreviated=True)
            )
        lines.append(line)
    # A scheduled pause is normal only when supplied, demanded and not overridden by Lag.
    lag = inputs.get(lag_input(sand))
    if (
        good
        and inputs.get("control_power_ok") is True
        and inputs.get("auto_supply") is True
        and inputs.get("lead_request") is True
        and inputs.get("s1_request") is False
        and lag is False
        and (not sand or inputs.get("s2_request") is False)
    ):
        lines.insert(4 if not sand else 5, "Between pumping intervals.")
    meter = state.get("panel_alarm") or {}
    if meter.get("count"):
        lines.append(
            "Panel alarm history: %d; total %s"
            % (meter["count"], format_interval(meter["seconds"], abbreviated=True))
        )
    return lines


# Do not attach an old healthy report or expose local file/OS error details.
def unavailable_message(stale=False):
    """Do not attach an old healthy report or expose local file/OS error details."""
    return (
        "A current status report is unavailable. "
        + ("The last report is out of date. " if stale else "")
        + MONITOR_CHECK
    ) + "\n"


# Combine both stations while explicitly aging cached mountainside observations.
def status_message(state, heartbeat=False, startup=False):
    """Existing report entry point delegates to the one compact STATUS renderer."""
    return status_report(state, weekly=heartbeat and not startup)


# Capture bounded cumulative meters without saving individual pump events.
def periodic_baseline(state):
    link = state.get("station_link") or {}
    other = (link.get("remote") or {}).get("status") or {}
    # Preserve the existing saved-snapshot layout for rollback/backup compatibility.
    # Peer meter totals are no longer exchanged; None is the original unknown value.
    pumps = state.get("pumps", {})
    local = [state.get("counter_snapshot", {}).get("totals_started_at")] + [
        pumps.get(p, {}).get(k, 0)
        for p in ("pump1", "pump2")
        for k in ("starts", "observed_runtime_seconds")
    ]
    return {
        "at": state["generated_at"],
        "local": local,
        "peer": None,
        "number": link.get("number", ""),
        "unexpected": [state.get("unexpected_messages", 0), other.get("unexpected_messages", 0)],
    }


# Render only nonzero observed message differences; resets may lose counts by design.
def unexpected_line(state, baseline, index=0):
    current = state.get("unexpected_messages", 0)
    prior = (baseline or {}).get("unexpected", [0, 0])[index]
    delta = current - prior if current >= prior else current
    return ["Unexpected text messages: " + str(delta)] if delta else []


# Share local-calendar interval wording across requested and periodic information.
def activity_heading(state, baseline):
    if baseline:
        from zoneinfo import ZoneInfo

        instant = datetime.fromtimestamp(
            baseline["at"], ZoneInfo(state.get("display_timezone", "UTC"))
        )
        today = datetime.fromtimestamp(
            state["generated_at"], ZoneInfo(state.get("display_timezone", "UTC"))
        ).date()
        days = (today - instant.date()).days
        day = instant.strftime("%A") if 0 <= days <= 7 else instant.strftime("%b %d, %Y")
        heading = (
            "Activity Since " + instant.strftime("%I:%M %p").lstrip("0")
            if days == 0
            else "Activity Since Last " + day
            if 0 < days <= 7
            else "Activity Since " + day
        )
    else:
        heading = "Pump Totals"
    return heading


# Name a configured peer in human-facing text without changing encoded protocol frames.
def named_partner(text, config):
    import re

    name = config.get("partner", {}).get("name")
    if not name or text.startswith("@"):
        return text
    text = re.sub(
        r"\b(?:the )?(?:(?:sibling|partner)(?: monitor)?|other monitor)\b",
        lambda _: name,
        text,
        flags=re.IGNORECASE,
    )
    return text


# Only suggest the configured destination, in the same phone format as LIST.
def direct_status(name, number=None):
    from core.subscriptions import display_phone

    return (
        "You can text STATUS directly to "
        + name
        + (" at " + display_phone(number) if number else "")
        + "."
    )


# A missed exchange is not proof of a septic problem.
def partner_outage_message(name, reporter="This monitor", number=None):
    sender = reporter if reporter == "This monitor" else "The " + reporter + " monitor"
    return (
        "MONITOR PROBLEM\n"
        + sender
        + " can't reach the "
        + name
        + " monitor. "
        + direct_status(name, number)
    )


# Confirm communication recovery without declaring the septic system healthy.
def partner_restored_message(name, monitoring=True):
    text = "Communication with " + name + " is working again."
    return (
        text
        + " "
        + (
            "Normal monitoring resumes. STATUS shows current septic conditions."
            if monitoring
            else PARTIAL
        )
    )


# A verified loopback proves only this monitor's own texting path.
def partner_probe_message(name, received, send_failed=False, number=None):
    option = direct_status(name, number)
    action = (
        "Texting works at my end. "
        + name
        + " may have lost power or have a monitor or cellular problem. "
        + option
        + " If there's no reply, someone nearby should check the monitor."
        if received
        else "I couldn't verify texting at my end. "
        + option
        + " A missing reply doesn't tell us why. Someone nearby may need to check the monitors."
    )
    return (
        "MONITOR PROBLEM\n"
        + action
        + " Automatic retries continue.\n\nDetails: "
        + (
            "Self-text returned; partner silent."
            if received
            else "Self-text submission failed."
            if send_failed
            else "Self-text return not verified."
        )
    )


REBOOT_ADMIN_REQUIRED = "Administrator permission is required to reboot this monitor."
REBOOT_SYNTAX = "REBOOT starts the request. The reply explains how to confirm it."
REBOOT_INVALID = "No matching reboot confirmation. You can start again with REBOOT."
REBOOT_ACK = "Restarting this monitor. Monitoring, texting and Wi-Fi will pause. Restarting the monitor does not stop the septic pumps."
REBOOT_OFFLINE = "Reboot requires the running monitor service."
REBOOT_BUSY = "The reboot could not be queued. You can try REBOOT again shortly."


def reboot_confirmation(code):
    return report_text(
        [
            "Restart this monitor?",
            "Monitoring, texting and Wi-Fi will pause.",
            "Restarting the monitor does not stop the septic pumps.",
            "To restart, please reply REBOOT CONFIRM " + code + " within 5 minutes.",
        ]
    )


# Status-family rendering is owned here; policy helpers never inspect these sentences.
def high_water_reminder(state, verified=True):
    from core.alarm_reminders import shutoff_high_water
    from core.homeowner_status import high_water_advice, status_advice

    if verified and shutoff_high_water(state):
        return FRESH_WATER_HIGH_WATER
    reason = status_advice(state or {}) if verified else "unknown"
    if reason not in ("gradual", "power", "supply", "septic", "stop"):
        reason = high_water_advice(state, verified)
    text = advice_text(reason, state)
    if reason == "stop":
        text += " Please make sure someone has called the plumber."
    return text if verified else text + " The monitor cannot check current conditions."


def _pending_lag(state: dict) -> str:
    """Name the unresolved warning without inferring the present tank level."""
    from core.homeowner_status import status_observations
    from core.pumping_watch import EXTRA_PUMPING

    names = []
    can_update = True
    for index, (station, _, available) in enumerate(status_observations(state)):
        alarms = (station or {}).get("alarms", {}).keys()
        if alarms & EXTRA_PUMPING:
            name = (
                (state.get("station_link") or {}).get("name") if index else state.get("system_name")
            )
            names.append(name or station.get("system_name"))
            if not available or station.get("texts_off"):
                can_update = False
        elif alarms - NONRESTRICTING_ALARMS:
            can_update = False
    where = " at " + names[0] if len(names) == 1 and names[0] else ""
    if len(names) == 2:
        return "Both stations have tank level warnings. Wait for a text before using water normally again."
    if not can_update:
        return f"The tank warning{where} still applies. Wait for a text before using water normally again."
    return f"The monitor{where} will text you when you can use water normally again."


def advice_text(reason: str, state: dict | None = None) -> str:
    if reason == "lag_pending":
        return LIMIT_WATER_USE + " " + _pending_lag(state or {})
    if reason == "power":
        return _power_loss(state or {})
    if reason == "supply":
        return LIMIT_WATER_USE + " " + ALARM_TEXT["automatic_supply_failure"][1]
    return _ADVICE_TEXT[reason]


def homeowner_message(state, confirmed=True):
    from core.homeowner_status import homeowner_advice

    return advice_text(homeowner_advice(state, confirmed), state)


def notification_text(text, name):
    return text if text.startswith(name + "\n") else name + "\n" + text


def sms_text(text, config, heading=None, max_bytes=16384):
    """Render a human SMS before it enters the outgoing queue or the relay."""
    from core.subscriptions import display_numbers

    name = heading or config.get("system_name", STATION)
    site = config.get("site_name", "").strip()
    if site:
        separator = (
            " - " if name in ("Lift Station", "Sand Filter", config.get("system_name")) else " "
        )
        text = text.removeprefix(name + "\n")
        name = site + separator + name
    message = notification_text(display_numbers(text), name)
    return message.encode("utf-8")[:max_bytes].decode("utf-8", errors="ignore")


# Describe operator-reported disabled pumps consistently without imposing water restrictions.
def pump_off_text(state):
    return " ".join(
        manually_off(number)
        for number in (1, 2)
        if state.get("pump_modes", {}).get("pump%d" % number) == "off"
    )


def _partner_warning(snapshot: dict) -> str:
    """Name the unresolved warning without claiming a fresh water-level reading."""
    other = (snapshot.get("station_link") or {}).get("name") or "the other station"
    return f"The high water warning at {other} is still in effect."


def _partner_action(link: dict, advice: str) -> str:
    """Give a household the next action for the other station's actual condition."""
    other = link.get("name") or "the other station"
    if advice == "peer":
        return f"The monitor has no current readings from {other}. " + direct_status(
            other, link.get("number")
        )
    if advice == "peer_status":
        return direct_status(other, link.get("number"))
    if advice == "peer_tank":
        return f"The monitor at {other} will text you when you can use water normally again."
    if advice == "peer_monitor":
        return f"Please ask a homeowner on site to arrange a check of the monitor at {other}."
    if advice == "peer_well":
        return WELL_HOLD
    if advice == "peer_power":
        return f"Please arrange for someone to check the power at {other}."
    what = "pumps" if advice == "peer_pump" else "septic system"
    return f"Please arrange for a plumber to check the {what} at {other}."


def _paired_water_recovery(snapshot: dict, advice: str) -> str:
    """Distinguish a continuing STOP from a partner that still needs checking."""
    if advice != "stop":
        link = snapshot.get("station_link") or {}
        here = snapshot.get("system_name") or "this station"
        text = f"{KEEP_LIMITING} The water level at {here} has dropped. "
        text += _partner_action(link, advice)
        if snapshot.get("well_signal") and advice != "peer_well":
            text += " " + WELL_HOLD
        return report_text(["LIMIT WATER USE", text])
    text = "The level here has dropped. " + _partner_warning(snapshot)
    if "panel_alarm" in snapshot["alarms"]:
        text += " " + alarm_message("panel_alarm", "raise")
    if snapshot.get("well_signal"):
        text += " " + WELL_HOLD
    return report_text([action_label(advice), text])


# Format remaining restrictions after the independently qualified normal-level recovery.
def recovery_message(snapshot, advice):
    if advice == "stop" or advice.startswith("peer"):
        return _paired_water_recovery(snapshot, advice)
    if advice == "well_ended":
        return WELL_ENDED
    if advice == "well_check":
        return (
            "SERVICE NEEDED\nThe tank level has dropped. "
            + WELL_HOLD
            + " Text STATUS for an update."
        )
    if advice in ("well_active", "well_unknown"):
        return (
            ("SERVICE NEEDED" if advice == "well_active" else "MONITOR PROBLEM")
            + "\n"
            + advice_text(advice)
        )
    if advice == "panel":
        return "LIMIT WATER USE\n" + (LIMIT_WATER_USE + " ") + alarm_message("panel_alarm", "raise")
    checks = [
        name for name in ("pump_cycling", *IDLE_PUMP_ALARMS) if name in snapshot.get("alarms", {})
    ]
    if checks and advice == "normal":
        advice = "service"
    text = {
        "normal": RECOVERED,
        "septic": "LIMIT WATER USE\n" + SEPTIC_RESTRICTION,
        "service": "SERVICE NEEDED\nThe septic tank level is back to normal. You can resume normal water use unless the plumber or homeowners have advised otherwise. Please arrange for a plumber to check the pumps.",
        "off": RECOVERED,
    }[advice] + (" " + pump_off_text(snapshot) if pump_off_text(snapshot) else "")
    if checks and advice in ("service", "off"):
        text += " " + " ".join(description(name, snapshot) + "." for name in checks)
    if advice in ("normal", "off") or checks and advice == "service":
        for number in (1, 2):
            if "maintenance_pump%d" % number in snapshot.get("alarms", {}):
                text += " " + outstanding_condition("maintenance_pump%d" % number) + "."
    return text


# Render cached service observations without acquiring or saving state.
def sysinfo_message(report, include_findings=True):
    from core.system_information import finite, size

    lines = [
        "Monitor Software " + report.get("version", VERSION),
        "Monitor software restarts: "
        + str(
            report.get("software_restarts")
            if report.get("software_restarts") is not None
            else "unavailable"
        ),
    ]
    findings = report.get("findings", [])
    if findings and include_findings:
        lines += ["WARNING: " + item["message"] for item in findings[:4]]

    lines.append(
        "Monitor program: stopped"
        if report.get("monitor_running") is False
        else "Monitor running for: " + format_interval(report.get("monitor_uptime_seconds", 0))
    )
    obs = report.get("observations", {})
    uptime = obs.get("device_uptime_seconds")
    lines.append(
        "Device powered for: " + (format_interval(uptime) if finite(uptime) else "unavailable")
    )
    age = report.get("input_age_seconds")
    lines.append(
        "Last input read: "
        + (format_interval(age, True) + " ago" if finite(age) else "unavailable")
    )
    for key, label in (("storage", "Storage"), ("temporary", "Temporary storage")):
        field = obs.get(key, {})
        if (
            isinstance(field, dict)
            and finite(field.get("free_bytes"))
            and finite(field.get("total_bytes"))
            and field["total_bytes"] > 0
        ):
            lines.append(
                "%s free: %s (%d%%)"
                % (
                    label,
                    size(field["free_bytes"]),
                    100 * field["free_bytes"] / field["total_bytes"],
                )
            )
            growth = field.get("used_growth_bytes")
            if finite(growth) and growth >= 1024 * 1024:
                lines.append(label + " used growth: " + size(growth))
        else:
            lines.append(label + " free: unavailable")
    ram = obs.get("ram", {})
    lines.append(
        "Memory available: " + size(ram.get("available_bytes") if isinstance(ram, dict) else None)
    )
    totals = obs.get("sms_totals", {})
    if totals.get("scope") == "all_device_since_boot" and all(
        type(totals.get(k)) is int and totals[k] >= 0 for k in ("sent", "received")
    ):
        lines.append(text_message_counts(totals["sent"], totals["received"]))
    else:
        lines.append("Device-wide text-message counts: unavailable")
    cell = obs.get("cellular", {})
    lines.append(
        "Cellular network: "
        + (
            "connected"
            if cell.get("registered") is True
            else "not connected"
            if cell.get("registered") is False
            else "unverified"
        )
    )
    lines.append("SIM: " + str(obs.get("sim_state") or "unverified")[:40])
    if isinstance(cell.get("signal"), str):
        lines.append("Cell signal: " + cell["signal"][:32])
    if finite(obs.get("temperature_c"), -100):
        lines.append("Temperature: %g C" % obs["temperature_c"])
    lines.append(
        "Clock: " + ("verified" if obs.get("clock", {}).get("verified") is True else "unverified")
    )
    age = report.get("age_seconds")

    if report.get("target") == "simulator":
        lines.append("Simulator; resource readings describe the host unless overridden")
    return report_text(lines) + "\n"


# Render cached service observations without acquiring or saving state.
def monitor_info_lines(info):
    from core.system_information import finite, size
    from core.subscriptions import display_phone

    lines = [info.get("name", "Monitor")]
    if "number" in info:
        lines.append(
            "Phone: "
            + display_phone(info.get("number"))
            + (
                "; cellular network unavailable"
                if info.get("registered") is False
                else "; cellular state unknown"
                if info.get("registered") is None
                else ""
            )
        )
    lines += [
        "Monitor running for: " + format_interval(info["uptime"])
        if finite(info.get("uptime"))
        else "Monitor running time unavailable",
        "Storage available: " + size(info.get("storage")),
        "Memory available: " + size(info.get("ram")),
    ]
    counts = info.get("counts")
    lines.append(
        text_message_counts(counts["sent"], counts["received"])
        if counts
        else "Text-message counts unavailable"
    )
    if info.get("send_failures"):
        lines.append(str(info["send_failures"]) + " text-send failures since software start")
    anomaly = info.get("anomalies", {}).get("unrecognized", {})
    if anomaly.get("count"):
        lines.append(
            "Unrecognized messages: %d; latest %s ago"
            % (anomaly["count"], format_interval((anomaly.get("age_seconds") or 0)))
        )
    lines.append(
        "Monitor software restarts: "
        + str(
            info.get("software_restarts")
            if info.get("software_restarts") is not None
            else "unavailable"
        )
    )
    lines.append("Software: " + info.get("version", "unavailable"))
    diagnostic_age = info.get("diagnostic_age")
    if not finite(diagnostic_age) or diagnostic_age > 45:
        lines.append(
            "Diagnostic readings: "
            + (
                format_interval(diagnostic_age, True) + " ago"
                if finite(diagnostic_age)
                else "unavailable"
            )
        )
    lines += ["WARNING: " + text for text in info.get("findings", [])[:6]]
    return lines


# Render cached service observations without acquiring or saving state.
def station_info_lines(info, status):
    from core.system_information import finite

    monitor = monitor_info_lines(info)
    lines = [info.get("name", "Monitor") if status else monitor[0]]
    if status:
        reading_age = status.get("input_age_seconds")
        reading_age = reading_age if finite(reading_age) else None
        label = (
            "Septic readings"
            if reading_age is not None and reading_age <= 300
            else "Last reported septic readings"
        )
        if status.get("monitor_mode") != "PLUMBER" and (reading_age is None or reading_age > 5):
            lines.append(
                label
                + ": "
                + (
                    format_interval(reading_age, True) + " ago"
                    if reading_age is not None
                    else "age unavailable"
                )
            )
        concerns = set(status.get("alarms", {})) - {"counter_snapshot_failure"}
        show_signals = bool(
            concerns or status.get("pending_problems") or status.get("high_water_condition")
        )
        body = local_status_message(
            status, include_floats=show_signals, include_message_counts=False
        )
        lines.extend(body.removeprefix(STATUS_HEADER + "\n").strip().splitlines())
    else:
        lines.append("Septic readings unavailable")
    lines.extend(["", "Monitor", *monitor[1:]])
    if status:
        baseline = status.get("periodic_baseline")
        unexpected = unexpected_line(status, baseline)
        if unexpected:
            lines.extend([activity_heading(status, baseline), *unexpected])
        probe = status.get("self_text") or {}
        if probe.get("result") and probe["result"] != SELF_TEXT_TEXT_MESSAGING_HAS_NOT_BEEN_TESTED:
            lines.append("Text-message test: " + probe["result"])
    return lines


REPORT_BUSY = "Diagnostic requests are busy. Please try again shortly."


# Each station renders only its own section. The requester appends the partner's reply verbatim.
def sysinfo_report(state, local, link, errors=(), peer_report=None, local_only=False):
    lines = station_info_lines(local, state)
    lines.extend("WARNING: " + error for error in errors)
    invalid = local.get("anomalies", {}).get("invalid", {})
    if invalid.get("count"):
        lines.append(
            invalid_message_count(
                invalid["count"],
                link.get("name", "the paired monitor"),
                invalid.get("age_seconds") or 0,
            )
        )
    if local_only:
        lines.extend(link.get("corruption_lines", []))
    if not local_only and link.get("configured", link.get("enabled")):
        if peer_report:
            lines.extend(("", peer_report))
        lines.extend(("", link["summary"]))
        lines.extend(link.get("corruption_lines", []))
        if link.get("service") == "disabled":
            lines.append("Pairing disabled")
        if link.get("sync_problem"):
            lines.append("WARNING: Phone-list synchronization has not completed")
    from core.subscriptions import display_numbers

    return display_numbers(report_text(lines) + "\n")


# Describe only levels established by the available raw signals, never gallons or inferred flow.
def water_level_text(state):
    from core.pumping_watch import normal_water_level

    x = state.get("inputs") or {}
    if state.get("quality") != "good":
        return "Septic tank level: readings unavailable"
    if x.get("high_water") is True:
        return "Septic tank level: too high"
    if x.get("high_water") is not False:
        return "Septic tank level: unknown"
    sand = "stop_supply" in x or state.get("panel_profile") == "sand_filter"
    if normal_water_level(x, sand):
        if any(
            name in state.get("alarms", {}) for name in ("high_water", "lag_float", "lag_check")
        ):
            return "Septic tank level: normal range. Checking recovery."
        return "Septic tank level: normal range"
    if x.get("lag_output", x.get("s2_request")) is True:
        return "Septic tank level: below alarm. Extra pumping requested."
    if x.get("lead_float", x.get("lead_request")) is True:
        return "Septic tank level: below alarm. Pumping requested."
    return "Septic tank level: below the alarm level"


# Select at most one recent problem from existing observations, without inventing history.
def status_recent_line(values, names, now):
    if now is None:
        return None
    recent = []
    for (state, _), name in zip(values, names):
        last = (state or {}).get("last_abnormal") or {}
        when = last.get("cleared_at") or last.get("detected_at")
        if (
            last
            and last.get("name") not in (state or {}).get("alarms", {})
            and when is not None
            and 0 <= now - when <= 7 * 86400
        ):
            label = (
                "septic tank level too high"
                if last.get("name") == "high_water"
                else ALARM_TEXT.get(last.get("name"), ("Earlier problem",))[0].lower()
            )
            recent.append(
                (
                    when,
                    "Recent: "
                    + name
                    + " "
                    + label
                    + "; "
                    + ("ended " if last.get("cleared_at") is not None else "observed ")
                    + format_interval(now - when, True)
                    + " ago.",
                )
            )
    return max(recent, key=lambda item: item[0])[1] if recent else None


# A cached visit cannot establish that an unreachable partner is paused.
def paused_stations(state: dict, rows: list, peer_replied: bool | None) -> list[int]:
    link = state.get("station_link") or {}
    return [
        i
        for i, (v, _, _) in enumerate(rows)
        if (v or {}).get("monitor_mode") == "PLUMBER"
        and (
            i == 0
            or (
                not link.get("failed")
                and not link.get("error")
                and (peer_replied if peer_replied is not None else state.get("visit_confirmed"))
            )
        )
    ]


def _high_water_detail(state: dict, available: bool) -> str:
    """Keep the STOP instruction while explaining a low contact awaiting confirmation."""
    if not available or (state.get("inputs") or {}).get("control_power_ok") is not True:
        return "The high water warning still applies."
    if (state.get("high_water_condition") or {}).get("active") is False:
        return CHECKING_LEVEL
    return "A septic tank is too full."


def _level_detail(value: dict, name: str, reason: str, available: bool, brief: bool) -> str:
    """Name the affected tank without repeating the sole station's weekly summary."""
    alarms = value["alarms"]
    if "high_water" in alarms and reason == "stop":
        return name + " - " + _high_water_detail(value, available)
    if (
        reason in ("essential", "gradual")
        and {"high_water", "lag_check", "lag_float"} & alarms.keys()
    ):
        return "" if brief or not available else name + " - " + CHECKING_LEVEL
    if reason != "lag_pending" and ("lag_check" in alarms or "lag_float" in alarms):
        return name + " tank level warning."
    if "high_water" in alarms:
        return name + " - The high water warning still applies."
    return ""


# Share the exact requested-report headline with web banners, without another advice table.
def status_summary(state: dict, reason: str, peer_replied: bool | None = None) -> str:
    if reason == "unknown" and not state.get("storage_recovery"):
        from core.homeowner_status import status_observations

        rows = status_observations(state, peer_replied)
        if paused_stations(state, rows, peer_replied):
            return ""
    if reason in ("monitor", "unknown") and state.get("configuration_recovery"):
        return CONFIG_STORAGE_PROBLEM
    if reason in ("monitor", "unknown") and state.get("storage_recovery"):
        return STORAGE_PROBLEM
    return advice_text(reason, state)


_ACTION_LABELS = {
    "stop": "STOP WATER USE",
    "limit": "LIMIT WATER USE",
    "monitor": "MONITOR PROBLEM",
    "service": "SERVICE NEEDED",
    "normal": "NORMAL",
}


# Use one action vocabulary for weekly, requested and welcome summaries.
def action_label(reason):
    from core.homeowner_status import household_action

    return _ACTION_LABELS[household_action(reason)]


# Keep action, origin and uncertainty visible without routine pump telemetry.
def status_report(
    state: dict, advice: str | None = None, weekly: bool = False, peer_replied: bool | None = None
) -> str:
    from core.homeowner_status import status_advice, status_observations
    from core.subscriptions import display_numbers

    reason = advice or status_advice(state, peer_replied)
    rows = status_observations(state, peer_replied)
    link = state.get("station_link") or {}
    names = [state.get("system_name", "Monitor"), link.get("name", "Other monitor")]
    details = []
    paired = len(rows) > 1
    visiting = paused_stations(state, rows, peer_replied)
    if visiting:
        both = len(visiting) == 2 and state.get("visit_confirmed")
        where = "both stations" if both else " and ".join(names[i] for i in visiting)
        details.append(
            "Septic warnings are paused at " + where + " until 8 PM for a plumber visit."
        )
        if paired and not both:
            details.append("The pause is not confirmed at both stations.")
    if reason == "normal" and not all(available for _, _, available in rows):
        reason = "unknown"
    label = action_label(reason)
    summary = status_summary(state, reason, peer_replied)
    if not summary:
        label = "PLUMBER VISIT"
        summary = details.pop(0)
    elif reason == "unknown" and paired and not state.get("storage_recovery"):
        summary = "Current conditions cannot be confirmed at both stations."
    for index, (value, age, available) in enumerate(rows):
        name = names[index]
        value = value or {}
        alarms = value.get("alarms", {})
        if value.get("texts_off"):
            details.append(
                name + " - Automatic texts are OFF."
                if not index or available
                else name + " - Automatic texts were OFF at last report."
            )
        if not available and index not in visiting:
            if index and peer_replied is False:
                details.append(name + " - No reply to this STATUS request.")
                verified = link.get("last_verified_at")
                if verified is not None and state.get("generated_at", 0) >= verified:
                    details.append(
                        "Last successful contact: "
                        + format_interval(state["generated_at"] - verified, True)
                        + " ago."
                    )
                details.append(direct_status(name, link.get("number")))
            elif index and peer_replied is True:
                details.append(name + " - Monitor replied. Current readings unavailable.")
            elif index and link.get("active") is False:
                details.append(name + " - Readings unavailable. Monitor marked out of service.")
            else:
                details.append(name + " - Readings unavailable.")
                if age:
                    details.append("Last readings " + format_interval(age, True) + " ago.")
                if index and not value:
                    details.append("No recent reply.")
                if (
                    index
                    and link.get("last_verified_at") is not None
                    and state.get("generated_at", 0) >= link["last_verified_at"]
                ):
                    details.append(
                        "Last successful contact: "
                        + format_interval(state["generated_at"] - link["last_verified_at"], True)
                        + " ago."
                    )
        if available and "inputs" not in value and reason == "normal" and not weekly:
            details.append(name + " - Current septic tank level is unknown.")
        retained = visiting and not available
        if alarms and not retained and reason not in ("normal", "unknown"):
            detail = _level_detail(value, name, reason, available, weekly and not paired)
            if detail:
                details.append(detail)
        for alarm in status_alarm_names(list(alarms)):
            if alarm == "input_communication_failure":
                continue
            if retained or alarm not in ("high_water", "lag_check", "lag_float"):
                prefix = "Earlier warning not cleared: " if retained else ""
                details.append(
                    name + " - " + prefix + outstanding_condition(alarm, value).rstrip(".") + "."
                )
        if value.get("counter_snapshot", {}).get("totals_incomplete"):
            details.append(name + " earlier pump totals unavailable.")
        if pump_off_text(value):
            details.append(name + " - " + pump_off_text(value))
        if "unknown" in value.get("pump_modes", {}).values():
            details.append(name + " pump switch position not recorded.")
        if value.get("pending_problems") and reason != "pending":
            details.append(name + " is checking a possible problem.")
        signal = value.get("well_signal")
        if signal and reason not in ("well_unknown", "well_active"):
            if not available or signal == "unknown":
                details.append(WELL_UNKNOWN)
            elif signal == "active":
                details.append("Well shutoff signal active. " + WELL_HOLD)
            elif reason == "normal" and not weekly:
                details.append(
                    "The well pump may need a manual reset. It may be restarted only if the problem is resolved and no restrictions remain. Please let the other homes know first and follow the instructions at the well breaker box."
                )
            elif reason != "normal":
                details.append(WELL_HOLD)
    if reason == "normal":
        if any(
            (v or {}).get("alarms")
            or (v or {}).get("counter_snapshot", {}).get("totals_incomplete")
            for v, _, _ in rows
        ):
            label = "SERVICE NEEDED"
            summary = "Septic tank levels are normal." if paired else "Septic tank level is normal."
        elif any(
            (v or {}).get("pump_modes", {}).get(pump) in ("off", "unknown")
            for v, _, _ in rows
            for pump in ("pump1", "pump2")
        ):
            label = "SERVICE NEEDED"
        elif any("inputs" not in (v or {}) for v, _, _ in rows) and not weekly:
            label = "MONITOR PROBLEM"
            summary = "Current conditions cannot be confirmed."
        elif not details:
            if paired:
                summary = "Everything looks good at both stations."
            elif weekly:
                summary = "Everything looks good at " + names[0] + "."
            else:
                summary = "Everything looks good."
    if label != "PLUMBER VISIT" and reason in ("monitor", "unknown", "well_unknown"):
        details.append("Any earlier water-use restrictions still apply.")
    if not weekly:
        recent = status_recent_line([(v, a) for v, a, _ in rows], names, state.get("generated_at"))
        if recent:
            details.append(recent + " LOG shows the details.")
    if state.get("visit_notice"):
        details.append(
            "Plumber visit scheduled for " + visit_date(state["visit_date"]) + " from 5 AM to 8 PM."
        )
    return display_numbers(report_text([label, summary, *dict.fromkeys(details)]))


# Render communication observations supplied by the link policy without deciding reachability here.
def link_summary(
    name,
    condition,
    issue,
    verified_age=None,
    history=None,
    possible_power_loss=False,
    reply_received=None,
):
    if reply_received is False:
        text = "No reply from " + name + "."
        if verified_age is not None:
            text += " Last successful contact " + format_interval(verified_age) + " ago."
        if condition in ("invalid", "failed_invalid"):
            text += " Received " + issue + "."
        if possible_power_loss:
            text += " The other monitor may have lost power or cellular service."
        return text
    if reply_received and condition == "ok":
        verified_age = None
    label = {
        "failed_invalid": "no reply; " + issue + " received",
        "failed": "no reply",
        "invalid": issue + " received",
        "retrying": "retrying",
        "ok": "working",
        "unverified": "not yet verified",
    }[condition]
    text = "Cellular link to " + name + " " + label
    if verified_age is not None:
        text += "; last verified " + format_interval(verified_age) + " ago"
    if possible_power_loss:
        text += ". The other monitor may have lost power or cellular service."
    if history:
        text += "; " + history[0] + " " + format_interval(history[1]) + " ago"
    return text + "." if reply_received else text


# Cellphone command replies: subscription, administrator and communication families.

PHONE_NUMBER_REQUIRED = (
    "A 10-digit US number or an international number with +country code will work."
)

PHONE_NUMBER_SYNTAX = (
    "A US number has 10 digits, as in 206-555-0101. International numbers need a +country code."
)

SUBSCRIBER_NAME_SYNTAX = "Your name can be up to four words, as in SUBSCRIBE Mary Ann Smith."

SUBSCRIBER_NAME_TOO_LONG = "A name or label can be up to 40 characters."

SUBSCRIBER_NAME_NOT_NUMBER = "SUBSCRIBE needs a name, such as SUBSCRIBE Pat."

SUBSCRIBER_REQUIRED = "A subscriber's name or phone number is needed."

SUBSCRIBER_NOT_FOUND = "That number is not subscribed yet. The person can join by texting SUBSCRIBE with their name from that phone."

SUBSCRIBER_NAME_AMBIGUOUS = (
    "More than one subscriber has that name. The phone number works until each name is unique."
)

SUBSCRIBER_NAME_NOT_FOUND = "No subscribed number has that name"

CLEAR_SERVICE_REQUIRED = "STATUS CLEAR requires the running monitor"

DETAILS_SERVICE_REQUIRED = "STATUS DETAILS requires the running monitor."

CLEAR_ADMIN_REQUIRED = "STATUS CLEAR requires administrator permission"


def administrator_change_reply(granted, target):
    return "Administrator permission " + ("granted to " if granted else "revoked from ") + target


def administrator_unchanged_reply(granted, target):
    return target + (" is already an administrator" if granted else " is not an administrator")


def administrator_notice(granted):
    return "Your monitor administrator permission has been " + ("granted" if granted else "revoked")


SUBSCRIBER_CHANGES_BUSY = "Subscriber changes unavailable during recovery or pairing"


def administrator_redirect(primary_name, primary_number):
    from core.subscriptions import display_phone

    return (
        primary_name
        + " handles administrator permissions at "
        + display_phone(primary_number)
        + "."
    )


ADMINISTRATOR_OPERATION_REQUIRED = (
    "ADMIN GRANT gives administrator permission. ADMIN REVOKE removes it."
)


def administrator_confirmation(code, destination, operation, warning):
    question = (
        "Unsubscribe " + destination
        if operation in ("UNSUBSCRIBE", "REMOVE")
        else operation.title() + " administrator permission for " + destination
    )
    return (
        question
        + "?"
        + (" " + warning if warning else "")
        + "\nTo confirm, please reply ADMIN CONFIRM "
        + code
        + " within 5 minutes."
    )


def administrator_change_failed(exc):
    return "Administrator change not confirmed: " + str(exc)


def administrator_required_reply(records, sender):
    return (
        ADMINISTRATOR_REQUIRED
        if sender in records
        else "A subscription is needed first. You can text SUBSCRIBE with your name."
    )


def administrator_list_rows(records):
    return [
        n + " - " + (r["name"] or "(name not provided)")
        for (n, r) in records.items()
        if r.get("administrator")
    ]


def administrator_list_reply(lines):
    return "Administrators\n\n" + (
        report_text(lines) if lines else FIRST_ADMINISTRATOR_SERVICE_REQUIRED
    )


ADMINISTRATOR_SYNTAX = "The options are ADMIN LIST, ADMIN GRANT and ADMIN REVOKE. GRANT and REVOKE take a name or phone number."

ADMINISTRATOR_CONFIRMATION_EXPIRED = (
    "That confirmation is invalid or has expired. You can make the original request again."
)

FIRST_ADMINISTRATOR_SERVICE_REQUIRED = (
    "No administrators remain. A new one can be appointed on site over Wi-Fi using Service Sign-In."
)
LAST_ADMINISTRATOR_WARNING = "This is the last administrator. You can make someone else an administrator first. If you confirm now, appointing another administrator will require an on-site visit and Service Sign-In."
REMOVE_ADMIN_REQUIRED = "Only an administrator can remove another subscriber"
REMOVE_SYNTAX = "REMOVE works with a subscriber name or phone number."
REMOVE_SELF = "UNSUBSCRIBE ends your own subscription."
UNSUBSCRIBE_TARGET_GUIDANCE = "UNSUBSCRIBE on its own ends your subscription. Administrators can remove someone else with REMOVE followed by their name."


# Name the removed membership identically for requester and removed phone.
def unsubscribed_reply(name):
    return name + " has been unsubscribed."


ADMINISTRATOR_NO_CHANGE = "Administrator permission required; no change made"

SUBSCRIPTIONS_PAIRING_BUSY = "Pairing is in progress. You can try again when setup finishes."


def subscription_redirect(primary_name, primary_number):
    from core.subscriptions import display_phone

    return (
        primary_name + " handles subscription changes at " + display_phone(primary_number) + "."
        if primary_number
        else "Subscriber changes are unavailable. " + MONITOR_CHECK
    )


UPDATES_SYNTAX = "UPDATES ON and UPDATES OFF control weekly updates. Warnings continue either way."


def subscribed_reply(name):
    return (
        "You are subscribed as "
        + name
        + ". You will receive warnings and weekly updates on Wednesdays.\nSTATUS shows current conditions. HELP lists your options."
    )


SUBSCRIPTION_SAVE_FAILED = "The monitor couldn't read or save subscriptions. Your change is unconfirmed. You can try again."


def command_without_arguments(command):
    return command + " works on its own."


SUBSCRIBER_LIST_RECOVERING = "No change made. The subscriber list is recovering. You can try again later. If this continues, the monitor should be checked."


def weekly_preference_reply(enabled):
    return "Weekly updates " + ("ON" if enabled else "OFF") + ". Warning messages remain ON."


# Peers in a list are rows, not report continuations; ordinary iPhone spacing needs no device logic.
def subscriber_list(issues, records, sender):
    if not records:
        return "No subscribers."
    subscribers, administrators = [], []
    for number, record in records.items():
        rows = administrators if record.get("administrator") else subscribers
        icon = ("🕒" if record["periodic_status"] else "\u3000") + " "
        rows.append(
            icon
            + (record["name"] or "(name not provided)")
            + (" (you)" if number == sender else "")
            + (" — Duplicate name" if number in issues else "")
        )
    groups = ["🕒 Weekly updates"]
    if subscribers:
        groups.append("\n".join(subscribers))
    if administrators:
        groups.append("Administrators\n" + "\n".join(administrators))
    return "\n\n".join(groups)


def subscriber_list_reply(listing, recovery_error):
    return "Subscriber list recovery is incomplete.\n" + listing if recovery_error else listing


SUBSCRIBER_NAME_CORRECTION = "A unique name is needed. The phone number still works."

SUBSCRIBER_NAME_IN_USE = "Someone else uses that name. Could you try a different one?"


def subscription_renamed(name):
    return "Your subscription name is now " + name + ". You will continue receiving messages."


def subscription_full(limit):
    return (
        "Subscription not added: all "
        + str(limit)
        + " subscription slots are full. You can still request STATUS."
    )


SUBSCRIBE_FIRST = "You're not subscribed yet. You can join by texting SUBSCRIBE with your name. STATUS works without a subscription."


def subscription_unchanged(records, sender):
    return "You are already subscribed as " + records[sender]["name"] + "."


def text_test_two_way_message_test_complete(test):
    return "TEST reply received from " + test["destination"] + ". Two-way message test complete."


TEXT_TEST_ACKNOWLEDGMENT = "TEST reply received. Two-way message test complete."

TEXT_TEST_REQUEST = "Communication test. Could you reply TEST within 5 minutes?"

TEXT_TEST_ADMIN_REQUIRED = "Administrator permission required to test another phone"


def text_test_already_active(destination):
    return "A communication test is already active for " + destination


TEXT_TEST_NOT_WAITING = "No communication test is waiting for your TEST reply"

TEXT_TEST_BUSY = "All test slots are busy. You can try again when a test finishes."


def text_test_within_5_minutes(test):
    return "No TEST reply received from " + test["destination"] + " within 5 minutes."


def text_test_waiting_up_to_5_minutes_for_a(test):
    return (
        "Test message sent to "
        + test["destination"]
        + ". Waiting up to 5 minutes for a TEST reply."
    )


def text_test_test_ended(test):
    return "Could not send the test message to " + test["destination"] + ". Test ended."


def text_test_but_a_test_reply_was_received(test):
    return (
        "The send command reported failure for "
        + test["destination"]
        + ", but a TEST reply was received."
    )


PUMP_SYNTAX = "The options are PUMP 1 OFF, PUMP 1 AUTO, PUMP 2 OFF and PUMP 2 AUTO."

ADMINISTRATOR_REQUIRED = "Administrator permission required"
TEXTS_OFF = "Automatic texts are OFF, including high water warnings. Text TEXTS ON to resume."
TEXTS_ON = "Automatic texts are ON."
TEXTS_SAVE_FAILED = "Could not save the automatic text setting. Check STATUS."

PUMP_SERVICE_REQUIRED = "Pump settings require the running monitor service"


def past_problems_cleared(snapshot):
    return "Past STATUS notices cleared. Current warnings and recovery checks are unchanged."


PUMP_REVIEW_PENDING = "Pump operation still needs checking."
CLEAR_UNVERIFIED = "Current readings unavailable. Earlier warnings still apply."
CLEAR_UNPOWERED = "Check power and pump switch settings before clearing pump warnings."
CYCLING_REVIEW_WAIT = (
    "Frequent starts warning remains. Wait ten minutes without another start on the affected pump."
)
SINGLE_PUMP_WAIT = (
    "The monitor will clear the pump warning automatically when the available pump "
    "lowers the water to normal. No further command is needed."
)


def pump_release(advice: str, administrative: bool) -> str:
    """Lift the restriction without reporting a repair or a measured switch position."""
    if administrative:
        detail = "The pump warning has been cleared by an administrator."
    else:
        detail = {
            "resume1": "Pump 1 is keeping up. Pump 2 is recorded as OFF.",
            "resume2": "Pump 2 is keeping up. Pump 1 is recorded as OFF.",
        }[advice]
    return report_text(["NORMAL WATER USE", "You can resume normal water use. " + detail])


def status_clear_report(local: str, result: str, peer: str, reply: str | None) -> str:
    """Name both stations. A missing reply leaves the other station's outcome unknown."""
    other = reply or "Clearing not confirmed. Try STATUS CLEAR again later."
    return f"{local}\n{result}\n\n{peer}\n{other}"


def status_cleared(state: dict, cleared: list[str], reasons: dict[str, str]) -> str:
    """Give the requesting administrator a local result without issuing water-use permission."""
    lines = ["Past STATUS notices cleared."]
    for name in cleared:
        lines.append("Cleared by administrator - " + ALARM_TEXT[name][0] + ".")
    if "review" in reasons:
        lines.append(reasons["review"])
    for name in status_alarm_names(list(state["alarms"])):
        label = (
            POWER_CONFLICT
            if name == "control_power_failure" and _power_conflict(state)
            else description(name, state)
        )
        detail = "Still active - " + label.rstrip(".") + "."
        lines.append(reasons.get(name, detail))
    if state.get("well_signal") == "active":
        lines.append(WELL_ACTIVE)
    elif state.get("well_signal") == "unknown" or (
        state.get("well_signal") == "ended"
        and (state["quality"] != "good" or not (state.get("inputs") or {}).get("control_power_ok"))
    ):
        lines.append(WELL_UNKNOWN)
    from core.homeowner_status import status_advice

    if status_advice(state) == "stop":
        lines.append("STOP WATER USE")
    if not state["alarms"] and not reasons and not state.get("well_signal"):
        lines.append(
            "Checking a possible problem."
            if state.get("pending_problems")
            else "No active warnings at the time of review."
        )
    return "\n".join(lines)


def pump_review_wait(starts: int, stops: int) -> str:
    """Describe the evidence still missing, without identifying an ambiguous failed pump."""
    retry = " If the warning remains after that, text STATUS CLEAR again."
    if stops:
        return "The monitor needs to see the unexpected pump operation stop." + retry
    pump = {1: "Pump 1", 2: "Pump 2", 3: "both pumps"}[starts]
    when = "each is needed" if starts == 3 else "it's needed"
    return f"The monitor needs to see {pump} start the next time {when}." + retry


COMMUNICATION_USE_PING_OR_PING_FOLLOWED_BY_A = "PING works on its own or with a count from 1 to 5."

NO_PAIRED_MONITOR = "This monitor is set up on its own."

COMMUNICATION_COMMUNICATION_CHECKS_ARE_BUSY_PLEASE_TRY_AGAIN = (
    "Communication checks are busy; please try again shortly"
)


def link_check_result(name, outcome, run):
    return f"Text message link to {name}: {outcome}. {run['done']} of {run['total']} checks passed."


PAIRING_REQUIRES_WIFI = (
    "Add or Remove Monitor is available through Service Sign-In over station Wi-Fi."
)
MONITOR_REINITIALIZE_REQUIRED = "Set up this monitor again on site and add it to the system."


# Confirm the sender's own subscription name at the top of HELP.
def subscribed_as(name):
    return "Subscribed as " + name + "."


# Menu headings are presentation only. The dispatcher still checks each actual operation.
def menu_heading(command):
    if command.startswith("HELP "):
        return "Septic Monitor"
    return {
        "HELP": "Septic Monitor",
        "LIST": "Septic Monitor",
        "ADMIN": "Administration",
        "SERVICE": "Maintenance",
        "PUMPS": "Maintenance",
    }.get(command)


# Keep literal examples identical in menus and individual command help.
HELP_LINES = {
    "LIST": "Show subscribers",
    "REMOVE Morgan": "Remove a subscriber",
    "ADMIN LIST": "Show administrators",
    "ADMIN GRANT Morgan": "Make Morgan an admin",
    "ADMIN REVOKE Morgan": "Remove admin rights",
    "STATUS DETAILS": "Pumps and monitor health",
    "PING": "Check the monitor link",
    "TEST Morgan": "Test texting with Morgan",
    "PUMPS": "Record switch positions",
    "TEXTS OFF": "Stop automatic texts",
    "TEXTS ON": "Resume automatic texts",
    "REBOOT": "Restart this monitor",
    "STATUS CLEAR": "Review system warnings",
    "STATUS": "Check now. Allow 30 sec.",
    "SUBSCRIBE Pat": "Warnings & weekly texts",
    "LOG": "Recent problem details",
    "PLUMBER": "Check plumber visit date",
    "PLUMBER Nov 3": "Plan a plumber visit",
    "PLUMBER CANCEL": "Cancel or end the visit",
    "UPDATES OFF": "Updates off, warnings on",
    "UPDATES ON": "Resume weekly updates",
    "UNSUBSCRIBE": "Stop automatic messages",
    "ADMIN": "Subscribers and admins",
    "SERVICE": "Maintenance commands",
    "LOG 3": "Third newest in each list",
    "LOG 3 5": "Entries 3 through 5, newest first",
    "LOG -1": "Oldest in each list",
    "LOG S 3 5": "Septic entries 3 through 5",
    "LOG M ALL": "All monitor entries",
    "LOG CLEAR": "Erase history immediately. Active warnings stay on.",
    "PING 3": "Check 3 times. Choose 1 to 5.",
    "TEST": "Reply within 5 minutes to a text test.",
}


# Keep each command on its own line so a reader can copy it.
def _add_commands(lines, *commands):
    for command in commands:
        lines.extend((command, "  " + HELP_LINES[command]))


# Show examples only after help_reply has checked access and station ownership.
def _topic_help(lines, topic, config, admin):
    if topic in ("LOG", "LOG CLEAR"):
        if topic == "LOG":
            lines.extend(("LOG", "  Newest septic and monitor entries per station"))
            _add_commands(lines, "LOG 3", "LOG 3 5", "LOG -1", "LOG S 3 5", "LOG M ALL")
            lines.append("Use S for septic or M for monitor. Long replies may be shortened.")
        if admin:
            _add_commands(lines, "LOG CLEAR")
            if config.get("partner", {}).get("number"):
                lines.append("  Requests both stations. Check both results.")
    elif topic == "STATUS":
        _add_commands(lines, "STATUS", "STATUS DETAILS")
        if admin:
            _add_commands(lines, "STATUS CLEAR")
    elif topic == "PING":
        if not config.get("partner", {}).get("number"):
            return NO_PAIRED_MONITOR
        _add_commands(lines, "PING", "PING 3")
    elif topic == "TEST":
        _add_commands(lines, "TEST")
        if admin:
            _add_commands(lines, "TEST Morgan")
    elif topic == "PLUMBER":
        _add_commands(lines, "PLUMBER")
        if admin:
            _add_commands(lines, "PLUMBER Nov 3", "PLUMBER CANCEL")
    elif topic == "TEXTS":
        _add_commands(lines, "TEXTS OFF", "TEXTS ON")
        lines.append("Applies to this station, including high water warnings.")
    elif topic == "UPDATES":
        _add_commands(lines, "UPDATES OFF", "UPDATES ON")
    elif topic == "SUBSCRIBE":
        _add_commands(lines, "SUBSCRIBE Pat")
        lines.append("Use your own name. Send again to change it.")
    elif topic == "HELP":
        lines.append("Text HELP for your options or HELP LOG for examples.")
    elif topic in ("REMOVE", "ADMIN GRANT", "ADMIN REVOKE"):
        _add_commands(lines, topic + " Morgan")
        lines.append("Use a name or number.")
    else:
        _add_commands(lines, topic)
        tips = {
            "REBOOT": "Use the confirmation code in the reply.",
            "STATUS CLEAR": (
                "Text either monitor after checking the problem. Each monitor clears past notices "
                "and eligible pump warnings. Keeps LOG."
            ),
        }
        if topic in tips:
            lines.append(tips[topic])
    return "\n".join(lines) + "\n"


# Keep common tasks short and give each phone the next available action.
def help_reply(
    config,
    *,
    member,
    admin,
    recovering,
    replica,
    name=None,
    menu="HELP",
    updates=True,
    topic=None,
):
    if topic in ("ADMIN", "SERVICE", "PUMPS", "PUMP"):
        menu = "PUMPS" if topic == "PUMP" else topic
        topic = None
    if (
        topic
        in (
            "STATUS CLEAR",
            "LOG CLEAR",
            "TEXTS",
            "REBOOT",
            "REMOVE",
            "ADMIN LIST",
            "ADMIN GRANT",
            "ADMIN REVOKE",
        )
        and not admin
    ):
        return ADMINISTRATOR_REQUIRED
    if topic == "PLUMBER" and not member:
        return VISIT_SUBSCRIBER
    if menu in ("ADMIN", "SERVICE", "PUMPS") and not admin:
        return ADMINISTRATOR_REQUIRED
    lines = []

    if recovering:
        lines.append(
            "The subscriber list has not fully recovered. If this continues, the monitor should be checked."
        )
    membership = topic in (
        "SUBSCRIBE",
        "UNSUBSCRIBE",
        "UPDATES",
        "REMOVE",
        "ADMIN LIST",
        "ADMIN GRANT",
        "ADMIN REVOKE",
    )
    if replica and (membership or (not topic and menu in ("HELP", "ADMIN"))):
        partner = config.get("partner", {})
        lines.append(
            subscription_redirect(partner.get("name", "Lift Station"), partner.get("number"))
        )
        if membership:
            return "\n".join(lines) + "\n"
    if topic:
        return _topic_help(lines, topic, config, admin)
    if menu == "ADMIN":
        if not replica:
            _add_commands(
                lines,
                "LIST",
                "REMOVE Morgan",
                "ADMIN LIST",
                "ADMIN GRANT Morgan",
                "ADMIN REVOKE Morgan",
            )
            lines.append("Use a name or number.")
    elif menu == "SERVICE":
        from core.subscriptions import display_phone

        partner = config.get("partner", {})
        lines.append("Text the station to check.")
        if partner.get("number"):
            for station, key in ((config, "station_number"), (partner, "number")):
                if station.get(key):
                    title = station.get("system_name") or station.get("name") or "Monitor"
                    lines.extend((title, display_phone(station[key])))
        _add_commands(lines, "STATUS DETAILS")
        if partner.get("number"):
            _add_commands(lines, "PING")
        _add_commands(
            lines, "TEST Morgan", "PUMPS", "TEXTS OFF", "TEXTS ON", "REBOOT", "STATUS CLEAR"
        )
    elif menu == "PUMPS":
        lines.extend(
            (
                "Check switches first.",
                "Texts record settings.",
                "PUMP 1 OFF",
                "PUMP 1 AUTO",
                "PUMP 2 OFF",
                "PUMP 2 AUTO",
                "Texts cannot run pumps.",
            )
        )
    else:
        if member and name:
            lines.append(subscribed_as(name))
        if admin:
            lines.append("You are an administrator.")
        if not member:
            _add_commands(lines, "STATUS", "SUBSCRIBE Pat")
            lines.append("Use your name for Pat.")
        else:
            _add_commands(lines, "STATUS", "STATUS DETAILS", "LOG", "PLUMBER")
            if admin:
                _add_commands(lines, "PLUMBER Nov 3", "PLUMBER CANCEL")
            _add_commands(lines, "LIST")
            if not replica:
                lines.extend(("SUBSCRIBE Pat", "  Change your name"))
                if updates:
                    _add_commands(lines, "UPDATES OFF")
                else:
                    _add_commands(lines, "UPDATES ON")
                _add_commands(lines, "UNSUBSCRIBE")
            if admin:
                _add_commands(lines, "ADMIN", "SERVICE")
            lines.append("For examples, text HELP LOG or HELP STATUS.")
    return "\n".join(lines) + "\n"


UNKNOWN_COMMAND = "I didn't recognize that command. HELP lists your options.\n"


# Pumping evidence explanations: no diagnosis is inferred.
def recovery_reason(evidence):
    if not evidence:
        return "Pumping demand lasted longer than expected."
    age = format_interval(evidence["seconds"])
    if evidence["kind"] == 0:
        return (
            "Lead has remained active for "
            + age
            + "."
            + (" Lag demand also occurred." if evidence.get("lag") else "")
        )
    if evidence["kind"] == 1:
        return "Lag demand has remained active for " + age + " with one pump OFF."
    pump = evidence["pump"]
    return "Pump %d has operated repeatedly; no operation of Pump %d was observed for %s." % (
        pump,
        3 - pump,
        age,
    )


# Link integrity presentation.
def integrity_lines(counts, source=None, report_age=0):
    if (
        not isinstance(counts, (list, tuple))
        or len(counts) != 3
        or any(
            not isinstance(pair, (list, tuple))
            or len(pair) != 2
            or any(type(v) is not int for v in pair)
            or not 0 <= pair[1] <= pair[0]
            for pair in counts
        )
    ):
        return []
    if not counts[-1][1] or report_age >= 86400:
        return []
    if source and report_age >= 1:
        from core.intervals import format_interval

        source += " (reported " + format_interval(report_age) + " ago)"
    lines = ["Corrupt msgs" + (" from " + source if source else " received") + ":"]
    for label, (total, bad) in zip(("Today", "7 days", "30 days"), counts):
        percent = 100 * bad / total if total else None
        text = (
            ("<0.1" if 0 < percent < 0.1 else ("%.1f" % percent).rstrip("0").rstrip("."))
            if percent is not None
            else None
        )
        lines.append(
            "  "
            + label
            + ": "
            + (
                "%s of %s (%s%%)" % (format(bad, ","), format(total, ","), text)
                if total
                else "no messages received"
            )
        )
    return lines


# Shared operator notices and complete statements.
NOT_SUBSCRIBED = "Your number is not subscribed."
MONITOR_STARTED = "The monitor has started."


# Identify the originating installation without assuming its name or authorship.
def send_failure_notice():
    return "Couldn't send a message to any subscriber. The monitor needs a check."


def service_message(message):
    return "SERVICE MESSAGE\n" + message


def manually_off(number):
    return "Pump %d is recorded as OFF." % number


BOTH_OFF = "With both switches OFF, automatic pumping is unavailable. Both switches need checking right away."


def pump_setting_notice(pump, mode, off_count, other_mode="auto"):
    if off_count == 2:
        return "Both pump switches are recorded as OFF. " + BOTH_OFF
    if mode == "off":
        return manually_off(pump)
    if off_count == 0:
        if other_mode != "auto":
            return "Pump %d recorded as AUTO. Other switch position not recorded." % pump
        return "Pump %d recorded as AUTO. Both switches recorded as AUTO." % pump
    return "Pump %d is recorded as AUTO. " % pump + manually_off(3 - pump)


def pump_setting_reply(pump, mode):
    return (
        "Pump %d recorded as %s. Its panel switch should be on %s. This request does not operate the pump."
        % (pump, mode.upper(), mode.upper())
    )


def pump_switch_reminder(modes):
    """Use the two reported settings to give practical panel instructions."""
    first, second = (modes["pump1"], modes["pump2"])
    if first == second == "off":
        return BOTH_OFF
    if first == second == "auto":
        return "Both pump switches should be on AUTO. The red switch on the ALTERNATING RELAY should be on ALTERNATE so the pumps take turns."
    if {first, second} == {"off", "auto"}:
        settings = (
            "Pump 1 should be on AUTO and Pump 2 OFF."
            if first == "auto"
            else "Pump 1 should be OFF and Pump 2 on AUTO."
        )
        working = "A (Pump 1)" if first == "auto" else "B (Pump 2)"
        return f"{settings} The red switch on the ALTERNATING RELAY should be on {working}."
    return "Both pump switches and the red switch on the ALTERNATING RELAY should match the pumps in service."


# Identify the affected station even when its partner carries the administrator hint.
def pump_setting_hint(name, number="", inputs=None, off=(), idle=None):
    from core.subscriptions import display_phone

    inputs = inputs or {}
    destination = name + (" at " + display_phone(number) if number else "")
    if idle:
        return (
            name + "\nIf Pump %d was intentionally switched off, text PUMP %d OFF to %s. "
            "In that case the alternating relay should be on %s. Text PUMP %d AUTO when it returns to service."
            % (idle, idle, destination, "B" if idle == 1 else "A", idle)
        )
    if off:
        active = [i for i in off if inputs.get("pump%d_running" % i)]
        if active:
            return (
                name
                + "\nPump %d is running even though it is marked OFF. Its switch and recorded setting should be checked."
                % active[0]
            )
        working = 3 - off[0] if len(off) == 1 else None
        return (
            name
            + "\nThe available pump did not respond as expected. Its switch should be on AUTO and the alternating relay on "
            + (
                "A (Pump 1)."
                if working == 1
                else "B (Pump 2)."
                if working == 2
                else "the working pump."
            )
        )
    if (
        not inputs.get("s1_request")
        and not inputs.get("s2_request")
        and any(inputs.get(p + "_running") for p in ("pump1", "pump2"))
    ):
        return (
            name
            + "\nA pump is running when it should be stopped. Check whether a switch is set to MAN."
        )
    reason = "A pump did not respond as expected."
    return (
        name
        + "\n"
        + reason
        + " If it was switched off manually, you can text PUMP 1 OFF or PUMP 2 OFF to "
        + destination
        + ". PUMP 1 AUTO or PUMP 2 AUTO records its return to service. Texts cannot operate pumps."
    )


# Monitor diagnostic findings and suggested service actions.
DIAGNOSTIC_AVAILABLE_MEMORY_IS_LOW = "Available memory is low"

DIAGNOSTIC_REVIEW_PROCESS_MEMORY_AND_RECENT_GROWTH_IN_DETAILS = (
    "Review process memory and recent growth in Details"
)


def diagnostic_monitor_memory_has_grown_by(growth):
    from core.system_information import size

    return "Monitor memory has grown by " + size(growth)


DIAGNOSTIC_COMPARE_LATER_READINGS_SUSTAINED_GROWTH_NEEDS_SOFTWARE_REVIEW = (
    "Compare later readings; sustained growth needs software review"
)

DIAGNOSTIC_SERVICE_LOG_EXCEEDS_ITS_EXPECTED_LIMIT = "Service log exceeds its expected limit"

DIAGNOSTIC_ASK_THE_SOFTWARE_MAINTAINER_TO_CHECK_LOG_TRUNCATION = (
    "Ask the software maintainer to check log truncation and recurring errors"
)

DIAGNOSTIC_CPU_USE_HAS_STAYED_HIGH = "CPU use has stayed high"

DIAGNOSTIC_REVIEW_PROCESSES_IN_THE_DEVICE_DIAGNOSTIC_PAGES = (
    "Review processes in the device diagnostic pages"
)

DIAGNOSTIC_DEVICE_TEMPERATURE_IS_HIGH = "Device temperature is high"

DIAGNOSTIC_CHECK_ENCLOSURE_CONDITIONS_VERIFY_COMPONENT_TEMPERATURE_MARGINS = (
    "Check enclosure conditions; verify component temperature margins"
)


def diagnostic_sim_is_not_ready(observation):
    return "SIM is not ready: " + observation["sim_state"]


DIAGNOSTIC_OPEN_DEVICE_SETTINGS_DIAGNOSTICS_TO_CHECK_SIM_ACTIVATION = (
    "Open Device Settings & Diagnostics to check SIM activation or PIN requirements"
)

DIAGNOSTIC_NOT_REGISTERED_ON_THE_CELLULAR_NETWORK = "Not registered on the cellular network"

DIAGNOSTIC_CHECK_THE_SIM_ANTENNAS_AND_SERVICE_USING_DEVICE = (
    "Check the SIM, antennas and service using Device Settings & Diagnostics"
)

DIAGNOSTIC_CLOCK_ACCURACY_UNVERIFIED = "Clock accuracy unverified"

DIAGNOSTIC_CHECK_CLOCK_AND_TIME_RECOVERY_BEFORE_RELYING_ON = (
    "Check clock and time recovery before relying on scheduled messages"
)


def diagnostic_nearly_full(label):
    return label + " nearly full"


DIAGNOSTIC_OPEN_DETAILS_TO_IDENTIFY_GROWING_FILES_ASK_THE = (
    "Open Details to identify growing files; ask the software maintainer to review them"
)


def diagnostic_has_few_file_slots_left(label):
    return label + " has few file slots left"


DIAGNOSTIC_ASK_THE_SOFTWARE_MAINTAINER_TO_CHECK_FOR_ACCUMULATING = (
    "Ask the software maintainer to check for accumulating files"
)


def diagnostic_has_grown_substantially(label):
    return label + " has grown substantially"


DIAGNOSTIC_REVIEW_THE_SOFTWARE_FOR_WORK_OR_CONNECTIONS_THAT = (
    "Review the software for work or connections that are not finishing"
)

DIAGNOSTIC_DIAGNOSTIC_READINGS_UNAVAILABLE_OR_STALE = "Diagnostic readings unavailable or stale"

DIAGNOSTIC_OPEN_DIAGNOSTICS_AND_CHECK_WHETHER_THE_COLLECTION_WORKER = (
    "Open Diagnostics and check whether the collection worker is running"
)

DIAGNOSTIC_REVIEW_MONITOR_PROGRESS_AND_REBOOT_HISTORY = "Review monitor progress and reboot history"


DIAGNOSTIC_MONITORING_PROGRAM_IS_NOT_RUNNING = "Monitoring program is not running"

DIAGNOSTIC_RUN_CHECK_PREREQUISITES_IN_INITIAL_SETUP_AND_FOLLOW = (
    "Run Check Prerequisites in Initial Setup and follow its instructions"
)

DIAGNOSTIC_INSPECTION_MODE_IS_ACTIVE = "Plumber visit in progress"

DIAGNOSTIC_VISIT = "Monitoring will resume at 8 PM. PLUMBER CANCEL ends the visit early."

DIAGNOSTIC_NO_FRESH_INPUT_READINGS = "No fresh input readings"

DIAGNOSTIC_CHECK_INPUT_MODULE_POWER_AND_ITS_CONNECTION_TO = (
    "Check input-module power and its connection to the monitor"
)

DIAGNOSTIC_CHECKPOINT_WORKER_STALLED = "Pump counter storage worker is not responding"
DIAGNOSTIC_CHANGED_PUMP_TOTALS_ARE_OVERDUE_FOR_SAVING = "Changed pump totals are overdue for saving"

DIAGNOSTIC_CHECK_STORAGE_WORKER_HEALTH_AND_PERSISTENT_STORAGE_DO = (
    "Check storage-worker health and persistent storage; do not delete the saved snapshots"
)

DIAGNOSTIC_PUMP_TOTALS_COULD_NOT_BE_SAVED = "Pump totals could not be saved"

DIAGNOSTIC_CHECK_PERSISTENT_STORAGE_AND_ASK_THE_SOFTWARE_MAINTAINER = (
    "Check persistent storage and ask the software maintainer for help"
)

DIAGNOSTIC_SOME_TEXT_MESSAGES_COULD_NOT_BE_SENT = "Some text messages could not be sent"

DIAGNOSTIC_CHECK_THE_MODEM_WEB_INTERFACE_AND_QUEUE_CAPACITY = (
    "Check the modem web interface and queue capacity"
)

DIAGNOSTIC_TEXT_MESSAGES_ARE_WAITING_TO_SEND = "Text messages are waiting to send"

DIAGNOSTIC_CHECK_THE_MODEM_WEB_INTERFACE = "Check the modem web interface"


# Pairing progress notices and modem loopback result wording.

PAIRING_PAIRING_STORAGE_FAILED = "Pairing settings could not be saved. Local monitoring continues. Monitor storage needs checking before another attempt."


def pairing_waiting_for_it_to_respond(target):
    from core.subscriptions import display_phone

    return "Pairing requested with " + display_phone(target) + ". Waiting for it to respond."


PAIRING_APPLYING_PAIRING_CHANGE_CHECKING_THE_SIBLING_MONITOR = (
    "Applying the setup change. Checking the other monitor."
)

PAIRING_SUBSCRIBER_LIST_CHANGED_DURING_PAIRING_REVIEW_BOTH = (
    "The subscriber list changed during pairing. After reviewing both lists, you can start again."
)

PAIRING_PAIRING_CANCELED = "Pairing canceled."


def pairing_pairing_completion(action):
    return (
        "Pairing complete. Both monitors responded and the phone list was copied."
        if action in ("ADD", "ENABLE")
        else "Pairing disabled. Local monitoring continues."
        if action == "DISABLE"
        else "Pairing removed. This monitor operates independently."
    )


def pairing_use_settings_pairing_over_wi_fi_to(action, affected, name, target, text):
    return (
        name
        + " completed "
        + {
            "ADD": "pairing",
            "ENABLE": "pairing activation",
            "DISABLE": "pairing suspension",
            "REMOVE": "pairing removal",
        }[action]
        + " with "
        + affected
        + target
        + ".\n"
        + text
        + "\nYou can reverse this change in Settings > Pairing over Wi-Fi."
    )


def pairing_pairing_change_did_not_complete_existing_monitoring(reason):
    return (
        reason
        + "\nPairing change did not complete. Existing monitoring continues. You can try again in Settings > Pairing over Wi-Fi."
    )


PAIRING_PHONE_LIST_COPIED_CHECKING_THAT_BOTH_MONITORS = (
    "Phone list copied. Checking that both monitors are ready."
)

PAIRING_SUBSCRIBER_LIST_REVIEW_DOES_NOT_MATCH_START = (
    "The subscriber list review no longer matches. Pairing needs to start again."
)


def pairing_within_30_minutes(op):
    return (
        op["identity"]["name"]
        + " responded.\nTo continue, please enter code "
        + op["code"]
        + " in Settings > Pairing at "
        + op["identity"]["name"]
        + " within 30 minutes."
    )


PAIRING_PAIRING_STOPPED_BECAUSE_SETTINGS_COULD_NOT_BE = "Pairing stopped because settings could not be saved. You can try again after monitor storage is fixed."


def pairing_timed_out_while(op):
    return "Timed out while " + op["phase"].replace("_", " ")


def pairing_no_response(name: str) -> str:
    """Keep the protocol phase in service diagnostics and give the requester a concrete check."""
    return f"No reply from {name}. Please check power and cellular service at {name}."


SELF_TEXT_TEXT_MESSAGING_HAS_NOT_BEEN_TESTED = "Text messaging has not been tested."

SELF_TEXT_TESTING_TEXT_MESSAGING = "Testing text messaging…"

SELF_TEXT_A_TEXT_MESSAGE_TEST_IS_IN_PROGRESS = "A text-message test is in progress."

SELF_TEXT_PLEASE_WAIT_BEFORE_TESTING_AGAIN = "Please wait before testing again."

SELF_TEXT_THIS_MONITOR_S_CELLPHONE_NUMBER_IS_NOT = (
    "This monitor’s cellphone number is not configured."
)

SELF_TEXT_TEXT_MESSAGE_SENT_AND_RECEIVED = "Text message sent and received."

SELF_TEXT_COULD_NOT_SEND_THE_TEST_TEXT_MESSAGE = "Could not send the test text message."

SELF_TEXT_NO_REPLY_RECEIVED_TEXT_MESSAGING_COULD_NOT = (
    "No reply received. Text messaging could not be verified."
)


# Complete statements shared across different report detail levels.
SEPTIC_RESTRICTION = LIMIT_WATER_USE + " There's still a problem that needs a plumber's attention."
SENSOR_CONFLICT = "The water-level sensors gave conflicting readings."


def text_message_counts(sent, received):
    return "Text messages since power-up: %d sent; %d received" % (sent, received)


def invalid_message_count(count, source, age):
    return "%d invalid %s from %s; latest %s ago" % (
        count,
        "msg" if count == 1 else "msgs",
        source,
        format_interval(age),
    )


def monitor_recovery_finding(reason, blocked=False):
    return "Monitor recovery: " + reason + (" (automatic reboot deferred)" if blocked else "")


# Add elapsed time after formatting the warning's actual advice.
def warning_context(text, state, names, phase, prepared_at=None):
    if not text:
        return text
    notes = []
    if phase == "remind":
        since = [
            state["alarms"][n]["since"]
            for n in names
            if n in state.get("alarms", {}) and state["alarms"][n].get("since") is not None
        ]
        now = state.get("generated_at") if prepared_at is None else prepared_at
        if since and now is not None and now >= min(since):
            notes.append("First noticed " + format_interval(now - min(since), True) + " ago.")
    if phase in ("monitor", "settings_fault"):
        text = "MONITOR PROBLEM\n" + text
    if phase in ("raise", "remind", "high_fell"):
        from core.homeowner_status import warning_action

        action = warning_action(state, names)
        label = (
            "PUMP CHECK"
            if len(names) == 1 and names[0] in IDLE_PUMP_ALARMS and action == "service"
            else _ACTION_LABELS[action]
        )
        text = label + "\n" + text
        if (
            "high_water" in names
            and state.get("well_signal")
            and "do not restart" not in text.lower()
        ):
            notes.append(WELL_HOLD)
    body, separator, detail = text.partition("\n\nDetails: ")
    return report_text([body, *notes]) + (separator + detail if separator else "")


PROBLEM_SERVICE_REQUIRED = "LOG requires the running monitor."


# Keep component identities station-local. Names follow the drawn references; no duplicate wiring table.
PROBLEM_COMPONENTS = {
    "water_level": "Tank level",
    "pumps": "Both pumps",
    "discharge": "Discharge piping",
    "inflow": "Incoming load",
    "input_wiring": "Sensing wiring",
    "permission": "Permission wiring",
    "contactor1": "Contactor1 and CS1 current switch",
    "contactor2": "Contactor2 and CS2 current switch",
    "pump1": "Pump 1",
    "pump2": "Pump 2",
    "dose_timer": "Repeat-cycle timer (Time_Delay_Relay)",
}
LAKESIDE_PROBLEM_COMPONENTS = {
    "ro_float": "RO float",
    "ro_relay": "IR4 RO relay",
    "bypass": "R1 bypass",
    "high_float": "High Water float",
    "high_relay": "IR1 High Water relay",
    "lag_float": "Lag Pump On float",
    "lag_relay": "IR2 Lag relay",
    "lead_float": "Lead Pump On float",
    "stop_float": "Pumps Off (Stop) float",
    "lead_latch": "IR3 Lead/Stop latch",
    "low_alarm": "R4 - Redundant Off/Low Level alarm relay",
    "high_alarm": "R3 - High Water alarm relay",
    "sand_alarm": "R2 - Sand Filter alarm relay",
    "alarm_bus": "Common alarm wiring (DT1)",
    "control_protection": "Fused control supply and 5 A control fuse",
    "selector1": "P1 pump selector",
    "selector2": "P2 pump selector",
    "alternator": "Alternating relay (Alternating_Relay)",
    "motor_supply1": "CB1 - Pump 1 breaker and motor start/control box",
    "motor_supply2": "CB2 - Pump 2 breaker and motor start/control box",
}
SAND_PROBLEM_COMPONENTS = {
    "ro_float": "F5 RO float",
    "ro_relay": "R1 low-level relay",
    "high_float": "F1 High Water float",
    "high_relay": "R2 - High Water relay",
    "lag_float": "F2 Lag Pump On float",
    "lead_float": "F3 Lead Pump On float",
    "stop_float": "F4 Pumps Off (Stop) float",
    "lead_latch": "R3 - Lead latch",
    "control_protection": "U1 - Relays Breaker and control supply",
    "selector1": "SW1 - P1 pump selector",
    "selector2": "SW2 - P2 pump selector",
    "alternator": "Alternating_Relay1 - Alternating relay",
    "lag_delay": "TR1 - Lag Pump On Delay Relay",
    "lag_run": "TR2 - Lag Pump Run Timer",
    "motor_supply1": "U2/U3 - Motor breakers; MS1 - Manual motor starter",
    "motor_supply2": "U2/U3 - Motor breakers; MS2 - Manual motor starter",
}

# Stable within a RAM history; compact bit positions do not enter stored or wire schemas.
PROBLEM_WATER_NAMES = ("lag_float", "lag_check", "high_water", "frequent_lag_float")
PROBLEM_FLOAT_PAIRS = (
    ("High Water", "Redundant Off"),
    ("High Water", "Lag demand"),
    ("Lag demand", "Lead latch"),
    ("High Water", "Stop supply"),
)
PROBLEM_MODES = ("auto", "off", "hand", "unknown")


# Encode two observed or possible motor-current states with Pump 1 as the low bit.
def _problem_pump_mask(pair):
    return int(bool(pair[0])) | (int(bool(pair[1])) << 1)


# Select components using only saved evidence and the station's drawing identity.
def _problem_components(text, sand, keys):
    catalog = SAND_PROBLEM_COMPONENTS if sand else LAKESIDE_PROBLEM_COMPONENTS
    names = [
        catalog[key] if key in catalog else PROBLEM_COMPONENTS[key] for key in dict.fromkeys(keys)
    ]
    return text + "\nItems worth checking: " + "; ".join(names) + "."


# An ambiguous alternator selection is not a uniquely identified missing pump.
def _problem_pump_numbers(mask):
    return ", ".join(str(i + 1) for i in range(2) if mask & (1 << i)) or "none"


# Use observed demand and qualified existing alarms, never instantaneous hydraulic guesses.
def problem_observation(family, names, state, config):
    x = state.get("inputs") or {}
    sand = config.get("panel_profile") == "sand_filter"
    if family == "permission":
        if not x.get("control_power_ok"):
            return None
        permission, bus = x.get("auto_supply"), x.get("panel_alarm")
        if permission and ("panel_alarm" not in names or not bus):
            return None  # Recovery qualification is not a new problem.
        if not permission and sand and not (x.get("redundant_off_float") or x.get("high_water")):
            return None  # A normal low-water cutoff cannot refresh a held supply fault.
        evidence = (
            permission,
            bus,
            x.get("redundant_off_float") if sand else None,
            x.get("high_water"),
        )
    elif family == "water":
        # Capture threshold stages and a changed trip command, not routine timer cycling.
        if not x.get("control_power_ok"):
            return None
        flags = sum(1 << i for i, name in enumerate(PROBLEM_WATER_NAMES) if name in names)
        lag = (
            x.get(lag_input(sand))
            if (x.get("auto_supply") and (not sand or x.get("stop_supply")))
            else None
        )
        evidence = (flags, x.get("high_water"), x.get("shunt_trip_voltage"), lag)
    elif family == "control_power_failure":
        if x.get("control_power_ok") is not False:
            return None
        evidence = ()
    elif family == "pump_response_mismatch":
        possible = state.get("panel", {}).get("possible_motor_states", [])
        actual = [x.get("pump1_running"), x.get("pump2_running")]
        if not possible or actual in possible:
            return None
        expected = sum(1 << mask for mask in {_problem_pump_mask(pair) for pair in possible})
        modes = config.get("panel", {}).get("pump_modes", {})
        evidence = (
            expected,
            _problem_pump_mask(actual),
            bool(x.get("s1_request")),
            bool(x.get("s2_request")),
            bool(x.get("control_power_ok")),
            bool(x.get("auto_supply")),
            PROBLEM_MODES.index(modes.get("pump1", "unknown")),
            PROBLEM_MODES.index(modes.get("pump2", "unknown")),
        )
    elif family == "float_sequence":
        conflicts = (
            state.get("float_conflicts") if state.get("float_conflicts_observable") else None
        )
        if not conflicts:
            return None
        observed = {(c["higher"], c["lower"]) for c in conflicts}
        evidence = (sum(1 << i for i, pair in enumerate(PROBLEM_FLOAT_PAIRS) if pair in observed),)
    elif family == "pump_cycling":
        alarm = state["alarms"][family]
        if alarm.get("resumed"):
            return None
        evidence = tuple(alarm["evidence"])
    elif family in IDLE_PUMP_ALARMS:
        reason = state.get("single_pump_evidence")
        if not reason or reason["pump"] != 2 - IDLE_PUMP_ALARMS.index(family):
            return None
        return (reason["pump"],), (2, reason["pump"], int(reason["seconds"]))
    elif family == "pumping_recovery":
        reason = state.get("pumping_recovery_evidence")
        if reason is None:
            return None
        evidence = (2, reason["pump"]) if reason["kind"] == 2 else (0, bool(reason.get("lag")))
        return evidence, (*evidence, int(reason["seconds"]))
    elif family.startswith("maintenance_pump"):
        # A persisted warning is not a new witnessed drawdown.
        if state["alarms"][family].get("resumed"):
            return None
        evidence = ()
    elif family.endswith("_long_run"):
        number = family[4]
        if not x.get("pump" + number + "_running"):
            return None
        duration = state["pumps"]["pump" + number].get("current_observed_run_seconds", 0)
        if duration < config["long_run_seconds"]:
            return None
        # Save the threshold-time observation but do not update solely as time elapses.
        return (), (int(duration), bool(x.get("s1_request")), bool(x.get("s2_request")))
    elif family == "redundant_off_low_level":
        if not sand or not x.get("control_power_ok") or x.get("redundant_off_float") is not False:
            return None
        evidence = (bool(x.get("high_water")), bool(x.get("auto_supply")))
    else:
        return None
    return evidence, evidence


# Render a saved septic problem; component associations are checks, not diagnosed failed parts.
def problem_description(family, evidence, config):
    sand = config.get("panel_profile") == "sand_filter"
    if family == "permission":
        permission, bus, ro, high = evidence
        if not permission:
            text = "Pumping permission lost (IN8). Control power ON."
            if sand:
                text += (
                    " High Water "
                    + ("ON" if high else "OFF")
                    + "; F5 "
                    + ("active." if ro else "inactive.")
                )
                # With High Water active, R2 itself supplies the permission path; R1 is bypassed.
                keys = (
                    ["high_relay", "high_float"] if high else ["high_relay", "ro_relay", "ro_float"]
                )
                keys += ["permission", "input_wiring"]
            else:
                text += (
                    " Alarm "
                    + ("ON." if bus else "OFF.")
                    + " High Water "
                    + ("ON." if high else "OFF.")
                )
                keys = ["water_level", "ro_float", "ro_relay"]
                # A valid active IR1 output needs the R1 feed; an open R1 alone
                # cannot explain missing permission while High Water is observed.
                keys += ["high_float", "high_relay"] if high else ["bypass"]
                keys.append("input_wiring")
        else:
            text = "Alarm bus active although pumping permission is present. High Water input " + (
                "active." if high else "inactive."
            )
            # IN7 does not identify which alarm branch is active; R2 disconnection is not field-confirmed.
            keys = [
                "water_level",
                "ro_float",
                "ro_relay",
                "low_alarm",
                "high_alarm",
                "sand_alarm",
                "alarm_bus",
            ]
        return _problem_components(text, sand, keys)
    if family == "water":
        flags, high, trip, lag = evidence
        labels = (
            "Lag demand sustained",
            "Lag demand check warning",
            "High Water warning",
            "Repeated Lag demand",
        )
        text = (
            "; ".join(
                "High Water warning still open"
                if i == 2 and not high
                else "Lag warning still open"
                if i == 0 and lag is not True
                else label
                for i, label in enumerate(labels)
                if flags & 1 << i
            )
            + "."
        )
        if high is not None:
            text += " High Water input " + ("active." if high else "inactive.")
        text += " Lag demand " + (
            "unavailable." if lag is None else "active." if lag else "inactive."
        )
        if trip is not None:
            text += (
                " Fresh-water trip command "
                + ("active" if trip else "inactive")
                + " (breaker position unverified)."
            )
        keys = ["water_level", "inflow", "pumps", "discharge"]
        if flags & 4:
            keys += ["high_float"] + ([] if sand else ["high_relay"])
        if flags & 11:
            keys += ["lag_float", "stop_float"] + ([] if sand else ["lag_relay", "lead_latch"])
            if sand:
                keys += ["lag_delay", "lag_run"]
        return _problem_components(text, sand, keys)
    if family == "control_power_failure":
        text = "No control-power indication at " + ("IN2" if sand else "IN6") + "."
        return _problem_components(text, sand, ["control_protection", "input_wiring"])
    if family == "pump_response_mismatch":
        expected, actual, s1, s2, power, permission, mode1, mode2 = evidence
        possible = [mask for mask in range(4) if expected & (1 << mask)]
        counts = sorted({(mask & 1) + ((mask >> 1) & 1) for mask in possible})
        missing = sum(
            1 << i
            for i in range(2)
            if not actual & (1 << i) and all(mask & (1 << i) for mask in possible)
        )
        unexpected = sum(
            1 << i
            for i in range(2)
            if actual & (1 << i) and not any(mask & (1 << i) for mask in possible)
        )
        text = (
            "Expected number of pumps running: "
            + " or ".join(map(str, counts))
            + ". "
            + (
                "Neither pump was running.",
                "Pump 1 was running.",
                "Pump 2 was running.",
                "Both pumps were running.",
            )[actual]
        )
        if missing:
            text += " Missing Pump " + _problem_pump_numbers(missing) + " response."
        if unexpected:
            text += " Unexpected Pump " + _problem_pump_numbers(unexpected) + " response."
        text += " S1/S2 " + ("ON" if s1 else "OFF") + "/" + ("ON" if s2 else "OFF") + "."
        text += (
            " Recorded P1/P2 settings: "
            + PROBLEM_MODES[mode1].upper()
            + "/"
            + PROBLEM_MODES[mode2].upper()
            + "."
        )
        if not power:
            text += " Control-power input inactive."
        elif not permission:
            text += " Pumping permission absent."
        # If no individual path can be distinguished by this evidence, name both.
        suspect = missing | unexpected or 3
        keys = []
        if power:
            keys.append("alternator")
        for i in range(2):
            if suspect & 1 << i:
                keys += [
                    "selector" + str(i + 1),
                    "contactor" + str(i + 1),
                    "motor_supply" + str(i + 1),
                    "pump" + str(i + 1),
                ]
        keys.append("input_wiring")
        return _problem_components(text, sand, keys)
    if family == "float_sequence":
        (mask,) = evidence
        # The Lakeside RO field is permission, not an independent float observation.
        names = {
            "Redundant Off": "Redundant Off input" if sand else "Pumping permission",
            "High Water": "High Water input",
            "Lag demand": "Lag demand",
            "Lead latch": "Lead latch",
            "Stop supply": "Stop supply",
        }
        keys = []
        facts = []
        clues = {
            "High Water": ["high_float"] + ([] if sand else ["high_relay"]),
            "Redundant Off": ["ro_float", "ro_relay"],
            "Lag demand": ["lag_float", "stop_float"]
            + ([] if sand else ["lag_relay", "lead_latch"]),
            "Lead latch": ["lead_float", "stop_float", "lead_latch"],
            "Stop supply": ["stop_float"],
        }
        for i, (higher, lower) in enumerate(PROBLEM_FLOAT_PAIRS):
            if mask & 1 << i:
                facts.append(names[higher] + " active, " + names[lower] + " inactive")
                keys += clues[higher] + clues[lower]
        return _problem_components(
            "; ".join(facts) + ".", sand, ["water_level", *keys, "input_wiring"]
        )
    if family == "pump_cycling":
        return _problem_components(
            cycling_text(evidence) + ".",
            sand,
            ["water_level", "inflow", "pumps", "lead_float", "stop_float", "lag_float"],
        )
    if family in ("pumping_recovery", *IDLE_PUMP_ALARMS):
        kind, data, seconds = evidence
        if kind == 2:
            text = "Pump %d started repeatedly. No Pump %d starts observed in %s." % (
                data,
                3 - data,
                format_interval(seconds),
            )
            keys = [
                "alternator",
                "selector" + str(3 - data),
                "contactor" + str(3 - data),
                "input_wiring",
            ]
        else:
            text = (
                "Lead demand sustained for "
                + format_interval(seconds)
                + (" with Lag demand observed" if data else "")
                + "."
            )
            keys = [
                "water_level",
                "inflow",
                "pumps",
                "discharge",
                "lead_float",
                "stop_float",
                "lead_latch",
                "dose_timer",
            ]
            if data:
                keys += ["lag_float"] + (["lag_delay", "lag_run"] if sand else ["lag_relay"])
        return _problem_components(text, sand, keys)
    if family.startswith("maintenance_pump"):
        number = family[-1]
        text = (
            "Over at least seven days, eight or more consecutive drawdowns finished on the other pump after full Pump "
            + number
            + " primary calls. At least three had high combined run time."
        )
        keys = [
            "pump" + number,
            "motor_supply" + number,
            "contactor" + number,
            "discharge",
            "stop_float",
            "lead_float",
            "lead_latch",
        ]
        return _problem_components(text, sand, keys)
    if family.endswith("_long_run"):
        number = family[4]
        duration, s1, s2 = evidence
        text = (
            "Pump "
            + number
            + " ran for at least "
            + format_interval(duration)
            + ". S1/S2 "
            + ("ON" if s1 else "OFF")
            + "/"
            + ("ON" if s2 else "OFF")
            + "."
        )
        keys = ["selector" + number, "contactor" + number, "alternator"]
        if s1:
            keys.append("dose_timer")
        if s2:
            keys += ["lag_delay", "lag_run"] if sand else ["lag_float", "lag_relay", "stop_float"]
        if not (s1 or s2):
            keys.append("input_wiring")
        return _problem_components(text, sand, keys)
    if family == "redundant_off_low_level":
        high, permission = evidence
        text = (
            "Redundant Off input inactive with control power present. High Water input "
            + ("active" if high else "inactive")
            + "; pumping permission "
            + ("present." if permission else "absent.")
        )
        return _problem_components(
            text, sand, ["water_level", "ro_float", "ro_relay", "input_wiring"]
        )
    return "Problem details unavailable."


# Explain bounded health evidence without retaining raw errors, phone numbers or tokens.
def monitor_problem_description(family, evidence, config):
    if family == "software_start":
        return "Monitor software started." + (
            " Recent recovery: " + evidence[0] + "." if evidence else ""
        )
    if family == "queue_overflow":
        return "SMS queue rejected or displaced messages."
    if family == "software_exception":
        return "Unexpected software failure: " + (
            "preparing an outgoing text."
            if evidence == ("preparation",)
            else "processing an incoming text."
        )
    if family == "diagnostic_exception":
        return "Unexpected failure collecting monitor diagnostics."
    if family == "resource_problem":
        labels = {
            "clock": "Clock accuracy unverified",
            "storage_low": "Storage low",
            "temporary_low": "Temporary storage low",
            "ram_low": "Available memory low",
            "storage_inodes": "Storage file slots low",
            "temporary_inodes": "Temporary file slots low",
        }
        return "; ".join(labels[k] for k in evidence) + "."
    if family == "input_communication_failure":
        category = evidence[0]
        if category == "selector":
            category = "unknown"  # Historical records from earlier releases.
        reason = {
            "timeout": "Panel-input read timed out",
            "invalid": "Panel-input read returned an invalid response",
            "io": "Panel-input communication failed",
            "unknown": "No valid panel input reading",
        }[category]
        return reason + ". DAS power and RS-485 wiring are worth checking."
    if family == "sms_submission":
        observed = (
            "SMS submission command timed out"
            if evidence[0] == "timeout"
            else "SMS submission failed"
        )
        return (
            observed
            + " after retries. Delivery is unverified. The modem and SMS service may need checking."
        )
    if family == "self_text_no_reply":
        return "Self-text submitted; no return before deadline. It is unclear which direction failed. Texting and the receive hook may need checking."
    if family == "peer_outage":
        peer = {
            "lakeside": "Lift Station",
            "sand_filter": "Sand Filter",
            "partner": "Paired monitor",
        }[evidence[0]]
        return (
            peer
            + " did not acknowledge scheduled communication after retries. Both monitors, their power and cellular service are worth checking."
        )
    if family == "storage_recovery":
        parts = {
            "configuration": "monitor settings",
            "subscribers": "subscriber list",
            "pairing": "pairing settings",
        }
        return (
            "Storage recovery required for "
            + ", ".join(parts[part] for part in evidence)
            + ". Monitor storage, saved settings and recovery state need checking."
        )
    if family == "counter_storage":
        return (
            "Pump-total storage could not be fully restored; earlier totals may be incomplete."
            if evidence[0] == "restore"
            else "Pump totals could not be saved."
        ) + " Monitor storage needs checking."
    raise ValueError("Unknown monitor problem family")


# Render compact local times, retaining date/year when needed to disambiguate.
def problem_time(value, zone, previous=None):
    from zoneinfo import ZoneInfo

    try:
        tz = ZoneInfo(zone)
    except (ValueError, KeyError, TypeError):
        tz = timezone.utc
    instant = datetime.fromtimestamp(value, tz)
    prior = datetime.fromtimestamp(previous, tz) if previous is not None else None
    clock = str(instant.hour % 12 or 12) + instant.strftime(":%M %p")
    if prior and instant.date() == prior.date() and instant.utcoffset() == prior.utcoffset():
        return clock
    return (
        instant.strftime("%b")
        + " "
        + str(instant.day)
        + (", " + str(instant.year) if instant.year != datetime.now(tz).year else "")
        + ", "
        + clock
        + " "
        + instant.strftime("%Z")
    )


# Render one complete incident; combine component clues for both observations.
def problem_entry(number, record, config, describe):
    zone = config.get("display_timezone", "America/Los_Angeles")
    text = str(number) + ". " + problem_time(record.first_at, zone)
    if record.ended is None:
        text += " - ongoing"
    elif record.ended != record.first_at:
        text += " - " + problem_time(record.ended, zone, record.first_at)
    lines = [text]
    if record.dismissed:
        if record.first is None:
            lines.append(ALARM_TEXT[record.family][0] + ".")
        lines.append("Cleared by administrator.")
    checks = []
    for at, evidence in ((None, record.first), (record.latest_at, record.latest)):
        if evidence is None:
            continue
        facts, _, components = describe(record.family, evidence, config).partition(
            "\nItems worth checking: "
        )
        lines.append(
            (problem_time(at, zone, record.first_at) + " - " if at is not None else "") + facts
        )
        if components:
            checks.extend(components.rstrip(".").split("; "))
    if checks:
        lines.append("Items worth checking: " + "; ".join(dict.fromkeys(checks)) + ".")
    return "\n".join("  " + line for line in lines)


# Render complete selected records within the existing source text budget.
def problem_history(config, septic, monitor, category, numbers, limit):
    from core.problem_details import selected

    lines = [config.get("system_name", "Septic System Monitor")]
    # Allocate equal space when both categories are requested so neither starves.
    groups = [
        (title, records, describe)
        for code, title, records, describe in (
            ("s", "Septic", septic, problem_description),
            ("m", "Monitor", monitor, monitor_problem_description),
        )
        if category in ("a", code)
    ]
    reserve = 512
    budget = (limit - len(lines[0].encode()) - reserve) // len(groups)
    for title, records, describe in groups:
        entries = selected(records, numbers)
        section = ["", title + " (" + str(len(records)) + " recorded)"]
        remaining = []
        for number, record in entries:
            entry = problem_entry(number, record, config, describe)
            if len(("\n".join(section + [entry])).encode()) <= budget and not remaining:
                section.append(entry)
            else:
                remaining.append(str(number))
        if not entries:
            section.append("  No matching records.")
        if remaining:
            suffix = remaining[0] + (" " + remaining[-1] if len(remaining) > 1 else "")
            section.append("  Text LOG " + title[0] + " " + suffix + " for remaining records.")
        lines.extend(section)
    if numbers == (1,) and any(len(records) > 1 for _, records, _ in groups):
        lines.append("LOG 2 and LOG ALL show older problems.")
    return "\n".join(lines)


# Preserve source-rendered sections; history is not current status.
def problem_report(local, peer_name=None, peer=None):
    text = "Problem history. STATUS shows current conditions.\n\n" + local
    if peer_name:
        text += "\n\n" + (peer or peer_name + "\n  Problem details unavailable.")
    return text


# Confirm each source independently; an unanswered clear is not a proven failure or success.
PROBLEM_CLEARED = "Problem history cleared."
PROBLEM_CLEAR_DENIED = "Administrator permission required; history retained."


def problem_clear_report(local, peer=None, reply=None):
    text = local + ": " + PROBLEM_CLEARED
    if peer:
        text += "\n" + peer + ": " + (reply or "Clearing not confirmed.")
    return text


# Include an explicit year even when the sender supplied only the month and day.
def visit_date(day):
    value = date.fromisoformat(day)
    return f"{value:%B} {value.day}, {value.year}"


# Describe the monitoring pause, including same-day edits made after 5 AM.
def visit_summary(day, active):
    if active:
        return (
            "Plumber visit recorded for "
            + visit_date(day)
            + ". Septic warnings are paused until 8 PM."
        )
    return (
        "Plumber visit recorded for "
        + visit_date(day)
        + ". Septic warnings will pause from 5 AM to 8 PM."
    )


VISIT_UNCHANGED = "This does not cancel the plumber's appointment."


# A cancellation changes monitoring only. Never imply cancellation with the plumber.
def visit_change(old, day, was_active, active):
    if day:
        return visit_summary(day, active) + " Reply PLUMBER CANCEL to cancel the pause."
    if was_active:
        return "The monitoring pause ended early. Septic monitoring is resuming. " + VISIT_UNCHANGED
    return "The monitoring pause for " + visit_date(old) + " has been canceled. " + VISIT_UNCHANGED


# Name the station before claiming that monitoring is resuming.
def visit_update(old, day, was_active, active, confirmed, station, partner):
    where = "" if confirmed else " at " + station
    if day:
        text = "The monitoring pause" + where + " has moved to " + visit_date(day) + "."
        text += (
            " Septic warnings are paused until 8 PM."
            if active
            else " Septic warnings will pause from 5 AM to 8 PM."
        )
    elif was_active:
        text = "The monitoring pause" + where + " ended early."
    else:
        text = "The monitoring pause" + where + " for " + visit_date(old) + " has been canceled."
    if was_active:
        text += " Septic monitoring is resuming" + where + "."
    if not day:
        text += " " + VISIT_UNCHANGED
    if not confirmed:
        text += " " + partner + " has not confirmed the change."
    return text


# Announce only confirmed scope and include the hours on either side of the visit.
def visit_announcement(day, active, confirmed, station):
    text = "A plumber visit is scheduled for " + ("today." if active else visit_date(day) + ".")
    if not confirmed:
        return (
            text + " The monitoring pause from 5 AM to 8 PM is confirmed only at " + station + "."
        )
    return text + (
        " Septic monitoring is temporarily suspended and will resume at 8 PM."
        if active
        else " Septic monitoring will be suspended from 5 AM to 8 PM."
    )


VISIT_SUBSCRIBER = "This command is available to subscribers."


# Give the requester a qualified receipt or follow up after a delayed match.
def visit_confirmation(message, confirmed, initial, name):
    if confirmed:
        return (
            message + "\nConfirmed by both monitors."
            if initial
            else "Both monitors have confirmed the updated plumber schedule."
        )
    return message + "\nAwaiting confirmation from " + name + ". The monitors will keep trying."
