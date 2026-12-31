"""Persistent subscriptions and independent phone routing, with isolated storage."""

from core.configuration import load as load_template
from pathlib import Path
import tempfile
import unittest
from tests.status_expectations import REASSURANCE
from unittest.mock import patch
from core.subscriptions import Subscriptions
from core.monitoring_engine import Engine
from tests.observations import sample


class SubscriptionTests(unittest.TestCase):
    # Run setUp.
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "persistent" / "subscribers.txt"
        self.store = Subscriptions(self.path)

    # Use the same isolated subscriber file for command and engine checks.
    def station_config(self):
        c = load_template("targets/simulator/config.json")
        c.update(
            station_role="standalone",
            partner={"number": ""},
            simulator_partner_port=None,
            simulator_peer_number="",
        )
        c["subscriptions_file"] = str(self.path)
        c["volatile_directory"] = self.temp.name
        c["counter_snapshot_directory"] = self.temp.name + "/counter-snapshots"
        return c

    # Check save failure does not confirm or change primary.
    def test_save_failure_does_not_confirm_or_change_primary(self):
        self.store.command("+12065550101", "SUBSCRIBE Member")
        with patch("core.linux_storage.os.replace", side_effect=OSError("disk failed")):
            reply = self.store.command("+12065550102", "SUBSCRIBE OtherMember")
        self.assertIn("change is unconfirmed", reply)
        self.assertEqual(self.store.recipients(), ["+12065550101"])

    # Check independent phones and unsubscribed status.
    def test_independent_phones_and_unsubscribed_status(self):
        e = Engine(self.station_config())
        e.step(sample())
        e.step(sample())
        a, b = "+12065550101", "+12065550102"
        self.assertEqual("", e.receive_sms(b, "STATUS"))
        self.assertTrue(any(m["recipient"] == b and REASSURANCE in m["message"] for m in e.outbox))
        e.receive_sms(a, "subscribe Member")
        e.receive_sms(b, "SUBSCRIBE OtherMember")
        e.outbox.clear()
        e.sms(1, "test broadcast")
        self.assertEqual([m["recipient"] for m in e.outbox], [a, b])
        e.receive_sms(a, "UNSUBSCRIBE")
        e.outbox.clear()
        e.sms(2, "another broadcast")
        self.assertEqual([m["recipient"] for m in e.outbox], [b])
        self.assertIn("Your number is not subscribed.", e.receive_sms(a, "LIST"))
        self.assertEqual("", e.receive_sms(a, "STATUS"))
        self.assertTrue(any(m["recipient"] == a and REASSURANCE in m["message"] for m in e.outbox))
        self.assertEqual(Engine(self.station_config()).subscriptions.recipients(), [b])

    # Check subscribers lists current numbers and enabled state.
    def test_subscribers_lists_current_numbers_and_enabled_state(self):
        self.assertIn("No subscribers.", self.store.command("+12065550101", "LIST"))
        for number in ("+12065550101", "+12065550102"):
            self.store.command(number, "SUBSCRIBE Member" + number[-1])
        e = Engine(self.station_config())
        text = e.receive_sms("+12065550103", "  list  ")
        self.assertIn("Member1", text)
        self.assertNotIn("(you)", text)
        self.assertNotIn("206", text)
        self.assertEqual(e.outbox[-1]["recipient"], "+12065550103")
        member = self.store.command("+1 (206) 555-0101", "LIST")
        self.assertIn("Member1 (you)", member)
        self.assertEqual(member.count("(you)"), 1)
        self.store.command("+12065550101", "UNSUBSCRIBE")
        self.assertNotIn("Member1", self.store.command("+12065550103", "LIST"))

    # Check old commands cannot change subscription.
    def test_old_commands_cannot_change_subscription(self):
        e = Engine(self.station_config())
        number = "+12065550101"
        e.receive_sms(number, "SUBSCRIBE Member")
        for command in (
            "START",
            "JOIN Member",
            "QUIT",
            "RUN",
            "ON",
            "OFF",
            "RESET",
            "SUBSCRIPTION",
            "FLOATS",
            "HANDLING",
            "RESUME",
        ):
            self.assertIn(
                "I didn't recognize that command",
                e.receive_sms(number, command),
            )
            self.assertEqual(self.store.recipients(), [number])
        self.assertIn("permission", e.receive_sms(number, "PUMPS"))
        self.assertIn("HELP lists your options.", e.receive_sms(number, "unknown"))

    # Every human-facing outgoing message identifies the configured monitor.
    def test_all_sms_replies_identify_configured_station(self):
        e = Engine(self.station_config())
        number = "+12065550101"
        for command in ("SUBSCRIBE", "UNSUBSCRIBE", "LIST", "HELP", "STATUS", "unknown"):
            e.outbox.clear()
            reply = e.receive_sms(number, "SUBSCRIBE Member" if command == "SUBSCRIBE" else command)
            if command == "STATUS":
                self.assertEqual(reply, "")
                self.assertEqual(e.outbox[-1]["recipient"], number)
                self.assertIn("Readings unavailable", e.outbox[-1]["message"])
            else:
                self.assertEqual(
                    e.outbox[0]["message"],
                    (
                        "Sun Chelan Shores Septic Monitor"
                        if command in ("HELP", "LIST")
                        else "Sun Chelan Shores - Lift Station"
                    )
                    + "\n"
                    + reply,
                )
                if command == "SUBSCRIBE":
                    self.assertEqual(len(e.outbox), 2)
                    self.assertIn("Readings unavailable", e.outbox[1]["message"])
        e.receive_sms(number, "SUBSCRIBE Member")
        e.sms(1, "URGENT: High water")
        self.assertEqual(
            e.outbox[-1]["message"], "Sun Chelan Shores - Lift Station\nURGENT: High water"
        )
        self.assertNotIn(e.c["system_name"], e.receive_sms(number, "SUBSCRIBE"))

    # Check us default and international normalization.
    def test_us_default_and_international_normalization(self):
        from core.subscriptions import phone_number

        with self.assertRaises(ValueError):
            self.store.command("invalid", "SUBSCRIBE Member")
        for number in (
            "+1 (206) 555-0101",
            "2065550101",
            "(206) 555-0101",
            "1-206-555-0101",
            "+12065550101",
        ):
            self.assertEqual(phone_number(number), "+12065550101")
            self.store.command(number, "SUBSCRIBE Member")
        self.assertEqual(self.store.recipients(), ["+12065550101"])
        self.assertIn("(you)", self.store.command("2065550101", "LIST"))
        self.assertEqual(phone_number("+44 20 7946 0958"), "+442079460958")
        for number in ("5550101", "22065550101", "phone"):
            with self.assertRaises(ValueError):
                phone_number(number)
        self.store.command("(206) 555-0101", "UNSUBSCRIBE")
        self.assertEqual(self.store.recipients(), [])

    # Check join requires name without changing existing records.
    def test_join_requires_name_without_changing_existing_records(self):
        Path(str(self.path) + ".established").unlink(
            missing_ok=True
        )  # Genuine legacy installation.
        self.path.write_text("+12065550101\n")
        for request in (
            "SUBSCRIBE",
            " subscribe   ",
            "SUBSCRIBE " + "x" * 41,
            "SUBSCRIBE Alice\tSmith",
            "SUBSCRIBE Alice\nSmith",
        ):
            before = self.path.read_bytes()
            reply = self.store.command("2065550101", request)
            self.assertTrue("name" in reply or "label" in reply)
            self.assertEqual(self.path.read_bytes(), before)
        self.assertIn("(name not provided)", self.store.command("2065550101", "LIST"))

    # Check named join preserves case updates and survives restart.
    def test_named_join_preserves_case_updates_and_survives_restart(self):
        Path(str(self.path) + ".established").unlink(
            missing_ok=True
        )  # Genuine legacy installation.
        self.path.write_text("+12065550102\n")
        self.assertIn("subscribed as Pat", self.store.command("2065550101", "subscribe   Pat  "))
        restored = Subscriptions(self.path)
        self.assertEqual(restored.load()["+12065550101"]["name"], "Pat")
        self.assertIn("+12065550101\tPat\tstatus=on\n", self.path.read_text())
        self.assertIn("Pat (you)", restored.command("2065550101", "LIST"))
        self.assertIn(
            "name is now PatFamily", restored.command("2065550101", "SUBSCRIBE PatFamily")
        )
        self.assertEqual(len(restored.recipients()), 2)
        self.assertIn("(name not provided)", restored.command("2065550101", "LIST"))
        restored.command("2065550101", "UNSUBSCRIBE")
        self.assertNotIn("Pat", self.path.read_text())

    # Check named join at capacity can update without adding slot.
    def test_named_join_at_capacity_can_update_without_adding_slot(self):
        store = Subscriptions(self.path, limit=1)
        store.command("2065550101", "SUBSCRIBE Alice")
        self.assertIn("name is now Bob", store.command("2065550101", "SUBSCRIBE Bob"))
        self.assertIn("full", store.command("2065550102", "SUBSCRIBE Chris"))
        self.assertIn("already", store.command("2065550101", "SUBSCRIBE Bob"))
        self.assertTrue(store.command("2065550101", "LIST").startswith("🕒 Weekly updates\n\n"))

    # Fill the directory once to verify limits, long SMS delivery and replacement on restart.
    def test_long_named_directory_is_not_truncated_in_sms_reply(self):
        c = self.station_config()
        for n in range(100):
            self.store.command("+1206555%04d" % n, "SUBSCRIBE " + "é" * 37 + str(n))
        e = Engine(c)
        text = e.receive_sms("+12065550099", "LIST")
        self.assertGreater(len(text.encode("utf-8")), 4096)
        self.assertEqual(e.outbox[-1]["message"], "Sun Chelan Shores Septic Monitor\n" + text)
        self.assertIn("É" + "é" * 36 + "99" + " (you)", text)
        self.assertIn("full", self.store.command("+12065559999", "SUBSCRIBE LastMember"))
        self.store.command("+12065550000", "UNSUBSCRIBE")
        self.store.command("+12065559999", "SUBSCRIBE LastMember")
        restored = Subscriptions(self.path).recipients()
        self.assertEqual(len(restored), 100)
        self.assertNotIn("+12065550000", restored)
        self.assertIn("+12065559999", restored)
        self.assertEqual(len(self.path.read_text().splitlines()), 101)
        self.assertTrue(Path(str(self.path) + ".bak").exists())

    # Check sms dispatch preserves label case and does not accept control arguments.
    def test_sms_dispatch_preserves_label_case_and_does_not_accept_control_arguments(self):
        e = Engine(self.station_config())
        self.assertIn("SUBSCRIBE Mary Ann Smith", e.receive_sms("2065550101", "SUBSCRIBE"))
        e.receive_sms("2065550101", "subscribe PatLakeside")
        self.assertEqual(self.store.load()["+12065550101"]["name"], "PatLakeside")
        e.receive_sms("2065550101", "UNSUBSCRIBE someone else")
        self.assertEqual(self.store.recipients(), ["+12065550101"])
        self.assertIn("Subscribed as PatLakeside.", e.receive_sms("2065550101", "HELP"))

    # Check status preferences persist without changing warning membership.
    def test_status_preferences_persist_without_changing_warning_membership(self):
        number = "+12065550101"
        Path(str(self.path) + ".established").unlink(
            missing_ok=True
        )  # Genuine legacy installation.
        self.path.write_text(number + "\tAlice\n")
        self.assertEqual(self.store.recipients(routine_status=True), [number])
        self.assertIn("OFF", self.store.command(number, "updates off"))
        restored = Subscriptions(self.path)
        self.assertEqual(restored.recipients(), [number])
        self.assertEqual(restored.recipients(routine_status=True), [])
        self.assertNotIn("UPDATES OFF", restored.command(number, "LIST"))
        self.assertIn("status=off", self.path.read_text())
        restored.command(number, "SUBSCRIBE AliceSmith")
        self.assertEqual(restored.recipients(routine_status=True), [])
        # Repeating an unchanged preference must not cause a flash write.
        with patch.object(restored, "save", side_effect=AssertionError("unnecessary write")):
            self.assertIn("OFF", restored.command(number, "UPDATES OFF"))
        self.assertIn("ON", restored.command(number, "UPDATES ON"))
        self.assertEqual(Subscriptions(self.path).recipients(routine_status=True), [number])
        before = self.path.read_bytes()
        for request in ("UPDATES MAYBE", "UPDATES OFF extra"):
            self.assertIn("UPDATES ON and UPDATES OFF", restored.command(number, request))
        self.assertIn("not subscribed", restored.command("2065550102", "UPDATES OFF"))
        self.assertEqual(self.path.read_bytes(), before)

    # Check routine opt out keeps warnings replies and other phones.
    def test_routine_opt_out_keeps_warnings_replies_and_other_phones(self):
        c = self.station_config()
        a, b = "+12065550101", "+12065550102"
        self.store.command(a, "SUBSCRIBE Alice")
        self.store.command(b, "SUBSCRIBE Bob")
        self.store.command(b, "UPDATES ON")
        engine = Engine(c)
        self.assertIn("OFF", engine.receive_sms(a, "UPDATES OFF"))
        engine.outbox.clear()
        from datetime import datetime
        from zoneinfo import ZoneInfo

        wednesday = datetime(2026, 11, 4, 10, tzinfo=ZoneInfo("America/Los_Angeles")).timestamp()
        for elapsed in (0, 7 * 86400):
            engine.step(sample(), wednesday + elapsed, elapsed)
            engine.step(sample(), wednesday + elapsed + 1, elapsed + 1)
            self.assertEqual([m["recipient"] for m in engine.outbox], [b])
            engine.outbox.clear()
        engine.step(sample(high_water=True), wednesday + 7 * 86400, 7 * 86400)
        engine.step(sample(high_water=True), wednesday + 7 * 86400 + 1, 7 * 86400 + 1)
        self.assertEqual({m["recipient"] for m in engine.outbox}, {a, b})
        engine.outbox.clear()
        engine.receive_sms(a, "STATUS")
        self.assertEqual([m["recipient"] for m in engine.outbox], [a])
        help_text = engine.receive_sms(a, "HELP")
        self.assertIn("UPDATES ON\n  Resume weekly updates\n", help_text)
        self.assertIn("ON", engine.receive_sms(a, "UPDATES ON"))
        restarted = Engine(c)
        restarted.step(sample(), wednesday + 14 * 86400, 0)
        restarted.step(sample(), wednesday + 14 * 86400 + 1, 1)
        self.assertEqual({m["recipient"] for m in restarted.outbox}, {a, b})

    # Check bad preference file is not silently reset.
    def test_bad_preference_file_is_not_silently_reset(self):
        self.path.write_text("+12065550101\tAlice\tstatus=invalid\n")
        before = self.path.read_bytes()
        self.assertIn("recovering", self.store.command("2065550101", "UPDATES OFF"))
        self.assertEqual(self.path.read_bytes(), before)

    # Check new subscriptions default off and list shows every preference.
    def test_new_subscriptions_default_on_and_preserve_explicit_preferences(self):
        a, b = "+12065550101", "+12065550102"
        self.assertIn("You are subscribed as Alice.", self.store.command(a, "SUBSCRIBE Alice"))
        self.store.command(b, "SUBSCRIBE Bob")
        self.assertEqual(self.store.recipients(routine_status=True), [a, b])
        self.store.command(a, "UPDATES OFF")
        listing = self.store.command(a, "LIST")
        self.assertIn("Alice (you)\n", listing)
        self.assertNotIn("OFF", listing)
        self.assertIn("🕒 Bob", listing)
        self.store.command(a, "SUBSCRIBE Alice Lake")
        self.assertEqual(self.store.recipients(routine_status=True), [b])
        self.assertEqual(Subscriptions(self.path).recipients(routine_status=True), [b])
        self.store.command(b, "UNSUBSCRIBE")
        self.store.command(b, "SUBSCRIBE Bob")
        self.assertEqual(self.store.recipients(routine_status=True), [b])

    # Configured subscribers also start with weekly updates enabled.
    def test_new_configured_subscribers_also_default_on(self):
        store = Subscriptions(Path(self.temp.name) / "initial.txt", initial=["2065550101"])
        self.assertEqual(store.recipients(), ["+12065550101"])
        self.assertEqual(store.recipients(routine_status=True), ["+12065550101"])

    # Even a sole subscriber must use service access for the first grant.
    def test_sole_subscriber_cannot_bootstrap_over_sms(self):
        a = "+12065550101"
        self.store.command(a, "SUBSCRIBE Alice")
        from core.sms_commands import incoming_reply

        # The no-administrator notice belongs to ADMIN LIST and the Wi-Fi pages, not ordinary HELP.
        self.assertNotIn("Service Sign-In", incoming_reply({}, a, "HELP", self.store))
        self.assertIn("Service Sign-In", self.store.command(a, "ADMIN LIST"))
        self.assertIn("Service Sign-In", self.store.command(a, "ADMIN GRANT"))
        self.assertFalse(self.store.cached_records()[a]["administrator"])
        self.store.set_administrator(a, True)
        self.assertTrue(self.store.cached_records()[a]["administrator"])

    # A help lookup must not execute even a privileged action or start a report exchange.
    def test_help_topics_are_read_only_and_role_aware(self):
        from core.sms_commands import HELP_TOPICS, valid_command_syntax
        from core.sms_text import ADMINISTRATOR_REQUIRED, UNKNOWN_COMMAND

        config = self.station_config()
        config["recipients"] = []
        engine = Engine(config)
        admin, guest = "2065550101", "2065550102"
        engine.subscriptions.command(admin, "SUBSCRIBE Pat")
        engine.subscriptions.set_administrator(admin, True)
        before = self.path.read_bytes()
        self.assertIn("HELP LOG", engine.receive_sms(admin, "HELP"))
        for message in ("HELP LOG", "  help  logs?  ", "? log"):
            self.assertTrue(valid_command_syntax(message))
            text = engine.receive_sms(guest, message)
            for example in ("LOG 3 5", "LOG S 3 5", "LOG M ALL", "LOG -1"):
                self.assertIn(example, text)
            self.assertNotIn("LOG CLEAR", text)
            self.assertTrue(
                engine.outbox[-1]["message"].startswith("Sun Chelan Shores Septic Monitor\n")
            )
        self.assertIn("LOG CLEAR", engine.receive_sms(admin, "help log"))
        self.assertIn("STATUS DETAILS", engine.receive_sms(guest, "help stat full"))
        self.assertIn("PUMP 1 OFF", engine.receive_sms(admin, "help pump"))
        for topic in ("PUMP", "ADMIN", "SERVICE", "LOG CLEAR", "STATUS CLEAR", "TEXTS", "REBOOT"):
            self.assertEqual(engine.receive_sms(guest, "HELP " + topic), ADMINISTRATOR_REQUIRED)
        for topic in sorted(HELP_TOPICS):
            self.assertNotEqual(engine.receive_sms(admin, "HELP " + topic), UNKNOWN_COMMAND)
        self.assertEqual(engine.unexpected_messages, 0)
        self.assertEqual(engine.receive_sms(guest, "HELP LOGBOOK"), UNKNOWN_COMMAND)
        self.assertFalse(valid_command_syntax("HELP LOG CLEAR EXTRA"))
        self.assertFalse(engine.texts_off)
        self.assertFalse(engine.station_link.report_requests)
        self.assertEqual(before, self.path.read_bytes())
        self.assertEqual(engine.c["panel"]["pump_modes"]["pump1"], "auto")

    # HELP changes presentation only; existing schema, public diagnostics and authorization stay separate.
    def test_compact_help_and_updates_command_contract(self):
        from core.sms_commands import incoming_reply, valid_command_syntax
        from core.sms_text import help_reply

        config = self.station_config()
        config["recipients"] = []
        engine = Engine(config)
        number = "+12065550101"
        engine.receive_sms(number, "SUBSCRIBE Alex")
        before = self.path.read_bytes()
        for old in (
            "PROBLEM",
            "PROBLEMS",
            "LOGGING",
            "STATUS ON",
            "STATUS OFF",
            "SYSINFO",
            "MORE",
            "STATUS DETAILS EXTRA",
        ):
            self.assertFalse(valid_command_syntax(old))
            self.assertIn("I didn't recognize that command", engine.receive_sms(number, old))
        self.assertEqual(self.path.read_bytes(), before)
        self.assertTrue(valid_command_syntax("status details"))
        self.assertIn(
            "requires the running monitor", incoming_reply(config, number, "status details")
        )
        with patch.object(engine, "request_sysinfo", return_value="Diagnostic reply"):
            for message in ("STATUS DETAILS", "  status   Details  ", "status all", "Status Full?"):
                self.assertEqual(engine.receive_sms(number, message), "Diagnostic reply")
        with patch.object(engine.station_link, "ping", return_value="Link reply"):
            self.assertEqual(engine.receive_sms(number, "PING"), "Link reply")
        self.assertIn("administrator", engine.receive_sms(number, "PUMP 1 OFF").lower())
        for enabled in (False, True):
            self.assertTrue(valid_command_syntax("UPDATES " + ("ON" if enabled else "OFF")))
            reply = incoming_reply(
                config, number, "UPDATES " + ("ON" if enabled else "OFF"), engine.subscriptions
            )
            self.assertIn("Warning messages remain ON", reply)
            self.assertEqual(
                engine.subscriptions.cached_records()[number]["periodic_status"], enabled
            )
        for malformed in ("UPDATES", "UPDATES MAYBE", "UPDATES OFF extra"):
            self.assertFalse(valid_command_syntax(malformed))
        # Recovered/read-only help never exposes admin commands to an ordinary phone.
        for recovering in (False, True):
            text = help_reply(
                config, member=False, admin=False, recovering=recovering, replica=True
            )
            self.assertNotIn("STATUS DETAILS", text)
            self.assertNotIn("Admin only", text)
            self.assertNotIn("UPDATES", text)
            self.assertIn("Use your name for Pat.", text)
            for removed in ("Unsubscribe from alerts and updates", "Stop weekly updates"):
                self.assertNotIn(removed, text)
            self.assertIn("STATUS\n  Check now. Allow 30 sec.", text)

    # The replica directs edits to the owner. Pairing and recovery affect different menus.
    def test_help_roles_and_recovery(self):
        from core.sms_text import help_reply

        for paired, replica, recovering in (
            (False, False, False),
            (True, False, True),
            (True, True, True),
        ):
            config = {
                "partner": {"name": "Hill Equipment", "number": "+12065550181" if paired else ""}
            }
            options = dict(member=True, admin=True, recovering=recovering, replica=replica)
            main = help_reply(config, **options)
            admin = help_reply(config, menu="ADMIN", **options)
            service = help_reply(config, menu="SERVICE", **options)
            self.assertEqual(
                main.startswith("The subscriber list has not fully recovered"), recovering
            )
            self.assertEqual("ADMIN REVOKE Morgan" in admin, not replica)
            self.assertEqual("REMOVE Morgan" in admin, not replica)
            self.assertIn("STATUS CLEAR", service)
            self.assertEqual("PING" in service.splitlines(), paired)

    # Match whole commands and options. Never repair a write by removing punctuation.
    def test_command_shorthand_and_guarded_operations(self):
        from core.sms_commands import canonical_message, valid_command_syntax, problem_operation
        from core.sms_text import help_reply

        for alias, expected in [
            ("?", "HELP"),
            ("STAT!", "STATUS"),
            ("subscribers.", "LIST"),
            ("SUB Ann Lee", "SUBSCRIBE Ann Lee"),
            ("unsub", "UNSUBSCRIBE"),
            ("stop", "UNSUBSCRIBE"),
            ("plumb?", "PLUMBER"),
            ("update off", "UPDATES OFF"),
        ]:
            self.assertEqual(canonical_message(alias), expected)
        for command in ("stat", "status"):
            for suffix in ("d", "det", "detail", "details", "all", "full"):
                self.assertEqual(canonical_message(command + "  " + suffix + "?"), "STATUS DETAILS")
        for unsafe in (
            "STATUS ALL CLEAR",
            "STAT FULLER",
            "STATUS FULL OFF",
            "STAT CLEAR",
            "TEXTS OFF?",
            "LOG CLEAR?",
            "LOG CLEAR !",
            "LOGBOOK",
            "PLUMB CANCEL",
            "UPDATE ON!",
            "UNSUB!",
            "PUMP 1 OFF.",
            "REBOOT!",
            "STATUS CLEAR?",
        ):
            self.assertFalse(valid_command_syntax(unsafe), unsafe)
        self.assertEqual(problem_operation(canonical_message("logs m 2 5?")), "problem:m:2,5")
        for menu in ("HELP", "ADMIN", "SERVICE", "PUMPS"):
            text = help_reply(
                {}, member=True, admin=True, recovering=False, replica=False, menu=menu
            )
            self.assertTrue(
                all(len(line) <= 26 for line in text.splitlines() if line.startswith("  "))
            )
            if menu == "HELP":
                self.assertIn("Plan a plumber visit", text)
                self.assertNotIn("TODAY", text)
                self.assertNotIn("TOMORROW", text)
        self.store.command("2065550101", "Sub Ann Lee")
        self.assertIn("AnnLee", self.store.command("2065550101", "Subscribers"))
        self.store.command("2065550101", "Unsub")
        self.assertEqual(self.store.recipients(), [])
