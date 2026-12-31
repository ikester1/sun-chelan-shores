"""Independent raw observation and ownership checks for the workstation-only simulator link."""

from threading import Event, Thread
from unittest.mock import patch

from core.stall_watch import MAIN
from simulator_link.fixture_input import Feed, Source, GAP, UNAVAILABLE, source_for
from targets.simulator.introduction import IntroductionSession
from targets.simulator.simulation_clock import read_control, view
from tests.simulator_fixture import SimulatorPair


def snapshot(second=10, word=0x140, events=(), run="A", total=None):
    """Supply physical words by hand, deliberately contradicting any diagnostic text."""
    return dict(
        metadata={"run": run},
        state=dict(
            run=run,
            calendar=0,
            wall=1760000000 + second,
            zone="America/Los_Angeles",
            second=second,
            word=word,
            speed=60,
            mode="exercise",
            level=43,
            time="06:00",
            faults={},
            running=[True, True],
            monitor={"alarms": ["wrong"]},
        ),
        total=len(events) if total is None else total,
        events=[dict(id=i + 1, second=t, word=w) for i, (t, w) in enumerate(events)],
    )


class LinkTests(SimulatorPair):
    def setUp(self):
        """Leave monitor, peer, scheduler and sender in the ordinary test-only pair."""
        super().setUp()
        self.link = Source(self.root / "url")
        self.feed = Feed(8090, snapshot())
        self.lift, self.sand = self.pair.stations
        self.engine = self.lift.engine
        self.engine.subscriptions.command("+12065550101", "SUBSCRIBE Morgan")
        with patch.object(self.feed, "adopt"):
            self.link.select(self.pair, 0, self.feed)

    def test_clock_and_applied_inputs_share_one_instant(self):
        """Advance during page assembly. The reported time and fixture cursor must agree."""
        session = IntroductionSession(self.paths, lambda _: self.pair, None, None)
        session.input_source = self.link
        before = self.pair.clock.wall

        def progress():
            """Model a poll while the page is reading introductory presentation state."""
            with self.pair.clock.lock:
                self.feed.advance(self.pair, snapshot(11))
            return {}

        with patch.object(session, "snapshot", side_effect=progress):
            page = view(self.c)
        cursor = page["fixture"]
        self.assertEqual(self.pair.clock.wall, before + 1)
        self.assertEqual(page["now"] - before, cursor["second"] - cursor["lag"] - 10)

    def test_private_source(self):
        """A missing test address must never fall back to the workstation's live session."""
        config = self.root / "config.json"
        self.assertIsNone(source_for(str(config)))
        address = self.root / "fixture-url"
        address.write_text("http://localhost:8090/")
        self.assertEqual(source_for(str(config)).path, address)
        self.assertNotEqual(source_for(None).path, address)

    def test_handoff(self):
        """Only a valid new connection may align. Use the returned observation as the anchor."""
        self.link.select(self.pair, 1, None)
        feed = Feed(8090, snapshot())
        clock = self.pair.clock
        before = (clock.mono, clock.wall)
        first = snapshot(25, 0x14C)
        first["state"].update(calendar=1, wall=int(clock.wall), zone="America/Los_Angeles")
        with patch("simulator_link.fixture_input._read", return_value=first) as read:
            with self.assertRaises(ValueError):
                self.link.select(self.pair, 0, feed)
            read.assert_not_called()
            self.link.select(self.pair, 2, feed)
            read.assert_called_once_with(
                8090, dict(run="A", calendar=0, wall=int(before[1]), zone="America/Los_Angeles")
            )
        self.assertEqual((clock.mono, clock.wall), before)
        self.assertIs(self.engine, self.lift.engine)
        self.assertEqual((feed.second, feed.word), (25, 0x14C))
        next_data = snapshot(26, 0x14C)
        next_data["state"].update(calendar=1, wall=int(before[1]) + 1)
        with clock.lock:
            feed.advance(self.pair, next_data)
            self.assertEqual(clock.wall, before[1] + 1)
            next_data["state"]["calendar"] = 2
            feed.advance(self.pair, next_data)
            self.assertEqual(feed.error, GAP)
            self.assertEqual(clock.wall, before[1] + 1)

    def test_handoff_exclusion(self):
        """Block the alignment response. The clock remains readable but no second edit can win."""
        self.link.select(self.pair, 1, None)
        session = IntroductionSession(self.paths, lambda _: self.pair, None, None)
        session.input_source = self.link
        entered, release = Event(), Event()
        selections = []

        def align(wall, zone):
            """Hold the loopback exchange until the other thread inspects the guard locks."""
            entered.set()
            release.wait(4)

        def connect():
            """Attach through the real source request handler."""
            selections.append(session.select_source({"revision": 2, "connect": True}))

        feed = Feed(8090, snapshot())
        with (
            patch.object(self.link, "prepare", return_value=feed),
            patch.object(feed, "adopt", side_effect=align) as adoption,
        ):
            worker = Thread(target=connect)
            worker.start()
            try:
                self.assertTrue(entered.wait(2))
                self.assertTrue(session.clock.lock.acquire(timeout=1))
                session.clock.lock.release()
                self.assertFalse(session.plant_edits.acquire(blocking=False))
                self.assertFalse(session.lock.acquire(blocking=False))
                self.assertIsNone(self.link.feed)
            finally:
                release.set()
                worker.join(3)
            self.assertTrue(selections[0]["connected"])
            with self.assertRaises(ValueError):
                connect()
            adoption.assert_called_once()

    def test_refused_clock(self):
        """A refused calendar exchange must leave the prior source and pacing alone."""
        self.link.select(self.pair, 1, None)
        before = self.link.snapshot(), self.pair.clock.wall, read_control(self.c)["rate"]
        with (
            patch("simulator_link.fixture_input._read", side_effect=OSError),
            self.assertRaises(ValueError),
        ):
            self.link.select(self.pair, 2, Feed(8090, snapshot()))
        self.assertEqual(
            before, (self.link.snapshot(), self.pair.clock.wall, read_control(self.c)["rate"])
        )

    def test_only_raw_words_affect_monitor_readings(self):
        """Absent or contradictory diagnostic fields cannot change a single poll."""
        packet = snapshot()
        clean = snapshot()
        clean["state"] = {
            k: clean["state"][k]
            for k in ("run", "calendar", "wall", "zone", "second", "word", "speed")
        }
        expected = Feed(8090, clean)
        packet["state"].update(faults={"power": True}, running=None, level="bad", mode="faults")
        other = Feed(8090, packet)
        self.assertEqual(other.snapshot(), expected.snapshot())
        self.assertEqual(other.records(), expected.records())

    def test_fractional_speed(self):
        """Continuous speed changes must not relax the whole-second observation boundary."""
        data = snapshot(11)
        data["state"]["speed"] = 13.875
        self.feed.accept(data)
        self.assertEqual(self.feed.snapshot()["speed"], 13.875)
        for bad in (True, -2, 0.5, 601, float("nan"), float("inf"), "2"):
            data["state"]["speed"] = bad
            with self.assertRaises(ValueError):
                Feed(8090, data)
        with self.assertRaises(ValueError):
            Feed(8090, snapshot(11.5))

    def test_admin_cannot_insert_a_local_poll(self):
        """Two fixture highs must confirm even when a browser cancels a visit in between."""
        with (
            self.pair.clock.lock,
            patch.object(self.lift.session, "observe", wraps=self.lift.session.observe) as polls,
        ):
            edge = [(11, 0x1FF)]
            self.feed.advance(self.pair, snapshot(11, 0x1FF, edge))
            self.lift.web_admin("plumber", {"argument": "CANCEL"}, self.engine.control.csrf)
            self.feed.advance(self.pair, None)
            self.assertEqual(polls.call_count, 1)
            self.assertFalse(self._stop_texts())
            self.feed.advance(self.pair, snapshot(12, 0x1FF, edge))
            self.assertEqual(polls.call_count, 2)
            self.assertEqual(len(self._stop_texts()), 1)
            self.feed.advance(self.pair, {})
            self.lift.web_admin("plumber", {"argument": "CANCEL"}, self.engine.control.csrf)
            self.assertEqual(polls.call_count, 2)

    def _stop_texts(self) -> list[str]:
        """Check only messages that reached the test phone."""
        return [
            item["message"]
            for item in self.lift.phone_snapshot()["messages"]
            if "STOP WATER USE" in item["message"]
        ]

    def test_between_refreshes(self):
        """Deliver both edges of a short hold even when the next snapshot is healthy."""
        clock = self.pair.clock
        t = clock.mono
        with (
            clock.lock,
            patch.object(self.lift.session, "observe", wraps=self.lift.session.observe) as polls,
        ):
            self.feed.advance(self.pair, snapshot(18, 0x15C, [(11, 0x14C), (17, 0x15C)]))
            while self.feed.second < 18:
                self.feed.advance(self.pair, None)
            self.assertEqual([c.args[2] - t for c in polls.call_args_list], list(range(1, 9)))
            self.assertEqual(
                [c.args[0]["inputs"]["pump1_running"] for c in polls.call_args_list],
                [False] * 6 + [True] * 2,
            )
            self.assertTrue(self.lift.source_record["inputs"]["s1_request"])
            self.assertFalse(self.sand.source_record["inputs"]["pump1_running"])
            self.assertIn("pump_response_mismatch", self.engine.s["alarms"])
            self.assertFalse(
                any(
                    "LIMIT WATER USE" in m["message"]
                    for m in self.lift.phone_snapshot()["messages"]
                )
            )
            # Confirm at 12, diagnose at 17 and allow 30 seconds for the household warning.
            self.feed.advance(self.pair, snapshot(47, 0x15C, total=2))
            self.assertFalse(self.feed.error)
            while self.feed.second < 47:
                self.feed.advance(self.pair, None)
            self.assertTrue(
                any(
                    "LIMIT WATER USE" in m["message"]
                    for m in self.lift.phone_snapshot()["messages"]
                )
            )
            self.link.select(self.pair, 1, None)
            self.assertIs(self.engine, self.lift.engine)
            self.assertEqual(clock.mono, t + 37)
            self.assertEqual(read_control(self.c)["rate"], 0)
            with self.assertRaises(ValueError):
                self.link.select(self.pair, 0, Feed(8090, snapshot()))

    def test_handoff_requires_two_fresh_words(self):
        """Neither station may count a pre-handoff high as the first fixture reading."""
        with self.pair.clock.lock:
            self.feed.advance(self.pair, snapshot(11, 0x1FF, [(11, 0x1FF)]))
            self.link.select(self.pair, 1, None)
            packet = simultaneous(12, [(12, 0x1FF)], [(12, 0x106)])
            feed = Feed(8090, packet, "both")
            with patch.object(feed, "adopt"):
                self.link.select(self.pair, 2, feed)
            self.assertFalse(self._stop_texts())
            with (
                patch.object(self.lift, "acquire", side_effect=AssertionError("Local lift")),
                patch.object(self.sand, "acquire", side_effect=AssertionError("Local filter")),
            ):
                self.pair.drain(read_control(self.c))
                self.assertFalse(self._stop_texts())
                feed.advance(self.pair, simultaneous(13, [(12, 0x1FF)], [(12, 0x106)]))
            self.assertEqual(len(self._stop_texts()), 1)

    def test_lost_then_recovered(self):
        """Suspend elapsed time, keep host deadlines serviced and pick up only contiguous data."""
        t = self.pair.clock.mono
        watch = self.engine.deadlines
        now = watch.clock()
        with self.pair.clock.lock, patch.object(watch, "clock", return_value=now + watch.limit + 3):
            self.feed.advance(self.pair, {})
            self.assertEqual(self.feed.error, UNAVAILABLE)
            self.assertEqual(self.pair.clock.mono, t)
            self.assertGreater(watch.slots[MAIN], watch.clock())
            self.assertIsNone(watch.expired())
            self.feed.advance(self.pair, snapshot(11, 0, [(11, 0)]))
            self.assertEqual(self.feed.error, "")
            self.assertFalse(self.lift.source_record["inputs"]["control_power_ok"])
            self.assertEqual(self.pair.clock.mono, t + 1)

    def test_missing_evidence(self):
        """A new fixture, missing history, bad command or partial batch cannot trigger a handoff."""
        mixed = snapshot(11, 0x1FF, [(11, 0x1FF)])
        mixed["events"][0]["kind"] = "Experiment"
        for invalid in (
            mixed,
            snapshot(9),
            snapshot(12, run="B"),
            snapshot(12, total=513),
            snapshot(11, 0x14C),
            snapshot(11, 0x200, [(11, 0x200)]),
            snapshot(11, 0x140, [(11, 0x14C), (10, 0x140)]),
        ):
            feed = Feed(8090, snapshot())
            feed.accept(invalid)
            self.assertEqual(feed.error, GAP)
            self.assertIsNone(feed.fetch())
            self.assertEqual((feed.word, feed.second), (0x140, 10))

    def test_late_response(self):
        """Release a blocked read after detachment and ensure it cannot change either station."""
        session = IntroductionSession(self.paths, lambda _: self.pair, None, None)
        session.input_source = self.link
        entered, release = Event(), Event()
        errors = []

        def wait():
            """Return a power failure from the retired source."""
            entered.set()
            release.wait(4)
            return snapshot(11, 0, [(11, 0)])

        def advance():
            """Surface exceptions in the caller so a dead thread cannot count as success."""
            try:
                session.advance()
            except Exception as exc:
                errors.append(exc)

        with patch.object(self.feed, "fetch", side_effect=wait):
            thread = Thread(target=advance)
            thread.start()
            self.assertTrue(entered.wait(2))
            try:
                self.assertTrue(session.lock.acquire(timeout=1))
                session.lock.release()
                session.select_source({"revision": 1, "connect": False})
            finally:
                release.set()
                thread.join(3)
            self.assertFalse(thread.is_alive())
            self.assertFalse(errors)
            self.assertIsNone(self.link.feed)
            self.assertTrue(self.lift.source_record["inputs"]["control_power_ok"])
            self.assertIs(self.engine, self.lift.engine)


def simultaneous(second=10, lake=(), sand=()):
    """Prepare hand-entered commissioned words without either fixture model."""
    a = snapshot(second, lake[-1][1] if lake else 0x140, lake)
    b = snapshot(second, sand[-1][1] if sand else 0x106, sand, run="B")
    a["metadata"]["format"] = "lakeside-inputs-v2"
    b["metadata"]["format"] = "sandfilter-inputs-v1"
    a["sand"] = b
    return a


class PairedInputTests(SimulatorPair):
    def test_independent_channels(self):
        """IN9 means K3 voltage at Lakeside and S1 at Sand Filter. Never share mappings."""
        feed = Feed(8090, simultaneous(), "both")
        a, b = self.pair.stations
        lake = [(11, 0x3FF), (12, 0x1FF), (13, 0x3FF), (14, 0x17E)]
        sand = [(11, 0x106), (12, 0x35E), (13, 0x13E), (14, 0x57E)]
        with self.pair.clock.lock:
            for n in range(1, 5):
                feed.advance(self.pair, simultaneous(10 + n, lake[:n], sand[:n]))
                self.assertFalse(feed.error)
                self.assertIs(a.source_record["inputs"]["shunt_trip_voltage"], n in (1, 3))
                self.assertIs(a.source_record["inputs"]["high_water"], n < 4)
                self.assertIs(b.source_record["inputs"]["s1_request"], n == 2)
                self.assertIs(b.source_record["inputs"]["s2_request"], n == 4)
                self.assertNotIn("shunt_trip_voltage", b.engine.s["inputs"])
                self.assertIs(a.engine.s["inputs"]["high_water"], n >= 2)
                self.assertFalse(a.engine.s["inputs"].get("shunt_trip_voltage"))
                self.assertFalse(b.engine.s["inputs"]["s1_request"])
                self.assertFalse(b.engine.s["inputs"]["s2_request"])
            feed.advance(self.pair, simultaneous(15, lake, sand))
            self.assertFalse(a.engine.s["inputs"]["high_water"])
            self.assertTrue(b.engine.s["inputs"]["s2_request"])
            self.assertNotIn(
                "shunt_trip_voltage", Feed(8090, snapshot()).records()["lakeside"]["inputs"]
            )

    def test_incomplete_pair(self):
        """Reject both halves before a corrupt second history changes the first station."""
        for failure in ("clock", "word", "history", "format", "identity"):
            with self.subTest(failure=failure), self.pair.clock.lock:
                feed = Feed(8090, simultaneous(), "both")
                before = self.pair.clock.wall, feed.snapshot()
                packet = simultaneous(11, [(11, 0x3C1)], [(11, 0x35E)])
                sand = packet["sand"]
                if failure == "clock":
                    sand["state"]["wall"] += 1
                if failure == "word":
                    sand["state"]["word"] = 0x800
                if failure == "history":
                    sand["events"].clear()
                if failure == "format":
                    packet["metadata"]["format"] = "lakeside-inputs-v1"
                if failure == "identity":
                    sand["state"]["run"] = sand["metadata"]["run"] = "C"
                feed.advance(self.pair, packet)
                self.assertEqual(feed.error, GAP)
                self.assertEqual(
                    (self.pair.clock.wall, feed.snapshot()["stations"]),
                    (before[0], before[1]["stations"]),
                )

    def test_paired_reconnect(self):
        """A stalled read cannot invent polls. Replay both sets of edges once on recovery."""
        feed = Feed(8090, simultaneous(), "both")
        with self.pair.clock.lock:
            before = self.pair.clock.mono
            feed.advance(self.pair, {})
            self.assertEqual(self.pair.clock.mono, before)
            packet = simultaneous(13, [(11, 0x3C1), (13, 0x140)], [(12, 0x35E)])
            feed.advance(self.pair, packet)
            while not feed.error and feed.second < 13:
                feed.advance(self.pair, None)
            self.assertEqual(self.pair.clock.mono, before + 3)
            self.assertEqual(feed.snapshot()["stations"]["sand_filter"]["applied"], 0x35E)
            self.assertEqual(feed.word, 0x140)
