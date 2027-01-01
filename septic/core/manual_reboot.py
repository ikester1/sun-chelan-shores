"""Administrator-confirmed monitor reset; no manual reset record or worker."""

import secrets
from core import sms_text as wording


class ManualReboot:
    # Keep only one pending sender-bound confirmation and the requested action.
    def __init__(self, engine):
        self.e = engine
        self.pending = None
        self.requested = False

    # Authorize both steps and request shutdown only after successful acknowledgment.
    def command(self, sender, message):
        # Read the subscription file before taking the engine lock, matching STATUS CLEAR's order.
        if not self.e.subscriptions.administrator_info(sender)[1]:
            return wording.REBOOT_ADMIN_REQUIRED
        with self.e.lock:
            words = message.upper().split()
            now = self.e.clock.monotonic()
            if words == ["REBOOT"]:
                code = str(secrets.randbelow(900000) + 100000)
                self.pending = (sender, code, now + 300)
                return wording.reboot_confirmation(code)
            if len(words) != 3 or words[:2] != ["REBOOT", "CONFIRM"]:
                return wording.REBOOT_SYNTAX
            pending = self.pending
            if (
                not pending
                or pending[0] != sender
                or now >= pending[2]
                or not secrets.compare_digest(words[2], pending[1])
            ):
                return wording.REBOOT_INVALID
            self.pending = None

            def current():
                return (
                    self.e.subscriptions.administrator_info(sender)[1]
                    and self.e.clock.monotonic() < pending[2]
                )

            def submitted():
                if current():
                    self.requested = True

            record = self.e.queue_message(
                self.e.clock.time(),
                wording.REBOOT_ACK,
                sender,
                10,
                on_submitted=submitted,
                is_current=current,
                # Check again if the sender waited for the engine lock after the file read.
                commit_guard=lambda: self.e.clock.monotonic() < pending[2],
            )
            return wording.REBOOT_BUSY if record["status"] == "QUEUE_FULL" else None
