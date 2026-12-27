"""The simulator's panel model matches the KiCad-derived model in every reviewed scenario.

The simulator keeps its own fast panel model; the drawing governs connections.
Each scenario the electrical analyses review is replayed second by second
through both models, from either starting lead pump, and every monitored
pickoff must agree. The only allowed difference is which pump runs after a
control power loss, which the KiCad model marks as unverified until the
hardware checklist settles it.
"""

from dataclasses import replace
import unittest

from tools import build_service_set
from tools.electrical import lakeside, lakeside_report, sandfilter, sandfilter_report
from tools.electrical.connectivity import read
from targets.simulator.physical_system import TankPanel
from targets.simulator.virtual_system import defaults

MODES = {"AUTO": "auto", "MAN": "hand", "OFF": "off"}
SELECTION_AFTER_LOSS = "Alternator selection after supply loss requires field verification"


def drive(sim, event):
    sim.float_faults = {
        "ro": event.redundant_off_wet,
        "stop": event.stop_wet,
        "lead": event.lead_wet,
        "lag": event.lag_wet,
        "high": event.high_wet,
    }
    sim.powered = event.control_power
    sim.modes = [MODES[mode.value] for mode in event.modes]
    lock = getattr(event, "lock", None)
    sim.alternator_mode = "ALTERNATE" if lock is None else "AB"[lock]
    sim.evaluate(event.second)
    return sim.inputs()


def seconds(timeline):
    at = {second: event for second, event in timeline}
    event = None
    for second in range(max(at) + 1):
        event = at.get(second, event)
        yield replace(event, second=second)


class SimulatorKicadParityTests(unittest.TestCase):
    def test_lakeside_scenarios(self):
        drawing = read(lakeside_report.ROOT / build_service_set.LAKESIDE)
        timing = build_service_set.operation_records()["lakeside"]
        on, period = int(timing["on"] * 60), int(timing["total"] * 60)
        settings = {**defaults(), "lake_on_seconds": on, "lake_off_seconds": period - on}
        for name, events in lakeside_report.sequences(on, period).items():
            for selected in (0, 1):
                panel = lakeside.LakePanel(drawing, on, period, selected=selected)
                sim = TankPanel(settings, "lake")
                sim.selected = selected
                unverified = False
                for event in seconds((e.second, e) for _, e in events):
                    state = panel.step(event)
                    unverified = unverified or SELECTION_AFTER_LOSS in state.uncertainties
                    expected = {
                        signal: state.inputs[pickoff]
                        for pickoff, signal in lakeside_report.PICKOFFS.items()
                    }
                    actual = drive(sim, event)
                    if unverified:
                        for key in ("pump1_running", "pump2_running"):
                            expected.pop(key)
                            actual.pop(key)
                    with self.subTest(scenario=name, lead=selected + 1, second=event.second):
                        self.assertEqual(expected, actual)

    def test_sand_filter_scenarios(self):
        drawing = read(sandfilter_report.ROOT / build_service_set.SANDFILTER)
        on, period, delay, shot = sandfilter_report.timing()
        settings = {
            **defaults(),
            "sand_on_seconds": on,
            "sand_off_seconds": period - on,
            "sand_lag_delay_seconds": delay,
            "sand_lag_shot_seconds": shot,
        }
        for name, timeline in sandfilter_report.events(on, period, delay, shot).items():
            for selected in (0, 1):
                panel = sandfilter.SandPanel(drawing, on, period, delay, shot, selected=selected)
                sim = TankPanel(settings, "sand")
                sim.selected = selected
                for event in seconds((second, e) for second, _, e in timeline):
                    pickoffs = panel.step(event)["pickoffs"]
                    expected = {
                        signal: pickoffs[pickoff]
                        for pickoff, signal in sandfilter_report.PICKOFFS.items()
                    }
                    with self.subTest(scenario=name, lead=selected + 1, second=event.second):
                        self.assertEqual(expected, drive(sim, event))


if __name__ == "__main__":
    unittest.main()
