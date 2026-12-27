"""Approved enrollment, departure, welcome and permission contracts using private state."""

import json
import unittest
from tests.private_station import private_root, standalone
from tests.status_expectations import REASSURANCE
from unittest.mock import patch

from core.administration import Control
from core.monitoring_engine import Engine
from core.sms_commands import incoming_reply, is_acknowledgment, valid_command_syntax
from core.subscriptions import Subscriptions, subscriber_name
from tests.observations import sample

A, B, C = "+12065550101", "+12065550102", "+12065550103"


class EnrollmentPolicyTests(unittest.TestCase):
    # All tests use private durable and volatile directories, never running stations.
    def setUp(self):
        self.folder = private_root(self)
        self.config = standalone(self.folder)
        self.engine = Engine(self.config)
        self.store = self.engine.subscriptions
        self.path = self.folder / "config.json"
        self.path.write_text(json.dumps(self.config))
        self.control = Control(self.engine, self.path)

    # Extract the existing short-lived confirmation without assuming a generated code.
    def confirm(self, sender, request):
        text = self.store.command(sender, request)
        self.assertIn("ADMIN CONFIRM", text)
        return self.store.command(
            sender, "ADMIN CONFIRM " + text.split("ADMIN CONFIRM ")[1].split()[0]
        )

    # Both native uppercase and case-preserving web input produce bounded unique aliases.
    def test_names_and_collision_after_joining(self):
        for source, expected in [
            ("BILL lake HOUSE", "BillLakeHouse"),
            ("Mary Ann McDonald", "MaryAnnMcDonald"),
            ("John O'Neill", "JohnO'Neill"),
            ("one two three four", "OneTwoThreeFour"),
        ]:
            self.assertEqual(subscriber_name(source), expected)
            self.assertTrue(valid_command_syntax("SUBSCRIBE " + source))
        self.store.command(A, "SUBSCRIBE Mary Ann Smith")
        self.assertIn(
            "Someone else uses that name", self.store.command(B, "SUBSCRIBE MARYANNSMITH")
        )
        for value in ["one two three four five", "X" * 41, "😀" * 21, "2065550101"]:
            with self.assertRaises(ValueError):
                subscriber_name(value)
        self.assertEqual(subscriber_name("oLDMixed", legacy=True), "oLDMixed")

    # Public LIST is consistently names-only while service/admin addressing retains numbers.
    def test_list_names_only_for_members_and_strangers(self):
        self.store.command(A, "SUBSCRIBE Mary Ann Smith")
        self.store.set_administrator(A, True)
        self.store.command(B, "SUBSCRIBE Bill")
        for number in [A, B, C]:
            text = incoming_reply(self.config, number, "LIST", self.store)
            self.assertIn("MaryAnnSmith", text)
            self.assertIn("Bill", text)
            self.assertNotIn("206", text)
            self.assertNotIn(A, text)
        self.assertIn(A, self.store.command(A, "ADMIN LIST"))
        self.assertIn(A, self.store.cached_records())

    # Administrator removal confirms first, then notifies exactly the requester and target.
    def test_removal_notifications_and_confirmation(self):
        self.engine.receive_sms(A, "SUBSCRIBE Mary Ann Smith")
        self.engine.receive_sms(B, "SUBSCRIBE Bill")
        self.store.set_administrator(A, True)
        self.engine.send_administrator_notices()
        before = self.store.path.read_bytes()
        self.engine.outbox.clear()
        request = self.engine.receive_sms(A, "REMOVE Bill")
        self.assertEqual(before, self.store.path.read_bytes())
        self.assertIn(B, self.store.cached_records())
        self.engine.outbox.clear()
        code = request.split("ADMIN CONFIRM ")[1].split()[0]
        self.engine.receive_sms(A, "ADMIN CONFIRM " + code)
        notices = [m for m in self.engine.outbox if "has been unsubscribed." in m["message"]]
        self.assertEqual({m["recipient"] for m in notices}, {A, B})
        self.assertEqual(
            {m["message"].partition("\n")[2].strip() for m in notices},
            {"Bill has been unsubscribed."},
        )
        self.assertNotIn(B, Subscriptions(self.store.path).load())

    # Any removal route must warn the last administrator before persistent changes.
    def test_last_administrator_all_sms_routes(self):
        for command in ["STOP", "UNSUBSCRIBE", "ADMIN REVOKE MaryAnnSmith"]:
            with self.subTest(command=command):
                self.store.command(A, "SUBSCRIBE Mary Ann Smith")
                self.store.set_administrator(A, True)
                original = self.store.path.read_bytes()
                request = self.store.command(A, command)
                self.assertIn("on-site visit", request)
                self.assertIn("Service Sign-In", request)
                self.assertEqual(original, self.store.path.read_bytes())
                self.assertIn("invalid", self.store.command(A, "ADMIN CONFIRM WRONG"))
                self.assertEqual(original, self.store.path.read_bytes())
                response = self.confirm(A, command)
                self.assertTrue("revoked" in response or "unsubscribed" in response)
                if A in self.store.cached_records():
                    self.assertFalse(self.store.cached_records()[A]["administrator"])
                self.store.command(A, "UNSUBSCRIBE")

    # Cancellation/expiration/restart preserve the last member and permission.
    def test_expired_or_restarted_last_removal(self):
        self.store.command(A, "SUBSCRIBE Bill")
        self.store.set_administrator(A, True)
        original = self.store.path.read_bytes()
        text = self.store.command(A, "STOP")
        code = text.split("ADMIN CONFIRM ")[1].split()[0]
        self.assertIn("invalid", Subscriptions(self.store.path).command(A, "ADMIN CONFIRM " + code))
        with patch.object(
            self.store.clock, "monotonic", return_value=self.store.clock.monotonic() + 301
        ):
            self.assertIn("expired", self.store.command(A, "ADMIN CONFIRM " + code))
        self.assertEqual(original, self.store.path.read_bytes())

    # A request that becomes last-admin removal must issue a new, explicit warning.
    def test_last_administrator_race_requires_second_confirmation(self):
        for n, name in [(A, "Bill"), (B, "Morgan")]:
            self.store.command(n, "SUBSCRIBE " + name)
            self.store.set_administrator(n, True)
        text = self.store.command(A, "ADMIN REVOKE Bill")
        code = text.split("ADMIN CONFIRM ")[1].split()[0]
        self.store.set_administrator(B, False)
        result = self.store.command(A, "ADMIN CONFIRM " + code)
        self.assertIn("on-site visit", result)
        self.assertIn(A, self.store.cached_records())
        self.assertTrue(self.store.cached_records()[A]["administrator"])

    # No SMS bootstrap, removed initiator or nonadmin can mutate another membership.
    def test_authorization_rechecked(self):
        for n, name in [(A, "Bill"), (B, "Morgan")]:
            self.store.command(n, "SUBSCRIBE " + name)
        self.assertIn("Service Sign-In", self.store.command(A, "ADMIN GRANT Bill"))
        self.assertIn("Only an administrator", self.store.command(A, "REMOVE Morgan"))
        self.store.set_administrator(A, True)
        text = self.store.command(A, "REMOVE Morgan")
        code = text.split("ADMIN CONFIRM ")[1].split()[0]
        self.store.set_administrator(B, True)
        self.store.set_administrator(A, False)
        self.assertIn("no change", self.store.command(A, "ADMIN CONFIRM " + code))
        self.assertIn(B, self.store.cached_records())

    # Web grants need the protected token, and web last-admin removal has a separate approval.
    def test_service_appointment_and_web_last_admin_confirmation(self):
        self.store.command(A, "SUBSCRIBE Bill")
        with self.assertRaises(PermissionError):
            self.control.handle("administrator", {"number": A, "granted": True})
        self.control.handle("administrator", {"number": A, "granted": True}, self.control.csrf)
        for action, data in [
            ("administrator", {"number": A, "granted": False}),
            ("subscription", {"number": A, "operation": "UNSUBSCRIBE"}),
        ]:
            original = self.store.path.read_bytes()
            result = self.control.handle(action, data, self.control.csrf)
            self.assertTrue(result["confirmation_required"])
            self.assertIn("on-site visit", result["message"])
            self.assertEqual(original, self.store.path.read_bytes())
        result = self.control.handle(
            "subscription",
            {"number": A, "operation": "UNSUBSCRIBE", "confirmed": True},
            self.control.csrf,
        )
        self.assertEqual(result["message"], "Bill has been unsubscribed.")
        self.assertFalse(self.store.cached_records())

    # A failed save preserves the member and never queues a false removal notice.
    def test_removal_save_failure(self):
        for n, name in [(A, "Bill"), (B, "Morgan")]:
            self.store.command(n, "SUBSCRIBE " + name)
        self.store.set_administrator(A, True)
        self.store.take_admin_notices()
        text = self.store.command(A, "REMOVE Morgan")
        code = text.split("ADMIN CONFIRM ")[1].split()[0]
        with patch.object(self.store, "replace", side_effect=OSError("disk failed")):
            self.assertIn("not confirmed", self.store.command(A, "ADMIN CONFIRM " + code))
        self.assertIn(B, self.store.cached_records())
        self.assertEqual(self.store.take_admin_notices(), [])

    # Whole-message acknowledgments do not create replies, anomalies or confirmations.
    def test_courtesy_replies(self):
        self.store.command(A, "SUBSCRIBE Bill")
        self.store.set_administrator(A, True)
        self.store.command(A, "STOP")
        before = self.store.path.read_bytes()
        for text in ["OK", "okay!", "Got   it.", " THANKS! ", "Thank You..."]:
            self.assertTrue(is_acknowledgment(text))
            self.assertTrue(valid_command_syntax(text))
            count = len(self.engine.outbox)
            self.assertEqual(self.engine.receive_sms(A, text), "")
            self.assertEqual(len(self.engine.outbox), count)
            self.assertEqual(before, self.store.path.read_bytes())
        self.assertFalse(is_acknowledgment("Thanks, what happened?"))
        self.assertFalse(is_acknowledgment("OK ADMIN CONFIRM 123456"))
        self.assertFalse(valid_command_syntax("STOP Bill"))
        self.assertIn("on its own", self.store.command(A, "STOP Bill"))
        self.assertNotIn("STOP", incoming_reply(self.config, A, "HELP", self.store))

    # Welcome uses the brief formatter, one recipient and fresh observations, not detailed STATUS.
    def test_welcome_is_brief_once_and_not_broadcast(self):
        self.engine.step(sample())
        reply = self.engine.receive_sms(A, "SUBSCRIBE Bill")
        self.assertNotIn("UPDATES ON", reply)
        self.assertIn("You are subscribed as Bill.", reply)
        self.engine.outbox.clear()
        self.engine.step(sample())
        summaries = [
            m for m in self.engine.outbox if m["recipient"] == A and REASSURANCE in m["message"]
        ]
        self.assertEqual(len(summaries), 1)
        self.assertNotIn("Weekly update", summaries[0]["message"])
        self.assertNotIn("Pump 1:", summaries[0]["message"])
        self.engine.receive_sms(A, "SUBSCRIBE Bill")
        self.engine.receive_sms(A, "SUBSCRIBE Bill Lake")
        self.assertFalse(self.engine.homeowner.pending)

    # Invalid/unavailable observations cannot become an all-normal welcome.
    def test_welcome_unavailable_and_unsubscribe_cancellation(self):
        self.engine.receive_sms(A, "SUBSCRIBE Bill")
        with patch.object(
            self.engine.clock, "monotonic", return_value=self.engine.clock.monotonic() + 31
        ):
            self.engine.homeowner.poll()
        self.assertNotIn(REASSURANCE, self.engine.outbox[-1]["message"])
        self.engine.receive_sms(B, "SUBSCRIBE Morgan")
        self.engine.receive_sms(B, "UNSUBSCRIBE")
        self.engine.homeowner.poll()
        self.assertNotIn(B, self.engine.homeowner.pending)

    # Missing/own targets and retired targeted UNSUBSCRIBE never mutate membership or create a confirmation.
    def test_remove_never_means_remove_me(self):
        self.store.command(A, "SUBSCRIBE Mary Ann Smith")
        self.store.command(B, "SUBSCRIBE Bill")
        self.store.set_administrator(A, True)
        before = self.store.path.read_bytes()
        for command in (
            "REMOVE",
            "REMOVE MaryAnnSmith",
            "REMOVE maryannsmith",
            "REMOVE " + A,
            "UNSUBSCRIBE Bill",
            "UNSUBSCRIBE MaryAnnSmith",
        ):
            with self.subTest(command=command):
                reply = self.engine.receive_sms(A, command)
                self.assertTrue("REMOVE" in reply or "UNSUBSCRIBE" in reply)
                self.assertEqual(self.store.path.read_bytes(), before)
                self.assertNotIn(A, self.store.pending_admin)
        self.assertIn("Only an administrator", self.store.command(B, "REMOVE MaryAnnSmith"))
        # Confirming a REMOVE can never be used as a self-removal, either.
        reply = self.store.command(A, "REMOVE Bill")
        code = reply.split("ADMIN CONFIRM ")[1].split()[0]
        self.store.pending_admin[A]["target"] = A
        self.assertIn("UNSUBSCRIBE", self.store.command(A, "ADMIN CONFIRM " + code))
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertNotIn(A, self.store.pending_admin)
        # The original self-unsubscription safeguard still warns the last administrator.
        self.assertIn("last administrator", self.store.command(A, "UNSUBSCRIBE"))
        self.assertEqual(self.store.path.read_bytes(), before)

    # A phone-number target shares the existing durable removal and two-recipient confirmation.
    def test_remove_by_number_requires_confirmation(self):
        self.engine.receive_sms(A, "SUBSCRIBE Mary Ann Smith")
        self.engine.receive_sms(B, "SUBSCRIBE Bill")
        self.store.set_administrator(A, True)
        self.store.set_administrator(B, True)
        before = self.store.path.read_bytes()
        text = self.engine.receive_sms(A, "REMOVE " + B)
        self.assertEqual(self.store.path.read_bytes(), before)
        code = text.split("ADMIN CONFIRM ")[1].split()[0]
        self.engine.outbox.clear()
        self.engine.receive_sms(A, "ADMIN CONFIRM " + code)
        self.assertIn(A, self.store.cached_records())
        self.assertNotIn(B, self.store.cached_records())
        notices = [m for m in self.engine.outbox if "Bill has been unsubscribed." in m["message"]]
        self.assertEqual({m["recipient"] for m in notices}, {A, B})
