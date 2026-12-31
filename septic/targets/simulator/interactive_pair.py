"""Interactive paired simulation: production engines/queues, simulator-only scheduling."""

from contextlib import ExitStack, contextmanager
from functools import partial
import copy
from math import ceil, ulp
import os
from pathlib import Path
from core.installation_files import counter_directory, recovery_path, SNAPSHOT_FILES
import threading
import time
from targets.simulator.http_server import BoundedHTTPServer
from zoneinfo import ZoneInfo
from core.configuration import load
from core.storage import lock_file, require_ram_filesystem
from core.monitoring_engine import Engine
from core.runtime_session import RuntimeSession
from core.system_information import linux_observations
from targets.simulator import adapter
from targets.simulator.scheduler import Schedule
from targets.simulator.simulation_clock import start_paused, SimulationClock, read_control, times


# Adding whole seconds can round the deadline up by a fraction of a clock tick.
# Allow one representable step of error, keeping 1 visible until the deadline.
def countdown_seconds(deadline, now):
    if deadline is None or deadline <= now:
        return 0
    return max(1, ceil((deadline - now) - ulp(deadline)))


class PairClock:
    # Keep the evaluated virtual instant separate from requested real-time acceleration.
    def __init__(self, config):
        self.config = config
        self.wall, self.mono = times(read_control(config))
        self.started_mono = self.mono
        self.physical = None
        self.stations = []
        self.cancelled_pairing = None
        self.pairing_review = None
        self.lock = threading.RLock()

    # Return evaluated source time, never a future unprocessed target.
    def time(self):
        return self.wall

    # Return evaluated operational elapsed time.
    def monotonic(self):
        return self.mono


class DisplayEngine(Engine):
    def _prepare_enrollment(self) -> None:
        """Use the last unevaluated setup acquisition as the first of two paused polls."""
        with self.lock:
            record = self.control.actual_record
            if record is None or self.control.last_read["monotonic"] != self.clock.monotonic():
                return
            inputs = self._validated_inputs(record)
            if inputs is not None:
                self._confirm_inputs(inputs)

    # Throttle only simulator presentation writes; every core observation still executes.
    def publish(self, force=False):
        now = time.monotonic()
        if force or now - getattr(self, "display_at", 0) >= 0.25:
            self.display_at = now
            super().publish()


class Station(adapter.SimulatorHost):
    # Adapt the existing host API without adding a second implementation of monitor rules.
    def __init__(self, path, clock, *, installed=True, peer_number=None, replacement=False):
        super().__init__(path)
        self.clock = clock
        self.engine = None
        self.runtime_requests = 0
        self.external_inputs = False
        self.installed = self.start_installed = installed
        self.peer_number = peer_number
        self.replacement = replacement
        self.station_power = True
        self.monitor_power = True
        self.reset_held = False
        self.boot_until = None
        self.last_recovery = None
        self.last_recovery_kind = None
        self.boot_kind = None
        self.power_off_until = None
        self.boot_watchdog = False
        self.link_before_power_cut = None
        self.incoming = None
        self.generator = SimulationClock(self.c)
        self.device_counts = {"sent": 0, "received": 0}
        self.diagnostic_at = -1
        self.observations = None
        self.observations_at = 0
        self.source_record = None
        self.high_meter = {"count": 0, "seconds": 0.0, "active": False, "at": None}
        self.physical_display_at = 0
        self.tick()

    @property
    def setup_required(self):
        return self.c.get("simulator_setup_required", False)

    # Both monitors have dedicated breakers. Only the Lakeside outage cuts the feed upstream of its breaker.
    def supply_available(self):
        return self.station_power or self.c.get("panel_profile") == "sand_filter"

    # Absence belongs to the simulator fixture, never the installed monitor runtime.
    def position(self):
        return (
            super().position()
            if (
                getattr(self, "installed", True)
                and self.supply_available()
                and self.monitor_power
                and not self.reset_held
                and (self.boot_until is None or self.clock.monotonic() >= self.boot_until)
            )
            else "OFF"
        )

    # Install/remove only the monitor; independent panel hydraulics continue.
    def set_installed(self, value):
        if type(value) is not bool:
            raise ValueError("Installed must be true or false")
        with self.clock.lock, self.power_lock:
            self.installed = value
            if not value:
                self.cut_power()
            else:
                self.tick()
        return {"installed": value}

    # Record a real-time detector request; never acquire simulator/application locks on its thread.
    def stalled(self, watch, reason):
        watch.reason = reason

    # Ignore late callbacks from retired runtimes before abandoning current work.
    def apply_recovery(self):
        watch = getattr(self.engine, "deadlines", None)
        if watch is not None and watch.reason is not None:
            self.last_recovery = watch.reason
            modem_reboot = adapter.automatic_recovery(self.engine.c, watch.reason)
            self.last_recovery_kind = "power_cycle" if modem_reboot else "monitor"
            if modem_reboot:
                self.start_power_cycle(watchdog=True)
            else:
                self.boot_kind = "monitor"
                self.boot_watchdog = True
                self.cut_power(power_removed=False)
                self.boot_until = self.clock.monotonic() + 1

    # Model the independent timer's power-off phase before the ordinary device boot.
    def start_power_cycle(self, watchdog=False):
        off_seconds = adapter.off_seconds(self.c)
        self.cut_power()
        self.boot_kind = "power_cycle"
        self.boot_watchdog = watchdog
        self.power_off_until = self.clock.monotonic() + off_seconds
        self.boot_until = self.power_off_until + adapter.BOOT_SECONDS

    # Inject an expired main-loop deadline in the current runtime, not a fabricated reboot decision.
    def inject_watchdog_stall(self, value):
        if value is not True:
            raise ValueError("Choose the software stall watchdog fault")
        from core.stall_watch import MAIN

        with self.clock.lock, self.power_lock:
            if self.engine is None or self.setup_required or self.position() == "OFF":
                raise ValueError("The monitor must be running and set up before injecting a stall")
            watch = self.engine.deadlines
            if watch.reason is not None:
                raise ValueError("The monitor is already recovering")
            # Skip the waiting interval for this one simulator demonstration. The actual
            # production inspector and its callback still classify the expired deadline.
            now = watch.clock()
            watch.grace_until = min(watch.grace_until, now)
            watch.slots[MAIN] = now - 1
            watch.inspect()
            self.apply_recovery()
            return self.lifecycle_state()

    # Model separate power and abrupt reset; every transition is serialized with the plant scheduler.
    def lifecycle(self, action, value=True):
        if action not in ("station_power", "monitor_power", "reset_hold", "reset_release"):
            raise ValueError("Unknown power/reset action")
        if type(value) is not bool:
            raise ValueError("Power state must be true or false")
        with self.clock.lock, self.power_lock:
            was_powered = self.supply_available() and self.monitor_power
            changed = value != getattr(self, action, None)
            if action == "station_power":
                self.station_power = value
                state = read_control(self.c)
                faults = copy.deepcopy(state.get("faults", {}))
                prefix = "sand" if self.c.get("panel_profile") == "sand_filter" else "lake"
                faults.setdefault(prefix, {})["power"] = value
                from targets.simulator.simulation_clock import update_control

                update_control(self.c, {"faults": faults})
                self.generator.activity_sample(
                    {"ok": False}, self.clock.time(), read_control(self.c)
                )
                if self.clock.physical is not None:
                    panel = (
                        self.clock.physical.sand if prefix == "sand" else self.clock.physical.lake
                    )
                    panel.powered = value
                    panel.evaluate(self.clock.time())
            elif action == "monitor_power":
                self.monitor_power = value
            elif (
                action == "reset_hold"
                and self.installed
                and self.supply_available()
                and self.monitor_power
            ):
                self.reset_held = True
                self.boot_until = None
                self.boot_kind = None
                self.power_off_until = None
                self.boot_watchdog = False
            elif action == "reset_release" and self.reset_held:
                self.reset_held = False
                if self.installed and self.supply_available() and self.monitor_power:
                    self.boot_until = self.clock.monotonic() + 60
                    self.boot_kind = None
            if action == "reset_hold" or not self.supply_available() or not self.monitor_power:
                self.boot_until = None
                self.boot_kind = None
                self.power_off_until = None
                self.boot_watchdog = False
                self.cut_power()
                if action in ("station_power", "monitor_power"):
                    self.reset_held = False
            if (
                action in ("station_power", "monitor_power")
                and changed
                and not was_powered
                and self.supply_available()
                and self.monitor_power
            ):
                self.boot_until = self.clock.monotonic() + 60
                self.boot_kind = None
            return self.lifecycle_state()

    # Expose lifecycle state without leaking monitor memory into its next runtime.
    def lifecycle_state(self):
        now = self.clock.monotonic()
        remaining = countdown_seconds(self.boot_until, now)
        off = countdown_seconds(self.power_off_until, now)
        watch = getattr(self.engine, "deadlines", None)
        return {
            "supply_available": self.supply_available(),
            "station_power": self.station_power,
            "monitor_power": self.monitor_power,
            "held": self.reset_held,
            "rebooting": remaining > 0,
            "boot_kind": (self.boot_kind or "router") if remaining else None,
            "boot_seconds_remaining": remaining,
            "power_cycle_seconds_remaining": off,
            "watchdog_booting": remaining > 0 and self.boot_watchdog,
            "mode": super().position(),
            "last_recovery": self.last_recovery,
            "last_recovery_kind": self.last_recovery_kind,
            "watchdog_available": watch is not None
            and watch.reason is None
            and not self.setup_required
            and self.position() != "OFF",
            "started_at": self.started_at if self.engine is not None else None,
        }

    # Initialize a powered monitor from the same durable stores and common control class.
    def tick(self):
        with self.power_lock:
            if self.engine is not None and self.engine.manual_reboot.requested:
                self.phone_snapshot()
                self.engine.checkpoint_counters(shutdown=True)
                self.start_power_cycle()
            if self.position() == "OFF":
                return
            if self.engine is None:
                if self.runtime_requests:
                    return  # An admitted old-runtime request must finish before replacement.
                monitor_config = load(self.path)
                if self.peer_number is not None:
                    monitor_config["simulator_peer_number"] = self.peer_number
                self.c = copy.deepcopy(monitor_config)
                self.c["panel_profile"] = self.physical_profile
                self.generator = SimulationClock(self.c)
                self.engine = DisplayEngine(monitor_config, clock=self.clock)
                self.engine.recovery_reason = self.last_recovery
                from core.stall_watch import DeadlineWatch, MAIN

                self.engine.deadlines = DeadlineWatch(None)
                watch = self.engine.deadlines
                watch.recover = lambda reason: self.stalled(watch, reason)
                self.engine.deadlines.presence[MAIN] = True
                if not self.setup_required:
                    self.engine.deadlines.arm(MAIN)
                self.engine.messages.deadlines = self.engine.deadlines
                self.engine.deadlines.start()
                self.boot_until = None
                self.boot_kind = None
                self.power_off_until = None
                self.boot_watchdog = False
                self.next_plan_check = 0
                # A restarted simulation begins at real time, while meter snapshots may be from its future.
                from datetime import datetime

                today = (
                    datetime.fromtimestamp(
                        self.clock.time(),
                        ZoneInfo(self.c.get("display_timezone", "America/Los_Angeles")),
                    )
                    .date()
                    .isoformat()
                )
                schedule = self.engine.daily_status.state
                if schedule["checked_date"] and schedule["checked_date"] > today:
                    schedule["checked_date"] = None
                self.session = RuntimeSession(self.engine, self.path, self.receive)
                self.engine.control.on_first_activation = self._sample_after_enrollment
                self.incoming = self.session.incoming
                self.started_at = self.clock.monotonic()
                self.engine.system_information.collector = self.collect_observations
                self.engine.publish(force=True)

    # Cache real host metrics briefly; simulated diagnostic scheduling still uses core code.
    def collect_observations(self, config):
        if self.observations is None or time.monotonic() - self.observations_at > 0.5:
            if os.name == "nt":
                from targets.simulator.windows.runtime import observations

                self.observations = observations(config)
            else:
                self.observations = linux_observations(config)
            self.observations_at = time.monotonic()
        return copy.deepcopy(self.observations)

    # Use the normal target input reader and preserve retrieval/validation errors.
    def acquire(self):
        watch = getattr(self.engine, "deadlines", None)
        from core.stall_watch import READER

        if watch:
            watch.arm(READER)
        try:
            from core.monitor_service import read_once

            record = read_once(self.c)
        finally:
            if watch:
                watch.finish(READER)
        self.source_record = record
        return record

    def select_inputs(self, external: bool) -> None:
        """Break observation continuity when switching panels, preserving alarms and totals."""
        with self.power_lock:
            if self.external_inputs == external:
                return
            self.external_inputs = external
            if self.engine is not None:
                with self.engine.lock:
                    self.engine._interrupt_observers()

    def _observation(self, state, acquired, external):
        """Accept only the clock owner's word when a station is externally driven."""
        if self.external_inputs or external is not None:
            return external
        return self.generator.activity_sample(
            self.acquire() if acquired is None else acquired, self.clock.time(), state
        )

    def _sample_after_enrollment(self, state: dict | None = None) -> None:
        """Finish setup with a fresh local poll before the welcome or connection report."""
        with self.power_lock:
            if state is None:
                state = read_control(self.c)
            if state["rate"] == 0 and not self.external_inputs:
                self.engine._prepare_enrollment()
            self.sample(state)

    # Evaluate a normal physical observation, including scheduled visits.
    def sample(self, state, acquired=None, *, external: dict | None = None):
        with self.power_lock:
            self.apply_recovery()
            if self.engine is not None and self.engine.manual_reboot.requested:
                self.tick()
            if self.position() == "OFF":
                if self.engine is not None:
                    self.cut_power()
                return
            if self.engine is None:
                self.tick()
            if self.setup_required or self.engine is None:
                return
            engine = self.engine
            record = self._observation(state, acquired, external)
            if record is None:
                return  # Processing commands does not advance an external panel.
            if (
                state.get("rate") != 0
                and (state.get("activity") or state.get("manual_physics"))
                and record.get("ok")
                and time.monotonic() - self.physical_display_at > 0.2
            ):
                from targets.simulator.simulate import simulation_action

                simulation_action(
                    self.c["reader"]["input_file"],
                    updates=self.clock.physical.signals(
                        "sand" if self.c.get("panel_profile") == "sand_filter" else "lake"
                    ),
                )
                self.physical_display_at = time.monotonic()
            self.source_record = record
            self._meter_high_water(record)
            if self.clock.monotonic() - self.diagnostic_at >= 15:
                engine.system_information.collect()
                self.diagnostic_at = self.clock.monotonic()
            request = self.session.observe(record, self.clock.time(), self.clock.monotonic())
            if request and self.clock.monotonic() >= self.next_plan_check:
                from core.service_lifecycle import PLAN_CHECK_SECONDS
                from core.service_control import reserve_request

                self.next_plan_check = self.clock.monotonic() + PLAN_CHECK_SECONDS
                try:
                    reserved = reserve_request(
                        engine.c,
                        request,
                        lambda: (
                            self.engine is engine
                            and not engine.manual_reboot.requested
                            and not engine.monitor_setup.out_of_service
                        ),
                    )
                except (OSError, ValueError, RuntimeError):
                    reserved = False
                if reserved:
                    self.last_recovery = request["reason"]
                    self.last_recovery_kind = "power_cycle"
                    engine.checkpoint_counters(shutdown=True)
                    self.start_power_cycle()
                    return
            from core.stall_watch import MAIN

            engine.deadlines.finish(MAIN)
            engine.checkpoint_counters()

    def _meter_high_water(self, record: dict) -> None:
        """Count only observed high-water intervals on the simulator panel."""
        meter = self.high_meter
        if not record.get("ok"):
            meter.update(active=False, at=None)
            return
        at = self.clock.monotonic()
        active = bool(record["inputs"].get("high_water"))
        if meter["active"] and meter["at"] is not None:
            meter["seconds"] += max(0, at - meter["at"])
        if active and not meter["active"]:
            meter["count"] += 1
        meter.update(active=active, at=at)

    # Publish a current source report before interpreting a phone request.
    def receive(self, sender, message, installation=None):
        if self.engine is None:
            raise ValueError("Monitor power is OFF")
        if self.setup_required:
            raise ValueError("Set up the new monitor first")
        if not message.startswith(("@", "SM2:", "SM1:")):
            self.engine.publish(force=True)
        return self.engine.receive_sms(sender, message, installation)

    # Keep incoming requests on the same bounded queue exercised by the installed runtime.
    def submit(self, sender, message):
        from core.subscriptions import phone_number

        with self.power_lock:
            if not adapter.cellular_available(self.c):
                raise ValueError("Cellular service unavailable")
            if self.engine is None or self.position() == "OFF":
                raise ValueError("Monitor power is OFF")
            self.device_counts["received"] += 1
            external = phone_number(sender) not in (
                self.c.get("station_number"),
                self.c.get("simulator_peer_number"),
                self.c.get("partner", {}).get("number"),
            )
            if external:
                self.device_counts["phones"] = self.device_counts.get("phones", 0) + 1
            return self.incoming.submit(sender, message)

    # Admit requests against exactly one runtime; do not wait under the plant lock.
    @contextmanager
    def runtime_request(self):
        with self.clock.lock, self.power_lock:
            engine = self.engine
            if engine is None:
                raise ValueError("Monitor power is OFF or starting")
            self.runtime_requests += 1
        try:
            yield engine
            with self.power_lock:
                if self.engine is not engine:
                    raise ValueError("Monitor runtime changed; reload before retrying")
        finally:
            with self.power_lock:
                self.runtime_requests -= 1
                if not self.runtime_requests and self.engine is None:
                    self.status_path.unlink(
                        missing_ok=True
                    )  # An old request may have published while retiring.

    # Use the shared authenticated/token-checked administrative policy.
    def admin(self, action, data=None, csrf=None):
        with self.runtime_request() as engine:
            return engine.control.handle(
                action, data or {}, engine.control.csrf if csrf is None else csrf
            )

    def _change_runtime(self, action, data, csrf):
        """Keep activation and its first poll together under the clock and station locks."""
        with self.clock.lock, self.power_lock:
            if self.engine is None:
                raise ValueError("Monitor power is OFF")
            if self.runtime_requests:
                raise ValueError("Monitor is busy; retry the change")
            if action == "configure_new_monitor":
                return self.configure_new_monitor(data, csrf)
            if action == "monitor_first":
                return self.engine.control.handle(action, data, csrf)
            if data != {"operation": "restart"}:
                raise ValueError("Only monitoring restart is supported here")
            self.engine.control.handle("diagnostics", {}, csrf)
            self.cut_power(power_removed=False)
            self.tick()
            return {"passed": True, "report": "Monitoring restarted"}

    # Preserve separately authenticated browser semantics from the common interface.
    def web_admin(self, action, data=None, csrf=None):
        if action in ("configure_new_monitor", "monitor_first", "lifecycle"):
            return self._change_runtime(action, data, csrf)
        if self.engine is None:
            return super().web_admin(action, data, csrf)
        with self.runtime_request() as engine:
            if action == "monitor_storage_fault":
                setup = engine.monitor_setup
                engine.control.handle("diagnostics", {}, csrf)
                copies = (data or {}).get("copies")
                if type(copies) is not int or copies not in (1, 2) or not setup.key:
                    raise ValueError(
                        "Pair the monitor before simulating one or two damaged key copies"
                    )
                with setup.lock:
                    for path in setup.key_paths[:copies]:
                        path.write_text("simulated corruption")
                    setup.check_keys()
                return setup.view()
            if self.setup_required and action not in ("state", "visitor_state", "visitor_status"):
                raise ValueError("Set up the new monitor first")
            if (
                action == "pair_choose_list"
                and isinstance(data, dict)
                and data.get("source") == "cancel"
            ):
                with self.clock.lock:
                    if self.engine is not engine:
                        raise ValueError("Monitor runtime changed")
                    with engine.pairing.lock:
                        transaction = engine.pairing.op
                        review = transaction["tx"] if engine.pairing.list_choices() else None
                        result = engine.control.handle(action, data, csrf)
                        if review and engine.pairing.op is None:
                            self.clock.cancelled_pairing = review
                            self.clock.pairing_review = None
                        return result
            result = engine.control.handle(action, data or {}, csrf)
            if action == "plumber":
                with self.clock.lock:
                    if self.engine is engine:
                        self.sample(read_control(self.c))
            if action == "state" and self.peer_number and engine.c.get("setup_pending"):
                result["suggested_peer"] = self.peer_number
            if action == "state" and self.setup_required:
                result["new_monitor_setup"] = True
            return result

    # Assign identity through authenticated Initial Setup while retaining the physical connection.
    def configure_new_monitor(self, data, csrf):
        from core.configuration import configure_station

        with self.clock.lock, self.power_lock:
            if not self.setup_required and not (
                self.engine.monitor_setup.out_of_service
                and self.engine.c.get("station_role") == "standalone"
            ):
                raise ValueError("This monitor has already been set up")
            self.engine.control.handle("diagnostics", {}, csrf)
            if not isinstance(data, dict) or set(data) not in (
                {"role"},
                {"role", "name"},
                {"role", "station_number"},
            ):
                raise ValueError("Choose the connected station")
            if data["role"] != self.physical_profile:
                raise ValueError("Choose the role that matches the connected control panel")
            result = configure_station(self.path, data)
            self.cut_power(power_removed=False)
            self.tick()
            state = read_control(self.c)
            if self.engine is not None and state["rate"] == 0:
                self.sample(state)
                if self.engine is not None:
                    self.engine.publish(force=True)
            return result

    # Return actual current engine observations even when display rendering is throttled.
    def snapshot(self):
        engine = self.engine
        if engine is not None:
            snapshot = engine.snapshot()
            if self.engine is engine:
                return snapshot
        return {
            "quality": "off" if self.position() == "OFF" else "unknown",
            "inputs": None,
            "alarms": {},
        }

    # Keep handset records across simulated power removal, using the existing bounded archive.
    def phone_snapshot(self):
        with self.power_lock, self.lock:
            engine = self.engine
            if engine is not None:
                body = adapter.engine_phone_snapshot(engine)
                body["subscriber_administrators"] = {
                    n: bool(r.get("administrator"))
                    for n, r in engine.subscriptions.cached_records().items()
                }
                for message in reversed(body["messages"]):
                    key = (body["session_id"], message["id"])
                    if key not in self.seen:
                        self.seen.add(key)
                        self.message_id += 1
                        self.messages.append({**message, "id": self.message_id})
                live = {(body["session_id"], m["id"]) for m in body["messages"]}
                self.seen.intersection_update(live)
                self.phone_info = {k: v for k, v in body.items() if k != "messages"}
            return super().phone_snapshot()

    # Expose core diagnostic copies, never simulator bookkeeping as operational state.
    def recent(self, name):
        engine = self.engine
        records = engine.recent(name) if engine is not None else []
        return records if self.engine is engine else []

    # Resolve the shared phone alias/number syntax without an external IPC round trip.
    def resolve_phone(self, value):
        from core.subscriptions import phone_number

        for station in self.clock.stations:
            if station.engine is not None and not station.setup_required:
                try:
                    return station.engine.subscriptions.resolve(value, require_member=False)
                except ValueError:
                    continue
        return phone_number(value)

    # Forced stop: abandon runtime state without invoking shutdown, saves or notices.
    def cut_power(self, power_removed=True):
        with self.power_lock:
            old = self.engine
            if old is not None:
                self.link_before_power_cut = (
                    old.station_link.number if old.station_link.active else None
                )
            self.engine = None
            self.incoming = None
            self.session = None
            if old is not None and getattr(old, "deadlines", None) is not None:
                old.deadlines.close()
            self.generator = SimulationClock(self.c)
            self.source_record = None
            self.observations = None
            self.observations_at = 0
            self.diagnostic_at = -1
            self.high_meter["at"] = None
            if power_removed:
                self.device_counts = {"sent": 0, "received": 0}
            self.status_path.unlink(missing_ok=True)

    # Inject external device traffic without confusing it with partner activity counters.
    def outside_traffic(self, data):
        if not isinstance(data, dict) or set(data) - {"sent", "received"}:
            raise ValueError("Supply sent and received traffic increments")
        if self.engine is None:
            raise ValueError("Monitor power is OFF")
        for key in ("sent", "received"):
            value = data.get(key, 0)
            if type(value) is not int or not 0 <= value <= 1000000:
                raise ValueError("Invalid traffic increment")
            self.device_counts[key] += value
        self.device_counts["phones"] = (
            self.device_counts.get("phones", 0) + data.get("sent", 0) + data.get("received", 0)
        )
        return self.device_counts

    # Save changed totals only on an intentional simulator exit.
    def close(self):
        if self.engine is not None:
            self.engine.deadlines.close()
            self.engine.checkpoint_counters(shutdown=True)
            self.engine.publish(force=True)


class Pair:
    # Keep station identities fixed while varying the order of their ready work.
    def __init__(self, paths, *, schedule=None):
        self.schedule = schedule or Schedule()
        self.clock = PairClock(load(paths[0]))
        adapter.PAIR_CLOCK = self.clock
        with adapter._DELAY_LOCK:
            adapter._DELAYED.clear()
        from targets.simulator.installation import read_layout, station_number, station_path

        layout = read_layout(paths)
        numbers = [station_number(path, i, layout[i]["generation"]) for i, path in enumerate(paths)]
        self.stations = [
            Station(
                station_path(path, i, item["generation"]),
                self.clock,
                installed=item["installed"],
                peer_number=numbers[1 - i] if any(spec["generation"] for spec in layout) else None,
                replacement=bool(item["generation"]),
            )
            for i, (path, item) in enumerate(zip(paths, layout))
        ]
        self.clock.stations = self.stations
        adapter.IN_PROCESS.update({s.c["station_number"]: s for s in self.stations})
        self.frame_at = 0
        self.clock.reset = self.reset
        self.clock.actions = self.actions
        self.prepare_startup()

    # Preserve the plant, clock, peer runtime, and panel power while changing hardware.
    def change_monitor(self, index, path, installed):
        old = self.stations[index]
        if not installed:
            old.phone_snapshot()
            old.start_installed = False
            old.set_installed(False)
            return
        peer = self.stations[1 - index]
        replacement = Station(
            path,
            self.clock,
            installed=False,
            peer_number=peer.c["station_number"],
            replacement=True,
        )
        replacement.station_power = old.station_power
        replacement.start_installed = True
        self.stations[index] = replacement
        adapter.IN_PROCESS.pop(old.c["station_number"], None)
        adapter.IN_PROCESS[replacement.c["station_number"]] = replacement
        peer.peer_number = replacement.c["station_number"]
        peer.c["simulator_peer_number"] = peer.peer_number
        if peer.engine is not None:
            peer.engine.c["simulator_peer_number"] = peer.peer_number
        replacement.set_installed(True)

    # Begin normal acquisition before pausing. Further polls can confirm with the plant frozen.
    def prepare_startup(self):
        state = {**read_control(self.stations[0].c), "activity": False, "manual_physics": False}
        self.drain(state)
        self.clock.started_mono = self.clock.mono
        update = {"paused": state["rate"] == 0}
        from targets.simulator.simulation_clock import update_control

        update_control(self.stations[0].c, update)

    # Reset only the simulator's owned state; live HTTP station objects and subscriptions survive.
    def reset(self, unsubscribe=False):
        from targets.simulator.installation import reset_standalone
        from targets.simulator.simulation_clock import control_path
        from targets.simulator.virtual_system import defaults, save_settings

        if any(s.c.get("target") != "simulator" for s in self.stations):
            raise ValueError("Reset is simulator-only")
        with self.clock.lock:
            if any(s.runtime_requests for s in self.stations):
                raise ValueError("Monitor request in progress; retry reset")
            standalone = sum(station.start_installed for station in self.stations) == 1
            for station in self.stations:
                if unsubscribe:
                    from core.subscriptions import from_config

                    from_config(station.c).save({})
                station.cut_power()
                if standalone and station.start_installed:
                    reset_standalone(station.path)
                from targets.simulator.adapter import set_cellular_available
                from targets.simulator.exchange_view import set_conditions

                set_cellular_available(station.c, True)
                set_conditions(station.c, False)
                save_settings(station.c, defaults())
                station.diagnostic_scenario("reset")
                station.diagnostic_at = -1
                station.observations = None
                station.observations_at = 0
            control_path(self.stations[0].c).unlink(missing_ok=True)
            self.clock.wall = time.time()
            self.clock.mono = time.monotonic()
            self.clock.started_mono = self.clock.mono
            self.clock.physical = None
            self.frame_at = 0
            adapter._DELAYED.clear()
            self.clock.cancelled_pairing = self.clock.pairing_review = None
            initialize_sources([s.path for s in self.stations], reset_switches=True)
            for station in self.stations:
                reset_run_statistics(station.c)
                station.installed = station.start_installed
                station.station_power = station.monitor_power = True
                station.reset_held = False
                station.boot_until = None
                station.boot_kind = None
                station.power_off_until = None
                station.boot_watchdog = False
                station.last_recovery = None
                station.last_recovery_kind = None
                station.messages.clear()
                station.seen.clear()
                station.message_id = 0
                station.phone_info = {}
                station.events = []
                station.started_at = station.phone_session = self.clock.time()
                station.high_meter = {"count": 0, "seconds": 0.0, "active": False, "at": None}
                station.physical_display_at = 0
                station.tick()
            self.prepare_startup()
            start_paused(self.stations[0].c)
            self.stations[0].generator.activity_sample(
                {"ok": False}, self.clock.time(), read_control(self.stations[0].c)
            )
            self.drain(read_control(self.stations[0].c))
            return {"reset": True}

    # Apply independent simulation maintenance actions without resetting unrelated state.
    def actions(self, options):
        if (
            not isinstance(options, dict)
            or set(options) - {"reset", "water", "unsubscribe"}
            or any(type(v) is not bool for v in options.values())
            or not any(options.values())
        ):
            raise ValueError("Select reset, water or unsubscribe actions")
        with self.clock.lock:
            if options.get("reset"):
                return self.reset(options.get("unsubscribe", False))
            if options.get("water"):
                model = self.clock.physical
                if model is not None:
                    totals = [
                        (
                            p.pumped,
                            p.overflow,
                            p.starts[:],
                            p.runtime[:],
                            copy.deepcopy(p.alarm_meter),
                        )
                        for p in (model.lake, model.sand)
                    ]
                    cumulative = (
                        model.generated,
                        model.discharged,
                        model.pipe.leaked,
                        model.pipe.delivered,
                        copy.deepcopy(model.filter_overflow),
                    )
                    model.held_levels.clear()
                    for overrides in model.signal_overrides.values():
                        overrides.clear()
                    model.reset_water("idle")
                    for panel, values in zip((model.lake, model.sand), totals):
                        (
                            panel.pumped,
                            panel.overflow,
                            panel.starts,
                            panel.runtime,
                            panel.alarm_meter,
                        ) = values
                    (
                        model.generated,
                        model.discharged,
                        model.pipe.leaked,
                        model.pipe.delivered,
                        model.filter_overflow,
                    ) = cumulative
                    model.filter_overflow["active"] = False
                    model.initial = (
                        model.lake.water
                        + model.sand.water
                        + model.pipe.water
                        + model.pipe.leaked
                        + model.discharged
                        + model.lake.overflow
                        + model.sand.overflow
                        + model.filter_overflow["gallons"]
                        - model.generated
                    )
                    self.drain(read_control(self.stations[0].c))
            if options.get("unsubscribe"):
                from core.subscriptions import from_config

                for station in self.stations:
                    store = (
                        station.engine.subscriptions if station.engine else from_config(station.c)
                    )
                    store.save({})
                    station.phone_info.update(recipients=[], subscribers=[], subscriber_names={})
            return {"applied": True}

    def service_paused(self) -> None:
        """Keep the real-time watchdog alive without manufacturing an input poll."""
        from core.stall_watch import MAIN

        for station in self.stations:
            if station.engine is not None:
                station.engine.deadlines.finish(MAIN)

    # Under the pair clock lock, run one poll per station and drain work at that instant.
    def drain(self, state=None, observations=None, *, external: dict | None = None):
        second = round(self.clock.mono - self.clock.started_mono, 6)
        for turn in range(10000):
            progress = adapter.deliver_due()
            # Keep queue admission, priority and retry eligibility with their core owners.
            jobs: tuple[str, ...] = ("receive", "service")
            if turn == 0 and state is not None:
                jobs = ("poll", "receive", "progress", "send")
            ready = [(station, job) for station in self.stations for job in jobs]
            for station, job in self.schedule.order(second, ready, turn):
                station.apply_recovery()
                engine = station.engine
                if job == "poll":
                    station.sample(
                        state,
                        observations.get(station) if observations else None,
                        external=(external or {}).get(station.physical_profile),
                    )
                    progress = True
                elif engine is not None:
                    if job == "receive":
                        pending_setup = engine.c.get("setup_pending")
                        progress |= station.incoming.process_one()
                        # Enrollment can complete between polls. Acquire before the first paired STATUS exchange.
                        if (
                            pending_setup
                            and not engine.c.get("setup_pending")
                            and station.engine is engine
                        ):
                            station._sample_after_enrollment(state or read_control(station.c))
                    if job in ("progress", "service"):
                        engine.messaging_progress()
                    if job in ("send", "service"):
                        progress |= engine.messages.send_one(engine.transport.send, engine.lock)
            # A final service pass submits any work that became ready after the sender ran.
            if not progress:
                if self.clock.cancelled_pairing and self.clock.pairing_review is None:
                    from targets.simulator.exchange_view import pairing_review

                    self.clock.pairing_review = pairing_review(
                        self.clock.cancelled_pairing, self.stations
                    )
                return
        raise RuntimeError("Message processing did not quiesce")

    # Skip only modeled unchanged idle input, never active pumping, pending rules or warnings.
    def quiet(self, state=None, observations=None):
        state = read_control(self.stations[0].c) if state is None else state
        for station in self.stations:
            engine = station.engine
            if engine is None:
                continue
            prior = station.source_record
            acquired = station.acquire()
            if observations is not None:
                observations[station] = acquired
            record = station.generator.activity_sample(acquired, self.clock.time(), state)
            x = record.get("inputs", {})
            if record != prior:
                return False
            # Stop Supply alone is permission, not timed demand, on this measured-latch panel.
            no_sand_demand = (
                station.c.get("panel_profile") == "sand_filter"
                and x.get("control_power_ok") is True
                and x.get("redundant_off_float") is True
                and x.get("auto_supply") is True
                and x.get("lead_request") is False
                and x.get("lag_output") is False
            )
            activity_keys = (
                ("pump1_running", "pump2_running")
                if state.get("activity") or no_sand_demand
                else (
                    "pump1_running",
                    "pump2_running",
                    "lead_float",
                    "lag_float",
                    "stop_float",
                    "lead_request",
                    "lag_output",
                    "stop_supply",
                    "s1_request",
                    "s2_request",
                )
            )
            if (
                not station.source_record
                or not station.source_record.get("ok")
                or (
                    (state.get("activity") or state.get("manual_physics"))
                    and self.clock.physical is not None
                    and self.clock.physical.deadline() <= self.clock.time() + 1
                )
                or station.session.observation_pending()
                or any(x.get(k) for k in activity_keys)
            ):
                return False
        return True

    # Stop quiet jumps at real core deadlines, daily status and generated physical transitions.
    def next_instant(self, target, state, observations=None):
        now = self.clock.monotonic()
        if state["rate"] <= 300 or not self.quiet(state, observations):
            return min(target, now + 1)
        candidates = (
            [target, now + 3600]
            + [item[1] for item in adapter._DELAYED if item[1] > now]
            + [
                s.boot_until
                for s in self.stations
                if s.boot_until is not None and s.boot_until > now
            ]
        )
        for station in self.stations:
            engine = station.engine
            if engine is None:
                continue
            candidates.extend(
                station.session.deadline_candidates(self.clock.time(), now, now + 3600)
            )
        if (state["activity"] or state.get("manual_physics")) and self.clock.physical is not None:
            candidates.append(now + self.clock.physical.deadline() - self.clock.time())
        return min(v for v in candidates if v > now)

    # Evaluate shared logic in bounded real-time slices so pause and browser requests remain usable.
    def advance(self, budget=0.025, limit=None):
        begin = time.monotonic()
        while time.monotonic() - begin < budget:
            with self.clock.lock:
                state = read_control(self.stations[0].c, copy_settings=False)
                self.stations[0].generator.activity_sample({"ok": False}, self.clock.time(), state)
                if state["rate"] == 0:
                    self.drain(state)
                    for station in self.stations:
                        if station.engine is not None:
                            station.engine.publish(force=True)
                    return
                # Finish commands admitted at the current time before any quiet jump.
                self.drain()
                target = times(state)[1]
                if limit is not None:
                    target = min(target, limit)
                if self.clock.mono + 1 > target:
                    return
                observations = {}  # Reader results are reused only within this single scheduling decision.
                instant = self.next_instant(target, state, observations)
                skip = instant - self.clock.mono > 1
                delta = instant - self.clock.mono
                self.clock.mono = instant
                self.clock.wall += delta
                if skip:
                    for station in self.stations:
                        if station.engine is not None:
                            station.engine.last_mono = instant - 1
                self.stations[0].generator.activity_sample({"ok": False}, self.clock.time(), state)
                self.drain(state, observations)

    # Close simulated engines and release the simulator-only transport registry.
    def close(self):
        for station in self.stations:
            station.close()
        adapter.IN_PROCESS.clear()
        adapter._DELAYED.clear()
        adapter.PAIR_CLOCK = None


# Reset every simulation statistic after ownership is acquired, retaining site settings/phones.
def reset_run_statistics(config, *, reset_saved=True):
    from targets.simulator import exchange_view

    if config.get("target") != "simulator":
        raise ValueError("Statistics reset is simulator-only")
    runtime = Path(config["volatile_directory"])
    counters = counter_directory(config)
    if reset_saved:
        from core.durable_records import erase

        erase(recovery_path(config))
        for name in SNAPSHOT_FILES:
            (counters / name).unlink(missing_ok=True)
    for name in ("link-traffic.json", "exchange-history.json", "simulated-device-sms.json"):
        (runtime / name).unlink(missing_ok=True)
    exchange_view._memory.pop(str(runtime.resolve()), None)


# Seed consistent physical inputs and monitor declarations before starting a fresh run.
def initialize_sources(paths, *, reset_switches=False):
    import json
    from core.storage import write_text_report
    from targets.simulator.installation import NORMAL_PUMP_MODES
    from targets.simulator.simulate import default_record
    from targets.simulator.virtual_system import load_settings

    for path in map(Path, paths):
        config = load(path)
        if (
            reset_switches
            and config["panel"]["pump_modes"] != NORMAL_PUMP_MODES
            and not config.get("recovery_flags")
        ):
            from core.configuration import write

            config["panel"]["pump_modes"] = NORMAL_PUMP_MODES.copy()
            write(path, config)
        record = default_record(config.get("panel_profile", "lakeside"), load_settings(config))
        source = Path(config["reader"]["input_file"])
        with lock_file(str(source) + ".lock"):
            write_text_report(source, json.dumps(record), 8192)
        runtime = Path(config["volatile_directory"])
        for name in (
            "exchange-conditions.json",
            "diagnostic-overrides.json",
            "simulated-link-down",
            "cellular-unavailable",
        ):
            (runtime / name).unlink(missing_ok=True)


class PairedHTTPServer(BoundedHTTPServer):
    # Allow a final browser reply before interrupting incomplete network requests.
    grace_seconds = 0.5


# Run the interactive pair without adding processes, flags or clocks to native packages.
def run(
    paths,
    stop_event=None,
    handler_factory=None,
    on_stop=None,
    *,
    input_source: object | None = None,
):
    from targets.simulator.web_server import handler

    root = Path(__file__).resolve().parents[2]
    os.chdir(root)
    if "SEPTIC_SIMULATION_CONTROL" not in os.environ:
        os.environ["SEPTIC_SIMULATION_CONTROL"] = (
            "/dev/shm/septic-monitor-clock-%d.json" % os.getpid()
        )
    if "SEPTIC_VIRTUAL_SYSTEM" not in os.environ:
        config = load(paths[0])
        os.environ["SEPTIC_VIRTUAL_SYSTEM"] = str(
            Path(config["subscriptions_file"]).expanduser().parent / "virtual-system.json"
        )
    stop = stop_event or threading.Event()
    with ExitStack() as stack:
        for path in paths:
            config = load(path)
            runtime = require_ram_filesystem(config["volatile_directory"])
            counters = counter_directory(config)
            counters.mkdir(parents=True, exist_ok=True)
            stack.enter_context(lock_file(runtime / "simulator-host.lock", blocking=False))
            stack.enter_context(lock_file(counters / "owner.lock", blocking=False))
        from targets.simulator.installation import read_layout, station_path
        from targets.simulator.simulation_clock import control_path

        layout = read_layout(paths)
        active_paths = [
            station_path(path, index, layout[index]["generation"])
            for index, path in enumerate(paths)
        ]
        control_path(load(active_paths[0])).unlink(missing_ok=True)
        for path in active_paths:
            reset_run_statistics(load(path))
        initialize_sources(active_paths, reset_switches=True)
        from targets.simulator.introduction import IntroductionSession

        factory = partial(Pair, schedule=Schedule.for_run())
        pair = IntroductionSession(paths, factory, initialize_sources, reset_run_statistics)

        # Notify host integration, then stop only this owned simulator pair.
        def request_stop():
            if on_stop is not None:
                on_stop()
            stop.set()

        pair.clock.stop_simulator = request_stop
        pair.input_source = input_source
        from targets.simulator.simulation_clock import start_paused

        servers = []
        try:
            # Stop both listeners first. Drain every server even if its peer fails to close.
            with ExitStack() as drains, ExitStack() as listeners:
                start_paused(pair.stations[0].c)
                for station in pair.stations:
                    endpoint = handler(station, station.source, station)
                    if handler_factory is not None:
                        endpoint = handler_factory(endpoint)
                    endpoint = pair.http_handler(endpoint)
                    server = PairedHTTPServer(
                        (station.c["web"]["host"], station.c["web"]["port"]), endpoint
                    )
                    thread = threading.Thread(target=server.serve_forever, daemon=True)
                    drains.callback(server.server_close)
                    servers.append(server)
                    thread.start()
                    listeners.callback(thread.join, 3)
                    listeners.callback(server.shutdown)
                    print(
                        f"Simulator: http://{station.c['web']['host']}:{server.server_port}",
                        flush=True,
                    )
                # Handlers only set a flag; request_stop() runs here, outside the handler.
                from core.shutdown import SignalStop

                signals = SignalStop().install()
                while not stop.is_set():
                    if signals.signalled:
                        request_stop()
                        break
                    pair.advance()
                    stop.wait(0.002)
        finally:
            # On drain failure propagate the timeout without checkpointing a busy station.
            if all(server.drained for server in servers):
                pair.close()
    return 0
