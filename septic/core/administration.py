"""Shared browser operations, plumber scheduling and private local IPC."""

import copy
from collections.abc import Callable
import json
import os
from pathlib import Path
import secrets
import socket
import threading
from typing import Optional
from core import configuration
from core import sms_text as wording
from core.panel_inputs import valid_record
from core.software_version import VERSION
from core.setup_status import progress, input_channels
from core.target_selection import capable

# Size limits for local administration traffic, shared by every front end.
REQUEST_LIMIT = 32768
REPLY_LIMIT = 262144


# Locate the private IPC endpoint using only the configured RAM directory.
def socket_path(config, sms_only=False):
    return str(
        Path(config["volatile_directory"]) / ("incoming-sms.sock" if sms_only else "admin.sock")
    )


# Reuse one restricted CSRF token across service restarts during this router boot.
def token(config):
    from core.storage import lock_file, write_text_report

    path = Path(config["volatile_directory"]) / "admin-token"
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)

    # Older interrupted initialization may have left an empty or partial file.
    def published():
        try:
            with path.open(encoding="ascii") as stream:
                value = stream.read(49)
        except (FileNotFoundError, UnicodeError):
            return None
        if len(value) == 48 and all(char in "0123456789abcdef" for char in value):
            return value
        return None

    value = published()
    if value is not None:
        return value
    with lock_file(path.with_suffix(".lock")):
        value = published()
        if value is None:
            value = secrets.token_hex(24)
            write_text_report(path, value, 48)
        return value


# Exchange one bounded JSON request with the running monitor, without a shell.
def request(config, action, data=None, csrf=None):
    body = json.dumps({"action": action, "data": data or {}, "token": csrf}).encode() + b"\n"
    if len(body) > REQUEST_LIMIT:
        raise ValueError("Request is too large")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(25 if action == "unit_tests" else 3)
        client.connect(
            socket_path(
                config, sms_only=action == "incoming_sms" and capable(config, "separate_sms_hook")
            )
        )
        client.sendall(body)
        result = b""
        while b"\n" not in result:
            part = client.recv(65536)
            if not part or len(result) + len(part) > REPLY_LIMIT:
                raise ValueError("Incomplete or oversized administration reply")
            result += part
        response = json.loads(result.split(b"\n", 1)[0])
        if "error" in response:
            raise ValueError(response["error"])
        return response


class Control:
    # Bind administration to one live engine and configuration file.
    def __init__(self, engine, config_path):
        self.engine, self.config_path = engine, Path(config_path)
        self.lock = threading.RLock()  # Serialize administrative settings changes.
        self.csrf = token(engine.c)
        self.reset_confirmation: Optional[tuple[str, float]] = None
        self.local_wifi_status = "Starting" if engine.c.get("local_wifi_enabled") else "Off"
        self.last_read = None
        self.last_good_acquisition_mono = None
        self.actual_record = None
        self.on_first_activation: Optional[Callable[[], None]] = None
        engine.monitor_setup.config_path = self.config_path
        with configuration.transaction(self.config_path):
            self.saved_config = configuration.load(
                self.config_path, fallback=engine.c, repair=False
            )
            try:
                configuration.ensure_copies(self.config_path, self.saved_config)
            except OSError:
                pass  # The running validated configuration remains authoritative.

    # Repair damaged runtime settings on the existing diagnostic worker, using the last validated RAM copy.
    def check_configuration(self):
        with self.lock, configuration.transaction(self.config_path):
            if self.engine.c.get("_configuration_lost"):
                return
            config = configuration.load(self.config_path, fallback=self.saved_config)
            if config.pop("_config_ram_repair", False):
                configuration.write(self.config_path, config)
            else:
                configuration.ensure_copies(self.config_path, config)
            self.saved_config = config

    # Keep acquiring during setup and visits without contributing test observations to septic history.
    def process_reading(self, record, now=None, mono=None):
        engine = self.engine
        if engine.monitor_setup.out_of_service and not engine.monitor_setup.reinitializing():
            return
        good = valid_record(record, engine.c)
        reading = {"ok": good, "error": record.get("error"), "monotonic": engine.clock.monotonic()}
        actual = copy.deepcopy(record) if good else None
        with engine.lock:
            self.last_read, self.actual_record = reading, actual
            if good:
                self.last_good_acquisition_mono = reading["monotonic"]
        if (
            engine.monitor_setup.out_of_service
            or engine.c.get("setup_pending")
            or "commissioning" in engine.c.get("recovery_flags", [])
            or (
                capable(engine.c, "native_prerequisites")
                and not engine.c.get("commissioning_enabled")
            )
        ):
            return
        engine.step(record, now, mono)

    # Capture one published raw sample independently of the last evaluated monitor state.
    def acquisition(self):
        with self.engine.lock:
            reading, actual = self.last_read, self.actual_record
        quality = "unknown"
        if actual is not None:
            age = self.engine.clock.monotonic() - reading["monotonic"]
            quality = "good" if 0 <= age <= self.engine.c["status_max_age_seconds"] else "stale"
        return {
            "last_acquisition": reading,
            "inputs": actual.get("inputs") if actual else None,
            "quality": quality,
        }

    # Read the relationship under its owner, not volatile link or list synchronization evidence.
    def setup_progress(self):
        engine = self.engine
        with engine.pairing.lock, engine.lock:
            pairing, setup = engine.pairing, engine.monitor_setup
            if setup.out_of_service and not setup.allow_first_setup():
                relationship = "reinitialize"
            elif pairing.restore_error or setup.key_fault:
                relationship = "repair"
            elif (
                pairing.op
                or setup.removal
                or setup.invitation
                or (setup.request and setup.request.get("join"))
            ):
                relationship = "pending"
            elif pairing.state["partner"].get("number"):
                relationship = "paired"
            else:
                relationship = "standalone"
            return progress(engine.c, relationship)

    # Persist an operator-reported switch position and apply it immediately without operating hardware.
    def pump_mode(self, pump, mode):
        if type(pump) is not int or pump not in (1, 2) or mode not in ("off", "auto"):
            raise ValueError("Choose Pump 1 or 2 and OFF or AUTO")
        key = "pump%d" % pump
        setup = self.engine.monitor_setup
        installation = setup.installation()
        with self.lock, configuration.transaction(self.config_path):
            # A service request may have waited behind removal's configuration write.
            if setup.out_of_service or installation is not setup.installation():
                raise ValueError("This monitor is out of service. Use Initial Setup.")
            saved = configuration.load(self.config_path, fallback=self.saved_config)
            changed = self.engine.c["panel"]["pump_modes"][key] != mode
            if changed:
                saved["panel"]["pump_modes"][key] = mode
                configuration.validate(saved)
                configuration.recovered_flags(saved, {})
                configuration.write(self.config_path, saved)
                self.saved_config = saved
                with self.engine.lock:
                    self.engine.c["panel"]["pump_modes"][key] = mode
                    self.engine.c["recovery_flags"] = saved.get("recovery_flags", [])
                    self.engine.pumping_watch.reset()
                    self.engine.pump_concern.interrupt()
                    self.engine.pending_rules.clear()
                modes = self.engine.c["panel"]["pump_modes"]
                count = sum(value == "off" for value in modes.values())
                message = wording.pump_setting_notice(
                    pump, mode, count, modes["pump%d" % (3 - pump)]
                )
                self.engine.sms(self.engine.clock.time(), message, notice_key=("pump_setting",))
                self.engine.publish()
            return {
                "changed": changed,
                "message": wording.pump_setting_reply(pump, mode),
                "sms_reply": wording.pump_switch_reminder(self.engine.c["panel"]["pump_modes"]),
            }

    # Return public settings without exposing filesystem or arbitrary command edits.
    def settings(self):
        settings = configuration.editable_settings(
            configuration.load(self.config_path, fallback=self.saved_config)
        )
        settings["partner"] = dict(self.engine.c.get("partner", {}))
        settings["subscriptions_read_only"] = (
            self.engine.subscriptions.read_only
            or bool(self.engine.subscriptions.recovery_error)
            or self.engine.subscriptions.pairing_busy
        )
        settings["subscription_recovery"] = bool(self.engine.subscriptions.recovery_error)
        return settings

    # Serialize first installation with enrollment, retirement and service edits.
    def first_monitor(self, data):
        from core.subscriptions import phone_number, subscriber_name

        engine, setup = self.engine, self.engine.monitor_setup
        installation = setup.installation()
        if set(data) != {"name", "number", "site_name"} or not all(
            isinstance(v, str) for v in data.values()
        ):
            raise ValueError("Enter the first administrator’s name and cellphone number.")
        number, name = phone_number(data["number"]), subscriber_name(data["name"])
        if number in ("TEST_RECIPIENT", engine.c.get("station_number")):
            raise ValueError("Use the administrator’s cellphone number.")
        with self.lock, setup.lock, setup.command_lock:
            if (
                installation is not setup.installation()
                or setup.request
                or self.setup_progress()["relationship"] != "standalone"
                or not engine.c.get("setup_pending")
            ):
                raise ValueError("This monitor is no longer awaiting first setup. Reload the page.")
            with configuration.transaction(self.config_path):
                saved = configuration.load(self.config_path)
                if not saved.pop("setup_pending", False) or saved.get(
                    "station_number"
                ) != engine.c.get("station_number"):
                    raise ValueError("The station settings changed. Reload the page.")
                saved["site_name"] = data["site_name"].strip()
                saved["commissioning_enabled"] = True
                configuration.validate(saved)
                added = engine.subscriptions.first_administrator(number, name)
                setup.prepare_first_activation()
                configuration.write(self.config_path, saved)
                self.saved_config = saved
                with engine.lock:
                    engine.c["site_name"] = saved["site_name"]
                    engine.c.pop("setup_pending", None)
                    engine.c["commissioning_enabled"] = True
            # A scheduler that owns acquisition can finish activation before the welcome.
            if self.on_first_activation is not None:
                self.on_first_activation()
            if added:
                engine.homeowner.request(number, brief=True)
            engine.send_administrator_notices()
        return {"saved": True}

    def visitor(self, action):
        """Serve local Wi-Fi reads and one bounded link check without admin credentials."""
        from core.local_access import WIFI_SSID

        engine = self.engine
        link = engine.station_link
        # A new unit has no live status. Do not send probes or expose protected enrollment data.
        if action in ("visitor_state", "visitor_status") and "commissioning" not in engine.c.get(
            "recovery_flags", []
        ):
            factory = engine.c.get("station_role") == "standalone" and (
                engine.c.get("simulator_setup_required")
                or engine.monitor_setup.out_of_service
                or (
                    capable(engine.c, "native_prerequisites")
                    and not engine.c.get("commissioning_enabled")
                )
            )
            if factory or engine.c.get("setup_pending"):
                return {"setup_required": True, "new_monitor": bool(factory)}
        if action == "visitor_status":
            return engine.homeowner.request_web()
        if action == "visitor_self_text":
            return {"message": engine.self_text.start()}
        if action == "visitor_ping":
            with engine.lock:
                if "web" in link.ping_runs:
                    return {"message": "A link check is in progress."}
                message = link.ping(None)
                if message is None:
                    link.last_ping_result = None
                return {"message": message or "Checking text message link…"}
        from core.system_information import paired_sysinfo
        from core.subscriptions import display_phone

        with engine.lock:
            status_result = engine.homeowner.web_status()
            details = []
            records = engine.subscriptions.cached_records()
            return {
                "name": engine.c["system_name"],
                "station_phone": display_phone(engine.c["station_number"])
                if engine.c.get("station_number")
                else "",
                "site_name": engine.c.get("site_name", ""),
                "panel_profile": engine.c.get("panel_profile", "lakeside"),
                "station_role": engine.c.get("station_role", "lakeside"),
                "wifi_ssid": WIFI_SSID,
                "partner_configured": bool(link.number),
                "partner_check_available": link.enabled,
                "partner_name": link.name if link.number else None,
                "partner_phone": display_phone(link.number) if link.number else "",
                "status": (
                    "Monitoring is unavailable. Please check setup."
                    if capable(engine.c, "native_prerequisites")
                    and not engine.c.get("commissioning_enabled")
                    else status_result["text"]
                ),
                "status_result": status_result,
                "information": paired_sysinfo(
                    engine, local_only=True, include_number=False, details=details
                ),
                "mode": self.engine.s.get("monitor_mode", "NORMAL"),
                "diagnostics": details,
                "subscribers": wording.subscriber_list_reply(
                    wording.subscriber_list(
                        engine.subscriptions.name_issues(records), records, None
                    ),
                    engine.subscriptions.recovery_error,
                ),
                "checking": "web" in link.ping_runs,
                "link_result": link.last_ping_result,
                "self_text": engine.self_text.snapshot(),
            }

    # Dispatch validated administration actions shared by CGI and simulator HTTP.
    def handle(self, action, data=None, csrf=None):
        if action in ("visitor_state", "visitor_ping", "visitor_self_text", "visitor_status"):
            return self.visitor(action)
        data = data or {}
        if not isinstance(data, dict):
            raise ValueError("Administration data must be a JSON object")
        if action != "state" and not secrets.compare_digest(str(csrf or ""), self.csrf):
            raise PermissionError(
                "Reload the monitor page before changing settings or running tests"
            )
        if action in ("subscription", "administrator", "plumber"):
            # Include name resolution, the durable edit and any welcome or role notices.
            setup = self.engine.monitor_setup
            installation = setup.installation()
            with setup.command_lock:
                if installation is not setup.installation():
                    raise ValueError(
                        "Monitor installation changed. Reload the page before making changes."
                    )
                return self._dispatch(action, data)
        return self._dispatch(action, data)

    # Check service state after admission so a waiting edit cannot undo retirement.
    def _dispatch(self, action: str, data: dict) -> dict:
        self._check_service_state(action)
        handler = self._ACTIONS.get(action) if isinstance(action, str) else None
        if handler is None:
            # Unknown requests still wait for any service settings change in progress.
            with self.lock:
                raise ValueError("Unknown administration action")
        # The table holds functions shared by both stations. Supply this station's control.
        return handler(self, data)

    # A retired monitor still needs setup and diagnostics. Only reinitialization permits SMS tests.
    def _check_service_state(self, action: str) -> None:
        setup = self.engine.monitor_setup
        if not setup.out_of_service:
            return
        if action in {
            "state",
            "monitor_setup_state",
            "monitor_setup",
            "monitor_readiness",
            "monitor_remove",
            "hardware_read",
            "preflight",
            "save_settings",
            "diagnostics",
            "configure_new_monitor",
            "lifecycle",
        }:
            return
        if action == "monitor_first" and setup.allow_first_setup():
            return
        if setup.reinitializing() and action == "sms_test":
            return
        raise ValueError("This monitor is out of service. Use Initial Setup.")

    # Serialize the initial station choice with other service settings.
    def _configure_new_monitor(self, data: dict) -> dict:
        with self.lock:
            return configuration.configure_station(self.config_path, data)

    # Check the local message format before starting the maintenance text test.
    def _monitor_readiness(self, _data: dict) -> dict:
        from core.monitor_setup import message_tag

        sample = message_tag("00" * 32, "source", "target", "1", "0", b"check")
        if len(sample) != 16:
            raise ValueError("SMS authentication check failed")
        return {"message": self.engine.self_text.start(maintenance=True)}

    # Require an explicit choice between adding a partner and joining one.
    def _monitor_setup(self, data: dict) -> dict:
        if set(data) != {"number", "join"} or type(data["join"]) is not bool:
            raise ValueError("Choose a monitor and a setup action")
        return self.engine.monitor_setup.begin(data["number"], data["join"])

    # Require confirmation before passing the selected monitor to the removal workflow.
    def _monitor_remove(self, data: dict) -> dict:
        if data.get("confirmed") is not True:
            raise ValueError("Confirm which monitor to remove")
        return self.engine.monitor_setup.remove(data.get("which"))

    # Include the approval details only on the protected setup page.
    def _monitor_setup_state(self, _data: dict) -> dict:
        return {
            **self.engine.monitor_setup.view(),
            "self_text": self.engine.self_text.snapshot(),
        }

    # Apply the list choice while the pairing operation is stable.
    def _pair_choose_list(self, data: dict) -> dict:
        with self.engine.pairing.lock:
            return {"message": self.engine.pairing.choose_list(data.get("source"))}

    # Keep the legacy web command limited to relationships without an enrollment key.
    def _pair_command(self, data: dict) -> dict:
        if (
            self.engine.pairing.state["partner"].get("key_id")
            or self.engine.monitor_setup.out_of_service
        ):
            raise ValueError("Use Add or Remove Monitor through Service Sign-In")
        from core.subscriptions import phone_number

        command = data.get("command", "PAIR")
        with self.engine.pairing.lock:
            # A new sibling has no copied phone list until service approval completes.
            if command.strip().upper().startswith("PAIR CONFIRM "):
                pending = self.engine.pairing.op
                if not pending:
                    raise ValueError("No pairing change is waiting for confirmation.")
                sender = pending["initiator"]
            else:
                sender = phone_number(data.get("sender", ""))
            reply = self.engine.pairing.command(sender, command, web=True)
        return {"message": reply or "Pairing operation started; progress is sent to " + sender}

    # Refresh the repair copy in the same transaction. Publish after both locks are released.
    def _save_settings(self, data: dict) -> dict:
        with self.lock, configuration.transaction(self.config_path):
            result = configuration.save(self.config_path, self.engine.c, data, self.engine.lock)
            self.saved_config = configuration.load(self.config_path)
        self.engine.publish()
        return result

    # Consume a valid confirmation once, before resetting counters and past problems.
    def _reset_totals(self, data: dict) -> dict:
        code = data.get("confirmation")
        with self.lock:
            if not code:
                self.reset_confirmation = (
                    secrets.token_hex(3).upper(),
                    self.engine.clock.monotonic() + 300,
                )
                return {
                    "confirmation": self.reset_confirmation[0],
                    "message": "Reset pump counts, runtimes and past problems? Settings and subscriptions are retained.",
                }
            pending = self.reset_confirmation
            if (
                not pending
                or self.engine.clock.monotonic() > pending[1]
                or not secrets.compare_digest(str(code), pending[0])
            ):
                raise ValueError("Reset confirmation invalid or expired")
            self.reset_confirmation = None
        return {"message": self.engine.reset_totals()}

    # A paired read-only copy must direct both kinds of edit to the list owner.
    def _require_list_owner(self) -> None:
        if self.engine.subscriptions.read_only:
            raise ValueError(
                "Manage subscriptions at "
                + self.engine.station_link.name
                + ": "
                + (self.engine.station_link.number or "not configured")
            )

    # Welcome only new subscribers and send notices only after the edit is final.
    def _subscription(self, data: dict) -> dict:
        self._require_list_owner()
        number = self.engine.subscriptions.resolve(
            data.get("number", ""), require_member=data.get("operation") != "SUBSCRIBE"
        )
        operation = data.get("operation")
        if operation not in ("SUBSCRIBE", "UNSUBSCRIBE", "UPDATES ON", "UPDATES OFF"):
            raise ValueError("Choose SUBSCRIBE, UNSUBSCRIBE, UPDATES ON or UPDATES OFF")
        command = operation + (" " + data.get("name", "") if operation == "SUBSCRIBE" else "")
        before = number in self.engine.subscriptions.cached_records()
        reply = (
            self.engine.subscriptions.unsubscribe_service(number, data.get("confirmed") is True)
            if operation == "UNSUBSCRIBE"
            else self.engine.subscriptions.command(number, command)
        )
        if isinstance(reply, dict):
            return reply
        if not before and number in self.engine.subscriptions.cached_records():
            self.engine.homeowner.request(number, brief=True)
        self.engine.send_administrator_notices()
        return {"message": reply}

    # Return a confirmation prompt unchanged when the last administrator would be removed.
    def _administrator(self, data: dict) -> dict:
        self._require_list_owner()
        reply = self.engine.subscriptions.set_administrator(
            data.get("number", ""), data.get("granted"), data.get("confirmed") is True
        )
        if isinstance(reply, dict):
            return reply
        self.engine.send_administrator_notices()
        return {"message": reply}

    # Visits owns its writer. Taking the control lock here would reverse the PUMP lock order.
    def _plumber(self, data: dict) -> dict:
        from datetime import date, datetime
        from core.visits import ZONE, appointment

        if set(data) == {"date"} and isinstance(data["date"], str):
            day = date.fromisoformat(data["date"])
            argument = day.strftime("%b %d")
            if (
                appointment(argument, datetime.fromtimestamp(self.engine.clock.time(), ZONE))
                != data["date"]
            ):
                raise ValueError("Choose the next occurrence of the visit date.")
        elif data == {"argument": "CANCEL"}:
            argument = "CANCEL"
        else:
            raise ValueError("Choose a visit date or cancel.")
        return {"message": self.engine.visits.command(argument)}

    # Record the reported switch setting through the same owner as the PUMP command.
    def _set_pump_mode(self, data: dict) -> dict:
        return self.pump_mode(data.get("pump"), data.get("mode"))

    # Use the link command so browser and text requests share the same limits.
    def _partner_ping(self, data: dict) -> dict:
        reply = self.engine.station_link.ping(
            data.get("requester"), "PING " + str(data.get("count", 1))
        )
        return {"message": reply or "Checking text message link; result will appear below"}

    # Allow a number that has not yet subscribed when looking up a service contact.
    def _resolve_phone(self, data: dict) -> dict:
        return {
            "number": self.engine.subscriptions.resolve(data.get("value", ""), require_member=False)
        }

    # Clear ended issues without resetting meters or current warnings.
    def _clear_history(self, _data: dict) -> dict:
        return {"message": self.engine.clear_past_problems()}

    # Return the latest acquisition without starting another controller read.
    def _hardware_read(self, _data: dict) -> dict:
        return self.acquisition()

    # Combine local and partner diagnostics without taking the settings lock.
    def _diagnostics(self, _data: dict) -> dict:
        report = self.engine.system_information.snapshot()
        report["sysinfo_text"] = self.engine.request_sysinfo()
        report["station_link"] = self.engine.station_link.snapshot()
        return report

    # Run the bundled checks outside the settings lock.
    def _unit_tests(self, _data: dict) -> dict:
        from core.diagnostics import run_units

        return run_units()

    # Check prerequisites for the configured target.
    def _preflight(self, _data: dict) -> dict:
        from core.diagnostics import preflight

        return preflight(self.engine.c)

    # Let the selected target provide a simulator view only when supported.
    def _simulator_view(self, data: dict) -> dict:
        from core.target_selection import target_for
        from core.target_protocol import hook

        view = hook(target_for(self.engine.c), "simulator_view")
        if view is None:
            raise ValueError("Simulator data is unavailable on hardware")
        return view(self.engine, data)

    # Serialize the overview with settings changes and omit the setup approval.
    def _state(self, _data: dict) -> dict:
        from core.diagnostics import UNIT_TESTS_INCLUDED

        with self.lock:
            raw = self.acquisition()
            status_result = self.engine.homeowner.web_status()
            return {
                "visit": self.engine.visits.view(),
                "setup": self.setup_progress(),
                "local_wifi_status": self.local_wifi_status,
                "restart_required": self.engine.c.get("_restart_required", False),
                "software_version": VERSION,
                "unit_tests_available": UNIT_TESTS_INCLUDED,
                "input_channels": input_channels(self.engine.c),
                "diagnostics": self.handle("diagnostics", csrf=self.csrf),
                "mode": self.engine.s.get("monitor_mode", "NORMAL"),
                "actual_inputs": raw["inputs"],
                "status": self.engine.snapshot(),
                "status_text": status_result["text"],
                "status_result": status_result,
                "settings": self.settings(),
                "token": self.csrf,
                "pair_list_choices": self.engine.pairing.list_choices(),
                "monitor_setup": {
                    k: v for k, v in self.engine.monitor_setup.view().items() if k != "approval"
                },
                "subscribers": self.engine.subscriptions.cached_records(),
                "subscription_name_issues": self.engine.subscriptions.name_issues(),
                "communication_tests": self.engine.communication_tests.snapshot(),
                "last_acquisition": raw["last_acquisition"],
                "subscriber_count": len(self.engine.subscriptions.cached_recipients()),
            }

    # Report the original admission decision. A later partner fallback cannot change this reply.
    def _service_send(self, data: dict) -> dict:
        with self.lock:
            message = data.get("message", "").strip()
            if not message or len(message) > 1000 or "\x00" in message:
                raise ValueError("Enter a service message of 1–1000 characters")
            body = wording.service_message(message)
            admission: dict = {}
            with self.engine.lock:
                if self.engine.texts_off:
                    return {"queued": False, "reason": "Automatic texts are off."}
                queued = self.engine.sms(self.engine.clock.time(), body, admission=admission)
                if queued:
                    return {"message": body, "queued": True, **admission}
                reason = "The message queue is full. Try again later."
                if not admission.get("recipients"):
                    reason = "There are no subscribed phones."
                return {"queued": False, "reason": reason}

    # Resolve a current subscriber before starting a two-way text test.
    def _sms_test(self, data: dict) -> dict:
        with self.lock:
            return self.engine.communication_tests.start(
                self.engine.subscriptions.resolve(data.get("recipient", ""), require_member=True)
            )

    # Map the exact action names from the service API to their handlers.
    _ACTIONS: dict[str, Callable[["Control", dict], dict]] = {
        "state": _state,
        "monitor_setup_state": _monitor_setup_state,
        "configure_new_monitor": _configure_new_monitor,
        "monitor_first": first_monitor,
        "monitor_readiness": _monitor_readiness,
        "monitor_setup": _monitor_setup,
        "monitor_remove": _monitor_remove,
        "pair_choose_list": _pair_choose_list,
        "pair_command": _pair_command,
        "save_settings": _save_settings,
        "pump_mode": _set_pump_mode,
        "reset_totals": _reset_totals,
        "clear_history": _clear_history,
        "resolve_phone": _resolve_phone,
        "subscription": _subscription,
        "administrator": _administrator,
        "plumber": _plumber,
        "service_send": _service_send,
        "sms_test": _sms_test,
        "partner_ping": _partner_ping,
        "hardware_read": _hardware_read,
        "diagnostics": _diagnostics,
        "preflight": _preflight,
        "unit_tests": _unit_tests,
        "simulator_view": _simulator_view,
    }


class LocalServer:
    # Create one private, sequential IPC listener with bounded request sizes.
    def __init__(self, control, incoming, run_worker=None, sms_only=False):
        self.control, self.incoming = control, incoming
        self.stop = threading.Event()
        self.sms_only = sms_only
        self.path = Path(socket_path(control.engine.c, sms_only))
        self.path.unlink(missing_ok=True)
        self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        bound = False
        try:
            self.server.bind(str(self.path))
            bound = True
            os.chmod(self.path, 0o600)
            self.server.listen(5)
            self.server.settimeout(0.2)
            name = "sms-hook-ipc" if sms_only else "monitor-admin"
            target, args = (self.run, ()) if run_worker is None else (run_worker, (name, self.run))
            self.thread = threading.Thread(target=target, args=args, name=name, daemon=True)
            self.thread.start()
        except BaseException:
            self.server.close()
            if bound:
                self.path.unlink(missing_ok=True)
            raise

    # Process local requests without blocking panel acquisition or the SMS sender.
    def run(self):
        self.serve()

    # Serve requests until the listening socket closes.
    def serve(self):
        while not self.stop.is_set():
            try:
                connection, _ = self.server.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            # Each listener owns one stall slot, armed only while a request is handled.
            from core.stall_watch import ADMIN_REQUESTS, HOOK_REQUESTS

            watch = getattr(self.control.engine, "deadlines", None)
            slot = HOOK_REQUESTS if self.sms_only else ADMIN_REQUESTS
            if watch is not None:
                watch.arm(slot)
            try:
                self.respond(connection)
            finally:
                if watch is not None:
                    watch.finish(slot)

    # Read one bounded request, handle it and reply on the same connection.
    def respond(self, connection):
        with connection:
            connection.settimeout(2)
            try:
                body = b""
                while b"\n" not in body:
                    part = connection.recv(4096)
                    if not part or len(body) + len(part) > REQUEST_LIMIT:
                        raise ValueError("Invalid local request size")
                    body += part
                payload = json.loads(body.split(b"\n", 1)[0])
                if len(body) > REQUEST_LIMIT:
                    raise ValueError("Request exceeds normal size limit")
                if self.stop.is_set():
                    raise ValueError("Monitor is stopping")
                action = payload.get("action")
                if self.sms_only and action != "incoming_sms":
                    raise ValueError("Only incoming SMS is accepted here")
                if action == "incoming_sms":
                    if not self.sms_only and capable(self.control.engine.c, "separate_sms_hook"):
                        raise ValueError("Use the dedicated incoming SMS endpoint")
                    data = payload["data"]
                    future = self.incoming.submit(data["sender"], data["message"])
                    result = {"accepted": True}
                    if data.get("wait_reply") and capable(
                        self.control.engine.c, "synchronous_replies"
                    ):
                        from concurrent.futures import TimeoutError

                        try:
                            result["reply"] = future.result(timeout=1)
                        except TimeoutError:
                            pass  # Accepted work remains in the shared incoming queue.
                else:
                    result = self.control.handle(
                        payload.get("action"), payload.get("data"), payload.get("token")
                    )
            except Exception as exc:
                result = {"error": str(exc)[:1024]}
            try:
                connection.sendall(json.dumps(result).encode() + b"\n")
            except OSError:
                pass

    # Close admission immediately; waiting for active work is a separate step.
    def stop_accepting(self):
        self.stop.set()
        self.server.close()

    # Join the listener before releasing the socket name.
    def close(self, timeout=3):
        self.stop_accepting()
        self.thread.join(timeout=timeout)
        if self.thread.is_alive():
            return False
        self.path.unlink(missing_ok=True)
        return True
