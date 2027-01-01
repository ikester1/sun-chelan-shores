"""Check durable visit changes against real acquisition and scheduling threads."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import patch

from core.durable_records import write_pair
from tests.station_fixture import OWNER, StationPair


class VisitConcurrencyTests(StationPair):
    # Keep both appointment dates available independent of the host calendar.
    def setUp(self):
        clock = patch("time.time", return_value=1800000000)
        clock.start()
        self.addCleanup(clock.stop)
        super().setUp()

    # Hold the actual PUMP owner lock until the browser has entered the command gate.
    def test_browser_plumber_and_pump(self):
        from core.administration import Control
        from pathlib import Path

        path = Path(self.folder.name) / "settings.json"
        path.write_bytes(Path("targets/simulator/config.json").read_bytes())
        control = self.a.control = Control(self.a, path)
        dispatch = control._dispatch
        for data in ({"date": "2027-11-03"}, {"argument": "CANCEL"}):
            admitted = Event()

            # Signal only once the browser owns the installation command gate.
            def observe(action, arguments, admitted=admitted):
                admitted.set()
                return dispatch(action, arguments)

            with patch.object(control, "_dispatch", observe), ThreadPoolExecutor(2) as pool:
                with control.lock:
                    browser = pool.submit(control.handle, "plumber", data, control.csrf)
                    self.assertTrue(admitted.wait(2))
                    # A bound here also releases the lock on regression, avoiding a hung suite.
                    self.assertIn("message", browser.result(2))
                    self.a.receive_sms(OWNER, "PUMP 1 OFF")
                self.assertEqual(self.a.visits.visit[1], data.get("date", ""))

    # Flash writes cannot hold the engine lock or make an uncommitted date visible.
    def test_schedule_and_poll(self):
        writing, release = Event(), Event()

        # Hold just the first appointment write while allowing real input and peer activity.
        def slow(*args):
            writing.set()
            if not release.wait(5):
                raise TimeoutError()
            return write_pair(*args)

        with patch("core.visits.write_pair", side_effect=slow), ThreadPoolExecutor(3) as pool:
            job = pool.submit(self.a.receive_sms, OWNER, "PLUMBER Nov 3")
            try:
                self.assertTrue(writing.wait(2))
                pool.submit(self.read_panel, self.a, high_water=True).result(2)
                self.assertIn("high_water", self.a.s["alarms"])
                self.assertIsNone(self.a.station_link.exchange()["visit"])
                cancellation = pool.submit(self.a.receive_sms, OWNER, "PLUMBER CANCEL")
            finally:
                release.set()
            job.result(2)
            cancellation.result(2)
        self.assertFalse(self.a.visits.times)
        self.assertGreater(self.a.visits.visit[0], 0)

    def test_visit_committed_during_validation(self):
        """A newly saved visit must block even the sample already being validated."""
        entered, release = Event(), Event()
        validate = self.a._validated_inputs

        def delayed(record):
            """Allow the service command to finish before returning the panel inputs."""
            entered.set()
            if not release.wait(5):
                raise TimeoutError()
            return validate(record)

        with (
            patch("time.time", return_value=1800043200),
            patch.object(self.a, "_validated_inputs", delayed),
            ThreadPoolExecutor(2) as pool,
        ):
            poll = pool.submit(self.read_panel, self.a, high_water=True, pump1_running=True)
            try:
                self.assertTrue(entered.wait(2))
                pool.submit(self.a.visits.command, "today").result(2)
                self.assertTrue(self.a.visits.active(1800043200))
            finally:
                release.set()
            poll.result(2)
        self.assertEqual(self.a.s["monitor_mode"], "PLUMBER")
        self.assertNotIn("high_water", self.a.s["alarms"])
        self.assertEqual(self.a.s["pumps"]["pump1"]["starts"], 0)

    # Flash failure must preserve the previously published visit and skip the new confirmation.
    def test_failed_reschedule(self):
        self.a.receive_sms(OWNER, "PLUMBER Nov 3")
        published = self.a.visits.visit
        with patch("core.visits.write_pair", side_effect=OSError("full")):
            self.assertIn("Unable to save", self.a.receive_sms(OWNER, "PLUMBER Jan 9"))
        self.assertEqual(self.a.visits.visit, published)
