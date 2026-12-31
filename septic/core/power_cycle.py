"""Shared bounded requests for a commissioned, independently timed monitor reset."""

from datetime import datetime
from zoneinfo import ZoneInfo

DAS_FAILURE_SECONDS = 300
ANNUAL_DAYS = {"lakeside": 3, "sand_filter": 10}
ANNUAL_REASON = "Annual power-cycle exercise"
DAS_REASON = "Persistent DAS acquisition failure"


# A native installation must establish the actual output polarity and circuit first.
def ready(config):
    return config.get("target") == "simulator" or (
        config.get("target") == "advantech"
        and not config.get("_config_ram_repair")
        and not config.get("_configuration_lost")
        and type(config.get("power_cycle_output_active")) is int
        and config["power_cycle_output_active"] in (0, 1)
    )


def ready_for_plan(config: dict) -> bool:
    """Require a commissioned station at both observation and reservation time."""
    return (
        ready(config)
        and not config.get("setup_pending")
        and not config.get("simulator_setup_required")
        and "commissioning" not in config.get("recovery_flags", [])
        and (config.get("target") != "advantech" or config.get("commissioning_enabled") is True)
    )


# Only the site's assigned morning window is eligible; never catch up later.
def annual_window(config, wall):
    day = ANNUAL_DAYS.get(config.get("station_role"))
    if day is None or not 1577836800 <= wall < 4102444800:
        return None
    local = datetime.fromtimestamp(
        wall, ZoneInfo(config.get("display_timezone", "America/Los_Angeles"))
    )
    return local.year if (local.month, local.day, local.hour) == (12, day, 4) else None


# Return the next annual calendar opportunity, without requesting or authorizing recovery.
def next_annual_check(config, wall):
    day = ANNUAL_DAYS.get(config.get("station_role"))
    if day is None:
        return None
    local = datetime.fromtimestamp(
        wall, ZoneInfo(config.get("display_timezone", "America/Los_Angeles"))
    )
    window = local.replace(month=12, day=day, hour=4, minute=0, second=0, microsecond=0).timestamp()
    return window if window > wall else None


class Planner:
    """Evaluate observed faults and quiet annual opportunities after normal acquisition."""

    # Keep only a continuous DAS failure start; durable authorization is owned by supervision.
    def __init__(self):
        self.das_since = None

    # The annual exercise requires a healthy normal observation; a real DAS fault has its own timer.
    def observe(self, engine, record, wall, mono):
        from core.panel_inputs import valid_record

        c = engine.c
        if (
            not ready_for_plan(c)
            or engine.monitor_setup.out_of_service
            or engine.visits.active(wall)
        ):
            self.das_since = None
            return None
        if record.get("ok") is False and record.get("failure_source") == "das":
            if self.das_since is None:
                self.das_since = mono
            if mono >= self.das_since + DAS_FAILURE_SECONDS:
                return {"reason": DAS_REASON}
        else:
            self.das_since = None
        year = annual_window(c, wall)
        if year is None or engine.manual_reboot.requested or not valid_record(record, c):
            return None
        x = record["inputs"]
        with engine.lock:
            if (
                engine.s.get("quality") != "good"
                or engine.confirmation.pending
                or engine.s["alarms"]
                or engine.pairing.op
                or engine.station_link.failed
                or any(
                    x.get(k)
                    for k in (
                        "high_water",
                        "panel_alarm",
                        "pump1_running",
                        "pump2_running",
                        "lead_request",
                        "lag_output",
                        "s1_request",
                        "s2_request",
                    )
                )
                or x.get("control_power_ok") is not True
                or x.get("auto_supply") is not True
            ):
                return None
        return {"reason": ANNUAL_REASON, "annual_year": year}
