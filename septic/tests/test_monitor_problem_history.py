"""Problem details preserve qualified monitor evidence, not diagnostic noise."""

import copy
import json
import unittest
from unittest.mock import patch
from core.monitoring_engine import Engine
from core.administration import Control
from core.panel_input_reader import acquire
from tests.private_station import Clock, private_root, standalone
from tests.observations import sample


# Simulate a send timeout without exposing the transport detail in incident history.
def submission_timeout(*args):
    raise TimeoutError("private modem timeout")


class MonitorHistoryTests(unittest.TestCase):
    # Use the actual monitoring/queue paths with isolated state and explicit time.
    def setUp(self):
        self.folder = private_root(self)
        self.clock = Clock()
        self.config = standalone(self.folder)
        self.config.update(station_role="lakeside", sms_retry_seconds=[3, 7])
        self.e = Engine(copy.deepcopy(self.config), clock=self.clock)
        self.phone = "+12065550199"

    # Return the retained monitor incidents of one type.
    def incidents(self, family):
        return [r for r in self.e.problem_details.monitor_records if r.family == family]

    # Drain ready work; no real cellular commands or wall-clock waits.
    def flush(self, send):
        while self.e.messages.send_one(send, self.e.lock):
            pass

    # Start a fresh independently configured pair endpoint, not the unpaired fixture's saved settings.
    def paired(self):
        self.config["partner"] = {
            "number": "+12065550180",
            "name": "Sand Filter Monitor",
            "service": "enabled",
            "reply_seconds": 2,
            "interval_seconds": 7200,
        }
        base = self.folder / "pair"
        base.mkdir()
        self.config.update(
            volatile_directory=str(base),
            subscriptions_file=str(base / "phones"),
            counter_snapshot_directory=str(base / "totals"),
        )
        self.e = Engine(copy.deepcopy(self.config), clock=self.clock)

    # An acquisition failure carries a typed category through acquisition;
    # isolated missing samples and absent recovery evidence do not create records.
    def test_input_failure_category_qualification_and_recovery(self):
        path = self.folder / "config.json"
        path.write_text(json.dumps(self.config))
        control = Control(self.e, path)
        with patch(
            "targets.simulator.adapter.read_inputs",
            side_effect=TimeoutError("private timeout details"),
        ):
            failed = acquire(self.e.c)
        self.assertEqual(failed["failure_category"], "timeout")
        for t in (0, 29):
            self.clock.t = t
            control.process_reading(failed)
            self.assertFalse(self.incidents("input_communication_failure"))
        self.clock.t = 30
        control.process_reading(failed)
        first = self.incidents("input_communication_failure")[0]
        self.assertEqual(first.first, ("timeout",))
        self.assertEqual(first.first_at, self.clock.time())
        self.clock.t = 31
        control.process_reading(failed)
        self.assertEqual(self.incidents("input_communication_failure"), [first])
        changed = dict(failed, failure_category="invalid", error="private other failure")
        self.clock.t = 32
        control.process_reading(changed)
        self.assertEqual(self.incidents("input_communication_failure")[0].latest, ("invalid",))
        for t in (33, 34):
            self.clock.t = t
            control.process_reading(sample())
        self.assertEqual(self.incidents("input_communication_failure")[0].ended, self.clock.time())
        self.assertNotIn("private", repr(self.e.problem_details.monitor_records))

    # A submission timeout which recovers on retry is not a new problem episode.
    def test_submission_retry_succeeds_without_incident(self):
        self.e.queue_message(self.clock.time(), "not retained text", self.phone, 20)

        self.flush(submission_timeout)
        self.assertFalse(self.incidents("sms_submission"))
        self.clock.t = 3
        self.flush(lambda *_: "TEST_ONLY")
        self.assertFalse(self.incidents("sms_submission"))

    # An exhausted logical send retains its timeout category, not retry strings.
    def test_terminal_submission_failure_and_recovery(self):
        self.e.queue_message(self.clock.time(), "not retained text", self.phone, 20)

        # Change failure type on retry to check retention of the first cause.
        def fail(*args):
            if self.clock.t == 0:
                raise TimeoutError("private modem timeout")
            raise OSError("private recipient error")

        for t in (0, 3):
            self.clock.t = t
            self.flush(fail)
            self.assertFalse(self.incidents("sms_submission"))
        self.clock.t = 10
        self.flush(fail)
        self.assertEqual(self.incidents("sms_submission")[0].first, ("timeout",))
        self.assertEqual(self.incidents("sms_submission")[0].first_at, self.clock.time())
        self.e.queue_message(self.clock.time(), "next text", self.phone, 20)
        self.clock.t = 11
        self.flush(lambda *_: "TEST_ONLY")
        self.assertEqual(self.incidents("sms_submission")[0].ended, self.clock.time())
        self.assertNotIn("private", repr(self.e.problem_details.monitor_records))
        self.assertNotIn(self.phone, repr(self.e.problem_details.monitor_records))

    # Any actual success in a subscriber batch prevents a false exhausted-send incident.
    def test_batch_failure_is_logical_not_per_subscriber(self):
        other = "+12065550198"
        self.e.broadcast("not retained", recipients=[self.phone, other])

        # Allow one recipient to succeed in this batch.
        def partial(number, *args):
            if number == self.phone:
                raise TimeoutError("not retained")
            return "TEST_ONLY"

        self.flush(partial)
        self.assertFalse(self.incidents("sms_submission"))
        self.e.broadcast("not retained", recipients=[self.phone, other])

        # Fail every recipient and retry for the second batch.
        def fail(*args):
            raise OSError("private")

        for t in (0, 3, 10):
            self.clock.t = t
            self.flush(fail)
        self.assertEqual(len(self.incidents("sms_submission")), 1)
        self.assertEqual(self.incidents("sms_submission")[0].first, ("failed",))

    # A submitted self-text missing its return needs a matching return to clear.
    def test_self_text_timeout_requires_positive_submission(self):
        self.e.self_text.start()
        self.clock.t = 301
        self.e.self_text.poll()
        self.assertFalse(self.incidents("self_text_no_reply"))  # Still queued.
        self.e.messages.cancel("self_test")
        self.e.self_text.start()
        self.flush(lambda *_: "TEST_ONLY")
        self.clock.t = 602
        self.e.self_text.poll()
        self.assertEqual(self.incidents("self_text_no_reply")[0].first, ())
        self.e.queue_message(self.clock.time(), "ordinary text", self.phone, 20)
        self.flush(lambda *_: "TEST_ONLY")
        self.assertIsNone(self.incidents("self_text_no_reply")[0].ended)
        self.e.self_text.start()
        token = self.e.self_text.pending["token"]
        self.flush(lambda *_: "TEST_ONLY")
        self.e.self_text.receive(self.e.c["station_number"], token)
        self.assertEqual(self.incidents("self_text_no_reply")[0].ended, self.clock.time())
        self.assertNotIn(token, repr(self.e.problem_details.monitor_records))

    # Existing scheduled round-trip retries qualify an outage, even without subscriptions.
    def test_peer_scheduled_timeout_and_verified_recovery(self):
        self.paired()
        link = self.e.station_link
        identifier = link.start("status", link.exchange())

        self.flush(submission_timeout)
        for t in (2, 4):
            self.clock.t = t
            link.poll()
            self.flush(submission_timeout)
            self.assertFalse(self.incidents("peer_outage"))
            self.assertFalse(self.incidents("sms_submission"))
        self.clock.t = 6
        link.poll()
        self.assertNotIn(identifier, link.pending)
        self.assertEqual(self.incidents("peer_outage")[0].first, ("sand_filter",))
        self.assertEqual(self.incidents("sms_submission")[0].first, ("timeout",))
        link.verified_contact()
        self.assertEqual(self.incidents("peer_outage")[0].ended, self.clock.time())
        self.assertIsNone(self.incidents("sms_submission")[0].ended)

    # An unanswered requested report must not be generalized into a peer outage.
    def test_log_request_deadline_is_not_a_peer_fault(self):
        self.paired()
        self.e.station_link.request_report(self.phone, "problem:a:1")
        self.flush(lambda *_: "TEST_ONLY")
        self.clock.t = 31
        self.e.station_link.poll()
        self.assertFalse(self.incidents("peer_outage"))

    # Settings and counters keep independent incidents with positive save/recovery evidence.
    def test_storage_and_counter_faults(self):
        self.e.subscriptions.recovery_error = "private subscriber storage failure"
        self.e.storage_health()
        self.assertEqual(self.incidents("storage_recovery")[0].first, ("subscribers",))
        self.e.subscriptions.recovery_pending = True
        self.clock.t = 1
        self.e.storage_health()
        self.assertIsNone(self.incidents("storage_recovery")[0].ended)
        self.e.subscriptions.recovery_pending = False
        self.e.subscriptions.recovery_error = None
        self.clock.t = 2
        self.e.storage_health()
        self.assertEqual(self.incidents("storage_recovery")[0].ended, self.clock.time())
        with patch.object(
            self.e.storage, "write_fixed_snapshot", side_effect=OSError("private counter error")
        ):
            self.assertFalse(self.e.checkpoint_counters(shutdown=True))
        self.assertEqual(self.incidents("counter_storage")[0].first, ("save",))
        self.clock.t = 3
        self.assertTrue(self.e.checkpoint_counters(shutdown=True))
        self.assertEqual(self.incidents("counter_storage")[0].ended, self.clock.time())

    # A protected communication check never creates a septic incident.
    def test_inspection_excluded(self):
        self.e.queue_message(self.clock.time(), "test notice", self.phone, 40, maintenance=True)

        for t in (30, 33, 40):
            self.clock.t = t
            self.flush(submission_timeout)
        self.assertEqual(
            [r.family for r in self.e.problem_details.monitor_records], ["software_start"]
        )

    # Startup is a point event; queue rejection and handler failure are actual losses.
    def test_software_incidents(self):
        from core.sms_queues import Incoming

        self.assertEqual(self.e.problem_details.monitor_records[0].family, "software_start")
        self.e.messages.rejected += 1

        # Exercise failure reporting after the incoming queue accepts a message.
        def broken(*_):
            raise RuntimeError("private")

        self.e.incoming_sms = Incoming(broken)
        self.e.incoming_sms.submit(self.phone, "LOG")
        self.e.incoming_sms.process_one()
        self.e.messaging_progress()
        self.assertEqual(len(self.incidents("queue_overflow")), 1)
        self.assertEqual(self.incidents("software_exception")[0].first, ("incoming",))
        self.e.messaging_progress()
        self.assertEqual(len(self.incidents("queue_overflow")), 1)
        self.assertNotIn("private", repr(self.e.problem_details.monitor_records))
