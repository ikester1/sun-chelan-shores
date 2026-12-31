"""Monitor process contract shared by Linux supervision and the simulator host."""

from enum import IntEnum
import json
from pathlib import Path
from typing import Optional

HEALTH_REPORT = "health.json"
HOST_HEALTH_REPORT = "simulator-host-health.json"
RECOVERY_REQUEST = "recovery-request.json"
PROGRESS_STOPPED = "Monitor progress stopped"
PLAN_CHECK_SECONDS = 15
MAX_RESTART_SECONDS = 60


class MonitorExit(IntEnum):
    """Only explicit requests can escalate a child exit to a device reboot."""

    MANUAL_REBOOT = 85
    STALLED = 86
    INCOMPLETE_SHUTDOWN = 87


def exit_request(
    code: int, folder: Path, stalled: Optional[str] = None
) -> tuple[bool, Optional[str]]:
    """Keep independently detected stalls and ignore stale files on ordinary exits."""
    if code != MonitorExit.STALLED:
        return code == MonitorExit.MANUAL_REBOOT, stalled
    try:
        with (folder / RECOVERY_REQUEST).open("rb") as marker:
            data = marker.read(1025)
        if len(data) <= 1024:
            reason = json.loads(data)["reason"]
            if isinstance(reason, str) and reason.strip():
                return False, reason
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        pass
    return False, stalled or "Monitor requested recovery"


def restart_delays(delay: int, uptime: float, *, stalled: bool) -> tuple[int, int]:
    """Return the wait for this restart and the next consecutive failure."""
    if not stalled and uptime > MAX_RESTART_SECONDS:
        delay = 1
    return delay, min(MAX_RESTART_SECONDS, delay * 2)
