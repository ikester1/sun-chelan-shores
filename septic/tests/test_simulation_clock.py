"""Clock isolation, accelerated equivalence, and activity through production rules."""

import copy
import json
import os
from pathlib import Path
from unittest.mock import patch
from core.monitoring_engine import Engine
from core.clocks import SystemClock
from targets.simulator.simulation_clock import SimulationClock, update_control, view
from targets.simulator.simulate import default_record, scenario_record
from tests.simulator_fixture import PrivateClock


class SimulationClockTests(PrivateClock):
    # Ordinary startup respects a smaller configured system and always begins paused.
    def test_initial_occupied_homes(self):
        from targets.simulator.simulation_clock import start_paused
        from targets.simulator.virtual_system import defaults, save_settings

        with patch.dict(os.environ, {"SEPTIC_VIRTUAL_SYSTEM": self.temp.name + "/system.json"}):
            for built, expected in [(10, 4), (2, 2)]:
                save_settings(self.config, {**defaults(), "homes": built})
                start_paused(self.config)
                state = view(self.config)
                self.assertEqual(state["occupancy_mode"], "fixed")
                self.assertEqual(state["occupied_homes"], expected)
                self.assertEqual(state["rate"], 0)

    # Rate/pause changes preserve the instant, including arbitrary intermediate rates.
    def test_rate_pause_resume_continuity(self):
        first = update_control(self.config, {"rate": 25})
        self.real.return_value = 1002
        self.assertEqual(view(self.config)["now"], first["now"] + 50)
        paused = update_control(self.config, {"paused": True})
        self.real.return_value = 2000
        self.assertEqual(view(self.config)["now"], paused["now"])
        update_control(self.config, {"rate": 150})
        resumed = update_control(self.config, {"paused": False})
        self.real.return_value = 2001
        self.assertEqual(view(self.config)["now"], resumed["now"] + 150)
        self.assertEqual(SystemClock().monotonic(), 2001)

    # Independent station engines select one shared simulator clock, while hardware remains normal.
    def test_shared_clock_and_native_factory(self):
        from core.clocks import clock_for

        update_control(self.config, {"rate": 60})
        other = copy.deepcopy(self.config)
        other["volatile_directory"] = self.temp.name + "/other"
        self.assertEqual(SimulationClock(self.config).time(), SimulationClock(other).time())
        self.assertIsInstance(clock_for({"target": "advantech"}), SystemClock)
        self.real.return_value = 1001
        self.assertEqual(SimulationClock(other).monotonic(), 1060)

    # 1x and 300x evaluate identical logical observations, counts, alarms and runtimes.
    def test_accelerated_samples_match_normal_core_results(self):
        baseline = scenario_record("normal")
        results = []
        for index, rate in enumerate((1, 300)):
            self.real.return_value = 1000
            path = Path(self.temp.name) / ("clock%d.json" % index)
            with patch.dict(os.environ, {"SEPTIC_SIMULATION_CONTROL": str(path)}):
                c = copy.deepcopy(self.config)
                c["subscriptions_file"] = self.temp.name + "/phones" + str(index)
                c["counter_snapshot_directory"] = self.temp.name + "/counters" + str(index)
                update_control(c, {"rate": rate})
                clock = SimulationClock(c)
                engine = Engine(c, clock=clock)
                records = [baseline, scenario_record("lead"), scenario_record("lead"), baseline]
                # Prime then advance through identical ten-second physical stages.
                for stage, record in enumerate(records):
                    self.real.return_value = 1000 + stage * 10 / rate
                    for now, mono, sample in clock.samples(record, 1):
                        engine.step(sample, now, mono)
                meters = {
                    name: (pump["starts"], pump["observed_runtime_seconds"])
                    for name, pump in engine.s["pumps"].items()
                }
                results.append((meters, set(engine.s["alarms"])))
        self.assertEqual(results[0], results[1])

    # Automatic activity cannot mask reader failure or add a selector input.
    def test_activity_is_repeatable_coupled_and_cannot_mask_reader_failure(self):
        update_control(self.config, {"occupancy_mode": "fixed", "occupied_homes": 4})
        state = view(self.config)
        clock = SimulationClock(self.config)
        physical = scenario_record("normal")
        lake = clock.activity_sample(physical, state["now"], state)
        self.assertNotIn("test_mode", lake["inputs"])
        unreadable = copy.deepcopy(physical)
        unreadable["inputs"].pop("s1_request")
        self.assertNotIn(
            "redundant_off_float", clock.activity_sample(unreadable, state["now"], state)["inputs"]
        )
        malformed = copy.deepcopy(physical)
        malformed["inputs"]["s1_request"] = "bad"
        self.assertEqual(clock.activity_sample(malformed, state["now"], state), malformed)
        failed = {"ok": False, "error": "reader timeout"}
        self.assertEqual(clock.activity_sample(failed, state["now"] + 10, state), failed)
        self.assertNotIn(
            "test_mode", clock.activity_sample(physical, state["now"] + 10, state)["inputs"]
        )
        update_control(self.config, {"activity": False})
        self.assertEqual(
            clock.activity_sample(physical, state["now"] + 10, view(self.config)), physical
        )

    # Invalid controls cannot replace a valid clock or create infinite/negative time rates.
    def test_invalid_controls_preserve_clock(self):
        update_control(self.config, {"rate": 1})
        before = Path(os.environ["SEPTIC_SIMULATION_CONTROL"]).read_bytes()
        for data in (
            {"rate": 0},
            {"rate": 301},
            {"rate": float("nan")},
            {"occupied_homes": -1},
            {"activity": "yes"},
            {"unknown": 1},
        ):
            with self.assertRaises(ValueError):
                update_control(self.config, data)
            self.assertEqual(Path(os.environ["SEPTIC_SIMULATION_CONTROL"]).read_bytes(), before)

    # One generated cycle in either profile exercises real rules without false septic warnings.
    def test_generated_panel_sequences_match_production_observer(self):
        # Omit report rewrites only; production rules, meters and notifications still execute.
        class QuietEngine(Engine):
            # Keep this focused sequence test independent of per-poll report I/O.
            def publish(self):
                pass

        update_control(self.config, {"occupancy_mode": "fixed", "occupied_homes": 0})
        state = view(self.config)
        base = state["now"]
        for profile in ("lakeside", "sand_filter"):
            from core.configuration import merge, profile_defaults

            c = merge(self.config, profile_defaults(profile))
            c["panel_profile"] = profile
            c["counter_snapshot_directory"] = self.temp.name + "/sequence-" + profile
            clock = SimulationClock(c)
            engine = QuietEngine(c, clock=clock)
            record = default_record(profile)
            engine.step(clock.activity_sample(record, base, state), base, 999)
            engine.step(clock.activity_sample(record, base, state), base, 1000)
            panel = clock.physical.lake if profile == "lakeside" else clock.physical.sand
            panel.water = 45 * 35
            for elapsed in range(1, 902):
                stamp = base + elapsed
                engine.step(clock.activity_sample(record, stamp, state), stamp, 1000 + elapsed)
                self.assertFalse(engine.s["alarms"], (profile, elapsed, engine.s["alarms"]))
            self.assertEqual(sum(p["starts"] for p in engine.s["pumps"].values()), 1)

    # Paused logical time cannot trigger simulator-host restart while real heartbeats advance.
    def test_real_health_supervision_is_independent_of_simulated_pause(self):
        from targets.simulator.adapter import SimulatorHost
        from unittest.mock import Mock

        path = Path(self.temp.name) / "host-config.json"
        path.write_text(json.dumps(self.config))
        host = SimulatorHost(path)
        host.child = Mock()
        host.child.poll.return_value = None
        state = {
            "status": {"session_started": 1, "quality": "good", "last_good": 0},
            "settings": {"system_name": "Test"},
            "last_acquisition": {"monotonic": 0},
        }

        # Return fixed logical state throughout a long real-time pause.
        def admin(action, *args):
            return state if action == "state" else {"phone": {"messages": []}, "events": []}

        with patch.object(host, "admin", side_effect=admin), patch.object(host, "cut_power") as cut:
            for instant in (1000, 1300):
                self.real.return_value = instant
                (Path(self.temp.name) / "health.json").write_text(
                    json.dumps({"monotonic": instant, "inspector": instant})
                )
                host.tick()
            cut.assert_not_called()
            self.assertEqual(host.snapshot()["quality"], "good")

    def test_withdrawn_reset_during_shutdown_preserves_device_power(self):
        """A final health publication can revoke a reserved cycle before the cut."""
        from unittest.mock import Mock
        from core.power_cycle import DAS_REASON
        from targets.simulator.adapter import SimulatorHost

        path = Path(self.temp.name) / "host-config.json"
        path.write_text(json.dumps(self.config))
        host = SimulatorHost(path)
        host.child = Mock()
        host.child.poll.return_value = None
        health = path.with_name("health.json")
        report = {
            "monotonic": 1000,
            "inspector": 1000,
            "plan_id": 1,
            "planned_recovery": {"reason": DAS_REASON},
        }
        health.write_text(json.dumps(report))

        def withdraw():
            """Model a fresh reading while the child is stopping."""
            health.write_text(json.dumps({**report, "planned_recovery": None}))

        with (
            patch.object(host, "close", side_effect=withdraw) as close,
            patch.object(host, "cut_power") as cut,
        ):
            host.tick()
        close.assert_called_once()
        cut.assert_called_once_with(power_removed=False)
        self.assertEqual(host.next_start, 1000)

    # Administration can fail while the child keeps advancing both real-time markers.
    def test_admin_outage_ages_view_without_resetting_healthy_child(self):
        from targets.simulator.adapter import SimulatorHost
        from unittest.mock import Mock

        path = Path(self.temp.name) / "host-config.json"
        path.write_text(json.dumps(self.config))
        host = SimulatorHost(path)
        host.child = Mock()
        host.child.poll.return_value = None
        host.state = {"status": {"quality": "good"}}
        host.progress_at = host.view_at = 1000
        health = path.with_name("health.json")
        with (
            patch.object(host, "admin", side_effect=TimeoutError),
            patch.object(host, "cut_power") as cut,
            patch("targets.simulator.adapter.automatic_recovery", return_value=True) as recover,
        ):
            self.real.return_value = 1400
            health.write_text(json.dumps({"monotonic": 1400, "inspector": 1400}))
            host.tick()
            self.assertEqual(host.snapshot()["quality"], "stale")
            health.unlink()
            self.real.return_value = 1700
            host.tick()
            recover.assert_not_called()
            cut.assert_not_called()
            self.real.return_value = 1701
            host.tick()
            recover.assert_called_once()
            cut.assert_called_once_with(power_removed=True)

    # Accelerated calendar time crosses year and local DST boundaries without changing OS time.
    def test_calendar_rollover_and_dst(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo
        from targets.simulator.simulation_clock import control_path

        zone = ZoneInfo("America/Los_Angeles")
        for before, after in (
            (datetime(2026, 12, 31, 23, 59, 30, tzinfo=zone), (2027, 1, 1, 0)),
            (datetime(2027, 3, 14, 1, 59, 30, tzinfo=zone), (2027, 3, 14, 3)),
        ):
            state = {
                "wall": before.timestamp(),
                "mono": 1000,
                "anchor": 1000,
                "rate": 60,
                "resume_rate": 60,
                "activity": False,
                "cycles": 3,
                "varied": False,
                "seed": 42,
            }
            self.real.return_value = 1001
            control_path(self.config).write_text(json.dumps(state))
            current = datetime.fromtimestamp(view(self.config)["now"], zone)
            self.assertEqual((current.year, current.month, current.day, current.hour), after)
