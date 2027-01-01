"""Shared slow-request notices use existing owners, queues and lifetimes."""

from core import request_progress, sms_text
from tests.station_fixture import OTHER, OWNER, StationPair


class RequestProgressTests(StationPair):
    # Drain startup work before observing request progress.
    def setUp(self):
        super().setUp()
        self.flush()
        self.e = self.a

    def notices(self, engine=None):
        return [r for r in (engine or self.e).outbox if r.get("kind") == "request_progress"]

    def start(self, command):
        self.e.receive_sms(OWNER, command)
        self.flush(drop_ack=True)

    def test_slow_requests_share_one_notice_to_requester(self):
        for command in ("STATUS", "STATUS DETAILS", "STATUS CLEAR", "PING"):
            with self.subTest(command=command):
                self.e.outbox.clear()
                self.mono.return_value += 10
                self.start(command)
                began = self.mono.return_value
                self.mono.return_value = began + 4
                self.e.messaging_progress()
                self.assertEqual(self.notices(), [])
                self.mono.return_value = began + 5
                self.e.messaging_progress()
                self.e.messaging_progress()
                self.flush(drop_ack=True)
                notes = self.notices()
                self.assertEqual(len(notes), 1)
                self.assertEqual(notes[0]["recipient"], OWNER)
                self.assertEqual(
                    notes[0]["message"],
                    self.e.c["system_name"]
                    + "\n"
                    + (sms_text.PING_PROGRESS if command == "PING" else sms_text.REQUEST_PROGRESS),
                )
                self.assertEqual(notes[0]["status"], "TEST_ONLY")
                self.assertFalse(any(r["recipient"] == OTHER for r in notes))
                self.e.homeowner.pending.clear()
                self.e.station_link.report_requests.clear()
                self.e.station_link.ping_runs.clear()
                self.e.station_link.pending.clear()
                self.e.messages.pending.clear()

    def test_finished_requests_cancel_unsent_progress(self):
        for command in ("STATUS", "STATUS DETAILS", "STATUS CLEAR", "PING"):
            with self.subTest(command=command):
                self.e.outbox.clear()
                self.mono.return_value += 100
                self.start(command)
                self.mono.return_value += 5
                self.e.messaging_progress()
                notes = self.notices()
                self.assertEqual(len(notes), 1)
                if command == "STATUS":
                    self.mono.return_value += 30
                    self.e.homeowner.poll()
                elif command in ("STATUS DETAILS", "STATUS CLEAR"):
                    self.e.station_link.finish_report(OWNER)
                else:
                    self.e.station_link.finish_ping(self.e.station_link.ping_runs[OWNER])
                self.flush(drop_ack=True)
                self.assertEqual(notes[0]["status"], "CANCELLED")
                self.e.station_link.pending.clear()
                self.e.messages.pending.clear()

    def test_fast_status_sysinfo_ping_do_not_send_progress(self):
        for command in ("STATUS", "STATUS DETAILS", "PING 5"):
            self.e.receive_sms(OWNER, command)
            self.flush()
            self.mono.return_value += 1
            self.read_panel(self.e)
            self.read_panel(self.b)
            self.e.messaging_progress()
            self.flush()
        self.assertEqual(self.notices(), [])

    def test_status_repeats_coalesce_and_weekly_welcome_stay_quiet(self):
        self.start("STATUS")
        first = self.e.homeowner.pending[OWNER]
        self.mono.return_value += 4
        self.e.receive_sms(OWNER, "STATUS")
        self.assertIs(self.e.homeowner.pending[OWNER], first)
        self.mono.return_value += 1
        self.e.messaging_progress()
        self.flush(drop_ack=True)
        self.assertEqual(len(self.notices()), 1)
        self.e.homeowner.pending.clear()
        self.e.outbox.clear()
        self.e.homeowner.request(OWNER, brief=True)
        self.e.homeowner.request(None, weekly=True)
        self.mono.return_value += 6
        self.e.messaging_progress()
        self.flush(drop_ack=True)
        self.assertEqual(self.notices(), [])

    def test_replaced_ping_cancels_old_notice_and_web_ping_has_no_recipient(self):
        self.start("PING")
        self.mono.return_value += 5
        self.e.messaging_progress()
        note = self.notices()[0]
        self.e.receive_sms(OWNER, "PING")
        self.flush(drop_ack=True)
        self.assertEqual(note["status"], "CANCELLED")
        self.e.outbox.clear()
        self.e.station_link.ping(None)
        self.mono.return_value += 5
        self.e.messaging_progress()
        self.assertFalse(any(r["recipient"] is None for r in self.notices()))

    # Urgent traffic goes first; a full queue gets one best-effort progress attempt.
    def test_progress_respects_urgent_traffic_and_full_queue(self):
        from core.sms_queues import Outgoing

        self.e.messages = Outgoing(capacity=4, critical_reserve=1, clock=self.e.clock)
        request = {}
        request_progress.begin(request, self.e.clock)
        self.mono.return_value += 5
        self.e.queue_message(self.e.clock.time(), "Routine", OWNER, 60)
        request_progress.poll(self.e, request, OWNER, lambda: True)
        self.e.queue_message(self.e.clock.time(), "Urgent", OWNER, 0)
        delivered = []

        # Capture only the external SMS submission boundary.
        def send(number, text, stamp):
            delivered.append(text.partition("\n")[2])
            return "TEST_ONLY"

        while self.e.messages.send_one(send, self.e.lock):
            pass
        self.assertEqual(delivered, ["Urgent", sms_text.REQUEST_PROGRESS, "Routine"])
        self.e.outbox.clear()
        for _ in range(3):
            self.e.queue_message(self.e.clock.time(), "Urgent", OWNER, 0)
        request_progress.begin(request, self.e.clock)
        self.mono.return_value += 5
        request_progress.poll(self.e, request, OWNER, lambda: True)
        self.assertEqual([row["status"] for row in self.notices()], ["QUEUE_FULL"])
        self.assertEqual(self.e.messages.rejected, 1)
        # Even after capacity opens, this request must not retry its optional notice.
        self.e.messages.send_one(send, self.e.lock)
        request_progress.poll(self.e, request, OWNER, lambda: True)
        self.assertEqual(len(self.notices()), 1)
        self.assertEqual(self.e.messages.rejected, 1)

    def test_secondary_uses_same_progress_owner(self):
        self.e = self.b
        self.start("STATUS DETAILS")
        self.mono.return_value += 5
        self.e.messaging_progress()
        self.flush(drop_ack=True)
        self.assertEqual(
            [r["message"] for r in self.notices()],
            [self.e.c["system_name"] + "\n" + sms_text.REQUEST_PROGRESS],
        )
