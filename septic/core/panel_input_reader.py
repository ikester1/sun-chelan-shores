#!/usr/bin/env python3
"""Shared read-only acquisition, also callable as a standalone JSON diagnostic.

The running monitor invokes acquire directly with its active settings. The
simulator supplies the same observation contract; alarm policy is elsewhere.
"""

import argparse
from contextlib import nullcontext
import json
import sys

# Canonical logical input names shared with validation and the simulator.
# A True value means active according to the release assignment.
# Public compatibility export used by external readers and existing tests.
from core.panel_inputs import NAMES as NAMES
from core.modbus import tcp_read, rtu_read
from core.target_selection import target_for, default_config_path
from core.target_selection import capable
from core.target_protocol import hook


# Retain only a small typed failure category for service history, not exception text.
def failure_category(exc):
    if isinstance(exc, TimeoutError):
        return "timeout"
    if isinstance(exc, ValueError):
        return "invalid"
    if isinstance(exc, OSError):
        return "io"
    return "unknown"


# Tag acquisition failures for the bounded DAS recovery timer.
def failed_das(config, target, record):
    return {**record, "failure_source": "das"}


def assignment_unavailable(config: dict) -> bool:
    """Block both external commands and direct reads until a lost assignment is restored."""
    return (
        "commissioning" in config.get("recovery_flags", [])
        and config.get("station_role") == "standalone"
    )


# Read one observation in the caller, without launching an interpreter.
def acquire(config: dict) -> dict:
    if assignment_unavailable(config):
        return {"ok": False, "error": "Station assignment is unavailable"}
    try:
        target = target_for(config)
        c = dict(config["reader"], panel_profile=config.get("panel_profile", "lakeside"))
        try:
            if c["mode"] == "tcp":
                result = tcp_read(c)
            elif c["mode"] == "rtu":
                lease = hook(target, "serial_lease")
                with lease(c["device"]) if lease else nullcontext():
                    result = rtu_read(c)
            else:
                result = target.read_inputs(c)
        except (OSError, ValueError, TimeoutError) as exc:
            return failed_das(
                config,
                target,
                {"ok": False, "error": str(exc), "failure_category": failure_category(exc)},
            )
        if not isinstance(result, dict):
            raise ValueError("Reader output must be a JSON object")
        if result.get("ok") is False:
            return failed_das(config, target, result)
        return result
    except Exception as exc:
        # An acquisition failure is unknown, not a substituted set of zero inputs.
        return {"ok": False, "error": str(exc), "failure_category": failure_category(exc)}


# Load diagnostic configuration and emit one result using the same acquisition.
def main():
    p = argparse.ArgumentParser()
    p.add_argument("--config", default=str(default_config_path()))
    p.add_argument("--active-config", help="Optional explicit acquisition context")
    args = p.parse_args()
    try:
        from core.configuration import load

        config = (
            json.loads(args.active_config) if args.active_config is not None else load(args.config)
        )
        if capable(config, "physical_inputs_only"):
            from core.service_requests import offline_owner, require_owner

            with offline_owner(config) as owned:
                require_owner(owned)
                result = acquire(config)
        else:
            result = acquire(config)
        print(json.dumps(result))
        return 0 if result.get("ok") else 1
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
