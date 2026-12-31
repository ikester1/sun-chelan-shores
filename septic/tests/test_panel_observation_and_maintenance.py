"""Schematic-backed masking, alarm enclosure and conservative maintenance evidence."""

import tempfile
import unittest
from pathlib import Path
from core.configuration import load
from core.panel_inputs import sequence_conflicts
from core.pumping_watch import StopAnchoredWatch
from core.sms_text import alarm_message
from targets.simulator.physical_system import TankPanel
from targets.simulator.virtual_system import defaults
from tests.observations import sample


class PanelObservationTests(unittest.TestCase):
    # Use actual pickoff schemas rather than simulator-only raw float fields.
    def test_conflicts_are_unknown_when_masked(self):
        x = sample(s2_request=True)["inputs"]
        self.assertEqual(sequence_conflicts(x), [{"higher": "Lag demand", "lower": "Lead latch"}])
        self.assertIsNone(sequence_conflicts({**x, "auto_supply": False}))
        self.assertIsNone(sequence_conflicts({**x, "control_power_ok": False}))
        sand = {**x, "lag_output": True, "stop_supply": True, "redundant_off_float": True}
        self.assertTrue(sequence_conflicts(sand, True))
        self.assertIsNone(sequence_conflicts({**sand, "stop_supply": False}, True))
        self.assertEqual(sequence_conflicts({**sand, "lead_request": True}, True), [])

    # Separate alarm memory/horn from the unlatched common monitor input.
    def test_alarm_latches_reset_and_silence(self):
        panel = TankPanel(defaults(), "lake")
        panel.float_faults = dict(ro=True, stop=True, lead=True, lag=True, high=True)
        panel.evaluate(1)
        self.assertTrue(panel.alarm_box()["high"])
        self.assertTrue(panel.alarm_box()["horn"])
        panel.alarm_action("silence")
        self.assertFalse(panel.alarm_box()["horn"])
        panel.alarm_action("reset")
        self.assertTrue(panel.alarm_box()["high"])
        panel.float_faults["high"] = False
        panel.evaluate(2)
        self.assertFalse(panel.inputs()["panel_alarm"])
        self.assertTrue(panel.alarm_box()["high"])
        panel.alarm_action("reset")
        self.assertFalse(panel.alarm_box()["high"])
        panel.float_faults["high"] = True
        panel.evaluate(3)
        self.assertTrue(panel.alarm_box()["horn"])
        panel.powered = False
        panel.evaluate(4)
        self.assertFalse(any(panel.alarm_box().values()))

    # Both Lag sensing paths require Stop; Lakeside remains independent of the dose timer.
    def test_lag_and_manual_panel_differences(self):
        for prefix in ("lake", "sand"):
            panel = TankPanel(defaults(), prefix)
            panel.float_faults = dict(ro=True, stop=False, lead=False, lag=True, high=False)
            panel.evaluate(1)
            self.assertFalse(panel.s2_request)
            panel.float_faults["stop"] = True
            panel.evaluate(1.5)
            self.assertEqual(panel.s2_request, prefix == "lake")
            panel.float_faults["ro"] = False
            panel.modes = ["hand", "hand"]
            panel.evaluate(2)
            self.assertEqual(panel.commands, [prefix == "sand"] * 2)

    # Sand Filter delayed Lag works without a Lead latch, as wired through the NC timer path.
    def test_sand_lag_only_delayed_shot(self):
        panel = TankPanel(defaults(), "sand")
        panel.float_faults = dict(ro=True, stop=True, lead=False, lag=True, high=False)
        panel.evaluate(1)
        panel.evaluate(1620)
        self.assertFalse(panel.s2_request)
        panel.evaluate(1621)
        self.assertTrue(panel.s2_request)
        panel.evaluate(1861)
        self.assertFalse(panel.s2_request)

    # Real delay relays reset without power; an outage never advances a pending Lag shot.
    def test_power_loss_resets_sand_lag_timer(self):
        panel = TankPanel(defaults(), "sand")
        panel.float_faults = dict(ro=True, stop=True, lead=False, lag=True, high=False)
        panel.evaluate(1)
        panel.evaluate(1000)
        panel.powered = False
        panel.evaluate(1001)
        self.assertIsNone(panel.lag_origin)
        self.assertFalse(panel.s1_request or panel.s2_request)
        panel.powered = True
        panel.evaluate(2000)
        self.assertFalse(panel.s2_request)
        panel.evaluate(3619)
        self.assertFalse(panel.s2_request)
        panel.evaluate(3620)
        self.assertTrue(panel.s2_request)

    # Sustained evidence identifies a suspect; two short partner contributions establish recovery.
    def test_maintenance_threshold_and_recovery(self):
        for sand, on, threshold, partner_limit in ((False, 270, 12, 2), (True, 540, 4, 1)):
            for suspect in (0, 1):
                watch = StopAnchoredWatch()
                partner = 1 - suspect
                durations = [0, 0]
                durations[suspect] = threshold * on / 2
                durations[partner] = threshold * on / 2
                ep = {"on": durations, "calls": [1, 1], "start": 0}
                for day in range(7):
                    watch.complete(ep, partner, day * 86400, on, sand)
                    self.assertFalse(watch.warned[suspect])
                watch.complete(ep, partner, 7 * 86400, on, sand)
                self.assertTrue(watch.warned[suspect])
                # Less demand alone does not establish useful contribution by the suspect.
                brief = [0, 0]
                brief[suspect] = on / 10
                brief[partner] = (partner_limit + 0.1) * on
                for t in (8, 9):
                    watch.complete({"on": brief, "calls": [0, 0]}, partner, t * 86400, on, sand)
                self.assertTrue(watch.warned[suspect])
                credible = [0, 0]
                credible[suspect] = on
                credible[partner] = partner_limit * on
                watch.complete({"on": credible, "calls": [1, 1]}, partner, 10 * 86400, on, sand)
                self.assertTrue(watch.warned[suspect])
                watch.complete({"on": credible, "calls": [1, 1]}, partner, 11 * 86400, on, sand)
                self.assertFalse(watch.warned[suspect])
                # A long episode followed by credible work cannot create a reversed advisory.
                watch.complete(ep, partner, 12 * 86400, on, sand)
                watch.complete({"on": credible, "calls": [1, 1]}, partner, 13 * 86400, on, sand)
                self.assertFalse(any(watch.warned))
            self.assertNotIn("Please limit water use", alarm_message("maintenance_pump1", "raise"))
            current = {
                "quality": "good",
                "inputs": sample()["inputs"],
                "alarms": {"high_water": {}},
            }
            self.assertNotIn(
                "The water level is normal",
                alarm_message("maintenance_pump1", "raise", state=current),
            )
            self.assertEqual(
                alarm_message("maintenance_pump1", "clear"),
                "Pump 1 appears to be helping lower the septic tank level again.",
            )

    # Independent long episodes, a week of evidence, and a consistent finisher are all required.
    def test_maintenance_confidence_gates_and_resets(self):
        for sand, on, threshold, limit in ((False, 270, 12, 2), (True, 540, 4, 1)):
            with self.subTest(sand=sand):
                watch = StopAnchoredWatch()
                long = {"on": [threshold * on, threshold * on], "calls": [1, 1]}
                short = {"on": [on, (limit + 0.1) * on], "calls": [1, 1]}
                for day in range(8):
                    watch.complete(long if day < 2 else short, 1, day * 86400, on, sand)
                self.assertFalse(
                    any(watch.warned)
                )  # Two enormous episodes cannot average into three.
                watch.complete(long, 1, 8 * 86400, on, sand)
                self.assertTrue(watch.warned[0])

                watch = StopAnchoredWatch()
                for t in range(10):
                    watch.complete(long, 1, t * 3600, on, sand)
                self.assertFalse(
                    any(watch.warned)
                )  # Even ten long episodes in one day are insufficient.
                watch.complete(long, 0, 86400, on, sand)
                self.assertEqual(watch.drawdowns, 1)
                self.assertEqual(watch.suspect, 1)
                watch.complete({"on": [on, on], "calls": [0, 0]}, 0, 2 * 86400, on, sand)
                self.assertEqual(watch.drawdowns, 0)
                for day in range(7):
                    watch.complete(long, 1, (day + 3) * 86400, on, sand)
                watch.interrupt()
                watch.complete(long, 1, 20 * 86400, on, sand)
                self.assertEqual(watch.drawdowns, 1)
                self.assertFalse(any(watch.warned))

    # Keep the original observed traces and earlier rule outputs as an independent baseline.
    def test_all_season_recorded_drawdowns(self):
        import json
        from pathlib import Path
        from collections import Counter

        records = json.loads(
            (Path(__file__).parent / "fixtures/pump-maintenance-drawdowns.json").read_text()
        )
        detected = Counter()
        for group, label, station, episodes, expected in records:
            with self.subTest(group=group, label=label, station=station):
                watch = StopAnchoredWatch()
                actual = []
                for times, calls, finisher, day, on in episodes:
                    before = watch.warned[:]
                    watch.complete(
                        {"on": times, "calls": calls},
                        finisher - 1,
                        day * 86400,
                        on,
                        station == "sand",
                    )
                    for i, (old, new) in enumerate(zip(before, watch.warned)):
                        if old != new:
                            actual.append([day, i + 1, new])
                for day, pump, warning in actual:
                    if warning:
                        self.assertTrue(
                            any(p == pump and d <= day and raised for d, p, raised in expected)
                        )
                        self.assertFalse(
                            any(p == pump and d <= day and not raised for d, p, raised in expected)
                        )
                        detected[station] += 1
                    else:
                        self.assertTrue(
                            any(p == pump and d <= day and not raised for d, p, raised in expected)
                        )
                self.assertFalse(any(watch.warned))
        self.assertEqual(detected, {"lake": 22, "sand": 24})

    # Reproduce the reported busy four-home false positive and a heavier always-guests case.
    def test_fixed_four_home_recorded_drawdowns(self):
        import json

        records = json.loads(
            (Path(__file__).parent / "fixtures/pump-maintenance-fixed-occupancy.json").read_text()
        )
        self.assertEqual(len(records), 4)
        for case in records:
            for station, episodes in case["drawdowns"].items():
                with self.subTest(
                    seed=case["pump_seed"], guests=case["guest_probability"], station=station
                ):
                    watch = StopAnchoredWatch()
                    for times, calls, finisher, day, on in episodes:
                        watch.complete(
                            {"on": times, "calls": calls},
                            finisher - 1,
                            day * 86400,
                            on,
                            station == "sand",
                        )
                        self.assertFalse(any(watch.warned))

    # Whole episode integration spans multiple primary calls and ignores ordinary timer pauses.
    def test_watch_accumulates_whole_episode_and_interrupts(self):
        c = load("targets/simulator/config.json")
        watch = StopAnchoredWatch()
        x = sample()["inputs"]
        watch.observe(x, 0, c)
        run = {**x, "lead_request": True, "s1_request": True, "pump1_running": True}
        watch.observe(run, 1, c)
        watch.observe({**run, "s1_request": False, "pump1_running": False}, 271, c)
        self.assertEqual(watch.episode["calls"], [1, 0])
        self.assertEqual(watch.episode["on"], [270, 0])
        watch.observe(run, 4000, c)
        watch.observe({**run, "s1_request": False, "pump1_running": False}, 4270, c)
        self.assertEqual(watch.episode["calls"], [2, 0])
        self.assertEqual(watch.episode["on"], [540, 0])
        watch.interrupt()
        self.assertIsNone(watch.episode)
        self.assertFalse(watch.armed)


class MaskedConflictEngineTests(unittest.TestCase):
    # Confirm real notification state survives a masked Stop and a read outage at both stations.
    def test_masking_never_announces_float_repair(self):
        from tests.observations import SettledEngine
        from core.panel_inputs import names_for

        for profile in ("lakeside", "sand_filter"):
            with self.subTest(profile=profile), tempfile.TemporaryDirectory() as root:
                c = load("targets/simulator/config.json")
                c.update(
                    panel_profile=profile,
                    station_role="standalone",
                    partner={"number": ""},
                    volatile_directory=root,
                    subscriptions_file=str(Path(root) / "phones"),
                    counter_snapshot_directory=str(Path(root) / "counters"),
                )
                e = SettledEngine(c)
                x = dict.fromkeys(names_for(c), False)
                x.update(control_power_ok=True, auto_supply=True)
                if profile == "sand_filter":
                    x.update(redundant_off_float=True, stop_supply=True, lag_output=True)
                else:
                    x["s2_request"] = True
                e.step({"ok": True, "inputs": x}, 1799999999, -1)
                e.step({"ok": True, "inputs": x}, 1800000000, 0)
                self.assertIn("float_sequence", e.s["alarms"])
                masked = {**x, "auto_supply": False}
                if profile == "sand_filter":
                    masked.update(auto_supply=True, stop_supply=False, lag_output=False)
                for t in (1, 2):
                    e.step({"ok": True, "inputs": masked}, 1800000000 + t, t)
                self.assertIn("float_sequence", e.s["alarms"])
                self.assertFalse(any("agree again" in item["message"] for item in e.outbox))
                e.step({"ok": False, "error": "test outage"}, 1800000003, 3)
                e.step({"ok": True, "inputs": x}, 1800000004, 4)
                self.assertIn("float_sequence", e.s["alarms"])
                supplied = {**x, "lead_request": True}
                e.step({"ok": True, "inputs": supplied}, 1800000005, 5)
                self.assertNotIn("float_sequence", e.s["alarms"])

    # A maintenance-only warning must never create conservation advice at either station.
    def test_maintenance_does_not_restrict_water(self):
        from core.homeowner_status import homeowner_advice

        for profile in ("lakeside", "sand_filter"):
            x = dict(
                control_power_ok=True,
                auto_supply=True,
                high_water=False,
                lead_request=True,
                s2_request=False,
            )
            if profile == "sand_filter":
                x.update(stop_supply=True, redundant_off_float=True, lag_output=False)
            state = {
                "quality": "good",
                "input_age_seconds": 0,
                "panel_profile": profile,
                "inputs": x,
                "alarms": {"maintenance_pump1": {}},
                "pending_problems": [],
                "station_link": {},
            }
            self.assertEqual(homeowner_advice(state), "normal")
            from core.sms_text import recovery_message

            self.assertIn("Pump 1 still needs checking.", recovery_message(state, "normal"))


class ServiceInputReviewTests(unittest.TestCase):
    # Synthetic confirmation tests schema completion, never actual electrical commissioning.
    def test_verification_completion_uses_selected_panel_channels(self):
        import json
        from core.administration import Control
        from tests.observations import SettledEngine

        for filename in ("config.json", "mountainside-config.json"):
            with self.subTest(filename=filename), tempfile.TemporaryDirectory() as root:
                c = load("targets/simulator/" + filename)
                c.update(
                    station_role="standalone",
                    partner={"number": ""},
                    volatile_directory=root,
                    subscriptions_file=str(Path(root) / "phones"),
                    counter_snapshot_directory=str(Path(root) / "counters"),
                )
                path = Path(root) / "config.json"
                path.write_text(json.dumps(c))
                e = SettledEngine(c)
                control = Control(e, path)
                for action in ("verify_input", "confirm_readings"):
                    with self.assertRaises(ValueError):
                        control.handle(action, {}, control.csrf)
                self.assertNotIn("steps", control.setup_progress())
