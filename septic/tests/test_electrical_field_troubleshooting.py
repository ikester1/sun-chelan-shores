"""Regression checks for the printed scenario and measurement contracts."""

from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace
import unittest

from tools.field_troubleshooting import (
    equipment_name,
    events,
    guide_case_ids,
    inputs,
    observation,
    source_digests,
    terminal,
    tomllib,
)


class EquipmentNameTest(unittest.TestCase):
    def test_schematic_value_reference_and_optional_part(self):
        fields = {
            "Reference": "TDR1",
            "Value": "Repeat-cycle timer",
            "MFR": "Macromatic",
            "MFN": "TR-6512U",
        }
        drawing = SimpleNamespace(instance_fields={"timer": fields})
        entry = {"reference": "TDR1"}
        self.assertEqual(equipment_name(drawing, entry), ("Repeat-cycle timer (TDR1)", ""))
        entry["show_part"] = True
        self.assertEqual(
            equipment_name(drawing, entry), ("Repeat-cycle timer (TDR1)", "Macromatic TR-6512U")
        )
        fields["Value"] = "Macromatic TR-6512U"
        self.assertEqual(equipment_name(drawing, entry), ("Macromatic TR-6512U (TDR1)", ""))
        fields["Value"] = ""
        self.assertEqual(equipment_name(drawing, entry), ("TDR1", "Macromatic TR-6512U"))
        self.assertEqual(equipment_name(drawing, {"title": "Alarm relays"}), ("Alarm relays", ""))


class TimelineTest(unittest.TestCase):
    def test_events_preserve_unedited_conditions(self):
        timeline = events(
            [
                {
                    "second": 0,
                    "name": "start",
                    "redundant_off_wet": True,
                    "stop_wet": True,
                    "lead_wet": False,
                    "modes": ["AUTO", "OFF"],
                    "lock": 1,
                },
                {"second": 10, "name": "lead", "lead_wet": True},
            ]
        )
        self.assertEqual(timeline[10][1], replace(timeline[0][1], second=10, lead_wet=True))

    def test_bad_edits_fail_explicitly(self):
        base = {
            "second": 0,
            "name": "standby",
            "redundant_off_wet": True,
            "stop_wet": False,
            "lead_wet": False,
        }
        with self.assertRaisesRegex(ValueError, "unknown fields"):
            events([dict(base, lead_lamp=True)])
        with self.assertRaisesRegex(ValueError, "event second"):
            events([base, dict(base, name="duplicates time")])
        with self.assertRaisesRegex(ValueError, "must be true or false"):
            events([dict(base, lead_wet="true")])


@unittest.skipIf(tomllib is None, "field scenarios require Python 3.11+ or tomli")
class ScenarioTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.guide, cls.equipment, cls.cases = inputs()

    def test_panel_guides_have_distinct_sources_and_reject_a_wrong_panel_case(self):
        for station, guide in self.guide.items():
            cases = [self.cases[key] for key in guide["cases"]]
            self.assertTrue(all(case.data["station"] == station for case in cases))
            sources = source_digests(cases)
            for case in self.cases.values():
                path = f"docs/sources/field-troubleshooting/{case.identifier}.md"
                self.assertEqual(path in sources, case.identifier in guide["cases"])

        swapped = deepcopy(self.guide)
        sand_case = swapped["sandfilter"]["cases"].pop()
        swapped["lakeside"]["cases"].append(sand_case)
        with self.assertRaisesRegex(ValueError, "lakeside must list its own cases"):
            guide_case_ids({"guides": swapped}, set(self.cases))

    def test_timed_rest_retains_lakeside_demand(self):
        case = self.cases["LK-LEAD-NO-RUN"]
        self.assertEqual(case.trials["normal"]["rest"]["signals"]["timer"], "rest")
        self.assertTrue(case.trials["normal"]["rest"]["signals"]["IN2"])
        self.assertFalse(case.trials["normal"]["rest"]["signals"]["IN3"])
        self.assertTrue(case.trials["normal"]["next dose"]["signals"]["IN5"])

    def test_lakeside_removed_plug_differs_from_one_open_bridge(self):
        case = self.cases["LK-R1-FEED"]
        for trial in ("normal", "removed", "bridge_open", "spare_bridge_open"):
            state = case.trials[trial]["demand"]
            self.assertTrue(state["signals"]["IN6"])
            self.assertEqual(state["signals"]["IN8"], trial in ("normal", "spare_bridge_open"))
            self.assertEqual(
                observation(state, "contact:R1:1-3", case.drawing),
                trial in ("normal", "bridge_open"),
            )
            self.assertEqual(
                observation(state, "contact:R1:6-8", case.drawing),
                trial in ("normal", "spare_bridge_open"),
            )

    def test_sand_filter_distinguishes_run_signal_from_motor_path(self):
        case = self.cases["SF-RUN-NO-FLOW"]
        state = case.trials["starter_open"]["pump 1 called"]
        self.assertFalse(state["signals"]["IN6"])
        self.assertTrue(case.trials["aux_open"]["pump 1 called"]["signals"]["IN6"])
        self.assertFalse(state["signals"]["MS1.permissive"])

    def test_sand_filter_stop_load_side_uses_accessible_relay_terminal(self):
        case = self.cases["SF-AUTO-NO-PERMISSION"]
        self.assertEqual(terminal(case.drawing, "R3:6"), terminal(case.drawing, "F4:1"))
        state = case.trials["stop_switch"]["demand"]
        self.assertTrue(observation(state, "line:R1:8", case.drawing))
        self.assertFalse(observation(state, "line:R3:6", case.drawing))
