"""Independent Lakeside checks against A1 and the reviewed panel sequence."""

from pathlib import Path
import unittest

from tools import check_kicad as cad
from tools.electrical.connectivity import read
from tools.electrical.lakeside import Fault, FaultMode, Inputs, LakePanel, Mode


class LakesideAnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.drawing = read(
            cad.ROOT / Path("docs/engineering/lakeside-schematic/lakeside-controller.kicad_sch")
        )

    def panel(self, selected=0):
        return LakePanel(self.drawing, on_seconds=270, period=3600, selected=selected)

    # Opening either motor path leaves its commanded contactor and local indication intact.
    def test_current_independent_of_auxiliary_contacts(self):
        for selected in (0, 1):
            with self.subTest(pump=selected + 1):
                panel = self.panel(selected)
                lost = panel.step(Inputs(0, True, True, True), motor_paths=(False, False))
                self.assertIn(f"P{selected + 1} contactor", lost.powered_coils)
                self.assertIn(panel.aux_contacts[selected].label, lost.closed_contacts)
                self.assertFalse(lost.inputs["IN4"] or lost.inputs["IN5"])
                restored = panel.step(Inputs(1, True, True, True))
                self.assertTrue(restored.inputs[f"IN{4 + selected}"])

    def test_on_first_dose_retention_expiry_and_alternation(self):
        p = self.panel()
        self.assertFalse(p.step(Inputs(0, True, True, False)).inputs["IN2"])
        self.assertTrue(p.step(Inputs(1, True, True, True)).inputs["IN4"])
        dose = p.step(Inputs(270, True, True, False))
        self.assertTrue(dose.lead_latch)
        self.assertEqual(dose.timer_phase, "dose")
        rest = p.step(Inputs(271, True, True, False))
        self.assertTrue(rest.inputs["IN2"])
        self.assertFalse(rest.inputs["IN3"])
        self.assertFalse(rest.inputs["IN4"])
        self.assertEqual(rest.timer_phase, "rest")
        self.assertTrue(p.step(Inputs(3601, True, True, False)).inputs["IN5"])
        self.assertEqual(p.step(Inputs(3610, True, False, False)).timer_phase, "unpowered")

    def test_lag_overlap_and_latched_alarm_silence(self):
        p = self.panel()
        up = p.step(Inputs(0, True, True, True, True, True))
        self.assertTrue(up.inputs["IN4"] and up.inputs["IN5"])
        self.assertTrue(up.local_alarms["horn"])
        rest = p.step(Inputs(270, True, True, False, True, True, silence=True))
        self.assertTrue(rest.inputs["IN1"])
        self.assertFalse(rest.inputs["IN3"])
        self.assertEqual(sum(rest.inputs[key] for key in ("IN4", "IN5")), 1)
        self.assertFalse(rest.local_alarms["horn"])
        falling = p.step(Inputs(300, True, True, False))
        self.assertFalse(falling.inputs["IN7"])
        self.assertTrue(falling.local_alarms["high_lamp"])
        self.assertFalse(
            p.step(Inputs(301, True, True, False, reset=True)).local_alarms["high_lamp"]
        )

    def test_ir3_loss_of_actuation_leaves_lag_and_manual(self):
        p = self.panel(selected=1)
        fault = Fault("IR3", FaultMode.NO_ACTUATION)
        lead = p.step(Inputs(0, True, True, True), fault)
        self.assertFalse(lead.inputs["IN2"])
        self.assertFalse(lead.inputs["IN3"])
        lag = p.step(Inputs(10, True, True, True, True), fault)
        self.assertTrue(lag.inputs["IN1"])
        self.assertTrue(lag.inputs["IN4"])
        manual = p.step(Inputs(11, True, True, True, modes=(Mode.OFF, Mode.MAN)), fault)
        self.assertTrue(manual.inputs["IN5"])
        self.assertFalse(manual.inputs["IN7"])

    def test_ir4_contact_closed_can_leave_permission_during_low_level(self):
        dry = Inputs(0, False, False, False, modes=(Mode.MAN, Mode.OFF))
        healthy = self.panel().step(dry)
        self.assertFalse(healthy.inputs["IN8"])
        self.assertFalse(healthy.inputs["IN4"])
        self.assertTrue(healthy.local_alarms["low_lamp"])
        failed = self.panel().step(dry, Fault("IR4", FaultMode.NC_CLOSED))
        self.assertTrue(failed.inputs["IN8"])
        self.assertTrue(failed.inputs["IN4"])
        self.assertTrue(failed.local_alarms["low_lamp"])

    def test_ir4_loss_of_actuation_can_hide_loss_of_low_level_alarm(self):
        dry = Inputs(0, False, False, False, modes=(Mode.MAN, Mode.OFF))
        failed = self.panel().step(dry, Fault("IR4", FaultMode.NO_ACTUATION))
        self.assertTrue(failed.inputs["IN8"])
        self.assertTrue(failed.inputs["IN4"])
        self.assertFalse(failed.inputs["IN7"])
        self.assertFalse(failed.local_alarms["low_lamp"])

    def test_uncertain_abnormal_input_combinations_are_marked(self):
        state = self.panel().step(Inputs(0, True, False, True, True))
        self.assertEqual(len(state.uncertainties), 2)

    def test_reviewed_index_and_monitor_follow_the_same_fault_trace(self):
        import json
        from tools.electrical.lakeside_report import RESULT

        report = json.loads(RESULT.read_text(encoding="utf-8"))
        identity = "IR4.no-actuation"
        name = "manual.lead1"
        case = report["scenarios"][name]
        dry = next(
            row for row in case["faults"][identity]["states"] if row["event"] == "redundant_off"
        )
        self.assertTrue(dry["inputs"]["IN8"])
        self.assertFalse(dry["local_alarms"]["low_lamp"])
        self.assertIn("redundant_off", report["reverse_index"]["IN8.on"][identity][name])
        self.assertIn("redundant_off", report["reverse_index"]["low_lamp.off"][identity][name])
        # The ten-second alarm is observable but shorter than the household wait.
        transitions = case["healthy"]["monitor_transitions"]
        self.assertEqual(
            [row["second"] for row in transitions if "panel_alarm" in row["alarms"]],
            [22, 26],
        )
        self.assertNotIn("panel_alarm", transitions[-1]["alarms"])
        self.assertEqual(transitions[-1]["second"], 31)
        self.assertFalse(any(row["queued"] for row in transitions))
        self.assertFalse(
            any(
                "panel_alarm" in row["alarms"]
                for row in case["faults"][identity]["monitor_transitions"]
            )
        )

    def test_simulator_agrees_with_reviewed_lakeside_normal_pickoffs(self):
        from targets.simulator.physical_system import TankPanel
        from targets.simulator.virtual_system import defaults
        from tools.electrical.lakeside_report import PICKOFFS

        sim = TankPanel(defaults(), "lake")
        panel = self.panel()
        for event in (
            Inputs(0, True, False, False),
            Inputs(10, True, True, False),
            Inputs(20, True, True, True),
            Inputs(30, True, True, True, True),
            Inputs(40, True, True, True, True, True),
            Inputs(290, True, True, False, True),
            Inputs(300, True, True, False),
            Inputs(3620, True, True, False),
            Inputs(3621, True, False, False),
            Inputs(3622, False, False, False),
            Inputs(3623, True, False, False, True),
        ):
            sim.float_faults = dict(
                zip(
                    ("ro", "stop", "lead", "lag", "high"),
                    (
                        event.redundant_off_wet,
                        event.stop_wet,
                        event.lead_wet,
                        event.lag_wet,
                        event.high_wet,
                    ),
                    strict=True,
                )
            )
            sim.evaluate(event.second)
            analyzed = panel.step(event).inputs
            with self.subTest(second=event.second):
                self.assertEqual(
                    {name: analyzed[net] for net, name in PICKOFFS.items()}, sim.inputs()
                )

    def test_installed_r1_bridge_faults_and_simulator_pickoffs(self):
        from core.lakeside_r1 import R1Plug
        from targets.simulator.physical_system import TankPanel
        from targets.simulator.virtual_system import defaults
        from tools.electrical.lakeside_report import PICKOFFS

        event = Inputs(0, True, True, True, True, True)
        for plug in R1Plug:
            with self.subTest(plug=plug):
                fault = None if plug == R1Plug.INSTALLED else Fault("R1", plug)
                state = self.panel().step(event, fault)
                self.assertTrue(state.inputs["IN6"])
                self.assertEqual("R1:1-3" in state.closed_contacts, plug.closes((1, 3)))
                self.assertEqual(state.inputs["IN8"], plug.closes((6, 8)))
                self.assertEqual(state.inputs["IN0"], plug.closes((6, 8)))
                sim = TankPanel(defaults(), "lake")
                sim.r1_plug = plug
                sim.float_faults = dict.fromkeys(("ro", "stop", "lead", "lag", "high"), True)
                sim.evaluate(0)
                self.assertEqual(
                    sim.inputs(), {name: state.inputs[net] for net, name in PICKOFFS.items()}
                )

    def test_open_r1_feed_preserves_previously_latched_alarm_lamp(self):
        from core.lakeside_r1 import R1Plug

        panel = self.panel()
        self.assertTrue(
            panel.step(Inputs(0, True, True, True, True, True)).local_alarms["high_lamp"]
        )
        state = panel.step(Inputs(1, True, True, True, True, True), Fault("R1", R1Plug.OPEN_68))
        self.assertTrue(state.local_alarms["high_lamp"])
        self.assertFalse(state.local_alarms["horn"])
        self.assertFalse(state.inputs["IN0"])
