"""Use confirmed local readings and share one bounded partner check across STATUS requests."""

from __future__ import annotations

# Public imports retain their existing callers; formatting lives in sms_text.
from core.sms_text import (
    UNKNOWN as UNKNOWN,
    UNAVAILABLE as UNAVAILABLE,
    PARTIAL as PARTIAL,
    STORAGE_PROBLEM as STORAGE_PROBLEM,
    RESTORED as RESTORED,
    RECOVERED as RECOVERED,
    HIGH_FELL as HIGH_FELL,
    HIGH_RECOVERING as HIGH_RECOVERING,
    advice_text as advice_text,
    high_water_reminder as high_water_reminder,
    homeowner_message as homeowner_message,
    notification_text as notification_text,
    unresolved_septic,
)

from core.sms_text import NONRESTRICTING_ALARMS, IDLE_PUMP_ALARMS
from core import request_progress
from core.household_notifications import WATER as WATER_ALARMS
from core.panel_inputs import lag_input
from core.pumping_watch import EXTRA_PUMPING, below_lag, normal_water_level
from core.sms_queues import DeferSubmission

FRESH_SECONDS = 300
REQUEST_SECONDS = 30
SUPPLY_ALARMS = frozenset(("control_power_failure", "automatic_supply_failure"))
SERVICE_PUMPS = frozenset(
    ("pump_response_mismatch", "pumping_recovery", "pump1_long_run", "pump2_long_run")
)
# These recoveries name a local change and retain any household restriction.
ADVISED_CLEARS = SUPPLY_ALARMS | {
    "panel_alarm",
    "float_sequence",
    "redundant_off_low_level",
    "frequent_lag_float",
    "pump_cycling",
}


# Decide the restriction from observations, never from a rendered sentence.
def high_water_advice(state, verified=True):
    state = state or {}
    condition = state.get("high_water_condition") or {}
    inputs = state.get("inputs") or {}
    if (
        verified
        and condition.get("relief") is True
        and condition.get("active") is False
        and below_lag(
            inputs, "stop_supply" in inputs or state.get("panel_profile") == "sand_filter"
        )
    ):
        return "essential"
    return "stop"


# Return participating observations and their elapsed source-reading ages.
def observations(state):
    local_age = state.get("input_age_seconds")
    values = [(state, local_age)]
    link = state.get("station_link") or {}
    if link.get("configured", link.get("enabled")):
        remote = link.get("remote") if link.get("active", link.get("enabled")) else None
        other = (remote or {}).get("status")
        age = (other or {}).get("input_age_seconds")
        if age is not None:
            generated = (other or {}).get("generated_at")
            now = state.get("generated_at")
            if generated is None or now is None or generated > now + 5:
                age = None
            else:
                elapsed = max(0, state.get("operational_monotonic", 0) - remote["received_mono"])
                age += max(elapsed, max(0, now - generated))
        values.append((other, age))
    return values


# One freshness interpretation for policy and both stations' STATUS presentation.
def readings_available(state, age):
    return bool(
        state
        and not state.get("storage_recovery")
        and state.get("quality") == "good"
        and age is not None
        and 0 <= age <= FRESH_SECONDS
        and state.get("monitor_mode") not in ("PLUMBER", "UNKNOWN")
    )


# Never substitute an old, absent or inspection observation for current monitoring.
def monitoring_available(state):
    return all(readings_available(value, age) for value, age in observations(state))


# Local freshness comes from the snapshot. Only the partner needs a reply to this request.
def status_observations(state: dict, peer_replied: bool | None = None) -> list:
    values = observations(state)
    link = state.get("station_link") or {}
    return [
        (
            value,
            age,
            readings_available(value, age)
            and (
                i == 0
                or (peer_replied is not False and not link.get("failed") and not link.get("error"))
            ),
        )
        for i, (value, age) in enumerate(values)
    ]


# Both controllers map equivalent signals to one water condition, not their own wording.
# Ordinary operating range does not qualify an alarm's stricter recovery completion.
def status_water_condition(state):
    x = state.get("inputs") or {}
    sand = "stop_supply" in x or state.get("panel_profile") == "sand_filter"
    if x.get("high_water") is True:
        return "high_water"
    if x.get("high_water") is not False:
        return "unavailable"
    recovering = bool({"high_water", "lag_float", "lag_check"} & set(state.get("alarms", {})))
    if recovering and normal_water_level(x, sand):
        return "recovering"
    lag = x.get(lag_input(sand))
    if lag is True:
        return "elevated"
    if not (
        x.get("control_power_ok") is True
        and x.get("auto_supply") is True
        and lag is False
        and (not sand or x.get("redundant_off_float") is True)
    ):
        return "unavailable"
    return "recovery_pending" if recovering else "normal"


# A residual pump-service concern is not an active water-level emergency.
def service_only(state):
    names = set(state.get("alarms", {})) - NONRESTRICTING_ALARMS

    return bool(
        names
        and names <= SERVICE_PUMPS
        and state.get("quality") == "good"
        and normal_water_level(
            state.get("inputs") or {},
            state.get("panel_profile") == "sand_filter"
            or "stop_supply" in (state.get("inputs") or {}),
        )
    )


def pump_update_allowed(state: dict, *, relayed: bool = False) -> bool:
    """Keep a progress text from replacing stronger advice or reimposing a restriction."""
    values = observations(state)
    if relayed and len(values) != 2:
        return False
    source, age = values[int(relayed)]
    if not readings_available(source, age) or service_only(source):
        return False
    if not source.get("alarms", {}).get("pump_response_mismatch", {}).get("notified"):
        return False
    for value, _ in values:
        if not value:
            continue
        alarms = set(value.get("alarms", {})) - NONRESTRICTING_ALARMS
        if value is source:
            alarms.discard("pump_response_mismatch")
        if alarms or value.get("pending_problems") or status_water_condition(value) != "normal":
            return False
    return homeowner_advice(state) == "septic"


# Permit gradual use only when both fresh, powered stations have no competing problem.
def gradual_use_allowed(state, confirmed=True):
    water = {"high_water", "lag_float", "lag_check"}
    values = observations(state)
    if not confirmed or not monitoring_available(state):
        return False
    if not any(water & set(value.get("alarms", {})) for value, _ in values):
        return False
    for value, _ in values:
        alarms = set(value.get("alarms", {})) - NONRESTRICTING_ALARMS
        if alarms - water or value.get("pending_problems"):
            return False
        if sum(mode == "off" for mode in value.get("pump_modes", {}).values()) == 2:
            return False
        x = value.get("inputs") or {}
        if not below_lag(x, "stop_supply" in x):
            return False
        if "high_water" in alarms and high_water_advice(value) != "essential":
            return False
    return True


def _lag_advice(state: dict, peer_replied: bool | None) -> str:
    """Only describe a present rise when the station with the warning still shows Lag."""
    reason = "lag_pending"
    for station, _, available in status_observations(state, peer_replied):
        if not available or status_water_condition(station) != "elevated":
            continue
        alarms = station.get("alarms", {})
        if "lag_check" in alarms:
            return "lag_check"
        if "lag_float" in alarms:
            reason = "lag"
    return reason


# Choose a stable advice reason; formatting cannot change the decision.
def homeowner_advice(state, confirmed=True, *, peer_replied: bool | None = None):
    values = observations(state)
    names = {
        name
        for value, _ in values
        if value
        for name in value.get("alarms", {})
        if name not in NONRESTRICTING_ALARMS
    }
    if gradual_use_allowed(state, confirmed):
        return "gradual"
    if "high_water" in names:
        high = [
            (value, age)
            for value, age in values
            if value and "high_water" in value.get("alarms", {})
        ]
        if not confirmed or not all(
            high_water_advice(value, readings_available(value, age)) == "essential"
            for value, age in high
        ):
            return "stop"
        if "control_power_failure" in names:
            return "power"
        if "automatic_supply_failure" in names:
            return "supply"
        if names - {"high_water", "lag_float", "lag_check"}:
            return "septic"
        return "essential"
    if "control_power_failure" in names:
        return "power"
    if "automatic_supply_failure" in names:
        return "supply"
    if names.intersection(EXTRA_PUMPING):
        return _lag_advice(state, peer_replied)
    if (
        any(service_only(value) for value, _ in values if value)
        and all(not value.get("alarms") or service_only(value) for value, _ in values if value)
        and monitoring_available(state)
    ):
        return "service"
    if names - {"input_communication_failure", "unknown_warning"}:
        return "septic"
    if any(value and value.get("well_signal") == "active" for value, _ in values):
        return "well_active" if confirmed and monitoring_available(state) else "well_unknown"
    if any(value and value.get("well_signal") == "unknown" for value, _ in values):
        return "well_unknown"
    if state.get("subscriber_recovery_pending"):
        return "unknown"
    if any(value and value.get("storage_recovery") for value, _ in values):
        return "monitor"
    if not confirmed or not monitoring_available(state):
        return "unknown"
    if names:
        return "monitor"
    if any(value.get("pending_problems") for value, _ in values):
        return "pending"
    return "normal"


# Requested STATUS and its retries use the same per-source availability decision.
def status_advice(state: dict, peer_replied: bool | None = None) -> str:
    return homeowner_advice(
        state,
        confirmed=all(good for _, _, good in status_observations(state, peer_replied)),
        peer_replied=peer_replied,
    )


def household_action(reason: str) -> str:
    """Classify a household instruction before choosing words or approving delivery."""
    if reason in ("stop", "normal"):
        return reason
    if reason in ("unknown", "monitor", "well_unknown", "pending"):
        return "monitor"
    if reason in ("service", "well_active", "well_check"):
        return "service"
    return "limit"


def warning_action(state: dict, names: list[str]) -> str:
    """Use the same action for the source heading and the partner handoff."""
    if len(names) == 1 and names[0] == "input_communication_failure":
        return "monitor"
    action = household_action(status_advice(state))
    if action == "monitor" and len(names) == 1 and names[0] in IDLE_PUMP_ALARMS:
        # An old or missing partner report cannot change a local count into a monitor fault.
        return "service"
    return "service" if action == "normal" else action


def pump_release_advice(state: dict) -> str:
    """Bind normal use and the named available pump to current, compatible station readings."""
    if status_advice(state) != "normal":
        return ""
    for station, _, available in status_observations(state):
        if not available or status_water_condition(station) != "normal":
            return ""
        # The wire format omits AUTO entries.
        modes = station.get("pump_modes", {})
        if not set(modes.values()) <= {"off", "auto"} or list(modes.values()).count("off") == 2:
            return ""
    modes = state.get("pump_modes", {})
    if "off" in modes.values():
        x = state["inputs"]
        if not normal_water_level(x, "stop_supply" in x):
            return ""
        return "resume2" if modes.get("pump1") == "off" else "resume1"
    return "resume_both"


def power_restoration_advice(state: dict) -> str:
    """Permit reassurance only when every participating station looks healthy."""
    advice = status_advice(state)
    if advice == "stop":
        return "power_stop"
    rows = status_observations(state)
    if not all(available for _, _, available in rows):
        return "power_unknown"
    if (state.get("inputs") or {}).get("auto_supply") is False:
        return "power_supply"
    if advice in ("gradual", "essential", "lag_pending") and any(
        status_water_condition(station) == "recovering" for station, _, _ in rows
    ):
        return "power_check"
    if advice in ("lag", "lag_check", "lag_pending") and not any(
        station.get("texts_off") for station, _, _ in rows
    ):
        return "power_tank"
    if advice != "normal":
        return "power_limit" if household_action(advice) == "limit" else "power_hold"
    return "power_normal" if all(_power_ready(station) for station, _, _ in rows) else "power_hold"


def _power_ready(station: dict) -> bool:
    """A restored power input alone says nothing about service at this station."""
    return (
        status_water_condition(station) == "normal"
        and not station.get("alarms")
        and not station.get("pending_problems")
        and all(mode == "auto" for mode in station.get("pump_modes", {}).values())
    )


def _superseding_alarms(info: dict, water_clear: bool, pumping_clear: bool):
    """A later incident supersedes the original recovery even if the new incident has ended."""
    from core.sms_text import ALARM_TEXT, PUMPING_PROBLEM_ALARMS

    if info.get("pump_release") or "control_power_failure" in info["names"]:
        return ALARM_TEXT.keys() - NONRESTRICTING_ALARMS
    if info["phase"] == "restored":
        return ("input_communication_failure",)
    if pumping_clear:
        return PUMPING_PROBLEM_ALARMS
    return WATER_ALARMS if water_clear else info["names"]


def clearance_advice(state: dict) -> str:
    """Assess the household once, independent of which local warning just ended."""
    advice = status_advice(state)
    if advice == "normal":
        return "normal" if pump_release_advice(state) and not state.get("alarms") else "unconfirmed"
    if advice not in ("septic", "lag_pending") or state.get("pending_problems"):
        return advice
    rows = status_observations(state)
    if len(rows) != 2 or not all(available for _, _, available in rows):
        return advice
    peer = rows[1][0]
    if advice == "septic" and not (state.get("alarms", {}).keys() - NONRESTRICTING_ALARMS):
        return _partner_recovery(peer, True) or advice
    if (
        advice == "lag_pending"
        and not state.get("alarms")
        and status_water_condition(state) == "normal"
        and status_water_condition(peer) == "recovery_pending"
        and "pumping_recovery" in peer["alarms"]
        and peer["inputs"].get("lead_request") is True
    ):
        return "slow_drawdown"
    return advice


def _status_claim(state: dict, info: dict) -> str:
    """Use the same decision at queue admission, peer refresh and each carrier attempt."""
    if info.get("pump_release"):
        return pump_release_advice(state) or "withheld"
    if "control_power_failure" in info["names"]:
        return power_restoration_advice(state)
    return clearance_advice(state)


def _relay_advice(state: dict, kind: str, expected: str) -> str:
    """Recheck the original permission using the receiving station's latest observations."""
    if kind == "water":
        inputs = state.get("inputs") or {}
        if not normal_water_level(inputs, "stop_supply" in inputs):
            return "withheld"
        return recovery_advice(state)
    if expected == "relief":
        return "relief" if HomeownerStatus.falling_allowed(state) else "withheld"
    if expected.startswith("power_"):
        return power_restoration_advice(state)
    if expected in ("resume1", "resume2", "resume_both"):
        return pump_release_advice(state)
    return clearance_advice(state)


def _refresh_water_warning(state: dict, names: list[str], phase: str) -> bool:
    """Check for a missed partner STOP before giving weaker advice. Never hold urgent STOP."""
    if "high_water" in names:
        return phase == "remind" and gradual_use_allowed({**state, "station_link": {}})
    return (
        phase in ("raise", "remind")
        and bool(WATER_ALARMS.intersection(names))
        and status_advice(state) != "stop"
    )


def _water_recovery_state(state: dict, names: list | tuple | set) -> dict:
    """Keep ended trips for STATUS and their own High Water recovery, never a later Lag."""
    if "high_water" not in names and state.get("well_signal") == "ended":
        return dict(state, well_signal=None)
    return state


def _partner_recovery(peer: dict | None, available: bool) -> str:
    """Separate a missing report, an automatic level check and a needed visit."""
    if not available or not peer:
        return "peer"
    reason = homeowner_advice(peer)
    if reason == "normal":
        return ""
    alarms = set(peer.get("alarms", {})) - NONRESTRICTING_ALARMS
    if reason in ("monitor", "unknown"):
        return "peer_monitor"
    if reason == "power":
        return "peer_power"
    if reason in ("well_active", "well_unknown"):
        return "peer_well"
    if alarms & WATER_ALARMS and alarms <= WATER_ALARMS and not peer.get("texts_off"):
        return "peer_tank"
    if reason == "service" or alarms & SERVICE_PUMPS:
        return "peer_pump"
    if reason == "pending" or peer.get("texts_off"):
        return "peer_status"
    return "peer_service"


# Decide remaining restrictions after level qualification, before choosing recovery wording.
def recovery_advice(state: dict) -> str:
    # A local recovery cannot relax the household instruction at either station.
    if status_advice(state) == "stop":
        return "stop"
    if "panel_alarm" in state["alarms"]:
        return "panel"
    local = status_advice({**state, "station_link": {}})
    if local in ("well_active", "well_unknown"):
        return local
    if local not in ("normal", "service") or status_water_condition(state) in (
        "high_water",
        "elevated",
    ):
        return "septic"
    for peer, _, available in status_observations(state)[1:]:
        remaining = _partner_recovery(peer, available)
        if remaining:
            return remaining
    if state.get("well_signal") == "ended":
        x = state.get("inputs") or {}
        if (
            local != "normal"
            or state.get("panel_profile") != "lakeside"
            or not normal_water_level(x)
            or x.get("panel_alarm") is not False
            or x.get("shunt_trip_voltage") is not False
            or state.get("pending_problems")
            or state.get("alarms")
        ):
            return "well_check"
        return "well_ended"
    return local


# Select restoration wording from availability independently of septic advice.
def monitoring_restoration(state):
    return RESTORED if all(available for _, _, available in status_observations(state)) else PARTIAL


class HomeownerStatus:
    """Coalesce requests per phone, reuse one peer exchange and never block detection."""

    # Keep only bounded pending request records and a shared transfer identifier.
    def __init__(self, engine):
        self.e = engine
        self.pending = {}
        self.transfer = None
        self.monitor_restored = False
        self.web_key = object()
        self.web_result = None

    # Apply recovery policy, then let the status renderer choose its wording.
    def high_water_recovery(self, snapshot):
        from core.sms_text import recovery_message

        return recovery_message(snapshot, recovery_advice(snapshot))

    # Describe the source decision without making the relay interpret English text.
    def relay_claim(self, info):
        from core.sms_text import PUMPING_PROBLEM_ALARMS

        if info and info["phase"] == "settings_restored":
            return ["settings", True, self.e.storage_episode]
        if info and info["phase"] in ("raise", "remind", "high_fell"):
            if "high_water" in info["names"]:
                return self._water_claim()
            # A service-only pump message depends on evidence from both stations.
            state = self.e.snapshot()
            action = warning_action(state, info["names"])
            if action == "service" and SERVICE_PUMPS.intersection(info["names"]):
                peer = (state.get("station_link", {}).get("remote") or {}).get("status") or {}
                return ["status", "service", peer.get("episode") or 0]
            return "limit" if action == "limit" else 0
        if not info or info["phase"] not in ("clear", "high_clear", "restored"):
            return 0
        state = self.e.snapshot()
        names = set(info["names"])
        peer = (state.get("station_link", {}).get("remote") or {}).get("status") or {}
        if info["phase"] == "restored" or names == {"input_communication_failure"}:
            return [
                "monitor",
                monitoring_restoration(state) == RESTORED,
                peer.get("input_episode") or 0,
            ]
        if info["phase"] == "high_clear" or WATER_ALARMS.intersection(names):
            kind, advice = "water", recovery_advice(_water_recovery_state(state, names))
        elif PUMPING_PROBLEM_ALARMS.intersection(names) or names & ADVISED_CLEARS:
            kind, advice = "status", _status_claim(state, info)
        else:
            kind, advice = "ended", None
        return [kind, advice, peer.get("episode") or 0]

    def _water_claim(self):
        """Lift must recheck permission from Sand Filter. Urgent STOP never waits for a peer."""
        state = self.e.snapshot()
        if not self.falling_allowed(state):
            return 0
        peer = (state.get("station_link", {}).get("remote") or {}).get("status") or {}
        return ["status", "relief", peer.get("episode") or 0]

    def _progress_guard(self, payload: dict):
        """Only the original Sand Filter report establishes which pumps responded."""
        if payload.get("notice_key") == "pump_update":
            return lambda: (
                self.e.station_link.remote_order == payload["order"]
                and pump_update_allowed(self.e.snapshot(), relayed=True)
            )
        return None

    # Re-evaluate from Sand Filter's perspective using Lift's own current evidence.
    def relay_guard(self, payload):
        claim = payload.get("claim")
        if type(claim) is int and claim == 0:
            return self._progress_guard(payload)
        if payload.get("audience") != "subscribers" or not isinstance(payload.get("status"), dict):
            raise ValueError("Invalid relay claim")
        if claim == "limit":
            # A warning is still useful with old readings. Only an outstanding STOP overrides it.
            return lambda: status_advice(self.e.snapshot()) != "stop"
        return self._recovery_guard(payload)

    def _check_clearance(self, advice: str | None) -> None:
        """Leave an otherwise eligible permission queued if a poll changed during delivery."""
        if advice in (None, "stop", "power_stop", "service"):
            return
        if self.e.clearance_pending(full=advice not in ("relief", "essential", "gradual")):
            raise DeferSubmission

    def _recovery_guard(self, payload: dict):
        """Require source evidence and the original permission before forwarding relief."""
        claim = payload.get("claim")
        if (
            not isinstance(claim, list)
            or len(claim) != 3
            or type(claim[2]) is not int
            or not 0 <= claim[2] < 2**63
        ):
            raise ValueError("Invalid relay claim")
        kind, expected, peer_episode = claim
        if not (
            (kind == "settings" and expected is True)
            or (kind == "monitor" and type(expected) is bool)
            or (kind == "ended" and expected is None)
            or (
                kind in ("status", "water")
                and isinstance(expected, str)
                and 0 < len(expected) <= 32
            )
        ):
            raise ValueError("Invalid recovery advice")
        field = "input_episode" if kind == "monitor" else "episode"
        original = payload["status"].get(field) or 0
        order = payload["order"]
        link = self.e.station_link

        # Called for every recipient under the engine lock, immediately before sending.
        def current():
            if (
                not link.active
                or not link.remote_order
                or order[0] is None
                or link.remote_order[0] != order[0]
                or link.remote_order[1] < order[1]
            ):
                return False
            state = self.e.snapshot()
            (_, _), (source, age) = observations(state)
            if not readings_available(source, age) or (source.get(field) or 0) != original:
                return False
            if kind == "settings":
                return (
                    source.get("storage_episode") or 0
                ) == peer_episode and monitoring_available(state)
            if kind == "monitor":
                return (
                    self.e.alarm_generation.get("input_communication_failure", 0) == peer_episode
                    and (monitoring_restoration(state) == RESTORED) == expected
                )
            if kind == "ended":
                return True
            if sum(self.e.alarm_generation.values()) != peer_episode:
                return False
            # Put the already aged source reading first. The local reading is current at this instant.
            reverse = dict(
                source,
                input_age_seconds=age,
                generated_at=state["generated_at"],
                station_link={
                    "enabled": True,
                    "failed": link.failed,
                    "error": link.last_error,
                    "remote": {"status": state, "received_mono": 0},
                },
            )
            self._check_clearance(expected)
            actual = _relay_advice(reverse, kind, expected)
            return actual == expected

        return current

    # Bind the original recovery claim to its source incident and participation.
    def recovery_delivery(self, info, render):
        from core.sms_text import PUMPING_PROBLEM_ALARMS

        names, phase = tuple(info["names"]), info["phase"]
        if phase not in ("clear", "high_clear", "restored"):
            return self._warning_delivery(names, phase, render)
        water_clear = phase == "high_clear" or bool(WATER_ALARMS.intersection(names))
        input_clear = names == ("input_communication_failure",)
        pumping_clear = bool(PUMPING_PROBLEM_ALARMS.intersection(names))
        advised_clear = pumping_clear or bool(ADVISED_CLEARS.intersection(names))
        # Any remaining member of the pump group prevents a combined recovery.
        blockers = set(names).union(PUMPING_PROBLEM_ALARMS if pumping_clear else ())
        tracked = _superseding_alarms(info, water_clear, pumping_clear)
        engine = self.e
        link = engine.station_link
        generation = link.relationship_generation
        episodes = {name: engine.alarm_generation.get(name, 0) for name in tracked}
        clearance_start = engine.water_levels.get("normal")

        def advice_for(state):
            if water_clear:
                return recovery_advice(_water_recovery_state(state, names))
            if advised_clear:
                return _status_claim(state, info)
            if input_clear or phase == "restored":
                return monitoring_restoration(state)

        advises_use = water_clear or advised_clear
        state = engine.snapshot()
        expected = RESTORED if phase == "restored" else advice_for(state)
        waiting_for_peer = advises_use and link.active and not monitoring_available(state)
        local_advice = advice_for({**state, "station_link": {}}) if waiting_for_peer else None
        peer_episode = self._release_peer_episode(state, info)

        # The source state lock owns episode, observation and relationship checks.
        def current_state():
            # A confirmed new demand ends the interval that justified this queued text.
            interrupted = water_clear and engine.water_levels.get("normal") != clearance_start
            if (
                interrupted
                or link.relationship_generation != generation
                or any(
                    engine.alarm_generation.get(name, 0) != episode
                    for name, episode in episodes.items()
                )
            ):
                return None
            state = engine.snapshot()
            if not waiting_for_peer and self._release_peer_episode(state, info) != peer_episode:
                return None
            if not readings_available(state, state["input_age_seconds"]) or blockers.intersection(
                state["alarms"]
            ):
                return None
            return state

        # Finish the existing bounded peer refresh before the first actionable body.
        def prepare():
            nonlocal expected, waiting_for_peer, peer_episode
            with engine.lock:
                state = current_state()
                if state is None:
                    return None
                actual = advice_for(state)
                if not waiting_for_peer:
                    return render() if actual == expected else None
                if advice_for({**state, "station_link": {}}) != local_advice:
                    return None
                text = render()
                if isinstance(text, str):
                    expected = actual
                    peer_episode = self._release_peer_episode(state, info)
                    waiting_for_peer = False
                return text

        # Recheck just the claim and elapsed freshness while committing the send.
        def commit():
            state = current_state()
            if advises_use:
                self._check_clearance(expected)
            return not waiting_for_peer and state is not None and advice_for(state) == expected

        return prepare, commit

    @staticmethod
    def _release_peer_episode(state: dict, info: dict):
        """Keep a permission tied to the other station's first verified report."""
        if info.get("pump_release"):
            remote = state.get("station_link", {}).get("remote") or {}
            return (remote.get("status") or {}).get("episode")
        return None

    def _warning_delivery(self, names: tuple, phase: str, render):
        """Keep the original warning eligible through preparation and commitment."""
        if phase == "raise" and len(names) == 1 and names[0] in IDLE_PUMP_ALARMS:
            family = names[0]
            episode = self.e.alarm_generation.get(family)

            # A switch declaration or High Water can intervene after rendering.
            def still_idle():
                alarms = self.e.s["alarms"]
                return (
                    family in alarms
                    and self.e.alarm_generation.get(family) == episode
                    and "high_water" not in alarms
                    and all(mode == "auto" for mode in self.e.c["panel"]["pump_modes"].values())
                )

            return render, still_idle
        guard = self._review_guard(names, phase)
        if phase in ("raise", "remind") and (
            "high_water" in names or SERVICE_PUMPS.intersection(names)
        ):
            return self._water_warning(render, guard)
        return render, guard

    def _water_warning(self, render, guard):
        """Bind a prepared instruction to the same water decision up to commitment."""
        advice = None

        def prepare():
            """Recompute for each recipient before transport."""
            nonlocal advice
            with self.e.lock:
                text = render()
                advice = status_advice(self.e.snapshot())
                return text

        def current():
            """Reject a change in permission between rendering and sending."""
            return guard() and status_advice(self.e.snapshot()) == advice

        return prepare, current

    def _review_guard(self, names: tuple, phase: str):
        """A review can supersede a prepared warning or reminder before its actual submission."""
        from core.alert_episodes import pump_warning

        if phase not in ("raise", "remind", "high_fell"):
            return None
        tracked = {n: self.e.alarm_generation.get(n) for n in names}

        def current():
            """Catch a new emergency or an ended episode even after text preparation."""
            alarms = self.e.s["alarms"]
            if phase == "high_fell":
                self._check_clearance("relief")
                return self.falling_allowed(self.e.snapshot())
            return any(
                n in alarms
                and self.e.alarm_generation.get(n) == generation
                and not (pump_warning(n) and "high_water" in alarms)
                and not self.e.permission_covers_panel(n)
                for n, generation in tracked.items()
            )

        return current

    @staticmethod
    def falling_allowed(state: dict) -> bool:
        """No route may ease a local STOP while either station still requires it."""
        return "high_water" in state["alarms"] and status_advice(state) != "stop"

    # Replace only related pending notices; independent monitor faults retain their own slot.
    def notice_key(self, info):
        names = info["names"]
        # A maintenance advisory must never supersede a queued water restriction.
        if len(names) == 1 and names[0] in IDLE_PUMP_ALARMS:
            return (self.e.c.get("station_number"), names[0])
        family = (
            "settings"
            if info.get("phase") in ("settings_fault", "settings_restored")
            else "water"
            if WATER_ALARMS.intersection(names)
            else "monitor"
            if not names or names == ["input_communication_failure"]
            else tuple(sorted(names))
        )
        return (self.e.c.get("station_number"), family)

    # Render the claim from current observations; False defers for a bounded peer refresh.
    def _notice_text(self, info):
        from core.sms_text import alarm_message, reminder_digest, PUMPING_PROBLEM_ALARMS
        from core.alert_episodes import pump_warning

        with self.e.lock:
            state = self.e.snapshot()
            names, phase = info["names"], info["phase"]
            alarms = state.get("alarms", {})
            available = monitoring_available({**state, "station_link": {}})
            # The normal partner exchange can be hours older than a new Lag warning.
            if (
                available
                and self.e.station_link.active
                and not monitoring_available(state)
                and _refresh_water_warning(state, names, phase)
            ):
                if self.e.station_link.refresh_notice_peer() is False:
                    return False
                state = self.e.snapshot()
            if phase == "high_fell":
                return HIGH_FELL if available and self.falling_allowed(state) else None
            if phase == "settings_fault":
                return STORAGE_PROBLEM if state.get("storage_recovery") else None
            if phase == "settings_restored":
                from core.sms_text import STORAGE_RESTORED

                if state.get("storage_recovery"):
                    return None
                return STORAGE_RESTORED if monitoring_available(state) else PARTIAL
            if phase == "monitor":
                return UNAVAILABLE if not monitoring_available(state) else None
            if phase == "restored":
                return (
                    RESTORED
                    if monitoring_restoration(state) == RESTORED and not self.monitor_restored
                    else None
                )
            if phase in ("clear", "high_clear"):
                if not available or any(name in alarms for name in names):
                    return None
                water_clear = phase == "high_clear" or any(
                    name in ("lag_float", "lag_check") for name in names
                )
                if (
                    self.e.station_link.active
                    and not monitoring_available(state)
                    and (
                        water_clear
                        or any(pump_warning(name) or name in ADVISED_CLEARS for name in names)
                    )
                ):
                    if self.e.station_link.refresh_notice_peer() is False:
                        return False
                    state = self.e.snapshot()
                if (
                    names[0] in PUMPING_PROBLEM_ALARMS
                    and PUMPING_PROBLEM_ALARMS & state.get("alarms", {}).keys()
                ):
                    return None
                return self.clear_message(info, state)
            active = [
                name
                for name in names
                if name in alarms
                and not self.e.permission_covers_panel(name)
                and not (pump_warning(name) and "high_water" in alarms)
            ]
            if not active:
                if available or any(self.e.permission_covers_panel(name) for name in names):
                    return None
                return (
                    UNAVAILABLE
                    if names == ["input_communication_failure"]
                    else unresolved_septic(state)
                )
            if phase == "remind":
                return reminder_digest(state, active, available)
            condition = state.get("high_water_condition")
            if "high_water" in active and condition and not condition.get("active"):
                return high_water_reminder(state, available)
            return "\n".join(
                alarm_message(name, "raise", verified=available, state=state) for name in active
            )

    def clear_message(self, info: dict, state: dict) -> str | None:
        """Withhold a release when the verified readings cannot support normal water use."""
        from core.sms_text import alarm_message, pump_release

        if WATER_ALARMS.intersection(info["names"]):
            return self.high_water_recovery(_water_recovery_state(state, info["names"]))
        if info["names"] == ["input_communication_failure"]:
            return monitoring_restoration(state)
        if info.get("pump_release"):
            advice = pump_release_advice(state)
            return pump_release(advice, info["administrative"]) if advice else None
        return alarm_message(info["names"][0], "clear", state=state)

    # One presentation boundary for initial warnings, reminders and all delivery routes.
    def notice_text(self, info):
        from core.sms_text import warning_context

        # Keep the heading and the prepared advice on the same observation.
        with self.e.lock:
            if info["phase"] == "high_fell" and self.e.clearance_pending(full=False):
                return False
            text = self._notice_text(info)
            if not isinstance(text, str):
                return text
            state = self.e.snapshot()
        return warning_context(text, state, info["names"], info["phase"], info.get("prepared_at"))

    # Queue a reply immediately unless a partner check is still outstanding.
    def request(self, recipient=None, weekly=False, brief=False, prefix=None):
        with self.e.lock:
            key = None if weekly else recipient
            if key not in self.pending and sum(k is not self.web_key for k in self.pending) >= 101:
                self.e.sms(
                    self.e.clock.time(),
                    UNKNOWN,
                    recipient=recipient,
                    routine_status=weekly,
                    commit_guard=lambda: homeowner_advice(self.e.snapshot()) == "unknown",
                )
                return
            self._begin(key, weekly, brief)
            if prefix:
                self.pending[key]["prefix"] = prefix
            self.poll()

    # Web readers share one RAM slot and the existing exchange, never an SMS recipient.
    def request_web(self):
        with self.e.lock:
            self._begin(self.web_key, False, False)
            self.poll()
            return self.web_status()

    # Repeated requests share the same partner check and original deadline.
    def _begin(self, key, weekly, brief):
        if key in self.pending:
            if not weekly and not brief:
                self.pending[key]["brief"] = False
            return
        link = self.e.station_link
        self.pending[key] = {
            "at": self.e.clock.monotonic(),
            "remote": link.remote,
            "weekly": weekly,
            "brief": weekly or brief,
        }
        request_progress.begin(self.pending[key], self.e.clock)
        if link.active and self.transfer not in link.pending:
            identifier = link.start("status", link.exchange())
            if identifier:
                self.transfer = identifier
                link.pending[self.transfer]["homeowner"] = True
                link.pending[self.transfer]["deadline"] = self.e.clock.monotonic() + REQUEST_SECONDS

    def _peer_ready(self, request: dict) -> bool:
        """A standalone monitor needs no reply. A cached partner report cannot finish a check."""
        link = self.e.station_link
        return not link.enabled or (
            link.active and link.remote is not None and link.remote is not request["remote"]
        )

    # Background reads rerender current facts, but never initiate another partner exchange.
    def web_status(self):
        from core.sms_text import status_report, status_summary

        with self.e.lock:
            pending = self.web_key in self.pending
            request = self.pending.get(self.web_key) or self.web_result
            state = self.e.snapshot()
            if request is None or pending:
                advice = homeowner_advice(state, confirmed=False, peer_replied=False)
                attention = advice not in ("normal", "unknown")
                summary = status_summary(state, advice, False) if attention else ""
                return {
                    "text": summary or "Checking current conditions. Allow up to 30 seconds.",
                    "checking": pending,
                    "summary": summary,
                    "attention": attention,
                    "requested": request is not None,
                }
            peer = self._peer_ready(request)
            advice = status_advice(state, peer)
            summary = status_summary(state, advice, peer)
            # Keep the web response fields without tracking a second local observation.
            local = readings_available(state, state.get("input_age_seconds"))
            return {
                "text": status_report(state, advice=advice, peer_replied=peer),
                "advice": advice,
                "refreshed": (local, peer),
                "ready": local and peer,
                "checking": False,
                "requested": True,
                "summary": summary,
                "attention": bool(summary) and advice != "normal",
            }

    # Recheck current advice, late partner replies and welcome eligibility under the engine lock.
    def reply_state(
        self, advice: str, peer: bool, started: float, welcome: str | None
    ) -> tuple[dict, bool] | None:
        with self.e.lock:
            if welcome is not None and welcome not in self.e.subscriptions.cached_records():
                return None
            link = self.e.station_link
            peer = peer or bool(
                link.active and link.remote and link.remote["received_mono"] > started
            )
            state = self.e.snapshot()
            return (state, peer) if status_advice(state, peer) == advice else None

    # Render only during preparation, without another request or a retained report.
    def prepare_reply(
        self,
        advice: str,
        peer: bool,
        started: float,
        welcome: str | None,
        brief: bool,
        prefix: str | None = None,
    ) -> str | None:
        from core.sms_text import status_report

        checked = self.reply_state(advice, peer, started, welcome)
        if checked is None:
            return None
        state, peer = checked
        text = status_report(state, advice=advice, weekly=brief, peer_replied=peer)
        return prefix + "\n" + text if prefix else text

    # Only the partner can hold a reply. Known High Water always bypasses the wait.
    def poll(self):
        from core.sms_text import status_report

        with self.e.lock:
            if not self.pending:
                return
            now = self.e.clock.monotonic()
            state = self.e.snapshot()
            urgent = any(
                value and "high_water" in value.get("alarms", {})
                for value, _ in observations(state)
            )
            for key, request in list(self.pending.items()):
                if (
                    request["brief"]
                    and not request["weekly"]
                    and key not in self.e.subscriptions.cached_records()
                ):
                    del self.pending[key]
                    continue
                peer = self._peer_ready(request)
                if not peer and not urgent and now - request["at"] < REQUEST_SECONDS:
                    if key is not self.web_key and not request["brief"]:
                        request_progress.poll(
                            self.e,
                            request,
                            key,
                            lambda key=key, request=request: self.pending.get(key) is request,
                        )
                    continue
                if key is self.web_key:
                    self.web_result = request
                    del self.pending[key]
                    continue
                brief = request["brief"]
                advice = status_advice(state, peer)
                text = status_report(state, advice=advice, weekly=brief, peer_replied=peer)
                prefix = request.get("prefix")
                welcome = key if brief and not request["weekly"] else None
                claim = (advice, peer, request["at"], welcome)
                self.e.sms(
                    self.e.clock.time(),
                    prefix + "\n" + text if prefix else text,
                    recipient=key,
                    routine_status=request["weekly"],
                    critical=urgent,
                    heading="Weekly Update" if request["weekly"] else self.e.report_heading(),
                    prepare=lambda claim=claim, brief=brief, prefix=prefix: self.prepare_reply(
                        *claim, brief, prefix
                    ),
                    commit_guard=lambda claim=claim: self.reply_state(*claim) is not None,
                )
                del self.pending[key]
            if not self.pending and self.transfer:
                self.e.station_link.pending.pop(self.transfer, None)
                self.e.messages.cancel("partner", transfer=self.transfer)
                self.transfer = None
