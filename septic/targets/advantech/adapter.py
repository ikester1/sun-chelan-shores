"""ICR-specific native SMS, receive-hook bridge and vendor-web-server CGI.

Uses firmware SMS and a separately enabled local visitor listener.
Hardware paths and behavior require commissioning on the delivered ICR-3241W.
"""

import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
# Installed locations; etc/ scripts and config.json repeat them, held equal by tests/test_advantech_paths.py.
from targets.advantech.bindings import (
    BASE as BASE,
    DATA as DATA,
    CONFIG,
    SMS_COMMAND,
    recognizes_path,
)
from targets.advantech.serial_port import serial_lease as serial_lease

SMS_HOOK_PATH = Path("/var/scripts/sms")
SMS_HOOK_MARKER = b"septic_monitor receive hook"
SMS_MODE = "NATIVE_SMS_UNVERIFIED"
# Optional hooks this adapter provides (core/target_protocol.py).
HOOKS = frozenset(
    {
        "create_transport",
        "validate_config",
        "system_observations",
        "watchdog_control",
        "serial_lease",
    }
)
CAPABILITIES = frozenset(
    {"separate_sms_hook", "physical_inputs_only", "native_prerequisites", "automatic_reboot"}
)


class Transport:
    SMS_MODE = SMS_MODE

    # Bind native-command settings to this installation without global state.
    def __init__(self, config):
        self.config = config

    # Submit one recipient through firmware with bounded execution and no shell.
    def send(self, recipient: str, message: str, timestamp: float) -> str:
        if not self.config.get("commissioning_enabled"):
            raise RuntimeError("Native SMS is disabled until commissioning is enabled")
        return self.send_maintenance(recipient, message, timestamp)

    def send_maintenance(self, recipient, message, timestamp):
        from core.subscriptions import phone_number

        recipient = phone_number(recipient)
        if not recipient.startswith("+"):
            raise ValueError("Real SMS requires an international telephone number")
        command = self.config.get("sms_command", [SMS_COMMAND])
        if (
            not isinstance(command, list)
            or not command
            or any(not isinstance(x, str) for x in command)
        ):
            raise ValueError("sms_command must be an executable argument list")
        from core.configuration import sms_timeout_seconds
        from core.system_information import command_output

        result = command_output(command + [recipient, message], sms_timeout_seconds(self.config))
        if result["exit_code"]:
            raise RuntimeError(
                "Native SMS command failed (exit %d): %s"
                % (result["exit_code"], result["output"][:512])
            )
        # Firmware success is submission only, never proof of phone receipt.
        return "SUBMITTED"


# Read supported firmware status without taking ownership of the cellular module.
def system_observations(config: dict, observation: dict) -> dict:
    import re
    from core.system_information import command_output

    result = dict(observation)
    result["sms_totals"] = {
        "scope": "unavailable",
        "reason": "No verified device-wide counter interface",
    }
    result["clock"] = {
        "verified": None,
        "reason": "Clock synchronization source not verified on hardware",
    }
    result["cellular"] = {
        "registered": None,
        "reason": "Waiting for a supported firmware status result",
    }
    details = {}
    # These are documented read-only status commands; no AT commands or data-session changes.
    for mode in ("mobile", "sys", "module"):
        try:
            raw = command_output(["status", mode], 15)
            details[mode] = raw
            if raw["exit_code"]:
                continue
            fields = dict(
                (m.group(1).strip().lower(), m.group(2).strip())
                for line in raw["output"].splitlines()
                if (m := re.match(r"^\s*([^:]+):\s*(.*?)\s*$", line))
            )
            if mode == "mobile":
                registration = fields.get("registration", "").lower()
                registered = (
                    True
                    if registration
                    in (
                        "home network",
                        "roaming",
                        "registered",
                        "registered, home network",
                        "registered, roaming",
                    )
                    else False
                    if registration
                    in ("not registered", "searching", "registration denied", "denied")
                    else None
                )
                result["cellular"] = {
                    "registered": registered,
                    "registration": fields.get("registration"),
                    "operator": fields.get("operator"),
                    "signal": fields.get("signal strength"),
                    "source": "firmware status mobile; field compatibility requires hardware verification",
                }
            elif mode == "sys":
                text = fields.get("temperature") or fields.get("internal temperature")
                if text and (m := re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*(?:°?C)?", text)):
                    result["temperature_c"] = float(m.group(1))
            elif mode == "module":
                result["sim_state"] = (
                    fields.get("sim status") or fields.get("sim state") or fields.get("sim1 state")
                )
        except (OSError, ValueError, TimeoutError) as exc:
            details[mode] = {"error": str(exc)[:512]}
    result["device_details"] = details
    return result


# Create the target-specific sender used by the common outgoing worker.
def create_transport(config):
    return Transport(config)


# Refuse activation until installer checks and commissioning choices are explicit.
def validate_config(config):
    from core.diagnostics import preflight

    result = preflight(config)
    if not result["passed"]:
        raise ValueError(
            "Advantech prerequisites incomplete: "
            + "; ".join(
                item["requirement"] + ": " + item["resolution"]
                for item in result["checks"]
                if item["required"] and not item["passed"]
            )
        )
    from core.modbus import validate

    validate(config["reader"])


# Direct unsupported acquisition modes to a clear error, never simulated readings.
def read_inputs(config: dict) -> dict:
    raise ValueError("Advantech acquisition requires shared RTU or TCP reader mode")


# Use the vendor's user-process watchdog, leaving ownership of the system watchdog to firmware.
def watchdog_control(config):
    import shutil
    import time
    from core.stall_watch import real_time
    from core.system_information import command_output

    if config.get("target") != "advantech" or not shutil.which("xbus"):
        return None
    last = [-1.0]

    # The documented xbus command rate must not exceed one invocation per second.
    def set_timeout(seconds):
        time.sleep(max(0.0, 1.0 - (real_time() - last[0])))
        last[0] = real_time()
        result = command_output(
            ["xbus", "write", "watchdog/proc/septic_monitor", f"Timeout:{seconds}"],
            timeout=2,
            limit=512,
        )
        if result["exit_code"]:
            raise RuntimeError("xbus watchdog command failed: " + result["output"])

    return set_timeout


# Attach to shared local IPC; the router firmware already owns the web server.
def start(engine, incoming, run_worker=None):
    if not engine.c.get("local_wifi_enabled"):
        return lambda timeout=3: True
    try:
        from core.local_access import MONITOR_ADDRESS
        from targets.advantech.local_wifi import start_listener

        close = start_listener(engine.c, MONITOR_ADDRESS, run_worker)
        status = "Listening"
    except (ImportError, OSError, ValueError, RuntimeError) as exc:
        print(f"Local Wi-Fi page unavailable: {exc}", file=sys.stderr, flush=True)
        status = "Could not start. Check the ETH0 address and port, then restart monitoring."
        close = lambda timeout=3: True
    with engine.control.lock:
        engine.control.local_wifi_status = status
    return close


# Forward every supplied message word without guessing a six/seven-word cap.
def receive_hook(config, arguments):
    if len(arguments) < 2 or arguments[0] not in ("0", "1"):
        raise ValueError("Expected native authorization flag, sender, and message words")
    from core.administration import request
    from core.subscriptions import phone_number

    sender = phone_number(arguments[1])
    # Native router-control authorization does not define monitor membership.
    return request(config, "incoming_sms", {"sender": sender, "message": " ".join(arguments[2:])})


# Recognize only a regular file carrying the marker from our current or previous package.
def owns_receive_hook(path):
    if path.is_symlink() or not path.is_file():
        return False
    with path.open("rb") as stream:
        return SMS_HOOK_MARKER in stream.read(4096)


# Publish a complete executable hook while the caller holds the lifecycle lease.
def install_receive_hook(path):
    from tempfile import mkstemp

    exists = os.path.lexists(path)
    conflict = (
        "Existing SMS hook belongs to another application. Integrate both handlers "
        "before starting; it was not overwritten."
    )
    if exists and not owns_receive_hook(path):
        raise RuntimeError(conflict)
    descriptor, staged = mkstemp(prefix=".sms.septic-monitor-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(b"#!/bin/sh\n# " + SMS_HOOK_MARKER + b"\n")
            stream.write(
                f'exec {BASE}/etc/run {BASE}/targets/advantech/adapter.py sms-hook -- "$@"\n'.encode(
                    "ascii"
                )
            )
            os.fchmod(stream.fileno(), 0o700)
        if exists:
            if not owns_receive_hook(path):
                raise RuntimeError(conflict)
            os.replace(staged, path)
        else:
            try:
                os.link(staged, path)
            except FileExistsError:
                raise RuntimeError(conflict) from None
    finally:
        Path(staged).unlink(missing_ok=True)


# Remove only our hook, while stop and removal still own the lifecycle lease.
def remove_receive_hook(path):
    if owns_receive_hook(path):
        path.unlink(missing_ok=True)


# Serve authenticated browser requests through the existing firmware web server.
def cgi(config, config_path):
    """Handle HTTP framing only; core.service_requests decides what each action does."""
    from core import service_requests
    from core.administration import REQUEST_LIMIT
    from core.service_control import LIFECYCLE_REQUEST_SECONDS

    # The firmware init script always selects its installed configuration.
    def run_init(operation):
        path = Path(config_path).resolve()
        command = (
            [str(ROOT / "etc/init"), operation]
            if recognizes_path(path)
            else [
                sys.executable,
                str(Path(__file__).resolve()),
                "--config",
                str(path),
                "service",
                operation,
            ]
        )
        return subprocess.run(
            command, capture_output=True, text=True, timeout=LIFECYCLE_REQUEST_SECONDS
        )

    try:
        query = os.environ.get("QUERY_STRING", "")
        if query == "access=check":
            import ipaddress

            address = str(ipaddress.IPv4Address(os.environ.get("SERVER_ADDR", "")))
            if not ipaddress.IPv4Address(address).is_private:
                raise PermissionError("Local access only")
            from core.local_access import MONITOR_PORT

            origin = f"http://{address}:{MONITOR_PORT}"
            if os.environ.get("HTTP_ORIGIN") != origin:
                raise PermissionError("Local monitor origin required")
            # Vendor authentication must establish REMOTE_USER; no browser claim grants access.
            signed_in = os.environ.get("REMOTE_USER") in config.get("admin_users", ["root"])
            print(
                "Content-Type: application/json\nCache-Control: no-store\nAccess-Control-Allow-Origin: "
                + origin
                + "\nAccess-Control-Allow-Credentials: true\nVary: Origin\n"
            )
            print(json.dumps({"signed_in": signed_in}))
            return
        if os.environ.get("REMOTE_USER") not in config.get("admin_users", ["root"]):
            raise PermissionError(
                "Router authentication is required; verify www/.htpasswd integration"
            )
        query = os.environ.get("QUERY_STRING", "")
        if query.startswith("guide=") and os.environ.get("REQUEST_METHOD", "GET") == "GET":
            from core.web_pages import guide_document

            document = guide_document(ROOT, query.removeprefix("guide="))
            payload = document.read_bytes()
            print(
                'Content-Type: application/pdf\nContent-Disposition: attachment; filename="'
                + document.name
                + '"\nCache-Control: no-store\n'
            )
            sys.stdout.flush()
            sys.stdout.buffer.write(payload)
            return
        if not query:
            print("Content-Type: text/html; charset=utf-8\nCache-Control: no-store\n")
            from core.web_pages import render_page

            print(render_page(ROOT / "core/web/administration.html"))
            return
        if os.environ.get("REQUEST_METHOD", "GET") == "POST":
            if os.environ.get("CONTENT_TYPE", "").split(";")[0] != "application/json":
                raise ValueError("Expected application/json")
            length = int(os.environ.get("CONTENT_LENGTH", "0"))
            if not 0 < length <= REQUEST_LIMIT:
                raise ValueError("Invalid request size")
            payload = json.loads(sys.stdin.buffer.read(length))
            response = service_requests.post(config, config_path, payload, length, run_init)
        elif query == "api=1":
            response = service_requests.current_state(config)
        else:
            raise ValueError("Unknown service page")
        print("Content-Type: application/json\nCache-Control: no-store\n")
        print(json.dumps(response))
    except BlockingIOError:
        unavailable_settings()
    except Exception as exc:
        print(
            (
                "Status: 403 Forbidden"
                if isinstance(exc, PermissionError)
                else "Status: 400 Bad Request"
            )
            + "\nContent-Type: application/json\nCache-Control: no-store\n"
        )
        print(json.dumps({"error": str(exc)[:2048]}))


# Refuse a busy or unverifiable request without falling back to another user list.
def unavailable_settings():
    print(
        "Status: 503 Service Unavailable\nContent-Type: application/json\nCache-Control: no-store\nRetry-After: 1\n"
    )
    print(
        json.dumps({"error": "Monitor settings unavailable. Retry after the configuration update."})
    )


# Reject foreign configurations before using the native hook, service or web entry point.
def native_config(path, operation):
    from core.configuration import service_config

    config = service_config(path, operation)
    if config.get("target") != "advantech":
        raise ValueError("Expected an Advantech installation")
    return config


# Run the native shell wrappers, receive-hook bridge, or authenticated CGI entry point.
def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=CONFIG)
    parser.add_argument("operation", choices=("sms-hook", "cgi", "service"))
    parser.add_argument("arguments", nargs="*")
    args = parser.parse_args()
    path = Path(args.config).resolve()
    if args.operation == "sms-hook":
        try:
            receive_hook(native_config(path, "sms-hook"), args.arguments)
        except (OSError, ValueError) as exc:
            # Firmware can observe a failed hook without exposing message content.
            print(
                "Monitor SMS hook did not confirm admission: " + type(exc).__name__, file=sys.stderr
            )
            return 1
    elif args.operation == "service":
        from core.service_control import lifecycle

        if len(args.arguments) != 1 or args.arguments[0] not in (
            "start",
            "stop",
            "restart",
            "status",
            "uninstall",
        ):
            parser.error("service requires start, stop, restart, status or uninstall")
        operation = args.arguments[0]
        try:
            config = native_config(path, operation)
            installed = recognizes_path(path)
            status, code = lifecycle(
                path,
                config,
                "stop" if operation == "uninstall" else operation,
                before_start=(lambda: install_receive_hook(SMS_HOOK_PATH)) if installed else None,
                after_stop=(lambda: remove_receive_hook(SMS_HOOK_PATH))
                if installed and operation == "uninstall"
                else None,
            )
        except (OSError, ValueError, RuntimeError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        if status:
            print(status)
        if operation == "uninstall" and code == 0:
            print(
                "Monitor removed; persistent configuration, subscriptions and pump totals retained."
            )
        return code
    else:
        try:
            config = native_config(path, "cgi")
            users = config.get("admin_users", ["root"])
            if (
                config.get("_configuration_lost")
                or not isinstance(users, list)
                or not all(isinstance(user, str) and user for user in users)
            ):
                raise ValueError("Cannot verify configured administrators")
        except (OSError, ValueError):
            unavailable_settings()
            return
        cgi(config, path)


if __name__ == "__main__":
    raise SystemExit(main())


# The external timer controls restoration. These are output and cut-detection intervals only.
TRIGGER_SECONDS = 1
CUT_CONFIRM_SECONDS = 15


# Reset the commissioned monitor with a one-second pulse; otherwise use firmware reboot.
def reboot_router(config: dict) -> None:
    if config.get("target") != "advantech":
        raise ValueError("Router reboot is hardware-only")
    from core.shutdown import CommandCleanupError
    from core.system_information import command_output
    from core.power_cycle import ready

    if ready(config):
        import time

        active = config["power_cycle_output_active"]

        def output(value):
            result = command_output(["io", "set", "out0", str(value)], timeout=2, limit=128)
            if result["exit_code"]:
                raise RuntimeError("Reset output command failed: " + result["output"])

        error = None
        try:
            output(active)
        except CommandCleanupError:
            raise  # An unresolved process may still change the output. Return ownership to the supervisor.
        except (OSError, ValueError, TimeoutError, RuntimeError) as exc:
            error = exc
        # Release even after a completed assertion reported an error, since the output may have changed.
        time.sleep(TRIGGER_SECONDS)
        try:
            output(1 - active)
        except CommandCleanupError:
            raise
        except (OSError, ValueError, TimeoutError, RuntimeError) as exc:
            error = exc
        # A working independent timer removes this process's power. If we are
        # still alive after the interval, report the failure, never pulse again.
        time.sleep(CUT_CONFIRM_SECONDS)
        raise RuntimeError(
            "Monitor power cycle did not interrupt this process"
            + (": " + str(error) if error else "")
        )
    result = command_output(["reboot"], timeout=20)
    if result["exit_code"]:
        raise RuntimeError("Router reboot command failed: " + result["output"])
