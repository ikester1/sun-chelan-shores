"""Independent simulator maintenance actions preserve unrelated physical and phone state."""

import copy
from targets.simulator.virtual_system import load_settings, save_settings
from targets.simulator.simulation_clock import read_control, update_control
from tests.simulator_fixture import SimulatorPair


class SimulationActionTests(SimulatorPair):
    # Seed one realistic subscriber with administrator and routine-message permissions.
    def subscribe(self):
        for station in self.pair.stations:
            station.engine.subscriptions.save(
                {"+12065550101": {"name": "Alice", "periodic_status": True, "administrator": True}}
            )

    # Separate mountain power must leave its engine and volatile runtime untouched.
    def test_separate_sand_power(self):
        sand = self.pair.stations[1]
        old = sand.engine
        sand.lifecycle("station_power", False)
        self.step(3)
        self.assertIs(sand.engine, old)
        self.assertFalse(sand.lifecycle_state()["rebooting"])
        self.assertEqual(sand.position(), "ON")
        sand.lifecycle("station_power", True)
        self.step(3)
        self.assertIs(sand.engine, old)
        self.assertFalse(sand.lifecycle_state()["rebooting"])
        sand.lifecycle("monitor_power", False)
        self.assertIsNone(sand.engine)

    # Water placement does not clear pump meters or effluent throughput statistics.
    def test_water_reset_only(self):
        update_control(self.c, {"occupancy_mode": "fixed", "occupied_homes": 4})
        self.step(1)
        model = self.pair.clock.physical
        model.lake.starts = [11, 12]
        model.lake.runtime = [1234.0, 3456.0]
        model.lake.pumped = 45
        model.discharged = 67
        model.lake.water = 1800
        self.pair.actions({"water": True})
        self.assertEqual(model.lake.starts, [11, 12])
        self.assertEqual(model.lake.runtime, [1234.0, 3456.0])
        self.assertEqual(model.lake.pumped, 45)
        self.assertEqual(model.discharged, 67)
        self.assertLess(model.lake.water, 1800)

    # Unsubscribing affects both lists without changing engines, water or their phone history.
    def test_unsubscribe_only(self):
        self.subscribe()
        old = [s.engine for s in self.pair.stations]
        stamp = self.pair.clock.time()
        messages = [s.phone_snapshot()["messages"] for s in self.pair.stations]
        self.pair.actions({"unsubscribe": True})
        self.assertEqual(self.pair.clock.time(), stamp)
        for i, station in enumerate(self.pair.stations):
            self.assertIs(station.engine, old[i])
            self.assertEqual(station.engine.subscriptions.cached_records(), {})
            self.assertEqual(station.phone_snapshot()["messages"], messages[i])

    # Full reset keeps phones unless selected, renews phone sessions and restores original run defaults.
    def test_full_reset_options_and_validation(self):
        self.subscribe()
        old = self.pair.stations[0].phone_snapshot()["session_id"]
        self.pair.actions({"reset": True})
        self.assertNotEqual(self.pair.stations[0].phone_snapshot()["session_id"], old)
        self.assertTrue(self.pair.stations[0].engine.subscriptions.cached_records())
        self.pair.actions({"reset": True, "unsubscribe": True})
        for station in self.pair.stations:
            self.assertEqual(station.engine.subscriptions.cached_records(), {})
        for options in ({}, {"reset": 1}, {"other": True}):
            with self.assertRaises(ValueError):
                self.pair.actions(options)

    def test_reset_starts_either_lone_monitor_without_a_partner(self):
        from core.pairing import read_pairing
        from pathlib import Path

        self.subscribe()
        for survivor, removed in (self.pair.stations, tuple(reversed(self.pair.stations))):
            with self.subTest(role=survivor.c["station_role"]):
                survivor.start_installed = True
                removed.start_installed = False
                removed.set_installed(False)
                # A powered-off installed unit also needs its saved record updated.
                survivor.lifecycle("monitor_power", False)
                self.pair.reset()
                self.assertIsNone(removed.engine)
                self.assertIsNone(survivor.engine.station_link.number)
                self.assertIsNone(survivor.engine.pairing.restore_error)
                self.assertIn("+12065550101", survivor.engine.subscriptions.cached_records())
                self.assertEqual(
                    read_pairing(
                        Path(str(survivor.engine.subscriptions.path) + ".pairing.json"),
                        require_checksum=True,
                    )["partner"],
                    {"service": "absent"},
                )
                request = survivor.submit("2065550101", "STATUS")
                self.pair.drain()
                self.step(1)
                self.assertTrue(request.done())
                reply = survivor.phone_snapshot()["messages"][0]["message"]
                self.assertTrue(reply.partition("\n")[0].endswith(survivor.c["system_name"]))
                self.assertNotIn("contact", reply.lower())
                self.assertNotIn("partner", reply.lower())

    def test_reset_preserves_pairing_when_both_monitors_are_installed(self):
        first, second = self.pair.stations
        second.lifecycle("monitor_power", False)
        self.pair.reset()
        self.assertTrue(first.engine.station_link.active)
        self.assertTrue(second.engine.station_link.active)
        self.assertEqual(first.engine.station_link.number, second.c["station_number"])

    def test_reset_clears_panel_overrides_and_aligns_monitor_inputs(self):
        from targets.simulator.simulate import simulation_action

        panels = ("lake", "sand")
        faults = {
            panel: {
                "pump1_mode": "hand",
                "pump2_mode": "off",
                "alternator_mode": "B",
                "floats": {"ro": False, "stop": True, "lead": True, "lag": True, "high": True},
                "power": False,
            }
            for panel in panels
        }
        for station in self.pair.stations:
            station.engine.control.pump_mode(2, "off")
            simulation_action(station.source, scenario="high", breaker="OFF")
        faults["lake"]["floats"].pop("lag")
        update_control(self.c, {"faults": faults, "inflow_paused": True})
        update_control(self.c, {"float_hold": {"prefix": "lake", "name": "lag", "current": True}})
        update_control(
            self.c, {"physical_float": {"prefix": "sand", "name": "high", "value": True}}
        )
        self.assertIn("lag", read_control(self.c)["faults"]["lake"]["floats"])
        self.assertIn("high_water", self.pair.clock.physical.signal_overrides["sand"])
        self.pair.reset()

        self.pair.advance()  # Ordinary paused polling confirms the reset plant.
        state = read_control(self.c)
        self.assertEqual(state["faults"], {})
        self.assertFalse(state.get("manual_physics", False))
        self.assertFalse(state.get("inflow_paused", False))
        model = self.pair.clock.physical
        self.assertEqual(model.held_levels, {})
        self.assertEqual(model.signal_overrides, {"lake": {}, "sand": {}})
        for prefix, station in zip(panels, self.pair.stations):
            with self.subTest(panel=prefix):
                panel = getattr(model, prefix)
                self.assertTrue(panel.powered)
                self.assertEqual(panel.modes, [None, None])
                self.assertEqual(panel.alternator_mode, "ALTERNATE")
                self.assertEqual(panel.float_faults, {})
                self.assertEqual(
                    station.engine.c["panel"]["pump_modes"], {"pump1": "auto", "pump2": "auto"}
                )
                record = simulation_action(station.source)
                self.assertEqual(record["monitor_breaker"], "ON")
                self.assertEqual(record["inputs"], model.signals(prefix))
                self.assertEqual(station.engine.snapshot()["inputs"], model.signals(prefix))

    def test_restarting_one_monitor_preserves_panel_conditions(self):
        station = self.pair.stations[0]
        station.engine.control.pump_mode(2, "off")
        faults = {"lake": {"pump2_mode": "off", "alternator_mode": "A", "floats": {"lead": True}}}
        update_control(self.c, {"faults": faults})
        model, other = self.pair.clock.physical, self.pair.stations[1].engine
        station.web_admin("lifecycle", {"operation": "restart"}, station.engine.control.csrf)
        self.assertEqual(read_control(self.c)["faults"], faults)
        self.assertIs(self.pair.clock.physical, model)
        self.assertIs(self.pair.stations[1].engine, other)
        self.assertEqual(station.engine.c["panel"]["pump_modes"]["pump2"], "off")

    # Phone categories combine incoming requests and outgoing replies, excluding peer framing.
    def test_bidirectional_phone_category(self):
        station = self.pair.stations[0]
        before = station.device_counts.get("phones", 0)
        future = station.submit("2065550199", "HELP")
        self.pair.drain()
        self.assertTrue(future.done())
        self.assertEqual(station.device_counts["phones"], before + 2)
        station.outside_traffic({"sent": 2, "received": 3})
        self.assertEqual(station.device_counts["phones"], before + 7)

    # Leakage edits mutate only leak geometry/rate and retain every physical meter and water state.
    def test_leak_edits_preserve_model_and_statistics(self):
        model = self.pair.clock.physical
        model.lake.starts = [3, 4]
        model.lake.runtime = [100, 200]
        model.lake.pumped = 456
        model.pipe.leaked = 23
        model.pipe.delivered = 123
        model.generated = 890
        before = copy.deepcopy(
            (
                model.lake.starts,
                model.lake.runtime,
                model.lake.water,
                model.pipe.water,
                model.pipe.leaked,
                model.pipe.delivered,
                model.generated,
                model.lake.pumped,
                model.lake.float_ons,
            )
        )
        station = self.pair.stations[0]
        for key, value in (("lake_leak_position", 20), ("lake_leak_inches_day", 240)):
            settings = load_settings(station.c)
            settings[key] = value
            save_settings(station.c, settings)
            station.generator.activity_sample(
                station.acquire(), self.pair.clock.wall, read_control(station.c)
            )
            self.assertIs(self.pair.clock.physical, model)
            self.assertEqual(
                (
                    model.lake.starts,
                    model.lake.runtime,
                    model.lake.water,
                    model.pipe.water,
                    model.pipe.leaked,
                    model.pipe.delivered,
                    model.generated,
                    model.lake.pumped,
                    model.lake.float_ons,
                ),
                before,
            )
        self.assertAlmostEqual(model.pipe.minimum, model.pipe.capacity * 0.2)
