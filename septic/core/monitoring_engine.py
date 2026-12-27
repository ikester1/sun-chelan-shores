"""Evaluate panel observations: alarms, pump meters and message generation.

SMS submission is target-specific and real delivery still needs hardware verification. Runtime startup and reader
execution are shared; device integration and development HTTP are target-specific.
Storage and SMS integration are selected through core.target_selection.
"""

from __future__ import annotations

from core import sms_text as wording, household_notifications as household
from core.stall_watch import monitored, MAIN, RECEIVE, PROGRESS
import copy
import json
import threading

# Kept as a compatibility patch target for existing clock-injection tests.
import time  # noqa: F401
from collections import deque
from contextlib import nullcontext
from pathlib import Path
from typing import Optional
from core.target_selection import storage_for, sms_for, capable
from core.sms_queues import Outgoing, Submission
from core.clocks import clock_for
from core.counter_snapshots import CounterSnapshots
from core.daily_status import DailyStatus
from core.pumping_activity import PumpingActivity
from core.panel_inputs import SHUNT_TRIP_VOLTAGE, valid_record, names_for
from core.panel_logic import PanelObserver, OPTIONAL_INPUTS, request_responses
from core.alarm_reminders import ReminderPolicy
from core.volatile_status import write_status
from core.sms_commands import incoming_reply
from core.subscriptions import from_config, phone_number
from core.sms_text import (
    alarm_message,
    periodic_baseline,
    past_problem,
    reminder_digest,
    status_alarm_names,
)
from core.alert_episodes import AlertEpisodes, STORAGE_EPISODE, pump_warning
from core.pumping_watch import EXTRA_PUMPING, below_lag, normal_water_level
from core.problem_details import ProblemDetails


class Engine:
    """Direct input processor with bounded RAM diagnostics and a volatile report.

    Pump totals and notification episodes restore from separate persistent records.
    Current-run readings/timing stay unknown until sampled. The status file is output only.
    The lock protects the brief shared-memory snapshot used by HTTP threads.
    """

    # Initialize shared monitoring rules, pump meters and bounded diagnostics.
    def __init__(self, config, clock=None):
        self.clock = clock or clock_for(config)
        from core.configuration import station_names

        self.c = station_names(config)
        self.storage = storage_for(config)
        self.transport = sms_for(config)
        self.subscriptions = from_config(config, self.storage, clock=self.clock)
        from core.durable_records import present

        self.texts_path = Path(str(self.subscriptions.path) + ".texts-off")
        self.texts_off = present(self.texts_path)
        self.text_generation = 0
        self.started_mono = self.clock.monotonic()
        self.current_mono = self.started_mono
        self.reminder_policy = ReminderPolicy(config["reminders"])
        self.reminder_ready = set()
        self.pump_setting_hint_sent = None
        self.relay_warning = None
        from core.pumping_watch import PumpConcern, StopAnchoredWatch

        self.pump_concern = PumpConcern()
        self.maintenance_watch = StopAnchoredWatch()
        self.lock = threading.RLock()
        self.report_lock = threading.Lock()
        self.report_sequence = self.published_sequence = self.report_result_sequence = 0
        self.events = deque(maxlen=config["retention"]["events"])
        self.outbox = deque(maxlen=config["retention"]["test_messages"])
        self.dropped = {"events": 0, "test_messages": 0}
        self.event_id = self.message_id = 0
        self.messages = Outgoing(
            config.get("sms_queue_capacity", 1000),
            config.get("sms_critical_reserve", 100),
            config.get("sms_retry_seconds", ()),
            config.get("sms_max_age_seconds", 7200),
            clock=self.clock,
        )
        self.messages.maintenance_send = getattr(self.transport, "send_maintenance", None)
        from core.communication_tests import CommunicationTests

        self.communication_tests = CommunicationTests(self)
        from core.self_text import SelfText

        self.self_text = SelfText(self)
        from core.manual_reboot import ManualReboot

        self.manual_reboot = ManualReboot(self)
        if config.get("panel_profile") == "sand_filter":
            from core.sand_filter_logic import SandFilterObserver

            self.panel = SandFilterObserver(config["panel"])
        else:
            self.panel = PanelObserver(config["panel"])
        from core.pumping_watch import CyclingWatch, PumpingWatch

        self.cycling = CyclingWatch()
        self.pumping_watch = PumpingWatch()
        self.pending_rules = {}
        self.problem_details = ProblemDetails()
        self.last_panel_signature = None
        self.current_sample_valid = False
        self.startup_status_pending = True
        self.previous = self.last_mono = None
        self.last_good_mono = None
        self.run_seconds = {"pump1": 0, "pump2": 0}
        self.float_history = {}
        self.relief_since: float | None = None
        self.high_water_clear_since = None
        self.shunt_trip_notified = False
        self.shunt_attempt = None
        self.extra_pumping_since = None
        self.input_failure_since = None
        self.sample_sequence = 0
        self.alarm_generation = {}
        self.status_path = Path(config["volatile_directory"]) / "status.txt"
        self.s = {
            "session_started": self.clock.time(),
            "pumps": {
                p: {
                    "starts": 0,
                    "observed_runtime_seconds": 0.0,
                    "last_seen_running": None,
                    "last_run_time_uncertain": False,
                }
                for p in ("pump1", "pump2")
            },
            "alarms": {},
            "last_abnormal": None,
            "high_water_condition": None,
            "lag_starts": [],
            "last_heartbeat": 0,
            "last_good": None,
            "inputs": None,
            "quality": "unknown",
            "last_error": "awaiting first read",
            "panel": {"quality": "unknown", "reason": "awaiting fresh observations"},
            "status_file_error": None,
        }
        self.episodes = AlertEpisodes(config, self.storage, self.clock, True)
        self.defer_episode_writes = False
        self.s["alarms"] = self.episodes.restored()
        self.household = household.HouseholdNotifications(self)
        self.next_storage_check = 0
        self.storage_notice_queued = False
        self.storage_was_notified = STORAGE_EPISODE in self.episodes.records
        self.storage_fault = False
        self.storage_episode = 0
        self.storage_restore_remote = None
        self.counter_store = CounterSnapshots(
            config.get(
                "counter_snapshot_directory",
                str(Path(config["volatile_directory"]) / "counter-snapshots"),
            ),
            self.storage,
            config.get("counter_snapshot_seconds", 43200),
            config.get("counter_snapshot_retry_seconds", 300),
            self.s["session_started"],
            self.started_mono,
        )
        for pump, totals in self.counter_store.totals.items():
            self.s["pumps"][pump].update(totals)
        self.s["panel_alarm"] = {**self.counter_store.panel_alarm, "active": None}
        self.activity = PumpingActivity(
            config.get("display_timezone", "America/Los_Angeles"), self.counter_store.saved_activity
        )
        self.daily_status = DailyStatus(
            config.get("display_timezone", "America/Los_Angeles"),
            self.counter_store.periodic_status,
        )
        self.s["counter_snapshot"] = self.counter_store.status()
        self.event(
            self.clock.time(),
            "monitor_started",
            "Pump totals restored where available; new observation session",
        )
        from core.system_information import SystemInformation

        self.system_information = SystemInformation(self)
        self.last_sms_received_at = None
        from core.software_starts import record_start
        from core.durable_records import present

        retired = present(str(self.subscriptions.path) + ".monitor-retirement.json")
        self.software_restarts, self.restart_count_error = (
            record_start(config) if not retired else (None, None)
        )
        self.unexpected_messages = 0
        self.sms_anomalies = {
            key: {"count": 0, "latest_mono": None} for key in ("unrecognized", "invalid")
        }
        from core.station_link import StationLink

        self.station_link = StationLink(self)
        from core.homeowner_status import HomeownerStatus

        self.homeowner = HomeownerStatus(self)
        from core.visits import Visits

        self.visits = Visits(self)
        from core.pairing import Pairing

        self.pairing = Pairing(self)
        from core.monitor_setup import MonitorSetup

        self.monitor_setup = MonitorSetup(self)
        self.messages.submission_observer = self.observe_sms_submission
        self.history_counts = (0, 0, 0, 0)
        self.history_start_reason = None
        if not retired:
            try:
                from core.durable_records import read_pair

                saved = read_pair(
                    Path(self.c["subscriptions_file"]).expanduser().parent / "recovery.json",
                    legacy=True,
                )[1]
                if not saved.get("blocked") and 0 <= self.clock.time() - saved["at"] <= 600:
                    self.history_start_reason = saved.get("reason")
            except (OSError, ValueError, KeyError, TypeError):
                pass
        if not retired:
            self.problem_details.note("software_start", (), self.s["session_started"])
        if self.counter_store.restore_warning:
            self.event(
                self.clock.time(), "counter_restore_warning", self.counter_store.restore_warning
            )
            self.alarm("counter_snapshot_failure", True, self.clock.time())
            self.monitor_problem("counter_storage", ("restore",))

    # Retain only actual operational monitor evidence in the bounded history.
    def monitor_problem(self, family, evidence, now=None):
        with self.lock:
            if self.monitor_setup.out_of_service:
                return
            self.problem_details.set_monitor(
                family, evidence, self.clock.time() if now is None else now
            )

    # Observe terminal logical submission failures and positive transport recovery.
    def observe_sms_submission(self, record, failure, terminal):
        if record.get("_maintenance"):
            return
        if failure is None:
            self.monitor_problem("sms_submission", None)
            # A later successful submission rules out an unresolved failed send
            # as the explanation of an unanswered peer exchange.
            for item in self.station_link.pending.values():
                item.pop("submission_failure", None)
        elif terminal:
            self.monitor_problem("sms_submission", (failure,))
        elif record["kind"] == "partner":
            item = self.station_link.pending.get(record.get("_partner_transfer"))
            if item and item.get("fallback"):
                item["deadline"] = 0
            if (
                item is not None
                and item["payload"]["kind"] == "status"
                and not item.get("ping")
                and not item["payload"].get("operation")
            ):
                if failure == "timeout" or not item.get("submission_failure"):
                    item["submission_failure"] = failure

    # Count anomalous SMS in RAM without changing command or protocol decisions.
    def sms_anomaly(self, category):
        with self.lock:
            record = self.sms_anomalies[category]
            record["count"] += 1
            record["latest_mono"] = self.clock.monotonic()

    # Return bounded counters and elapsed ages for local or peer diagnostics.
    def anomaly_summary(self):
        with self.lock:
            return {
                key: {
                    "count": r["count"],
                    "age_seconds": max(0, self.clock.monotonic() - r["latest_mono"])
                    if r["latest_mono"] is not None
                    else None,
                }
                for key, r in self.sms_anomalies.items()
            }

    # Format both named monitor summaries and a separate text message link section.
    def request_sysinfo(self):
        from core.system_information import paired_sysinfo

        return paired_sysinfo(self, local_only=True)

    # Format the current local and cached partner septic status in one message.
    def current_status(self):
        from core.sms_text import status_report

        return status_report(self.snapshot())

    # Advance communication deadlines independently of acquisition and modem I/O.
    @monitored(PROGRESS)
    def messaging_progress(self):
        self.monitor_setup.progress()
        if self.monitor_setup.out_of_service:
            if self.pairing.op and self.pairing.op.get("key"):
                self.pairing.poll()
            return
        self.visits.poll()
        self.storage_health()
        # Aggregate only actual queue losses and handler exceptions since the last pass.
        incoming = getattr(self, "incoming_sms", None)
        counts = (
            self.messages.rejected,
            incoming.rejected if incoming else 0,
            incoming.failures if incoming else 0,
            self.messages.preparation_failures,
        )
        with self.lock:
            if not self.monitor_setup.out_of_service:
                if counts[:2] != self.history_counts[:2]:
                    self.problem_details.note("queue_overflow", (), self.clock.time())
                if counts[2] != self.history_counts[2]:
                    self.problem_details.note(
                        "software_exception", ("incoming",), self.clock.time()
                    )
                if counts[3] != self.history_counts[3]:
                    self.problem_details.note(
                        "software_exception", ("preparation",), self.clock.time()
                    )
            self.history_counts = counts
        self.communication_tests.poll()
        self.self_text.poll()
        self.pairing.poll()
        self.station_link.poll()
        self.homeowner.poll()
        self.flush_episodes()

    # Deterministic engines flush explicitly; the threaded service owns routine writes on its storage worker.
    def flush_episodes(self):
        if not self.defer_episode_writes:
            self.episodes.flush()

    # Validate files on the existing diagnostic worker, never polling or urgent SMS submission.
    def check_storage(self):
        mono = self.clock.monotonic()
        if mono < self.next_storage_check:
            return
        self.next_storage_check = mono + 60
        if hasattr(self, "control"):
            try:
                self.control.check_configuration()
            except (OSError, ValueError):
                pass
        if self.monitor_setup.out_of_service:
            return
        store, link = self.subscriptions, self.station_link
        storage_error = None
        try:
            with store.transaction():
                records = store.load()
                if not store.recovery_error:
                    store._set_audience(records)
        except (OSError, ValueError) as exc:
            storage_error = exc
        with self.pairing.lock:
            if self.monitor_setup.out_of_service:
                return
            if storage_error is not None:
                store.degrade(storage_error)
            self.pairing.check()
            self.monitor_setup.check_keys()
            request_id = store.recovery_id
            wait_for_peer_at = mono if link.active and not self.pairing.restore_error else None
            if request_id is not None and store.recover(
                expected_id=request_id, wait_for_peer_at=wait_for_peer_at
            ):
                from core.phone_list_recovery import finish_requests

                finish_requests(link, request_id)

    # Serialize storage notice admission with its now-independent submission callbacks.
    def storage_health(self):
        with self.lock:
            now = self.clock.time()
            reinitialize = bool(self.pairing.restore_error or self.monitor_setup.key_fault)
            flags = self.c.get("recovery_flags", [])
            recovery = self.monitor_setup.identity_recovery
            waiting = bool(recovery.context() and self.clock.monotonic() - recovery.started < 30)
            config_fault = bool(flags) and not waiting
            fault = (
                (reinitialize and not waiting)
                or config_fault
                or bool(
                    self.subscriptions.recovery_error and not self.subscriptions.recovery_pending
                )
            )
            evidence = tuple(
                kind
                for kind, observed in (
                    ("configuration", config_fault),
                    ("pairing", reinitialize and not waiting),
                    (
                        "subscribers",
                        self.subscriptions.recovery_error
                        and not self.subscriptions.recovery_pending,
                    ),
                )
                if observed
            )
            if evidence:
                self.monitor_problem("storage_recovery", evidence, now)
            elif (
                not waiting
                and not flags
                and not reinitialize
                and not self.subscriptions.recovery_error
                and not self.subscriptions.recovery_pending
            ):
                self.monitor_problem("storage_recovery", None, now)
            if bool(fault) != self.storage_fault:
                self.storage_notice_queued = False
                self.storage_fault = bool(fault)
                self.storage_episode += 1
                self.station_link.last_mode = None
                if not fault:
                    self.storage_restore_remote = self.station_link.remote
            with self.episodes.lock:
                notified = STORAGE_EPISODE in self.episodes.records
            if self.storage_notice_queued:
                return
            from core.sms_text import (
                MONITOR_REINITIALIZE_REQUIRED,
                STORAGE_PROBLEM,
                STORAGE_RESTORED,
                CONFIG_STORAGE_PROBLEM,
            )
            from core.homeowner_status import monitoring_available

            if fault and not notified:
                notice = {
                    STORAGE_EPISODE: {
                        "since": now,
                        "last_notice": now,
                        "reminders_sent": 0,
                        "next_reminder_at": now,
                        "notified": True,
                        "evidence": None,
                    }
                }
                receipt = self.episodes.receipt([STORAGE_EPISODE], "raise", notice)
                message = (
                    MONITOR_REINITIALIZE_REQUIRED
                    if reinitialize
                    else CONFIG_STORAGE_PROBLEM
                    if config_fault
                    else STORAGE_PROBLEM
                )
            elif (
                not fault
                and (notified or self.storage_was_notified)
                and monitoring_available(self.snapshot())
                and (
                    not self.station_link.enabled
                    or self.station_link.remote is not self.storage_restore_remote
                )
            ):
                receipt = self.episodes.receipt([STORAGE_EPISODE], "clear", {})
                message = STORAGE_RESTORED
            else:
                return
            episode = self.storage_episode

            # Prevent a late completion retiring a subsequent fault or repair.
            def submitted():
                with self.lock:
                    if self.storage_episode != episode:
                        return
                    receipt()
                    self.storage_notice_queued = False
                    self.storage_was_notified = bool(fault)

            # Keep the original body through preparation and retry, or withdraw it.
            def current():
                with self.lock:
                    return self.storage_episode == episode and (
                        fault or monitoring_available(self.snapshot())
                    )

            event = (
                None
                if reinitialize or config_fault
                else {"names": [], "phase": "settings_fault" if fault else "settings_restored"}
            )
            self.storage_notice_queued = self.sms(
                now,
                message,
                on_submitted=submitted,
                event_info=event,
                prepare=None if fault else lambda: message if current() else None,
                commit_guard=current,
                audience="administrators" if reinitialize or config_fault else "subscribers",
                maintenance=bool(flags),
                notice_key=("storage_recovery",),
            )

    # The command gate serializes durable changes. Publish only after the write, outside modem I/O.
    def set_texts(self, sender, off):
        from core.durable_records import erase, write_pair

        if not self.subscriptions.administrator_info(sender)[1]:
            return wording.ADMINISTRATOR_REQUIRED
        if self.texts_off != off:
            try:
                if off:
                    write_pair(self.texts_path, {"off": True})
                else:
                    erase(self.texts_path)
            except OSError:
                return wording.TEXTS_SAVE_FAILED
            with self.lock:
                self.texts_off = off
                self.text_generation += 1
                self.station_link.last_mode = None
                self.storage_notice_queued = False
                if off:
                    self.household.reset()
                    self.homeowner.pending.pop(None, None)
                    self.station_link.cancel_events()
                else:
                    # The next qualifying observation can announce continuing conditions.
                    for name, alarm in self.s["alarms"].items():
                        alarm["notified"] = False
                        delay = self.reminder_policy.interval(name, alarm["reminders_sent"])
                        alarm["next_reminder_mono"] = self.clock.monotonic() + delay
                        alarm["next_reminder_at"] = self.clock.time() + delay
                    self.shunt_trip_notified = False
                    self.shunt_attempt = None
        return wording.TEXTS_OFF if off else wording.TEXTS_ON

    # Invalidate pending automatic sends even if texting resumes before the sender runs.
    def automatic_guard(self, guard=None):
        generation = self.text_generation
        return lambda: (
            generation == self.text_generation and not self.texts_off and (guard is None or guard())
        )

    # Queue one logical subscriber batch; only all-failed passes retry together.
    def broadcast(
        self,
        message,
        critical=False,
        routine_status=False,
        on_submitted=None,
        kind="operational",
        is_current=None,
        prepare=None,
        notice_key=None,
        on_discard=None,
        recipients=None,
        heading=None,
        rendered=False,
        maintenance=False,
        commit_guard=None,
        outcome: Submission | None = None,
    ):
        targets = (
            self.subscriptions.cached_recipients(routine_status=routine_status)
            if recipients is None
            else recipients
        )
        if not targets:
            return False
        priority = 0 if critical else 30 if routine_status else 10
        with self.lock:
            if self.texts_off:
                return False
            commit_guard = self.automatic_guard(commit_guard)
            if notice_key is not None:
                self.messages.cancel("operational", notice_key=notice_key)
            with self.messages.condition:
                limit = (
                    self.messages.capacity
                    if priority == 0
                    else self.messages.capacity - self.messages.reserve
                )
                while len(self.messages.pending) + self.messages.active + len(targets) > limit:
                    worse = [item for item in self.messages.pending if item[0] > priority]
                    # Prove the whole batch fits before discarding unrelated pending work.
                    needed = (
                        len(self.messages.pending) + self.messages.active + len(targets) - limit
                    )
                    if len(worse) < needed:
                        return False
                    victim = max(worse, key=lambda item: (item[0], -item[1]))
                    if victim[2].get("_batch"):
                        self.messages.cancel(
                            victim[2]["kind"], batch=victim[2]["_batch"], notify=False
                        )
                    else:
                        self.messages.pending.remove(victim)
                        victim[2]["status"] = "QUEUE_FULL"
                    self.messages.rejected += 1

                # Save an aggregate receipt off the polling thread, after a successful batch.
                def submitted():
                    from core.homeowner_status import RESTORED, UNAVAILABLE

                    text = group.get("submitted_text")
                    if not rendered:
                        restored = wording.sms_text(
                            RESTORED, self.c, heading, self.c["status_max_bytes"]
                        )
                        unavailable = wording.sms_text(
                            wording.warning_context(UNAVAILABLE, {}, [], "monitor"),
                            self.c,
                            heading,
                            self.c["status_max_bytes"],
                        )
                        if text in (restored, unavailable):
                            self.homeowner.monitor_restored = text == restored
                    if on_submitted:
                        on_submitted()
                    self.flush_episodes()

                group = {
                    "records": [],
                    "remaining": len(targets),
                    "outcome": outcome,
                    "success": False,
                    "cancelled": False,
                    "attempt": 0,
                    "priority": priority,
                    "on_discard": on_discard,
                }
                if routine_status:
                    group["eligible"] = self.subscriptions.weekly_recipient
                group.update(on_submitted=submitted, on_failed=self.failed_subscriber_batch)
                for number in targets:
                    self.queue_message(
                        self.clock.time(),
                        message,
                        number,
                        priority,
                        kind=kind,
                        is_current=is_current,
                        prepare=prepare,
                        batch=group,
                        notice_key=notice_key,
                        heading=heading,
                        rendered=rendered,
                        max_bytes=self.c["status_max_bytes"],
                        maintenance=maintenance,
                        commit_guard=commit_guard,
                    )
        return True

    # Report one exhausted logical subscriber batch, never modem details or recipient histories.
    def failed_subscriber_batch(self):
        if self.c.get("station_role") == "lakeside" and self.station_link.active:
            self.station_link.notification(
                wording.send_failure_notice(), audience="administrators", purpose="delivery_failure"
            )

    # Under the engine lock, discard evidence that needs uninterrupted readings.
    # Callers own their different timing, alarm and activity baselines.
    def _interrupt_observers(self):
        self.float_history.clear()
        self.panel.reset()
        self.pumping_watch.reset()
        self.cycling.reset()
        self.maintenance_watch.interrupt()
        self.pump_concern.interrupt()

    # Discard transition timing while preserving prior alarms and pump totals.
    def pause_observations(self, mode, now=None):
        with self.lock:
            self.household.reset()
            self.s["monitor_mode"] = mode
            self.s["quality"] = "inspection" if mode == "PLUMBER" else "unknown"
            self.s["last_error"] = "Plumber visit in progress"
            self.current_sample_valid = False
            self.interrupt_high_water_timing()
            self.s["panel_alarm"]["active"] = None
            self.previous = self.last_mono = None
            self.activity.interrupt()
            self.run_seconds = dict.fromkeys(self.run_seconds, 0)
            self._interrupt_observers()
            self.pending_rules.clear()
            self.reset_water_timing()
            self.input_failure_since = None
            self.last_panel_signature = None
            self.s["panel"] = {"quality": "unknown", "reason": "plumber visit"}

    # Called by the storage worker, never the input poller.
    def checkpoint_counters(self, now=None, mono=None, shutdown=False):
        """Called by the storage worker, never the input poller.

        Copy counters under the memory lock; release it before disk I/O so
        slow flash cannot delay input decisions or high-water notifications.
        """
        now = self.clock.time() if now is None else now
        mono = self.clock.monotonic() if mono is None else mono
        with self.lock:
            if self.monitor_setup.out_of_service:
                return
            calendar = self.activity
            activity = calendar.record()
            totals = {
                p: {key: self.s["pumps"][p][key] for key in ("starts", "observed_runtime_seconds")}
                for p in ("pump1", "pump2")
            }
            periodic_status = copy.deepcopy(self.daily_status.state)
            if periodic_status.get("baseline"):
                periodic_status["baseline"].pop("unexpected", None)
            panel_alarm = {k: self.s["panel_alarm"][k] for k in ("count", "seconds")}
        with self.counter_store.lock:
            # A reset between capture and admission retired this entire set of meters.
            if calendar is not self.activity:
                return False
            saved = self.counter_store.checkpoint(
                totals,
                now,
                mono,
                shutdown,
                periodic_status=periodic_status,
                panel_alarm=panel_alarm,
                activity=activity,
            )
        with self.lock:
            self.s["counter_snapshot"] = self.counter_store.status()
            self.alarm("counter_snapshot_failure", bool(self.counter_store.error), now)
            if self.counter_store.error:
                category = (
                    "restore"
                    if self.counter_store.error == self.counter_store.restore_warning
                    else "save"
                )
                self.monitor_problem("counter_storage", (category,), now)
            if saved:
                self.monitor_problem("counter_storage", None, now)
                self.event(
                    now, "counters_saved", "snapshot sequence %d" % self.counter_store.sequence
                )
        return saved

    # Retain at most configured events, each with a bounded detail field.
    def event(self, now, kind, detail):
        """Retain at most configured events, each with a bounded detail field."""
        detail = str(detail).encode("utf-8")[:1024].decode("utf-8", errors="ignore")
        with self.lock:
            self.event_id += 1
            if len(self.events) == self.events.maxlen:
                self.dropped["events"] += 1
            self.events.append({"id": self.event_id, "time": now, "kind": kind, "detail": detail})

    # Record startup locally without an ordinary homeowner broadcast.
    def announce_startup(self, now):
        if not self.startup_status_pending:
            return
        self.startup_status_pending = False
        # Simulator and native startup reuse the already recorded recovery evidence.
        from core.stall_watch import NAMES
        from core.power_cycle import DAS_REASON, ANNUAL_REASON

        reason = getattr(self, "recovery_reason", None) or self.history_start_reason
        allowed = (
            DAS_REASON,
            ANNUAL_REASON,
            "Monitor progress stopped",
            "Possible firmware watchdog restart",
            *(name + " stalled" for name in NAMES),
        )
        with self.lock:
            for i, r in enumerate(self.problem_details.monitor_records):
                if r.family == "software_start" and reason in allowed:
                    self.problem_details.monitor_records[i] = r._replace(first=(reason,))
                    break

    # Give paired reports a short heading and keep station names on their sections.
    def report_heading(self):
        return wording.SHARED_SYSTEM_HEADING if self.station_link.enabled else self.c["system_name"]

    # Queue recipients without waiting for cellular operations.
    def sms(
        self,
        now,
        message,
        recipient=None,
        routine_status=False,
        critical=False,
        event_info=None,
        on_submitted=None,
        is_current=None,
        prepare=None,
        notice_key=None,
        audience="subscribers",
        heading=None,
        rendered=False,
        maintenance=False,
        commit_guard=None,
        relay_message=None,
        on_discard=None,
    ):
        """Queue recipients without waiting for cellular operations.

        The diagnostic ring and pending queue have independent bounds. Removing
        an old diagnostic never cancels a queued send. Only the shared sender
        worker calls the transport, outside the engine lock.
        """
        message = wording.named_partner(message, self.c)
        if event_info is not None:
            if prepare is None:
                prepare = lambda: self.homeowner.notice_text(event_info)
            if notice_key is None:
                notice_key = self.homeowner.notice_key(event_info)
            with self.lock:
                prepare, recovery_guard = self.homeowner.recovery_delivery(event_info, prepare)
                if recovery_guard is not None:
                    original = commit_guard
                    commit_guard = lambda: recovery_guard() and (original is None or original())
        if recipient is None:
            # Both routes share the same source checks and audience, including on fallback.
            def direct():
                recipients = (
                    [
                        n
                        for n, r in self.subscriptions.cached_records().items()
                        if r.get("administrator")
                    ]
                    if audience == "administrators"
                    else None
                )
                return self.broadcast(
                    message,
                    critical,
                    routine_status,
                    on_submitted,
                    is_current=is_current,
                    prepare=prepare,
                    notice_key=notice_key,
                    heading=heading,
                    recipients=recipients,
                    on_discard=on_discard,
                    outcome=(event_info or {}).get("outcome"),
                    maintenance=maintenance,
                    commit_guard=commit_guard,
                )

            with self.lock:
                if self.texts_off:
                    return False
                if self.c.get("station_role") == "sand_filter" and self.station_link.active:
                    if routine_status:
                        return False
                    if notice_key is not None:
                        self.messages.cancel("operational", notice_key=notice_key)
                    if self.station_link.notification(
                        relay_message or message,
                        critical,
                        event_info,
                        on_submitted,
                        is_current,
                        prepare,
                        audience,
                        family=(
                            ",".join(map(str, notice_key))
                            if notice_key and not event_info
                            else None
                        ),
                        heading=heading,
                        commit_guard=commit_guard,
                        fallback=direct,
                    ):
                        return True
                return direct()
        record = self.queue_message(
            now,
            message,
            recipient,
            20,
            kind="normal",
            on_submitted=on_submitted,
            is_current=is_current,
            prepare=prepare,
            heading=heading,
            rendered=rendered,
            maintenance=maintenance,
            commit_guard=commit_guard,
        )
        return record["status"] not in ("QUEUE_FULL", "CANCELLED")

    # Add one recipient to the shared outgoing message queue.
    def queue_message(
        self,
        now,
        message,
        target,
        priority,
        kind="normal",
        on_submitted=None,
        pump_notice=False,
        is_current=None,
        prepare=None,
        batch=None,
        notice_key=None,
        heading=None,
        rendered=False,
        max_bytes=16384,
        maintenance=False,
        commit_guard=None,
    ):
        def format_message(text):
            if rendered or kind in ("partner", "self_test"):
                return text
            return wording.sms_text(text, self.c, heading, max_bytes)

        with self.lock:
            self.message_id += 1
            if len(self.outbox) == self.outbox.maxlen:
                self.dropped["test_messages"] += 1
            record = {
                "id": self.message_id,
                "time": now,
                "recipient": target,
                "message": format_message(message),
                "status": "QUEUED",
                "kind": kind,
            }
            if maintenance:
                record["_maintenance"] = True
            if not maintenance and hasattr(self, "monitor_setup"):
                current = is_current
                is_current = lambda: (
                    not self.monitor_setup.out_of_service and (current is None or current())
                )
            if is_current is not None:
                record["_is_current"] = is_current
            if commit_guard is not None:
                record["_commit_guard"] = commit_guard
            if prepare is not None:

                def prepared():
                    text = prepare()
                    return format_message(text) if isinstance(text, str) else text

                record["_prepare"] = prepared
            if notice_key is not None:
                record["_notice_key"] = notice_key
            if batch is not None:
                record["_batch"] = batch
                batch["records"].append(record)
            if pump_notice:
                record["_pump_notice"] = True
            if on_submitted:
                # The sender invokes this outside the polling lock.
                def submitted():
                    on_submitted()
                    self.flush_episodes()

                record["_on_submitted"] = submitted
            # Simulated handsets need transcripts; native delivery retains only its live queue and counters.
            if self.transport.SMS_MODE == "TEST_ONLY":
                self.outbox.append(record)
            self.messages.submit(record, priority)
            return record

    # Drive the same sender explicitly in virtual-clock tests/diagnostics.
    def send_pending_sms(self):
        """Drive the same sender explicitly in virtual-clock tests/diagnostics.

        The live service runs messages.run() on one worker instead. Do not call
        this from input polling: a hardware transport can wait for the modem.
        """
        self.messaging_progress()
        while self.messages.send_one(self.transport.send, self.lock):
            self.messaging_progress()

    # Measure the last successful observation in the operational elapsed-time domain.
    def input_age(self, mono):
        last = self.last_good_mono
        return None if last is None or mono < last else mono - last

    # Copy current state for web/reporting; stale values cannot look healthy.
    def snapshot(self, now=None, mono=None):
        """Copy current state for web/reporting; stale values cannot look healthy."""
        now = self.clock.time() if now is None else now
        with self.lock:
            state = copy.deepcopy(self.s)
            if self.visits.times:
                state["visit_date"] = self.visits.visit[1]
                state["visit_notice"] = self.visits.times[0] <= now < self.visits.times[1]
                state["visit_confirmed"] = self.visits.confirmed()
            clock_now = self.clock.monotonic() if mono is None else mono
            state["reminder_policy"] = copy.deepcopy(self.c["reminders"])
            for alarm in state["alarms"].values():
                alarm["next_reminder_in_seconds"] = max(0, alarm["next_reminder_mono"] - clock_now)
            state["pending_problems"] = list(self.pending_rules)
            state["float_states"] = {
                key: {**value, "age_seconds": max(0, clock_now - value["since_mono"])}
                for key, value in self.float_history.items()
            }
            state["periodic_baseline"] = self.daily_status.state.get("baseline")
            state["texts_off"] = self.texts_off
            state["unexpected_messages"] = self.unexpected_messages
            state["self_text"] = self.self_text.snapshot()
            state["software_restarts"] = self.software_restarts
            state["alert_episode_error"] = self.episodes.error
            state["subscriber_recovery_pending"] = self.subscriptions.recovery_pending
            state["configuration_recovery"] = list(self.c.get("recovery_flags", []))
            state["storage_recovery"] = (
                (wording.CONFIG_STORAGE_PROBLEM if state["configuration_recovery"] else None)
                or self.subscriptions.recovery_error
                or getattr(getattr(self, "pairing", None), "restore_error", None)
                or (
                    wording.MONITOR_REINITIALIZE_REQUIRED
                    if getattr(getattr(self, "monitor_setup", None), "key_fault", False)
                    else None
                )
            )
            if state["storage_recovery"]:
                state["quality"] = "unknown"
                state["last_error"] = state["storage_recovery"]
            state["generated_at"] = now
            state["display_timezone"] = self.c.get("display_timezone", "UTC")
            state["system_name"] = self.c.get("system_name", "Septic System Monitor")
            state["site_name"] = self.c.get("site_name", "")
            # Keep observed trip history separate from the live command. Neither proves breaker position.
            trip = (state.get("inputs") or {}).get(SHUNT_TRIP_VOLTAGE)
            if trip is True:
                state["well_signal"] = "active"
            elif (state.get("high_water_condition") or {}).get("well_trip"):
                state["well_signal"] = "ended" if trip is False else "unknown"
            state["operational_monotonic"] = clock_now
            state["panel_profile"] = self.c.get("panel_profile", "lakeside")
            state["pump_modes"] = dict(self.c["panel"]["pump_modes"])
            if hasattr(self, "station_link") and self.station_link.enabled:
                state["station_link"] = self.station_link.snapshot()
            # Elapsed process uptime is independent of wall-clock corrections.
            state["monitor_active_seconds"] = max(0, clock_now - self.started_mono)
            state["input_age_seconds"] = self.input_age(clock_now)
            if state["quality"] == "good" and (
                state["input_age_seconds"] is None
                or state["input_age_seconds"] > self.c["status_max_age_seconds"]
            ):
                state["quality"] = "stale"
            state["sms_mode"] = self.transport.SMS_MODE
            with self.messages.condition:
                state["sms_queue"] = {
                    "pending": len(self.messages.pending),
                    "capacity": self.messages.capacity,
                    "critical_reserve": self.messages.reserve,
                    "rejected": self.messages.rejected,
                }
            state["statistics_note"] = (
                "Approximate observed pump totals, restored from saved snapshots; "
                "unsaved activity can be lost; unobserved intervals excluded"
            )
            state["retention"] = {**self.c["retention"], "discarded_records": dict(self.dropped)}
            state["status_file"] = str(self.status_path)
            return state

    # Return newest-first copies; the two rings cannot grow indefinitely.
    def recent(self, name):
        """Return newest-first copies; the two rings cannot grow indefinitely."""
        with self.lock:
            records = self.events if name == "events" else self.outbox
            return [
                copy.deepcopy({k: v for k, v in r.items() if not k.startswith("_")})
                for r in reversed(records)
            ]

    # Capture a numbered snapshot, without doing report I/O under the state lock.
    def capture_report(self):
        with self.lock:
            state = self.snapshot()
            self.report_sequence += 1
            return self.report_sequence, state

    # Publish only newer snapshots; error reporting follows capture order as well.
    def publish_report(self, sequence, state):
        error = None
        with self.report_lock:
            if sequence <= self.published_sequence:
                return
            try:
                write_status(self.status_path, state, self.c["status_max_bytes"], self.storage)
            except (OSError, ValueError) as exc:
                error = str(exc)[:256]
            else:
                self.published_sequence = sequence
        with self.lock:
            if sequence <= self.report_result_sequence:
                return
            self.report_result_sequence = sequence
            if error != self.s["status_file_error"]:
                if error:
                    self.event(self.clock.time(), "status_file_failed", error)
                else:
                    self.event(self.clock.time(), "status_file_recovered", str(self.status_path))
            self.s["status_file_error"] = error

    # Publish after alarm actions; report failure without stopping detection.
    def publish(self):
        self.publish_report(*self.capture_report())

    # Shared command processor; incoming worker supplies sender and body.
    @monitored(RECEIVE)
    def receive_sms(self, sender, message, installation=None):
        """Shared command processor; incoming worker supplies sender and body.

        Subscription disk I/O stays outside the observation lock. The runtime's
        incoming worker serializes commands independently of float polling.
        """
        setup = self.monitor_setup
        if installation is None:
            installation = setup.installation()
        sender = phone_number(sender)
        self.last_sms_received_at = self.clock.time()
        if self.self_text.receive(sender, message):
            return ""
        if self.station_link.receive(sender, message):
            if (
                sender != self.station_link.number
                and sender not in self.subscriptions.cached_records()
            ):
                self.unexpected_messages += 1
            self.publish()
            return ""
        from core.sms_commands import is_acknowledgment, canonical_message

        if is_acknowledgment(message):
            return ""
        message = canonical_message(message)
        verb = message.upper().split(maxsplit=1)[:1]
        # Service reads already take control before pairing. Acquire either owner
        # before the command gate, never from inside it or under the engine lock.
        owner = (
            self.control.lock
            if verb == ["PUMP"] and hasattr(self, "control")
            else setup.lock
            if verb == ["MONITOR"]
            else nullcontext()
        )
        with owner, setup.command_lock:
            if installation is not setup.installation():
                return ""
            return self._human_command(sender, message)

    # Complete the command's transactions, replies and follow-up requests before retirement.
    def _human_command(self, sender, message):
        from core.sms_commands import problem_operation

        if self.monitor_setup.out_of_service and not self.monitor_setup.reinitializing():
            return ""
        was_subscribed = sender in self.subscriptions.cached_records()
        command = message.upper()
        detail_operation = problem_operation(message)
        if (
            self.monitor_setup.out_of_service
            or "commissioning" in self.c.get("recovery_flags", [])
            or (capable(self.c, "native_prerequisites") and not self.c.get("commissioning_enabled"))
        ):
            if (
                not self.monitor_setup.out_of_service
                and self.c.get("recovery_flags")
                and command in ("STATUS", "STATUS DETAILS")
                and was_subscribed
            ):
                reply = (
                    wording.CONFIG_STORAGE_PROBLEM
                    if command == "STATUS"
                    else self.request_sysinfo()
                )
                self.sms(self.clock.time(), reply, recipient=sender, maintenance=True)
                return reply
            if command == "TEST":
                reply = self.communication_tests.reply(sender)
                if reply is not None:
                    self.queue_message(
                        self.clock.time(),
                        reply,
                        sender,
                        40,
                        kind="communication_result",
                        maintenance=True,
                    )
                return reply or ""
            return ""
        if command.split()[:1] == ["PLUMBER"]:
            parts = command.split(maxsplit=1)
            if not was_subscribed or (
                len(parts) > 1 and not self.subscriptions.administrator_info(sender)[1]
            ):
                reply = (
                    wording.ADMINISTRATOR_REQUIRED if was_subscribed else wording.VISIT_SUBSCRIBER
                )
            else:
                reply = self.visits.command(parts[1] if len(parts) > 1 else "", sender)
            if reply:
                self.sms(
                    self.clock.time(),
                    reply,
                    recipient=sender,
                    heading=wording.SHARED_SYSTEM_HEADING,
                )
            return reply or ""
        if command.split()[:1] == ["REBOOT"]:
            reply = self.manual_reboot.command(sender, message)
            if reply is not None:
                self.sms(self.clock.time(), reply, recipient=sender)
            return reply or ""
        from core.problem_details import CLEAR_OPERATION

        if detail_operation == CLEAR_OPERATION:
            if not self.subscriptions.administrator_info(sender)[1]:
                reply = wording.ADMINISTRATOR_REQUIRED
                self.sms(self.clock.time(), reply, recipient=sender)
                return reply
            self.station_link.request_report(sender, detail_operation)
            return ""
        if command == "STATUS DETAILS" or detail_operation:
            if not self.station_link.active:
                if command == "STATUS DETAILS":
                    reply = self.request_sysinfo()
                else:
                    with self.lock:
                        reply = wording.problem_report(
                            self.problem_details.local_text(self.c, detail_operation),
                            self.station_link.name if self.station_link.enabled else None,
                        )
                self.sms(self.clock.time(), reply, recipient=sender)
                return reply
            self.station_link.request_report(sender, detail_operation or "sysinfo")
            return ""
        if command == "STATUS":
            self.homeowner.request(sender)
            self.homeowner.poll()
            return ""
        if command in ("TEXTS OFF", "TEXTS ON"):
            reply = self.set_texts(sender, command == "TEXTS OFF")
        elif command.split()[:1] == ["PUMP"]:
            words = command.split()
            if len(words) != 3 or words[1] not in ("1", "2") or words[2] not in ("OFF", "AUTO"):
                reply = wording.PUMP_SYNTAX
            elif not self.subscriptions.administrator_info(sender)[1]:
                reply = wording.ADMINISTRATOR_REQUIRED
            elif not hasattr(self, "control"):
                reply = wording.PUMP_SERVICE_REQUIRED
            else:
                reply = self.control.handle(
                    "pump_mode",
                    {"pump": int(words[1]), "mode": words[2].lower()},
                    self.control.csrf,
                )["sms_reply"]
        elif command.split()[:1] == ["MONITOR"]:
            reply = self.monitor_setup.approve(sender, command.split())
        elif command.split()[:1] == ["PAIR"]:
            reply = self.pairing.command(sender, message)
        elif command.split()[:1] == ["PING"]:
            reply = self.station_link.ping(sender, message)
        elif (
            self.subscriptions.read_only
            and not self.subscriptions.recovery_error
            and not self.subscriptions.pairing_busy
            and (
                command.split(" ")[0] in ("SUBSCRIBE", "UNSUBSCRIBE", "STOP", "REMOVE", "ADMIN")
                or command in ("UPDATES ON", "UPDATES OFF")
            )
        ):
            reply = wording.subscription_redirect(self.station_link.name, self.station_link.number)
        else:
            reply = incoming_reply(
                self.c,
                sender,
                message,
                self.subscriptions,
                self.clear_status,
                self.communication_tests.command,
                self.request_sysinfo,
            )
        from core.sms_commands import valid_command_syntax

        if not valid_command_syntax(message):
            self.sms_anomaly("unrecognized")
            if sender not in self.subscriptions.cached_records():
                self.unexpected_messages += 1
        self.send_administrator_notices(exclude=sender)
        from core.subscriptions import display_numbers

        if reply is not None:
            reply = display_numbers(reply)
        if reply is not None:
            with self.lock:
                unknown = reply == wording.UNKNOWN_COMMAND
                if unknown and self.texts_off:
                    return ""
                self.sms(
                    self.clock.time(),
                    reply,
                    recipient=sender,
                    heading=wording.menu_heading(command),
                    commit_guard=self.automatic_guard() if unknown else None,
                )
        if (
            not was_subscribed
            and command.split()[:1] == ["SUBSCRIBE"]
            and sender in self.subscriptions.cached_records()
        ):
            self.homeowner.request(sender, brief=True)
            self.homeowner.poll()
        return reply or ""

    # Send role-change confirmations through the same bounded outgoing queue.
    def send_administrator_notices(self, exclude=None):
        for number, text in self.subscriptions.take_admin_notices():
            if number != exclude:
                with self.lock:
                    self.sms(self.clock.time(), text, recipient=number)

    # Deliberately reset test meters, preserving settings, audience and active warnings.
    def reset_totals(self):
        from core.counter_snapshots import empty_totals

        now, mono = self.clock.time(), self.clock.monotonic()
        store = self.counter_store
        with store.lock:
            with self.lock:
                for p in self.s["pumps"]:
                    self.s["pumps"][p].update(
                        starts=0,
                        observed_runtime_seconds=0.0,
                        current_observed_run_seconds=0,
                        run_start_observed=False,
                        last_seen_running=None,
                    )
                self.previous = self.last_mono = None
                self.activity = PumpingActivity(self.activity.zone.key)
                self.run_seconds = dict.fromkeys(self.run_seconds, 0)
                self.daily_status.state = {"checked_date": None, "activity": False}
                self.s["lag_starts"] = []
                self.events.clear()
                store.totals_started_at = now
                store.totals_incomplete = False
                store.saved = None
            for _ in range(2):
                store.saved = None
                if not store.checkpoint(
                    empty_totals(),
                    now,
                    mono,
                    shutdown=True,
                    periodic_status=self.daily_status.state,
                ):
                    raise OSError("Pump totals reset could not be saved: " + str(store.error))
            self.s["counter_snapshot"] = store.status()
        self.clear_past_problems()
        self.event(now, "totals_reset", "Explicit administrative reset")
        self.publish()
        return "Pump totals and past problems reset. Settings, subscriptions and current warnings retained."

    def _end_alarm(self, name: str, now: float) -> dict:
        """Record the end once whether qualified automatically or closed by review."""
        self.reminder_ready.discard(name)
        last = self.s["last_abnormal"]
        if last is not None and last["name"] == name:
            last["cleared_at"] = now
            if name == "high_water":
                last["description"] = past_problem(name, self.s)
        ended = self.s["alarms"].pop(name)
        self.event(now, "alarm_cleared", name)
        return ended

    def _retire_reviewed(self, name: str, now: float) -> bool:
        """Retire evidence and invalidate delayed receipts without an automatic repair message."""
        alarm = self._end_alarm(name, now)
        reported = self.household.ended(name, alarm).successful
        self.episodes.close([name])
        if name == "pump_response_mismatch":
            self.pump_concern.reset()
            self.s["pump_concern"] = self.pump_concern.snapshot()
        return reported

    def _announce_pump_release(self, now: float, *, administrative: bool = False) -> None:
        """Offer one change of instructions only after the complete sample and local review."""
        from core.homeowner_status import pump_release_advice

        state = self.snapshot()
        local = pump_release_advice({**state, "station_link": {}})
        if not local or self.household.water_pending or self.relay_warning:
            return
        info = {
            "phase": "clear",
            "names": ["pump_response_mismatch"],
            "pump_release": True,
            "administrative": administrative,
        }
        self.sms(now, wording.pump_release(local, administrative), event_info=info)

    def _review_response(self, modes: dict) -> str:
        """Keep a missed start open until the right motor has actually answered."""
        concern = self.pump_concern
        if not concern.required or self.relay_warning:
            return wording.PUMP_REVIEW_PENDING
        starts, stops = concern.review_missing()
        if "off" in modes.values() and (not concern.need_stop or starts):
            return wording.SINGLE_PUMP_WAIT
        if starts or stops:
            return wording.pump_review_wait(starts, stops)
        return ""

    def _review_candidates(self, state: dict, reasons: dict[str, str]) -> list[str]:
        """Use only the latest completed sample. A switch edit cannot manufacture proof."""
        from core.homeowner_status import readings_available

        modes = state["pump_modes"]
        x = state["inputs"]
        if not readings_available(state, state["input_age_seconds"]) or not x:
            reasons["review"] = wording.CLEAR_UNVERIFIED
            return []
        if not (
            x["control_power_ok"]
            and x["auto_supply"]
            and "auto" in modes.values()
            and set(modes.values()) <= {"off", "auto"}
        ):
            reasons["review"] = wording.CLEAR_UNPOWERED
            return []
        actual = [x["pump1_running"], x["pump2_running"]]
        if actual not in self.panel.observe(x, self.current_mono)["possible_motor_states"]:
            reasons["review"] = wording.PUMP_REVIEW_PENDING
            return []
        return self._review_pumps(state, reasons)

    def _review_pumps(self, state: dict, reasons: dict[str, str]) -> list[str]:
        """Review independent warnings together before resetting any of their observers."""
        alarms = state["alarms"]
        names = [name for name in wording.IDLE_PUMP_ALARMS if name in alarms]
        if "pump_response_mismatch" in alarms:
            reason = self._review_response(state["pump_modes"])
            if reason:
                reasons["pump_response_mismatch"] = reason
            else:
                names.append("pump_response_mismatch")
        if "pump_cycling" in alarms:
            levels = alarms["pump_cycling"].get("evidence")
            if levels and self.cycling.quiet_for_review(levels, self.current_mono):
                names.append("pump_cycling")
            else:
                reasons["pump_cycling"] = wording.CYCLING_REVIEW_WAIT
        if self._maintenance_review_ready(state, names):
            names.extend(
                name for name in ("maintenance_pump1", "maintenance_pump2") if name in alarms
            )
        return names

    def _maintenance_review_ready(self, state: dict, cleared: list[str]) -> bool:
        """A reviewed discharge concern still needs normal level and no ongoing pump trouble."""
        remaining = (
            set(state["alarms"])
            - set(cleared)
            - {"maintenance_pump1", "maintenance_pump2", "counter_snapshot_failure"}
        )
        x = state["inputs"]
        return (
            not remaining
            and not state["pending_problems"]
            and not self.relay_warning
            and not (x["pump1_running"] or x["pump2_running"])
            and normal_water_level(x, state["panel_profile"] == "sand_filter")
        )

    def clear_status(self) -> str:
        """Apply the authorized SMS review atomically, keeping web and meter resets history-only."""
        with self.lock:
            now = self.clock.time()
            reasons: dict[str, str] = {}
            names = self._review_candidates(self.snapshot(), reasons)
            release = False
            for name in names:
                since = self.s["alarms"][name]["since"]
                reported = self._retire_reviewed(name, now)
                self.problem_details.dismiss(name, since, now)
                if name == "pump_response_mismatch":
                    release = reported
                elif name in wording.IDLE_PUMP_ALARMS:
                    self.pumping_watch.reset_streak()
                    self.s["single_pump_evidence"] = None
                elif name.startswith("maintenance_pump"):
                    self.maintenance_watch.interrupt()
            self._forget_past()
            if release:
                self._announce_pump_release(now, administrative=True)
            reply = wording.status_cleared(self.snapshot(), names, reasons)
        self.flush_episodes()
        self.publish()
        return reply

    # Clear retained past problems without removing current warnings.
    def clear_past_problems(self):
        with self.lock:
            self._forget_past()
        self.publish()
        return wording.past_problems_cleared(self.snapshot())

    def _forget_past(self) -> None:
        """Only retire an old well reminder on a fresh, explicitly inactive trip signal."""
        last = self.s["last_abnormal"]
        if last and last["name"] not in self.s["alarms"]:
            self.s["last_abnormal"] = None
        condition = self.s["high_water_condition"]
        if (
            condition
            and not condition["active"]
            and "high_water" not in self.s["alarms"]
            and (
                not condition.get("well_trip")
                or (
                    self.snapshot()["quality"] == "good"
                    and (self.s.get("inputs") or {}).get("control_power_ok")
                    and (self.s.get("inputs") or {}).get(SHUNT_TRIP_VOLTAGE) is False
                )
            )
        ):
            self.s["high_water_condition"] = None

    # Prototype inbound STATUS hook: authorize, read the file, emit test reply.
    def request_status(self, sender):
        """Prototype inbound STATUS hook: authorize, read the file, emit test reply."""
        return self.receive_sms(sender, "STATUS")

    # Keep the independent bus alarm, but do not duplicate the permission warning.
    def permission_covers_panel(self, name):
        return (
            name == "panel_alarm"
            and self.c.get("panel_profile") != "sand_filter"
            and (
                "automatic_supply_failure" in self.s["alarms"]
                or "automatic_supply_failure" in self.pending_rules
            )
        )

    # Raise once, remind periodically, or clear on a confirmed condition.
    def alarm(self, name, active, now, evidence=None):
        """Detect independently; remember submissions and let high water cover pump texts."""
        alarms = self.s["alarms"]
        if active:
            self.reminder_ready.add(name)
            if name in alarms and evidence is not None and alarms[name]["evidence"] != evidence:
                self.episodes.update_evidence(name, alarms[name], evidence)
                alarms[name].pop("resumed", None)
            if name not in alarms:
                self.alarm_generation[name] = self.alarm_generation.get(name, 0) + 1
                if name == "high_water":
                    self.messages.cancel("operational", pump_only=True)
                delay = self.reminder_policy.interval(name, 0)
                alarms[name] = {
                    "since": now,
                    "last_notice": now,
                    "past_description": past_problem(name, self.s),
                    "reminders_sent": 0,
                    "next_reminder_mono": self.current_mono + delay,
                    "next_reminder_at": now + delay,
                    "notified": False,
                    "evidence": evidence,
                }
                if name == "pumping_recovery":
                    evidence = self.s.get("pumping_recovery_evidence") or {}
                    alarms[name]["evidence"] = [evidence.get("kind", 0), evidence.get("pump", 0)]
                if name != "counter_snapshot_failure":
                    self.s["last_abnormal"] = {
                        "name": name,
                        "detected_at": now,
                        "description": alarms[name]["past_description"],
                        "cleared_at": None,
                    }
                self.event(now, "alarm_raised", name)
                if pump_warning(name) and self.household.covers(name):
                    self.episodes.receipt([name], "raise", alarms)()
            if (
                name != "counter_snapshot_failure"
                and not alarms[name]["notified"]
                and not self.household.covers(name)
            ):
                self.household.raised(name, now)
            if (
                (self.permission_covers_panel(name) and "automatic_supply_failure" in alarms)
                or (pump_warning(name) and "high_water" in alarms)
            ) and alarms[name]["notified"]:
                alarms[name]["notified"] = False
                self.episodes.receipt([name], "raise", alarms)()
        elif name in alarms:
            ended_alarm = self._end_alarm(name, now)
            attempt = self.household.ended(name, ended_alarm)
            if name == "high_water":
                self.household.clear([name], now)
                return
            if name == "counter_snapshot_failure":
                return
            covered = pump_warning(name) and (
                "high_water" in alarms
                or self.household.water_pending
                or not ended_alarm["notified"]
                or (name != "automatic_supply_failure" and "automatic_supply_failure" in alarms)
            )
            pumping_problem = name in wording.PUMPING_PROBLEM_ALARMS
            group_still_reported = pumping_problem and any(
                alarms[other]["notified"]
                for other in wording.PUMPING_PROBLEM_ALARMS & alarms.keys()
            )
            if (
                name in EXTRA_PUMPING
                or (not (attempt.successful or attempt.sending) and name != household.MONITOR)
                or covered
                or group_still_reported
                or (name == "automatic_supply_failure" and "panel_alarm" in alarms)
            ):
                self.episodes.close([name])
                return
            self.household.clear([name], now, attempt)

    # Save announced alarms on submission or handoff. A muted recovery still ends its episode.
    def notice(self, names, phase, now, message=None):
        if self.texts_off:
            if phase == "clear":
                self.episodes.close(names)
            return
        for name in names:
            if name in self.s["alarms"]:
                self.s["alarms"][name]["notified"] = True
        receipt = self.episodes.receipt(names, phase, self.s["alarms"])
        state = self.snapshot(now=now)
        info = {"names": names, "phase": phase, "prepared_at": now}
        self.household.track_submission(info)
        if message is None:
            from core.homeowner_status import readings_available

            # Match the freshness check used when each queued text is prepared.
            verified = readings_available(state, state["input_age_seconds"])
            message = (
                self.homeowner.clear_message(info, state)
                if phase == "clear"
                else "\n".join(alarm_message(name, phase, verified, state) for name in names)
            )
        message = wording.warning_context(message, state, names, phase)
        if phase == "remind":
            identities = {
                name: self.s["alarms"][name]["since"] for name in names if name in self.s["alarms"]
            }

            # Only a successful logical batch advances the unchanged-reminder count.
            def submitted():
                for name, since in identities.items():
                    alarm = self.s["alarms"].get(name)
                    if alarm and alarm["since"] == since:
                        self.reminder_policy.submitted(
                            name, alarm, self.snapshot(), self.current_sample_valid
                        )
                        self.episodes.receipt([name], "update", self.s["alarms"])()

            receipt = submitted
        accepted = self.sms(
            now,
            message,
            critical="high_water" in names,
            event_info=info,
            on_submitted=receipt,
            prepare=lambda: self.homeowner.notice_text(info),
            notice_key=self.homeowner.notice_key(info),
        )
        if accepted is False:
            for name in names:
                if name in self.s["alarms"]:
                    self.s["alarms"][name]["notified"] = False
        return accepted

    # Give one asserted command one bounded send attempt, including its normal transport retries.
    def observe_shutoff(self, voltage, now):
        if voltage is False:
            self.shunt_trip_notified = False
            self.shunt_attempt = None
        if voltage is not True or self.shunt_trip_notified or self.shunt_attempt is not None:
            return
        attempt = object()
        interrupted = False

        # Missing evidence can invalidate an unsent batch without ending the assertion.
        def current():
            nonlocal interrupted
            valid = (
                self.s["quality"] == "good"
                and (self.s.get("inputs") or {}).get(SHUNT_TRIP_VOLTAGE) is True
            )
            interrupted |= not valid
            return valid

        # Any successful submission covers this assertion, including partial batches.
        def submitted():
            with self.lock:
                if self.shunt_attempt is attempt:
                    self.shunt_trip_notified = True
                    self.shunt_attempt = None

        # Allow requalification only for evidence loss, never to bypass transport backoff.
        def discarded():
            with self.lock:
                if self.shunt_attempt is attempt and interrupted:
                    self.shunt_attempt = None

        if self.sms(
            now,
            wording.FRESH_WATER_SHUTOFF,
            critical=True,
            commit_guard=current,
            on_submitted=submitted,
            on_discard=discarded,
        ):
            self.shunt_attempt = attempt

    def _announce_water_recovery(self, now: float, mono: float) -> bool:
        """Include remaining pump problems in the one qualified water recovery."""
        pumps = [
            name
            for name in self.s["alarms"]
            if pump_warning(name) and not self.permission_covers_panel(name)
        ]
        message = self.homeowner.high_water_recovery(self.snapshot(now=now, mono=mono))
        for name in pumps:
            alarm = self.s["alarms"][name]
            alarm["notified"] = True
            alarm["last_notice"] = now
            alarm["next_reminder_mono"] = mono + self.reminder_policy.interval(
                name, alarm["reminders_sent"]
            )
            alarm["next_reminder_at"] = now + self.reminder_policy.interval(
                name, alarm["reminders_sent"]
            )
        receipt = self.episodes.receipt(["high_water", *pumps], "raise", self.s["alarms"])
        info = {"names": ["high_water"], "phase": "high_clear"}
        accepted = self.sms(
            now,
            message,
            critical=True,
            on_submitted=receipt,
            event_info=info,
            prepare=lambda: self.homeowner.notice_text(info),
            notice_key=self.homeowner.notice_key(info),
        )
        return bool(accepted)

    # Freeze known duration; never count an unobserved gap as high water.
    def interrupt_high_water_timing(self):
        """Freeze known duration; never count an unobserved gap as high water."""
        condition = self.s["high_water_condition"]
        if condition and condition["active"]:
            condition["observation_interrupted"] = True
            condition["segment_started_mono"] = None

    def _renew_high_water_warning(self, previous: Optional[dict]) -> None:
        """Rearm delivery on a powered rise without reopening the episode or moving reminders."""
        alarm = self.s["alarms"].get("high_water")
        if alarm is None:
            return
        # After reboot only a submitted falling update establishes a change of advice.
        if previous is None and alarm["evidence"] != [0, 1]:
            return
        # Keep the one falling update spent. The normal raise path replaces queued
        # advice and records this transition only on submission or relay acceptance.
        if alarm.get("evidence") == [0, 1]:
            alarm["evidence"] = [1, 1]
        alarm["notified"] = False

    # Keep one RAM-only condition, including its completed duration.
    def observe_high_water(self, active, now, mono):
        """Keep one RAM-only condition, including its completed duration.

        Timing uses the monotonic clock at sampled transitions, with polling
        resolution. Startup ON has an unknown earlier start. After a gap we
        retain the LONGEST observed continuous segment, not the whole gap or a
        sum of possibly separate episodes. That supports an honest lower bound.
        """
        condition = self.s["high_water_condition"]
        if active and (condition is None or not condition["active"]):
            self._renew_high_water_warning(condition)
            condition = self.s["high_water_condition"] = {
                "active": True,
                "observed_seconds": 0.0,
                "started_at": now,
                "segment_started_mono": mono,
                "start_observed": self.previous is not None,
                "observation_interrupted": False,
                "ended_at": None,
            }
        elif condition and condition["active"]:
            start = condition["segment_started_mono"]
            if start is not None:
                condition["observed_seconds"] = max(
                    condition["observed_seconds"], max(0, mono - start)
                )
            elif active:
                condition["segment_started_mono"] = mono
            if not active:
                condition.update(active=False, ended_at=now, segment_started_mono=None)

    # Interrupt both observed-water clocks; unobserved time never qualifies recovery.
    def reset_water_timing(self):
        self.high_water_clear_since = None
        self.extra_pumping_since = None
        self._interrupt_relief()

    def _interrupt_relief(self) -> None:
        """An interruption invalidates permission, without erasing the raw float history."""
        self.relief_since = None
        condition = self.s["high_water_condition"]
        if condition:
            condition.pop("relief", None)

    def _qualify_relief(self, inputs: dict, mono: float) -> None:
        """Time the less restrictive threshold in parallel with full Stop clearance."""
        alarm = self.s["alarms"].get("high_water")
        if not alarm or not below_lag(inputs, self.c.get("panel_profile") == "sand_filter"):
            self._interrupt_relief()
            return
        if self.relief_since is None:
            self.relief_since = mono
        if mono - self.relief_since < 300:
            return
        condition = self.s["high_water_condition"]
        if condition is None:
            # A restored incident has no fresh onset time.
            condition = self.s["high_water_condition"] = {"active": False}
        if not condition.get("relief"):
            condition["relief"] = True
            if alarm["evidence"] is None:
                self.household.water_fell(mono)

    # Advance the shared Stop-supported qualification once per valid sample.
    def qualify_normal_level(self, inputs, mono):
        if not normal_water_level(inputs, self.c.get("panel_profile") == "sand_filter"):
            self.high_water_clear_since = None
            return False
        if self.high_water_clear_since is None:
            self.high_water_clear_since = mono
        return mono - self.high_water_clear_since >= 300

    # Hold the warning episode independently of the current High Water float.
    def high_water_active(self, inputs, normal_ready):
        self.s["high_water_recovering"] = (
            "high_water" in self.s["alarms"]
            and self.high_water_clear_since is not None
            and not normal_ready
        )
        return inputs["high_water"] or ("high_water" in self.s["alarms"] and not normal_ready)

    # Issue each extra-pumping stage once; keep its episode until verified normal level.
    def evaluate_extra_pumping(self, inputs, now, mono, normal_ready):
        sand = self.c.get("panel_profile") == "sand_filter"
        powered = (
            inputs.get("control_power_ok", True)
            and inputs.get("auto_supply", False)
            and inputs.get("redundant_off_float", True)
        )
        if not powered:
            self.extra_pumping_since = None
            return
        lag = inputs.get("lag_output", inputs.get("s2_request", False))
        if lag:
            if self.extra_pumping_since is None:
                self.extra_pumping_since = mono
        else:
            self.extra_pumping_since = None
        elapsed = mono - self.extra_pumping_since if self.extra_pumping_since is not None else 0
        cleared = normal_ready
        ended = (
            {name: self.s["alarms"][name] for name in EXTRA_PUMPING if name in self.s["alarms"]}
            if cleared
            else {}
        )
        notified = any(self.household.reported(name, alarm) for name, alarm in ended.items())
        for name, delay in zip(EXTRA_PUMPING, (1800, 2700) if sand else (600, 1200)):
            active = not cleared and (name in self.s["alarms"] or (lag and elapsed >= delay))
            self.alarm(name, active, now)
            self.reminder_ready.discard(name)
        if (
            ended
            and notified
            and not ("high_water" in self.s["alarms"] or self.household.water_pending)
        ):
            self.household.clear(list(ended), now)

    # One digest for currently eligible due alerts; no delayed catch-up burst.
    def send_reminders(self, now, mono):
        """One due digest, no reboot catch-up burst; high water covers related pumps."""
        settling = set(self.household.warnings) if self.household.warnings else ()
        announced_fall = self.household.poll(now, mono)
        if self.texts_off:
            return
        if "high_water" in self.reminder_ready and "high_water" in self.s["alarms"]:
            self.reminder_policy.reconcile_high_water(
                self.s["alarms"]["high_water"], self.s, now, mono
            )
        due = [
            name
            for name in self.s["alarms"]
            if name
            not in (
                *EXTRA_PUMPING,
                "maintenance_pump1",
                "maintenance_pump2",
                "pump_cycling",
                *wording.IDLE_PUMP_ALARMS,
            )
            and name in self.reminder_ready
            and name not in settling
            and mono >= self.s["alarms"][name]["next_reminder_mono"]
        ]
        visible = set(status_alarm_names(list(self.s["alarms"])))
        names = [
            name
            for name in due
            if name in visible
            and name != "counter_snapshot_failure"
            and not self.household.covers(name)
        ]
        if not names:
            return
        # Compare the same water-use advice at the reminder cap and at submission.
        needs_advice = "high_water" in names or "pump_response_mismatch" in names
        state = self.snapshot(now=now, mono=mono) if needs_advice else self.s
        names = [
            name
            for name in names
            if self.reminder_policy.allowed(
                name,
                self.s["alarms"][name],
                state,
                self.current_sample_valid,
                now,
                self.c.get("display_timezone", "America/Los_Angeles"),
            )
        ]
        names.sort(key=lambda name: not self.reminder_policy.urgent(name, state))
        for name in names:
            alarm = self.s["alarms"][name]
            alarm["reminders_sent"] = min(alarm["reminders_sent"] + 1, 2**31 - 1)
            alarm["last_notice"] = now
            delay = self.reminder_policy.delay(name, alarm, state)
            alarm["next_reminder_mono"] = mono + delay
            alarm["next_reminder_at"] = now + delay
        # Advance the schedule once without replacing the more specific update.
        if announced_fall and "high_water" in names:
            names.remove("high_water")
        if names:
            self.notice(
                names,
                "remind",
                now,
                reminder_digest(
                    self.snapshot(now=now, mono=mono), names, self.current_sample_valid
                ),
            )
            self.event(now, "reminder_sent", ", ".join(names))

    # Require continuous valid mismatch; gaps never count toward grace time.
    def delayed_alarm(self, name, condition, now, mono, delay):
        """Require continuous valid mismatch; gaps never count toward grace time.

        A non-mismatch clears the diagnostic; high-water alerts bypass
        this helper entirely so response grace cannot delay critical alerts.
        """
        if condition:
            since = self.pending_rules.setdefault(name, mono)
            self.alarm(name, mono - since >= delay or name in self.s["alarms"], now)
        else:
            self.pending_rules.pop(name, None)
            self.alarm(name, False, now)

    # Apply schematic-based expectations without assuming a fixed lead motor.
    def evaluate_panel(self, x, now, mono, panel=None):
        """Apply schematic-based expectations without assuming a fixed lead motor."""
        panel = self.panel.observe(x, mono) if panel is None else panel
        self.s["panel"] = panel
        sand = self.c.get("panel_profile") == "sand_filter"
        from core.panel_inputs import sequence_conflicts

        conflicts = sequence_conflicts(x, sand)
        # Masked signals are unknown, never evidence that held floats were repaired.
        self.s["float_conflicts_observable"] = conflicts is not None
        if conflicts is not None:
            self.s["float_conflicts"] = conflicts
            self.delayed_alarm(
                "float_sequence",
                bool(conflicts),
                now,
                mono,
                self.c["panel"]["float_sequence_grace_seconds"],
            )
        else:
            self.pending_rules.pop("float_sequence", None)
        grace = self.c["panel"]["response_grace_seconds"]
        if sand:
            self.alarm(
                "redundant_off_low_level",
                x["control_power_ok"] and not x["redundant_off_float"],
                now,
            )
        choices = panel["possible_motor_states"]
        actual = [x["pump1_running"], x["pump2_running"]]
        mismatch = actual not in choices
        name = "pump_response_mismatch"
        if mismatch:
            since = self.pending_rules.setdefault(name, mono)
            if mono - since >= grace:
                self.pump_concern.raise_concern(x, choices, self.c)
                self.alarm(name, True, now)
        else:
            self.pending_rules.pop(name, None)
        recovered = self.pump_concern.observe(x, choices, self.c, self.previous)
        # A qualified drop can also resolve an idle-pump advisory on this sample.
        water = self.pump_concern.water
        release = False
        if name in self.s["alarms"]:
            # Restored persisted concerns require fresh positive evidence, never an idle sample.
            if not self.pump_concern.required:
                self.pump_concern.require_available(self.c)
            if recovered and not mismatch:
                if "off" in self.c["panel"]["pump_modes"].values():
                    release = self._retire_reviewed(name, now)
                else:
                    self.alarm(name, False, now)
                    self.pump_concern.reset()
        # Earlier development alarms are folded into the one current response concern.
        for old in list(self.s["alarms"]):
            if (
                old.endswith(("_failed_to_run", "_unexpected_running"))
                or old == "dose_activity_missing"
            ):
                self.pump_concern.require_available(self.c)
                self.s["alarms"][name] = self.s["alarms"].get(name, self.s["alarms"][old])
                self.s["alarms"].pop(old)
                if (self.s.get("last_abnormal") or {}).get("name") == old:
                    self.s["last_abnormal"]["name"] = name
                self.episodes.close([old])
        self.s["pump_concern"] = self.pump_concern.snapshot()
        return water, release

    # Keep loss of alternation independent of sustained demand and its reminder schedule.
    def evaluate_pumping(self, x, now, mono, normal_ready, water):
        reason = self.pumping_watch.observe(x, mono, self.c)
        demand = reason if reason and reason["kind"] == 0 else None
        streak = reason if reason and reason["kind"] == 2 else None
        self.s["pumping_recovery_evidence"] = demand
        self.s["single_pump_evidence"] = streak
        alarms = self.s["alarms"]
        self.alarm(
            "pumping_recovery",
            bool(demand or ("pumping_recovery" in alarms and not normal_ready)),
            now,
        )
        for idle, name in enumerate(wording.IDLE_PUMP_ALARMS, 1):
            observed = bool(streak and streak["pump"] == 3 - idle)
            if not observed and name not in alarms:
                continue
            bit = 1 << (idle - 1)
            if observed and name not in alarms:
                # A drop before the advisory cannot qualify a subsequent recovery.
                self.pump_concern.water &= ~bit
            declared = self.c["panel"]["pump_modes"]["pump%d" % idle] == "off"
            if declared and name in alarms:
                # The switch announcement already explains the change.
                alarms[name]["notified"] = False
            self.alarm(name, observed or (not declared and not (water & bit)), now)

    # Use measured automatic requests and motor current, never the simulator relay position.
    def check_alternating_relay(self, x, now, mono):
        family = "alternating_relay"
        modes = self.c["panel"]["pump_modes"]
        settings = (modes["pump1"], modes["pump2"])
        warning = self.relay_warning
        if warning is not None and warning["settings"] != settings:
            self.relay_warning = warning = None
            self.pending_rules.pop(family, None)

        if not (x["control_power_ok"] and x["auto_supply"] and "off" in settings):
            self.pending_rules.pop(family, None)
            return
        if settings == ("off", "off"):
            if not (x["s1_request"] or x["s2_request"]):
                return
        elif set(settings) == {"off", "auto"}:
            # Only an exclusive S1 request distinguishes the expected lead
            # response. S2 can operate the other pump even with a wrong selection.
            if not x["s1_request"] or x["s2_request"]:
                self.pending_rules.pop(family, None)
                return
            working = 1 + settings.index("auto")
            if x[f"pump{working}_running"]:
                self.relay_warning = None
                self.pending_rules.pop(family, None)
                return
            if any(x[p] for p in ("pump1_running", "pump2_running")):
                self.pending_rules.pop(family, None)
                return
            started = self.pending_rules.setdefault(family, mono)
            if mono - started < self.c["panel"]["response_grace_seconds"]:
                return
        else:
            return

        if warning is None:
            warning = self.relay_warning = {
                "settings": settings,
                "next": mono,
                "sent": False,
                "reminders_sent": 0,
            }
        state = self.s
        if mono < warning["next"] or (
            warning["sent"]
            and not self.reminder_policy.allowed(
                family,
                warning,
                state,
                True,
                now,
                self.c.get("display_timezone", "America/Los_Angeles"),
            )
        ):
            return

        def current():
            return (
                self.relay_warning is warning
                and tuple(modes[p] for p in ("pump1", "pump2")) == settings
            )

        counted = False

        def submitted():
            nonlocal counted
            if repeating and not counted and current():
                counted = True
                self.reminder_policy.submitted(family, warning, state, True)

        repeating = warning["sent"]
        if self.sms(
            now,
            wording.pump_switch_reminder(modes),
            notice_key=(family,),
            is_current=current,
            on_submitted=submitted,
        ):
            warning["sent"] = True
            warning["reminders_sent"] += int(repeating)
            warning["next"] = mono + self.reminder_policy.interval(
                family, warning["reminders_sent"]
            )

    def _pump_update(self, now: float) -> None:
        """Offer one progress batch after submission of the warning, without changing reminders."""
        concern = self.pump_concern
        if not concern.update_pending or not (mask := concern.responding()):
            return
        name = "pump_response_mismatch"
        alarm = self.s["alarms"].get(name)
        if not alarm or self.texts_off or self.household.water_pending or self.relay_warning:
            return
        if not self.episodes.reported(name, alarm):
            return

        from core.homeowner_status import pump_update_allowed

        modes = self.c["panel"]["pump_modes"].copy()

        def current() -> bool:
            """Recheck this same warning at handoff, fallback and each recipient's send."""
            with self.lock:
                return (
                    self.s["alarms"].get(name) is alarm
                    and self.current_sample_valid
                    and concern.responding() == mask
                    and self.c["panel"]["pump_modes"] == modes
                    and not self.household.water_pending
                    and not self.relay_warning
                    and pump_update_allowed(self.snapshot())
                )

        if current() and self.sms(
            now,
            wording.pump_update(mask),
            notice_key=("pump_update",),
            is_current=current,
            commit_guard=current,
        ):
            concern.update_pending = False

    # One explained administrator notice per unresolved concern, through the shared relay.
    def remind_pump_setting(self, now):
        alarms = self.s["alarms"]
        family = next(
            (key for key in ("pump_response_mismatch", *wording.IDLE_PUMP_ALARMS) if key in alarms),
            None,
        )
        if not family:
            self.pump_setting_hint_sent = None
            return
        episode = (family, alarms[family]["since"])
        if (
            self.relay_warning
            or not alarms[family]["notified"]
            or self.pump_setting_hint_sent == episode
            or not self.current_sample_valid
            or not (self.s.get("inputs") or {}).get("control_power_ok")
        ):
            return
        if not any(r.get("administrator") for r in self.subscriptions.cached_records().values()):
            return
        modes = dict(self.c["panel"]["pump_modes"])
        idle = (
            None
            if family == "pump_response_mismatch"
            else wording.IDLE_PUMP_ALARMS.index(family) + 1
        )
        if idle and (
            "high_water" in alarms
            or any(mode != "auto" for mode in modes.values())
            or (alarms[family].get("resumed") and alarms[family]["notified"])
        ):
            return
        off = [i for i, p in enumerate(("pump1", "pump2"), 1) if modes[p] == "off"]

        # Only a relayed text sends its reader to another phone. Fallback goes direct.
        def hint(number=""):
            return wording.pump_setting_hint(
                self.c["system_name"], number, self.s["inputs"], off, idle
            )

        # Recheck the command destination's switch record at queue commitment.
        def current():
            with self.lock:
                return (
                    self.c["panel"]["pump_modes"] == modes
                    and alarms.get(family, {}).get("since") == episode[1]
                    and (not idle or "high_water" not in alarms)
                )

        accepted = self.sms(
            now,
            hint(),
            audience="administrators",
            notice_key=("pump_setting",),
            relay_message=hint(self.c.get("station_number", "")),
            is_current=current,
            commit_guard=current,
        )
        if accepted:
            self.pump_setting_hint_sent = episode

    # Consume one reader result, act on it, then publish a volatile report.
    @monitored(MAIN)
    def step(self, record: dict, now: Optional[float] = None, mono: Optional[float] = None) -> None:
        """Consume one reader result, act on it, then publish a volatile report.

        Tests inject both clocks. `now` is UTC wall time for reports and reminder
        deadlines; `mono` measures elapsed runtime without wall-clock jumps.
        A valid sample requires every profile input as a real boolean: strings such as
        "false" and integers such as 0 are rejected rather than guessed.
        """
        now = self.clock.time() if now is None else now
        mono = self.clock.monotonic() if mono is None else mono
        with self.lock:
            if self.monitor_setup.out_of_service or self.c.get("setup_pending"):
                return
            suspended = self._update_visit(now, mono)
        if suspended:
            self.homeowner.poll()
            self.publish()
            return

        inputs = self._validated_inputs(record)
        # Retirement can complete during validation. Recheck before changing alarms or meters.
        with self.lock:
            if self.monitor_setup.out_of_service:
                return
            self.current_mono = mono
            self.reminder_ready.clear()
            self.current_sample_valid = inputs is not None
            self.s["last_poll"] = now
            if inputs is None:
                self._failed_read(record, now, mono)
            else:
                self._evaluate_sample(inputs, now, mono)
            self._schedule_reports(now, mono)
        self.homeowner.poll()
        self.publish()

    # Under the engine lock, pause once on entry and make reminders due again on exit.
    def _update_visit(self, now: float, mono: float) -> bool:
        suspended = self.visits.active(now)
        previous = self.s.get("monitor_mode")
        if suspended:
            if previous != "PLUMBER":
                self.messages.cancel("operational")
                self.station_link.cancel_events(subscribers_only=True)
                self.pause_observations("PLUMBER")
            self.sample_sequence += 1
            self.s["last_poll"] = now
            self.daily_status.due(now, pumping=False)
        elif previous == "PLUMBER":
            for alarm in self.s["alarms"].values():
                alarm["next_reminder_mono"], alarm["next_reminder_at"] = mono, now
            self.s["monitor_mode"] = "NORMAL"
        else:
            self.s.setdefault("monitor_mode", "NORMAL")
        return suspended

    # Discard unrelated reader fields. Only a qualified Lakeside source can report trip voltage.
    def _validated_inputs(self, record: dict) -> Optional[dict]:
        raw = record.get("inputs")
        if raw is None or not valid_record(record, self.c):
            return None
        trip_voltage = raw.get(SHUNT_TRIP_VOLTAGE)
        inputs = {key: raw[key] for key in names_for(self.c) + OPTIONAL_INPUTS if key in raw}
        if (
            self.c.get("panel_profile") != "sand_filter"
            and type(trip_voltage) is bool
            and (
                capable(self.c, "simulated_equipment")
                or SHUNT_TRIP_VOLTAGE in self.c.get("reader", {}).get("mapping", {})
            )
        ):
            inputs[SHUNT_TRIP_VOLTAGE] = trip_voltage
        return inputs

    # A failed read breaks continuity. Only a fresh reading can clear an existing warning.
    def _failed_read(self, record: dict, now: float, mono: float) -> None:
        self.s["panel_alarm"]["active"] = None
        self.interrupt_high_water_timing()
        self.reset_water_timing()
        if self.input_failure_since is None:
            self.input_failure_since = mono
        error = str(record.get("error", "invalid reader output"))[:256]
        if self.s["quality"] != "unknown" or self.previous is not None:
            self.event(now, "observation_gap", error)
        self.s.update(quality="unknown", last_error=error)
        self._reset_gap_evidence()
        self.s["panel"] = {"quality": "unknown", "reason": "input communication gap"}
        self.activity.interrupt()
        self.activity.partial = True
        self.previous, self.last_mono = None, None
        self.run_seconds = dict.fromkeys(self.run_seconds, 0)

        self.alarm(
            "input_communication_failure",
            mono - self.input_failure_since >= 30
            or "input_communication_failure" in self.s["alarms"],
            now,
        )
        if "input_communication_failure" in self.s["alarms"]:
            category = record.get("failure_category")
            if category not in ("timeout", "invalid", "io", "unknown"):
                category = "invalid" if record.get("ok") is True else "unknown"
            self.monitor_problem("input_communication_failure", (category,), now)
        # Keep reminders alive without treating missing data as a clear.
        # Copy the keys because alarm() can modify the alarm dictionary.
        for name in list(self.s["alarms"]):
            if name != "input_communication_failure":
                self.alarm(name, True, now)

    # Keep all decisions for one valid sample together under the engine lock.
    def _evaluate_sample(self, inputs: dict, now: float, mono: float) -> None:
        dt = self._begin_sample(now, mono)
        self._record_input_changes(inputs, now, mono)
        normal_ready = self._check_water_and_panel_alarm(inputs, now, mono, dt)

        # Observe the panel once. Pump warnings need the causes from this reading.
        panel = self.panel.observe(inputs, mono)
        panel["request_responses"] = request_responses(inputs, self.previous, self.s["panel"])
        self.s["panel"] = panel
        self._observe_pumps(inputs, now, mono, dt, normal_ready)
        water, release = self.evaluate_panel(inputs, now, mono, panel=panel)
        if self.c.get("pumping_watch", {}).get("enabled", True):
            self.evaluate_pumping(inputs, now, mono, normal_ready, water)
        else:
            self._check_lag_frequency(inputs, now, mono)
        self._check_pump_maintenance(inputs, now, mono)
        self.evaluate_extra_pumping(inputs, now, mono, normal_ready)
        self._check_automatic_supply(inputs, panel, now, mono)

        # The relay check needs fresh inputs. Keep the old baseline until checks finish.
        self.s.update(inputs=inputs, quality="good", last_error=None, last_good=now)
        self.last_good_mono = mono
        # Power restoration depends on permission, water level and faults from this same poll.
        self.alarm("control_power_failure", not inputs["control_power_ok"], now)
        self.check_alternating_relay(inputs, now, mono)
        self.alarm("input_communication_failure", False, now)
        self.monitor_problem("input_communication_failure", None, now)
        self.previous, self.last_mono = inputs.copy(), mono
        if release and not self.texts_off:
            self.household.pump_release(mono)
        self._pump_update(now)

    # Both a failed read and a stalled poll break the evidence needed to time transitions.
    def _reset_gap_evidence(self) -> None:
        for stats in self.s["pumps"].values():
            stats["last_run_time_uncertain"] = True
        self._interrupt_observers()
        self.last_panel_signature = None
        self.pending_rules.clear()

    # Start a valid sample and return the elapsed time we can credit to the meters.
    def _begin_sample(self, now: float, mono: float) -> float:
        self.input_failure_since = None
        self.sample_sequence += 1
        dt = 0 if self.last_mono is None else max(0, mono - self.last_mono)
        # Even successful reads cannot justify crediting an unexpectedly
        # long interval after a stalled process. This cutoff is provisional.
        if (
            self.previous is not None
            and dt > self.c["reader_timeout_seconds"] + 2 * self.c["poll_seconds"]
        ):
            self.interrupt_high_water_timing()
            self.reset_water_timing()
            self.event(now, "observation_gap", "polling stalled; unobserved interval excluded")
            self._reset_gap_evidence()
            # The current reading is valid. Start a baseline now, without a failed-read alarm.
            self.activity.partial = True
            self.previous = None
            self.run_seconds = dict.fromkeys(self.run_seconds, 0)
            return 0
        return dt

    # Keep a minimum age for each signal and distinguish a baseline from a witnessed change.
    def _record_input_changes(self, inputs: dict, now: float, mono: float) -> None:
        names = names_for(self.c)
        for key in names:
            if key in ("pump1_running", "pump2_running"):
                continue
            prior = self.float_history.get(key)
            if prior is None or prior["value"] != inputs[key]:
                self.float_history[key] = {
                    "value": inputs[key],
                    "since_mono": mono,
                    "change_observed": prior is not None,
                }
        if self.previous is None:
            self.event(now, "input_baseline", json.dumps(inputs))
            return
        for key in names:
            if inputs[key] != self.previous[key]:
                self.event(now, "input_changed", "%s=%s" % (key, inputs[key]))

    # Give High Water priority and share the same normal-level decision with pump checks.
    def _check_water_and_panel_alarm(
        self, inputs: dict, now: float, mono: float, dt: float
    ) -> bool:
        if "panel_alarm" in inputs:
            self._meter_panel_alarm(inputs["panel_alarm"], dt)
        normal_ready = self.qualify_normal_level(inputs, mono)
        if inputs["control_power_ok"]:
            self.observe_high_water(inputs["high_water"], now, mono)
        else:
            self.interrupt_high_water_timing()
        self.alarm("high_water", self.high_water_active(inputs, normal_ready), now)
        self._qualify_relief(inputs, mono)
        # A powered trip command is a separate event. Only a valid off reading rearms it.
        trip_voltage = inputs.get(SHUNT_TRIP_VOLTAGE)
        if trip_voltage is True and inputs["high_water"] and inputs["control_power_ok"]:
            self.s["high_water_condition"]["well_trip"] = True
        self.observe_shutoff(trip_voltage, now)
        if "panel_alarm" in inputs:
            if inputs["control_power_ok"] and not inputs["auto_supply"]:
                self.pending_rules.setdefault("automatic_supply_failure", mono)
            elif "automatic_supply_failure" not in self.s["alarms"]:
                self.pending_rules.pop("automatic_supply_failure", None)
            self.alarm("panel_alarm", inputs["panel_alarm"] and not inputs["high_water"], now)
        return normal_ready

    # Count panel alarm episodes separately from the time known to be active.
    def _meter_panel_alarm(self, active: bool, dt: float) -> None:
        meter = self.s["panel_alarm"]
        if active and meter["active"] is not True:
            meter["count"] += 1
        if active and meter["active"] is True and self.previous is not None:
            meter["seconds"] += dt
        meter["active"] = active

    # Update each pump's meter before its warning, then assess cycling across both pumps.
    def _observe_pumps(
        self, inputs: dict, now: float, mono: float, dt: float, normal_ready: bool
    ) -> None:
        self.activity.observe(self.previous, inputs, self.c["panel"]["pump_modes"], now, mono, dt)
        for index, pump in enumerate(("pump1", "pump2")):
            key = pump + "_running"
            running = inputs[key]
            stats = self.s["pumps"][pump]
            if self.previous is None:
                # First sight of a running pump is not an observed start.
                stats["run_start_observed"] = False
            elif self.previous[key] and running:
                # Only count intervals bracketed by running samples.
                stats["observed_runtime_seconds"] += dt
                self.run_seconds[pump] += dt
            elif running:
                stats["starts"] += 1
                self.cycling.start(index, mono)
                stats["run_start_observed"] = True
                self.run_seconds[pump] = 0
                self.event(now, "pump_started", pump)
            elif self.previous[key]:
                # The final partial interval has unknown duration.
                self.event(
                    now,
                    "pump_stopped",
                    "%s observed_run_seconds=%.3f" % (pump, self.run_seconds[pump]),
                )
                self.run_seconds[pump] = 0
                stats["run_start_observed"] = False
            if running:
                stats["last_seen_running"] = now
                stats["last_run_time_uncertain"] = False
            stats["running"] = running
            stats["current_observed_run_seconds"] = self.run_seconds[pump]
            # A gap resets continuous runtime but cannot establish normal water level.
            alarm = pump + "_long_run"
            self.alarm(
                alarm,
                (running and self.run_seconds[pump] >= self.c["long_run_seconds"])
                or (alarm in self.s["alarms"] and not normal_ready),
                now,
            )
        prior = self.s["alarms"].get("pump_cycling", {})
        levels = self.cycling.observe(mono, prior.get("evidence"))
        self.alarm("pump_cycling", any(levels), now, levels)

    # With the pumping watch disabled, count rising request signals, regardless of motor current.
    def _check_lag_frequency(self, inputs: dict, now: float, mono: float) -> None:
        lag_key = "lag_output" if self.c.get("panel_profile") == "sand_filter" else "s2_request"
        if self.previous is not None and inputs[lag_key] and not self.previous[lag_key]:
            self.s["lag_starts"].append(now)
            self.s["lag_starts"] = self.s["lag_starts"][-self.c["lag_start_limit"] :]
        # Drop expired entries, including future entries after a backward
        # wall-clock correction. This window uses wall time in the prototype.
        self.s["lag_starts"] = [
            t for t in self.s["lag_starts"] if now - self.c["lag_window_seconds"] <= t <= now
        ]
        held = (
            self.s["alarms"].get("frequent_lag_float", {}).get("resumed")
            and mono - self.started_mono < self.c["lag_window_seconds"]
        )
        self.alarm(
            "frequent_lag_float",
            len(self.s["lag_starts"]) >= self.c["lag_start_limit"] or held,
            now,
        )

    # A declared OFF setting acknowledges maintenance without proving a repair.
    def _check_pump_maintenance(self, inputs: dict, now: float, mono: float) -> None:
        maintenance = self.maintenance_watch.observe(inputs, mono, self.c, self.s["alarms"])
        for i, active in enumerate(maintenance):
            name = "maintenance_pump%d" % (i + 1)
            if self.c["panel"]["pump_modes"]["pump%d" % (i + 1)] == "off":
                if name in self.s["alarms"]:
                    self.s["alarms"][name]["notified"] = False
                self.s["alarms"].pop(name, None)
                self.reminder_ready.discard(name)
                self.episodes.close([name])
            else:
                self.alarm(name, active, now)

    # Keep an active warning until both supply signals have stayed healthy for five minutes.
    def _check_automatic_supply(self, inputs: dict, panel: dict, now: float, mono: float) -> None:
        active = "automatic_supply_failure" in self.s["alarms"]
        uncertain = not inputs["auto_supply"] or not inputs["control_power_ok"]
        # Reuse gap/reset handling; interruptions never count as stable recovery.
        if uncertain or not active:
            self.pending_rules.pop("automatic_supply_recovery", None)
        recovering = active and (
            uncertain
            or mono - self.pending_rules.setdefault("automatic_supply_recovery", mono) < 300
        )
        if not recovering:
            self.pending_rules.pop("automatic_supply_recovery", None)
        self.delayed_alarm(
            "automatic_supply_failure",
            panel["auto_supply_failed"] or recovering,
            now,
            mono,
            self.c["panel"]["response_grace_seconds"],
        )

    # Run reminders and scheduled status after every normal poll, including failed reads.
    def _schedule_reports(self, now: float, mono: float) -> None:
        self.send_reminders(now, mono)
        if self.current_sample_valid:
            self.remind_pump_setting(now)
        self.problem_details.observe(self.s, self.c, now)
        scheduled = self.daily_status.due(
            now,
            pumping=self.current_sample_valid
            and any(self.s["inputs"][p + "_running"] for p in ("pump1", "pump2")),
        )
        # Retain legacy interval baselines for diagnostics; homeowner check-ins are weekly.
        if self.daily_status.state.get("baseline") is None and not scheduled:
            self.daily_status.state["baseline"] = periodic_baseline(
                self.snapshot(now=now, mono=mono)
            )
        self.announce_startup(now)
        if (
            scheduled
            and not self.texts_off
            and self.subscriptions.cached_recipients(routine_status=True)
            and not (self.c.get("station_role") == "sand_filter" and self.station_link.active)
        ):
            snapshot = self.snapshot(now=now, mono=mono)
            self.homeowner.request(weekly=True)
            self.daily_status.state["baseline"] = periodic_baseline(snapshot)
            self.s["last_heartbeat"] = now
