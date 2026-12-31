"""Target adapters meet the written contract; hook mistakes fail at selection."""

from types import SimpleNamespace
import unittest

from core import target_protocol
from core.target_protocol import check, hook


def adapter(**extra):
    base = dict(
        __name__="fake.adapter",
        HOOKS=frozenset(),
        CAPABILITIES=frozenset(),
        start=lambda *a, **k: None,
        read_inputs=lambda c: {},
        reboot_router=lambda c: None,
        send=lambda *a: "OK",
        SMS_MODE="TEST_ONLY",
    )
    base.update(extra)
    return SimpleNamespace(**base)


class TargetProtocolTests(unittest.TestCase):
    def test_both_adapters_meet_the_contract(self):
        from targets.advantech import adapter as advantech
        from targets.simulator import adapter as simulator

        for module in (advantech, simulator):
            with self.subTest(module=module.__name__):
                self.assertIs(check(module), module)

    def test_contract_problems_are_reported(self):
        cases = {
            "missing required function start": adapter(start=None),
            "HOOKS must be a frozenset": adapter(HOOKS={"run_host"}),
            "unknown hook system_observation": adapter(HOOKS=frozenset({"system_observation"})),
            "declared hook validate_config is not a function": adapter(
                HOOKS=frozenset({"validate_config"})
            ),
            "hook create_clock is defined but not listed": adapter(create_clock=lambda c: None),
            "missing transport attribute SMS_MODE": adapter(SMS_MODE=None),
            "unknown capability simulated": adapter(CAPABILITIES=frozenset({"simulated"})),
            "CAPABILITIES must be a frozenset": adapter(CAPABILITIES=["automatic_reboot"]),
        }
        del cases["missing transport attribute SMS_MODE"].SMS_MODE
        for message, module in cases.items():
            with self.subTest(message=message):
                with self.assertRaisesRegex(TypeError, message):
                    check(module)

    # Check the actual factory products at construction.
    def test_provider_contracts(self):
        from core.target_protocol import check_provider, check_transport

        with self.assertRaisesRegex(TypeError, "missing callable"):
            check_provider(object(), ("time", "monotonic"), "Clock")
        with self.assertRaisesRegex(TypeError, "SMS_MODE"):
            check_transport(SimpleNamespace(send=lambda *args: None))

    def test_hook_lookup(self):
        module = adapter(HOOKS=frozenset({"create_clock"}), create_clock=lambda c: "clock")
        self.assertEqual(hook(module, "create_clock")("c"), "clock")
        self.assertIsNone(hook(module, "validate_config"))
        with self.assertRaises(KeyError):
            hook(module, "create_clocks")

    # Capabilities replace target-name comparisons; a config naming no target has none.
    def test_capability_lookup(self):
        from core.target_selection import capable

        self.assertTrue(capable({"target": "advantech"}, "automatic_reboot"))
        self.assertFalse(capable({"target": "simulator"}, "automatic_reboot"))
        self.assertTrue(capable({"target": "simulator"}, "simulated_equipment"))
        self.assertFalse(capable({}, "simulated_equipment"))
        with self.assertRaises(KeyError):
            capable({"target": "advantech"}, "automatic_reboots")

    def test_contract_lists_are_disjoint(self):
        self.assertFalse(set(target_protocol.REQUIRED) & set(target_protocol.OPTIONAL))


if __name__ == "__main__":
    unittest.main()


class AcquisitionTests(unittest.TestCase):
    def test_injected_observation_reaches_diagnostic(self):
        """A one-shot run uses the selected input and reports its original failure."""
        from contextlib import redirect_stdout
        import io
        import json
        from core.monitor_service import run_owned
        from core.target_selection import target_for
        from tests.private_station import private_root, standalone

        root = private_root(self)
        config = standalone(root)
        record = {"ok": False, "error": "Reader unavailable"}

        def read(config: dict) -> dict:
            """Return a single synthetic failure without accessing a serial device."""
            self.assertEqual(config["station_role"], "standalone")
            return record

        with redirect_stdout(io.StringIO()) as stream:
            run_owned(
                root / "config.json", config, target_for(config), root / "ram", True, reader=read
            )
        self.assertEqual(json.loads(stream.getvalue())["acquisition"], record)

    def test_lost_assignment_blocks_external_and_direct_readers(self):
        """An external command must not bypass the commissioning guard."""
        from unittest.mock import patch
        from core.monitor_service import read_once
        from core.panel_input_reader import acquire

        config = {
            "station_role": "standalone",
            "recovery_flags": ["commissioning"],
            "reader_command": ["external-reader"],
        }
        with patch("core.system_information.command_output") as command:
            self.assertEqual(read_once(config), acquire(config))
            self.assertFalse(read_once(config)["ok"])
            command.assert_not_called()
