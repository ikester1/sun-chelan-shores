"""Monitor power-cycle policy uses one durable budget and a qualified output only."""

from datetime import datetime
from pathlib import Path
import tempfile
import json
import time
import unittest
from unittest.mock import call, patch
from zoneinfo import ZoneInfo

from core.power_cycle import ANNUAL_REASON, DAS_REASON, annual_window, ready
from core.service_control import authorize_recovery, planned_available, FirmwareWatchdog


class PowerCycleTests(unittest.TestCase):
    # Dates are local, staggered, and do not run before or after the morning window.
    def test_annual_window(self):
        zone = ZoneInfo("America/Los_Angeles")
        for role, day in (("lakeside", 3), ("sand_filter", 10)):
            c = {"station_role": role, "display_timezone": str(zone)}
            for hour, expected in ((3, None), (4, 2026), (5, None)):
                self.assertEqual(
                    annual_window(c, datetime(2026, 12, day, hour, 15, tzinfo=zone).timestamp()),
                    expected,
                )
            self.assertIsNone(
                annual_window(c, datetime(2026, 12, day + 1, 4, tzinfo=zone).timestamp())
            )
        self.assertIsNone(
            annual_window(
                {"station_role": "standalone"}, datetime(2026, 12, 3, 4, tzinfo=zone).timestamp()
            )
        )

    # An annual attempt survives a subsequent DAS attempt and independent watchdog restart.
    def test_durable_shared_budget_and_annual_once(self):
        from core.durable_records import read_pair

        with tempfile.TemporaryDirectory() as folder:
            c = {
                "target": "simulator",
                "subscriptions_file": str(Path(folder) / "phones"),
                "volatile_directory": folder,
            }
            now = 1796299200.0
            annual = {"reason": ANNUAL_REASON, "annual_year": 2026}
            self.assertTrue(planned_available(c, annual, now=now))
            self.assertTrue(authorize_recovery(c, ANNUAL_REASON, now=now, annual_year=2026))
            self.assertFalse(planned_available(c, annual, now=now + 3600))
            self.assertFalse(authorize_recovery(c, ANNUAL_REASON, now=now + 3600, annual_year=2026))
            self.assertFalse(planned_available(c, {"reason": DAS_REASON}, now=now + 30))
            self.assertTrue(authorize_recovery(c, DAS_REASON, now=now + 3600))
            with (
                patch("core.service_control.time.time", return_value=now + 7200),
                patch("core.service_control.time.monotonic", return_value=100),
            ):
                control = lambda _: None
                watchdog = FirmwareWatchdog(c, control)
                watchdog.refresh(99)
                self.assertTrue(watchdog.armed)
                FirmwareWatchdog(c, control)
            record = read_pair(Path(folder) / "recovery.json", legacy=True)[1]
            self.assertEqual(record["annual_year"], 2026)
            self.assertEqual(len(record["attempts"]), 2)

    # Commissioning must determine physical polarity; both choices invoke one pulse only.
    def test_native_output_and_no_duplicate_trigger(self):
        from targets.advantech.adapter import reboot_router

        c = {"target": "advantech", "hardware_checks": {"power_cycle_verified": True}}
        self.assertFalse(ready(c))
        for active in (0, 1):
            c["power_cycle_output_active"] = active
            self.assertTrue(ready(c))
            with (
                patch(
                    "core.system_information.command_output",
                    return_value={"exit_code": 0, "output": ""},
                ) as cmd,
                patch("time.sleep") as delay,
            ):
                with self.assertRaisesRegex(RuntimeError, "did not interrupt"):
                    reboot_router(c)
                self.assertEqual(
                    cmd.call_args_list,
                    [
                        call(["io", "set", "out0", str(active)], timeout=2, limit=128),
                        call(["io", "set", "out0", str(1 - active)], timeout=2, limit=128),
                    ],
                )
                self.assertEqual(delay.call_args_list, [call(1), call(15)])
        c["_configuration_lost"] = True
        self.assertFalse(ready(c))

    # A partially failed assertion still releases the output; never retry the pulse.
    def test_assertion_failure_releases(self):
        from targets.advantech.adapter import reboot_router

        c = {
            "target": "advantech",
            "hardware_checks": {"power_cycle_verified": True},
            "power_cycle_output_active": 0,
        }
        with (
            patch(
                "core.system_information.command_output",
                side_effect=[OSError("uncertain"), {"exit_code": 0, "output": ""}],
            ) as cmd,
            patch("time.sleep"),
        ):
            with self.assertRaisesRegex(RuntimeError, "uncertain"):
                reboot_router(c)
            self.assertEqual(cmd.call_count, 2)

    # Only a continuous acquisition failure outside a visit can trigger recovery.
    def test_das_requires_five_continuous_minutes(self):
        from core.power_cycle import Planner
        from types import SimpleNamespace

        engine = SimpleNamespace(
            c={
                "target": "advantech",
                "hardware_checks": {"power_cycle_verified": True},
                "power_cycle_output_active": 0,
                "commissioning_enabled": True,
            },
            monitor_setup=SimpleNamespace(out_of_service=False),
            visits=SimpleNamespace(active=lambda wall: False),
        )
        planner = Planner()
        failed = {"ok": False, "failure_source": "das"}
        self.assertIsNone(planner.observe(engine, failed, 0, 1))
        self.assertIsNone(planner.observe(engine, {"ok": False}, 0, 301))
        self.assertIsNone(planner.observe(engine, failed, 0, 302))
        self.assertIsNone(planner.observe(engine, failed, 0, 601))
        self.assertEqual(planner.observe(engine, failed, 0, 602), {"reason": DAS_REASON})
        engine.visits.active = lambda wall: True
        self.assertIsNone(planner.observe(engine, failed, 0, 1000))

    # Subtracting these fractional timestamps rounds the elapsed time below 300 seconds.
    def test_das_fractional_deadline(self):
        from core.power_cycle import Planner
        from math import nextafter
        from types import SimpleNamespace

        engine = SimpleNamespace(
            c={"target": "simulator"},
            monitor_setup=SimpleNamespace(out_of_service=False),
            visits=SimpleNamespace(active=lambda wall: False),
        )
        planner = Planner()
        failed = {"ok": False, "failure_source": "das"}
        start = 254.002
        deadline = start + 300
        self.assertIsNone(planner.observe(engine, failed, 0, start))
        self.assertIsNone(planner.observe(engine, failed, 0, nextafter(deadline, 0)))
        self.assertEqual(planner.observe(engine, failed, 0, deadline), {"reason": DAS_REASON})


class RevocablePlanTests(unittest.TestCase):
    # Build one real isolated publication and an intact, commissioned timer configuration.
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.health = self.folder / "health.json"
        self.budget = self.folder / "recovery.json"
        self.config = {
            "target": "advantech",
            "hardware_checks": {"power_cycle_verified": True},
            "power_cycle_output_active": 0,
            "commissioning_enabled": True,
            "subscriptions_file": str(self.folder / "phones"),
            "volatile_directory": temporary.name,
        }
        now = time.monotonic()
        self.report = {
            "plan_id": 1,
            "monotonic": now,
            "inspector": now,
            "planned_recovery": {"reason": DAS_REASON},
        }
        self.publish()

    # Simulate an atomic replacement already visible at the next observation.
    def publish(self, **changes):
        self.health.write_text(json.dumps({**self.report, **changes}))

    # Enter through the same decision boundary as the supervisor and hosted simulator.
    def reserve(self, stopping=False):
        from core.service_control import reserve_plan

        return reserve_plan(self.config, self.health, self.report, lambda: stopping)

    # Changed requests, same-looking replacement requests and stale readings all cancel.
    def test_revocation_before_authorization(self):
        for changes in (
            {"planned_recovery": None},
            {"plan_id": 3},
            {"plan_id": True},
            {"planned_recovery": {"reason": "unknown"}},
            {"inspector": time.monotonic() - 12},
            {"monotonic": time.monotonic() + 90},
        ):
            self.publish(**changes)
            self.assertFalse(self.reserve(), changes)
        self.health.write_text("{")
        self.assertFalse(self.reserve())
        self.publish()
        self.assertFalse(self.reserve(stopping=True))
        self.config["setup_pending"] = True
        self.assertFalse(self.reserve())
        self.config.pop("setup_pending")
        self.config["commissioning_enabled"] = False
        self.assertFalse(self.reserve())
        self.assertFalse(self.budget.exists())

    # A withdrawal while reading checked history must not spend a slot.
    def test_revocation_during_budget_read(self):
        from core import service_control

        original = service_control.recovery_state

        # Simulate new evidence becoming visible during the final flash read.
        def withdraw(*args):
            state = original(*args)
            if checked.call_count == 2:
                self.publish(planned_recovery=None)
            return state

        with patch.object(service_control, "recovery_state", side_effect=withdraw) as checked:
            self.assertFalse(self.reserve())
        self.assertEqual(checked.call_count, 2)
        self.assertFalse(self.budget.exists())

    # A late revocation after durable commitment keeps the charge but suppresses dispatch.
    def test_revocation_during_reservation(self):
        from core import durable_records

        original = durable_records.write_pair

        # Keep the actual write and change only the concurrent acquisition evidence.
        def withdraw(*args, **kwargs):
            original(*args, **kwargs)
            self.publish(planned_recovery=None)

        with patch.object(durable_records, "write_pair", side_effect=withdraw):
            self.assertFalse(self.reserve())
        self.assertEqual(len(durable_records.read_pair(self.budget, legacy=True)[1]["attempts"]), 1)

    # A new healthy marker can renew the same uninterrupted intent.
    def test_valid_continuous_request(self):
        self.publish(monotonic=time.monotonic())
        self.assertTrue(self.reserve())
        self.assertFalse(self.reserve())

    # The clock and local window remain mandatory at the final native decision.
    def test_annual_clock_permission(self):
        from core.service_control import plan_eligible

        wall = datetime(2026, 12, 3, 4, 15, tzinfo=ZoneInfo("America/Los_Angeles")).timestamp()
        request = {"reason": ANNUAL_REASON, "annual_year": 2026}
        self.config.update(station_role="lakeside")
        self.assertTrue(plan_eligible(self.config, request, wall))
        self.assertFalse(plan_eligible(self.config, request, wall + 3600))
