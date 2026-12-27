"""Ubuntu development web server; not the router's production web integration."""

import csv
import io
import json
from concurrent.futures import TimeoutError
from pathlib import Path
from typing import BinaryIO
from http.server import BaseHTTPRequestHandler
from core.administration import request as admin_request, REQUEST_LIMIT
from targets.simulator import web_content
from targets.simulator.distribution import read_version
from targets.simulator.simulate import simulation_action

from targets.simulator.adapter import prepare_incoming_sms, sms_receive_settings, phone_snapshot
from targets.simulator.simulation_clock import view as simulation_clock_view, update_control
from targets.simulator.exchange_view import (
    local_view,
    grouped_history,
    set_direction,
    station_color,
    set_conditions,
    traffic,
    link_view,
)


DISTRIBUTION_VERSION = read_version()


# Read only the configured local simulator sibling, never a caller-supplied URL.
def sibling_view(engine, path, payload=None):
    from urllib.request import Request, urlopen

    port = engine.c.get("simulator_partner_port")
    if not isinstance(port, int) or not 1 <= port <= 65535:
        raise ValueError("Sibling simulator is not configured")
    data = json.dumps(payload).encode() if payload is not None else None
    req = Request(
        "http://127.0.0.1:%d%s" % (port, path),
        data=data,
        headers={"Content-Type": "application/json"},
    )
    with urlopen(req, timeout=1.5) as response:
        body = response.read(262145)
        if len(body) > 262144:
            raise ValueError("Sibling response is too large")
        return json.loads(body)


# Render the same packaged/source identity on every simulator host.
def distribution_label(page):
    return page.replace("<!-- simulator-version -->", " · Version " + str(DISTRIBUTION_VERSION))


# Combine handset archives without using subscriber or pairing state to route observations.
def combined_phone(engine, port):
    local = phone_snapshot(engine)
    local["station_number"] = engine.c.get("station_number", "")
    local["color"] = station_color(engine.c)
    local["installed"] = getattr(engine, "installed", True)
    other = None
    if hasattr(engine, "index"):
        peer = engine.session.active.stations[1 - engine.index]
        other = {
            **peer.phone_snapshot(),
            "station_number": peer.c.get("station_number", ""),
            "color": station_color(peer.c),
            "installed": peer.installed,
        }
    else:
        try:
            other = sibling_view(engine, "/api/local-phone")
        except (OSError, ValueError):
            pass
    messages = []
    monitors = []
    numbers = []
    names = {}
    administrators = {}
    views = [(port, local)]
    if other:
        views.append((engine.c["simulator_partner_port"], other))
    elif engine.c.get("simulator_peer_number"):
        monitors.append(
            {
                "number": engine.c.get("simulator_peer_number", ""),
                "port": engine.c.get("simulator_partner_port"),
                "name": engine.c.get("partner", {}).get("name", "Paired Monitor"),
                "color": "lake" if station_color(engine.c) == "sand" else "sand",
            }
        )
    for origin, view in views:
        if view.get("installed", True):
            monitors.append(
                {
                    "number": view.get("station_number", ""),
                    "port": origin,
                    "name": view.get("system_name", "Monitor"),
                    "color": view.get("color", "lake"),
                }
            )
            numbers.extend(view.get("recipients", view.get("subscribers", [])))
            names.update(view.get("subscriber_names", {}))
            administrators.update(view.get("subscriber_administrators", {}))
        for message in view.get("messages", []):
            messages.append(
                {
                    **message,
                    "id": str(origin)
                    + ":"
                    + str(view.get("session_id"))
                    + ":"
                    + str(message["id"]),
                    "sender_name": view.get("system_name", "Monitor"),
                    "sender_number": view.get("station_number", ""),
                    "color": view.get("color", "lake"),
                }
            )
    messages.sort(key=lambda m: (m["time"], m["id"]), reverse=True)
    return {
        **local,
        "messages": messages[:200],
        "recipients": list(dict.fromkeys(numbers)),
        "subscriber_names": names,
        "subscriber_administrators": administrators,
        "monitors": monitors,
        "capacity": min(200, sum(view.get("capacity", 100) for _, view in views)),
        "peer_available": other is not None,
    }


# Reject oversized bodies before reading from the socket. Every POST takes a JSON object.
def _read_post_object(stream: BinaryIO, length: int, limit: int) -> dict:
    if not 0 < length <= limit:
        raise ValueError("Invalid request size")
    request = json.loads(stream.read(length))
    if not isinstance(request, dict):
        raise ValueError("Expected a JSON object")
    return request


# Open the local station using the host's default browser on Windows, WSL or Linux.
def _open_simulator_browser(port: int) -> None:
    import os
    import shutil
    import subprocess

    url = "http://localhost:" + str(port) + "/simulator"
    powershell = shutil.which("powershell.exe")
    if powershell:
        script_path = Path(__file__).with_name("windows") / "open-browser.ps1"
        script = (
            str(script_path)
            if os.name == "nt"
            else subprocess.check_output(["wslpath", "-w", str(script_path)], text=True).strip()
        )
        command = [
            powershell,
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            script,
            "-Url",
            url,
        ]
    else:
        command = ["xdg-open", url]
    result = subprocess.run(command, capture_output=True, timeout=15)
    if result.returncode:
        raise ValueError("Default browser could not be opened")


# Update just the introduction flags in the simulator's optional preferences file.
def _remember_start(config: dict) -> None:
    preference = config.get("simulator_preferences_file")
    if not preference:
        return
    from core.storage import replace_durable

    path = Path(preference)
    try:
        value = json.loads(path.read_text())
    except (OSError, ValueError):
        value = {}
    value.update(seen=True, introduction_pending=False)
    replace_durable(path, json.dumps(value))


# Check the phone fields after removing the optional routing address.
def _validate_sms(path: str, request: dict) -> None:
    keys = {"sender"} if path == "/api/sms/status" else {"sender", "message"}
    message = request.get("message", "STATUS")
    if (
        set(request) != keys
        or not isinstance(request["sender"], str)
        or not isinstance(message, str)
        or len(message.encode("utf-8")) > 65536
    ):
        raise ValueError("Supply sender and text (simulator safety limit: 64 KiB)")


# Paired stations own their queues. Only a standalone receiver counts incoming peer traffic here.
def _submit_sms(target, session, incoming, sender: str, message: str):
    if session:
        return target.submit(sender, message)
    if incoming is None:
        raise ValueError("Incoming SMS service is not running")
    if sender in (target.c.get("simulator_peer_number"), target.c.get("partner", {}).get("number")):
        traffic(target.c, received=True, increment=True)
    return incoming.submit(sender, message)


# Pick the simulated panel belonging to this station, even when its monitor is off.
def _station_panel(physical, config):
    return physical.sand if config.get("panel_profile") == "sand_filter" else physical.lake


# Prefer the paired physical meter over the standalone station's alarm counters.
def _panel_alarm(engine) -> dict:
    from targets.simulator import adapter
    from targets.simulator.physical_system import display_interval

    meter = engine.snapshot().get("panel_alarm") or {}
    if engine.c.get("panel_profile") == "sand_filter":
        meter = getattr(engine, "high_meter", {"count": 0, "seconds": 0})

    clock = adapter.PAIR_CLOCK
    if clock is not None and clock.physical is not None:
        meter = dict(_station_panel(clock.physical, engine.c).alarm_meter)
    return {**meter, "duration": display_interval(meter.get("seconds", 0), abbreviated=True)}


# Overlay physical signals for an absent or powered-off monitor without changing the input file.
def _display_record(engine, record, clock) -> dict:
    monitor_offline = not getattr(engine, "installed", True) or (
        hasattr(engine, "position") and engine.position() == "OFF"
    )
    if monitor_offline and clock is not None and clock.physical is not None:
        state = simulation_clock_view(engine.c)
        if state.get("activity") or state.get("manual_physics"):
            panel = _station_panel(clock.physical, engine.c)
            inputs = {**record["inputs"], **clock.physical.signals(panel.prefix)}
            record = {**record, "inputs": inputs}

    # Loss of station power takes precedence over every individual signal.
    if getattr(engine, "station_power", True) is False:
        return {**record, "inputs": dict.fromkeys(record.get("inputs", {}), False)}
    return record


def _source():
    """Find the optional checkout connection without any network or workspace changes."""
    from targets.simulator import adapter

    return getattr(getattr(adapter.PAIR_CLOCK, "introduction", None), "input_source", None)


def _guard_plant(request: dict | None = None) -> None:
    """Defer edit ownership to the active input source if one was provided."""
    source = _source()
    if source:
        source.require_local(request)


def _simulator_page(path: str) -> str | None:
    """Keep optional input controls outside the distributed simulator pages."""
    page = web_content.simulator_page(path)
    source = _source()
    return source.extend_page(path, page) if source and page else page


# Assemble the station pane from one file read and the current simulator observations.
def _simulation_snapshot(engine, simulation_file) -> dict:
    from targets.simulator import adapter

    meter = _panel_alarm(engine)
    record = simulation_action(simulation_file)
    clock = adapter.PAIR_CLOCK
    record = _display_record(engine, record, clock)
    source = _source()
    if clock is not None and source:
        with clock.lock:
            if source.feed:
                record = source.feed.records().get(engine.c.get("panel_profile"), record)
    introduction = getattr(clock, "introduction", None)
    return {
        "selected_fault": engine.selected_fault(record)
        if hasattr(engine, "selected_fault")
        else "reset",
        "cellular_counts": getattr(engine, "device_counts", {}),
        "wifi_available": adapter.wifi_available(engine.c),
        "cellular_available": adapter.cellular_available(engine.c),
        "lifecycle": engine.lifecycle_state() if hasattr(engine, "lifecycle_state") else {},
        "installed": getattr(engine, "installed", True),
        "installation_controls": bool(introduction and introduction.temporary is None),
        "monitor_link": link_view()["available"],
        "setup_required": getattr(engine, "setup_required", False),
        "replacement_setup": bool(
            getattr(engine, "replacement", False)
            and (monitor := getattr(engine, "engine", None))
            and not monitor.station_link.active
        ),
        "enabled": True,
        "panel_profile": engine.c.get("panel_profile", "lakeside"),
        "system_name": engine.c.get("system_name"),
        "partner_port": engine.c.get("simulator_partner_port"),
        "color": station_color(engine.c),
        "record": record,
        "panel_alarm": meter,
        "traffic": traffic(engine.c),
    }


# Keep local history visible when the peer cannot supply its half of the exchange.
def _exchange_history(engine) -> dict:
    views = [local_view(engine)]
    try:
        views.append(sibling_view(engine, "/api/local-events"))
    except (OSError, ValueError):
        pass
    body = grouped_history(views)
    body["peer_available"] = len(views) == 2
    return body


# Read the same bounded report as the STATUS hook, including stale and unavailable labels.
def _status_text(engine) -> str:
    import time
    from core.volatile_status import read_status

    if hasattr(engine, "position") and engine.position() == "OFF":
        return "Monitor power is OFF. Current conditions are unavailable.\n"
    return read_status(
        engine.status_path,
        engine.c["status_max_age_seconds"],
        engine.c["status_max_bytes"],
        time.time(),
    )


# Let the CSV writer quote punctuation and line breaks in the bounded event history.
def _history_csv(engine) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(("id", "unix_time_utc", "kind", "detail"))
    writer.writerows((r["id"], r["time"], r["kind"], r["detail"]) for r in engine.recent("events"))
    return out.getvalue()


# GET status reads the latest snapshot. Only POST can request a fresh visitor check.
def _monitor_report(engine, path: str) -> tuple[str, str, int]:
    if path == "/api/status":
        return json.dumps(engine.snapshot()), "application/json", 200
    if path in ("/api/events", "/api/outbox"):
        name = "events" if path == "/api/events" else "outbox"
        return json.dumps(engine.recent(name)), "application/json", 200
    if path == "/status.txt":
        return _status_text(engine), "text/plain; charset=utf-8", 200
    if path == "/history.csv":
        return _history_csv(engine), "text/csv; charset=utf-8", 200
    return json.dumps({"error": "not found"}), "application/json", 404


# Build HTTP views with optional simulation-only input editing.
def handler(engine, simulation_file=None, incoming=None):
    """Build HTTP views with optional simulation-only input editing.

    Local development only: no authentication/TLS. SMS commands may edit subscriptions. Only a
    configured simulation file can be changed; production TCP mode has no write
    capability. Requests never query Modbus or change alarm rules.
    """
    from targets.simulator.service_access import ServiceAccess

    service_access = ServiceAccess()
    initial_simulation_file = simulation_file

    class Handler(BaseHTTPRequestHandler):
        # Suppress repetitive two-second browser access logs.
        def log_message(self, *args):
            """Suppress repetitive two-second browser access logs."""
            pass

        # Return an uncached response; callers JSON-encode data explicitly.
        def send_body(
            self,
            body,
            code=200,
            content_type="application/json",
            filename=None,
            cookie=None,
            location=None,
            inline=False,
        ):
            """Return an uncached response; callers JSON-encode data explicitly."""
            payload = body if isinstance(body, bytes) else body.encode()
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(payload)))
            if cookie:
                self.send_header("Set-Cookie", cookie)
            if location:
                self.send_header("Location", location)
            if filename:
                self.send_header(
                    "Content-Disposition",
                    ("inline" if inline else "attachment") + '; filename="' + filename + '"',
                )
            self.end_headers()
            try:
                self.wfile.write(payload)
            except (BrokenPipeError, ConnectionResetError):
                pass  # A closed browser is not a monitor fault.

        # Service practice uses a station cookie; desktop instrumentation APIs stay separate.
        def service_signed_in(self):
            owner = getattr(engine, "engine", engine)
            return service_access.signed_in(
                self.headers.get("Cookie"), self.server.server_port, owner
            )

        def do_POST(self):
            """Allow same-origin JSON simulation edits, never hardware writes.

            Check Host to prevent DNS rebinding and Origin to prevent cross-site
            browser writes. An absent Origin is allowed for local CLI/API tests.
            The web server intentionally provides no permissive CORS response.
            """
            # Use the same simulation source for the mode check and the edit.
            self._post_source = getattr(engine, "source", initial_simulation_file)
            route = self._POST_ROUTES.get(self.path)
            if route is None:
                return self.send_body(json.dumps({"error": "not found"}), 404)
            if self._post_source is None:
                return self.send_body(
                    json.dumps({"error": "Simulator disabled outside simulation mode"}), 403
                )
            hosts = {
                "localhost:%s" % self.server.server_port,
                "127.0.0.1:%s" % self.server.server_port,
            }
            host = self.headers.get("Host", "")
            if (
                host not in hosts
                or self.headers.get("Origin", "http://" + host) != "http://" + host
            ):
                return self.send_body(json.dumps({"error": "Local same-origin requests only"}), 403)
            if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                return self.send_body(json.dumps({"error": "Expected application/json"}), 415)
            limit, handle = route
            try:
                length = int(self.headers.get("Content-Length", "0"))
                request = _read_post_object(self.rfile, length, limit)
                return handle(self, request)
            except (ValueError, TypeError, OSError) as exc:
                self.send_body(json.dumps({"error": str(exc)}), 400)

        # Bind the practice session to this station and its current monitor.
        def _post_sign_in(self, request):
            if request != {}:
                raise ValueError("Invalid simulated sign-in")
            cookie = service_access.sign_in(
                self.server.server_port, getattr(engine, "engine", engine)
            )
            return self.send_body("{}", cookie=cookie)

        # A visitor can only invoke the action assigned to the URL, even with a custom payload.
        def _post_visitor(self, request):
            from core.web_pages import VISITOR_ACTIONS
            from targets.simulator.adapter import wifi_available

            if not wifi_available(engine.c):
                return self.send_body("{}", 503)
            action = VISITOR_ACTIONS[self.path]
            result = (
                engine.web_admin(action)
                if hasattr(engine, "admin")
                else admin_request(engine.c, action)
            )
            return self.send_body(json.dumps(result))

        # Service always needs sign-in. Desktop instrumentation cannot configure a monitor.
        def _post_admin(self, request):
            action = request.get("action")
            service = self.path == "/api/service"
            if service:
                allowed = self.service_signed_in()
            else:
                service_only = action == "configure_new_monitor" or str(action).startswith(
                    "monitor_"
                )
                allowed = not service_only
            if not allowed:
                return self.send_body(json.dumps({"error": "Service Sign-In is required"}), 403)

            data = request.get("data")
            token = request.get("token")
            if hasattr(engine, "admin"):
                result = engine.web_admin(action, data, token)
            else:
                result = admin_request(engine.c, action, data, token)

            # Configuration replaces the engine, so bind a new cookie only after it succeeds.
            if service and action == "configure_new_monitor":
                cookie = service_access.sign_in(self.server.server_port, engine.engine)
                return self.send_body(json.dumps(result), cookie=cookie)
            return self.send_body(json.dumps(result))

        # Pass Preview and tour controls to the current paired introduction.
        def _post_introduction(self, request):
            from targets.simulator.adapter import PAIR_CLOCK

            story = getattr(PAIR_CLOCK, "introduction", None)
            if story is None:
                raise ValueError("Introduction requires the paired simulator")
            return self.send_body(json.dumps(story.command(request)))

        # Installation changes apply to the station serving this request.
        def _post_installation(self, request):
            from targets.simulator.adapter import PAIR_CLOCK

            session = getattr(PAIR_CLOCK, "introduction", None)
            if session is None or not hasattr(engine, "index"):
                raise ValueError("Monitor installation requires the paired simulator")
            return self.send_body(json.dumps(session.change_installation(engine.index, request)))

        # Keep unrelated preferences when recording that the introduction was seen.
        def _post_start(self, request):
            if request != {"seen": True}:
                raise ValueError("Invalid start request")
            _remember_start(engine.c)
            return self.send_body("{}")

        # Send the reply before stopping the host that serves both stations.
        def _post_stop(self, request):
            from targets.simulator.adapter import PAIR_CLOCK

            if request != {}:
                raise ValueError("Invalid shutdown request")
            if PAIR_CLOCK is None or not hasattr(PAIR_CLOCK, "stop_simulator"):
                raise ValueError("Whole simulator shutdown requires the paired host")
            self.send_body(json.dumps({"stopped": True}))
            PAIR_CLOCK.stop_simulator()

        # Keep the pair from stepping between the settings write and the occupancy adjustment.
        def _post_virtual_system(self, request):
            from contextlib import nullcontext
            from targets.simulator.adapter import PAIR_CLOCK
            from targets.simulator.virtual_system import save_settings

            _guard_plant()
            with PAIR_CLOCK.lock if PAIR_CLOCK is not None else nullcontext():
                settings = save_settings(engine.c, request)
                state = simulation_clock_view(engine.c)
                occupied = min(state["occupied_homes"], int(settings["homes"]))
                update_control(engine.c, {"occupied_homes": occupied})
            return self.send_body(json.dumps({"saved": True}))

        # Browser launch ignores the payload so the caller cannot choose a command or URL.
        def _post_browser(self, request):
            _open_simulator_browser(self.server.server_port)
            return self.send_body(json.dumps({"opened": True}))

        # Match complete control requests before handing ordinary input edits to the editor.
        def _post_simulation(self, request):
            from targets.simulator.adapter import (
                PAIR_CLOCK,
                set_cellular_available,
                set_wifi_available,
            )

            _guard_plant(request)
            keys = set(request)
            if keys == {"simulation_actions"}:
                if PAIR_CLOCK is None or not hasattr(PAIR_CLOCK, "actions"):
                    raise ValueError("Actions require the paired simulator")
                return self.send_body(json.dumps(PAIR_CLOCK.actions(request["simulation_actions"])))
            if keys == {"reset_simulator"}:
                if (
                    request["reset_simulator"] is not True
                    or PAIR_CLOCK is None
                    or not hasattr(PAIR_CLOCK, "reset")
                ):
                    raise ValueError("Reset requires the paired simulator")
                return self.send_body(json.dumps(PAIR_CLOCK.reset()))
            if keys == {"wifi_available"}:
                return self.send_body(
                    json.dumps(set_wifi_available(engine.c, request["wifi_available"]))
                )
            if keys == {"cellular_available"}:
                result = set_cellular_available(engine.c, request["cellular_available"])
                if hasattr(engine, "diagnostic_at"):
                    engine.diagnostic_at = -1
                return self.send_body(json.dumps(result))
            return self._edit_simulation(request, self._post_source)

        # Include the current monitor link in the reply to a clock or occupancy change.
        def _post_control(self, request):
            _guard_plant()
            state = update_control(engine.c, request)
            return self.send_body(json.dumps({**state, "monitor_link": link_view()}))

        # Route a phone request once, then distinguish an unavailable monitor from a pending reply.
        def _post_sms(self, request):
            from targets.simulator.adapter import cellular_available

            session = engine.session if hasattr(engine, "index") else None
            destination = request.pop("destination", None)
            _validate_sms(self.path, request)
            target = engine
            if destination and destination != engine.c.get("station_number"):
                if destination != engine.c.get("simulator_peer_number"):
                    raise ValueError("Choose one of the two simulated monitor numbers")
                if not session:
                    return self.send_body(json.dumps(sibling_view(engine, self.path, request)))
                target = session.active.stations[1 - engine.index]

            if not getattr(target, "installed", True) or not cellular_available(target.c):
                return self.send_body(json.dumps({"status": "NOT_DELIVERED"}), 202)
            received = prepare_incoming_sms(request.get("message", "STATUS"), target.c)
            try:
                future = _submit_sms(
                    target, session, incoming, request["sender"], received["message"]
                )
                try:
                    reply = future.result(timeout=1)
                except TimeoutError:
                    return self.send_body(
                        json.dumps({"status": "QUEUED", "sms_receive": received}), 202
                    )
            except PermissionError as exc:
                return self.send_body(json.dumps({"error": str(exc)}), 403)
            return self.send_body(
                json.dumps({"status": "TEST_ONLY", "message": reply, "sms_receive": received})
            )

        # Only these exact paths accept POST. Each entry pairs a byte limit with a handler method.
        _POST_ROUTES = {
            "/api/service-sign-in": (4096, _post_sign_in),
            "/api/service": (REQUEST_LIMIT, _post_admin),
            "/api/admin": (REQUEST_LIMIT, _post_admin),
            "/api/visitor": (4096, _post_visitor),
            "/api/self-text": (4096, _post_visitor),
            "/api/status": (4096, _post_visitor),
            "/api/sms/status": (4096, _post_sms),
            "/api/sms/message": (262144, _post_sms),
            "/api/simulation": (4096, _post_simulation),
            "/api/simulation-control": (4096, _post_control),
            "/api/virtual-system": (16384, _post_virtual_system),
            "/api/introduction": (4096, _post_introduction),
            "/api/monitor-installation": (4096, _post_installation),
            "/api/simulator-start": (4096, _post_start),
            "/api/simulator-stop": (4096, _post_stop),
            "/api/open-browser": (4096, _post_browser),
        }

        # Dispatch simulation edits only after the local JSON and access checks.
        def _edit_simulation(self, request, simulation_file):
            if {"direction", "blocked", "corrupt", "delay_seconds", "percent"} == set(request):
                if request["direction"] == engine.c.get("station_number"):
                    return self.send_body(
                        json.dumps(
                            set_conditions(
                                engine.c,
                                request["blocked"],
                                request["corrupt"],
                                request["delay_seconds"],
                                request["percent"],
                            )
                        )
                    )
                if request["direction"] == engine.c.get("simulator_peer_number"):
                    return self.send_body(
                        json.dumps(sibling_view(engine, "/api/simulation", request))
                    )
                raise ValueError("Choose a configured direction")
            if set(request) == {"direction", "state"}:
                if request["state"] not in ("working", "blocked", "corrupted"):
                    raise ValueError("Choose Working, Blocked, or Corrupted")
                if request["direction"] == engine.c.get("station_number"):
                    return self.send_body(json.dumps(set_direction(engine.c, request["state"])))
                if request["direction"] == engine.c.get("simulator_peer_number"):
                    return self.send_body(
                        json.dumps(sibling_view(engine, "/api/simulation", request))
                    )
                raise ValueError("Choose one of the two monitor directions")
            if set(request) == {"link_available"} and hasattr(engine, "set_link_available"):
                return self.send_body(
                    json.dumps(engine.set_link_available(request["link_available"]))
                )
            if set(request) == {"lifecycle", "value"} and hasattr(engine, "lifecycle"):
                return self.send_body(
                    json.dumps(engine.lifecycle(request["lifecycle"], request["value"]))
                )
            if set(request) == {"watchdog_stall"} and hasattr(engine, "inject_watchdog_stall"):
                return self.send_body(
                    json.dumps(engine.inject_watchdog_stall(request["watchdog_stall"]))
                )
            if "level" in request and "tank" in request:
                tank = request.pop("tank")
                if tank not in ("lake", "sand"):
                    raise ValueError("Choose a station tank")
                local = "sand" if engine.c.get("panel_profile") == "sand_filter" else "lake"
                if tank != local:
                    return self.send_body(
                        json.dumps(sibling_view(engine, "/api/simulation", request))
                    )
            if set(request) in ({"level"}, {"level", "held"}):
                return self._set_tank_level(request, simulation_file)
            if set(request) == {"acquisition_fault"}:
                failed = request["acquisition_fault"]
                if type(failed) is not bool:
                    raise ValueError("Input failure must be true or false")
                from targets.simulator.adapter import PAIR_CLOCK
                from contextlib import nullcontext

                with PAIR_CLOCK.lock if PAIR_CLOCK is not None else nullcontext():
                    record = simulation_action(
                        simulation_file, scenario="fault" if failed else "normal"
                    )
                    if not failed and PAIR_CLOCK is not None and PAIR_CLOCK.physical is not None:
                        prefix = (
                            "sand" if engine.c.get("panel_profile") == "sand_filter" else "lake"
                        )
                        record = simulation_action(
                            simulation_file, updates=PAIR_CLOCK.physical.signals(prefix)
                        )
                return self.send_body(json.dumps(record))
            if set(request) == {"installed"} and hasattr(engine, "set_installed"):
                return self.send_body(json.dumps(engine.set_installed(request["installed"])))
            if set(request) == {"traffic"} and hasattr(engine, "outside_traffic"):
                return self.send_body(json.dumps(engine.outside_traffic(request["traffic"])))
            if set(request) == {"diagnostic_scenario"} and hasattr(engine, "diagnostic_scenario"):
                return self.send_body(
                    json.dumps(engine.diagnostic_scenario(request["diagnostic_scenario"]))
                )
            return self._edit_inputs(request, simulation_file)

        # Keep water balance, held level and input publication on the same clock tick.
        def _set_tank_level(self, request, simulation_file):
            from targets.simulator.adapter import PAIR_CLOCK

            level = request["level"]
            if type(level) not in (int, float) or not 0 <= level <= 1:
                raise ValueError("Tank level must be between empty and full")
            with PAIR_CLOCK.lock:
                model = PAIR_CLOCK.physical
                prefix = "sand" if engine.c.get("panel_profile") == "sand_filter" else "lake"
                if model is None:
                    raise ValueError("Water model not initialized")
                panel = model.sand if prefix == "sand" else model.lake
                if type(request.get("held", False)) is not bool:
                    raise ValueError("Held must be true or false")
                model.held_levels[prefix] = level if request.get("held", False) else None
                prior = panel.water
                panel.water = (
                    level
                    * model.c[prefix + "_depth_inches"]
                    * model.c[prefix + "_gallons_per_inch"]
                )
                model.initial += panel.water - prior
                model._updated = None
                panel.evaluate(model.last)
                record = simulation_action(simulation_file, updates=model.signals(prefix))
                update_control(engine.c, {"manual_physics": True})
            return self.send_body(json.dumps(record))

        # Preserve physical overrides when applying a scenario or individual input.
        def _edit_inputs(self, request, simulation_file):
            from targets.simulator.adapter import PAIR_CLOCK

            float_keys = {
                "auto_supply",
                "high_water",
                "redundant_off_float",
                "stop_float",
                "lead_float",
                "lag_float",
                "stop_supply",
                "lead_request",
                "lag_output",
            }
            if (
                PAIR_CLOCK is not None
                and PAIR_CLOCK.physical is not None
                and set(request) == {"inputs"}
                and request["inputs"]
                and set(request["inputs"]) <= float_keys
            ):
                from targets.simulator.adapter import PAIR_CLOCK

                with PAIR_CLOCK.lock:
                    model = PAIR_CLOCK.physical
                    prefix = "sand" if engine.c.get("panel_profile") == "sand_filter" else "lake"
                    if simulation_action(simulation_file).get("ok") is not True:
                        raise ValueError("Restore input readings before changing floats")
                    for key, value in request["inputs"].items():
                        model.force_signal(prefix, key, value)
                    record = simulation_action(simulation_file, updates=model.signals(prefix))
                    update_control(engine.c, {"manual_physics": True})
                return self.send_body(json.dumps(record))
            if (
                ("inputs" in request or "scenario" in request)
                and simulation_clock_view(engine.c).get("activity")
                and simulation_clock_view(engine.c)["rate"] != 0
            ):
                update_control(engine.c, {"activity": False})
            if not isinstance(request, dict) or set(request) not in (
                {"inputs"},
                {"scenario"},
                {"breaker"},
            ):
                raise ValueError("Supply inputs or scenario, exclusively")
            from targets.simulator.adapter import PAIR_CLOCK
            from contextlib import nullcontext

            with PAIR_CLOCK.lock if PAIR_CLOCK is not None else nullcontext():
                if "panel_alarm" in (request.get("inputs") or {}):
                    state = simulation_clock_view(engine.c)
                    faults = state.get("faults", {})
                    faults.setdefault("lake", {})["panel_alarm"] = request["inputs"]["panel_alarm"]
                    update_control(engine.c, {"faults": faults})
                if "breaker" in request and hasattr(engine, "set_position"):
                    record = engine.set_position(request["breaker"])
                else:
                    record = simulation_action(
                        simulation_file,
                        updates=request.get("inputs"),
                        scenario=request.get("scenario"),
                        breaker=request.get("breaker"),
                    )
                if (
                    request.get("scenario") not in (None, "fault")
                    or set(request.get("inputs") or {})
                    & {
                        "high_water",
                        "redundant_off_float",
                        "stop_float",
                        "lead_float",
                        "lag_float",
                        "stop_supply",
                        "lead_request",
                        "lag_output",
                    }
                ) and simulation_clock_view(engine.c)["rate"] == 0:
                    from targets.simulator.adapter import PAIR_CLOCK

                    if PAIR_CLOCK is not None and PAIR_CLOCK.physical is not None:
                        with PAIR_CLOCK.lock:
                            model = PAIR_CLOCK.physical
                            prefix = (
                                "sand" if engine.c.get("panel_profile") == "sand_filter" else "lake"
                            )
                            changes = request.get("inputs")
                            if changes is None:
                                scenario = request["scenario"]
                                key = {
                                    "normal": "stop_float",
                                    "lead": "lead_float",
                                    "lag": "lag_float",
                                    "high": "high_water",
                                    "low": "redundant_off_float",
                                    "sequence": "lag_float",
                                }[scenario]
                                if prefix == "sand":
                                    key = {
                                        "stop_float": "stop_supply",
                                        "lead_float": "lead_request",
                                        "lag_float": "lag_output",
                                    }.get(key, key)
                                changes = {key: scenario not in ("normal", "low")}
                            if "scenario" in request:
                                model.signal_overrides[prefix].clear()
                            model.set_level(prefix, changes)
                            if request.get("scenario") == "sequence":
                                # Show and evaluate the same contradictory physical contacts, not invented pickoff voltages.
                                for name, value in {
                                    "high": False,
                                    "lag": True,
                                    "lead": False,
                                    "stop": False,
                                    "ro": True,
                                }.items():
                                    model.force_float(prefix, name, value)
                            updated = {
                                k: v
                                for k, v in model.signals(prefix).items()
                                if k in record["inputs"]
                            }
                            record = simulation_action(simulation_file, updates=updated)
                        update_control(engine.c, {"manual_physics": True})
                # Do not let null requests silently act as reads.
                if (
                    request.get("scenario") is None
                    and request.get("inputs") is None
                    and request.get("breaker") is None
                ):
                    raise ValueError("Missing edit")
                self.send_body(json.dumps(record))

        # Serve only recognized PDFs from the installed or development guide roots.
        def _serve_guide(self, path):
            from core.web_pages import guide_document, guide_name

            try:
                root = Path(__file__).resolve().parents[2]
                if path == "/guides/site-orientation-and-field-guide.pdf":
                    filename = "site-orientation-and-field-guide.pdf"
                    document = next(
                        (
                            p
                            for p in (
                                root.parent / "guides" / filename,
                                root / "docs/guides" / filename,
                            )
                            if p.is_file()
                        ),
                        None,
                    )
                    if document is None:
                        raise FileNotFoundError(filename)
                else:
                    document = guide_document(root, guide_name(path))
            except (OSError, ValueError):
                return self.send_body("Guide unavailable", 404, content_type="text/plain")
            return self.send_body(
                document.read_bytes(),
                content_type="application/pdf",
                filename=document.name,
                inline=self.path.endswith("?view=1"),
            )

        # Report a disabled simulator separately from an unreadable station snapshot.
        def _get_simulation(self, simulation_file):
            if simulation_file is None:
                return self.send_body(json.dumps({"enabled": False}), 403)
            try:
                return self.send_body(json.dumps(_simulation_snapshot(engine, simulation_file)))
            except (OSError, ValueError) as exc:
                return self.send_body(json.dumps({"error": str(exc)}), 500)

        # Both the visitor HTML and the read-only state poll depend on simulated Wi-Fi.
        def _get_visitor(self, path):
            from targets.simulator.adapter import wifi_available

            if not wifi_available(engine.c):
                return self.send_body("{}", 503)
            if path == "/wifi":
                return self.send_body(web_content.visitor_page(), content_type=web_content.HTML)
            try:
                if hasattr(engine, "admin"):
                    state = engine.web_admin("visitor_state")
                else:
                    state = admin_request(engine.c, "visitor_state")
                return self.send_body(json.dumps(state))
            except (OSError, ValueError):
                return self.send_body("{}", 503)

        # Preserve the requested section only for a signed-in service session.
        def _get_service(self):
            if self.service_signed_in():
                return self.send_body("", 302, location=web_content.service_destination(self.path))
            return self.send_body(web_content.sign_in_page(), content_type=web_content.HTML)

        # A direct link to the administration page must also pass the practice sign-in check.
        def _get_admin(self):
            if not self.service_signed_in():
                return self.send_body("", 302, location="/service")
            return self.send_body(web_content.administration_page(), content_type=web_content.HTML)

        # Keep the desktop state endpoint separate from the signed-in service endpoint.
        def _get_admin_state(self, path):
            if path == "/api/service" and not self.service_signed_in():
                return self.send_body(json.dumps({"error": "Service Sign-In is required"}), 403)
            state = (
                engine.web_admin("state")
                if hasattr(engine, "admin")
                else admin_request(engine.c, "state")
            )
            return self.send_body(json.dumps(state))

        # Check the browser session without opening the service page.
        def _get_access(self):
            return self.send_body(json.dumps({"signed_in": self.service_signed_in()}))

        # Standalone sessions have no paired introduction to run.
        def _get_introduction(self):
            from targets.simulator.adapter import PAIR_CLOCK

            story = getattr(PAIR_CLOCK, "introduction", None)
            state = (
                story.snapshot() if story else {"phase": "idle", "active": False, "pending": False}
            )
            return self.send_body(json.dumps(state))

        # Build the preview for the station that received this request.
        def _get_preview(self):
            from targets.simulator.introduction_preview import image

            return self.send_body(
                image(engine.c["system_name"]), content_type="image/svg+xml; charset=utf-8"
            )

        # Return an invalid interval as a browser input error.
        def _get_interval(self):
            try:
                text = web_content.interval_text(self.path)
                return self.send_body(json.dumps({"text": text}))
            except ValueError as exc:
                return self.send_body(json.dumps({"error": str(exc)}), 400)

        # Tell the settings dialog which fields come from the shared tank reference.
        def _get_virtual_system(self):
            from targets.simulator.virtual_system import (
                FIELDS,
                TANK_SETTINGS,
                load_settings,
                defaults,
            )

            data = {
                "settings": load_settings(engine.c),
                "fields": FIELDS,
                "defaults": defaults(),
                "reference_fields": list(TANK_SETTINGS),
            }
            return self.send_body(json.dumps(data))

        # Read the clock and monitor link without changing the simulation rate.
        def _get_control(self):
            state = {**simulation_clock_view(engine.c), "monitor_link": link_view()}
            return self.send_body(json.dumps(state))

        # Resolve a phone entry through the paired station or the standalone subscriber list.
        def _get_resolved_phone(self):
            try:
                value = web_content.query_value(self.path, "value")
                if hasattr(engine, "resolve_phone"):
                    number = engine.resolve_phone(value)
                else:
                    number = engine.subscriptions.resolve(value, require_member=False)
                return self.send_body(json.dumps({"number": number}))
            except (ValueError, OSError) as exc:
                return self.send_body(json.dumps({"error": str(exc)}), 400)

        # A sibling collecting phone history needs this station's records only.
        def _get_local_phone(self):
            data = {
                **phone_snapshot(engine),
                "station_number": engine.c.get("station_number", ""),
                "color": station_color(engine.c),
                "installed": getattr(engine, "installed", True),
            }
            return self.send_body(json.dumps(data))

        # The virtual handset combines both stations only when simulation is enabled.
        def _get_phone(self, simulation_file):
            if simulation_file is None:
                return self.send_body(
                    json.dumps({"error": "Phone simulator disabled outside simulation mode"}), 403
                )
            data = {
                **combined_phone(engine, self.server.server_port),
                "sms_receive": sms_receive_settings(engine.c),
                "simulation_clock": simulation_clock_view(engine.c),
            }
            return self.send_body(json.dumps(data))

        # Return local events without asking the sibling for its history in turn.
        def _get_local_events(self):
            return self.send_body(json.dumps(local_view(engine)))

        # Show current pairing and monitor link availability.
        def _get_monitor_link(self):
            return self.send_body(json.dumps(link_view()))

        # Use the saved review if present, otherwise reconstruct the canceled pairing from this run.
        def _get_pairing_review(self):
            from targets.simulator.adapter import PAIR_CLOCK
            from targets.simulator.exchange_view import pairing_review

            tx = getattr(PAIR_CLOCK, "cancelled_pairing", None)
            if not tx:
                return self.send_body(json.dumps({"error": "No canceled pairing in this run"}), 404)
            report = PAIR_CLOCK.pairing_review
            if report is None:
                report = pairing_review(tx, PAIR_CLOCK.stations)
            return self.send_body(json.dumps(report))

        # The exchange pane requests the grouped records from both stations.
        def _get_exchanges(self):
            return self.send_body(json.dumps(_exchange_history(engine)))

        # Preserve the original monitor endpoints and unknown-path reply, all without caching.
        def _get_report(self, path):
            body, content_type, code = _monitor_report(engine, path)
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", "no-store")
            if path == "/history.csv":
                self.send_header("Content-Disposition", 'attachment; filename="septic-events.csv"')
            self.end_headers()
            self.wfile.write(body.encode())

        # Exact routes that need only the current request. Other groups take a path or source below.
        _GET_ROUTES = {
            "/service": _get_service,
            "/admin": _get_admin,
            "/api/access": _get_access,
            "/api/introduction": _get_introduction,
            "/introduction-preview.svg": _get_preview,
            "/api/format-interval": _get_interval,
            "/api/virtual-system": _get_virtual_system,
            "/api/simulation-control": _get_control,
            "/api/resolve-phone": _get_resolved_phone,
            "/api/local-phone": _get_local_phone,
            "/api/local-events": _get_local_events,
            "/api/monitor-link": _get_monitor_link,
            "/api/pairing-review": _get_pairing_review,
            "/api/exchanges": _get_exchanges,
        }

        def do_GET(self):
            """Route by path, leaving the original query string available to the selected handler."""
            simulation_file = getattr(engine, "source", initial_simulation_file)
            path = self.path.partition("?")[0]
            if path.startswith("/guides/"):
                return self._serve_guide(path)
            if path in ("/wifi", "/api/visitor"):
                return self._get_visitor(path)
            if path in ("/api/admin", "/api/service"):
                return self._get_admin_state(path)
            if path == "/api/simulation":
                return self._get_simulation(simulation_file)
            if path == "/api/phone":
                return self._get_phone(simulation_file)

            handle = self._GET_ROUTES.get(path)
            if handle is not None:
                return handle(self)

            page = _simulator_page(path)
            if page is not None:
                return self.send_body(distribution_label(page), content_type=web_content.HTML)
            asset = web_content.public_file(path)
            if asset is not None:
                body, content_type = asset
                return self.send_body(body, content_type=content_type)
            return self._get_report(path)

    return Handler
