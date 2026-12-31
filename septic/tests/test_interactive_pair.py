"""Short fast-run equivalence and pause/recovery checks; never a multi-year run."""

import json
from math import ulp
from pathlib import Path
from tests.status_expectations import BOTH_HEALTHY, REASSURANCE
from unittest.mock import patch
from targets.simulator import adapter
from targets.simulator.scheduler import Schedule
from targets.simulator.simulation_clock import read_control, update_control, view
from targets.simulator.simulate import simulation_action
from tests.simulator_fixture import SimulatorPair


class InteractivePairTests(SimulatorPair):
    # Exercise both station orders and receive/poll races through the actual scheduler.
    def test_schedule_varies_ready_work_without_reordering_incoming_texts(self):
        lift, sand = self.pair.stations
        trace = []
        orders = set()
        receive_first = set()

        # Record the actual receive callback, leaving admission and dequeue with Incoming.
        def received(sender, message, installation=None):
            trace.append(message)
            return message

        with (
            patch.object(lift.incoming, "process", received),
            patch.object(lift, "sample", side_effect=lambda *_, **kwargs: trace.append("lift")),
            patch.object(sand, "sample", side_effect=lambda *_, **kwargs: trace.append("sand")),
        ):
            for seed in range(16):
                self.pair.schedule = Schedule(seed)
                trace.clear()
                futures = [lift.submit("2065550101", text) for text in ("first", "second")]
                self.pair.drain(read_control(self.c))
                self.assertCountEqual(trace, ["first", "second", "lift", "sand"])
                self.assertEqual([f.result(timeout=0) for f in futures], ["first", "second"])
                self.assertLess(trace.index("first"), trace.index("second"))
                orders.add(trace.index("lift") < trace.index("sand"))
                receive_first.add(trace.index("first") < trace.index("lift"))
                self.assertEqual(self.pair.stations, [lift, sand])
        self.assertEqual(orders, {True, False})
        self.assertEqual(receive_first, {True, False})

    # No permutation can promote a future retry or override priority and FIFO ties.
    def test_scheduler_respects_send_priority_and_due_time(self):
        engine = self.pair.stations[0].engine
        for seed in range(5):
            self.pair.schedule = Schedule(seed)
            now = self.pair.clock.monotonic()
            for message, priority, due in [
                ("later", 0, now + 1),
                ("one", 2, now),
                ("two", 2, now),
                ("urgent", 0, now),
            ]:
                engine.messages.submit(
                    dict(
                        message=message,
                        kind="normal",
                        recipient="+12065550101",
                        time=self.pair.clock.time(),
                        _due=due,
                    ),
                    priority,
                )
            with patch.object(engine.transport, "send", return_value="TEST_ONLY") as send:
                self.step(0)
                self.assertEqual(
                    [c.args[1] for c in send.call_args_list if c.args[0] == "+12065550101"],
                    ["urgent", "one", "two"],
                )
                self.step(1)
                self.assertEqual(
                    [c.args[1] for c in send.call_args_list if c.args[0] == "+12065550101"],
                    ["urgent", "one", "two", "later"],
                )

    # A power cut retires an admitted request without allowing a replacement to race its completion.
    def test_runtime_request_does_not_follow_replacement(self):
        station = self.pair.stations[0]
        old = station.engine
        with self.assertRaisesRegex(ValueError, "runtime changed"):
            with station.runtime_request() as engine:
                self.assertIs(engine, old)
                station.cut_power()
                station.tick()
                self.assertIsNone(station.engine)
        station.tick()
        self.assertIsNotNone(station.engine)
        self.assertIsNot(station.engine, old)

    # Exercise the physical trip, the separate SMS, and the breaker latch through the real input path.
    def test_fresh_water_trip_voltage_and_manual_reset(self):
        from core.sms_text import FRESH_WATER_SHUTOFF

        station = self.pair.stations[0]
        station.engine.subscriptions.command("+12065550101", "SUBSCRIBE Morgan")
        update_control(self.c, {"paused": True, "faults": {"lake": {"cb4_open": True}}})
        update_control(
            self.c, {"physical_float": {"prefix": "lake", "name": "high", "value": True}}
        )
        self.step(0)
        self.assertNotIn("high_water", station.engine.s["alarms"])
        self.step(0)
        model = self.pair.clock.physical
        self.assertFalse(model.shunt_trip_voltage)
        self.assertFalse(model.well_breaker_tripped)
        self.assertTrue(
            any(
                "Please stop all water use, including flushing toilets. A septic tank is too full."
                in m["message"]
                for m in station.phone_snapshot()["messages"]
            )
        )
        self.assertFalse(
            any(FRESH_WATER_SHUTOFF in m["message"] for m in station.phone_snapshot()["messages"])
        )

        update_control(self.c, {"faults": {"lake": {"cb4_open": False}}})
        self.step(0)
        self.assertTrue(model.shunt_trip_voltage)
        self.assertTrue(model.well_breaker_tripped)
        update_control(self.c, {"well_breaker_on": True})
        self.step(1)
        self.assertTrue(model.well_breaker_tripped)
        self.assertFalse(model.well_breaker_on)
        self.assertEqual(
            sum(FRESH_WATER_SHUTOFF in m["message"] for m in station.phone_snapshot()["messages"]),
            1,
        )
        self.assertEqual(
            station.engine.s["alarms"]["high_water"]["next_reminder_at"]
            - station.engine.s["alarms"]["high_water"]["last_notice"],
            14400,
        )

        update_control(self.c, {"faults": {"lake": {"cb4_open": True}}})
        self.assertFalse(model.shunt_trip_voltage)
        self.assertFalse(model.well_breaker_on)
        self.step(0)
        self.step(0)
        self.assertTrue(
            any(
                "Please stop all water use now. Please make sure someone has called the plumber."
                in m["message"]
                for m in station.phone_snapshot()["messages"]
            )
        )
        update_control(
            self.c, {"physical_float": {"prefix": "lake", "name": "high", "value": False}}
        )
        self.step(0)
        self.assertFalse(model.shunt_trip_voltage)
        self.assertTrue(model.well_breaker_tripped)
        update_control(self.c, {"well_breaker_on": True})
        self.assertFalse(model.well_breaker_tripped)
        self.assertTrue(model.well_breaker_on)
        self.assertEqual(
            sum(FRESH_WATER_SHUTOFF in m["message"] for m in station.phone_snapshot()["messages"]),
            1,
        )

    # With CB4 already closed, the same reading queues the septic warning first.
    def test_trip_voltage_and_septic_warning_from_the_same_sample(self):
        from core.sms_text import FRESH_WATER_SHUTOFF

        station = self.pair.stations[0]
        station.engine.subscriptions.command("+12065550101", "SUBSCRIBE Morgan")
        update_control(self.c, {"paused": True})
        update_control(
            self.c, {"physical_float": {"prefix": "lake", "name": "high", "value": True}}
        )
        self.step(0)
        self.assertNotIn("high_water", station.engine.s["alarms"])
        self.step(0)
        messages = [m["message"] for m in reversed(station.phone_snapshot()["messages"])]
        notices = [
            m for m in messages if "A septic tank is too full." in m or FRESH_WATER_SHUTOFF in m
        ]
        self.assertEqual(len(notices), 2)
        self.assertIn(
            "Please stop all water use, including flushing toilets. A septic tank is too full.",
            notices[0],
        )
        self.assertIn(FRESH_WATER_SHUTOFF, notices[1])

    # Manual OFF consumes the reserve by volume, caps a partial pulse and restores supply on ON.
    def test_household_inflow_stops_after_fixed_reserve(self):
        from unittest.mock import patch

        update_control(self.c, {"paused": True, "occupancy_mode": "fixed", "occupied_homes": 1})
        update_control(self.c, {"well_breaker_on": False})
        model = self.pair.clock.physical
        self.assertFalse(model.well_breaker_on)
        self.assertFalse(model.well_breaker_tripped)
        initial = model.generated
        with patch.object(model.houses, "rate", side_effect=lambda wall, state: (2.0, wall + 100)):
            self.step(64)
            self.assertAlmostEqual(model.generated - initial, 128)
            self.assertAlmostEqual(model.fresh_water_gallons, 2)
            self.step(5)
            self.assertAlmostEqual(model.generated - initial, 130)
            self.assertEqual(model.fresh_water_gallons, 0)
            self.assertTrue(
                model.snapshot(read_control(self.c))["fresh_water_interlock"]["water_dry"]
            )
            self.step(5)
            self.assertAlmostEqual(model.generated - initial, 130)
            update_control(self.c, {"well_breaker_on": True})
            self.step(1)
            self.assertAlmostEqual(model.generated - initial, 132)
            self.assertEqual(model.fresh_water_gallons, 130)

    # A submitted administrator reboot restarts only one virtual monitor and retains durable totals.
    def test_sms_modem_reboot_isolated_from_host_and_partner(self):
        station, partner = self.pair.stations
        engine, other = station.engine, partner.engine
        owner = "+12065550101"
        engine.subscriptions.command(owner, "SUBSCRIBE Bill")
        engine.subscriptions.set_administrator(owner, True)
        engine.s["pumps"]["pump1"]["starts"] = 42
        engine.activity.rows = [[1, 1, 1500], [2, 1, 1500], [17, 4, 123000]]
        expected = engine.activity.record()
        engine.receive_sms(owner, "REBOOT")
        engine.receive_sms(owner, "REBOOT CONFIRM " + engine.manual_reboot.pending[1])
        self.pair.drain()
        self.assertTrue(engine.manual_reboot.requested)
        self.step(0)  # Normal paused sampling must act on the submitted text reboot.
        self.assertIsNone(station.engine)
        deadline = station.boot_until
        for _ in range(3):
            self.pair.advance()
        self.assertEqual(station.boot_until, deadline)
        self.assertTrue(station.lifecycle_state()["rebooting"])
        self.assertIsNone(station.lifecycle_state()["started_at"])
        self.assertEqual(station.lifecycle_state()["power_cycle_seconds_remaining"], 10)
        self.step(10)
        self.assertEqual(station.lifecycle_state()["power_cycle_seconds_remaining"], 0)
        self.step(59)
        self.assertIsNone(station.engine)
        self.step(1)
        self.assertIsNot(station.engine, engine)
        self.assertIs(partner.engine, other)
        self.assertTrue(station.engine.subscriptions.administrator_info(owner)[1])
        self.assertEqual(station.engine.s["pumps"]["pump1"]["starts"], 42)
        self.assertEqual(station.engine.activity.record(), expected)
        self.assertFalse(station.engine.manual_reboot.requested)

    # A persistent simulated DAS failure uses the shared policy and timer, without affecting the plant.
    def test_persistent_das_failure_power_cycle(self):
        station, peer = self.pair.stations
        other = peer.engine
        simulation_action(station.source, scenario="fault")
        self.step(1)
        self.step(299)
        self.assertIsNotNone(station.engine)
        self.step(1)
        self.assertIsNone(station.engine)
        self.assertIs(peer.engine, other)
        self.assertEqual(station.lifecycle_state()["power_cycle_seconds_remaining"], 10)
        self.assertEqual(station.last_recovery, "Persistent DAS acquisition failure")
        simulation_action(station.source, scenario="normal")
        self.step(70)
        self.assertIsNotNone(station.engine)

    # At 8192 seconds the clock spacing doubles, so a 60-second deadline can round up.
    def test_power_cycle_countdowns_cross_clock_precision_boundary(self):
        from math import nextafter, ulp

        station = self.pair.stations[0]
        station.c["simulator_power_off_seconds"] = 60
        start = 8150.0 + 3 * ulp(8150.0)
        self.pair.clock.mono = start
        station.start_power_cycle()
        for now, off, boot in (
            (start, 60, 120),
            (start + 0.25, 60, 120),
            (start + 1, 59, 119),
            (station.power_off_until, 0, 60),
            (nextafter(station.boot_until, 0), 0, 1),
            (station.boot_until, 0, 0),
        ):
            with self.subTest(now=now):
                self.pair.clock.mono = now
                state = station.lifecycle_state()
                self.assertEqual(state["power_cycle_seconds_remaining"], off)
                self.assertEqual(state["boot_seconds_remaining"], boot)
                self.assertEqual(state["rebooting"], boot > 0)

    # A one-minute timer delays power restoration without shortening the next boot.
    def test_one_minute_timer_then_separate_boot(self):
        station, peer = self.pair.stations
        other = peer.engine
        station.c["simulator_power_off_seconds"] = 60
        station.start_power_cycle()
        self.assertEqual(station.lifecycle_state()["power_cycle_seconds_remaining"], 60)
        self.step(60)
        self.assertIsNone(station.engine)
        self.assertEqual(station.boot_until, self.pair.clock.monotonic() + 60)
        self.step(59)
        self.assertIsNone(station.engine)
        self.step(1)
        self.assertIsNotNone(station.engine)
        self.assertIs(peer.engine, other)

    # The annual local-time exercise runs once at one station, not its peer.
    def test_annual_exercise_staggered_and_once(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo
        from core.durable_records import read_pair

        station, peer = self.pair.stations
        other = peer.engine
        self.pair.clock.wall = datetime(
            2026, 12, 3, 4, 0, tzinfo=ZoneInfo("America/Los_Angeles")
        ).timestamp()
        self.step(1)
        self.assertIsNone(station.engine)
        self.assertIs(peer.engine, other)
        self.assertEqual(station.last_recovery, "Annual power-cycle exercise")
        self.step(70)
        self.step(1)
        self.assertIsNotNone(station.engine)
        record = read_pair(
            Path(station.c["subscriptions_file"]).parent / "recovery.json", legacy=True
        )[1]
        self.assertEqual(record["annual_year"], 2026)
        self.assertEqual(len(record["attempts"]), 1)

    # Quiet jumps must stop at ten in the configured station zone, not skip the update.
    def test_quiet_jump_stops_at_ten_local(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo

        self.pair.clock.mono = 100
        self.pair.clock.wall = datetime(
            2026, 11, 22, 9, 59, 30, tzinfo=ZoneInfo("America/New_York")
        ).timestamp()
        for station in self.pair.stations:
            station.c["display_timezone"] = "America/New_York"
            station.boot_until = None
            engine = station.engine
            engine.c["display_timezone"] = "America/New_York"
            engine.daily_status.timezone = ZoneInfo("America/New_York")
            engine.counter_store.next_due = 7300
            engine.station_link.next_check = 7300
            engine.station_link.pending.clear()
            engine.messages.pending.clear()
        with patch.object(self.pair, "quiet", return_value=True):
            self.assertEqual(
                self.pair.next_instant(
                    3700, {"rate": 1000, "activity": False, "manual_physics": False}
                ),
                130,
            )

    # Fresh paused startup qualifies physical inputs and answers STATUS without running households.
    def test_fresh_paused_status(self):
        self.pair.close()
        self.start_pair()
        update_control(self.c, {"paused": True})
        frozen = read_control(self.c)
        future = self.pair.stations[0].submit("+12065550101", "STATUS")
        for _ in range(4):
            self.pair.advance()
        self.assertTrue(future.done())
        self.assertEqual(self.pair.clock.mono, self.pair.clock.started_mono)
        self.assertEqual(view(self.c)["now"], frozen["wall"])
        self.assertEqual(self.pair.stations[0].engine.s["quality"], "good")
        texts = [m["message"] for m in self.pair.stations[0].phone_snapshot()["messages"]]
        self.assertTrue(any(REASSURANCE in text for text in texts), texts)

    def test_normal_pumping_is_quiet_and_answers_status(self):
        """Count both pumps at both stations. Only the requested replies should reach the phone."""
        lift, sand = self.pair.stations
        phone = "+12065550101"
        for station in (lift, sand):
            station.engine.subscriptions.command(phone, "SUBSCRIBE Morgan")
            station.engine.subscriptions.command(phone, "UPDATES OFF")
        for count, pump in enumerate((0, 1, 0, 2, 0), 1):
            for station in (lift, sand):
                simulation_action(station.source, scenario="lead" if pump else "normal")
                if pump == 2:
                    simulation_action(
                        station.source, updates={"pump1_running": False, "pump2_running": True}
                    )
            self.step(1)
            lift.submit(phone, "STATUS")
            for _ in range(4):
                self.step(1)
            for station in (lift, sand):
                self.assertFalse(station.engine.s["alarms"])
            received = lift.phone_snapshot()["messages"]
            self.assertEqual(len(received), count)
            self.assertIn(BOTH_HEALTHY, received[0]["message"])
            self.assertFalse(sand.phone_snapshot()["messages"])
        for station in (lift, sand):
            for pump_name in ("pump1", "pump2"):
                self.assertEqual(station.engine.s["pumps"][pump_name]["starts"], 1)

    # A quiet jump stops at the earliest link deadline and avoids artificial input outages.
    def test_quiet_deadlines_and_real_read_errors(self):
        self.assertTrue(self.pair.quiet())
        now = self.pair.clock.monotonic()
        state = {**read_control(self.c), "rate": 100000, "activity": False}
        self.pair.stations[0].engine.station_link.next_check = now + 90
        instant = self.pair.next_instant(now + 86400, state)
        self.assertLessEqual(instant, now + 90)
        levels = self.pair.stations[0].engine.water_levels
        levels.elapsed("lag", True, now)
        self.assertFalse(self.pair.quiet())
        self.assertLessEqual(self.pair.next_instant(now + 86400, state), now + 1)
        levels.elapsed("lag", False, now)
        simulation_action(self.c["reader"]["input_file"], scenario="fault")
        self.assertFalse(self.pair.quiet())
        self.step(1)
        self.assertNotEqual(self.pair.stations[0].engine.s["quality"], "good")

    # Check paused API edits on both panels. The hydraulic suite owns the flow curve.
    def test_paused_motor_and_outlet_edits(self):
        update_control(self.c, {"occupancy_mode": "fixed", "occupied_homes": 0, "paused": True})
        for prefix in ("lake", "sand"):

            def apply(station=prefix, **edits):
                """Change one pump through the paired control path before reading the panel."""
                faults = {"pump1_mode": "hand", "pump2_mode": "off", **edits}
                update_control(self.c, {"faults": {station: faults}})
                self.pair.advance()

            apply(pump1="no_start", pump1_blocked=True)
            panel = getattr(self.pair.clock.physical, prefix)
            self.assertFalse(panel.running[0])
            apply(pump1="healthy", pump1_blocked=True)
            self.assertTrue(panel.running[0])
            self.assertEqual(panel.blockages, [100, 0])
            for percent in (50, 0):
                apply(pump1="healthy", pump1_blockage=percent)
                self.assertTrue(panel.running[0])
                self.assertEqual(panel.blockages, [percent, 0])
        for bad in (-1, 101, True, 50.0, "50", None):
            with self.assertRaises(ValueError):
                update_control(self.c, {"faults": {"lake": {"pump1_blockage": bad}}})
        with self.assertRaises(ValueError):
            update_control(self.c, {"faults": {"lake": {"pump1_blocked": "yes"}}})

    # A paused phone query drains immediately, without advancing deadlines or the displayed date.
    def test_paused_commands_and_resume_continuity(self):
        frozen = update_control(self.c, {"paused": True})
        future = self.pair.stations[0].submit("2065550101", "HELP")
        self.pair.advance()
        self.assertTrue(future.done())
        self.assertIn("SUBSCRIBE Pat", future.result())
        self.assertEqual(view(self.c)["now"], frozen["now"])
        update_control(self.c, {"rate": 100000})
        resumed = update_control(self.c, {"rate": 1, "paused": False})
        self.assertEqual(resumed["now"], frozen["now"])
        self.assertTrue(resumed["fast_supported"])

    # Pausing flushes throttled display files once, preserving failed acquisitions and manual edits.
    def test_pause_displays_final_evaluated_physical_state(self):
        update_control(self.c, {"occupancy_mode": "fixed", "occupied_homes": 0})
        self.step(1)
        model = self.pair.clock.physical
        model.set_level("lake", {"high_water": True})
        source = self.c["reader"]["input_file"]
        simulation_action(source, updates={"high_water": False, "pump1_running": False})
        peer_source = self.pair.stations[1].c["reader"]["input_file"]
        simulation_action(peer_source, scenario="fault")
        failed = simulation_action(peer_source)
        update_control(self.c, {"paused": True})
        actual = simulation_action(source)["inputs"]
        for key, value in model.lake.inputs().items():
            self.assertEqual(actual[key], value, key)
        self.assertEqual(simulation_action(peer_source), failed)
        simulation_action(source, updates={"high_water": False})
        update_control(self.c, {"paused": True})
        self.assertFalse(simulation_action(source)["inputs"]["high_water"])

    # Fast quiet evaluation and ordinary one-second observations preserve short-run results.
    def test_short_fast_and_normal_equivalence(self):
        self.assertTrue(self.pair.quiet())
        original = [s.engine.s["pumps"].copy() for s in self.pair.stations]
        start = self.pair.clock.mono
        state = {**read_control(self.c), "rate": 100000, "activity": False}
        # Two hours, not a multi-year simulation; each skip honors the same deadlines.
        while self.pair.clock.mono < start + 7200:
            instant = self.pair.next_instant(start + 7200, state)
            for station in self.pair.stations:
                station.engine.last_mono = instant - 1
            self.step(instant - self.pair.clock.mono)
        for station, previous in zip(self.pair.stations, original):
            self.assertEqual(station.engine.s["quality"], "good")
            self.assertFalse(station.engine.s["alarms"])
            for pump in previous:
                self.assertEqual(
                    station.engine.s["pumps"][pump]["starts"], previous[pump]["starts"]
                )
                self.assertEqual(station.engine.s["pumps"][pump]["observed_runtime_seconds"], 0)
            self.assertIsNotNone(station.engine.station_link.last_verified)
        self.assertEqual(adapter.PAIR_CLOCK, self.pair.clock)

    # Quiet and one-second evaluation keep independent model water and observed meters consistent.
    def test_generated_cycle_equivalence(self):
        results = []
        initial_wall = self.pair.clock.wall
        for rate in (1, 100000):
            if rate != 1:
                self.pair.close()
                self.configure_pair(self.root / "comparison")
                self.start_pair()
            self.pair.clock.wall = initial_wall
            update_control(self.pair.stations[0].c, {"activity": False})
            for _ in range(4):
                self.step(1)
            update_control(
                self.pair.stations[0].c, {"occupancy_mode": "fixed", "occupied_homes": 0}
            )
            state = read_control(self.pair.stations[0].c)
            for station in self.pair.stations:
                station.sample(state)
            model = self.pair.clock.physical
            model.lake.water = 45 * 35
            for station in self.pair.stations:
                station.sample(state)
            start = self.pair.clock.mono
            while self.pair.clock.mono < start + 4000:
                instant = self.pair.next_instant(start + 4000, {**state, "rate": rate})
                self.step(instant - self.pair.clock.mono)
            results.append(
                (
                    [
                        (
                            s.engine.s["pumps"]["pump1"]["starts"],
                            s.engine.s["pumps"]["pump1"]["observed_runtime_seconds"],
                            set(s.engine.s["alarms"]),
                        )
                        for s in self.pair.stations
                    ],
                    model.lake.water,
                    model.sand.water,
                )
            )
        for slow, fast in zip(results[0][0], results[1][0]):
            self.assertEqual(slow[0], fast[0])
            self.assertEqual(slow[2], fast[2])
            self.assertAlmostEqual(slow[1], fast[1], places=6)
        self.assertEqual(model.lake.starts, [1, 1])
        self.assertAlmostEqual(results[0][1], results[1][1])
        self.assertAlmostEqual(results[0][2], results[1][2])
        self.assertEqual(results[1][0][0][0], 1)
        self.assertTrue(268 <= results[1][0][0][1] <= 271)

    # Restarting a simulator must not preserve a future daily-check suppression date.
    def test_future_schedule_rebased_without_resetting_totals(self):
        station = self.pair.stations[0]
        station.engine.daily_status.state = {"checked_date": "2099-01-01", "activity": True}
        station.engine.s["pumps"]["pump1"]["starts"] = 123
        station.close()
        station.cut_power()
        station.tick()
        self.assertIsNone(station.engine.daily_status.state["checked_date"])
        self.assertTrue(station.engine.daily_status.state["activity"])
        self.assertEqual(station.engine.s["pumps"]["pump1"]["starts"], 123)

    # Reuse acquisition only inside one decision and still feed the shared error handling.
    def test_single_decision_acquisition_reuse(self):
        station = self.pair.stations[0]
        state = {**read_control(self.c), "rate": 100000}
        observations = {}
        with patch.object(station, "acquire", wraps=station.acquire) as acquire:
            self.pair.next_instant(self.pair.clock.mono + 3600, state, observations)
            station.sample(state, observations.get(station))
            self.assertEqual(acquire.call_count, 1)
        failed = {"ok": False, "error": "profile test read failure"}
        station.sample(state, failed)
        self.assertNotEqual(station.engine.s["quality"], "good")
        with patch.object(station, "acquire", wraps=station.acquire) as acquire:
            station.sample(state)
            self.assertEqual(acquire.call_count, 1)

    # Monitor power and link loss do not stop the underlying independently powered panel model.
    def test_physics_independent_of_monitor_power_and_link(self):
        update_control(self.c, {"occupancy_mode": "fixed", "occupied_homes": 0})
        self.step(1)
        model = self.pair.clock.physical
        model.lake.water = 45 * 35
        self.pair.stations[0].set_position("OFF")
        self.pair.stations[1].set_position("OFF")
        for _ in range(600):
            self.pair.clock.wall += 1
            self.pair.clock.mono += 1
            self.pair.stations[0].generator.activity_sample(
                {"ok": False}, self.pair.clock.wall, read_control(self.c)
            )
        self.assertGreater(model.lake.pumped, 0)
        self.assertGreater(
            model.pipe.water, model.pipe.minimum
        )  # Idle pipe refills before downstream delivery.
        self.pair.stations[1].set_position("ON")
        self.step(1)
        self.assertIs(self.pair.clock.physical, model)

    # Empty homes retain stored water, while failed acquisition is never replaced by good data.
    def test_zero_homes_retains_model_and_reader_failure(self):
        from targets.simulator.exchange_view import set_conditions

        update_control(self.c, {"occupancy_mode": "fixed", "occupied_homes": 4})
        self.step(1)
        model = self.pair.clock.physical
        model.lake.water = 45 * 35
        update_control(self.c, {"occupied_homes": 0})
        set_conditions(self.c, True, True)
        simulation_action(self.c["reader"]["input_file"], scenario="fault")
        self.step(10)
        self.assertIs(self.pair.clock.physical, model)
        self.assertGreater(model.lake.pumped, 0)
        self.assertNotEqual(self.pair.stations[0].engine.s["quality"], "good")
        simulation_action(self.c["reader"]["input_file"], scenario="normal")
        self.step(1)
        self.assertEqual(self.pair.stations[0].engine.s["quality"], "unknown")
        self.step(1)
        self.assertEqual(self.pair.stations[0].engine.s["quality"], "good")

    # OFF discards live state while keeping received phone messages and durable totals separate.
    def test_power_cycle(self):
        station = self.pair.stations[0]
        station.submit("2065550101", "HELP")
        self.pair.drain()
        self.assertTrue(station.phone_snapshot()["messages"])
        station.set_position("OFF")
        self.step(1)
        self.assertIsNone(station.engine)
        self.assertTrue(station.phone_snapshot()["messages"])
        station.set_position("ON")
        self.step(1)
        self.assertIsNotNone(station.engine)
        self.assertEqual(station.engine.s["pumps"]["pump1"]["starts"], 0)

    # Removing hardware preserves subscriptions and plant operation, then uses ordinary startup.
    def test_uninstalled_monitor_preserves_physical_system(self):
        station = self.pair.stations[1]
        station.set_installed(False)
        self.assertIsNone(station.engine)
        self.assertEqual(station.position(), "OFF")
        update_control(self.c, {"occupancy_mode": "fixed", "occupied_homes": 4})
        before = self.pair.clock.physical.generated
        self.step(86400)
        self.assertGreater(self.pair.clock.physical.generated, before)
        station.set_installed(True)
        self.assertIsNotNone(station.engine)

    # Separate high-water episodes accumulate observed counts and durations without counting idle time.
    def test_sand_filter_high_water_meter(self):
        station = self.pair.stations[1]
        source = station.c["reader"]["input_file"]
        for active, delta in ((True, 1), (True, 7), (False, 3), (True, 2), (False, 2)):
            simulation_action(source, updates={"high_water": active})
            self.step(delta)
        self.assertEqual(station.high_meter["count"], 2)
        # A fractional clock can lose one tick of precision when it crosses a power of two.
        self.assertAlmostEqual(
            station.high_meter["seconds"], 12, delta=ulp(self.pair.clock.monotonic())
        )
        self.assertFalse(station.high_meter["active"])

    # Fresh runs reset saved meters and traffic while retaining site configuration.
    def test_fresh_run_resets_all_statistics(self):
        from targets.simulator.interactive_pair import reset_run_statistics
        from targets.simulator.exchange_view import traffic

        runtime = Path(self.c["volatile_directory"])
        traffic(self.c, increment=True)
        traffic(self.c, increment=True, phones=True)
        (runtime / "exchange-history.json").write_text('{"records":[]}')
        (runtime / "exchange-conditions.json").write_text('{"blocked":true}')
        counter = Path(self.c["counter_snapshot_directory"]) / "counters-a.txt"
        counter.parent.mkdir(parents=True, exist_ok=True)
        counter.write_text("old snapshot")
        reset_run_statistics(self.c)
        self.assertFalse(counter.exists())
        self.assertEqual(traffic(self.c)["sent"], 0)
        self.assertEqual(traffic(self.c).get("phones_sent", 0), 0)
        self.assertFalse((runtime / "exchange-history.json").exists())
        self.assertTrue((runtime / "exchange-conditions.json").exists())

    # Forced reset abandons volatile engine/queues with no checkpoint or TEST cleanup.
    def test_forced_reset_fresh_runtime(self):
        import gc, weakref

        station = self.pair.stations[0]
        old = station.engine
        reference = weakref.ref(old)
        old.extra_reset_sentinel = object()
        before = self.pair.stations[1].engine
        with patch.object(old, "checkpoint_counters") as save:
            station.lifecycle("reset_hold")
            self.assertIsNone(station.engine)
            save.assert_not_called()
        del old
        gc.collect()
        self.assertIsNone(reference())
        station.lifecycle("reset_release")
        self.step(59)
        self.assertIsNone(station.engine)
        self.step(2)
        self.assertIsNotNone(station.engine)
        self.assertFalse(hasattr(station.engine, "extra_reset_sentinel"))
        self.assertIs(before, self.pair.stations[1].engine)

    # Both station and monitor power boundaries preserve independent plant/clock operation.
    def test_station_power_and_stale_recovery(self):
        update_control(self.c, {"occupancy_mode": "fixed", "occupied_homes": 4})
        self.step(1)
        model = self.pair.clock.physical
        station = self.pair.stations[0]
        watch = station.engine.deadlines
        station.lifecycle("station_power", False)
        self.step(300)
        self.assertIsNone(station.engine)
        self.assertFalse(any(model.lake.running))
        self.assertTrue(all(v is False for v in model.lake.inputs().values()))
        station.lifecycle("station_power", True)
        self.step(61)
        new = station.engine
        station.stalled(watch, "old runtime")
        self.pair.drain()
        self.assertIs(station.engine, new)
        station.stalled(new.deadlines, "input reader stalled")
        self.pair.drain()
        self.assertIsNone(station.engine)
        self.assertEqual(station.last_recovery, "input reader stalled")
        self.step(71)
        self.assertIsNotNone(station.engine)
        # A repeated stall within the common reboot budget restarts only the app, not the modem.
        station.device_counts = {"sent": 123, "received": 7}
        station.stalled(station.engine.deadlines, "input reader stalled")
        self.pair.drain()
        self.assertIsNone(station.engine)
        self.assertEqual(station.device_counts["sent"], 123)
        self.step(2)
        self.assertIsNotNone(station.engine)

    # One-shot UI fault expires the real shared inspector and exercises the durable reboot budget.
    def test_watchdog_fault_uses_shared_deadline_and_recovery(self):
        from core.durable_records import read_pair, present

        station, peer = self.pair.stations
        other = peer.engine
        old = station.engine
        watch = old.deadlines
        model = self.pair.clock.physical
        station.device_counts = {"sent": 123, "received": 7}
        with patch.object(watch, "inspect", wraps=watch.inspect) as inspect:
            first = station.inject_watchdog_stall(True)
            inspect.assert_called()
        self.assertEqual(watch.reason, "monitoring loop stalled")
        self.assertEqual(first["last_recovery_kind"], "power_cycle")
        self.assertEqual(first["boot_seconds_remaining"], 70)
        self.assertTrue(first["watchdog_booting"])
        self.assertFalse(first["watchdog_available"])
        self.assertEqual(station.device_counts, {"sent": 0, "received": 0})
        self.assertIsNone(station.engine)
        self.assertIs(peer.engine, other)
        self.assertIs(self.pair.clock.physical, model)
        with self.assertRaises(ValueError):
            station.inject_watchdog_stall(True)
        self.assertEqual(first["power_cycle_seconds_remaining"], 10)
        self.step(69)
        self.assertIsNone(station.engine)
        self.step(1)
        self.assertIsNotNone(station.engine)
        self.assertIsNot(station.engine, old)
        self.assertEqual(station.lifecycle_state()["last_recovery_kind"], "power_cycle")
        # A second stall within the real-hour allowance must preserve the modem state.
        station.device_counts = {"sent": 456, "received": 12}
        second = station.inject_watchdog_stall(True)
        self.assertEqual(second["last_recovery_kind"], "monitor")
        self.assertEqual(second["boot_seconds_remaining"], 1)
        self.assertEqual(station.device_counts, {"sent": 456, "received": 12})
        self.assertIs(peer.engine, other)
        path = Path(station.c["subscriptions_file"]).expanduser().parent / "recovery.json"
        record = read_pair(path, legacy=True)[1]
        self.assertTrue(record["blocked"])
        self.assertEqual(len(record["attempts"]), 1)
        self.step(1)
        self.assertIsNotNone(station.engine)
        self.assertFalse(station.lifecycle_state()["watchdog_booting"])
        with self.assertRaises(ValueError):
            station.inject_watchdog_stall(False)
        self.pair.reset()
        self.assertIsNone(station.lifecycle_state()["last_recovery_kind"])
        self.assertFalse(present(path))
        self.assertEqual(station.inject_watchdog_stall(True)["last_recovery_kind"], "power_cycle")

    # A watchdog injection is not a persistent panel fault and cannot repair an absent monitor.
    def test_watchdog_fault_is_independent_of_input_failure_and_power(self):
        station = self.pair.stations[0]
        simulation_action(station.source, scenario="fault")
        station.inject_watchdog_stall(True)
        self.assertFalse(simulation_action(station.source)["ok"])
        self.step(70)
        self.assertFalse(station.source_record["ok"])
        station.lifecycle("monitor_power", False)
        with self.assertRaises(ValueError):
            station.inject_watchdog_stall(True)

    # A fresh backend discards stale manual pumping/alarm input files without touching phones.
    def test_fresh_source_initialization(self):
        from targets.simulator.interactive_pair import initialize_sources

        source = Path(self.c["reader"]["input_file"])
        simulation_action(source, scenario="high", breaker="OFF")
        initialize_sources(self.paths)
        value = json.loads(source.read_text())
        self.assertEqual(value["monitor_breaker"], "ON")
        self.assertFalse(value["inputs"]["pump1_running"])
        self.assertFalse(value["inputs"]["pump2_running"])
        self.assertFalse(value["inputs"]["panel_alarm"])
        self.assertFalse(value["inputs"]["high_water"])
        self.assertTrue(value["inputs"]["auto_supply"])

    # A power interruption while reset is held must not leave the monitor held forever.
    def test_power_during_reset_release(self):
        station = self.pair.stations[0]
        station.lifecycle("reset_hold")
        station.lifecycle("monitor_power", False)
        station.lifecycle("reset_release")
        self.assertFalse(station.reset_held)
        station.lifecycle("monitor_power", True)
        self.step(61)
        self.assertIsNotNone(station.engine)

    # Saved meters survive abrupt reset; subsequent unsaved activity does not sneak through RAM.
    def test_reset_uses_saved_meters_only(self):
        station = self.pair.stations[0]
        station.engine.s["pumps"]["pump1"]["starts"] = 10
        station.engine.checkpoint_counters(shutdown=True)
        station.engine.s["pumps"]["pump1"]["starts"] = 25
        station.lifecycle("reset_hold")
        station.lifecycle("reset_release")
        self.step(61)
        self.assertEqual(station.engine.s["pumps"]["pump1"]["starts"], 10)

    # Complete outages retain water and recover either station first, including during physical TEST.
    def test_staggered_power_restore_both_orders(self):
        update_control(self.c, {"occupancy_mode": "fixed", "occupied_homes": 0})
        self.step(1)
        model = self.pair.clock.physical
        for order in ((0, 1), (1, 0)):
            for station in self.pair.stations:
                station.lifecycle("station_power", False)
            old_time = self.pair.clock.mono
            self.step(120)
            self.assertEqual(self.pair.clock.mono, old_time + 120)
            self.assertIs(self.pair.clock.physical, model)
            self.assertFalse(any(model.lake.running) or any(model.sand.running))
            first, last = [self.pair.stations[i] for i in order]
            first.lifecycle("station_power", True)
            self.step(61)
            self.assertIsNotNone(first.engine)
            if last.c["panel_profile"] == "sand_filter":
                self.assertIsNotNone(last.engine)
            else:
                self.assertIsNone(last.engine)
            last.lifecycle("station_power", True)
            self.step(61)
            self.assertIsNotNone(last.engine)

    # Power/reset/mode changes remain effective with paused, normal and accelerated clocks in every activity mode.
    def test_power_controls_all_modes_and_clocks(self):
        for mode in ("inputs", "fixed", "seasonal"):
            for speed in (0, 1, 100000):
                changes = {"occupancy_mode": mode, "paused": speed == 0}
                if speed:
                    changes["rate"] = speed
                update_control(self.c, changes)
                station = self.pair.stations[0]
                station.lifecycle("monitor_power", False)
                self.assertIsNone(station.engine)
                station.lifecycle("monitor_power", True)
                self.assertTrue(station.lifecycle_state()["rebooting"])
                self.assertTrue(station.lifecycle_state()["monitor_power"])
                self.step(61)
                self.assertIsNotNone(station.engine)
                station.lifecycle("reset_hold")
                self.assertIsNone(station.engine)
                station.lifecycle("reset_release")
                self.step(61)
                self.assertIsNotNone(station.engine)

    # Only new deliveries matter, regardless of how a future startup notice is worded.
    def test_restarts_do_not_broadcast_startup_notices(self):
        local, peer = self.pair.stations
        local.engine.subscriptions.command("2065550101", "SUBSCRIBE Alice")
        local.engine.subscriptions.command("2065550101", "UPDATES OFF")
        self.step(4)
        self.pair.drain()
        for station in (local, peer):
            before = [s.phone_snapshot()["messages"] for s in (local, peer)]
            station.lifecycle("reset_hold")
            station.lifecycle("reset_release")
            self.step(61)
            self.step(3)
            self.pair.drain()
            self.assertEqual([s.phone_snapshot()["messages"] for s in (local, peer)], before)

    # Live occupancy edits preserve tanks, histories and physics while every home contributes.
    def test_live_home_resize_preserves_physical_state(self):
        from targets.simulator.virtual_system import save_settings, load_settings

        update_control(self.c, {"occupancy_mode": "seasonal", "season": "all"})
        self.step(1)
        model = self.pair.clock.physical
        model.lake.water = 1500
        model.lake.pumped = 123
        for count in (10, 4, 10):
            settings = load_settings(self.c)
            settings["homes"] = count
            save_settings(self.c, settings)
            for station in self.pair.stations:
                station.generator.activity_sample(
                    {"ok": False}, self.pair.clock.wall, read_control(self.c)
                )
            self.assertIs(model, self.pair.clock.physical)
            self.assertEqual(model.lake.water, 1500)
            self.assertEqual(model.lake.pumped, 123)
            self.assertEqual(model.houses.c["homes"], count)

    # A rejected batch must leave both the model and saved controls untouched.
    def test_rejected_controls_preserve_physical_state(self):
        model = self.pair.clock.physical
        before = read_control(self.c)
        original = model.signals("lake")["high_water"]
        edit = {"prefix": "lake", "name": "high", "value": not original}
        for invalid in ({"rate": 0}, {"occupied_homes": -1}, {"activity": True}):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    update_control(self.c, {"physical_float": edit, **invalid})
                self.assertEqual(model.signals("lake")["high_water"], original)
                self.assertNotIn("high_water", model.signal_overrides["lake"])
                self.assertEqual(read_control(self.c), before)
        # Invalid batches must also leave the other immediate model actions untouched.
        for change, owner, method in (
            ({"toggle_home": 0}, model.houses, "toggle"),
            ({"alarm_action": "silence"}, model.lake, "alarm_action"),
            ({"float_hold": {"prefix": "lake", "name": "high"}}, model, "toggle_float_hold"),
        ):
            with self.subTest(change=change), patch.object(owner, method) as apply_change:
                with self.assertRaisesRegex(ValueError, "Speed"):
                    update_control(self.c, {**change, "rate": 0})
                apply_change.assert_not_called()
                self.assertEqual(read_control(self.c), before)
        update_control(self.c, {"physical_float": edit})
        self.assertEqual(model.signals("lake")["high_water"], not original)

    # Signal edits do not alter water or activity mode and expire on a natural float transition.
    def test_forced_float_isolated_and_released(self):
        update_control(self.c, {"occupancy_mode": "fixed", "occupied_homes": 0})
        self.step(1)
        model = self.pair.clock.physical
        before = model.lake.water
        model.force_signal("lake", "high_water", True)
        self.assertTrue(model.signals("lake")["high_water"])
        self.assertEqual(model.lake.water, before)
        self.assertFalse(model.lake.contacts["lead"])
        model.force_signal("lake", "high_water", False)
        self.assertFalse(model.signals("lake")["high_water"])
        model.lake.water = 54 * model.c["lake_gallons_per_inch"]
        model.lake.evaluate(model.last)
        self.assertTrue(model.signals("lake")["high_water"])
        self.assertNotIn("high_water", model.signal_overrides["lake"])

    # Restarts increment persistent software accounting while unexpected counts stay volatile.
    def test_restart_and_unexpected_accounting(self):
        station = self.pair.stations[0]
        before = station.engine.software_restarts
        station.engine.receive_sms("2065550198", "nonsense")
        self.assertEqual(station.engine.unexpected_messages, 1)
        station.engine.receive_sms("2065550198", "STATUS")
        station.engine.receive_sms("2065550198", "?")
        self.assertEqual(station.engine.unexpected_messages, 1)
        station.lifecycle("reset_hold")
        station.lifecycle("reset_release")
        self.step(61)
        self.assertEqual(station.engine.software_restarts, before + 1)
        self.assertEqual(station.engine.unexpected_messages, 0)

    # Actual simulated power cuts notify either survivor; ordinary transport delivers its own probe.
    def test_partner_power_loss_and_loopback_both_directions(self):
        owner = "+12065550101"
        lake, sand = self.pair.stations
        lake.engine.subscriptions.command(owner, "SUBSCRIBE Bill")
        for _ in range(5):
            self.step(1)
        lake.engine.station_link.poll()
        self.pair.drain()
        self.assertIn(owner, sand.engine.subscriptions.cached_records())
        for victim, survivor, prefix in ((lake, sand, "lake"), (sand, lake, "sand")):
            survivor.engine.outbox.clear()
            action = "station_power" if prefix == "lake" else "monitor_power"
            victim.lifecycle(action, False)
            self.pair.advance()
            self.assertIsNone(victim.engine)
            link = survivor.engine.station_link
            link.start("status", link.exchange())
            self.pair.drain()
            for _ in range(3):
                self.step(301)
            notices = [
                m
                for m in survivor.engine.outbox
                if m["recipient"] == owner and "can't reach" in m["message"]
            ]
            self.assertEqual(len(notices), 1)
            self.assertEqual(survivor.engine.self_text.result, "Text message sent and received.")
            victim.lifecycle(action, True)
            self.pair.advance()
            self.step(120)
            # Rebooted acquisition needs successive fresh polls, not one large clock jump.
            for _ in range(5):
                self.step(1)
            self.assertIsNotNone(victim.engine)
            survivor.engine.station_link.ping(None)
            self.pair.drain()
            self.assertFalse(link.outage_notified)
            restored = [m for m in survivor.engine.outbox if "Communication with" in m["message"]]
            self.assertEqual(
                any("Communication with" in m["message"] for m in sand.engine.outbox),
                survivor is sand,
            )
            self.assertEqual(len(restored), 1)

    # Visitors exercise the same bounded probe without an administrator or subscriber warning.
    def test_visitor_self_text_and_quiet_deadline(self):
        engine = self.pair.stations[0].engine
        engine.outbox.clear()
        prior_counts = dict(self.pair.stations[0].device_counts)
        reply = engine.control.handle("visitor_self_text")
        self.assertIn("Testing", reply["message"])
        deadline = engine.self_text.pending["deadline"]
        state = {**read_control(self.c), "rate": 100000, "activity": False}
        self.assertLessEqual(self.pair.next_instant(deadline + 900, state), deadline)
        self.pair.drain()
        result = engine.control.handle("visitor_state")["self_text"]
        self.assertFalse(result["checking"])
        self.assertEqual(result["result"], "Text message sent and received.")
        self.assertTrue(all(m["recipient"] == engine.c["station_number"] for m in engine.outbox))
        counts = self.pair.stations[0].device_counts
        self.assertEqual(counts.get("phones", 0), prior_counts.get("phones", 0))
        self.assertEqual(counts["sent"], prior_counts["sent"] + 1)
        self.assertEqual(counts["received"], prior_counts["received"] + 1)

    # Physical demand lamps retain Lead during a timed pause and never use monitor inference.
    def test_physical_panel_lamps_pause_and_power(self):
        from targets.simulator.simulation_clock import panel_lamps

        update_control(self.c, {"occupancy_mode": "fixed", "occupied_homes": 0, "paused": True})
        self.pair.advance()
        model = self.pair.clock.physical
        panel = model.lake
        panel.water = panel.c["lake_lead_inches"] * panel.c["lake_gallons_per_inch"]
        panel.evaluate(self.pair.clock.wall)
        lamps = panel_lamps(model, self.pair.clock.wall)["lake"]
        self.assertTrue(lamps["lead"])
        self.assertFalse(lamps["lag"])
        self.assertTrue(any(lamps["pumps"]))
        self.assertIsNone(lamps["pause_seconds"])
        panel.evaluate(self.pair.clock.wall + panel.c["lake_on_seconds"] + 1)
        lamps = panel_lamps(model, self.pair.clock.wall + panel.c["lake_on_seconds"] + 1)["lake"]
        self.assertTrue(lamps["lead"])
        self.assertFalse(any(lamps["pumps"]))
        self.assertAlmostEqual(lamps["pause_seconds"], panel.c["lake_off_seconds"] - 1)
        panel.powered = False
        panel.evaluate(self.pair.clock.wall + 1000)
        lamps = panel_lamps(model, self.pair.clock.wall + 1000)["lake"]
        self.assertFalse(lamps["lead"])
        self.assertFalse(lamps["lag"])
        self.assertFalse(any(lamps["pumps"]))

    # Sand Filter demand survives delay, its one-shot and the remaining pause; motors remain independent.
    def test_sand_panel_demand_through_lag_sequence(self):
        from targets.simulator.simulation_clock import panel_lamps

        update_control(self.c, {"occupancy_mode": "fixed", "occupied_homes": 0, "paused": True})
        self.pair.advance()
        model = self.pair.clock.physical
        panel = model.sand
        wall = self.pair.clock.wall
        panel.water = (panel.c["sand_lag_inches"] + 1) * panel.c["sand_gallons_per_inch"]
        panel.evaluate(wall)
        self.assertEqual(panel.sequence(wall)["phase"], "Dosing")
        for minute, phase, motor in (
            (9, "Lag Delay", False),
            (36, "Lag Run", True),
            (40, "Dose Pause", False),
        ):
            when = wall + minute * 60
            panel.evaluate(when)
            lamps = panel_lamps(model, when)["sand"]
            self.assertTrue(lamps["lead"])
            self.assertTrue(lamps["lag"])
            self.assertEqual(any(lamps["pumps"]), motor)
            self.assertEqual(panel.sequence(when)["phase"], phase)
        storage = panel.c["sand_gallons_per_inch"]
        stop_release = panel.falling_heights["stop"]
        between_releases = (stop_release + panel.falling_heights["lag"]) / 2
        panel.water = between_releases * storage
        panel.evaluate(wall + 2500)
        self.assertTrue(panel_lamps(model, wall + 2500)["sand"]["lead"])
        self.assertFalse(panel_lamps(model, wall + 2500)["sand"]["lag"])
        panel.water = stop_release * storage
        panel.evaluate(wall + 2501)
        self.assertFalse(panel_lamps(model, wall + 2501)["sand"]["lead"])
        panel.powered = False
        panel.evaluate(wall + 2502)
        self.assertFalse(any(panel_lamps(model, wall + 2502)["sand"]["pumps"]))

    # Admission and power loss have a defined order and never cross station generations.
    def test_phone_admission_is_atomic_with_power_cut(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event

        station = self.pair.stations[0]
        old_queue = station.incoming
        submit = old_queue.submit
        entering, release, powering_off = Event(), Event(), Event()

        def hold_submission(*args):
            entering.set()
            if not release.wait(5):
                raise TimeoutError("Submission test did not release admission")
            return submit(*args)

        def power_off():
            powering_off.set()
            station.cut_power()

        with (
            patch.object(old_queue, "submit", side_effect=hold_submission),
            ThreadPoolExecutor(2) as workers,
        ):
            phone = workers.submit(station.submit, "+12065550101", "HELP")
            try:
                self.assertTrue(entering.wait(2))
                off = workers.submit(power_off)
                self.assertTrue(powering_off.wait(2))
                self.assertFalse(station.power_lock.acquire(blocking=False))
            finally:
                release.set()
            accepted = phone.result(2)
            off.result(2)
        self.assertFalse(accepted.done())
        self.assertEqual(old_queue.pending.qsize(), 1)
        with self.assertRaisesRegex(ValueError, "power is OFF"):
            station.submit("+12065550101", "HELP")
        station.tick()
        self.assertIsNot(station.incoming, old_queue)
        self.assertTrue(station.incoming.pending.empty())

    # Shutdown closes the listener and waits for a handler to leave the current workspace.
    def test_paired_server_joins_active_handler_on_close(self):
        from concurrent.futures import ThreadPoolExecutor, TimeoutError
        from http.server import BaseHTTPRequestHandler
        from threading import Event
        from urllib.request import urlopen
        from targets.simulator.interactive_pair import PairedHTTPServer

        entered, release, closing = Event(), Event(), Event()

        class Handler(BaseHTTPRequestHandler):
            # Keep the regression quiet.
            def log_message(self, *_):
                pass

            # Hold one request across shutdown and then allow it to finish normally.
            def do_GET(self):
                entered.set()
                if release.wait(5):
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b"finished")

        server = PairedHTTPServer(("127.0.0.1", 0), Handler)

        def stop():
            server.shutdown()
            closing.set()
            server.server_close()

        def request():
            with urlopen(f"http://127.0.0.1:{server.server_port}/", timeout=6) as reply:
                return reply.read()

        with ThreadPoolExecutor(3) as workers:
            serving = workers.submit(server.serve_forever, 0.02)
            caller = workers.submit(request)
            stopped = workers.submit(stop) if entered.wait(2) else None
            try:
                self.assertIsNotNone(stopped)
                self.assertTrue(closing.wait(2))
                with self.assertRaises(TimeoutError):
                    stopped.result(0.1)
            finally:
                release.set()
                if stopped is None:
                    stop()
            self.assertEqual(caller.result(2), b"finished")
            stopped.result(2)
            serving.result(2)

    # Actual simulator controls and virtual cellphone exercise the shared problem log.
    def test_problem_phone_from_real_simulated_faults(self):
        lake, sand = self.pair.stations
        phone = "+12065550101"
        update_control(self.c, {"paused": True})
        update_control(
            self.c, {"physical_float": {"prefix": "lake", "name": "high", "value": True}}
        )
        self.step(1)
        self.step(1)
        simulation_action(lake.source, scenario="fault")
        self.step(1)
        self.step(30)
        simulation_action(lake.source, scenario="normal")
        self.step(1)
        lake.submit(phone, "LOGS")
        self.pair.advance()
        self.pair.drain()
        texts = [m["message"] for m in lake.phone_snapshot()["messages"]]
        self.assertTrue(
            any("Problem history." in t and "High Water" in t and "Monitor (" in t for t in texts)
        )
        lake.submit(phone, "LOG M -1")
        self.pair.advance()
        self.pair.drain()
        self.assertTrue(
            any(
                "Monitor software started." in m["message"]
                for m in lake.phone_snapshot()["messages"]
            )
        )
