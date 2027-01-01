"""Confirmed full-modem reboot policy, using isolated files and no real reboot."""

import threading
import unittest
from unittest.mock import patch
from core.monitoring_engine import Engine
from core import sms_text as wording
from tests.observations import sample
from tests.private_station import Clock, private_root, standalone

OWNER = "+12065550101"
OTHER = "+12065550102"


class ManualRebootTests(unittest.TestCase):
    def setUp(self):
        config = standalone(private_root(self))
        config["system_name"] = "Harbor Lift"
        self.clock = Clock(origin=1794600000)
        self.e = Engine(config, clock=self.clock)
        for number, name in ((OWNER, "Bill"), (OTHER, "Morgan")):
            self.e.subscriptions.command(number, "SUBSCRIBE " + name)
        self.e.subscriptions.set_administrator(OWNER, True)
        self.e.step(sample())

    def confirm(self):
        reply = self.e.receive_sms(OWNER, "REBOOT")
        self.assertIn("Restart this monitor?", reply)
        code = self.e.manual_reboot.pending[1]
        return "REBOOT CONFIRM " + code

    def drain(self, send=None):
        while self.e.messages.send_one(send or (lambda *_: "TEST_ONLY"), self.e.lock):
            pass

    def test_confirmation_submission_then_restart_request(self):
        command = self.confirm()
        before = self.e.subscriptions.path.read_bytes()
        self.e.receive_sms(OWNER, command)
        self.assertFalse(self.e.manual_reboot.requested)
        self.drain()
        self.assertTrue(self.e.manual_reboot.requested)
        self.assertEqual(before, self.e.subscriptions.path.read_bytes())
        self.assertEqual(
            sum(
                m["message"] == wording.sms_text(wording.REBOOT_ACK, self.e.c)
                for m in self.e.outbox
            ),
            1,
        )
        self.assertIn("No matching", self.e.receive_sms(OWNER, command))

    def test_nonadmin_wrong_sender_bad_code_and_expiry(self):
        self.assertEqual(self.e.receive_sms(OTHER, "REBOOT"), wording.REBOOT_ADMIN_REQUIRED)
        command = self.confirm()
        self.e.subscriptions.set_administrator(OTHER, True)
        self.assertEqual(self.e.receive_sms(OTHER, command), wording.REBOOT_INVALID)
        self.assertEqual(self.e.receive_sms(OWNER, "REBOOT CONFIRM 000000"), wording.REBOOT_INVALID)
        self.clock.t = 301
        self.assertEqual(self.e.receive_sms(OWNER, command), wording.REBOOT_INVALID)
        self.drain()
        self.assertFalse(self.e.manual_reboot.requested)

    def test_revocation_before_confirmation_or_submission_prevents_reboot(self):
        command = self.confirm()
        self.e.subscriptions.set_administrator(OWNER, False, confirmed=True)
        self.assertEqual(self.e.receive_sms(OWNER, command), wording.REBOOT_ADMIN_REQUIRED)
        self.e.subscriptions.set_administrator(OWNER, True)
        self.e.receive_sms(OWNER, command)
        self.e.subscriptions.set_administrator(OWNER, False, confirmed=True)
        self.drain()
        self.assertFalse(self.e.manual_reboot.requested)

    def test_confirmation_expires_during_permission_check(self):
        """The modem must never see an acknowledgment after a slow authorization lookup."""
        self.e.receive_sms(OWNER, self.confirm())
        sent = []
        lookup = self.e.subscriptions.administrator_info

        def slow(number):
            """Cross the five-minute boundary while checking the subscription file."""
            self.clock.t = 300
            return lookup(number)

        with patch.object(self.e.subscriptions, "administrator_info", slow):
            self.drain(lambda _, text, stamp: sent.append(text) or "TEST_ONLY")
        self.assertNotIn(wording.sms_text(wording.REBOOT_ACK, self.e.c), sent)
        self.assertFalse(self.e.manual_reboot.requested)

    def test_failed_transport_never_requests_reboot(self):
        self.e.receive_sms(OWNER, self.confirm())

        def fail(*_):
            raise OSError("offline")

        for seconds in (0, 31, 152, 753):
            self.clock.t = seconds
            self.drain(fail)
        self.assertFalse(self.e.manual_reboot.requested)

    def test_malformed_confirmation_and_expired_queued_ack(self):
        self.assertEqual(self.e.receive_sms(OWNER, "REBOOT NOW"), wording.REBOOT_SYNTAX)
        command = self.confirm()
        self.e.receive_sms(OWNER, command)
        self.clock.t = 301
        self.drain()
        self.assertFalse(self.e.manual_reboot.requested)
        command = self.confirm()
        with patch.object(self.e, "queue_message", return_value={"status": "QUEUE_FULL"}):
            self.assertEqual(self.e.manual_reboot.command(OWNER, command), wording.REBOOT_BUSY)
        self.assertFalse(self.e.manual_reboot.requested)

    # REBOOT waits for the subscription file without holding the engine lock STATUS CLEAR takes next.
    def test_reboot_check_leaves_engine_lock_free_while_file_is_busy(self):
        replies = []
        worker = threading.Thread(
            target=lambda: replies.append(self.e.manual_reboot.command(OWNER, "REBOOT")),
            daemon=True,
        )
        with self.e.subscriptions.transaction():
            worker.start()
            worker.join(0.3)
            self.assertTrue(worker.is_alive())
            acquired = self.e.lock.acquire(timeout=1)
            if acquired:
                self.e.lock.release()
        worker.join(5)
        self.assertTrue(acquired)
        self.assertFalse(worker.is_alive())
        self.assertIn("Restart this monitor?", replies[0])

    def test_admin_help_and_target_boundary(self):
        self.assertNotIn("REBOOT", self.e.receive_sms(OTHER, "HELP"))
        self.assertIn("REBOOT", self.e.receive_sms(OWNER, "SERVICE"))
        from targets.advantech import adapter as native
        from targets.simulator import adapter as simulator

        with patch(
            "core.system_information.command_output", return_value={"exit_code": 0, "output": ""}
        ) as command:
            with self.assertRaises(SystemExit) as reboot:
                simulator.reboot_router({"target": "simulator"})
            self.assertEqual(reboot.exception.code, 85)
            command.assert_not_called()
            native.reboot_router({"target": "advantech"})
            command.assert_called_once_with(["reboot"], timeout=20)
        with patch(
            "core.system_information.command_output",
            return_value={"exit_code": 1, "output": "denied"},
        ):
            with self.assertRaises(RuntimeError):
                native.reboot_router({"target": "advantech"})
