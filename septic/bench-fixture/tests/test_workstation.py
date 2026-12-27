"""Production decoding, offline monitor observations and separate engineering checks."""

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

from tests.bench_monitor import Receiver, decode_word
from tools.fixture_inputs import CONTROLLER, profile, reviewed
from fixture.core.lakeside import GALLON
from fixture.targets.workstation.adapter import Run, START

from core.lakeside_r1 import R1Plug
from targets.simulator.physical_system import TankPanel
from tools.electrical import lakeside, lakeside_report
from tools.electrical.connectivity import read


def circuit_word(snapshot):
    """Pack only the reviewed solver pickoffs, without using the fixture's bit layout."""
    return sum(1 << int(tap[2:]) for tap in lakeside_report.PICKOFFS if snapshot.inputs[tap])


class DrawingChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """Use the same electrical source as a workstation session."""
        cls.source = profile()

    def test_unreviewed_source(self):
        """A stale drawing must stop the run even if selected events would still agree."""
        with TemporaryDirectory() as directory:
            path = Path(directory) / CONTROLLER.name
            path.write_bytes(CONTROLLER.read_bytes() + b" ")
            with self.assertRaisesRegex(ValueError, "Review"):
                reviewed(path, "Lakeside 1H")

    def test_independent_electrical_and_desktop_models(self):
        """Compare at reviewed event edges for both leads without using either model as a driver."""
        drawing = read(CONTROLLER)
        for name, events in lakeside_report.sequences(270, 3600).items():
            for first in (0, 1):
                solver = lakeside.LakePanel(drawing, 270, 3600, first)
                panel = self.source.station(first).panel
                desktop = TankPanel(self.source.settings, "lake")
                desktop.selected = first
                for label, event in events:
                    with self.subTest(trial=name, first=first, event=label):
                        self.compare_event(solver, panel, desktop, event, label == "power_restored")

    def compare_event(self, solver, panel, desktop, event, restarting):
        """Compare independently packed words, allowing either pump immediately after outage."""
        wet = dict(
            ro=event.redundant_off_wet,
            stop=event.stop_wet,
            lead=event.lead_wet,
            lag=event.lag_wet,
            high=event.high_wet,
        )
        settings = {
            f"switch{i}": mode.value.lower()
            for i, mode in enumerate(event.modes, 1)
            if mode != lakeside.Mode.AUTO
        }
        if not event.control_power:
            settings["power"] = "off"
        word = panel.evaluate(event.second, wet, settings)
        electrical = solver.step(event)
        desktop.float_faults = wet
        desktop.powered = event.control_power
        desktop.modes = [
            "hand" if mode == lakeside.Mode.MAN else mode.value.lower() for mode in event.modes
        ]
        desktop.evaluate(event.second)
        observations = desktop.inputs()
        desktop_word = sum(
            1 << int(tap[2:])
            for tap, signal in lakeside_report.PICKOFFS.items()
            if observations[signal]
        )
        if restarting:
            # L11 allows either selection for this first single-pump call only.
            for actual in (word, circuit_word(electrical), desktop_word):
                self.assertIn(actual, (0x15C, 0x16C))
        else:
            self.assertEqual(word, circuit_word(electrical))
            self.assertEqual(word, desktop_word)

    def test_l06_shared_plug(self):
        """Compare the two clients of R1Plug with L06, even when they agree with each other."""
        drawing = read(CONTROLLER)
        for plug, expected in (
            (R1Plug.OPEN_13, 0x140),
            (R1Plug.OPEN_68, 0x040),
            (R1Plug.REMOVED, 0x040),
        ):
            solver = lakeside.LakePanel(drawing, 270, 3600)
            reading = solver.step(
                lakeside.Inputs(0, True, False, False), lakeside.Fault("R1", plug)
            )
            desktop = TankPanel(self.source.settings, "lake")
            desktop.r1_plug = plug
            desktop.evaluate(0)
            self.assertEqual(
                (circuit_word(reading), desktop.inputs()["auto_supply"]),
                (expected, expected == 0x140),
            )

    def test_nominal_pump_delivery(self):
        """Challenge the shared desktop solver against the independent rounded flow estimates."""
        for height, expected in ((44, 27), (50, 52)):
            tank = self.source.station()
            tank.volume = height * 35 * GALLON
            start = tank.volume
            tank.evaluate()
            for _ in range(60):
                tank.tick(0)
            self.assertAlmostEqual((start - tank.volume) / GALLON, expected, delta=0.5)
            self.assertEqual(start - tank.volume, tank.pumped)

    def test_overlapping_repairs(self):
        """A repeated injection cannot extend a deadline or clear a different component."""
        tank = self.source.station()
        tank.fail("cs1", "closed", 5)
        tank.fail("cs2", "closed", 2)
        tank.tick(0)
        tank.fail("cs1", "closed", 10)
        with self.assertRaises(ValueError):
            tank.fail("cs1", "open")
        self.assertEqual(tank.tick(0), 0x150)
        self.assertEqual(tank.expiry, {"cs1": 5})
        tank.restore("all")
        tank.fail("cs1", "closed")
        for _ in range(5):
            tank.tick(0)
        self.assertEqual(tank.panel.word, 0x150)
        self.assertFalse(tank.expiry)

    def test_ir3_contact_repair(self):
        """Compare a failed output during drawdown with the drawing's still-powered IR3."""
        solver = lakeside.LakePanel(read(CONTROLLER), 270, 3600)
        panel = self.source.station().panel
        failure = lakeside.Fault("IR3", lakeside.FaultMode.NO_OPEN)
        for second, lead, broken, expected in (
            (0, True, False, 0x15C),
            (235, False, True, 0x140),
            (240, False, False, 0x16C),
        ):
            event = lakeside.Inputs(second, True, True, lead)
            actual = solver.step(event, failure if broken else None)
            self.assertEqual(circuit_word(actual), expected)
            wet = dict(ro=True, stop=True, lead=lead, lag=False, high=False)
            self.assertEqual(
                panel.evaluate(second, wet, {"ir3": "open"} if broken else {}), expected
            )

    def test_exercise_recovery(self):
        """Forbid boosted refill during faults and rest, then resume after drawdown."""
        tank = self.source.station()
        tank.mode = "exercise"
        tank.volume = 44 * 35 * GALLON
        tank.evaluate()
        tank.fail("pump1", "no_flow", 30)
        tank.fail("cs1", "open")
        for _ in range(31):
            tank.tick(0)
        self.assertEqual(tank.faults, {"cs1": "open"})
        tank.restore("cs1")
        for _ in range(9000):
            tank.tick(0)
            if tank.recovered():
                break
        self.assertTrue(tank.recovered())
        self.assertFalse(tank.recovering)
        self.assertEqual(tank.added, 0)
        tank.tick(0)
        self.assertGreater(tank.added, 0)


class MonitorChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """Resolve schematic settings separately from the release decoder."""
        cls.source = profile()

    def setUp(self):
        """Give each observation experiment new isolated meter and SMS state."""
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.run_session = Run.from_profile(self.source)
        self.rx = Receiver(Path(temp.name), START)
        self.rx.attach(self.run_session.session)
        self.engine = self.rx.engine
        self.alarms = self.engine.s["alarms"]

    def hold(self, word, seconds):
        """Feed a settled, independently specified word at every logical DAS poll."""
        for _ in range(seconds):
            self.rx.poll(self.rx.clock.second + 1, word)

    def test_decoder(self):
        """Check individual terminal identity, polarity and native exclusion of IN9–11."""
        channels = (
            "high_water",
            "s2_request",
            "lead_request",
            "s1_request",
            "pump1_running",
            "pump2_running",
            "control_power_ok",
            "panel_alarm",
            "auto_supply",
        )
        for offset in range(12):
            values = decode_word(self.rx.reader, 1 << offset)["inputs"]
            self.assertEqual(set(values), set(channels))
            self.assertEqual([k for k in values if values[k]], list(channels[offset : offset + 1]))
        with self.assertRaises(ValueError):
            decode_word(self.rx.reader, 0x1000)

    def test_raw_boundary(self):
        """A monitor-side swap must visibly misidentify A without changing the source word."""
        mapping = self.rx.reader["mapping"]
        mapping["pump1_running"], mapping["pump2_running"] = (
            mapping["pump2_running"],
            mapping["pump1_running"],
        )
        tank = self.run_session.station
        tank.volume = 44 * 35 * GALLON
        tank.evaluate()
        with redirect_stdout(StringIO()):
            self.run_session.advance(1)
        self.assertEqual(tank.panel.word, 0x15C)
        self.assertTrue(self.engine.s["inputs"]["pump2_running"])
        self.assertFalse(self.engine.s["inputs"]["pump1_running"])

    def test_l01_polling(self):
        """Count actual edges and only intervals bracketed by two active observations."""
        tank = self.source._replace(rates=(0, 27, 52)).station()
        tank.volume = 44 * 35 * GALLON
        self.rx.poll(1, tank.evaluate())
        for second in range(2, 7362):
            self.rx.poll(second, tank.tick(0))
            self.assertFalse(self.alarms)
        self.assertEqual(self.engine.s["inputs"]["lead_request"], False)
        for name, starts, seconds in (("pump1", 2, 428), ("pump2", 1, 269)):
            stats = self.engine.s["pumps"][name]
            self.assertEqual(
                (stats["starts"], stats["observed_runtime_seconds"]), (starts, seconds)
            )

    def test_l03_lag(self):
        """The two Lag stages follow observed S2, independent of the timed rest."""
        self.hold(0x15C, 270)
        self.hold(0x144, 5)
        self.hold(0x156, 600)
        self.assertFalse(self.alarms)
        self.hold(0x156, 1)
        self.assertEqual(set(self.alarms), {"lag_float"})
        self.assertTrue(self.rx.texts)
        self.hold(0x156, 599)
        self.assertNotIn("lag_check", self.alarms)
        self.hold(0x156, 1)
        self.assertIn("lag_check", self.alarms)
        self.assertTrue(self.rx.texts)

    def test_l04_high(self):
        """Test High Water priority, falling update and powered clearance, with no live sender."""
        with patch.object(
            self.engine.transport, "send", side_effect=AssertionError("unexpected send")
        ) as send:
            self.hold(0x17E, 5)
            self.hold(0x1FF, 1)
            self.assertEqual(set(self.alarms), {"high_water"})
            self.assertEqual(len(self.rx.texts), 1)
            self.assertIn("STOP WATER USE", self.rx.texts[0])
            self.hold(0x17E, 60)
            self.assertFalse(self.rx.texts)
            self.hold(0x17E, 1)
            self.assertFalse(self.rx.texts, "Lag is still calling for both pumps")
            self.hold(0x15C, 2)
            self.hold(0x140, 300)
            self.assertIn("high_water", self.alarms)
            self.hold(0x140, 1)
            self.assertFalse(self.alarms)
            self.assertFalse(self.rx.texts)
            self.hold(0x140, 60)
            self.assertIn("NORMAL", self.rx.texts[0])
            send.assert_not_called()

    def test_l04_lag_clears_during_timer_rest(self):
        """Hold the call through the timer rest and check the exact relief deadline."""
        self.hold(0x1FF, 1)
        self.assertIn("STOP WATER USE", self.rx.texts[0])
        for _ in range(361):
            self.hold(0x156, 1)
            self.assertFalse(self.rx.texts, "S2 is still active")
        for _ in range(360):
            self.hold(0x144, 1)
            self.assertFalse(self.rx.texts, "The falling update is not due yet")
        self.hold(0x144, 1)
        self.assertIn("LIMIT WATER USE", self.rx.texts[0])
        self.assertIn("essentials", self.rx.texts[0])

    def test_l05_l06_permission(self):
        """Verify grace and continuous recovery even for a silent common alarm."""
        self.hold(0x040, 5)
        self.assertNotIn("automatic_supply_failure", self.alarms)
        self.hold(0x040, 1)
        self.assertIn("automatic_supply_failure", self.alarms)
        self.hold(0x140, 300)
        self.assertIn("automatic_supply_failure", self.alarms)
        self.hold(0x140, 1)
        self.assertFalse(self.alarms)

    def test_l11_outage_and_gap(self):
        """A missing reading and a fresh zero word have different meanings. Both break recovery."""
        self.hold(0x1C1, 1)
        self.hold(0x140, 300)
        self.rx.clock.second += 1
        self.engine.step({"ok": False, "error": "deliberate reading gap"})
        self.assertEqual(self.engine.s["quality"], "unknown")
        self.assertNotIn("control_power_failure", self.alarms)
        self.hold(0x140, 300)
        self.assertIn("high_water", self.alarms)
        self.hold(0, 1)
        self.assertIn("control_power_failure", self.alarms)
        self.hold(0x140, 300)
        self.assertIn("high_water", self.alarms)
        self.hold(0x140, 1)
        self.assertNotIn("high_water", self.alarms)

    def test_l10_off(self):
        """Declare OFF independently and check two separate A doses against the same monitor."""
        self.engine.c["panel"]["pump_modes"]["pump2"] = "off"
        self.hold(0x15C, 270)
        self.hold(0x144, 3330)
        self.hold(0x15C, 270)
        self.assertEqual(self.engine.s["pumps"]["pump1"]["starts"], 2)
        self.assertFalse(self.alarms)

    def test_l13_hidden_failure(self):
        """Only a sensed current loss exposes the fault to the real monitor."""
        tank = self.run_session.station
        tank.volume = 44 * 35 * GALLON
        tank.fail("pump1", "no_start")
        tank.fail("cs1", "closed")
        with redirect_stdout(StringIO()):
            self.run_session.advance(60)
            self.assertEqual(tank.pumped, 0)
            self.assertFalse(self.alarms)
            self.run_session.command("restore cs1")
            self.run_session.advance(4)
            self.assertFalse(self.alarms)
            self.run_session.advance(1)
        self.assertIn("pump_response_mismatch", self.alarms)
        self.assertFalse(self.rx.texts)
        with redirect_stdout(StringIO()):
            self.run_session.advance(30)
        self.assertIn("LIMIT WATER USE", self.rx.texts[0])

    def test_console_continuity(self):
        """Editing faults, inspecting status and rejecting errors keep one observation history."""
        run = self.run_session
        with redirect_stdout(StringIO()) as log:
            run.command("advance 2m")
            self.assertEqual(run.station.added, 0)
            run.command("exercise")
            run.command("advance 6m")
            run.command("fail pump1 no_start 15s")
            started = run.station.second
            run.command("status")
            with self.assertRaises(ValueError):
                run.command("fail pump1 no_flow")
            self.assertEqual(run.station.second, started)
            run.command("advance 15s")
            self.assertFalse(run.station.faults)
            self.assertTrue(run.station.panel.running[0])
            self.assertEqual(run.station.second, self.rx.clock.second)
            self.assertEqual(self.engine.s["pumps"]["pump1"]["starts"], 2)
            self.assertIn("pump_response_mismatch", self.alarms)
        self.assertNotIn("TEST SMS:", log.getvalue())
        self.assertNotIn("pump_response_mismatch", log.getvalue())

    def test_realtime_deadlines(self):
        """Catch up each missed second and avoid charging time spent in manual mode."""
        run = self.run_session
        with (
            patch("fixture.targets.workstation.adapter.time") as clock,
            patch(
                "fixture.targets.workstation.adapter.select.select", return_value=([True], [], [])
            ),
            patch("builtins.input", return_value="status"),
            patch.object(run.session, "emit", wraps=self.rx.poll) as poll,
            redirect_stdout(StringIO()),
        ):
            clock.monotonic.return_value = 100.0
            run.command("realtime")
            clock.monotonic.return_value = 103.75
            run.command(run.read_command())
            self.assertEqual(run.station.added, 0)
            self.assertEqual(
                [call.args for call in poll.call_args_list], [(1, 0x140), (2, 0x140), (3, 0x140)]
            )
            run.command("exercise")
            clock.monotonic.return_value = 104
            run.command(run.read_command())
            self.assertEqual(run.station.added, GALLON)
            run.command("fail cs1 closed 3s")
            clock.sleep.assert_called_once_with(1)
            run.command("manual")
            clock.monotonic.return_value = 5000
            run.command(run.read_command())
            self.assertEqual(self.rx.clock.second, 5)
            run.command("realtime")
            clock.monotonic.return_value = 5002.75
            run.command(run.read_command())
            self.assertEqual(self.rx.clock.second, 7)
            self.assertEqual(run.station.panel.word, 0x150)
            clock.monotonic.return_value = 5003
            run.command(run.read_command())
            self.assertEqual(self.rx.clock.second, 8)
            self.assertEqual(run.station.panel.word, 0x140)
            self.assertEqual(poll.call_count, 8)

    def test_independent_sessions(self):
        """Two isolated test monitors cannot share alarms, meters or recipient files."""
        with TemporaryDirectory() as other:
            peer = Receiver(Path(other), START)
            peer.poll(0, 0x140)
            self.hold(0x1FF, 1)
            self.assertTrue(self.rx.texts)
            self.assertFalse(peer.engine.s["alarms"])
            self.assertNotEqual(peer.engine.subscriptions.path, self.engine.subscriptions.path)
            self.assertEqual(peer.engine.s["pumps"]["pump1"]["starts"], 0)


class InterlockTests(unittest.TestCase):
    def test_k3_voltage(self):
        """Trace K3.5 independently of High Water and of the physical release hold."""
        from fixture.targets.workstation.browser import Browser
        from simulator_link.fixture_input import Feed

        lake = Run.from_profile(profile(shunt_trip=True))
        view = Browser(lake)
        tank = lake.station
        tank.volume = tank.rise["high"]
        tank.evaluate()
        self.assertEqual(tank.panel.word, 0x3FF)
        self.assertTrue(tank.panel.trip)
        view.observe()
        before = view.request("/api/inputs", None)[1]
        self.assertTrue(Feed(8090, before).records()["lakeside"]["inputs"]["shunt_trip_voltage"])
        tank.fail("cb4", "open")
        view.observe()
        self.assertEqual(tank.panel.word, 0x1FF)
        self.assertFalse(tank.panel.trip)
        self.assertTrue(tank.panel.high)
        after = view.request("/api/inputs", None)[1]
        self.assertFalse(Feed(8090, after).records()["lakeside"]["inputs"]["shunt_trip_voltage"])
        tank.restore("cb4")
        self.assertEqual(tank.panel.word, 0x3FF)
        tank.fail("power", "off")
        self.assertEqual(tank.panel.word, 0)
        tank.restore("power")
        self.assertEqual(tank.panel.word, 0x3FF)
        tank.fail("high", "dry")
        self.assertEqual(tank.panel.word, 0x17E)
        self.assertEqual(profile().parameters()["bits"], tuple(1 << i for i in range(9)))

    def test_history_window(self):
        """Keep a long workstation export without enlarging the per-fetch simulator feed."""
        from fixture.targets.workstation.browser import Browser

        view = Browser(Run.from_profile(profile(shunt_trip=True)))
        for _ in range(700):
            view._event("Clock", "Paused")
        self.assertGreater(len(view.request("/api/history", None)[1]["events"]), 700)
        recent = view.request("/api/inputs", None)[1]["events"]
        self.assertEqual(len(recent), 512)
        self.assertEqual(
            [event["id"] for event in recent], list(range(view.count - 511, view.count + 1))
        )
