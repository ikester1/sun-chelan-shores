"""First-install and late-pairing coverage through real engine and SMS queues."""

from datetime import datetime
from pathlib import Path

from core.configuration import load
from targets.simulator.adapter import prepare_incoming_sms
from targets.simulator.scheduler import Schedule
from tools.long_run_simulation import Clock, QuietEngine, ZONE, inputs
from tests.station_fixture import A, B, OTHER, OWNER
from tests.observations import sand

HIGH_WATER = inputs(
    high_water=True, lead_float=True, lag_float=True, pump1_running=True, pump2_running=True
)


class LiftStationHarness:
    """Start a real Lift Station role with its own files and no other engine."""

    # Keep a fixed schedule for ordinary fixtures and accept a recorded endurance seed.
    def __init__(self, directory, *, configured_peer=False, schedule=None):
        self.schedule = schedule or Schedule()
        self.directory = directory
        self.clock = Clock(datetime(2026, 10, 25, 9, 59, 59, tzinfo=ZONE).timestamp())
        self.lift_config = self.config("config.json", A)
        if configured_peer:
            self.lift_config["partner"].update(
                number=B, name="Sand Filter", reply_seconds=30, interval_seconds=86400
            )
            self.lift_config["partner"].pop("service")
        self.lift = QuietEngine(self.lift_config, clock=self.clock)
        self.peer = None
        self.delivered = []
        self.wire = []

    # Preserve target role/profile while isolating storage, transport and peer identity.
    def config(self, filename, number):
        base = self.directory / number
        base.mkdir()
        config = load(Path("targets/simulator") / filename)
        config.update(
            station_number=number,
            partner={"service": "absent"},
            volatile_directory=str(base / "ram"),
            subscriptions_file=str(base / "phones.txt"),
            counter_snapshot_directory=str(base / "counters"),
            recipients=[],
        )
        return config

    # Use the same transport boundary for normal sends and the late pairing transaction.
    def flush(self):
        engines = (self.lift, self.peer) if self.peer is not None else (self.lift,)
        for turn in range(1, 1001):
            progressed = False
            for engine in self.schedule.order(self.clock.seconds, engines, turn):
                engine.messaging_progress()

                # The test modem delivers only to a station that exists in this scenario.
                def submit(number, text, stamp, source=engine.c["station_number"]):
                    if number in (A, B):
                        self.wire.append((source, number, text))
                        receiver = self.lift if number == A else self.peer
                        if receiver is not None:
                            receiver.receive_sms(source, prepare_incoming_sms(text, {})["message"])
                    else:
                        self.delivered.append((number, text, stamp))
                    return "TEST_ONLY"

                progressed |= engine.messages.send_one(submit, engine.lock)
            if not progressed:
                return
        raise AssertionError("SMS queues failed to quiesce")

    # Use real sampled inputs and the existing counter checkpoint schedule.
    def tick(self, when, record=None):
        self.clock.seconds = when
        jobs = ["lift", "progress", "storage"]
        if self.peer is not None:
            jobs.append("peer")
        for job in self.schedule.order(when, jobs):
            if job == "lift":
                self.lift.step(inputs() if record is None else record)
            elif job == "peer":
                self.peer.step(sand())
            elif job == "progress":
                self.lift.messaging_progress()
            else:
                self.lift.check_storage()
                self.lift.checkpoint_counters(self.clock.time(), when)
        self.flush()

    # Inject an ordinary homeowner command using the installed SMS hook transform.
    def text(self, number, command):
        return self.lift.receive_sms(number, prepare_incoming_sms(command, {})["message"])

    # Keep both an updates subscriber and a warnings-only subscriber on the Lift Station.
    def enroll(self):
        self.text(OWNER, "SUBSCRIBE Casey")
        self.text(OTHER, "SUBSCRIBE Morgan")
        self.text(OTHER, "UPDATES OFF")
        self.lift.subscriptions.set_administrator(OWNER, True)

    # Simulate an orderly reboot with storage intact, excluding any old RAM evidence.
    def restart(self):
        self.lift.checkpoint_counters(self.clock.time(), self.clock.seconds, shutdown=True)
        self.lift = QuietEngine(self.lift_config, clock=self.clock)

    # Create the second monitor only when it is actually installed.
    def install_peer(self):
        self.peer = QuietEngine(self.config("mountainside-config.json", B), clock=self.clock)
        self.peer.step(sand())
        self.lift.pairing.command(OWNER, "PAIR ADD " + B, web=True)
        self.flush()
        self.peer.pairing.command(OWNER, "PAIR CONFIRM " + self.lift.pairing.op["code"], web=True)
        self.flush()
