"""Shared runtime assembly; the caller owns real or simulated scheduling."""

from core.administration import Control
from core.power_cycle import Planner
from core.sms_queues import Incoming


class RuntimeSession:
    # Bind common observation, command and recovery owners to one engine.
    def __init__(self, engine, config_path, receive=None):
        self.engine = engine
        self.planner = Planner()
        engine.control = Control(engine, config_path)
        self.incoming = engine.incoming_sms = Incoming(
            receive or engine.receive_sms, installation=engine.monitor_setup.installation
        )
        watch = getattr(engine, "deadlines", None)
        self.incoming.deadlines = engine.messages.deadlines = watch

    # Process one observation through the same policy on both schedulers.
    def observe(self, record, wall, mono):
        self.engine.control.process_reading(record, wall, mono)
        return self.planner.observe(self.engine, record, wall, mono)

    # Identify pending work requiring observations at the normal cadence.
    def observation_pending(self):
        e = self.engine
        with e.lock:
            return (
                e.previous is None
                or e.confirmation.pending
                or bool(e.homeowner.pending)
                or e.input_failure_since is not None
                or bool(e.s["alarms"])
                or "lag" in e.water_levels
                or bool(e.pending_rules)
                or e.visits.active(e.clock.time())
                or bool(e.pairing.op)
            )

    # Expose existing owner deadlines in operational monotonic units.
    def deadline_candidates(self, wall, mono, idle_until):
        from core.power_cycle import next_annual_check

        e = self.engine
        candidates = [e.counter_store.next_due, mono + e.daily_status.next_check_after(wall) - wall]
        candidates.extend(e.visits.deadlines(wall, mono))
        candidates.extend(e.station_link.deadline_candidates())
        candidates.extend(e.self_text.deadline_candidates())
        candidates.extend(e.messages.deadline_candidates(idle_until))
        candidates.extend(e.communication_tests.deadline_candidates())
        annual = next_annual_check(e.c, wall)
        if annual is not None:
            candidates.append(mono + annual - wall)
        return candidates
