"""Private station engines with controlled transport and optional enrollment."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from core.administration import Control
from core.configuration import load, merge
from tests.observations import SettledEngine
from targets.simulator.adapter import prepare_incoming_sms
from tests.observations import sample, sand

A, B, OWNER, OTHER = "+12065550180", "+12065550181", "+12065550101", "+12065550102"


class StationPair(unittest.TestCase):
    # Give both real engines private files and a controllable elapsed clock.
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(dir="/dev/shm")
        self.addCleanup(self.folder.cleanup)
        self.clock = patch("time.monotonic", return_value=1000)
        self.mono = self.clock.start()
        self.addCleanup(self.clock.stop)
        from core.configuration import profile_defaults

        defaults = json.loads(Path("core/defaults.json").read_text())
        self.engines = []
        for i, role in enumerate(("lakeside", "sand_filter")):
            base = Path(self.folder.name) / role
            c = merge(
                merge(defaults, profile_defaults(role)),
                dict(
                    target="simulator",
                    station_role=role,
                    panel_profile=role,
                    station_number=(A, B)[i],
                    partner={
                        "name": ("Sand Filter Monitor", "Lakeside Monitor")[i],
                        "number": (B, A)[i],
                        "reply_seconds": 30,
                        "interval_seconds": 86400,
                    },
                    volatile_directory=str(base / "ram"),
                    subscriptions_file=str(base / "phones.txt"),
                    counter_snapshot_directory=str(base / "counters"),
                    status_max_bytes=8192,
                ),
            )
            if i:
                c["long_run_seconds"] = 660
            (base / "ram").mkdir(parents=True)
            self.engines.append(SettledEngine(c))
        self.a, self.b = self.engines
        self.a.subscriptions.command(OWNER, "SUBSCRIBE Alice")
        self.a.subscriptions.command(OWNER, "UPDATES ON")
        self.a.subscriptions.set_administrator(OWNER, True)
        self.a.subscriptions.command(OTHER, "SUBSCRIBE Bob")
        self.read_panel(self.a)
        self.read_panel(self.b)

    # Feed a full observation in the receiving engine's panel schema, including after restart.
    def read_panel(self, engine: SettledEngine, **inputs: bool) -> None:
        reading = {"lakeside": sample, "sand_filter": sand}[engine.c["panel_profile"]]
        engine.step(reading(**inputs))

    # Deliver through the real queue and firmware word/case emulation, not a peer shortcut.
    def flush(self, drop_ack=False):
        for _ in range(3000):
            progressed = False
            for index, engine in enumerate(self.engines):
                other = self.engines[1 - index]

                # Sender closure performs only the target boundary; core protocol stays unchanged.
                def send(number, text, stamp, other=other, engine=engine):
                    if number == other.c["station_number"] and not drop_ack:
                        incoming = prepare_incoming_sms(text, {})["message"]
                        other.receive_sms(engine.c["station_number"], incoming)
                    return "TEST_ONLY"

                progressed |= engine.messages.send_one(send, engine.lock)
            if not progressed:
                return
        self.fail("Message exchange did not quiesce")

    # Exchange startup status and replicate the authority list.
    def connect(self):
        for engine in self.engines:
            engine.station_link.poll()
        self.flush()
        self.a.station_link.poll()
        self.flush()


class EnrollmentPair(StationPair):
    # Prepare one existing monitor and one unregistered replacement.
    def configure(self, old, fresh):
        for engine in self.engines:
            engine.pairing.commit({"service": "absent"})
            path = Path(engine.c["subscriptions_file"]).parent / "config.json"
            template = "mountainside-config.json" if engine is self.b else "config.json"
            path.write_text(json.dumps({**load("targets/simulator/" + template), **engine.c}))
            engine.control = Control(engine, path)
        if old is self.b:
            self.b.subscriptions.save(self.a.subscriptions.cached_records())
        fresh.subscriptions.save({})

    # Prove texting works before completing enrollment with the registered owner.
    def enroll(self, old, fresh):
        fresh.monitor_setup.begin(old.c["station_number"], False)
        self.flush()
        self.assertIn("Two-way texting works", fresh.monitor_setup.view()["message"])
        self.assertFalse(old.monitor_setup.invitation)
        self.mono.return_value += 16
        fresh.monitor_setup.begin(old.c["station_number"], True)
        self.flush()
        code = fresh.monitor_setup.view()["approval"]
        self.assertTrue(code)
        self.assertIn("registered administrator", old.receive_sms(OTHER, "MONITOR APPROVE " + code))
        self.assertIn("Approval received", old.receive_sms(OWNER, "MONITOR APPROVE " + code))
        self.flush()
        self.assertTrue(all(engine.station_link.active for engine in self.engines))
        self.assertEqual(old.monitor_setup.key, fresh.monitor_setup.key)
        self.assertIn(OWNER, fresh.subscriptions.cached_records())
        self.mono.return_value += 1
        self.read_panel(self.a)
        self.read_panel(self.b)
        self.flush()
        self.a.homeowner.poll()
        self.flush()
        self.assertTrue(
            any(
                "monitors are connected." in message["message"] and message["recipient"] == OWNER
                for message in self.a.outbox
            )
        )


class StandaloneStation(unittest.TestCase):
    # Allocate one private station, its configuration and the actual shared controller.
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(dir="/dev/shm")
        self.addCleanup(self.folder.cleanup)
        root = Path(self.folder.name)
        self.c = load("targets/simulator/config.json")
        self.c.update(
            volatile_directory=str(root),
            subscriptions_file=str(root / "phones"),
            counter_snapshot_directory=str(root / "counters"),
            station_role="standalone",
            partner={"number": ""},
            recipients=[],
        )
        self.path = root / "config.json"
        self.path.write_text(json.dumps(self.c))
        self.e = SettledEngine(self.c)
        self.e.control = Control(self.e, self.path)
        self.admin = "2065550101"
        self.e.subscriptions.command(self.admin, "SUBSCRIBE plumber")
        self.e.subscriptions.set_administrator(self.admin, True)
