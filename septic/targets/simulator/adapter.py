"""Simulator boundary: artificial inputs, artificial SMS, development browser UI.

Lifecycle, Linux storage, queues, scheduling and command policy are shared with
future hardware. Keep simulation conveniences here, never in the shared service.
An Advantech adapter will replace these functions without copying that service.
"""

import json
import os
import threading
from targets.simulator.http_server import BoundedHTTPServer
from pathlib import Path
from typing import TYPE_CHECKING, Optional

# The firmware receive rule is shared in core/sms_receive.py; simulator modules use these names.
from core.service_lifecycle import (
    HEALTH_REPORT,
    HOST_HEALTH_REPORT,
    RECOVERY_REQUEST,
    PROGRESS_STOPPED,
    MonitorExit,
    PLAN_CHECK_SECONDS,
    exit_request,
    restart_delays,
)
from core.sms_receive import (
    prepare as prepare_incoming_sms,
    receive_settings as sms_receive_settings,
)

if TYPE_CHECKING:
    # Station inherits from SimulatorHost below, so importing it at runtime would create a cycle.
    from targets.simulator.interactive_pair import Station


# Keep host-specific mechanisms in the simulator, never the monitoring algorithms.
def create_storage():
    if os.name == "nt":
        from targets.simulator.windows import storage
    else:
        from core import linux_storage as storage
    return storage


SMS_MODE = "TEST_ONLY"
BOOT_SECONDS = 60


# Model the physical timer independently of the simulated router's boot interval.
def off_seconds(config):
    duration = config.get("simulator_power_off_seconds", 10)
    if type(duration) is not int or not 1 <= duration <= 3600:
        raise ValueError("simulator_power_off_seconds must be an integer from 1 through 3600")
    return duration


# Optional hooks this adapter provides (core/target_protocol.py).
HOOKS = frozenset(
    {
        "create_storage",
        "create_transport",
        "create_clock",
        "system_observations",
        "run_host",
        "simulator_view",
    }
)
CAPABILITIES = frozenset({"simulated_equipment", "synchronous_replies"})
IN_PROCESS: dict[str, "Station"] = {}
PAIR_CLOCK = None
# Each queued part keeps its transport, due time, recipient, wire text and corruption flag.
_DELAYED: list[tuple["Transport", float, str, str, bool]] = []
_DELAY_LOCK = threading.RLock()


# Deliver due simulated SMS parts without sleeping or changing the installed sender.
def deliver_due() -> bool:
    ready = []
    with _DELAY_LOCK:
        for item in list(_DELAYED):
            transport, due, recipient, wire, damaged = item
            if create_clock(transport.config).monotonic() >= due:
                _DELAYED.remove(item)
                ready.append(item)
    for transport, _due, recipient, wire, damaged in ready:
        try:
            transport.deliver(recipient, wire, damaged, count=False)
        except Exception:
            pass  # The delivery boundary recorded the failed arrival; no extra SMS attempt.
    return bool(ready)


# Reuse the existing simulator HTTP thread to service standalone-process delayed parts.
class SimulatorServer(BoundedHTTPServer):
    def service_actions(self) -> None:
        """Expire HTTP connections and deliver due simulated SMS on the existing loop."""
        super().service_actions()
        deliver_due()


# A successful local simulation, never a carrier delivery receipt.
def send(recipient, message, timestamp):
    """A successful local simulation, never a carrier delivery receipt."""
    return "TEST_ONLY"


# Update boot-scoped simulated whole-device SMS counters using RAM storage only.
def sms_traffic(path, sent=0, received=0):
    from core.storage import lock_file, write_text_report
    from core.system_information import read_small
    from pathlib import Path

    if not all(type(n) is int and 0 <= n <= 1000000 for n in (sent, received)):
        raise ValueError("Traffic increments must be integers from 0 to 1000000")
    with lock_file(str(path) + ".lock"):
        record = json.loads(read_small(path, 1024))
        record["sent"] += sent
        record["received"] += received
        write_text_report(Path(path), json.dumps(record), 1024)
    return record


# Model service at the modem boundary, independently of septic readings or partner-only loss.
def cellular_available(config):
    from pathlib import Path

    return not (Path(config["volatile_directory"]) / "cellular-unavailable").exists()


# Keep the injected carrier failure in simulator RAM, never product configuration.
def set_cellular_available(config, available):
    from pathlib import Path

    if type(available) is not bool:
        raise ValueError("Cellular state must be true or false")
    path = Path(config["volatile_directory"]) / "cellular-unavailable"
    if available:
        path.unlink(missing_ok=True)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    return {"cellular_available": available}


# Read the simulated access-point state independently of cellular service.
def wifi_available(config):
    return not (Path(config["volatile_directory"]) / "wifi-unavailable").exists()


# Change only the simulator access point; preserve cellular transport.
def set_wifi_available(config, available):
    if type(available) is not bool:
        raise ValueError("Wi-Fi state must be true or false")
    path = Path(config["volatile_directory"]) / "wifi-unavailable"
    if available:
        path.unlink(missing_ok=True)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    return {"wifi_available": available}


class Transport:
    SMS_MODE = SMS_MODE

    # Bind the same diagnostic fixture to simulated transport and device observations.
    def __init__(self, config, rng=None):
        import random

        self.config = config
        self.rng = rng or random.Random()

    # Count actual shared-pipeline SMS parts; injected failures exercise normal retries.
    def send(self, recipient: str, message: str, timestamp: float) -> str:
        from core.system_information import read_small
        from pathlib import Path

        fixture = self.config.get(
            "diagnostic_fixture_file",
            str(Path(self.config["volatile_directory"]) / "diagnostic-overrides.json"),
        )
        if fixture and Path(fixture).exists():
            data = json.loads(read_small(fixture, 16384))
            if data.get("sms_send_error"):
                raise RuntimeError(str(data["sms_send_error"])[:512])
        if not cellular_available(self.config):
            raise RuntimeError("Cellular service unavailable")
        station = IN_PROCESS.get(self.config.get("station_number"))
        if station is not None:
            station.device_counts["sent"] += 1
            if recipient not in (
                self.config.get("station_number"),
                self.config.get("simulator_peer_number"),
                self.config.get("partner", {}).get("number"),
            ):
                station.device_counts["phones"] = station.device_counts.get("phones", 0) + 1
        path = os.environ.get("SEPTIC_SIMULATOR_SMS_STATS")
        if path:
            sms_traffic(path, sent=1)
        partner = self.config.get("partner", {})
        from core.subscriptions import phone_number

        peer_number = self.config.get("simulator_peer_number") or partner.get("number")
        if self.config.get("station_number") and phone_number(recipient) == phone_number(
            self.config["station_number"]
        ):
            incoming = prepare_incoming_sms(message, self.config)["message"]
            if station is not None:
                station.submit(self.config["station_number"], incoming)
            else:
                from urllib.request import Request, urlopen

                port = self.config.get("web", {}).get("port", 8088)
                payload = json.dumps(
                    {"sender": self.config["station_number"], "message": incoming}
                ).encode()
                request = Request(
                    f"http://127.0.0.1:{port}/api/sms/message",
                    data=payload,
                    headers={"Content-Type": "application/json"},
                )
                with urlopen(request, timeout=3) as response:
                    if response.status not in (200, 202):
                        raise RuntimeError("Loopback text was not accepted")
            return "TEST_ONLY"
        if (
            peer_number
            and phone_number(recipient) == phone_number(peer_number)
            or partner.get("number")
            and phone_number(recipient) == phone_number(partner["number"])
        ):
            from targets.simulator.exchange_view import (
                direction_settings,
                observe_packet,
                corrupt_text,
            )

            conditions = direction_settings(self.config)
            damaged = conditions["corrupt"] and self.rng.random() * 100 < conditions["percent"]
            state = "blocked" if conditions["blocked"] else "corrupted" if damaged else "working"
            if state == "blocked":
                observe_packet(self.config, recipient, message, "Blocked")
                return "TEST_ONLY"  # Accepted by modem, silently lost before the peer.
            wire = message
            if state == "corrupted":
                wire = corrupt_text(message)
            delayed = (
                conditions["delay_seconds"] > 0 and self.rng.random() * 100 < conditions["percent"]
            )
            if delayed:
                with _DELAY_LOCK:
                    if len(_DELAYED) >= 1000:
                        raise RuntimeError("Simulated delayed-part queue is full")
                    _DELAYED.append(
                        (
                            self,
                            create_clock(self.config).monotonic() + conditions["delay_seconds"],
                            recipient,
                            wire,
                            damaged,
                        )
                    )
                observe_packet(self.config, recipient, wire, "Delayed")
                return "TEST_ONLY"
            self.deliver(recipient, wire, damaged)

        else:
            from targets.simulator.exchange_view import traffic

            traffic(self.config, increment=True, phones=True)
        return "TEST_ONLY"

    # Deliver the accepted wire copy with receiver availability checked at arrival.
    def deliver(self, recipient: str, wire: str, damaged: bool, count: bool = True) -> str | None:
        from urllib.request import Request, urlopen
        from targets.simulator.exchange_view import observe_packet, traffic

        try:
            if PAIR_CLOCK is not None:
                peer = IN_PROCESS.get(recipient)
                if peer is None or not peer.installed:
                    observe_packet(
                        self.config,
                        recipient,
                        wire,
                        "Undelivered",
                        "Recipient monitor was removed",
                        count=count,
                    )
                    return "TEST_ONLY"
                if not cellular_available(peer.c):
                    observe_packet(
                        self.config,
                        recipient,
                        wire,
                        "Undelivered",
                        "Recipient cellular service unavailable",
                        count=count,
                    )
                    return "TEST_ONLY"
                peer.submit(
                    self.config["station_number"], prepare_incoming_sms(wire, peer.c)["message"]
                )
                traffic(peer.c, received=True, increment=True)
                observe_packet(
                    self.config, recipient, wire, "Corrupted" if damaged else "Sent", count=count
                )
                return "TEST_ONLY"
            link_file = Path(self.config["volatile_directory"]) / "simulated-link-down"
            if link_file.exists():
                raise RuntimeError("Simulated interstation link unavailable")
            port = self.config.get("simulator_partner_port")
            if not port:
                raise RuntimeError("Partner simulator endpoint is not configured")
            payload = json.dumps(
                {"sender": self.config["station_number"], "message": wire}
            ).encode()
            request = Request(
                "http://127.0.0.1:%d/api/sms/message" % port,
                data=payload,
                headers={"Content-Type": "application/json"},
            )
            with urlopen(request, timeout=3) as response:
                if response.status not in (200, 202):
                    raise RuntimeError("Partner simulator did not accept text")
        except Exception as exc:
            observe_packet(self.config, recipient, wire, "Send failed", str(exc)[:160], count=count)
            raise
        observe_packet(
            self.config, recipient, wire, "Corrupted" if damaged else "Sent", count=count
        )
        return None  # The standalone HTTP path has no in-process result.


# Share transport queue/retry behavior while keeping simulator mechanics in this adapter.
def create_transport(config):
    return Transport(config)


# Model the physical low-level float in the UI, but do not claim we read it.
def monitored_simulation_record(record):
    """Model the physical low-level float in the UI, but do not claim we read it."""
    if isinstance(record, dict) and isinstance(record.get("inputs"), dict):
        return {
            **record,
            "inputs": {
                key: value
                for key, value in record["inputs"].items()
                if key != "redundant_off_float"
            },
        }
    return record


# Read the target’s configured input source.
def read_inputs(config: dict) -> dict:
    deliver_due()
    if config["mode"] != "simulation":
        raise ValueError("unsupported simulator reader mode")
    with open(config["input_file"]) as stream:
        source = json.load(stream)
        if config.get("panel_profile") == "sand_filter" and isinstance(source.get("inputs"), dict):
            from core.sand_filter_logic import INPUTS

            physical = source["inputs"]
            record = {**source, "inputs": {key: physical[key] for key in INPUTS if key in physical}}
        else:
            record = monitored_simulation_record(source)
        return record


# Model only the reset action; the production policy decides if a full reboot is permitted.
def automatic_recovery(config, reason, annual_year=None):
    from core.service_control import authorize_recovery

    try:
        return authorize_recovery(config, reason, annual_year=annual_year)
    except (OSError, ValueError, RuntimeError):
        return False


# Supply normalized simulated device observations to the shared diagnostic rules.
def system_observations(config: dict, observation: dict) -> dict:
    from pathlib import Path
    import time
    from core.system_information import read_small

    result = dict(observation)
    boot = os.environ.get("SEPTIC_SIMULATOR_BOOT_MONO")
    if boot:
        result["device_uptime_seconds"] = max(0, time.monotonic() - float(boot))
        result["boot_id"] = "simulated-power-" + boot
    result["sms_totals"] = {
        "scope": "unavailable",
        "reason": "No device-wide traffic source configured",
    }
    path = os.environ.get("SEPTIC_SIMULATOR_SMS_STATS")
    if path and Path(path).exists():
        counts = json.loads(read_small(path, 1024))
        if counts.get("boot_id") == result.get("boot_id"):
            result["sms_totals"] = {
                **counts,
                "scope": "all_device_since_boot",
                "unit": "SMS parts per recipient",
                "source": "simulated whole-device traffic",
            }
    station = IN_PROCESS.get(config.get("station_number", ""))
    if station is not None:
        result["boot_id"] = "simulated-power-" + str(station.started_at)
        result["device_uptime_seconds"] = max(0, station.clock.monotonic() - station.started_at)
        result["sms_totals"] = {
            **station.device_counts,
            "scope": "all_device_since_boot",
            "unit": "SMS parts per recipient",
            "source": "simulated whole-device traffic",
        }
    result["cellular"] = {"registered": None, "source": "simulator; no actual cellular connection"}
    result["clock"] = {
        "verified": None,
        "reason": "Hardware clock behavior cannot be verified in simulation",
    }
    source = config.get(
        "diagnostic_fixture_file",
        str(Path(config["volatile_directory"]) / "diagnostic-overrides.json"),
    )
    if source and Path(source).exists():
        overrides = json.loads(read_small(source, 16384))
        if not isinstance(overrides, dict):
            raise ValueError("Diagnostic overrides must be an object")
        result.update(overrides)
        result["source"] = "Simulated diagnostic overrides over Linux host observations"
    if not cellular_available(config):
        result["cellular"] = {"registered": False, "source": "Simulated cellular outage"}
    return result


# Expose the bounded TEST_ONLY message ring to a simulated handset.
def engine_phone_snapshot(self):
    """Expose the bounded TEST_ONLY message ring to a simulated handset.

    No delivery is inferred: this is a local view of generated notifications,
    not a carrier receipt. A session identifier lets browsers discard old
    outgoing bubbles and clear-screen cursors after monitor restart.
    """
    with self.lock:
        return {
            "session_id": self.s["session_started"],
            "sms_mode": "TEST_ONLY",
            "system_name": self.c.get("system_name", "Septic System Monitor"),
            "partner_name": self.c.get("partner", {}).get("name"),
            "partner_port": self.c.get("simulator_partner_port"),
            "station_number": self.c.get("station_number"),
            "recipients": self.subscriptions.cached_recipients(),
            "subscribers": self.subscriptions.cached_recipients(),
            "subscriber_names": {
                n: r["name"] for n, r in self.subscriptions.cached_records().items()
            },
            "messages": [
                m
                for m in self.recent("outbox")
                if m["status"] == "TEST_ONLY" and m.get("kind") != "partner"
            ],
            "capacity": self.outbox.maxlen,
            "discarded": self.dropped["test_messages"],
        }


# Export the bounded presentation records only at the simulator boundary.
def simulator_view(engine, data):
    seen = data.get("seen", [])
    if not isinstance(seen, list) or len(seen) > 1000:
        raise ValueError("Invalid simulator message cursor")
    phone = engine_phone_snapshot(engine)
    return {
        "phone": {
            **phone,
            "messages": [m for m in reversed(phone["messages"]) if m["id"] not in seen][:8],
        },
        "events": engine.recent("events")[:20],
    }


# Read a host's retained handset view or a directly hosted engine.
def phone_snapshot(host):
    return host.phone_snapshot() if hasattr(host, "phone_snapshot") else engine_phone_snapshot(host)


# Attach a browser to the shared incoming handoff and delivered-message ring.
def start(engine, incoming, run_worker=None):
    """Attach a browser to the shared incoming handoff and delivered-message ring.

    Import the HTTP implementation only when this target actually starts. A
    packaged hardware installation will not need the web server or its assets.
    The simulator's own web server is not a monitor worker, so run_worker is unused.
    """
    if os.environ.get("SEPTIC_SIMULATOR_HOSTED"):
        return lambda timeout=3: True
    from targets.simulator.web_server import handler

    config = engine.c
    sms_receive_settings(config)  # Reject misspelled profiles before serving requests.
    source = config["reader"]["input_file"] if config["reader"]["mode"] == "simulation" else None
    if source:
        from targets.simulator.simulate import ensure_input_file

        ensure_input_file(source, config.get("panel_profile", "lakeside"))
    server = SimulatorServer(
        (config["web"]["host"], config["web"]["port"]), handler(engine, source, incoming)
    )
    stopped = threading.Event()
    server.timeout = 0.2

    def serve():
        while not stopped.is_set():
            server.handle_request()
            server.service_actions()

    thread = threading.Thread(target=serve, name="simulator-web", daemon=True)
    thread.start()
    print(
        "Web: http://%s:%s | SMS TEST ONLY" % (config["web"]["host"], config["web"]["port"]),
        flush=True,
    )

    # Stop and release the target’s local services.
    def close(timeout=3):
        import time

        stopped.set()
        deadline = time.monotonic() + timeout
        thread.join(timeout=timeout)
        server.drain_seconds = max(0.0, deadline - time.monotonic())
        server.server_close()
        return not thread.is_alive()

    return close


# A new full host starts clean; individual virtual monitor reboots never call this.
def reset_link(config):
    folder = Path(config["volatile_directory"]).resolve()
    for name in ("exchange-conditions.json", "simulated-link-down", "cellular-unavailable"):
        (folder / name).unlink(missing_ok=True)
    with _DELAY_LOCK:
        _DELAYED[:] = [
            item
            for item in _DELAYED
            if Path(item[0].config["volatile_directory"]).resolve() != folder
        ]


class SimulatorHost:
    # Keep simulated equipment/browser state outside the powered monitor child.
    def __init__(self, config_path, config: dict | None = None):
        from core.configuration import load
        from pathlib import Path
        import time
        from collections import deque

        self.path = Path(config_path).resolve()
        self.c = load(self.path) if config is None else config
        reset_link(self.c)
        self.physical_profile = self.c.get("panel_profile", "lakeside")
        self.status_path = Path(self.c["volatile_directory"]) / "status.txt"
        self.source = self.c["reader"].get("input_file")
        if self.source:
            from targets.simulator.simulate import ensure_input_file

            ensure_input_file(self.source, self.physical_profile)
        self.sms_stats_path = Path(self.c["volatile_directory"]) / "simulated-device-sms.json"
        self.child = None
        self.started_at = time.time()
        self.phone_session = self.started_at
        self.messages: deque[dict] = deque(maxlen=self.c["retention"]["test_messages"])
        self.message_id = 0
        self.seen: set[int] = set()
        self.child_session = None
        self.state = None
        self.events: list[dict] = []
        self.phone_info: dict = {}
        self.view_at = 0
        self.progress_at = 0
        self.lock = threading.RLock()
        self.power_lock = threading.RLock()
        self.next_start = 0.0
        self.restart_delay = 1
        self.next_plan_check = 0.0
        self.device_boot_mono = None

    # Publish host liveness separately from the powered monitor child's health file.
    def publish_health(self):
        import time
        from pathlib import Path
        from core.storage import write_text_report

        write_text_report(
            Path(self.c["volatile_directory"]) / HOST_HEALTH_REPORT,
            json.dumps({"monotonic": time.monotonic()}),
            256,
        )

    # Read monitor breaker independently of Modbus/communication fault simulation.
    def position(self):
        if not self.source:
            return "ON"
        with open(self.source) as stream:
            record = json.load(stream)
        return record.get("monitor_breaker", "ON")

    # Forward only to a live powered child through its existing private IPC.
    def admin(self, action, data=None, csrf=None):
        from core.administration import request

        child = self.child
        if not child or child.poll() is not None or self.position() == "OFF":
            raise ValueError(
                "Monitor is powered OFF or starting. Restore monitor power and wait for startup"
            )
        if csrf is None:
            from pathlib import Path

            csrf = (Path(self.c["volatile_directory"]) / "admin-token").read_text().strip()
            if not csrf:
                raise ValueError("Monitor is still starting")
        return request(self.c, action, data, csrf)

    # Keep browser changes token-protected; show a clear unavailable state while OFF.
    def web_admin(self, action, data=None, csrf=None):
        if action == "lifecycle":
            if data != {"operation": "restart"}:
                raise ValueError("Only monitoring restart is supported here")
            self.admin("diagnostics", {}, csrf if csrf is not None else "")
            with self.power_lock:
                self.cut_power(power_removed=False)
                self.next_start = 0
                self.tick()
            return {"passed": True, "report": "Monitoring restarted"}
        if action == "diagnostics" and (not self.child or self.position() == "OFF"):
            from core.system_information import offline_report

            if os.name == "nt":
                from targets.simulator.windows.runtime import observations

                return offline_report(self.c, collector=observations)
            return offline_report(self.c)
        if action != "state":
            result = self.admin(action, data, csrf if csrf is not None else "")
            return result
        try:
            return self.admin("state")
        except (OSError, ValueError):
            from core.configuration import editable_settings
            from core.setup_status import progress

            off = self.position() == "OFF"
            state = {
                "quality": "off" if off else "unknown",
                "inputs": None,
                "system_name": self.c.get("system_name"),
                "alarms": {},
                "panel": {},
            }
            return {
                "status": state,
                "status_text": (
                    "Monitor power is OFF. Restore monitor power on the simulator."
                    if off
                    else "Monitor is starting. Waiting for fresh readings."
                ),
                "software_version": __import__(
                    "core.software_version", fromlist=["VERSION"]
                ).VERSION,
                "settings": editable_settings(self.c),
                "setup": progress(self.c),
                "token": "",
                "actual_inputs": None,
                "mode": "OFF" if off else None,
                "subscribers": {},
            }

    # Submit incoming SMS to the same shared queue used on hardware.
    def submit(self, sender, message):
        from concurrent.futures import Future

        if not self.child or self.child.poll() is not None or self.position() == "OFF":
            raise ValueError("Monitor is powered OFF or starting")
        sms_traffic(self.sms_stats_path, received=1)
        reply = self.admin(
            "incoming_sms", {"sender": sender, "message": message, "wait_reply": True}
        )
        future = Future()
        if "reply" in reply:
            future.set_result(reply["reply"])
        return future

    # Disconnect just interstation traffic while preserving homeowner text delivery.
    def set_link_available(self, available):
        from pathlib import Path

        if type(available) is not bool:
            raise ValueError("Choose link available or unavailable")
        path = Path(self.c["volatile_directory"]) / "simulated-link-down"
        if available:
            path.unlink(missing_ok=True)
        else:
            path.touch()
        return {"link_available": available}

    # Inject outside-monitor traffic into the same simulated device-wide counter source.
    def outside_traffic(self, data):
        if not isinstance(data, dict) or set(data) - {"sent", "received"}:
            raise ValueError("Supply sent and received traffic increments")
        if not self.child or self.position() == "OFF":
            raise ValueError("Monitor is powered OFF")
        return sms_traffic(self.sms_stats_path, data.get("sent", 0), data.get("received", 0))

    # Replace normalized metric observations; shared collection and rules still run first.
    def diagnostic_scenario(self, name):
        from core.storage import write_text_report
        from pathlib import Path

        scenarios = {
            "reset": {},
            "low_storage": {"storage": {"free_bytes": 1024, "total_bytes": 1048576}},
            "low_memory": {"ram": {"available_bytes": 1024, "total_bytes": 1048576}},
            "cellular_lost": {"cellular": {"registered": False}},
            "sms_failure": {"sms_send_error": "Simulated cellular sending failure"},
            "hot": {"temperature_c": 75},
            "malformed": {"storage": "invalid", "ram": None, "cpu_ticks": {"busy": "bad"}},
        }
        if not isinstance(name, str) or name not in scenarios:
            raise ValueError("Choose a documented diagnostic scenario")
        path = Path(
            self.c.get(
                "diagnostic_fixture_file",
                str(Path(self.c["volatile_directory"]) / "diagnostic-overrides.json"),
            )
        )
        write_text_report(path, json.dumps(scenarios[name]), 16384)
        return {
            "scenario": name,
            "note": "Allow up to 15 seconds for the shared diagnostic collector",
        }

    # Describe the injected observation instead of inferring faults from monitor judgments.
    def selected_fault(self, record):
        from pathlib import Path

        if record.get("ok") is False:
            return "input_module"
        path = Path(
            self.c.get(
                "diagnostic_fixture_file",
                str(Path(self.c["volatile_directory"]) / "diagnostic-overrides.json"),
            )
        )
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            return "reset"
        for key, name in (
            ("sms_send_error", "sms_failure"),
            ("temperature_c", "hot"),
            ("cpu_ticks", "malformed"),
            ("storage", "low_storage"),
            ("ram", "low_memory"),
        ):
            if key in data:
                return name
        return "reset"

    # Resolve phone names using the running monitor's shared subscription implementation.
    def resolve_phone(self, value):
        return self.admin("resolve_phone", {"value": value})["number"]

    # Expose cached readings without presenting old readings as current while OFF.
    def snapshot(self):
        import copy

        with self.lock:
            child = self.child
            if child and child.poll() is None and self.position() != "OFF" and self.state:
                state = copy.deepcopy(self.state["status"])
                import time

                if (
                    state.get("quality") == "good"
                    and time.monotonic() - self.view_at > self.c["status_max_age_seconds"]
                ):
                    state["quality"] = "stale"
                return state
        return {
            "quality": "off" if self.position() == "OFF" else "unknown",
            "inputs": None,
            "system_name": self.c.get("system_name"),
            "alarms": {},
            "panel": {},
        }

    # Keep texts already received by simulated phones across monitor power cuts.
    def phone_snapshot(self):
        import copy

        with self.lock:
            phone = copy.deepcopy(self.phone_info)
            phone.update(
                session_id=self.phone_session,
                system_name=self.c.get("system_name"),
                sms_mode="TEST_ONLY",
                messages=list(reversed(copy.deepcopy(self.messages))),
                capacity=self.messages.maxlen,
                discarded=max(0, self.message_id - self.messages.maxlen),
                monitor_powered=self.position() != "OFF",
            )
            phone.setdefault("subscribers", [])
            phone.setdefault("subscriber_names", {})
            return phone

    # Return bounded simulator-side diagnostic copies.
    def recent(self, name):
        import copy

        with self.lock:
            return copy.deepcopy(self.events if name == "events" else list(reversed(self.messages)))

    # Remove monitor power without shutdown hooks, checkpointing or ending SMS.
    def cut_power(self, power_removed=True):
        with self.power_lock:
            return self._cut_power(power_removed)

    # Terminate only the owned monitor group; never invoke graceful shutdown writes.
    def _cut_power(self, power_removed):
        import signal
        from pathlib import Path

        if self.child and self.child.poll() is None:
            os.killpg(self.child.pid, signal.SIGKILL)
            self.child.wait(timeout=5)
        # Retire the cached view atomically after the process wait, in power -> state order.
        with self.lock:
            self.child = None
            self.state = None
            self.events = []
            self.seen.clear()
        if power_removed:
            self.device_boot_mono = None
        # Never serve a pre-cut status file as a current report.
        for name in ("status.txt", HEALTH_REPORT, "admin.sock") + (
            ("admin-token", "diagnostic-baseline.json", "simulated-device-sms.json")
            if power_removed
            else ()
        ):
            (Path(self.c["volatile_directory"]) / name).unlink(missing_ok=True)

    # Apply a breaker change before acknowledging the browser button request.
    def set_position(self, position):
        from targets.simulator.simulate import simulation_action

        with self.power_lock:
            record = simulation_action(self.source, breaker=position)
            if position == "OFF":
                self.cut_power()
            else:
                self.tick()
            return record

    # Start/observe the shared monitor, retrying unexpected exits with capped backoff.
    def tick(self):
        with self.power_lock:
            return self._tick()

    def _restart_child(self, manual: bool, stalled: Optional[str], outage: float) -> None:
        """Apply process backoff separately from the simulated modem's boot interval."""
        import time

        reboot = manual or (stalled is not None and automatic_recovery(self.c, stalled))
        wait, self.restart_delay = restart_delays(
            self.restart_delay, time.monotonic() - self.started_at, stalled=bool(stalled)
        )
        self.cut_power(power_removed=reboot)
        self.next_start = time.monotonic() + (outage if reboot else wait)

    # Serialize child lifecycle changes from the host loop and rotary button requests.
    def _tick(self):
        import subprocess
        import sys
        import time
        from pathlib import Path
        from core.configuration import load

        outage = off_seconds(self.c) + BOOT_SECONDS
        position = self.position()
        if position == "OFF":
            if self.child:
                self.cut_power()
            return
        if self.child and self.child.poll() is not None:
            manual, stalled = exit_request(
                self.child.returncode, Path(self.c["volatile_directory"])
            )
            self._restart_child(manual, stalled, outage)
        if not self.child:
            # Linux binds parent death to the launching thread. Let the host loop
            # start children, even when a short-lived HTTP handler changes power.
            if threading.current_thread() is not threading.main_thread():
                return
            if time.monotonic() < self.next_start:
                return
            self.c = load(self.path)
            self.c["panel_profile"] = self.physical_profile
            if self.device_boot_mono is None:
                from core.storage import write_text_report

                self.device_boot_mono = time.monotonic()
                write_text_report(
                    self.sms_stats_path,
                    json.dumps(
                        {
                            "boot_id": "simulated-power-" + str(self.device_boot_mono),
                            "sent": 0,
                            "received": 0,
                        }
                    ),
                    1024,
                )
            for marker in (RECOVERY_REQUEST, HEALTH_REPORT):
                (Path(self.c["volatile_directory"]) / marker).unlink(missing_ok=True)
            self.next_plan_check = 0.0
            self.child = subprocess.Popen(
                [sys.executable, "-m", "core.monitor_service", "--config", str(self.path)],
                cwd=Path(__file__).resolve().parents[2],
                env={
                    **os.environ,
                    "SEPTIC_SIMULATOR_HOSTED": "1",
                    "SEPTIC_MONITOR_PARENT": str(os.getpid()),
                    "SEPTIC_SIMULATOR_BOOT_MONO": str(self.device_boot_mono),
                    "SEPTIC_SIMULATOR_SMS_STATS": str(self.sms_stats_path),
                },
                start_new_session=True,
            )
            self.started_at = self.progress_at = time.monotonic()
        from core.service_control import progress_since, reserve_plan
        from core.stall_watch import HEALTH_TIMEOUT_SECONDS

        # A busy administration socket must neither hide progress nor renew a stalled child.
        health = Path(self.c["volatile_directory"]) / HEALTH_REPORT
        self.progress_at, report = progress_since(health, self.progress_at)
        if time.monotonic() - self.progress_at > self.c.get(
            "health_timeout_seconds", HEALTH_TIMEOUT_SECONDS
        ):
            self._restart_child(False, PROGRESS_STOPPED, outage)
            return
        try:
            if (
                report
                and report.get("planned_recovery")
                and time.monotonic() >= self.next_plan_check
            ):
                self.next_plan_check = time.monotonic() + PLAN_CHECK_SECONDS
                if reserve_plan(
                    self.c,
                    health,
                    report,
                    lambda: self.position() == "OFF" or self.child.poll() is not None,
                ):
                    from core.service_control import live_plan

                    self.close()
                    reboot = live_plan(health, report)
                    self.cut_power(power_removed=reboot)
                    self.next_start = time.monotonic() + (outage if reboot else 0)
                    return
            self._refresh_view()
        except (OSError, ValueError):
            pass  # The last successful view ages independently of child progress.

    # The power lock serializes host ticks. Publish only a complete browser view.
    def _refresh_view(self):
        import time

        requested_at = time.monotonic()
        state = self.admin("state")
        session = state["status"]["session_started"]
        seen = list(self.seen) if session == self.child_session else []
        view = self.admin("simulator_view", {"seen": seen})
        with self.lock:
            if session != self.child_session:
                self.seen.clear()
                self.child_session = session
            for message in view["phone"]["messages"]:
                self.seen.add(message["id"])
                self.message_id += 1
                self.messages.append({**message, "id": self.message_id})
            # Child IDs are monotonic, but retries can complete out of order.
            # Retain only IDs still present in its bounded outbox horizon.
            self.seen = {
                n
                for n in self.seen
                if n > max(self.seen, default=0) - self.c["retention"]["test_messages"]
            }
            self.phone_info = {k: v for k, v in view["phone"].items() if k != "messages"}
            state["phone"] = view["phone"]
            self.state, self.events = state, view["events"]
            self.c["system_name"] = state["settings"]["system_name"]
            self.view_at = requested_at

    # Stop a powered child normally when the user exits the simulator itself.
    def close(self):
        if not self.power_lock.acquire(timeout=5):
            raise TimeoutError("Simulator power operation did not finish before shutdown")
        try:
            return self._close()
        finally:
            self.power_lock.release()

    # Finish an intentional simulator exit after all button requests have stopped.
    def _close(self):
        import signal
        import subprocess

        if self.child and self.child.poll() is None:
            from core.shutdown import CHILD_STOP_SECONDS

            os.killpg(self.child.pid, signal.SIGTERM)
            try:
                self.child.wait(timeout=CHILD_STOP_SECONDS)
            except subprocess.TimeoutExpired:
                self.cut_power()


# Host the simulator controls separately from the shared powered monitor process.
def run_host(config_path, config: dict):
    from core.shutdown import SignalStop
    from core.storage import require_ram_filesystem, lock_file
    from targets.simulator.web_server import handler

    runtime = require_ram_filesystem(config["volatile_directory"])
    from contextlib import ExitStack

    with lock_file(runtime / "simulator-host.lock", blocking=False), ExitStack() as cleanup:
        host = SimulatorHost(config_path, config)
        cleanup.callback(host.close)
        host.tick()
        server = SimulatorServer(
            (host.c["web"]["host"], host.c["web"]["port"]), handler(host, host.source, host)
        )
        cleanup.callback(server.server_close)
        thread = threading.Thread(target=server.serve_forever, name="simulator-web", daemon=True)
        thread.start()
        cleanup.callback(thread.join, 3)
        cleanup.callback(server.shutdown)
        stop = SignalStop().install()  # Handlers only set a flag (core.shutdown).
        print(
            f"Simulator: http://{config['web']['host']}:{server.server_port} | OFF–ON | SMS TEST ONLY",
            flush=True,
        )
        while not stop.is_set():
            host.tick()
            host.publish_health()
            stop.wait(0.2)


# Select the simulator clock without adding simulation branches to monitoring rules.
def create_clock(config):
    from targets.simulator.simulation_clock import SimulationClock

    return PAIR_CLOCK if PAIR_CLOCK is not None else SimulationClock(config)


# The simulator host restarts its monitor child; never reboot the developer's OS.
def reboot_router(config: dict) -> None:
    if config.get("target") != "simulator":
        raise ValueError("Simulator reboot requires simulator target")
    raise SystemExit(
        MonitorExit.MANUAL_REBOOT
    )  # Existing host owns the simulated modem's boot interval.
