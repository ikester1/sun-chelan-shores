"""Private paired modem outages, reset scope and physical alternator selection."""

import json
from pathlib import Path
from unittest.mock import patch
from targets.simulator import adapter
from targets.simulator.simulation_clock import update_control, view
from targets.simulator.virtual_system import load_settings, save_settings, defaults
from targets.simulator.physical_system import TankPanel
from targets.simulator.exchange_view import set_conditions, direction_settings
from tests.simulator_fixture import SimulatorPair


class SimulatorResetCellularTests(SimulatorPair):
    # A fresh pair resets both directions and cannot deliver a part queued by the previous run.
    def test_new_pair_discards_both_direction_faults_and_stale_delayed_parts(self):
        configs = [station.c for station in self.pair.stations]
        old_transport = self.pair.stations[0].engine.transport
        self.pair.close()
        for c in configs:
            set_conditions(c, True, True, 45, 25)
            (Path(c["volatile_directory"]) / "cellular-unavailable").touch()
        # Schedule a real old-run part, then retain different faults for the fresh-start check.
        set_conditions(old_transport.config, False, False, 45, 100)
        adapter.set_cellular_available(old_transport.config, True)
        old_transport.send(configs[1]["station_number"], "OLD PART", 0)
        adapter.set_cellular_available(old_transport.config, False)
        set_conditions(configs[0], True, True, 45, 25)
        self.start_pair()
        with patch.object(adapter, "create_clock") as clock:
            clock.return_value.monotonic.return_value = 1e12
            self.assertFalse(adapter.deliver_due())
        for station in self.pair.stations:
            self.assertEqual(
                direction_settings(station.c),
                {"blocked": False, "corrupt": False, "delay_seconds": 0, "percent": 100},
            )
            self.assertFalse(
                (Path(station.c["volatile_directory"]) / "cellular-unavailable").exists()
            )

    # Outgoing failure retries through the common queue; partner delivery to an offline receiver is silent loss.
    def test_carrier_outage_and_restore(self):
        a, b = self.pair.stations
        adapter.set_cellular_available(a.c, False)
        with self.assertRaisesRegex(RuntimeError, "Cellular"):
            adapter.Transport(a.c).send("2065550101", "test", 1000)
        with self.assertRaisesRegex(ValueError, "Cellular"):
            a.submit("2065550101", "STATUS")
        pending = len(a.engine.messages.pending)
        a.engine.queue_message(1000, "test", "+12065550101", 15)
        a.engine.messages.send_one(a.engine.transport.send, a.engine.lock)
        self.assertGreater(len(a.engine.messages.pending), pending)
        previous = a.device_counts["received"]
        self.assertEqual(
            adapter.Transport(b.c).send(a.c["station_number"], "TEST", 1000), "TEST_ONLY"
        )
        self.assertEqual(a.device_counts["received"], previous)
        self.assertFalse(adapter.system_observations(a.c, {})["cellular"]["registered"])
        before = self.pair.clock.wall
        self.step(2)
        self.assertGreater(self.pair.clock.wall, before)
        adapter.set_cellular_available(a.c, True)
        future = a.submit("2065550101", "HELP")
        self.pair.drain()
        self.assertTrue(future.done())
        self.assertIn("STATUS", future.result())

    # Global Defaults clears simulated meters/faults/messages while preserving each site's phone/config files.
    def test_reset_scope(self):
        a, b = self.pair.stations
        a.engine.receive_sms("2065550101", "SUBSCRIBE Pat")
        phones = Path(a.c["subscriptions_file"])
        saved = phones.read_bytes()
        config_before = [json.loads(s.path.read_text()) for s in self.pair.stations]
        for config in config_before:
            config["panel"]["pump_modes"] = {"pump1": "auto", "pump2": "auto"}
        save_settings(a.c, {**defaults(), "homes": 8})
        update_control(
            a.c,
            {
                "rate": 300,
                "paused": False,
                "faults": {
                    "lake": {"floats": {"high": True}, "pump1": "no_flow", "alternator_mode": "B"}
                },
            },
        )
        adapter.set_cellular_available(a.c, False)
        a.set_installed(False)
        self.pair.clock.physical.lake.starts = [9, 8]
        for station in self.pair.stations:
            set_conditions(station.c, True, True, 45, 25)
        old = [s.engine for s in self.pair.stations]
        self.pair.reset()
        state = view(a.c)
        self.assertEqual(state["rate"], 0)
        self.assertEqual(state["resume_rate"], 1)
        self.assertEqual(state["season"], "all")
        self.assertEqual(state["occupancy_mode"], "fixed")
        self.assertEqual(state["occupied_homes"], 4)
        self.assertFalse(state["faults"])
        self.assertEqual(state["run_elapsed_seconds"], 0)
        self.assertEqual(load_settings(b.c), defaults())
        self.assertEqual(load_settings(a.c), defaults())
        self.assertEqual(phones.read_bytes(), saved)
        self.assertEqual(
            [json.loads(s.path.read_text()) for s in self.pair.stations], config_before
        )
        self.assertEqual(self.pair.clock.physical.lake.starts, [0, 0])
        for prior, s in zip(old, self.pair.stations):
            self.assertIsNot(s.engine, prior)
            self.assertTrue(s.installed)
            self.assertTrue(s.station_power)
            self.assertTrue(s.monitor_power)
            self.assertTrue(adapter.cellular_available(s.c))
            self.assertEqual(s.message_id, 0)
            self.assertEqual(
                direction_settings(s.c),
                dict(blocked=False, corrupt=False, delay_seconds=0, percent=100),
            )
            self.assertEqual(s.engine.s["pumps"]["pump1"]["starts"], 0)

    # A/B locks and Alternate use the actual falling-dose edge; HAND does not invent an automatic run phase.
    def test_selector_and_hand_phase(self):
        for prefix in ("lake", "sand"):
            p = TankPanel(defaults(), prefix)
            p.water = 45 * defaults()[prefix + "_gallons_per_inch"]
            p.alternator_mode = "B"
            p.evaluate(1000)
            self.assertEqual(p.selected, 1)
            p.evaluate(1000 + defaults()[prefix + "_on_seconds"] + 1)
            self.assertEqual(p.selected, 1)
            p.alternator_mode = "A"
            p.evaluate(1001)
            self.assertEqual(p.selected, 0)
            p.alternator_mode = "ALTERNATE"
            p.prior_s1 = True
            p.water = 0
            p.evaluate(1002)
            self.assertEqual(p.selected, 1)
            p.modes = ["hand", "auto"]
            p.evaluate(1003)
            self.assertEqual(p.sequence(1003)["phase"], "Idle")
            self.assertFalse(any(p.sequence(1003)["automatic_requests"]))
            self.assertTrue(p.running[0] if prefix == "sand" else not p.running[0])
