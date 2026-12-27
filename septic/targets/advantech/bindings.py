"""Release-owned Advantech bindings and device prerequisite checks."""

import json
import os
from pathlib import Path
import shutil

BASE = "/opt/septic_monitor"
DATA = "/var/data/septic-monitor"
CONFIG = DATA + "/config.json"
RAM = "/tmp/septic-monitor"
SMS_COMMAND = "/opt/pduSMS/bin/pduSMS"


def default_config_path():
    """Return the installed native configuration, not the release template."""
    return Path(CONFIG)


def recognizes_path(path):
    """Recognize the canonical native installation path in source executions."""
    installed = Path(CONFIG)
    # Firmware may mount the data partition through a directory alias.
    return path == installed or path == installed.parent.resolve() / installed.name


def installed_runtime():
    """Keep the firmware hook and lifecycle entry points on one release-owned RAM directory."""
    from core.stall_watch import HEALTH_TIMEOUT_SECONDS

    return {
        "target": "advantech",
        "volatile_directory": RAM,
        "health_timeout_seconds": HEALTH_TIMEOUT_SECONDS,
    }


def release_reader(config, mapping):
    """Supply the fixed release acquisition assignment; the device remains unqualified."""
    # The actual ICR-3241W RS-485 device path is awaiting bench confirmation.
    return dict(
        mode="rtu",
        device="",
        baud=9600,
        parity="N",
        stop_bits=1,
        unit=1,
        function=2,
        address=0,
        count=16,
        timeout_seconds=3,
        mapping=mapping,
        input_schema_version=2,
    )


def materialize_release(config, overrides, old, reader):
    """Apply native release settings and invalidate changed acquisition evidence."""
    prior = config.get("hardware_checks")
    if prior is not None and prior.get("power_cycle_verified") is not True:
        config["power_cycle_output_active"] = None
    config["sms_command"] = [SMS_COMMAND]
    config["reader_command"] = ["@python", "-m", "core.panel_input_reader"]


def fallback_binding(path, keys):
    """Recover the fixed installation paths from the packaged native template."""
    raw = json.loads(Path(__file__).with_name("config.json").read_text())
    return {key: raw[key] for key in keys if key in raw}


def preflight_checks(config, check):
    """Add checks for the selected firmware and protected native installation."""
    try:
        from core.service_control import monitor_children

        monitor_children()
        check("Linux monitor child cleanup", True, "available", "")
    except (ImportError, OSError, AttributeError) as exc:
        check(
            "Linux monitor child cleanup",
            False,
            exc,
            "Use firmware with child subreaper support and a Python runtime with ctypes",
        )
    auth = Path(BASE) / "www/.htpasswd"
    try:
        linked = os.readlink(auth) == "/etc/htpasswd" and auth.is_file()
    except OSError:
        linked = False
    check(
        "Router web authentication file",
        linked,
        auth,
        "Verify www/.htpasswd points to the firmware authentication file /etc/htpasswd and the file exists",
    )
    from targets.advantech.serial_port import lock_directory

    try:
        directory = lock_directory()
        check("SDK serial lock directory", True, directory, "")
    except (OSError, ValueError) as exc:
        check(
            "SDK serial lock directory",
            False,
            exc,
            "Verify /run/lock is writable on tmpfs or ramfs and supports hard links. Do not put polling locks on flash",
        )
    xbus = shutil.which("xbus")
    check(
        "Advantech application watchdog utility",
        xbus,
        xbus or "missing",
        "Verify the installed firmware supports the xbus user-process watchdog; software supervision remains available",
        required=False,
    )
    command = config.get("sms_command", [])
    executable = shutil.which(command[0]) if command else None
    check(
        "Advantech pduSMS long-message utility",
        executable,
        executable or "missing",
        "Install the firmware-compatible v3 pduSMS Router App from https://icr.advantech.com/docs/router-apps/pdu-sms.html and verify /opt/pduSMS/bin/pduSMS is executable; rerun checks after installing the utility",
    )
    reader = config.get("reader", {})
    device = reader.get("device", "")
    check(
        "RS-485 serial device",
        device and Path(device).is_char_device() and os.access(device, os.R_OK | os.W_OK),
        device or "not configured",
        "Confirm the ICR-3241W RS-485 device on the bench. The correct device must be fixed in a software release; do not choose the modem AT port",
    )
    from core.panel_inputs import names_for

    for name in names_for(config):
        offset = reader.get("mapping", {}).get(name, {}).get("offset")
        check(
            "DAS mapping: " + name,
            type(offset) is int and 0 <= offset < reader.get("count", 0),
            offset,
            "Check the wiring against the release assignment; a changed assignment needs a new release",
        )
    polarity = config.get("power_cycle_output_active")
    check(
        "Monitor reset output polarity",
        type(polarity) is int and polarity in (0, 1),
        polarity,
        "Measure the active OUT0 logic value and record it in protected recovery settings",
        required=False,
    )
    for key in ("subscriptions_file", "counter_snapshot_directory"):
        path = Path(config[key]).expanduser()
        parent = path.parent
        while not parent.exists() and parent != parent.parent:
            parent = parent.parent
        check(
            "Writable persistent location: " + key,
            os.access(parent, os.W_OK),
            str(path),
            "Select a writable persistent router location outside /opt and RAM; verify preservation through firmware updates",
        )
