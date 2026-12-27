"""Cross-interface evidence/advice contracts using private engines and ordinary observations."""

import copy
from unittest.mock import patch
from core import sms_text
from tests.delivery_fixture import StandaloneDelivery


class WebStatusParityTests(StandaloneDelivery):
    # Start the controller with a valid local observation for both interfaces.
    def setUp(self):
        super().setUp()
        self.control = self.controller()
        self.e.control = self.control
        self.e.step({"ok": True, "inputs": self.normal})

    # Render each interface from identical completed-request evidence at both panel profiles.
    def test_common_assessment_for_normal_lag_power_missing_and_inspection(self):
        for sand in (False, True):
            for mode in (
                "normal",
                "lag",
                "power",
                "power_conflict",
                "missing",
                "inspection",
                "recovery",
            ):
                with self.subTest(sand=sand, mode=mode):
                    state = self.e.snapshot()
                    state["panel_profile"] = "sand_filter" if sand else "lakeside"
                    state["inputs"].update(
                        s2_request=False, control_power_ok=True, auto_supply=True
                    )
                    state["alarms"] = {}
                    if sand:
                        state["inputs"].update(
                            stop_supply=True, redundant_off_float=True, lag_output=False
                        )
                    if mode == "lag":
                        state["inputs"]["lag_output" if sand else "s2_request"] = True
                        state["alarms"] = {"lag_float": {}}
                    if mode in ("power", "power_conflict"):
                        state["inputs"].update(
                            control_power_ok=False, auto_supply=mode == "power_conflict"
                        )
                        state["alarms"] = {"control_power_failure": {}}
                    if mode == "missing":
                        state["quality"] = "unknown"
                    if mode == "inspection":
                        state["monitor_mode"] = "TEST"
                    if mode == "recovery":
                        state["alarms"] = {"high_water": {}}
                        state["high_water_condition"] = {"active": False}
                    self.e.homeowner.web_result = {
                        "sequence": self.e.sample_sequence - 1,
                        "remote": None,
                        "brief": False,
                        "weekly": False,
                        "at": 0,
                    }
                    with patch.object(self.e, "snapshot", return_value=state):
                        web = self.control.visitor("visitor_state")
                        service = self.control.handle("state")
                        expected = sms_text.status_report(state, refreshed=(True, True))
                        self.assertEqual(web["status"], expected)
                        self.assertEqual(service["status_text"], expected)
                        self.assertEqual(
                            web["status_result"]["advice"], service["status_result"]["advice"]
                        )
                        self.assertEqual(
                            web["status_result"]["summary"],
                            sms_text.POWER_CONFLICT
                            if mode == "power_conflict"
                            else sms_text.advice_text(web["status_result"]["advice"], state),
                        )

    # Web and SMS coalesce one peer exchange; cached contact cannot answer a new request.
    def test_missing_peer_matches_sms_and_polling_never_restarts_exchange(self):
        link = self.e.station_link
        link.enabled = True
        link.service = "enabled"
        link.number = "+12065550181"
        link.name = "Ridge Filter"
        peer = copy.deepcopy(self.e.snapshot())
        peer.pop("station_link", None)
        link.remote = {"status": peer, "received_mono": 0, "sysinfo": {}}
        with patch.object(link, "start", return_value=False) as start:
            checking = self.e.homeowner.request_web()
            self.e.homeowner.request(self.phones[0])
            self.assertTrue(checking["checking"])
            for _ in range(5):
                self.control.visitor("visitor_state")
            self.assertEqual(
                start.call_count, 2
            )  # One failed start for each explicit request, no read-side attempts.
            self.clock.t = 30
            self.e.step({"ok": True, "inputs": self.normal})
            web = self.control.visitor("visitor_state")
            reply = next(r["message"] for r in reversed(self.e.outbox) if "_prepare" in r)
            self.assertEqual(web["status"], reply.partition("\n")[2])
            self.assertIn("No reply to this STATUS request.", web["status"])
            self.assertNotIn("Cellular link between the monitors is OK.", web["status"])
            self.assertIn(link.name, web["status"])
            count = len(self.e.outbox)
            for _ in range(10):
                self.control.visitor("visitor_state")
            self.assertEqual(len(self.e.outbox), count)
            self.assertEqual(start.call_count, 2)

    # A completed web check has no private subscriber, weekly broadcast or progress-text side effect.
    def test_local_web_request_is_bounded_and_never_sends_sms(self):
        before = len(self.e.outbox)
        self.e.homeowner.request_web()
        for _ in range(110):
            self.e.homeowner.request_web()
        self.assertEqual(len(self.e.homeowner.pending), 1)
        self.clock.t = 1
        self.e.step({"ok": True, "inputs": self.normal})
        self.assertFalse(self.e.homeowner.web_status()["checking"])
        self.assertEqual(len(self.e.outbox), before)
        self.assertEqual(self.e.homeowner.pending, {})

    # Repeated browser clicks share an active probe; a finished check has no extra cooldown.
    def test_link_check_reuses_active_probe_and_can_restart_immediately(self):
        link = self.e.station_link
        link.enabled = True
        link.number = "+12065550181"
        with patch.object(link, "ping", wraps=link.ping) as ping:
            first = self.control.visitor("visitor_ping")
            self.assertIn("Checking", first["message"])
            run = link.ping_runs["web"]
            queued = len(self.e.outbox)
            for _ in range(3):
                self.assertIn("in progress", self.control.visitor("visitor_ping")["message"])
                self.assertIs(link.ping_runs["web"], run)
            self.assertEqual(len(self.e.outbox), queued)
            self.assertEqual(ping.call_count, 1)
            link.finish_ping(run)
            self.assertIn("Checking", self.control.visitor("visitor_ping")["message"])
            self.assertEqual(ping.call_count, 2)
            self.assertIsNot(link.ping_runs["web"], run)
            self.assertIsNone(link.last_ping_result)

    # A new urgent condition takes precedence even when no partner has answered yet.
    def test_urgent_warning_never_waits_for_web_deadline(self):
        self.e.step({"ok": True, "inputs": self.high})
        web = self.e.homeowner.request_web()
        self.assertFalse(web["checking"])
        self.assertTrue(web["text"].startswith("STOP WATER USE"))

    # No saved status file may override the current common result in the service overview.
    def test_service_ignores_old_status_file(self):
        self.e.status_path.write_text("Obsolete reassurance")
        self.e.homeowner.request_web()
        self.clock.t = 1
        self.e.step({"ok": True, "inputs": self.normal})
        self.assertEqual(
            self.control.handle("state")["status_text"],
            self.control.visitor("visitor_state")["status"],
        )
        self.assertNotIn("Obsolete", self.control.handle("state")["status_text"])

    # Simultaneous browser and phone requests share a real protocol transfer, not two copies.
    def test_web_and_sms_share_one_transfer(self):
        link = self.e.station_link
        link.enabled = True
        link.service = "enabled"
        link.number = "+12065550181"
        with patch.object(link, "start", wraps=link.start) as start:
            self.e.homeowner.request_web()
            self.e.homeowner.request(self.phones[0])
            self.e.homeowner.request_web()
            self.assertEqual(start.call_count, 1)
            self.assertEqual(len(link.pending), 1)
            transfer = link.pending[self.e.homeowner.transfer]
            self.assertEqual(transfer["deadline"], 30)
            self.assertTrue(transfer["homeowner"])

    # Entering service settings before a STATUS check cannot hide a known urgent warning.
    def test_known_warning_is_visible_before_the_first_web_request(self):
        self.e.step({"ok": True, "inputs": self.high})
        result = self.control.handle("state")["status_result"]
        self.assertTrue(result["attention"])
        self.assertTrue(result["text"].startswith("Please stop all water use now."))
        self.assertFalse(result["requested"])
        self.assertEqual(self.e.homeowner.pending, {})
