"""Homeowner notification boundaries using real rules/queues and isolated state."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event
import copy
import json
from pathlib import Path
import tempfile
import unittest
from core.administration import Control
from core.configuration import load
from targets.simulator.adapter import prepare_incoming_sms
from tests.observations import SettledEngine, sample, sand
from tests.private_station import Clock, private_root, standalone


class PairedDelivery(unittest.TestCase):
    engine_type = SettledEngine

    # Isolate both stations and use the ordinary protocol and message queue.
    def setUp(self):
        self.prepare_pair()
        self.tick(0)
        self.b.subscriptions.save(self.a.subscriptions.cached_records())
        self.delivered.clear()

    def prepare_pair(self, origin: int | None = None) -> None:
        """Build a private subscribed pair before any observations or synthetic test samples."""
        self.temp = tempfile.TemporaryDirectory(dir="/dev/shm")
        self.addCleanup(self.temp.cleanup)
        self.clock = Clock(origin)
        self.engines = []
        self.delivered = []
        for i, filename in enumerate(("config.json", "mountainside-config.json")):
            c = load(Path("targets/simulator") / filename)
            d = str(Path(self.temp.name) / str(i))
            Path(d).mkdir()
            c.update(
                volatile_directory=d,
                subscriptions_file=d + "/phones",
                counter_snapshot_directory=d + "/totals",
                recipients=[],
            )
            self.engines.append(self.engine_type(c, clock=self.clock))
        self.a, self.b = self.engines
        self.phone = "+12065550101"
        self.a.subscriptions.command(self.phone, "SUBSCRIBE Owner")
        self.a.subscriptions.command(self.phone, "UPDATES OFF")

    # Deliver complete protocol packets across the target boundary, recording human texts only.
    def flush(self, disconnected=False, *, failed_sender=None):
        for _ in range(3000):
            progressed = False
            for i, e in enumerate(self.engines):
                other = self.engines[1 - i]

                # Substitute only cellular transport, retaining common parsing and queue behavior.
                def send(number, text, stamp, e=e, other=other):
                    if number == other.c["station_number"]:
                        if not disconnected:
                            other.receive_sms(
                                e.c["station_number"], prepare_incoming_sms(text, {})["message"]
                            )
                    elif e is failed_sender:
                        raise OSError("Household submission failed")
                    elif number == self.phone:
                        self.delivered.append(text)
                    elif number == e.c["station_number"]:
                        e.receive_sms(number, text)
                    return "TEST_ONLY"

                progressed |= e.messages.send_one(send, e.lock)
            if not progressed:
                return
        self.fail("Protocol did not quiesce")

    # Feed valid profile-specific observations and then service actual asynchronous work.
    def tick(self, t, changes=None, invalid=False, disconnected=False):
        self.clock.t = t
        lift = {"ok": False, "error": "gap"} if invalid else sample(**(changes or {}))
        for engine, record in ((self.a, lift), (self.b, sand())):
            engine.step(record)
            engine.check_storage()
            engine.messaging_progress()
        self.flush(disconnected)
        for e in self.engines:
            e.homeowner.poll()
        self.flush(disconnected)

    # Strip station headings so delivery checks can compare the message bodies.
    @property
    def delivered_bodies(self):
        return [message.partition("\n")[2] for message in self.delivered]


class StandaloneDelivery(unittest.TestCase):
    engine_type = SettledEngine

    # Use one real configuration, private files and four subscribed households.
    def setUp(self):
        self.root = private_root(self)
        self.clock = Clock(origin=1794600000)
        self.c = standalone(self.root)
        self.e = self.engine_type(self.c, clock=self.clock)
        self.phones = ["+1206555010" + str(i) for i in range(1, 5)]
        for i, number in enumerate(self.phones):
            self.e.subscriptions.command(number, "SUBSCRIBE Owner" + str(i))
        self.log = []
        self.flush()
        self.log.clear()

        self.normal = sample()["inputs"]
        self.high = sample(
            lead_request=True,
            s1_request=True,
            s2_request=True,
            high_water=True,
            pump1_running=True,
            pump2_running=True,
        )["inputs"]

    # Bind the real controller only for tests that exercise its service or visitor API.
    def controller(self) -> Control:
        path = self.root / "config.json"
        path.write_text(json.dumps(self.e.c))
        return Control(self.e, path)

    # Count successful transport submissions without any real modem or phones.
    def flush(self, fail=None):
        # Record a submission unless this recipient has a simulated outage.
        def send(number, text, stamp):
            if number == fail:
                raise OSError("No cellular submission")
            self.log.append((number, text))
            return "TEST_ONLY"

        while self.e.messages.send_one(send, self.e.lock):
            pass

    # Feed fresh observations through the actual monitoring path.
    def tick(self, t, inputs=None):
        self.clock.t = t
        self.e.step({"ok": True, "inputs": self.high if inputs is None else inputs})
        self.flush()

    # Abruptly discard the engine without a shutdown checkpoint.
    def reboot(self):
        self.e = self.engine_type(self.c, clock=self.clock)

    # Return only one household's actual successful submissions.
    def personal(self):
        return [text.partition("\n")[2] for number, text in self.log if number == self.phones[0]]


class SandFilterDelivery(unittest.TestCase):
    # Keep engine state, clocks and submitted messages entirely private.
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir="/dev/shm")
        self.addCleanup(self.temp.cleanup)
        self.clock = Clock()
        self.log = []
        self.c = load("targets/simulator/mountainside-config.json")
        self.c.update(
            partner={"number": ""},
            volatile_directory=self.temp.name,
            subscriptions_file=self.temp.name + "/phones",
            counter_snapshot_directory=self.temp.name + "/totals",
            recipients=[],
        )
        self.e = SettledEngine(copy.deepcopy(self.c), clock=self.clock)
        self.phone = "+12065550101"
        self.e.subscriptions.command(self.phone, "SUBSCRIBE Owner")
        self.e.subscriptions.command(self.phone, "UPDATES OFF")
        self.e.outbox.clear()

    # Evaluate a real fresh sample and submit queued messages through the production queue.
    def step(self, t, **changes):
        self.clock.t = t
        self.e.step(sand(**changes))

        # Collect only homeowner texts sent to this subscriber.
        def send(n, text, stamp):
            # These assertions count panel warnings/recovery, not the separately tested coordination invitation.
            body = text.partition("\n")[2]
            if n == self.phone:
                self.log.append(body)
            return "TEST_ONLY"

        while self.e.messages.send_one(send, self.e.lock):
            pass


class DeliveryRace(unittest.TestCase):
    # Let the chosen send finish validation, then run a cooperating thread before commitment.
    def between_validation_and_commit(self, engine, record, change):
        validated, release = Event(), Event()
        submissions = []
        validation_key = "_is_current" if record.get("_is_current") else "_prepare"
        validate = record[validation_key]

        # Pause after checking the message while the test changes the observation.
        def pause_after_validation():
            value = validate()
            validated.set()
            if not release.wait(8):
                raise TimeoutError("Regression test did not release the sender")
            return value

        # Capture only messages that survived final validation.
        def send(number, text, stamp):
            submissions.append((number, text))
            return "TEST_ONLY"

        record[validation_key] = pause_after_validation
        with ThreadPoolExecutor(max_workers=2) as workers:
            result = workers.submit(engine.messages.send_one, send, engine.lock)
            try:
                self.assertTrue(validated.wait(4), "The recovery did not reach send validation")
                workers.submit(change).result(timeout=4)
            finally:
                release.set()
            self.assertTrue(result.result(timeout=4))
        return submissions
