"""Names-only public web payloads and ordinary fixed-slot SMS LIST rendering."""

import copy
import json
import unittest
from core import sms_text
from tests.delivery_fixture import StandaloneDelivery


class SubscriberWebTests(StandaloneDelivery):
    # Allocate a real isolated engine; no requests touch the live installation.
    def setUp(self):
        super().setUp()
        self.control = self.controller()

    # A standalone monitor exposes its own number and keeps all subscriber numbers private.
    def test_standalone_api_exposes_only_own_monitor_phone_number(self):
        self.e.c["station_number"] = "+12065550180"
        payload = self.control.visitor("visitor_state")
        self.assertEqual(payload.pop("station_phone"), "(206) 555-0180")
        self.assertEqual(payload["partner_phone"], "")
        public = json.dumps(payload)
        from core.subscriptions import display_phone

        for number in self.phones + [self.e.c["station_number"], self.e.station_link.number]:
            if number:
                self.assertNotIn(number, public)
                self.assertNotIn(display_phone(number), public)
        self.assertNotIn("Phone:", public)
        self.e.c["station_number"] = ""
        self.assertEqual(self.control.visitor("visitor_state")["station_phone"], "")
        self.e.c["station_number"] = "+12065550180"
        self.assertTrue(payload["subscribers"])
        self.assertIsInstance(payload["subscribers"], str)
        private = self.control.handle("state")
        self.assertIn(self.phones[0], private["subscribers"])
        self.assertIn("Phone:", self.e.request_sysinfo())

    # Public web uses the SMS formatter without a texting identity or extra preference rules.
    def test_public_list_matches_sms_rows_and_recovery_notice(self):
        for recovery in (None, "Unreadable subscriber file"):
            self.e.subscriptions.recovery_error = recovery
            records = self.e.subscriptions.cached_records()
            expected = sms_text.subscriber_list_reply(
                sms_text.subscriber_list(self.e.subscriptions.name_issues(records), records, None),
                recovery,
            )
            self.assertEqual(self.control.visitor("visitor_state")["subscribers"], expected)
            self.assertNotIn("(you)", expected)


class SubscriberPresentationTests(unittest.TestCase):
    # Keep each name once, with the update marker in the same slot in both groups.
    def test_list_icon_order_and_all_flag_combinations(self):
        records = {
            "+12065550101": {"name": "Bill", "periodic_status": True, "administrator": True},
            "+12065550102": {"name": "Morgan", "periodic_status": True, "administrator": False},
            "+12065550103": {"name": "Pat", "periodic_status": False, "administrator": True},
            "+12065550104": {"name": "Chris", "periodic_status": False, "administrator": False},
        }
        before = copy.deepcopy(records)
        text = sms_text.subscriber_list({}, records, "+12065550101")
        self.assertEqual(
            text,
            "🕒 Weekly updates\n\n🕒 Morgan\n\u3000 Chris\n\nAdministrators\n🕒 Bill (you)\n\u3000 Pat",
        )
        self.assertEqual(
            sms_text.subscriber_list({}, {"1": records["+12065550102"]}, "1"),
            "🕒 Weekly updates\n\n🕒 Morgan (you)",
        )
        self.assertEqual(
            sms_text.subscriber_list({}, {"1": records["+12065550101"]}, "1").count("Bill"), 1
        )
        self.assertEqual(records, before)

    # Empty and legacy-name lists remain helpful without changing membership or preferences.
    def test_empty_and_legacy_name_correction(self):
        self.assertEqual(sms_text.subscriber_list({}, {}, "x"), "No subscribers.")
        text = sms_text.subscriber_list({"x"}, {"x": {"name": "", "periodic_status": False}}, "x")
        self.assertIn("(name not provided) (you)", text)
        self.assertIn("Duplicate name", text)
