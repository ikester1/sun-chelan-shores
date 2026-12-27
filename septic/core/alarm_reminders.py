"""Notification cadence, separate from alarm detection and SMS delivery retries.

Adopts Alertmanager-style unchanged-alert reminders, severity-based routing and
related-alert deduplication; adds a configurable capped exponential interval list.
These station-specific intervals are an operational choice, not a vendor default.
No acknowledgments are inferred from elapsed time or STATUS queries.
"""

import math
from core.panel_inputs import SHUNT_TRIP_VOLTAGE


# Fresh local trip voltage supports the approved working-breaker assumption.
def fresh_water_off(state):
    return bool(
        state
        and state.get("quality") == "good"
        and state.get("panel_profile") != "sand_filter"
        and (state.get("inputs") or {}).get(SHUNT_TRIP_VOLTAGE) is True
    )


# Slow only active high-water reminders while the shutoff command is observed.
def shutoff_high_water(state):
    inputs = (state or {}).get("inputs") or {}
    return (
        fresh_water_off(state)
        and inputs.get("high_water") is True
        and inputs.get("control_power_ok") is True
    )


class ReminderPolicy:
    """Validate bounded, increasing interval lists and select the next delay."""

    # Load and validate alarm-reminder backoff intervals.
    def __init__(self, settings):
        self.settings = settings
        for key in ("critical_intervals_seconds", "warning_intervals_seconds"):
            values = settings[key]
            if (
                not isinstance(values, list)
                or not 1 <= len(values) <= 8
                or any(
                    type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in values
                )
                or values != sorted(values)
            ):
                raise ValueError(key + " must be 1..8 positive nondecreasing finite delays")
        names = settings["critical_alarms"]
        if (
            not isinstance(names, list)
            or len(names) > 32
            or any(not isinstance(n, str) for n in names)
        ):
            raise ValueError("critical_alarms must be a bounded list of alarm names")

    # Count zero is the delay after the initial alert; last delay repeats.
    def interval(self, alarm, reminders_sent):
        """Count zero is the delay after the initial alert; last delay repeats."""
        key = (
            "critical_intervals_seconds"
            if alarm in self.settings["critical_alarms"]
            else "warning_intervals_seconds"
        )
        values = self.settings[key]
        return values[min(reminders_sent, len(values) - 1)]

    # High water bypasses reminder suppression unless it falls or fresh water is shut off.
    def urgent(self, alarm, state):
        from core.homeowner_status import high_water_advice

        if alarm == "high_water":
            return (
                not shutoff_high_water(state)
                and high_water_advice(state, state.get("quality") == "good") == "stop"
            )
        return alarm in self.settings["critical_alarms"]

    # Do not infer quiet hours from a clearly uninitialized wall clock.
    def quiet(self, now, zone):
        if now < 946684800:
            return False
        from datetime import datetime
        from zoneinfo import ZoneInfo

        hour = datetime.fromtimestamp(now, ZoneInfo(zone)).hour
        return hour >= 22 or hour < 7

    # Compare the canonical advice before adding time.
    def signature(self, name, state, verified):
        import hashlib
        from core.sms_text import alarm_message

        return hashlib.sha256(
            alarm_message(name, "reminder", verified=verified, state=state).encode()
        ).hexdigest()[:16]

    # Initial warnings and recovery never pass through this reminder-only gate.
    def allowed(self, name, alarm, state, verified, now, zone):
        if self.urgent(name, state):
            return True
        if self.quiet(now, zone):
            return False
        signature = self.signature(name, state, verified)
        return alarm.get("repeat_signature") != signature or alarm.get("repeat_count", 0) < 3

    # Only an observed fresh water shutoff slows the urgent alarm cadence.
    def delay(self, name, alarm, state):
        if name == "high_water" and shutoff_high_water(state):
            return 14400
        return self.interval(name, alarm["reminders_sent"])

    # Rebase the existing deadline without a new timer or restored input flag.
    def reconcile_high_water(self, alarm, state, now, mono):
        scheduled = alarm["next_reminder_at"] - alarm["last_notice"]
        delay = self.delay("high_water", alarm, state)
        if self.urgent("high_water", state) and scheduled > delay:
            # A lost trip observation or renewed emergency must not inherit the slow deadline.
            alarm["next_reminder_mono"] = mono
            alarm["next_reminder_at"] = now
        elif shutoff_high_water(state) or (
            not self.urgent("high_water", state) and scheduled == 14400
        ):
            # A falling level can resume its ordinary recovery-stage cadence.
            if scheduled != delay:
                alarm["next_reminder_mono"] += delay - scheduled
                alarm["next_reminder_at"] = alarm["last_notice"] + delay

    # Count logical successful reminder batches, not queue attempts or modem retries.
    def submitted(self, name, alarm, state, verified):
        signature = self.signature(name, state, verified)
        alarm["repeat_count"] = (
            min(3, alarm.get("repeat_count", 0) + 1)
            if alarm.get("repeat_signature") == signature
            else 1
        )
        alarm["repeat_signature"] = signature
