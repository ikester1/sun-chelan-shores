"""Virtual hydraulics, occupancy and independent panel behavior; private short runs only."""

from datetime import datetime, timedelta
import json
from pathlib import Path
import tempfile
import unittest
from zoneinfo import ZoneInfo
from targets.simulator.virtual_system import (
    TANK_SETTINGS,
    defaults,
    validate,
    Households,
    flow_gpm,
    save_settings,
    load_settings,
)
from targets.simulator.physical_system import PhysicalSystem
from tests.simulator_fixture import PrivateClock


class PhysicalFixture(unittest.TestCase):
    # Use fixed private parameters and a local summer Friday, never installation data.
    def setUp(self):
        self.c = defaults()
        self.zone = ZoneInfo("America/Los_Angeles")
        self.start = datetime(2026, 7, 10, 0, tzinfo=self.zone).timestamp()
        self.state = {
            "occupancy_mode": "fixed",
            "occupied_homes": 4,
            "seed": 42,
            "activity": True,
            "system": self.c,
        }


class PhysicalSystemTests(PhysicalFixture):
    # More elevation or smaller pipe reduces flow; two parallel pumps share line resistance.
    def test_hydraulic_operating_points(self):
        lake = flow_gpm(self.c, "lake", 1)
        sand = flow_gpm(self.c, "sand", 1)
        self.assertTrue(26 < lake < 28, lake)
        self.assertTrue(29.9 < sand <= 30, sand)
        narrow = {**self.c, "lake_pipe_id_inches": 1}
        self.assertLess(flow_gpm(narrow, "lake", 1), lake)
        self.assertLess(flow_gpm({**self.c, "lake_rise_feet": 400}, "lake", 1), lake)
        two = flow_gpm(self.c, "lake", 2)
        self.assertGreater(two, lake)
        self.assertLess(two, 2 * lake)
        self.assertEqual(flow_gpm({**self.c, "lake_rise_feet": 1000}, "lake", 2), 0)

    # Fixed occupied homes determine total water; zero homes never create incoming sewage.
    def test_household_quantity_guests_and_daily_pattern(self):
        c = {**self.c, "guest_probability": 0}
        house = Households(c, self.zone, 42)
        day = datetime.fromtimestamp(self.start, self.zone).date()
        pulses = house.pulses(day, self.state)
        total = sum((b - a) * q for a, b, q in pulses)
        self.assertTrue(0.85 * 960 <= total <= 1.15 * 960, total)
        guests = Households({**c, "guest_probability": 100}, self.zone, 42)
        self.assertAlmostEqual(
            sum((b - a) * q for a, b, q in guests.pulses(day, self.state)), 2 * total
        )
        self.assertEqual(house.pulses(day, {**self.state, "occupied_homes": 0}), [])
        morning = sum(
            (b - a) * q for a, b, q in pulses if 6 <= datetime.fromtimestamp(a, self.zone).hour <= 9
        )
        night = sum(
            (b - a) * q for a, b, q in pulses if datetime.fromtimestamp(a, self.zone).hour < 4
        )
        self.assertGreater(morning, 5 * night)
        self.assertEqual(pulses, Households(c, self.zone, 42).pulses(day, self.state))

    # Visits persist through a weekend; seasonal probabilities favor warm weekends.
    def test_visits_and_seasonal_bias(self):
        house = Households(self.c, self.zone, 42)
        totals = []
        for month, weekday in ((7, 5), (7, 2), (1, 5), (1, 2)):
            day = datetime(2026, month, 1, tzinfo=self.zone)
            day += timedelta(days=(weekday - day.weekday()) % 7)
            totals.append(
                sum(
                    house.occupied(
                        (day + timedelta(weeks=w)).replace(hour=12).timestamp(),
                        {"occupancy_mode": "seasonal"},
                    )
                    for w in range(4)
                )
            )
        self.assertGreater(totals[0], totals[1])
        self.assertGreater(totals[0], totals[2])
        self.assertGreaterEqual(totals[2], totals[3])
        c = {**self.c, "warm_weekend": 100, "warm_weekday": 0}
        visits = Households(c, self.zone, 42)
        friday = datetime(2026, 7, 10, 18, tzinfo=self.zone)
        self.assertEqual(visits.occupied(friday.timestamp(), {"occupancy_mode": "seasonal"}), 4)
        self.assertEqual(
            visits.occupied(
                (friday + timedelta(days=1)).timestamp(), {"occupancy_mode": "seasonal"}
            ),
            4,
        )
        self.assertEqual(
            visits.occupied(
                (friday + timedelta(days=2, hours=1)).timestamp(), {"occupancy_mode": "seasonal"}
            ),
            0,
        )

    # Every gallon remains in a tank, filter, discharge or explicit overflow accumulator.
    def test_water_conservation_and_actual_coupling(self):
        model = PhysicalSystem(self.c, self.zone, 42, self.start)
        model.update(self.start + 86400, self.state)
        total = (
            model.lake.water
            + model.sand.water
            + sum(model.filter_cells)
            + model.pipe.water
            + model.pipe.leaked
            + model.discharged
            + model.lake.overflow
            + model.sand.overflow
            + model.filter_overflow["gallons"]
        )
        self.assertAlmostEqual(total, model.initial + model.generated, places=6)
        self.assertGreater(model.generated, 0)
        self.assertGreater(model.lake.pumped, 0)
        self.assertGreater(model.discharged, 0)
        self.assertGreater(sum(model.lake.starts), 1)
        self.assertGreater(sum(model.sand.starts), 0)
        self.assertLess(sum(model.sand.starts), sum(model.lake.starts))

    # Lack of upstream pumping provides no invented downstream supply.
    def test_stalled_upstream_and_empty_houses(self):
        c = {**self.c, "lake_rise_feet": 1000}
        for cb4_open in (False, True):
            with self.subTest(cb4_open=cb4_open):
                model = PhysicalSystem(c, self.zone, 42, self.start)
                state = {**self.state, "faults": {"lake": {"cb4_open": cb4_open}}}
                model.update(self.start + 86400, {**state, "occupied_homes": 0})
                self.assertEqual(model.generated, 0)
                self.assertEqual(model.lake.pumped, 0)
                self.assertEqual(model.discharged, 0)
                model.update(self.start + 2 * 86400, state)
                self.assertGreater(model.generated, 0)
                self.assertEqual(model.lake.pumped, 0)
                self.assertEqual(model.discharged, 0)
                snapshot = model.snapshot(state)
                self.assertTrue(snapshot["lake_backup"])
                self.assertEqual(model.lake.overflow > 0, cb4_open)
                self.assertEqual(snapshot["fresh_water_interlock"]["water_dry"], not cb4_open)

    # Physical timers and float hysteresis work without importing monitor expectations.
    def test_timer_latch_alternation_and_hysteresis(self):
        model = PhysicalSystem(self.c, self.zone, 42, self.start)
        panel = model.lake
        storage = self.c["lake_gallons_per_inch"]
        panel.water = self.c["lake_lead_inches"] * storage
        panel.evaluate(self.start)
        self.assertTrue(panel.running[0])
        self.assertTrue(panel.latched)
        lead_release = self.c["lake_lead_inches"] - self.c["lake_float_differential_inches"]
        panel.water = (lead_release + 0.25) * storage
        panel.evaluate(self.start + 1)
        self.assertTrue(panel.floats["lead"])
        panel.water = lead_release * storage
        panel.evaluate(self.start + 2)
        self.assertFalse(panel.floats["lead"])
        self.assertTrue(panel.latched)
        panel.evaluate(self.start + 270)
        self.assertEqual(panel.running, [False, False])
        panel.evaluate(self.start + 3600)
        self.assertEqual(panel.running, [False, True])
        panel.water = (
            self.c["lake_stop_inches"] - self.c["lake_float_differential_inches"]
        ) * storage
        panel.evaluate(self.start + 3601)
        self.assertFalse(panel.latched)
        self.assertFalse(any(panel.running))

    # The normal Stop cutoff leaves pumping permission available down to Redundant Off.
    def test_stop_ends_normal_pumping_before_redundant_off_removes_permission(self):
        model = PhysicalSystem(self.c, self.zone, 42, self.start)
        for panel in (model.lake, model.sand):
            with self.subTest(station=panel.prefix):
                storage = self.c[f"{panel.prefix}_gallons_per_inch"]
                panel.water = panel.rising_heights["lead"] * storage
                panel.evaluate(self.start)
                self.assertTrue(panel.latched)
                self.assertTrue(panel.s1_request)

                stop = panel.falling_heights["stop"]
                panel.water = (stop + 0.25) * storage
                panel.evaluate(self.start + 1)
                self.assertTrue(panel.s1_request)
                panel.water = stop * storage
                panel.evaluate(self.start + 2)
                self.assertFalse(panel.latched)
                self.assertFalse(any(panel.commands))
                self.assertTrue(panel.inputs()["auto_supply"])
                if panel.prefix == "lake":
                    self.assertFalse(panel.inputs()["panel_alarm"])

                redundant_off = panel.falling_heights["ro"]
                panel.water = (redundant_off + 0.25) * storage
                panel.evaluate(self.start + 3)
                self.assertTrue(panel.inputs()["auto_supply"])
                panel.water = redundant_off * storage
                panel.evaluate(self.start + 4)
                self.assertFalse(panel.inputs()["auto_supply"])
                if panel.prefix == "lake":
                    self.assertTrue(panel.inputs()["panel_alarm"])
                else:
                    self.assertFalse(panel.inputs()["redundant_off_float"])

    def test_station_float_drawdown_is_reflected_in_monitor_inputs(self):
        model = PhysicalSystem(self.c, self.zone, 42, self.start)
        for panel in (model.lake, model.sand):
            prefix = panel.prefix
            drawdown = self.c[f"{prefix}_float_differential_inches"]
            storage = self.c[f"{prefix}_gallons_per_inch"]
            lag_signal = "lag_output" if prefix == "sand" else "s2_request"
            for offset, (name, signal) in enumerate((("high", "high_water"), ("lag", lag_signal))):
                with self.subTest(station=prefix, float_name=name):
                    start = self.start + offset * 10
                    panel.water = 0
                    panel.evaluate(start)
                    rise = self.c[f"{prefix}_{name}_inches"]
                    for seconds, level, active in (
                        (0, rise - 0.25, False),
                        (1, rise, True),
                        (2, rise - drawdown / 2, True),
                        (3, rise - drawdown, False),
                        (4, rise - 0.25, False),
                    ):
                        panel.water = level * storage
                        panel.evaluate(start + seconds)
                        self.assertEqual(panel.inputs()[signal], active)
            self.assertEqual(
                model.snapshot(self.state)["float_falling_heights"][prefix]["high"],
                self.c[f"{prefix}_high_inches"] - drawdown,
            )

    # Sand Filter normally open contacts close when raised and open on drawdown.
    def test_sand_filter_float_contact_polarity(self):
        panel = PhysicalSystem(self.c, self.zone, 42, self.start).sand
        for t, level, closed in ((0, 0, False), (1, 55, True), (2, 0, False)):
            panel.water = level * self.c["sand_gallons_per_inch"]
            panel.evaluate(self.start + t)
            self.assertEqual(set(panel.contacts.values()), {closed})
            inputs = panel.inputs()
            for name in ("high_water", "redundant_off_float", "stop_supply"):
                self.assertEqual(inputs[name], closed)

    # Sandfilter lag runs only in its delayed OFF-phase opportunity, with no normal overlap.
    def test_sand_lag_timing(self):
        model = PhysicalSystem(self.c, self.zone, 42, self.start)
        p = model.sand
        p.water = 51 * 35
        p.evaluate(self.start)
        self.assertTrue(p.running[0])
        for t, expected in (
            (540, False),
            (2159, False),
            (2160, True),
            (2399, True),
            (2400, False),
            (3600, True),
        ):
            p.evaluate(self.start + t)
            self.assertEqual(any(p.running), expected, (t, p.running))
            self.assertLessEqual(sum(p.running), 1)
        self.assertTrue(p.inputs()["lag_output"])
        self.assertTrue(p.inputs()["lead_request"])

    # Idle loss is continuous, bounded at halfway, and refilled before downstream delivery.
    def test_pipe_loss_refill_and_zero_leak(self):
        from targets.simulator.physical_system import TransportPipe

        pipe = TransportPipe(self.c)
        self.assertEqual(pipe.transfer(0, 3 * 86400), 0)
        loss = pipe.capacity - pipe.water
        self.assertAlmostEqual(loss, pipe.capacity * 30 / 294, places=6)
        self.assertTrue(95 < loss < 105)
        self.assertEqual(pipe.transfer(loss / 2, 0), 0)
        self.assertAlmostEqual(pipe.transfer(loss / 2 + 10, 0), 10, places=6)
        pipe.transfer(0, 1000 * 86400)
        self.assertEqual(pipe.water, pipe.minimum)
        self.assertEqual(pipe.transfer(0, 86400), 0)
        dry = TransportPipe({**self.c, "lake_leak_inches_day": 0})
        self.assertEqual(dry.transfer(25, 86400), 25)
        self.assertEqual(dry.water, dry.capacity)

    # A contactor can stay energized across loss and restoration of current, even in manual mode.
    def test_panel_lamps_and_meters_remain_independent_of_current(self):
        from targets.simulator.simulation_clock import panel_lamps

        for station in ("lake", "sand"):
            for index in (0, 1):
                with self.subTest(station=station, pump=index + 1):
                    model = PhysicalSystem(self.c, self.zone, 42, self.start)
                    panel = getattr(model, station)
                    panel.float_faults = {"ro": True, "high": False, "lag": False, "lead": False}
                    panel.modes[index] = "hand"
                    panel.modes[1 - index] = "off"
                    panel.faults[index] = "no_start"
                    panel.evaluate(self.start)
                    panel.evaluate(self.start + 10)
                    signal = "pump%d_running" % (index + 1)
                    self.assertTrue(panel_lamps(model, self.start + 10)[station]["pumps"][index])
                    self.assertEqual(panel.runtime[index], 10)
                    self.assertFalse(panel.inputs()[signal])
                    panel.faults[index] = "no_flow"
                    panel.evaluate(self.start + 11)
                    self.assertTrue(panel.inputs()[signal])
                    self.assertEqual(panel.starts[index], 1)
                    self.assertFalse(panel.inputs()["pump%d_running" % (2 - index)])

    # A running indication does not imply flow; failed alternation is a separate physical fault.
    def test_physical_faults_do_not_fake_monitor_inputs(self):
        model = PhysicalSystem(self.c, self.zone, 42, self.start)
        model.lake.water = 46 * 35
        state = {**self.state, "faults": {"lake": {"pump1": "no_flow", "alternator_mode": "A"}}}
        model.update(self.start + 30, state)
        self.assertTrue(model.lake.running[0])
        self.assertEqual(model.lake.pumped, 0)
        model.update(self.start + 400, state)
        self.assertEqual(model.lake.selected, 0)
        state["faults"]["lake"]["pump1"] = "no_start"
        model.update(self.start + 3601, state)
        self.assertFalse(any(model.lake.running))
        self.assertTrue(model.lake.commands[0])
        self.assertFalse(model.lake.inputs()["pump1_running"])
        self.assertEqual(model.lake.pumped, 0)

    # Pinned occupancy uses the selected season while calendar dates continue normally.
    def test_pinned_seasons_and_legacy_settings_migration(self):
        c = {
            **self.c,
            "warm_weekend": 100,
            "warm_weekday": 100,
            "cold_weekend": 0,
            "cold_weekday": 0,
        }
        house = Households(c, self.zone, 42)
        self.assertEqual(
            house.occupied(
                self.start + 18 * 3600, {"occupancy_mode": "seasonal", "season": "warm"}
            ),
            4,
        )
        self.assertEqual(
            house.occupied(
                self.start + 18 * 3600, {"occupancy_mode": "seasonal", "season": "cold"}
            ),
            0,
        )
        with tempfile.TemporaryDirectory() as folder:
            config = {"subscriptions_file": folder + "/phones"}
            legacy = {
                k: v
                for k, v in self.c.items()
                if k
                not in (
                    "lake_leak_inches_day",
                    "lake_float_differential_inches",
                    "sand_float_differential_inches",
                )
            }
            legacy["float_differential_inches"] = 0.5
            Path(folder + "/virtual-system.json").write_text(json.dumps(legacy))
            loaded = load_settings(config)
            self.assertEqual(loaded["lake_leak_inches_day"], 120)
            for prefix in ("lake", "sand"):
                key = f"{prefix}_float_differential_inches"
                self.assertEqual(loaded[key], self.c[key])

    # Pipe diameters allow fractions down to the displayed minimum, unlike counts of homes.
    def test_fractional_pipe_dimensions(self):
        for key, diameter in (("lake_pipe_id_inches", 3.068), ("sand_pipe_id_inches", 2.067)):
            with self.subTest(key=key):
                self.assertEqual(self.c[key], diameter)
                self.assertEqual(validate({**self.c, key: 0.25})[key], 0.25)
                with self.assertRaises(ValueError):
                    validate({**self.c, key: 0.24})

    # Atomic validation leaves saved parameters intact after bad dimensions or curve data.
    def test_configuration_validation_and_storage(self):
        with tempfile.TemporaryDirectory() as folder:
            config = {"subscriptions_file": folder + "/phones"}
            save_settings(config, self.c)
            before = Path(folder + "/virtual-system.json").read_bytes()
            for patch in (
                {"homes": 4.5},
                {"lake_high_inches": 30},
                {"lake_curve": [[0, 100], [5, 120]]},
                {"family_people": float("nan")},
                {"sand_pipe_feet": False},
            ):
                with self.assertRaises(ValueError):
                    save_settings(config, {**self.c, **patch})
                self.assertEqual(Path(folder + "/virtual-system.json").read_bytes(), before)
            self.assertEqual(load_settings(config), self.c)
            self.assertEqual(validate(self.c), self.c)
            self.assertEqual(
                json.loads(before),
                {key: value for key, value in self.c.items() if key not in TANK_SETTINGS},
            )
            path = Path(folder) / "virtual-system.json"
            override = self.c["sand_depth_inches"] + 1
            path.write_text(json.dumps({**self.c, "sand_depth_inches": override, "homes": 5}))
            loaded = load_settings(config)
            self.assertEqual(loaded["homes"], 5)
            self.assertEqual(loaded["sand_depth_inches"], self.c["sand_depth_inches"])
            with self.assertRaisesRegex(ValueError, "shared tank reference"):
                save_settings(config, {**loaded, "sand_depth_inches": override})

    # One large integration call and per-second calls preserve exactly the same physical outcomes.
    def test_batched_and_second_steps_agree(self):
        a = PhysicalSystem(self.c, self.zone, 42, self.start, pump_seed=42)
        b = PhysicalSystem(self.c, self.zone, 42, self.start, pump_seed=42)
        a.lake.water = b.lake.water = 46 * 35
        a.update(self.start + 1200, self.state)
        for i in range(1200):
            b.update(self.start + i + 1, self.state)
        self.assertAlmostEqual(a.lake.water, b.lake.water, places=6)
        self.assertAlmostEqual(a.sand.water, b.sand.water, places=6)
        self.assertEqual(a.lake.starts, b.lake.starts)
        self.assertAlmostEqual(a.pipe.water, b.pipe.water, places=6)
        self.assertAlmostEqual(a.pipe.leaked, b.pipe.leaked, places=6)


class OccupancyControlTests(PrivateClock):
    # Restrict occupied-home choices to the configured built-home count and retain zero occupancy.
    def test_occupancy_controls(self):
        from targets.simulator.simulation_clock import update_control

        state = update_control(self.config, {"occupancy_mode": "fixed", "occupied_homes": 4})
        self.assertTrue(state["activity"])
        self.assertEqual(state["system"]["homes"], 4)
        state = update_control(self.config, {"occupied_homes": 0})
        self.assertTrue(state["activity"])
        state = update_control(self.config, {"activity": False})
        self.assertEqual(state["occupancy_mode"], "inputs")
        for data in (
            {"occupied_homes": 5},
            {"occupied_homes": 1.5},
            {"occupancy_mode": "bad"},
            {"cycles": 12},
        ):
            with self.assertRaises(ValueError):
                update_control(self.config, data)


class WaterPlacementTests(unittest.TestCase):
    # Exercise water initialization, empty refill and manual positioning without monitor state.
    def test_idle_empty_and_float_placement(self):
        from targets.simulator.physical_system import PhysicalSystem

        c = defaults()
        model = PhysicalSystem(c, ZoneInfo("America/Los_Angeles"), 42, 1000)
        self.assertEqual(model.pipe.water, model.pipe.capacity / 2)
        self.assertEqual(model.filter_cells, [0] * 4)
        model.reset_water("empty")
        self.assertEqual(model.pipe.water, 0)
        self.assertEqual(model.pipe.transfer(20, 0), 0)
        self.assertEqual(model.pipe.water, 20)
        model.set_level("lake", {"high_water": True})
        self.assertTrue(model.lake.floats["high"])
        self.assertTrue(model.lake.floats["lead"])
        model.set_level("lake", {"stop_float": False})
        self.assertFalse(model.lake.floats["stop"])

    # A manual hold survives a natural transition, and reset affects one station only.
    def test_float_holds_follow_level_only_after_release(self):
        model = PhysicalSystem(defaults(), ZoneInfo("America/Los_Angeles"), 42, 1000)
        state = {"faults": {}, "occupancy_mode": "inputs", "occupied_homes": 0}
        model.set_level("lake", {"high_water": True})
        model.toggle_float_hold("lake", "high", state, 1000)
        model.update(1000, state)
        self.assertFalse(model.lake.contacts["high"])
        model.set_level("lake", {"high_water": False})
        model.set_level("lake", {"high_water": True})
        self.assertFalse(model.lake.contacts["high"])
        model.toggle_float_hold("lake", "high", state, 1000)
        model.update(1000, state)
        self.assertTrue(model.lake.contacts["high"])
        model.toggle_float_hold("lake", "high", state, 1000, current=True)
        model.update(1000, state)
        model.set_level("lake", {"high_water": False})
        self.assertTrue(model.lake.contacts["high"])
        model.toggle_float_hold("lake", "high", state, 1000)
        model.update(1000, state)
        self.assertFalse(model.lake.contacts["high"])
        model.set_level("lake", {"high_water": True})
        model.toggle_float_hold("lake", "lag", state, 1000)
        model.toggle_float_hold("sand", "high", state, 1000)
        model.toggle_float_hold("lake", None, state, 1000)
        model.update(1000, state)
        self.assertTrue(model.lake.contacts["lag"])
        self.assertEqual(state["faults"]["lake"]["floats"], {})
        self.assertTrue(model.sand.contacts["high"])

    # HAND follows the two actual common-feed arrangements; OFF prevents a request.
    def test_hand_switch_protections_and_off(self):
        from targets.simulator.physical_system import TankPanel

        c = defaults()
        lake = TankPanel(c, "lake")
        sand = TankPanel(c, "sand")
        for panel in (lake, sand):
            panel.water = 0
            panel.faults = ["hand", "off"]
            panel.evaluate(0)
            self.assertFalse(panel.running[1])
        self.assertFalse(lake.running[0])
        self.assertTrue(sand.running[0])

    # At both endpoints and halfway, finite drainage stops exactly at the selected leak.
    def test_leak_position_bounds(self):
        from targets.simulator.physical_system import TransportPipe

        for position in (0, 25, 50, 100):
            pipe = TransportPipe({**defaults(), "lake_leak_position": position})
            pipe.transfer(0, 100000000)
            self.assertAlmostEqual(pipe.water, pipe.capacity * position / 100)
            self.assertAlmostEqual(pipe.leaked, pipe.capacity * (1 - position / 100))
        with self.assertRaises(ValueError):
            validate({**defaults(), "lake_leak_position": 101})

    # A restriction scales the flow axis, not head; parallel pumps retain common-line coupling.
    def test_fractional_blockage_hydraulics(self):
        from targets.simulator.virtual_system import flow_with_factors

        c = defaults()
        for prefix in ("lake", "sand"):
            with self.subTest(prefix=prefix):
                full = flow_with_factors(c, prefix, [1])
                prior = full
                for percent in (10, 30, 50, 70, 90, 100):
                    residual = 1 - percent / 100
                    flow = flow_with_factors(c, prefix, [1], [residual])
                    self.assertLess(flow, prior)
                    prior = flow
                    self.assertGreaterEqual(flow, full * residual - 1e-7)
                    self.assertLessEqual(flow, c[prefix + "_curve"][-1][0] * residual + 1e-7)
                    mixed = flow_with_factors(c, prefix, [1.05, 0.95], [1, residual])
                    self.assertGreaterEqual(mixed, flow_with_factors(c, prefix, [1.05]) - 1e-7)
                    self.assertLess(mixed, flow_with_factors(c, prefix, [1.05, 0.95]))
                    self.assertAlmostEqual(
                        mixed, flow_with_factors(c, prefix, [0.95, 1.05], [residual, 1])
                    )
                self.assertEqual(prior, 0)
                self.assertEqual(flow_with_factors(c, prefix, [1, 1], [0, 0]), 0)
                self.assertEqual(flow_with_factors(c, prefix, [1, 1], [1, 0]), full)

    # Unlike pumps share discharge pressure; controlled randomness remains repeatable and smooth.
    def test_independent_pumps_and_smooth_variability(self):
        from targets.simulator.virtual_system import flow_with_factors

        c = defaults()
        self.assertAlmostEqual(
            flow_with_factors(c, "lake", [1, 1]), flow_gpm(c, "lake", 2), places=5
        )
        self.assertGreater(
            flow_with_factors(c, "lake", [1.05]), flow_with_factors(c, "lake", [0.95])
        )
        from zoneinfo import ZoneInfo

        a = PhysicalSystem(c, ZoneInfo("UTC"), 42, 0, pump_seed=1)
        b = PhysicalSystem(c, ZoneInfo("UTC"), 42, 0, pump_seed=1)
        self.assertEqual(a.pump_offsets, b.pump_offsets)
        self.assertNotEqual(a.pump_offsets["lake"][0], a.pump_offsets["lake"][1])
        a.lake.running = [True, False]
        b.lake.running = [True, False]
        self.assertEqual(a.varied_flow("lake", a.lake, 59), b.varied_flow("lake", b.lake, 59))
        self.assertLess(
            abs(a.varied_flow("lake", a.lake, 60.001) - a.varied_flow("lake", a.lake, 59.999)),
            0.00001,
        )
        fresh = PhysicalSystem(c, ZoneInfo("UTC"), 42, 0)
        other = PhysicalSystem(c, ZoneInfo("UTC"), 42, 0)
        self.assertNotEqual(fresh.pump_offsets, other.pump_offsets)


class SandFilterBehaviorTests(PhysicalFixture):
    # Held water cannot drain early; subsequent exponential drainage removes 90% in its named time.
    def test_filter_transit_and_drainage(self):
        model = PhysicalSystem(self.c, self.zone, 42, self.start)
        state = {
            **self.state,
            "occupied_homes": 0,
            "faults": {
                "lake": {"pump1_mode": "off", "pump2_mode": "off"},
                "sand": {"pump1_mode": "off", "pump2_mode": "off"},
            },
        }
        model.filter_cells = [100.0, 0.0, 0.0, 0.0]
        model.filter_held = [100.0, 0.0, 0.0, 0.0]
        model.filter_pending.append((self.start + 1800, [100.0, 0.0, 0.0, 0.0]))
        tank = model.sand.water
        model.update(self.start + 1799, state)
        self.assertEqual(model.sand.water, tank)
        self.assertEqual(model.filter_cells[0], 100)
        model.update(self.start + 1800 + 140 * 60, state)
        self.assertAlmostEqual(model.filter_cells[0], 10, places=5)
        self.assertAlmostEqual(model.sand.water, tank + 90, places=5)
        self.assertEqual(len(model.filter_pending), 0)

    # A stuck valve holds its selected outlet across pump starts and resumes normal indexing when freed.
    def test_sequencing_valve_stuck_and_release(self):
        model = PhysicalSystem(self.c, self.zone, 42, self.start)
        p = model.lake
        p.water = 44 * 35
        p.evaluate(self.start)
        self.assertEqual(p.zone, 1)
        p.valve_stuck = True
        p.evaluate(self.start + 270)
        p.evaluate(self.start + 3600)
        self.assertEqual(p.zone, 1)
        p.valve_stuck = False
        p.evaluate(self.start + 3870)
        p.evaluate(self.start + 7200)
        self.assertEqual(p.zone, 2)

    # Small cells spill explicitly without losing accounted water or growing the delay queue without bound.
    def test_filter_overflow_conservation_and_queue_bound(self):
        c = {**self.c, "filter_cell_capacity": 1, "lake_leak_inches_day": 0}
        model = PhysicalSystem(c, self.zone, 42, self.start)
        state = {**self.state, "faults": {"lake": {"valve_stuck": True}}}
        model.update(self.start + 86400, state)
        meter = model.filter_overflow
        self.assertGreater(meter["count"], 0)
        self.assertGreater(meter["seconds"], 0)
        self.assertGreater(meter["gallons"], 0)
        self.assertTrue(all(0 <= v <= 1 for v in model.filter_cells))
        self.assertLessEqual(len(model.filter_pending), c["filter_transit_minutes"] + 2)
        accounted = (
            model.lake.water
            + model.sand.water
            + sum(model.filter_cells)
            + model.pipe.water
            + model.pipe.leaked
            + model.discharged
            + model.lake.overflow
            + model.sand.overflow
            + meter["gallons"]
        )
        self.assertAlmostEqual(accounted, model.initial + model.generated, places=6)
        self.assertGreater(model.snapshot(state)["filter_overflow"]["count"], 0)

    # Existing saved drainage constants retain their physical time scale when converted to 90% units.
    def test_filter_legacy_drainage_migration(self):
        with tempfile.TemporaryDirectory() as folder:
            config = {"subscriptions_file": folder + "/phones"}
            for old in (60, 1440):
                settings = {
                    k: v
                    for k, v in self.c.items()
                    if k not in ("filter_transit_minutes", "filter_cell_capacity")
                }
                settings["filter_delay_minutes"] = old
                Path(folder + "/virtual-system.json").write_text(json.dumps(settings))
                migrated = load_settings(config)
                import math

                self.assertAlmostEqual(migrated["filter_delay_minutes"], old * math.log(10))
                self.assertEqual(migrated["filter_transit_minutes"], 30)
