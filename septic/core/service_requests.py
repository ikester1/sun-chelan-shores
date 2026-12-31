"""Service-page request policy for the router's authenticated web front end.

The front end (targets/advantech/adapter.py cgi) authenticates the user, parses
the HTTP request and writes the response. This module decides what each
action does, including what happens when the monitor service is not running,
so that policy runs and is tested like the rest of core.

The simulator keeps its own service page handling: it models monitor power
OFF, where nothing runs, rather than a stopped service on a powered router.
"""

from contextlib import contextmanager
from pathlib import Path
from core import administration


# An absent listener permits an ownership check, not an assumption about monitor state.
def monitor_absent(error):
    return isinstance(error, (FileNotFoundError, ConnectionRefusedError))


# A change may be applied offline only when the running monitor cannot be holding it.
def _require_absent(error):
    if not monitor_absent(error):
        raise ValueError(
            "Monitor request was interrupted; it may still be running. "
            "Reload settings before retrying."
        ) from error


@contextmanager
def offline_owner(config):
    """Hold the monitor's installation lease for an offline operation."""
    from core.storage import require_ram_filesystem, lock_file

    runtime = require_ram_filesystem(config["volatile_directory"])
    lease = lock_file(runtime / "monitor.lock", blocking=False)
    try:
        lease.__enter__()
    except BlockingIOError:
        yield False
        return
    try:
        yield True
    finally:
        lease.__exit__(None, None, None)


def require_owner(owned):
    """Refuse an offline operation while the running monitor owns the resource."""
    if not owned:
        raise ValueError(
            "Monitor is starting or temporarily unavailable. Reload settings before retrying."
        )


# Apply one authenticated POST action and return its JSON-ready response.
def post(config, config_path, payload, length, run_init):
    """run_init(operation) runs etc/init and returns a CompletedProcess."""
    if payload.get("token") != administration.token(config):
        raise PermissionError("Reload the page before making changes")
    action, data, csrf = payload.get("action"), payload.get("data", {}), payload.get("token")
    if length > administration.REQUEST_LIMIT:
        raise ValueError("Request exceeds normal size limit")
    if action == "lifecycle":
        operation = data.get("operation")
        if operation not in ("start", "stop", "restart"):
            raise ValueError("Invalid monitor operation")
        result = run_init(operation)
        return {
            "passed": result.returncode == 0,
            "report": (result.stdout + result.stderr)[-12000:],
        }
    if action == "configure_new_monitor":
        try:
            response = administration.request(config, action, data, csrf)
        except OSError as error:
            _require_absent(error)
            from core import configuration

            with offline_owner(config) as owned:
                require_owner(owned)
                with configuration.transaction(config_path, blocking=False):
                    response = configuration.configure_station(config_path, data)
        result = run_init("restart")
        if result.returncode:
            response.update(
                start_failed=True,
                message="Station saved. The service could not start. See Service tools.",
            )
        return response
    if action == "save_settings":
        try:
            return administration.request(config, action, data, csrf)
        except OSError as error:
            _require_absent(error)
            from core import configuration

            with offline_owner(config) as owned:
                require_owner(owned)
                with configuration.transaction(config_path, blocking=False):
                    return configuration.save(config_path, config, data)
    if action == "diagnostics":
        try:
            return administration.request(config, action, data, csrf)
        except OSError as error:
            from core.system_information import offline_report

            if monitor_absent(error):
                with offline_owner(config) as owned:
                    if owned:
                        return offline_report(config, include_device=True)
            return offline_report(config)
    if action == "preflight":
        from core.diagnostics import preflight

        return preflight(config)
    if action == "hardware_read":
        try:
            return administration.request(config, "hardware_read", data, csrf)
        except OSError as error:
            if monitor_absent(error):
                from core.monitor_service import read_once

                with offline_owner(config) as owned:
                    if owned:
                        return read_once(config)
            return {
                "ok": False,
                "quality": "unknown",
                "error": "Monitor readings are temporarily unavailable",
                "failure_category": "unknown",
            }
    if action == "unit_tests":
        from core.diagnostics import run_units

        return run_units()
    return administration.request(config, action, data, csrf)


# Report the running monitor's state, or a setup view when it is stopped.
def current_state(config):
    try:
        return administration.request(config, "state")
    except OSError as error:
        quality = "unknown"
        if monitor_absent(error):
            with offline_owner(config) as owned:
                if owned and not (Path(config["volatile_directory"]) / "supervisor.pid").exists():
                    quality = "stopped"
        from core import configuration
        from core.diagnostics import preflight, UNIT_TESTS_INCLUDED
        from core.setup_status import progress, input_channels
        from core.software_version import VERSION
        from core.system_information import offline_report

        response = {
            "software_version": VERSION,
            "unit_tests_available": UNIT_TESTS_INCLUDED,
            "diagnostics": offline_report(config),
            "status": {"quality": quality, "system_name": config.get("system_name")},
            "settings": configuration.editable_settings(config),
            "token": administration.token(config),
            "subscriber_count": 0,
            "preflight": preflight(config),
        }
        response.update(
            setup=progress(config, preflight=response["preflight"]),
            input_channels=input_channels(config),
        )
        return response
