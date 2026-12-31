"""IN8 power-path evidence, quiet normal service and conservative warning recovery."""

import copy
from core.configuration import load
from tests.observations import SettledEngine
from core.homeowner_status import homeowner_message, RECOVERED
from core.configuration import release_reader
from tests.delivery_fixture import SandFilterDelivery
from tests.observations import hold_inputs, sand


class AutoSupplyTests(SandFilterDelivery):
    # Nine real inputs fit the same native 16-channel read and keep TEST on the router.
    def test_native_IN8_mapping_and_required_reading(self):
        c = load("targets/advantech/config.json")
        profile = release_reader({**c, "panel_profile": "sand_filter"})
        self.assertEqual(profile["mapping"]["auto_supply"], {"offset": 8})
        self.assertEqual(profile["count"], 16)
        self.assertNotIn("test_mode", profile["mapping"])
        x = sand()
        del x["inputs"]["auto_supply"]
        self.e.step(x)
        self.assertEqual(self.e.s["quality"], "unknown")
        self.assertNotIn("Septic readings look normal", homeowner_message(self.e.snapshot()))

    # Natural supply changes below Redundant Off generate only the existing low-water warning.
    def test_normal_and_intentional_low_water_supply_changes(self):
        hold_inputs(self.step, range(10))
        self.assertEqual(self.log, [])
        hold_inputs(self.step, range(10, 41), redundant_off_float=False, auto_supply=False)
        self.assertNotIn("automatic_supply_failure", self.e.s["alarms"])
        self.assertEqual(self.log, [])
        self.step(41, redundant_off_float=False, auto_supply=False)
        self.assertEqual(len(self.log), 1)
        self.assertIn("septic tank level is unusually low", self.log[0])

    # Reuse the existing five-second response grace; a short glitch sends nothing.
    def test_transient_loss_is_quiet_and_status_not_healthy(self):
        self.step(0)
        self.step(1, auto_supply=False)
        self.assertNotIn("Septic readings look normal", homeowner_message(self.e.snapshot()))
        hold_inputs(self.step, range(2, 5), auto_supply=False)
        self.step(5)
        self.assertEqual(self.log, [])

    # Detect a lost permission path before high water, then close only its own warning.
    def test_fault_warning_and_recovery(self):
        hold_inputs(self.step, range(35), auto_supply=False)
        self.assertFalse(self.log)
        self.step(35, auto_supply=False)
        self.assertIn("automatic_supply_failure", self.e.s["alarms"])
        self.assertEqual(len(self.log), 1)
        self.assertIn("The pumps could not start automatically", self.log[0])
        self.assertIn("Please limit water use", homeowner_message(self.e.snapshot()))
        hold_inputs(self.step, range(36, 396))
        self.assertEqual(len(self.log), 1)
        self.step(396)
        self.assertEqual(len(self.log), 2)
        self.assertEqual(
            self.log[-1],
            "The pumps can start automatically again. You can use water normally unless a plumber has told you otherwise.",
        )
        self.assertEqual(homeowner_message(self.e.snapshot()), "Septic readings look normal.")

    # Repeated outages are one incident until a full uninterrupted recovery interval.
    def test_flapping_supply_is_one_warning_and_one_recovery(self):
        for t in range(487):
            self.step(t, auto_supply=not (10 <= t < 130 and (t - 10) % 10 < 6))
            if 15 <= t < 426:
                self.assertIn("automatic_supply_failure", self.e.s["alarms"])
        self.assertEqual(len(self.log), 2)
        self.assertNotIn("automatic_supply_failure", self.e.s["alarms"])
        self.assertNotIn("automatic_supply_recovery", self.e.pending_rules)

    # Gaps, stalled polling and restarts never count unobserved healthy time.
    def test_supply_recovery_restarts_after_gap_stall_and_reboot(self):
        hold_inputs(self.step, range(7), auto_supply=False)
        hold_inputs(self.step, range(7, 100))
        self.clock.t = 100
        self.e.step({"ok": False, "error": "gap"})
        hold_inputs(self.step, range(101, 200))
        self.step(250)  # Successful read after a long stall starts another wait.
        hold_inputs(self.step, range(251, 300))
        self.e = SettledEngine(copy.deepcopy(self.c), clock=self.clock)
        hold_inputs(self.step, range(300, 600))
        self.assertEqual(len(self.log), 1)
        hold_inputs(self.step, range(600, 661))
        self.assertEqual(len(self.log), 2)

    # Inspection discards partially qualified recovery without ending the incident.
    def test_inspection_restarts_supply_recovery(self):
        hold_inputs(self.step, range(7), auto_supply=False)
        hold_inputs(self.step, range(7, 100))
        self.e.pause_observations("TEST")
        self.e.s["monitor_mode"] = None
        hold_inputs(self.step, range(200, 500))
        self.assertEqual(len(self.log), 1)
        hold_inputs(self.step, range(500, 561))
        self.assertEqual(len(self.log), 2)

    # Fully qualified recovery permits a later independent incident to notify normally.
    def test_separate_supply_failures_still_notify(self):
        for t in range(775):
            self.step(t, auto_supply=not (0 <= t < 7 or 400 <= t < 407))
        self.assertEqual(len(self.log), 4)

    # Wall-clock corrections do not shorten the elapsed-time qualification.
    def test_supply_recovery_ignores_wall_clock_changes(self):
        hold_inputs(self.step, range(7), auto_supply=False)
        for t in range(7, 307):
            if t == 100:
                self.clock.origin += 86400
            if t == 200:
                self.clock.origin -= 172800
            self.step(t)
        self.assertEqual(len(self.log), 1)
        hold_inputs(self.step, range(307, 368))
        self.assertEqual(len(self.log), 2)

    # Control power is independently required even if IN8 falsely remains high.
    def test_lost_control_power_restarts_supply_recovery(self):
        hold_inputs(self.step, range(7), auto_supply=False)
        hold_inputs(self.step, range(7, 50))
        self.step(50, control_power_ok=False)
        hold_inputs(self.step, range(51, 351))
        self.assertIn("automatic_supply_failure", self.e.s["alarms"])
        self.step(351)
        self.assertNotIn("automatic_supply_failure", self.e.s["alarms"])

    # Ending one warning cannot announce normal use while another water warning remains.
    def test_other_warning_keeps_water_use_advice(self):
        hold_inputs(self.step, range(7), auto_supply=False)
        hold_inputs(self.step, range(7, 368), redundant_off_float=False, auto_supply=True)
        self.assertEqual(
            self.log[-1],
            "Please keep limiting water use. The pumps can start automatically again. Please arrange for a plumber to check the septic system.",
        )
        self.assertNotIn("automatic_supply_failure", self.e.s["alarms"])
        self.assertIn("redundant_off_low_level", self.e.s["alarms"])

    # Main power loss is already explained by the existing power warning, not another new initial warning.
    def test_main_power_loss_does_not_raise_another_supply_fault(self):
        hold_inputs(
            self.step,
            range(31),
            control_power_ok=False,
            redundant_off_float=False,
            auto_supply=False,
        )
        self.assertNotIn("automatic_supply_failure", self.e.s["alarms"])
        self.assertEqual(len(self.log), 1)
        self.assertIn("LIMIT WATER USE", self.log[0])
        self.assertIn(
            "Sand Filter has lost power. The pumps will not run until power returns.",
            self.log[0],
        )

    # High water covers the control fault; dead feed cannot masquerade as below-Lag recovery.
    def test_high_water_suppresses_extra_warning_and_blocks_recovery(self):
        self.step(0, high_water=True, stop_supply=True, lead_request=True, lag_output=True)
        hold_inputs(self.step, range(1, 402), auto_supply=False)
        self.assertIn("high_water", self.e.s["alarms"])
        self.assertIn("automatic_supply_failure", self.e.s["alarms"])
        self.assertEqual(len(self.log), 1)
        self.assertTrue(self.log[0].startswith("STOP WATER USE"))
        self.assertIn("stop all water use", homeowner_message(self.e.snapshot()))
        self.assertNotIn(RECOVERED, self.log)
        hold_inputs(self.step, range(402, 703), stop_supply=True, lead_request=True)
        self.assertIn("high_water", self.e.s["alarms"])
        hold_inputs(self.step, range(703, 1064))
        self.assertNotIn("high_water", self.e.s["alarms"])
        self.assertEqual(self.log[-1], RECOVERED)

    # Below Stop remains valid below-Lag evidence while upstream permission is positively present.
    def test_below_stop_recovery_uses_positive_upstream_feed(self):
        self.step(0, high_water=True, stop_supply=True, lead_request=True, lag_output=True)
        hold_inputs(
            self.step, range(1, 362), stop_supply=False, lead_request=False, lag_output=False
        )
        self.assertEqual(self.log[-1], RECOVERED)

    # Missing readings and restart never credit unobserved time toward the five-minute wait.
    def test_gap_and_restart_reset_recovery_wait(self):
        self.step(0, high_water=True, stop_supply=True, lead_request=True, lag_output=True)
        hold_inputs(self.step, range(1, 200))
        self.clock.t = 200
        self.e.step({"ok": False, "error": "gap"})
        hold_inputs(self.step, range(201, 400))
        self.e = SettledEngine(copy.deepcopy(self.c), clock=self.clock)
        hold_inputs(self.step, range(400, 700))
        self.assertIn("high_water", self.e.s["alarms"])
        hold_inputs(self.step, range(700, 761))
        self.assertNotIn("high_water", self.e.s["alarms"])
        self.assertEqual(self.log.count(RECOVERED), 1)

    # A known pumping-demand warning cannot clear merely because its signal supply disappeared.
    def test_supply_failure_keeps_demand_warning_unresolved(self):
        self.step(0, stop_supply=True, lead_request=True)
        self.e.alarm("dose_activity_missing", True, self.clock.time())
        self.e.alarm("pumping_recovery", True, self.clock.time())
        hold_inputs(self.step, range(1, 8), auto_supply=False)
        self.assertIn("pump_response_mismatch", self.e.s["alarms"])
        self.assertIn("pumping_recovery", self.e.s["alarms"])
        self.assertFalse(any("request ended" in m or "no longer detected" in m for m in self.log))

    # Reboot persistence retains one confirmed supply-warning episode instead of an initial-text burst.
    def test_reboots_keep_one_supply_episode(self):
        hold_inputs(self.step, range(37), auto_supply=False)
        for t in range(37, 47):
            self.e = SettledEngine(copy.deepcopy(self.c), clock=self.clock)
            self.step(t, auto_supply=False)
        self.assertEqual(len(self.log), 1)

    # The ninth signal is the first bit of the second Modbus input byte.
    def test_IN8_decodes_without_aliasing_the_existing_eight_inputs(self):
        from core.modbus import decode

        c = load("targets/advantech/config.json")
        profile = release_reader({**c, "panel_profile": "sand_filter"})
        reader = {**c["reader"], "mapping": profile["mapping"], "count": profile["count"]}
        x = decode(reader, bytes([2, 2, 0, 1]))["inputs"]
        self.assertTrue(x.pop("auto_supply"))
        self.assertFalse(any(x.values()))

    # Source-rendered supply advice survives the relay without remote wording reconstruction.
    def test_supply_warning_literal_protocol(self):
        from core import inter_monitor_protocol as protocol
        from core.sms_text import alarm_message

        hold_inputs(self.step, range(7), auto_supply=False)
        message = alarm_message("automatic_supply_failure", "raise")
        payload = {
            "kind": "event",
            "text": message,
            "audience": "subscribers",
            "critical": False,
            "notice_key": "water",
            "order": [1, 1],
            "generated_at": self.e.clock.time(),
        }
        decoded = protocol.unpack("C", protocol.pack(payload))
        self.assertIn("The pumps could not start automatically", decoded["text"])
        self.assertNotIn("status", decoded)
