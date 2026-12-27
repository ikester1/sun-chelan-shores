"""The drawn control feed powers each Sand Filter current indication independently."""

from unittest import TestCase

from tools import build_service_set
from tools.electrical.connectivity import read
from tools.electrical.sandfilter import Inputs, SandFault, SandPanel
from tools.electrical.sandfilter_report import ROOT


class SandFilterCurrentSwitches(TestCase):
    def test_stuck_contact_follows_control_supply_with_motor_path_open(self) -> None:
        """A stuck switch can hide a failed start and remain on after the request."""
        drawing = read(ROOT / build_service_set.SANDFILTER)
        for index, signal in enumerate(("IN6", "IN7")):
            panel = SandPanel(drawing, 540, 3600, 1620, 240, selected=index)
            fault = SandFault(f"CS{index + 1}:A-B", "closed")
            for t, (call, power) in enumerate(
                ((False, True), (True, True), (False, True), (False, False), (False, True))
            ):
                with self.subTest(signal=signal, second=t):
                    inputs = Inputs(t, True, call, call, control_power=power)
                    state = panel.step(inputs, fault, starters=(False, False))
                    self.assertEqual(f"M{index + 1}" in state["coils"], call)
                    for channel in ("IN6", "IN7"):
                        self.assertEqual(state["pickoffs"][channel], power and channel == signal)
