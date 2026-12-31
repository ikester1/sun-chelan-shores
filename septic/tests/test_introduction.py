"""Private homeowner orientation; no production files or monitor-rule changes."""

import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from core.configuration import load, write
from targets.simulator.interactive_pair import Pair, initialize_sources, reset_run_statistics
from targets.simulator.introduction import IntroductionSession, PHONE, EXPLORATION_RATE
from targets.simulator.simulation_clock import read_control, update_control
from targets.simulator.virtual_system import defaults


class IntroductionTests(unittest.TestCase):
    # Use private RAM, saved settings, subscribers and one-time preferences.
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(dir="/dev/shm")
        self.addCleanup(self.folder.cleanup)
        self.base = Path(self.folder.name)
        env = {
            "SEPTIC_SIMULATION_CONTROL": str(self.base / "clock.json"),
            "SEPTIC_VIRTUAL_SYSTEM": str(self.base / "system.json"),
            "SEPTIC_SIMULATION_PUMP_SEED": "42",
        }
        self.environment = patch.dict(os.environ, env)
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.preference = self.base / "orientation.json"
        self.preference.write_text(json.dumps({"introduction_pending": True, "other": "retained"}))
        settings = defaults()
        settings["homes"] = 10
        self.saved_system = json.dumps(settings)
        (self.base / "system.json").write_text(self.saved_system)
        self.paths = []
        for i, name in enumerate(("config.json", "mountainside-config.json")):
            sub = self.base / str(i)
            sub.mkdir()
            c = load("targets/simulator/" + name)
            c.update(
                volatile_directory=str(sub / "ram"),
                counter_snapshot_directory=str(sub / "meters"),
                subscriptions_file=str(sub / "phones"),
                recipients=[],
                simulator_preferences_file=str(self.preference),
            )
            c["reader"]["input_file"] = str(sub / "inputs.json")
            path = sub / "config.json"
            write(path, c)
            self.paths.append(path)
        from core.subscriptions import from_config

        from_config(load(self.paths[0])).command("+12065550199", "SUBSCRIBE Neighbor")
        self.saved = {
            p: p.read_bytes()
            for p in [*self.paths, Path(load(self.paths[0])["subscriptions_file"])]
        }
        initialize_sources(self.paths)
        self.session = IntroductionSession(
            self.paths, Pair, initialize_sources, reset_run_statistics
        )
        self.addCleanup(self.session.close)

    # Browser readers must not open files while the story resets its newly bound workspace.
    def test_story_preparation_excludes_http_readers(self):
        entered = threading.Event()
        release = threading.Event()
        read = threading.Event()
        errors = []
        original = self.session.prepare_story

        # Hold preparation at a deterministic boundary inside the workspace lease.
        def prepare():
            entered.set()
            release.wait(5)
            original()

        # Exercise the same action used by the first browser visit.
        def start():
            try:
                self.session.command({"action": "start"})
            except Exception as error:
                errors.append(error)

        # Model a concurrent station-frame HTTP read.
        def inspect():
            with self.session.request():
                read.set()

        with patch.object(self.session, "prepare_story", side_effect=prepare):
            worker = threading.Thread(target=start)
            worker.start()
            try:
                self.assertTrue(entered.wait(5))
                reader = threading.Thread(target=inspect)
                reader.start()
                self.assertFalse(read.wait(0.05))
            finally:
                release.set()
                worker.join(10)
            reader.join(10)
        self.assertFalse(worker.is_alive())
        self.assertTrue(read.is_set())
        self.assertFalse(errors, errors)

    # Exercise preparation transitions cheaply; full-duration history is covered by the explicit browser scenario.
    def prepared_scene(self):
        with patch("targets.simulator.introduction_history.load", return_value=None):
            self.session.command({"action": "start"})
        self.assertEqual(self.session.phase, "welcome")
        self.assertFalse(self.session.prepared)
        self.assertEqual(round(self.session.history_end - self.session.history_start), 60 * 86400)
        with self.assertRaises(ValueError):
            self.session.command({"action": "overview"})
        self.session.history_end = self.session.clock.mono
        self.session.advance()
        self.assertTrue(self.session.prepared)

    # Shipped history restores validated common meters immediately, with no volatile monitor state.
    def test_verified_history_and_validation(self):
        import json
        from targets.simulator import introduction_history as history

        data = history.load(defaults())
        self.assertIsNotNone(data)
        self.session.command({"action": "start"})
        self.assertEqual(self.session.phase, "welcome")
        self.assertTrue(self.session.prepared)
        for station, profile in zip(self.session.active.stations, ("lake", "sand")):
            self.assertGreater(sum(p["starts"] for p in station.engine.s["pumps"].values()), 100)
            self.assertGreater(sum(getattr(self.session.clock.physical, profile).starts), 100)
            self.assertFalse(station.engine.s["alarms"])
        self.assertEqual(read_control(self.session.stations[0].c)["rate"], 0)
        changed = defaults()
        changed["homes"] = 5
        self.assertIsNone(history.load(changed))
        self.assertIsNone(history.load(defaults(), ["Other Lift", "Other Filter"]))
        broken = self.base / "bad-history.json"
        record = json.loads(history.PATH.read_text())
        record["data"]["days"] = 1
        broken.write_text(json.dumps(record))
        with patch.object(history, "PATH", broken):
            self.assertIsNone(history.load(defaults()))

    # Each Preview reaches its outcome from actual scheduled, requested and warning messages.
    def test_preview_scenarios_follow_real_messages(self):
        import time
        from datetime import datetime
        from zoneinfo import ZoneInfo
        from targets.simulator import preview

        expected = {
            "travel": ["travel:start", "travel:weekly", "travel:friday", "travel:status"],
            "pump": [
                "pump:start",
                "lag_float:raise",
                "lag_check:raise",
                "fresh_water:off",
                "plumber",
                "recovering",
                "recovery:lower",
                "clear",
            ],
        }
        for name, keys in expected.items():
            self.session.command({"action": "preview", "scenario": name})
            snapshot = self.session.snapshot()
            self.assertEqual(snapshot["mode"], "preview")
            self.assertTrue(snapshot["ready"])
            self.assertFalse(self.session.active.stations[0].engine.station_link.active)
            self.assertIsNone(self.session.active.stations[1].engine)
            deadline = time.monotonic() + 180
            while self.session.preview.state != "complete" and time.monotonic() < deadline:
                self.session.advance()
                runner = self.session.preview
                if runner.holding:
                    moment = len(runner.beats)
                    before = self.session.clock.mono
                    for _ in range(10):
                        self.session.advance()
                    self.assertEqual((self.session.clock.mono, len(runner.beats)), (before, moment))
                    action = {
                        "action": "preview_continue",
                        "episode": self.session.episode,
                        "moment": moment,
                    }
                    if runner.awaiting_status():
                        action.update(action="preview_text", message="status")
                        self.assertTrue(runner.snapshot()["awaiting_status"])
                        for invalid in (
                            {**action, "message": "HELP"},
                            {**action, "moment": None},
                            {**action, "moment": moment - 1},
                            {**action, "episode": self.session.episode - 1},
                        ):
                            with self.assertRaises(ValueError):
                                self.session.command(invalid)
                        # A full incoming queue must leave the scene ready for a retry.
                        with patch.object(runner.station, "submit", side_effect=ValueError("full")):
                            with self.assertRaisesRegex(ValueError, "full"):
                                self.session.command(action)
                        self.assertTrue(runner.awaiting_status())
                        self.assertIsNone(runner.pending_key)
                        self.assertFalse(runner.sent)
                    self.session.command(action)
                    with self.assertRaises(ValueError):
                        self.session.command(action)
            runner = self.session.preview
            beats = [beat["key"] for beat in runner.beats]
            self.assertEqual(beats, keys, name)
            self.assertEqual(runner.state, "complete")
            self.assertTrue(all(key in preview.NARRATION for key in beats))
            messages = [
                m
                for station in self.session.active.stations
                for m in station.phone_snapshot()["messages"]
                if m["recipient"] == runner.phone
            ]
            texts = [m["message"] for m in messages]
            self.assertFalse(any("Sand Filter" in text for text in texts))
            if name == "pump":
                from core.sms_text import FRESH_WATER_SHUTOFF, WELL_ENDED

                self.assertEqual(runner.phone, preview.NEIGHBOR)
                self.assertFalse(self.session.clock.physical.well_breaker_on)
                self.assertTrue(any("A septic tank is too full." in text for text in texts))
                self.assertTrue(any(FRESH_WATER_SHUTOFF in text for text in texts))
                self.assertTrue(any(WELL_ENDED in text for text in texts))
                urgent = next(
                    i for i, text in enumerate(texts) if "A septic tank is too full." in text
                )
                recovery = next(i for i, text in enumerate(texts) if WELL_ENDED in text)
                self.assertFalse(
                    any(
                        "Pump 1" in text or "Pump 2" in text
                        for text in texts[urgent + 1 : recovery]
                    )
                )
            else:
                # A delayed duplicate still fails after the requested reply finishes the scene.
                with self.assertRaisesRegex(ValueError, "view has changed"):
                    self.session.command(action)
                zone = ZoneInfo(self.session.stations[0].c["display_timezone"])
                weekly = [m for m in messages if "Weekly Update" in m["message"]]
                self.assertEqual(len(weekly), 1)
                when = datetime.fromtimestamp(weekly[0]["time"], zone)
                self.assertEqual((when.weekday(), when.hour, when.minute), (2, 10, 0))
                status = runner.sent[-1]
                self.assertEqual(status["message"], "STATUS")
                self.assertEqual(datetime.fromtimestamp(status["time"], zone).weekday(), 4)
                self.assertIn(
                    "Sun Chelan Shores - Lift Station\nNORMAL\n  Everything looks good.", texts
                )
                self.assertEqual(
                    weekly[0]["message"],
                    "Sun Chelan Shores Weekly Update\nNORMAL\n  Everything looks good at Lift Station.",
                )
            self.assertEqual(read_control(self.session.stations[0].c)["rate"], 0)
        # The saved installation is untouched and the ordinary simulator returns on leave.
        folder = Path(self.session.temporary.name)
        self.session.command({"action": "leave", "episode": self.session.episode})
        self.assertFalse(folder.exists())
        self.assertEqual(self.session.snapshot()["mode"], "story")
        for path, content in self.saved.items():
            self.assertEqual(path.read_bytes(), content, str(path))
        self.assertEqual((self.base / "system.json").read_text(), self.saved_system)
        with self.assertRaises(ValueError):
            self.session.command({"action": "preview", "scenario": "unknown"})

    # Try-it texts stay in the current Preview and cannot interrupt the scripted phone.
    def test_preview_text_rejects_active_playback_and_stale_workspace(self):
        self.session.command({"action": "preview", "scenario": "travel"})
        action = {"action": "preview_text", "episode": self.session.episode, "message": "help"}
        with self.assertRaisesRegex(ValueError, "Friday’s status check"):
            self.session.command(action)
        self.session.command({"action": "preview_stop", "episode": self.session.episode})
        self.assertEqual(self.session.preview.state, "stopped")
        self.session.command(action)
        for _ in range(10):
            self.session.advance()
        texts = [
            m["message"]
            for m in self.session.stations[0].phone_snapshot()["messages"]
            if m["recipient"] == PHONE
        ]
        self.assertTrue(any("Subscribed as Bill." in text for text in texts))
        self.session.command({"action": "preview", "scenario": "travel"})
        with self.assertRaisesRegex(ValueError, "Preview phone"):
            self.session.command(action)
        for leave in ({"action": "leave"}, {"action": "leave", "episode": action["episode"]}):
            with self.assertRaisesRegex(ValueError, "view has changed"):
                self.session.command(leave)
        self.assertTrue(self.session.snapshot()["active"])

    # Next freezes the existing fault, preserves the phone identity and does not fake repair.
    def test_preview_stop_keeps_pump_failure_and_morgan_phone(self):
        from targets.simulator.preview import NEIGHBOR

        self.session.command({"action": "preview", "scenario": "pump"})
        episode = self.session.episode
        before = read_control(self.session.stations[0].c)["faults"]
        self.session.command({"action": "preview_stop", "episode": episode})
        self.assertEqual(self.session.preview.phone, NEIGHBOR)
        self.assertEqual(read_control(self.session.stations[0].c)["faults"], before)
        self.session.command({"action": "preview_text", "episode": episode, "message": "HELP"})
        for _ in range(10):
            self.session.advance()
        texts = [
            m["message"]
            for m in self.session.active.stations[0].phone_snapshot()["messages"]
            if m["recipient"] == NEIGHBOR
        ]
        self.assertTrue(any("Subscribed as Morgan." in text for text in texts))

    # Gauges respect the float's hysteresis and distinguish low water from a healthy tank.
    def test_preview_gauge_uses_both_edges_of_the_float_swing(self):
        from targets.simulator.preview import tank_gauges

        self.session.command({"action": "preview"})
        model = self.session.clock.physical
        for panel in (model.lake, model.sand):
            with self.subTest(station=panel.prefix):
                storage = panel.c[panel.prefix + "_gallons_per_inch"]
                high = panel.rising_heights["high"]
                for elapsed, (inches, level) in enumerate(
                    (
                        (0, "low"),
                        (high, "alarm"),
                        (high - 0.5, "alarm"),
                        (panel.falling_heights["ro"], "low"),
                    ),
                    1,
                ):
                    panel.water = inches * storage
                    panel.evaluate(self.session.clock.wall + elapsed)
                    self.assertEqual(tank_gauges(model)[panel.prefix]["level"], level)

    # A CRLF checkout (Windows Git autocrlf) must still accept the shipped fixture.
    def test_model_digest_ignores_line_endings(self):
        from targets.simulator import introduction_history as history

        expected = history.model_digest()
        source = Path(history.__file__).parent
        for ending in (b"\n", b"\r\n"):
            folder = self.base / ("model-" + str(len(ending)))
            folder.mkdir()
            for name in ("physical_system.py", "virtual_system.py", "tank_reference.py"):
                (folder / name).write_bytes(
                    (source / name).read_bytes().replace(b"\r\n", b"\n").replace(b"\n", ending)
                )
            with patch.object(history, "__file__", str(folder / "introduction_history.py")):
                self.assertEqual(history.model_digest(), expected)

    # The short orientation uses the real baseline text and keeps the saved sandbox isolated.
    def test_real_messages_and_saved_data_isolation(self):
        self.prepared_scene()
        episode = self.session.episode
        self.session.command({"action": "start", "automatic": True})
        self.assertEqual(self.session.episode, episode)
        self.assertEqual(
            self.session.baseline_text(),
            "Sun Chelan Shores Weekly Update\nNORMAL\n  Everything looks good at both stations.",
        )
        messages = self.session.active.stations[0].phone_snapshot()["messages"]
        self.assertEqual(
            [m["message"] for m in messages if m["recipient"] == PHONE],
            ["Sun Chelan Shores Weekly Update\nNORMAL\n  Everything looks good at both stations."],
        )
        self.session.stations[0].diagnostic_at = 123
        self.assertEqual(self.session.active.stations[0].diagnostic_at, 123)
        self.assertEqual(self.session.clock.physical.c["homes"], 4)
        prefs = json.loads(self.preference.read_text())
        self.assertFalse(prefs["introduction_pending"])
        self.assertEqual(prefs["other"], "retained")
        self.assertEqual(self.session.phase, "welcome")
        self.assertFalse(read_control(self.session.stations[0].c)["faults"])
        self.session.command({"action": "overview"})
        self.assertEqual(self.session.phase, "overview")
        folder = Path(self.session.temporary.name)
        self.session.command({"action": "leave"})
        self.assertFalse(folder.exists())
        for path, content in self.saved.items():
            self.assertEqual(path.read_bytes(), content, str(path))
        self.assertEqual((self.base / "system.json").read_text(), self.saved_system)
        self.assertEqual(read_control(self.session.stations[0].c)["rate"], 0)
        self.assertEqual(read_control(self.session.stations[0].c)["occupancy_mode"], "fixed")
        self.session.command({"action": "start", "automatic": True})
        self.assertEqual(self.session.phase, "idle")

    # Completion leaves the private story only after the overview and preserves saved subscribers.
    def test_finish_uses_registered_phone_and_keeps_it_on_restart(self):
        self.session.command({"action": "start"})
        with self.assertRaises(ValueError):
            self.session.command({"action": "finish"})
        self.session.command({"action": "overview"})
        self.assertEqual(self.session.phase, "overview")
        self.assertEqual(read_control(self.session.stations[0].c)["rate"], EXPLORATION_RATE)
        result = self.session.command({"action": "finish"})
        self.assertEqual(result["phone"], "+12065550199")
        self.assertFalse(result["active"])
        self.assertFalse(self.session.active.stations[0].engine.startup_status_pending)
        self.assertFalse(self.session.active.stations[1].engine.startup_status_pending)
        self.assertEqual(read_control(self.session.stations[0].c)["rate"], EXPLORATION_RATE)
        for path, content in self.saved.items():
            self.assertEqual(path.read_bytes(), content)
        self.session.close()
        self.session = IntroductionSession(
            self.paths, Pair, initialize_sources, reset_run_statistics
        )
        self.assertIn(
            "+12065550199", self.session.active.stations[0].engine.subscriptions.cached_recipients()
        )

    # The final handoff carries the chosen clock/speed, not other temporary story settings.
    def test_finish_retains_exploration_clock_choice(self):
        self.session.command({"action": "start"})
        self.session.command({"action": "overview"})
        update_control(self.session.stations[0].c, {"rate": 120, "paused": True})
        self.session.command({"action": "finish"})
        state = read_control(self.session.stations[0].c)
        self.assertEqual(state["rate"], 0)
        self.assertEqual(state["resume_rate"], 120)
        self.assertFalse(state["faults"])

    # An empty ordinary list gets one fictional subscriber, never an administrator or a duplicate.
    def test_finish_creates_example_only_for_empty_list(self):
        self.session.active.stations[0].engine.subscriptions.command("+12065550199", "UNSUBSCRIBE")
        self.session.command({"action": "start"})
        self.session.command({"action": "overview"})
        result = self.session.command({"action": "finish"})
        self.assertEqual(result["phone"], PHONE)
        records = self.session.active.stations[0].engine.subscriptions.cached_records()
        self.assertEqual(list(records), [PHONE])
        self.assertEqual(records[PHONE]["name"], "Bill")
        self.assertFalse(records[PHONE].get("administrator"))
        self.session.close()
        self.session = IntroductionSession(
            self.paths, Pair, initialize_sources, reset_run_statistics
        )
        self.assertIn(
            PHONE, self.session.active.stations[0].engine.subscriptions.cached_recipients()
        )

    # A snapshot never waits for the workspace lock while a leased request finishes.
    def test_snapshot_during_transition_and_skip(self):
        self.session.command({"action": "start"})
        done = threading.Event()
        with self.session.request():
            worker = threading.Thread(
                target=lambda: (self.session.command({"action": "leave"}), done.set())
            )
            worker.start()
            try:
                self.assertTrue(self.session.snapshot()["active"])
                self.assertFalse(done.is_set())
            finally:
                pass
        worker.join(5)
        self.assertFalse(worker.is_alive())
        self.assertTrue(done.is_set())
        self.assertEqual(self.session.phase, "idle")
        with self.assertRaises(ValueError):
            self.session.command({"action": "unknown"})

    # An interrupted introduction is consumed before any replay and never re-arms on process startup.
    def test_interrupted_story_does_not_repeat(self):
        self.session.command({"action": "start", "automatic": True})
        folder = Path(self.session.temporary.name)
        self.session.close()
        self.assertFalse(folder.exists())
        self.session = IntroductionSession(
            self.paths, Pair, initialize_sources, reset_run_statistics
        )
        self.addCleanup(self.session.close)
        self.assertFalse(self.session.snapshot()["pending"])
        self.session.command({"action": "start", "automatic": True})
        self.assertEqual(self.session.phase, "idle")

    # Reading time is unlimited: advancing the host never injects a fault or starts the clock.
    def test_opening_waits_for_explicit_action(self):
        self.prepared_scene()
        before = self.session.clock.mono
        for _ in range(10):
            self.session.advance()
        self.assertEqual(self.session.phase, "welcome")
        self.assertEqual(before, self.session.clock.mono)
        self.assertEqual(read_control(self.session.stations[0].c)["rate"], 0)
        self.session.command({"action": "overview"})
        self.assertEqual(self.session.phase, "overview")
        self.assertEqual(read_control(self.session.stations[0].c)["rate"], EXPLORATION_RATE)

    # Windows marks only a genuinely fresh installation; existing data never re-arms the story.
    def test_windows_one_time_preference(self):
        from targets.simulator.windows.runtime import prepare

        root = Path.cwd()
        data = self.base / "windows"
        paths, _ = prepare(root, data, (19080, 19081))
        preference = data / "orientation.json"
        self.assertTrue(json.loads(preference.read_text())["introduction_pending"])
        preference.write_text('{"seen":true,"introduction_pending":false}')
        prepare(root, data, (19082, 19083))
        self.assertFalse(json.loads(preference.read_text())["introduction_pending"])
        preference.unlink()
        prepare(root, data, (19084, 19085))
        self.assertFalse(preference.exists())
        self.assertEqual(load(paths[0])["web"]["port"], 19084)

    def _install_paused(self, index):
        """Use the handset's numbered setup path, which leaves enrollment pending."""
        self.session.change_installation(index, {"installed": True, "confirmed": True})
        station = self.session.active.stations[index]
        station.web_admin(
            "configure_new_monitor",
            {"role": station.physical_profile, "station_number": station.c["station_number"]},
            station.engine.control.csrf,
        )
        self.assertTrue(station.engine.c["setup_pending"])
        return station

    def test_paused_connection_report(self):
        """Check the original connection text before a later poll or STATUS can hide a gap."""
        pair = self.session.active
        update_control(pair.stations[0].c, {"paused": True})
        pair.advance()
        before = pair.clock.wall, pair.clock.mono
        for first in (0, 1):
            with self.subTest(first=first):
                for index in (0, 1):
                    self.session.change_installation(index, {"installed": False, "confirmed": True})
                old = self._install_paused(first)
                old.web_admin(
                    "monitor_first",
                    {"name": "Alice", "number": PHONE, "site_name": "Cedar Bay"},
                    old.engine.control.csrf,
                )
                pair.advance()
                welcome = [row["message"] for row in old.phone_snapshot()["messages"]]
                self.assertTrue(
                    any(f"Everything looks good at {old.c['system_name']}." in m for m in welcome),
                    welcome,
                )
                new = self._install_paused(1 - first)
                setup = new.engine.monitor_setup
                setup.begin(old.c["station_number"], True)
                pair.advance()
                self.assertFalse(new.engine.current_sample_valid)
                self.assertFalse(new.engine.s["alarms"])
                approval = setup.view()["approval"]
                self.assertTrue(approval)
                old.submit(PHONE, "MONITOR APPROVE " + approval)
                pair.drain()
                messages = [
                    row["message"]
                    for station in pair.stations
                    for row in station.phone_snapshot()["messages"]
                ]
                texts = [m for m in messages if "monitors are connected." in m]
                self.assertEqual(len(texts), 1, texts)
                self.assertIn("Everything looks good at both stations.", texts[0])
                self.assertFalse([m for m in messages if "MONITOR PROBLEM" in m])
                self.assertEqual((pair.clock.wall, pair.clock.mono), before)

    def test_enrollment_requires_matching_fresh_reads(self):
        """A setup poll alone cannot supply good readings or confirm a changed input."""
        from targets.simulator.simulate import simulation_action

        pair = self.session.active
        update_control(pair.stations[0].c, {"paused": True, "occupancy_mode": "inputs"})
        pair.advance()
        for previous, current in (("fault", "normal"), ("normal", "fault"), ("normal", "high")):
            with self.subTest(previous=previous, current=current):
                self.session.change_installation(0, {"installed": False, "confirmed": True})
                station = self._install_paused(0)
                source = station.c["reader"]["input_file"]
                simulation_action(source, scenario=previous)
                pair.advance()
                engine = station.engine
                self.assertFalse(engine.confirmation.raw)
                simulation_action(source, scenario=current)
                engine.c.pop("setup_pending")
                with patch.object(station, "acquire", wraps=station.acquire) as acquire:
                    station._sample_after_enrollment(read_control(station.c))
                    acquire.assert_called_once()
                self.assertFalse(engine.current_sample_valid)
                self.assertNotIn("high_water", engine.s["alarms"])
                pair.advance()
                self.assertEqual(engine.current_sample_valid, current != "fault")
                self.assertEqual("high_water" in engine.s["alarms"], current == "high")

    def test_setup_cannot_reuse_stale_or_fixture_inputs(self):
        """Only a paused local acquisition at the same instant may start confirmation."""
        pair = self.session.active
        update_control(pair.stations[0].c, {"paused": True})
        pair.advance()
        for case in ("stale", "external", "running"):
            with self.subTest(case=case):
                self.session.change_installation(0, {"installed": False, "confirmed": True})
                station = self._install_paused(0)
                engine = station.engine
                state = read_control(station.c)
                self.assertIsNotNone(engine.control.actual_record)
                if case == "stale":
                    pair.clock.mono += 1
                    pair.clock.wall += 1
                elif case == "external":
                    station.select_inputs(True)
                else:
                    state = dict(state, rate=1)
                engine.c.pop("setup_pending")
                station._sample_after_enrollment(state)
                self.assertFalse(engine.current_sample_valid)
                self.assertEqual(bool(engine.confirmation.raw), case != "external")

    # Sample a newly installed monitor without advancing the paused clock.
    def test_paused_monitor_installation(self):
        from targets.simulator.simulate import simulation_action

        update_control(self.session.stations[0].c, {"paused": True})
        pair = self.session.active
        pair.advance()
        for index, role in enumerate(("lakeside", "sand_filter")):
            for case in ("normal", "fault"):
                with self.subTest(station=role, case=case):
                    self.session.change_installation(index, {"installed": False, "confirmed": True})
                    self.session.change_installation(index, {"installed": True, "confirmed": True})
                    station, peer = pair.stations[index], pair.stations[1 - index]
                    source = station.c["reader"]["input_file"]
                    simulation_action(source, scenario="fault" if case == "fault" else "normal")
                    before = (pair.clock.wall, pair.clock.mono, pair.clock.started_mono)
                    with patch.object(peer, "sample", wraps=peer.sample) as sample:
                        station.web_admin(
                            "configure_new_monitor", {"role": role}, station.engine.control.csrf
                        )
                        sample.assert_not_called()
                    self.assertEqual(
                        (pair.clock.wall, pair.clock.mono, pair.clock.started_mono), before
                    )
                    self.assertEqual(read_control(station.c)["rate"], 0)
                    self.assertFalse(station.engine.current_sample_valid)
                    pair.advance()
                    self.assertEqual(
                        (pair.clock.wall, pair.clock.mono, pair.clock.started_mono), before
                    )
                    self.assertEqual(station.engine.current_sample_valid, case == "normal")
                    if case == "fault":
                        self.assertEqual(station.engine.input_failure_since, pair.clock.mono)
                    self.assertNotIn(
                        "test_mode", (station.engine.control.actual_record or {}).get("inputs", {})
                    )

    # Check both paused and running installation with an active plant and retained peer.
    def test_empty_plant_and_live_monitor_setup(self):
        from targets.simulator.installation import read_layout

        update_control(self.session.stations[0].c, {"paused": True})
        for index in (0, 1):
            with self.subTest(station=index):
                self.session.change_installation(index, {"installed": False, "confirmed": True})
        self.assertEqual([item["installed"] for item in read_layout(self.paths)], [False, False])
        self.session.switch(
            self.paths, self.session.environment, reset_statistics=lambda config: None
        )
        self.assertTrue(
            all(
                not station.installed and station.engine is None
                for station in self.session.stations
            )
        )

        zero = self.session.active
        update_control(zero.stations[0].c, {"rate": 60, "paused": False, "manual_physics": True})
        zero.advance()
        zero.clock.physical.set_level("lake", {"lead_float": True})
        self.assertTrue(
            any(
                zero.clock.physical.signals("lake")[key]
                for key in ("pump1_running", "pump2_running")
            )
        )
        update_control(zero.stations[0].c, {"paused": True})

        # Either panel can be the first monitor, with the plant already in service.
        for index, rate, role in ((0, 0, "lakeside"), (1, 60, "sand_filter"), (0, 60, "lakeside")):
            if index == 1:
                self.session.change_installation(0, {"installed": False, "confirmed": True})
            with self.subTest(station=index):
                station, peer = self.session.stations[index], self.session.stations[1 - index]
                existing_engine = peer.engine
                update_control(
                    peer.c,
                    {
                        "rate": 60,
                        "paused": rate == 0,
                        "occupancy_mode": "fixed",
                        "occupied_homes": 4,
                    },
                )
                self.session.active.advance()
                model, clock = self.session.clock.physical, self.session.clock
                model.lake.water += 17
                model.sand.starts[0] = 9
                marker = (clock.wall, clock.mono, model.lake.water)
                before = read_control(peer.c)
                with self.assertRaisesRegex(ValueError, "Confirm"):
                    self.session.change_installation(index, {"installed": True, "confirmed": False})
                self.session.change_installation(index, {"installed": True, "confirmed": True})
                self.assertTrue(station.setup_required)
                self.assertEqual(station.engine.c["station_role"], "standalone")
                self.assertEqual(station.c["system_name"], "New Monitor")
                self.assertEqual(station.engine.subscriptions.cached_records(), {})
                self.assertEqual(station.engine.s["pumps"]["pump1"]["starts"], 0)
                self.assertIsNone(station.engine.station_link.number)
                token = station.engine.control.csrf
                with self.assertRaisesRegex(ValueError, "matches the connected"):
                    station.web_admin(
                        "configure_new_monitor",
                        {"role": "sand_filter" if index == 0 else "lakeside", "name": "Wrong role"},
                        token,
                    )
                station.web_admin(
                    "configure_new_monitor", {"role": role, "name": "My Panel"}, token
                )
                self.assertFalse(station.setup_required)
                self.assertEqual(station.engine.c["station_role"], role)
                self.assertEqual(
                    station.c["system_name"],
                    "Lift Station" if role == "lakeside" else "Sand Filter",
                )
                self.assertFalse(station.engine.station_link.active)
                self.assertFalse(station.engine.current_sample_valid)
                if rate == 0:
                    self.session.active.advance()
                    self.assertTrue(station.engine.current_sample_valid)
                self.assertIs(peer.engine, existing_engine)
                self.assertIs(self.session.clock, clock)
                self.assertIs(clock.physical, model)
                self.assertEqual((clock.wall, clock.mono, model.lake.water), marker)
                self.assertEqual(model.sand.starts[0], 9)
                self.assertEqual(read_control(peer.c), before)
                self.assertEqual(before["rate"], rate)
