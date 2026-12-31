"""Small unit suite installed on routers; no real serial reads or SMS sends."""

from core.configuration import load as load_template
import copy
import json
from pathlib import Path
import tempfile
import threading
import unittest
from core.configuration import load
from core.intervals import format_interval
from core.modbus import crc16, decode, validate
from core.monitoring_engine import Engine
from core.panel_inputs import NAMES, valid_record
from core.sms_queues import Outgoing

ROOT = Path(__file__).resolve().parents[1]


# Construct a complete artificial observation, never a physical input request.
def sample(**changes):
    inputs = dict.fromkeys(NAMES, False)
    inputs.update(control_power_ok=True, auto_supply=True)
    stop = changes.pop("stop_float", False)
    lead = changes.pop("lead_float", False)
    lag = changes.pop("lag_float", False)
    inputs.update(lead_request=stop or lead, s1_request=lead, s2_request=lag)
    inputs.update(changes)
    return {"ok": True, "inputs": inputs}


class RouterUnitTests(unittest.TestCase):
    # Installed native packages must bind the original Linux storage functions.
    def test_storage_boundary_retains_linux_guarantees(self):
        from core import storage, linux_storage

        for name in (
            "lock_file",
            "replace_durable",
            "require_ram_filesystem",
            "write_fixed_snapshot",
            "write_text_report",
        ):
            self.assertIs(getattr(storage, name), getattr(linux_storage, name))

    # Allocate only disposable RAM state, never the running installation's data.
    def setUp(self):
        from core.linux_storage import require_ram_filesystem

        parent = require_ram_filesystem(
            "/dev/shm" if Path("/dev/shm").is_dir() else "/tmp/septic-monitor-unit-tests"
        )
        self.temp = tempfile.TemporaryDirectory(dir=parent)
        self.addCleanup(self.temp.cleanup)
        self.config = (
            load(ROOT / "targets/advantech/config.json")
            if (ROOT / "targets/advantech/config.json").exists()
            else load_template(ROOT / "targets/simulator/config.json")
        )
        self.config.update(
            commissioning_enabled=True,
            station_role="standalone",
            partner={"number": ""},
            simulator_partner_port=None,
            simulator_peer_number="",
        )
        self.config.update(
            volatile_directory=self.temp.name,
            subscriptions_file=self.temp.name + "/subscribers.txt",
            counter_snapshot_directory=self.temp.name + "/counters",
            recipients=["+12065550101"],
            system_name="Unit Test",
            sms_retry_seconds=[],
        )
        self.engine = Engine(self.config)

    def test_local_wifi_visitor_cannot_use_admin_actions(self):
        from core.administration import Control

        control = Control(self.engine, Path(self.temp.name) / "config.json")
        visitor = control.handle("visitor_state")
        self.assertEqual(visitor["name"], "Unit Test")
        self.assertEqual(visitor["station_phone"], "")
        self.engine.c["station_number"] = "+12065550180"
        self.assertEqual(control.handle("visitor_state")["station_phone"], "(206) 555-0180")
        self.assertIsInstance(visitor["subscribers"], str)
        self.assertNotIn("2065550101", json.dumps(visitor))
        self.assertNotIn("token", visitor)
        self.assertNotIn("settings", visitor)
        with self.assertRaises(PermissionError):
            control.handle("save_settings", {"system_name": "Unauthenticated"})
        self.assertFalse(visitor["partner_configured"])
        self.assertFalse(visitor["partner_check_available"])
        self.assertIsNone(visitor["partner_name"])
        self.assertEqual(visitor["partner_phone"], "")
        self.assertIn(
            "This monitor is set up on its own.", control.handle("visitor_ping")["message"]
        )

    # Identity and the durable relationship survive without recorded physical checks.
    def test_local_setup_and_saved_relationship_across_restart(self):
        from core.administration import Control
        from core.configuration import write, merge, profile_defaults, release_reader

        for role in ("lakeside", "sand_filter"):
            with (
                self.subTest(role=role),
                tempfile.TemporaryDirectory(dir=self.temp.name) as directory,
            ):
                config = merge(self.config, profile_defaults(role))
                config.update(
                    station_role=role,
                    panel_profile=role,
                    station_number="+12065550180",
                    subscriptions_file=directory + "/phones",
                    counter_snapshot_directory=directory + "/counters",
                    volatile_directory=directory + "/ram",
                    power_cycle_output_active=0,
                    commissioning_enabled=True,
                )
                config["reader"] = release_reader(config)
                path = Path(directory) / "config.json"
                write(path, config)
                engine = Engine(config)
                control = Control(engine, path)
                local = control.setup_progress()
                self.assertTrue(local["complete"])
                self.assertEqual(local["relationship"], "standalone")
                self.assertFalse(control.visitor("visitor_state")["partner_configured"])
                engine.monitor_setup.request = {"join": True}
                self.assertEqual(control.setup_progress()["relationship"], "pending")
                engine.monitor_setup.request = None
                engine.monitor_setup.accept_key("setup-test-key", "12" * 32)
                engine.pairing.commit(
                    {
                        "name": "Other Station",
                        "number": "+12065550181",
                        "service": "enabled",
                        "key_id": "setup-test-key",
                    }
                )
                # Restart from the prior configuration and durable relationship, before any SMS exchange.
                restarted = Engine(load(path))
                control = Control(restarted, path)
                snapshot = restarted.station_link.snapshot()
                self.assertIsNone(snapshot["last_verified_at"])
                self.assertFalse(snapshot["list_synchronized"])
                self.assertTrue(control.setup_progress()["complete"])
                self.assertEqual(control.setup_progress()["relationship"], "paired")
                public = control.visitor("visitor_state")
                self.assertTrue(public["partner_configured"])
                self.assertTrue(public["partner_check_available"])
                self.assertEqual(public["partner_phone"], "(206) 555-0181")
                self.assertNotIn("+12065550181", json.dumps(public))
                restarted.station_link.failed = True
                self.assertTrue(control.setup_progress()["complete"])
                restarted.pairing.commit({**restarted.c["partner"], "service": "disabled"})
                self.assertEqual(control.setup_progress()["relationship"], "paired")
                restarted.monitor_setup.key_fault = True
                restarted.station_link.enabled = False
                self.assertEqual(control.setup_progress()["relationship"], "repair")
                self.assertTrue(control.visitor("visitor_state")["partner_configured"])
                self.assertFalse(control.visitor("visitor_state")["partner_check_available"])
                self.assertEqual(
                    control.visitor("visitor_state")["partner_phone"], "(206) 555-0181"
                )
                restarted.pairing.degrade("Synthetic damaged record")
                self.assertEqual(control.setup_progress()["relationship"], "repair")
                self.assertTrue(control.setup_progress()["complete"])

    # Exercise the native setup boundary without serial I/O, delivery, or commissioned hardware.
    def test_guided_first_monitor(self):
        from core.administration import Control
        from core.configuration import write
        from unittest.mock import patch

        for role in ("lakeside", "sand_filter"):
            with self.subTest(role=role):
                root = Path(self.temp.name) / role
                root.mkdir()
                config = copy.deepcopy(self.config)
                config.update(
                    commissioning_enabled=False,
                    recipients=[],
                    station_number="",
                    system_name="New Monitor",
                    volatile_directory=str(root / "ram"),
                    subscriptions_file=str(root / "phones"),
                    counter_snapshot_directory=str(root / "counters"),
                )
                path = root / "config.json"
                write(path, config)
                control = Control(Engine(config), path)
                for action in ("visitor_state", "visitor_status"):
                    self.assertEqual(
                        control.handle(action), {"setup_required": True, "new_monitor": True}
                    )
                with self.assertRaises(PermissionError):
                    control.handle(
                        "configure_new_monitor", {"role": role, "station_number": "2065550111"}
                    )
                with self.assertRaises(ValueError):
                    control.handle(
                        "configure_new_monitor", {"role": role, "station_number": ""}, control.csrf
                    )
                self.assertEqual(load(path)["station_role"], "standalone")
                control.handle(
                    "configure_new_monitor",
                    {"role": role, "station_number": "2065550111"},
                    control.csrf,
                )
                engine = Engine(load(path))
                control = engine.control = Control(engine, path)
                self.assertEqual(
                    control.handle("visitor_state"), {"setup_required": True, "new_monitor": False}
                )
                self.assertEqual(engine.c["station_number"], "+12065550111")
                data = {"name": "Alex", "number": "2065550123", "site_name": "Cedar Bay"}
                with self.assertRaises(PermissionError):
                    control.handle("monitor_first", data)
                with self.assertRaises(ValueError):
                    control.handle("monitor_first", dict(data, number="2065550111"), control.csrf)
                with self.assertRaises(ValueError):
                    control.handle("monitor_first", dict(data, site_name="x" * 61), control.csrf)
                self.assertFalse(engine.subscriptions.cached_records())
                with (
                    patch("core.configuration.write", side_effect=OSError("interrupted")),
                    self.assertRaises(OSError),
                ):
                    control.handle("monitor_first", data, control.csrf)
                self.assertTrue(load(path)["setup_pending"])
                with self.assertRaises(ValueError):
                    control.handle("monitor_first", dict(data, number="2065550102"), control.csrf)
                control.handle("monitor_first", data, control.csrf)
                saved = load(path)
                self.assertFalse(saved.get("setup_pending"))
                self.assertEqual(saved["site_name"], "Cedar Bay")
                self.assertTrue(saved["commissioning_enabled"])
                self.assertTrue(control.setup_progress()["complete"])
                self.assertTrue(
                    engine.subscriptions.cached_records()["+12065550123"]["administrator"]
                )
                self.assertEqual(len(engine.subscriptions.cached_records()), 1)
                with self.assertRaises(ValueError):
                    control.handle("monitor_first", data, control.csrf)
                with self.assertRaises(ValueError):
                    control.handle("save_settings", {"commissioning_enabled": True}, control.csrf)

    # A stopped commissioning service reports release and procedure blockers, not a partner task.
    def test_commissioning_blockers_and_offline_relationship(self):
        from core.setup_status import progress

        config = copy.deepcopy(self.config)
        config.update(
            station_role="lakeside", station_number="+12065550180", commissioning_enabled=False
        )
        preflight = {
            "checks": [
                {
                    "required": True,
                    "passed": False,
                    "requirement": "RS-485 serial device",
                    "resolution": "Confirm the device on the bench and fix it in a release.",
                }
            ]
        }
        setup = progress(config, preflight=preflight)
        self.assertTrue(setup["complete"])
        self.assertEqual(setup["relationship"], "unavailable")
        self.assertEqual([item["label"] for item in setup["blockers"]], ["RS-485 serial device"])
        self.assertNotIn("steps", setup)

    # The retired public inputs view no longer discloses its raw acquisition payload.
    def test_visitor_omits_retired_reading_payload(self):
        from core.administration import Control

        control = Control(self.engine, Path(self.temp.name) / "config.json")
        control.last_read = {"ok": True, "monotonic": self.engine.clock.monotonic() - 1}
        control.actual_record = sample(high_water=True)
        public = control.handle("visitor_state")
        self.assertTrue({"inputs", "input_age_seconds", "floats"}.isdisjoint(public))
        self.assertTrue(control.handle("hardware_read", {}, control.csrf)["inputs"]["high_water"])

    # The installed engine requires five normal minutes and a 60-second wait before one recovery.
    def test_high_water_stable_recovery(self):
        from unittest.mock import patch

        with patch.object(self.engine, "sms", return_value=True) as send:
            for t, inputs in enumerate(
                [
                    sample(high_water=True, lead_float=True, lag_float=True, stop_float=True),
                    sample(high_water=True, lead_float=True, lag_float=True, stop_float=True),
                    sample(lead_float=True, stop_float=True),
                    sample(stop_float=True),
                    sample(stop_float=True),
                ]
            ):
                self.engine.step(inputs, now=1000 + t, mono=t)
            for t in range(5, 367):
                self.engine.step(sample(), now=1000 + t, mono=t)
            messages = [call.args[1] for call in send.call_args_list]
        self.assertEqual(sum("below the high-water alarm point" in m for m in messages), 0)
        self.assertEqual(sum("The septic tank level is back to normal." in m for m in messages), 1)

    # Verify initialization is one-time and archive operations are unavailable even after sign-in.
    def test_station_identity_and_retired_archive_actions(self):
        from core.administration import Control
        from core.configuration import configure_station, load

        path = Path(self.temp.name) / "station-config.json"
        config = copy.deepcopy(self.config)
        config["station_role"] = "standalone"
        path.write_text(json.dumps(config))
        configure_station(path, {"role": "sand_filter", "name": "New station"})
        self.assertEqual(load(path)["station_role"], "sand_filter")
        with self.assertRaises(ValueError):
            configure_station(path, {"role": "lakeside", "name": "Other"})
        control = Control(self.engine, path)
        before = path.read_bytes()
        for action in (
            "backup_download",
            "backup_preview",
            "backup_commit",
            "role_preview",
            "role_commit",
            "role_download",
        ):
            with self.assertRaises(ValueError):
                control.handle(action, csrf=control.csrf)
        self.assertEqual(path.read_bytes(), before)

    # Setup reads real signals without making them operational warnings or pump totals.
    def test_native_setup_observes_without_enabling_monitoring(self):
        from core.administration import Control
        from core.configuration import write

        config = copy.deepcopy(self.config)
        config.update(station_role="lakeside", commissioning_enabled=False)
        path = Path(self.temp.name) / "setup-config.json"
        write(path, config)
        engine = Engine(config)
        control = Control(engine, path)
        control.process_reading(sample(high_water=True))
        self.assertTrue(control.actual_record["inputs"]["high_water"])
        self.assertTrue(control.last_read["ok"])
        self.assertNotIn("high_water", engine.s["alarms"])
        self.assertEqual(engine.s["pumps"]["pump1"]["starts"], 0)
        self.assertEqual(engine.receive_sms("+12065550101", "STATUS"), "")

    # Check required booleans without accepting missing or string-valued readings.
    def test_input_validation(self):
        self.assertTrue(valid_record(sample()))
        self.assertFalse(valid_record(sample(high_water="false")))
        self.assertFalse(valid_record({"ok": False}))

    # Prove initial high water immediately creates a queued warning, without sending it.
    def test_high_water_generation(self):
        self.engine.step(sample(high_water=True), 1000, 0)
        self.assertNotIn("high_water", self.engine.s["alarms"])
        self.engine.step(sample(high_water=True), 1001, 1)
        self.assertIn("high_water", self.engine.s["alarms"])
        self.assertTrue(
            any(
                "A septic tank is too full." in entry["message"]
                for _, _, entry in self.engine.messages.pending
            )
        )
        self.assertFalse(self.engine.outbox)
        self.assertTrue(all(entry["status"] == "QUEUED" for entry in self.engine.outbox))

    # Native code accepts trip voltage only from a release-mapped input and never
    # treats missing or malformed observations as the end of the trip.
    def test_fresh_water_notice_requires_mapped_input_and_valid_rearm(self):
        from core.panel_inputs import SHUNT_TRIP_VOLTAGE
        from core.sms_text import FRESH_WATER_SHUTOFF

        mapping = self.engine.c["reader"]["mapping"]
        mapping.pop(SHUNT_TRIP_VOLTAGE, None)
        readings = {SHUNT_TRIP_VOLTAGE: True}
        self.engine.step(sample(**readings), 1000, 0)
        self.assertFalse(self.engine.shunt_trip_notified)
        mapping[SHUNT_TRIP_VOLTAGE] = {"offset": 9}
        for second, value in enumerate(
            (True, "inactive", True, True, False, True, True, False, False, True, True), 1
        ):
            self.engine.step(sample(**{SHUNT_TRIP_VOLTAGE: value}), 1000 + second, second)
        notices = [
            entry
            for _, _, entry in self.engine.messages.pending
            if FRESH_WATER_SHUTOFF in entry["message"]
        ]
        self.assertEqual(len(notices), 2)
        self.assertNotIn("high_water", self.engine.s["alarms"])

    # Clear retained problems without clearing a current high-water warning.
    def test_clear_preserves_active_warning(self):
        self.engine.step(sample(high_water=True), 1000, 0)
        self.assertNotIn("high_water", self.engine.s["alarms"])
        self.engine.step(sample(high_water=True), 1001, 1)
        self.engine.subscriptions.set_administrator("+12065550101", True)
        self.assertIn("cleared", self.engine.receive_sms("+12065550101", "STATUS CLEAR"))
        self.assertIn("high_water", self.engine.s["alarms"])

    # Sustained demand warns without hydraulic models, then clears on an observed normal condition.
    def test_sustained_pumping_warning(self):
        self.engine.c["pumping_watch"]["demand_seconds"] = 2
        for t in range(4):
            self.engine.step(sample(stop_float=True, lead_float=True), 1000 + t, t)
        self.assertIn("pumping_recovery", self.engine.s["alarms"])
        for t in range(4, 306):
            self.engine.step(sample(), 1000 + t, t)
        self.assertNotIn("pumping_recovery", self.engine.s["alarms"])

    # Use the one duration formatter for natural, compact units.
    def test_intervals(self):
        self.assertEqual(format_interval(7200), "2 hours")
        self.assertEqual(format_interval(125, True), "2 min")

    # Validate protocol decoding against a known CRC vector and read-only mapping.
    def test_modbus_protocol(self):
        self.assertEqual(crc16(bytes.fromhex("01030000000a")), 0xCDC5)
        config = {
            "unit": 1,
            "function": 2,
            "address": 0,
            "count": 16,
            "mapping": {name: {"offset": i} for i, name in enumerate(NAMES)},
        }
        validate(config)
        self.assertTrue(decode(config, bytes([2, 2, 1, 0]))["inputs"]["high_water"])
        config["function"] = 5
        with self.assertRaises(ValueError):
            validate(config)

    # Leave long-message concatenation to the selected supported transport.
    def test_long_text_reaches_transport_intact(self):
        import threading

        queue = Outgoing(4, 1)
        message = "Long message " * 100
        sent = []
        queue.submit({"recipient": "test", "message": message, "time": 0}, 20)
        queue.send_one(
            lambda number, text, stamp: sent.append(text) or "SUBMITTED", threading.Lock()
        )
        self.assertEqual(sent, [message])

    # Validate dense wire data without simulator files, sockets or real messages.
    def test_compact_wire_checksum_and_assembly(self):
        from core.inter_monitor_protocol import encode, frame, assemble

        payload = {
            "kind": "list",
            "records": {},
            "revision": "0" * 16,
            "previous_revision": "1" * 16,
        }
        texts = encode("000000123456", payload, True)
        first = frame(texts[0])
        transfer = {**first, "parts": {}}
        for text in texts:
            part = frame(text)
            transfer["parts"][part["index"]] = part["chunk"]
        self.assertEqual(assemble(first["id"], transfer), payload)
        damaged = texts[0][:15] + ("0" if texts[0][15] != "0" else "1") + texts[0][16:]
        with self.assertRaises(ValueError):
            frame(damaged)

    # Ensure an urgent recipient is chosen before pending routine traffic.
    def test_priority(self):
        queue = Outgoing(4, 1)
        sent = []
        for priority, name in ((30, "routine"), (0, "high")):
            queue.submit({"recipient": name, "message": "test", "time": 1000}, priority)
        queue.send_one(
            lambda recipient, *_: sent.append(recipient) or "TEST_ONLY", threading.Lock()
        )
        self.assertEqual(sent, ["high"])

    # Check persistence using isolated counter snapshots, not production files.
    def test_counter_checkpoint(self):
        self.engine.checkpoint_counters(shutdown=True)
        restored = Engine(copy.deepcopy(self.config))
        self.assertEqual(
            restored.s["pumps"]["pump1"]["starts"], self.engine.s["pumps"]["pump1"]["starts"]
        )

    # Prove SMS roles restrict history clearing without adding or deleting phones.
    def test_administrator_permission_boundary(self):
        phone = "+12065550101"
        self.assertIn("permission", self.engine.receive_sms(phone, "STATUS CLEAR"))
        self.engine.subscriptions.set_administrator(phone, True)
        self.assertIn("STATUS CLEAR", self.engine.receive_sms(phone, "SERVICE"))
        self.engine.subscriptions.set_administrator(phone, False, confirmed=True)
        self.assertNotIn("STATUS CLEAR", self.engine.receive_sms(phone, "HELP"))
        self.assertEqual(self.engine.subscriptions.recipients(), [phone])

    # Complete a two-way test through the same queue using a fake transport only.
    def test_two_way_communication(self):
        phone = "+12065550101"
        self.engine.communication_tests.start(phone)
        self.engine.messages.send_one(lambda *_: "TEST_ONLY", self.engine.lock)
        self.engine.communication_tests.poll()
        self.assertIn("Two-way message test complete", self.engine.receive_sms(phone, "TEST"))
        self.assertEqual(self.engine.communication_tests.snapshot()[0]["state"], "complete")

    # Check the installed STATUS DETAILS contract without native commands or modem access.
    def test_sysinfo_version_and_status_separation(self):
        from core.software_version import VERSION

        for command in ("STATUS DETAILS", "status all", "Status Full"):
            reply = self.engine.receive_sms("2065550199", command)
            self.assertIn("Software: " + VERSION, reply)
            self.assertIn("Text-message counts unavailable", reply)
        self.assertNotIn("Monitor active", self.engine.receive_sms("2065550199", "STATUS"))

    # Installed counters track overlapping calls separately across orderly restarts.
    def test_pumping_activity_saved_before_reboot(self):
        now = 1800000000
        both = sample(lead_float=True, lag_float=True, pump1_running=True, pump2_running=True)
        self.engine.step(sample(), now - 2, -2)
        self.engine.step(sample(), now - 1, -1)
        self.engine.step(both, now, 0)
        self.engine.step(both, now + 1, 1)
        self.engine.step(both, now + 2, 2)
        self.assertTrue(self.engine.checkpoint_counters(now + 2, 2, shutdown=True))
        restored = Engine(self.config)
        restored.step(both, now + 59, -1)
        restored.step(both, now + 60, 0)
        self.assertEqual(restored.activity.rows, [[1, 1, 1000]] * 3)
        restored.step(both, now + 61, 1)
        self.assertEqual(restored.activity.rows, [[1, 1, 2000]] * 3)

    # Exercise suspension and fresh return without serial or SMS hardware.
    def test_plumber_isolation(self):
        from core.visits import boundaries

        start = boundaries("2027-11-03")[1]
        self.engine.visits.install([1, "2027-11-03"], 0)
        self.engine.step(sample(), start - 1, 0)
        before = self.engine.activity.record()
        self.engine.step(sample(high_water=True, lead_float=True, pump1_running=True), start, 1)
        self.assertEqual(self.engine.activity.record(), before)
        self.assertNotIn("high_water", self.engine.s["alarms"])
        self.assertIsNone(self.engine.s["last_abnormal"])
        self.engine.step(
            sample(high_water=True, lead_float=True, pump1_running=True), start + 15 * 3600, 54000
        )
        self.assertNotIn("high_water", self.engine.s["alarms"])
        self.engine.step(
            sample(high_water=True, lead_float=True, pump1_running=True), start + 54001, 54001
        )
        self.assertIn("high_water", self.engine.s["alarms"])
        self.assertEqual(self.engine.activity.rows, [[0, 0, 0]] * 3)

    # Exercise the installed two-station protocol without needing the simulator target.
    def test_partner_protocol_and_panel_profile(self):
        from core.station_link import packets, list_revision
        from core.sand_filter_logic import SandFilterObserver, INPUTS

        wire = packets("000000123456", {"kind": "status", "text": "Mixed case"})
        self.assertTrue(
            all(len(text) <= 160 and text == text.upper() and " " not in text for text in wire)
        )
        x = dict.fromkeys(INPUTS, False)
        x.update(
            control_power_ok=True, redundant_off_float=True, stop_supply=True, lead_request=True
        )
        observer = SandFilterObserver({"pump_modes": {"pump1": "auto", "pump2": "auto"}})
        self.assertFalse(observer.observe(x, 0)["dose_overdue"])
        self.assertFalse(observer.observe(x, 3600)["dose_overdue"])
        self.assertFalse(observer.observe(x, 3900)["dose_overdue"])
        self.assertEqual(list_revision({}), list_revision({}))

    # Installed lifecycle and formatting paths require no simulator files or modem commands.
    def test_pairing_service_setting_and_phone_display(self):
        c = copy.deepcopy(self.config)
        c.update(
            station_role="lakeside",
            station_number="+12065550180",
            partner={"name": "Sibling", "number": "+12065550181", "service": "disabled"},
        )
        partner = copy.deepcopy(c["partner"])
        engine = Engine(c)
        engine.pairing.commit(partner)
        engine.subscriptions.set_administrator("+12065550101", True)
        self.assertIn("Service Sign-In", engine.receive_sms("+12065550101", "PAIR"))
        reply = engine.pairing.command("+12065550101", "PAIR", web=True)
        self.assertIn("(206) 555-0181", reply)
        self.assertIn("disabled", reply)
        self.assertFalse(Engine(c).station_link.active)
        self.assertIn("Software:", engine.request_sysinfo())
        self.assertEqual("", engine.receive_sms("+12065550199", "PING 2"))
        self.assertTrue(engine.station_link.pending)

    # Reject a corrupt peer message before accepting state; no physical transport is called.
    def test_partner_checksum_validation_and_recovery(self):
        from core.station_link import packets

        c = copy.deepcopy(self.config)
        c.update(
            station_role="lakeside",
            station_number="+12065550180",
            partner={"number": "+12065550181", "name": "Other Monitor"},
        )
        partner = copy.deepcopy(c["partner"])
        engine = Engine(c)
        engine.pairing.commit(partner)
        payload = {"kind": "status", **engine.station_link.exchange()}
        wire = packets("000000123456", payload)
        for text in wire:
            damaged = text[:10] + ("0" if text[10] != "0" else "1") + text[11:]
            engine.receive_sms("+12065550181", damaged)
        self.assertIsNone(engine.station_link.remote)
        self.assertGreater(engine.anomaly_summary()["invalid"]["count"], 0)
        for text in wire:
            engine.receive_sms("+12065550181", text)
        self.assertIsNotNone(engine.station_link.remote)

    # Native time uses the ordinary clock and processes exactly one sample without simulator code.
    def test_native_clock_contract(self):
        from core.clocks import SystemClock
        from unittest.mock import Mock

        clock = SystemClock()
        record = sample()
        observations = list(clock.samples(record, 1))
        self.assertEqual(len(observations), 1)
        self.assertIs(observations[0][2], record)
        stop = Mock()
        clock.wait(stop, 0.5)
        stop.wait.assert_called_once_with(0.5)
        self.assertIs(type(self.engine.clock), SystemClock)

    # Count common alarm episodes independently of high-water warnings.
    def test_common_alarm_meter(self):
        for t, on in enumerate((False, False, True, True, False, False)):
            self.engine.step(sample(panel_alarm=on), 1000 + t, t)
        self.assertEqual(self.engine.s["panel_alarm"]["count"], 1)
        self.assertEqual(self.engine.s["panel_alarm"]["seconds"], 1)

    # Native packages exercise their own probe without touching any modem or live files.
    def test_loopback_probe_uses_existing_queue_and_consumes_own_echo(self):
        self.engine.c["station_number"] = "+12065550180"
        probe = self.engine.self_text
        self.assertIn("Testing", probe.start())
        token = probe.pending["token"]
        self.assertEqual(len(token), 30)
        self.assertTrue(probe.receive("+12065550180", token))
        self.assertEqual(probe.result, "Text message sent and received.")
        self.assertIn("Text message sent and received.", self.engine.request_sysinfo())
        count = len(self.engine.outbox)
        self.engine.receive_sms("+12065550180", token)
        self.assertEqual(len(self.engine.outbox), count)
        self.assertEqual(self.engine.unexpected_messages, 0)

    # The Router App status contract requires current progress as well as a supervisor.
    def test_service_readiness_rejects_stale_pid_and_heartbeat(self):
        import os
        import time
        from unittest.mock import patch
        from core.service_control import service_status

        folder = Path(self.temp.name)
        path = folder / "config.json"
        pidfile = folder / "supervisor.pid"
        pidfile.write_text(str(os.getpid()))
        self.assertEqual(service_status(self.config, path), ("Stopped", 1))
        with (
            patch("core.service_control.supervisor_pid", return_value=os.getpid()),
            patch("core.service_control.time.monotonic", return_value=1000),
        ):
            self.assertEqual(service_status(self.config, path), ("Starting or recovering", 1))
            at = time.monotonic()
            health = folder / "health.json"
            for report in (
                {"monotonic": at + 1000},
                {"monotonic": at},
                {"monotonic": at, "inspector": "broken"},
            ):
                health.write_text(json.dumps(report))
                self.assertEqual(service_status(self.config, path), ("Starting or recovering", 1))
            health.write_text(json.dumps({"monotonic": at, "inspector": at - 301}))
            self.assertEqual(service_status(self.config, path), ("Monitor health is stale", 1))
            health.write_text(json.dumps({"monotonic": at, "inspector": at}))
            self.assertEqual(service_status(self.config, path), ("Running", 0))
            (folder / "stop.request").touch()
            self.assertEqual(service_status(self.config, path), ("Stopping", 1))

    # A clock step or unreadable reboot record cannot spend or erase the reboot budget.
    def test_clock_steps_and_corruption_defer_router_reboot(self):
        from unittest.mock import patch
        from core.service_control import recover_router

        folder = Path(self.temp.name)
        record = folder / "recovery.json"
        wall = 1770000000
        with (
            patch("targets.advantech.adapter.reboot_router") as reboot,
            patch("core.service_control.time.monotonic", return_value=5000),
        ):
            self.assertTrue(recover_router(self.config, "stall", now=wall))
            old = record.read_bytes()
            for now in (0, wall - 3600, wall + 3600):
                self.assertFalse(
                    recover_router(self.config, "stall", now=now, clock_offset=wall - 5000)
                )
                self.assertEqual(record.read_bytes(), old)
            self.assertFalse(recover_router(self.config, "stall", now=wall - 1))
            self.assertTrue((folder / "recovery-error.txt").is_file())
            self.assertTrue(
                recover_router(
                    self.config, "stall", now=wall + 3600, clock_offset=wall + 3600 - 5000
                )
            )
            record.write_text("corrupt")
            Path(str(record) + ".bak").write_text("corrupt")
            self.assertFalse(recover_router(self.config, "stall", now=wall + 7200))
            self.assertEqual(record.read_text(), "corrupt")
            self.assertEqual(reboot.call_count, 2)

    # Built-in native acquisition is a normal call; only the device/selector boundaries are mocked.
    def test_standard_reader_runs_in_monitor_process(self):
        from unittest.mock import patch
        from core.monitor_service import read_once

        record = {"ok": True, "inputs": {"high_water": True}}
        with (
            patch("targets.advantech.adapter.serial_lease") as lease,
            patch("core.panel_input_reader.rtu_read", return_value=record) as reader,
            patch("core.system_information.command_output") as command,
        ):
            self.assertIs(read_once(self.config), record)
            lease.assert_called_once_with(self.config["reader"]["device"])
            self.assertEqual(reader.call_args.args[0]["mapping"], self.config["reader"]["mapping"])
            command.assert_not_called()
            reader.side_effect = TimeoutError("serial timeout")
            failure = read_once(self.config)
            self.assertFalse(failure["ok"])
            self.assertEqual(failure["failure_source"], "das")
            self.assertEqual(failure["failure_category"], "timeout")
            command.assert_not_called()

    # Even the delivered native test package must exercise the exact output boundary without energizing it.
    def test_qualified_cold_reset_command(self):
        from unittest.mock import call, patch
        from targets.advantech.adapter import reboot_router
        from core.power_cycle import ready

        c = {"target": "advantech", "hardware_checks": {"power_cycle_verified": True}}
        self.assertFalse(ready(c))
        c["power_cycle_output_active"] = 0
        self.assertTrue(ready(c))
        with (
            patch(
                "core.system_information.command_output",
                return_value={"exit_code": 0, "output": ""},
            ) as cmd,
            patch("time.sleep") as wait,
        ):
            with self.assertRaisesRegex(RuntimeError, "did not interrupt"):
                reboot_router(c)
            self.assertEqual(
                cmd.call_args_list,
                [
                    call(["io", "set", "out0", "0"], timeout=2, limit=128),
                    call(["io", "set", "out0", "1"], timeout=2, limit=128),
                ],
            )
            self.assertEqual(wait.call_args_list, [call(1), call(15)])

    # The timer starts once, feeds only on progress and never opens the flash budget.
    def test_watchdog_is_independent_of_software_recovery(self):
        from unittest.mock import Mock, patch, call
        from core.service_control import FirmwareWatchdog

        timer = Mock()
        with (
            patch("core.service_control.time.monotonic", return_value=1000) as mono,
            patch(
                "core.service_control.recovery_state", side_effect=AssertionError("budget accessed")
            ),
        ):
            guard = FirmwareWatchdog(self.config, timer)
            self.assertEqual(timer.call_args_list, [call(360)])
            guard.refresh(1000)
            mono.return_value = 1016
            guard.refresh(1016)
            mono.return_value = 1032
            guard.refresh(1016)
            self.assertEqual(timer.call_args_list, [call(360), call(360)])
            self.assertTrue(guard.close())
            self.assertEqual(timer.call_args, call(0))
        self.assertFalse((Path(self.temp.name) / "recovery.json").exists())

    # Malformed history, exhausted quotas and implausible clocks restrict software resets only.
    def test_watchdog_works_without_reboot_allowance(self):
        from unittest.mock import Mock, patch
        from core.durable_records import write_pair
        from core.service_control import FirmwareWatchdog, authorize_recovery

        path = Path(self.temp.name) / "recovery.json"
        now = 1770000000
        write_pair(path, {"attempts": [now - 9000, now - 5000, now - 1000]}, legacy=True)
        for case in ("quota", "clock", "damaged"):
            if case == "damaged":
                for slot in (path, Path(str(path) + ".bak")):
                    slot.write_text("corrupt")
            self.assertFalse(
                authorize_recovery(self.config, "stall", now=1 if case == "clock" else now)
            )
            control = Mock()
            with patch("core.service_control.time.monotonic", return_value=1000) as mono:
                guard = FirmwareWatchdog(self.config, control)
                mono.return_value = 1016
                guard.refresh(1016)
                self.assertEqual([c.args[0] for c in control.call_args_list], [360, 360])
                self.assertTrue(guard.close())

    # Uncertain arm and stop outcomes remain visible across supervisor loss in the same boot.
    def test_stop_reports_pending_watchdog_after_supervisor_exits(self):
        from unittest.mock import Mock, patch
        from core.service_control import FirmwareWatchdog, stop_service

        folder = Path(self.temp.name)
        control = Mock(
            side_effect=[RuntimeError("arm timeout"), RuntimeError("disarm rejected"), None]
        )
        guard = FirmwareWatchdog(self.config, control)
        self.assertFalse(guard.close())
        with patch("core.target_protocol.hook", return_value=lambda config: None):
            with self.assertRaisesRegex(RuntimeError, "disarm unconfirmed"):
                stop_service(self.config, folder / "config.json")
        with (
            patch("core.target_protocol.hook", return_value=lambda config: control),
            patch("time.sleep"),
        ):
            stop_service(self.config, folder / "config.json")
        self.assertEqual([c.args[0] for c in control.call_args_list], [360, 0, 0])
        self.assertFalse((folder / "watchdog.active").exists())

    # A temporary vendor failure does not suspend a possibly live timer or stop future feeds.
    def test_watchdog_retries_with_fresh_progress(self):
        from unittest.mock import Mock, patch
        from core.service_control import FirmwareWatchdog

        control = Mock(side_effect=[None, RuntimeError("busy"), None, None])
        with patch("core.service_control.time.monotonic", return_value=1000) as mono:
            guard = FirmwareWatchdog(self.config, control)
            mono.return_value = 1016
            guard.refresh(1016)
            mono.return_value = 1032
            guard.refresh(1016)
            guard.refresh(1032)
            self.assertEqual([c.args[0] for c in control.call_args_list], [360, 360, 360])
            self.assertTrue(guard.close())

    # Without the utility, an outstanding boot-local registration cannot be cleared.
    def test_missing_watchdog_utility_cannot_disarm_prior_registration(self):
        from core.service_control import FirmwareWatchdog

        self.assertTrue(FirmwareWatchdog(self.config, None).close())
        (Path(self.temp.name) / "watchdog.active").touch()
        self.assertFalse(FirmwareWatchdog(self.config, None).close())

    # The actual hook runs independently of a blocked admin request and rejects overflow.
    def test_native_hook_admits_while_admin_is_busy(self):
        from concurrent.futures import ThreadPoolExecutor
        import subprocess
        import sys
        from unittest.mock import patch
        from core.administration import Control, LocalServer, request
        from core.sms_queues import Incoming

        path = Path(self.temp.name) / "config.json"
        path.write_text(json.dumps(self.config))
        control = Control(self.engine, path)
        accepted = []
        incoming = Incoming(lambda sender, message: accepted.append((sender, message)), capacity=1)
        admin = LocalServer(control, incoming)
        self.addCleanup(admin.close)
        sms = LocalServer(control, incoming, sms_only=True)
        self.addCleanup(sms.close)
        entered, release = threading.Event(), threading.Event()

        def blocked_admin(*_):
            entered.set()
            if not release.wait(5):
                raise TimeoutError("Admin fixture was not released")
            return {"completed": True}

        def hook(flag, words):
            return subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "targets.advantech.adapter",
                    "--config",
                    str(path),
                    "sms-hook",
                    "--",
                    flag,
                    "2065550101",
                    *words,
                ],
                capture_output=True,
                text=True,
                timeout=4,
            )

        with (
            patch.object(control, "handle", side_effect=blocked_admin),
            ThreadPoolExecutor(1) as clients,
        ):
            pending = clients.submit(request, self.config, "state")
            try:
                self.assertTrue(entered.wait(2))
                six = "ONE TWO THREE FOUR FIVE SIX".split()
                seven = six + ["SEVEN"]
                first = hook("0", six)
                self.assertEqual(first.returncode, 0, first.stderr)
                overflow = hook("1", seven)
                self.assertEqual(overflow.returncode, 1)
                self.assertIn("did not confirm admission", overflow.stderr)
                self.assertNotIn("SEVEN", overflow.stderr)
                self.assertTrue(incoming.process_one())
                second = hook("1", seven)
                self.assertEqual(second.returncode, 0, second.stderr)
                self.assertTrue(incoming.process_one())
            finally:
                release.set()
            self.assertEqual(pending.result(2), {"completed": True})
        self.assertEqual(
            accepted, [("+12065550101", " ".join(six)), ("+12065550101", " ".join(seven))]
        )
        sms.close()
        self.assertEqual(hook("0", six).returncode, 1)
