"""Production decoding, offline monitor observations and separate engineering checks."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

from tests.bench_monitor import Receiver, decode_word
from tools.fixture_inputs import CONTROLLER, profile, reviewed
from tools.sandfilter_inputs import profile as sand_profile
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

    def test_high_water_confirmation(self):
        """Drive both High Water and the common alarm for one poll, then two."""
        run = self.run_session
        path = Path(__file__).parents[1] / "experiments/lakeside-input-confirmation.json"
        plan = json.loads(path.read_text())
        run.session.begin(plan["rows"], plan["flow"])
        with redirect_stdout(StringIO()):
            run.advance(5)
            self.assertEqual(run.station.panel.word, 0x1C1)
            self.assertFalse(self.alarms)
            self.assertFalse(self.rx.texts)
            run.advance(2)
            self.assertEqual(run.station.panel.word, 0x140)
            self.assertEqual(self.engine.s["panel_alarm"]["count"], 0)
            run.advance(5)
            self.assertEqual(run.station.panel.word, 0x1C1)
            self.assertFalse(self.alarms)
            self.assertFalse(self.rx.texts)
            run.advance(1)
            self.assertEqual(set(self.alarms), {"high_water"})
            self.assertEqual(self.engine.s["panel_alarm"]["count"], 1)
            self.assertEqual(len(self.rx.texts), 1)
            self.assertIn("STOP WATER USE", self.rx.texts[0])
            run.advance(1)
            self.assertEqual(run.station.panel.word, 0x140)
            self.assertTrue(self.engine.s["inputs"]["high_water"])
            run.advance(1)
            self.assertFalse(self.engine.s["inputs"]["high_water"])
            self.assertIn("high_water", self.alarms)

    def test_staggered_panel_signals(self):
        """One poll of skew cannot send a separate bus text or postpone confirmed STOP."""
        self.hold(0x140, 2)
        self.hold(0x14C, 1)  # Lead and S1 precede current sensing.
        self.hold(0x15C, 1)
        self.assertIn("pump_response_mismatch", self.engine.pending_rules)
        self.hold(0x15C, 1)
        self.assertNotIn("pump_response_mismatch", self.engine.pending_rules)
        self.assertFalse(self.alarms)
        self.hold(0x17E, 2)
        self.hold(0x1FE, 1)  # IN7 precedes High Water by one poll.
        self.assertFalse(self.rx.texts)
        self.hold(0x1FF, 1)
        self.assertFalse(self.rx.texts)
        self.assertTrue(self.engine.s["inputs"]["panel_alarm"])
        self.assertFalse(self.engine.s["inputs"]["high_water"])
        self.assertFalse(self.alarms)
        self.assertIn("panel_alarm", self.engine.pending_rules)
        self.hold(0x1FF, 1)
        self.assertEqual(set(self.alarms), {"high_water"})
        self.assertEqual([r.family for r in self.engine.problem_details.records], ["water"])
        self.assertEqual(len(self.rx.texts), 1)
        self.assertIn("STOP WATER USE", self.rx.texts[0])

    def test_recovery_deadline_plans(self) -> None:
        """Observe the portable trials through the release decoders and submission queue."""
        for name, source, profile_name in (
            ("lakeside", self.source, "lakeside"),
            ("sandfilter", sand_profile(), "sand_filter"),
        ):
            with self.subTest(station=name), TemporaryDirectory() as directory:
                path = (
                    Path(__file__).parents[1] / "experiments" / (name + "-recovery-deadline.json")
                )
                plan = json.loads(path.read_text())
                run = Run.from_profile(source)
                rx = Receiver(Path(directory), START, profile_name)
                rx.attach(run.session)
                run.session.begin(plan["rows"], plan["flow"])
                received = []
                for second in range(1, 762):
                    run.session.step()
                    if second in (368, 743):
                        self.assertTrue(run.station.panel.word & 1)
                        self.assertFalse(rx.engine.s["inputs"]["high_water"])
                    received.extend((second, text.splitlines()[1]) for text in rx.texts)
                self.assertEqual(
                    received,
                    [
                        (6, "STOP WATER USE"),
                        (369, "NORMAL"),
                        (381, "STOP WATER USE"),
                        (744, "STOP WATER USE"),
                    ],
                )

    def test_water_return_at_delivery(self) -> None:
        """At either clearance threshold, reverse the raw contacts on the text deadline."""
        for profile_name, high, held, idle in (
            ("lakeside", 0x1D7, 0x144, 0x140),
            ("sand_filter", 0x57F, 0x11E, 0x106),
        ):
            for low in (held, idle):
                for sustained in (False, True):
                    with self.subTest(station=profile_name, low=low, sustained=sustained):
                        with TemporaryDirectory() as directory:
                            rx = Receiver(Path(directory), START, profile_name)
                            self.check_water_return(rx, high, low, low == idle, sustained)

    def check_water_return(
        self, rx: Receiver, high: int, low: int, full: bool, sustained: bool
    ) -> None:
        """Capture submissions, including the first eligible poll after a harmless glitch."""
        rx.poll(0, high)
        rx.poll(1, high)
        self.assertIn("STOP WATER USE", rx.texts[0])
        for second in range(2, 363):
            rx.poll(second, low)
            self.assertFalse(rx.texts, second)
        self.assertEqual("high_water" in rx.engine.s["alarms"], not full)
        rx.poll(363, high)
        self.assertFalse(rx.texts)
        self.assertFalse(rx.engine.s["inputs"]["high_water"])
        rx.poll(364, high if sustained else low)
        self.assertEqual(len(rx.texts), 1)
        expected = "STOP WATER USE" if sustained else ("NORMAL" if full else "only for essentials")
        self.assertIn(expected, rx.texts[0])
        rx.poll(365, high if sustained else low)
        self.assertFalse(rx.texts)

    def test_independent_bus(self):
        """The bus meter follows IN7. A standalone warning needs a second confirmed poll."""
        self.hold(0x140, 2)
        self.hold(0x1C0, 2)
        self.assertEqual(self.engine.s["panel_alarm"]["count"], 1)
        self.assertFalse(self.alarms)
        self.hold(0x1C0, 1)
        self.assertEqual(set(self.alarms), {"panel_alarm"})
        self.hold(0x1C0, 29)
        self.assertFalse(self.rx.texts)
        self.hold(0x1C0, 1)
        self.assertEqual(len(self.rx.texts), 1)

    def test_staggered_lag_and_lead(self):
        """Lag without Lead lasts one confirmed observation, then two on a fresh call."""
        self.hold(0x140, 2)
        self.hold(0x152, 1)
        self.hold(0x156, 1)
        self.assertIn("float_sequence", self.engine.pending_rules)
        self.hold(0x156, 1)
        self.assertFalse(self.engine.problem_details.records)
        self.hold(0x152, 2)
        self.assertFalse(self.alarms)
        self.hold(0x152, 1)
        self.assertEqual(set(self.alarms), {"float_sequence"})
        self.hold(0x156, 2)
        self.assertFalse(self.alarms)
        self.assertFalse(self.rx.texts)

    def test_both_switches_off(self):
        """Inject one poll of request and power overlap, then a sustained powered request."""
        self.engine.c["panel"]["pump_modes"].update(pump1="off", pump2="off")
        self.hold(0x140, 2)
        self.hold(0x14C, 1)
        self.hold(0x00C, 1)
        self.assertFalse(self.rx.texts)
        self.assertIsNone(self.engine.relay_warning)
        self.hold(0x000, 2)
        self.hold(0x140, 2)
        self.hold(0x14C, 2)
        self.assertFalse(self.rx.texts)
        self.hold(0x14C, 1)
        self.assertEqual(len(self.rx.texts), 1)
        self.assertIn("automatic pumping is unavailable", self.rx.texts[0])
        self.hold(0x14C, 1)
        self.assertFalse(self.rx.texts)

    def test_response_deadline(self):
        """Confirm current just before grace expires, then just after a new deadline."""
        self.hold(0x140, 2)
        self.hold(0x14C, 4)
        self.hold(0x15C, 2)
        self.assertNotIn("pump_response_mismatch", self.engine.pending_rules)
        self.assertFalse(self.alarms)
        self.hold(0x140, 2)
        self.hold(0x14C, 6)
        self.assertFalse(self.alarms)
        self.hold(0x15C, 1)
        self.assertIn("pump_response_mismatch", self.alarms)
        self.hold(0x15C, 1)
        self.assertIn("pump_response_mismatch", self.alarms)

    def test_sand_filter_alarm_confirmation(self):
        """Replay the portable plan through the independent Sand Filter release decoder."""
        path = Path(__file__).parents[1] / "experiments/sandfilter-alarm-confirmation.json"
        plan = json.loads(path.read_text())
        run = Run.from_profile(sand_profile())
        low = "redundant_off_low_level"
        with TemporaryDirectory() as directory:
            rx = Receiver(Path(directory), START, "sand_filter")
            rx.attach(run.session)
            run.session.begin(plan["rows"], plan["flow"])
            texts = []
            for t in range(1, 54):
                run.session.step()
                alarms = rx.engine.s["alarms"]
                texts.extend((t, text) for text in rx.texts)
                self.assertEqual(low in alarms, 18 <= t < 53, t)
                self.assertEqual("control_power_failure" in alarms, 7 <= t < 12, t)
                self.assertNotIn("automatic_supply_failure", alarms)
                if t in (6, 17):
                    self.assertIn(low, rx.engine.pending_rules)
                if t == 12:
                    self.assertNotIn(low, [r.family for r in rx.engine.problem_details.records])
            self.assertEqual([t for t, _ in texts], [48])
            self.assertIn("septic tank level is unusually low", texts[0][1])
            self.assertEqual([r.family for r in rx.engine.problem_details.records].count(low), 1)

    def test_library_current_pulses(self):
        """The short current indications in the 14-day trial still count as separate starts."""
        plan = Path(__file__).parents[1] / "experiments/lakeside-14-day.json"
        pulses = json.loads(plan.read_text())["rows"][6:11]
        self.assertEqual([p["duration"] for p in pulses], [2, 3, 2, 3, 2])
        run = self.run_session
        origin = pulses[0]["value"] - 5
        run.session.begin([dict(p, value=p["value"] - origin) for p in pulses])
        with redirect_stdout(StringIO()):
            run.advance(250)
        self.assertEqual(self.engine.s["pumps"]["pump1"]["starts"], 5)
        self.assertIn("pump_cycling", self.alarms)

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
            self.run_session.advance(2)
        self.assertEqual(tank.panel.word, 0x15C)
        self.assertTrue(self.engine.s["inputs"]["pump2_running"])
        self.assertFalse(self.engine.s["inputs"]["pump1_running"])

    def test_l01_polling(self):
        """Count actual edges and only intervals bracketed by two active observations."""
        tank = self.source._replace(rates=(0, 27, 52)).station()
        tank.volume = 44 * 35 * GALLON
        self.hold(0x140, 1)
        self.rx.poll(2, tank.evaluate())
        for second in range(3, 7364):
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
        self.hold(0x156, 601)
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
            self.assertFalse(self.alarms)
            self.assertFalse(self.rx.texts)
            self.hold(0x1FF, 1)
            self.assertEqual(set(self.alarms), {"high_water"})
            self.assertEqual(len(self.rx.texts), 1)
            self.assertIn("STOP WATER USE", self.rx.texts[0])
            self.hold(0x17E, 60)
            self.assertFalse(self.rx.texts)
            self.hold(0x17E, 1)
            self.assertFalse(self.rx.texts, "Lag is still calling for both pumps")
            self.hold(0x15C, 2)
            self.hold(0x140, 301)
            self.assertIn("high_water", self.alarms)
            self.hold(0x140, 1)
            self.assertFalse(self.alarms)
            self.assertFalse(self.rx.texts)
            self.hold(0x140, 60)
            self.assertIn("NORMAL", self.rx.texts[0])
            send.assert_not_called()

    def test_l04_lag_clears_during_timer_rest(self):
        """Hold the call through the timer rest and check the exact relief deadline."""
        self.hold(0x1FF, 2)
        self.assertIn("STOP WATER USE", self.rx.texts[0])
        for _ in range(361):
            self.hold(0x156, 1)
            self.assertFalse(self.rx.texts, "S2 is still active")
        for _ in range(361):
            self.hold(0x144, 1)
            self.assertFalse(self.rx.texts, "The falling update is not due yet")
        self.hold(0x144, 1)
        self.assertIn("LIMIT WATER USE", self.rx.texts[0])
        self.assertIn("essentials", self.rx.texts[0])

    def test_l05_l06_permission(self):
        """Verify grace and continuous recovery even for a silent common alarm."""
        self.hold(0x040, 6)
        self.assertNotIn("automatic_supply_failure", self.alarms)
        self.hold(0x040, 1)
        self.assertIn("automatic_supply_failure", self.alarms)
        self.hold(0x140, 301)
        self.assertIn("automatic_supply_failure", self.alarms)
        self.hold(0x140, 1)
        self.assertFalse(self.alarms)

    def test_l11_outage_and_gap(self):
        """A missing reading and a fresh zero word have different meanings. Both break recovery."""
        self.hold(0x1C1, 2)
        self.hold(0x140, 301)
        self.rx.clock.second += 1
        self.engine.step({"ok": False, "error": "deliberate reading gap"})
        self.assertEqual(self.engine.s["quality"], "unknown")
        self.assertNotIn("control_power_failure", self.alarms)
        self.hold(0x140, 301)
        self.assertIn("high_water", self.alarms)
        self.hold(0, 1)
        self.assertNotIn("control_power_failure", self.alarms)
        self.hold(0, 1)
        self.assertIn("control_power_failure", self.alarms)
        self.hold(0x140, 301)
        self.assertIn("high_water", self.alarms)
        self.hold(0x140, 1)
        self.assertNotIn("high_water", self.alarms)

    def test_l10_off(self):
        """Declare OFF independently and check two separate A doses against the same monitor."""
        self.engine.c["panel"]["pump_modes"]["pump2"] = "off"
        self.hold(0x140, 1)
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
            self.run_session.advance(5)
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
            self.assertEqual(self.engine.s["pumps"]["pump1"]["starts"], 1)
            run.command("advance 1s")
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
            peer.poll(1, 0x140)
            self.hold(0x1FF, 2)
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
            view._event("DAS", "Test command")
            view._event("Clock", "Paused")
        self.assertGreater(len(view.request("/api/history", None)[1]["events"]), 1400)
        packet = view.request("/api/inputs", None)[1]
        recent, total = packet["events"], packet["total"]
        self.assertEqual(len(recent), 512)
        self.assertEqual([event["id"] for event in recent], list(range(total - 511, total + 1)))

    def test_monitor_cannot_change_either_input_stream(self):
        """Compare the same two plans without observers, with both and after losing both."""
        sources = (profile(shunt_trip=True), sand_profile())
        reference = self.station_words(sources, "absent")
        for words in reference:
            self.assertGreater(len(set(words)), 1)
        for mode in ("connected", "disconnected"):
            self.assertEqual(self.station_words(sources, mode), reference)

    def start_plans(self, sources):
        """Only the workstation calendar handoff precedes the fixed operator actions."""
        from fixture.targets.workstation.browser import Workspace

        runs = [Run.from_profile(source, seed=i + 1) for i, source in enumerate(sources)]
        workspace = Workspace(*runs)
        _, packet = workspace.request("/api/inputs", None)
        handoff = {k: packet["state"][k] for k in ("run", "calendar", "wall", "zone")}
        handoff["wall"] += 86400
        self.assertEqual(workspace.request("/api/inputs", handoff)[0], 200)
        for run, plan in zip(
            runs, ("lakeside-input-confirmation", "sandfilter-alarm-confirmation")
        ):
            path = Path(__file__).resolve().parents[1] / "experiments" / (plan + ".json")
            data = json.loads(path.read_text())
            run.session.begin(data["rows"], data["flow"])
        return runs, workspace, handoff["wall"]

    def station_words(self, sources, mode):
        """Read both DAS sequences, varying only the presence of the input consumer."""
        runs, workspace, wall = self.start_plans(sources)
        traces = ([], [])
        with TemporaryDirectory() as folder:
            receivers = []
            if mode != "absent":
                for role in ("lakeside", "sand_filter"):
                    directory = Path(folder) / role
                    directory.mkdir()
                    receivers.append(Receiver(directory, wall, role))
            for second in range(65):
                if second:
                    for run in runs:
                        run.session.step()
                    workspace.observe()
                for run, trace in zip(runs, traces):
                    trace.append(run.station.panel.word)
                if mode == "disconnected" and second == 8:
                    receivers.clear()
                if receivers:
                    _, packet = workspace.request("/api/inputs", None)
                    for receiver, station in zip(receivers, (packet, packet["sand"])):
                        receiver.poll(second, station["state"]["word"])
        return traces

    def test_paired_confirmation(self):
        """Replay the written pulse trial and reject missing, premature or repeated warnings."""
        from tools.check_paired import check_messages, run

        with redirect_stdout(StringIO()):
            messages = run("confirmation")
        check_messages("confirmation", messages)
        stop = next(text for at, text in messages if at == 13 and "STOP WATER USE" in text)
        for altered in (
            [(at, text) for at, text in messages if text != stop],
            [(5, stop)] + messages,
            messages + [(13, stop)],
            messages + [(15, "Lift Station\\nNORMAL")],
        ):
            with self.assertRaises(AssertionError):
                check_messages("confirmation", altered)
        with self.assertRaises(AssertionError):
            check_messages("faults", [])

    def test_power_loss_cannot_clear_high_water(self):
        """Hold STOP through power loss and return until normal readings qualify."""
        from array import array
        from tools.check_paired import replay_words

        # At 10 High Water and the well signal appear. Power fails at 18, returns at 138.
        lift = array("H", [0x140] * 10 + [0x3FF] * 8 + [0] * 120 + [0x140] * 370)
        messages = replay_words((lift, array("H", [0x106] * len(lift))))
        stops = [at for at, body in messages if "STOP WATER USE" in body]
        self.assertEqual(stops[0], 11)
        self.assertTrue(any("lost power" in body for _, body in messages))
        self.assertTrue(
            any("Power is back" in body and "STOP WATER USE" in body for _, body in messages)
        )
        for at, body in messages:
            if at < 500:
                self.assertTrue("STOP WATER USE" in body or "FRESH WATER SHUTOFF" in body, body)
        # Two good readings, five minutes stable, one minute for the household update.
        self.assertEqual([at for at, body in messages if "SEPTIC LEVEL NORMAL" in body], [500])

    def test_sand_filter_fallback_when_peer_messages_are_lost(self):
        """Identical High Water samples require one warning even without relay acceptance."""
        from array import array
        from tools.check_paired import replay_words

        sand = array("H", [0x106] * 10 + [0x1FF] * 150)
        traces = (array("H", [0x140] * len(sand)), sand)
        for outage, expected in ((range(0), 11), (range(6, 140), 71)):
            with self.subTest(outage=outage):
                delivered = replay_words(traces, outage=outage)
                self.assertEqual(
                    [at for at, body in delivered if "STOP WATER USE" in body], [expected]
                )
                self.assertIn("Sand Filter", delivered[0][1])

    def test_missed_start_with_and_without_pump_current(self):
        """Only sustained demand without current should warn the household."""
        from array import array
        from tools.check_paired import replay_words

        for demand, warned in ((0x14C, True), (0x15C, False)):
            with self.subTest(word=demand):
                lift = array("H", [0x140] * 10 + [demand] * 90)
                messages = replay_words((lift, array("H", [0x106] * len(lift))))
                self.assertEqual(
                    any(
                        "didn't start" in body and "LIMIT WATER USE" in body for _, body in messages
                    ),
                    warned,
                )

    def test_input_boundary(self):
        """No operator history reaches the monitor and a monitor cannot submit feedback."""
        from fixture.targets.workstation.browser import Browser

        view = Browser(Run.from_profile(profile(shunt_trip=True)))
        before = view.request("/api/inputs", None)[1]
        self.assertEqual(set(before), {"metadata", "state", "total", "events"})
        self.assertEqual(set(before["metadata"]), {"run", "format"})
        self.assertEqual(
            set(before["state"]), {"run", "calendar", "wall", "zone", "second", "word", "speed"}
        )
        self.assertTrue(before["events"])
        for event in before["events"]:
            self.assertEqual(set(event), {"id", "second", "word"})
        view._event("Experiment", "Injected failure")
        with patch.object(view, "snapshot", side_effect=AssertionError("Private state read")):
            self.assertEqual(view.request("/api/inputs", None)[1], before)
        clock = {k: before["state"][k] for k in ("run", "calendar", "wall", "zone")}
        for key in ("alarms", "settings", "message", "op", "word"):
            status, _ = view.request("/api/inputs", {**clock, key: "STOP"})
            self.assertEqual(status, 400)
            self.assertEqual(view.request("/api/inputs", None)[1], before)


class NetworkShutdownTests(unittest.TestCase):
    def test_exit_cancels_pending_controls_before_closing_wakeup_pipe(self):
        """A queued operator edit must never be applied after the console exits."""
        from concurrent.futures import CancelledError, Future
        from unittest.mock import Mock
        from fixture.targets.workstation.http_server import LocalServer

        view = Mock()
        server = LocalServer(0, view)
        edit = Future()
        try:
            server.submit("/api/control", {"operation": "start"}, edit)
        finally:
            server.close()
        self.assertTrue(edit.cancelled())
        self.assertFalse(server.thread.is_alive())
        with self.assertRaises(CancelledError):
            server.submit("/api/control", {}, Future())
        view.request.assert_not_called()

    def test_gateway_shutdown_interrupts_a_silent_backend(self):
        """Hold the upstream reply open while the real Wi-Fi gateway stops."""
        from ipaddress import ip_network
        import socket
        from threading import Thread
        from tools.wifi_gateway import Gateway, Handler

        with socket.socket() as backend:
            backend.bind(("127.0.0.1", 0))
            backend.listen()
            backend.settimeout(2)

            class PrivateHandler(Handler):
                """Keep both sides of the gateway on ephemeral loopback ports."""

                hostname = "localhost"
                network = ip_network("127.0.0.0/8")
                fixture_port = backend.getsockname()[1]

            with Gateway(("127.0.0.1", 0), PrivateHandler) as gateway:
                PrivateHandler.primary = gateway.server_port
                gateway.drain_seconds = 1
                serving = Thread(target=gateway.serve_forever, args=(0.02,))
                serving.start()
                try:
                    with socket.create_connection(gateway.server_address, timeout=2) as client:
                        client.sendall(
                            f"GET /fixture/api/state HTTP/1.0\r\nHost: localhost:{gateway.server_port}\r\n\r\n".encode()
                        )
                        with backend.accept()[0] as upstream:
                            upstream.settimeout(2)
                            with upstream.makefile("rb") as stream:
                                self.assertTrue(stream.readline().startswith(b"GET /api/state "))
                                while stream.readline() not in (b"", b"\r\n"):
                                    pass
                                gateway.shutdown()
                                self.assertTrue(gateway.close_handlers(1))
                                self.assertEqual(stream.read(1), b"")
                            self.assertFalse(gateway.upstream)
                finally:
                    gateway.shutdown()
                    serving.join(2)
