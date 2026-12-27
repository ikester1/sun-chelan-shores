"""Advice decisions remain independent of sentence wording and delivery formatting."""

import unittest
from unittest.mock import patch

from core.homeowner_status import (
    homeowner_advice,
    homeowner_message,
    high_water_advice,
    HIGH_RECOVERING,
)
from core.sms_text import alarm_message


class HomeownerAdviceTests(unittest.TestCase):
    # Supply ordinary fresh standalone observations without an engine or live files.
    def state(self, **changes):
        return {
            "inputs": {
                "control_power_ok": True,
                "auto_supply": True,
                "high_water": False,
                "s2_request": False,
            },
            "pending_problems": ["checking"],
            "quality": "good",
            "input_age_seconds": 0,
            "alarms": {},
            **changes,
        }

    # The action/reason is chosen from inputs even if the formatter's wording changes.
    def test_high_water_decision_does_not_read_formatted_text(self):
        state = self.state(
            alarms={"high_water": {}}, high_water_condition={"active": False, "relief": True}
        )
        with patch("core.homeowner_status.high_water_reminder", return_value="Different words"):
            self.assertEqual(homeowner_advice(state), "essential")
            self.assertEqual(homeowner_message(state), HIGH_RECOVERING)
        self.assertEqual(high_water_advice(state, verified=False), "stop")
        state["high_water_condition"]["active"] = True
        self.assertEqual(homeowner_advice(state), "stop")

    # Supply recovery must not infer restrictions from a rendered prefix or sentence.
    def test_supply_recovery_uses_advice_reason(self):
        state = self.state(alarms={"float_sequence": {}})
        with patch(
            "core.homeowner_status.advice_text", return_value="Septic readings look normal."
        ):
            self.assertEqual(homeowner_advice(state), "septic")
            self.assertEqual(
                alarm_message("automatic_supply_failure", "clear", state=state),
                "Please keep limiting water use. The pumps can start automatically again. Please arrange for a plumber to check the septic system.",
            )

    # Equivalent monitor-health replies retain one delivery identity through state transitions.
    def test_equivalent_monitor_advice_keeps_same_identity(self):
        storage = self.state(storage_recovery=True)
        readings = self.state(alarms={"input_communication_failure": {}})
        self.assertEqual(homeowner_advice(storage), homeowner_advice(readings))
        self.assertEqual(homeowner_message(storage), homeowner_message(readings))

    # A current urgent peer condition still overrides a local falling threshold.
    def test_paired_high_water_priority_unchanged(self):
        local = self.state(
            alarms={"high_water": {}},
            high_water_condition={"active": False, "relief": True},
            generated_at=1000,
            operational_monotonic=100,
        )
        peer = self.state(
            alarms={"high_water": {}}, high_water_condition={"active": True}, generated_at=1000
        )
        local["station_link"] = {
            "enabled": True,
            "active": True,
            "remote": {"status": peer, "received_mono": 100},
        }
        self.assertEqual(homeowner_advice(local), "stop")
        peer["high_water_condition"].update(active=False, relief=True)
        self.assertEqual(homeowner_advice(local), "essential")
        peer["input_age_seconds"] = 301
        self.assertEqual(homeowner_advice(local), "stop")
