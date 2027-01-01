"""The visitor listener binds the sticker's fixed address; configuration only enables it."""

import json
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from core.configuration import load
from core.local_access import MONITOR_ADDRESS, MONITOR_PORT, MONITOR_URL


class LocalAccessTests(unittest.TestCase):
    def test_address_and_port_come_from_the_url(self):
        self.assertEqual(f"http://{MONITOR_ADDRESS}:{MONITOR_PORT}/", MONITOR_URL)

    def load_with(self, **settings):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "config.json"
            template = json.loads(Path("targets/advantech/config.json").read_text())
            path.write_text(json.dumps({**template, **settings}))
            return load(path)

    # An older address setting is converted only when it matches the sticker.
    def test_legacy_address_setting(self):
        config = self.load_with(local_wifi_address=MONITOR_ADDRESS)
        self.assertIs(config["local_wifi_enabled"], True)
        self.assertNotIn("local_wifi_address", config)
        self.assertIs(self.load_with(local_wifi_address="")["local_wifi_enabled"], False)
        self.assertIs(self.load_with()["local_wifi_enabled"], False)
        with self.assertRaises(ValueError):
            from core.configuration import upgrade_local_wifi

            upgrade_local_wifi({"local_wifi_address": "192.168.2.1"})

    # The adapter starts the listener on the fixed address only when enabled.
    def test_adapter_uses_fixed_address(self):
        from targets.advantech import adapter

        with patch("targets.advantech.local_wifi.start_listener", return_value="close") as start:
            from threading import RLock

            engine = SimpleNamespace(
                c={"local_wifi_enabled": True}, control=SimpleNamespace(lock=RLock())
            )
            self.assertEqual(adapter.start(engine, None, run_worker="worker"), "close")
            start.assert_called_once_with(engine.c, MONITOR_ADDRESS, "worker")
            self.assertEqual(engine.control.local_wifi_status, "Listening")
            start.side_effect = OSError("address unavailable")
            self.assertTrue(adapter.start(engine, None)())
            self.assertIn("Check the ETH0 address", engine.control.local_wifi_status)
            start.reset_mock()
            adapter.start(SimpleNamespace(c={"local_wifi_enabled": False}), None)()
            start.assert_not_called()

    def test_protected_listener_setting_survives_restart(self):
        """Verify token checks, saved vs active settings and both restart directions."""
        from core.administration import Control
        from core.monitoring_engine import Engine
        from core.configuration import write

        with tempfile.TemporaryDirectory(dir="/dev/shm") as folder:
            path = Path(folder) / "config.json"
            config = self.load_with()
            config.update(
                volatile_directory=folder,
                subscriptions_file=str(path.with_name("phones")),
                counter_snapshot_directory=str(path.with_name("meters")),
            )
            write(path, config)
            for enabled in (True, False):
                engine = Engine(load(path))
                control = Control(engine, path)
                changes = {"local_wifi_enabled": enabled}
                with self.assertRaises(PermissionError):
                    control.handle("save_settings", changes)
                for invalid in ({"local_wifi_enabled": 1}, {"local_wifi_address": "localhost"}):
                    with self.assertRaises(ValueError):
                        control.handle("save_settings", invalid, control.csrf)
                result = control.handle("save_settings", changes, control.csrf)
                self.assertTrue(result["restart_required"])
                self.assertIs(engine.c["local_wifi_enabled"], not enabled)
                self.assertIs(control.settings()["local_wifi_enabled"], enabled)
                self.assertIs(load(path)["local_wifi_enabled"], enabled)

    def test_slow_headers_expire_even_with_continuous_input(self):
        """Each underlying read must honor the original deadline, including within a line."""
        import io
        from targets.advantech.local_wifi import _TimedInput

        class Trickle(io.BytesIO):
            """Supply one more byte on every socket read without triggering idle timeout."""

            def readinto(self, buffer):
                """Keep the request line open across the deadline."""
                return super().readinto(memoryview(buffer)[:1])

        peer = SimpleNamespace(settimeout=lambda value: None)
        with patch("targets.advantech.local_wifi.time.monotonic", side_effect=[0, 1, 9, 11]):
            with io.BufferedReader(_TimedInput(Trickle(b"GET /"), peer)) as reader:
                with self.assertRaises(TimeoutError):
                    reader.readline()

    def test_listener_binds_fixed_port(self):
        from targets.advantech.local_wifi import start_listener

        fake = SimpleNamespace(timeout=0, server_close=lambda: None)
        with (
            patch("targets.advantech.local_wifi.HTTPServer", return_value=fake) as server,
            patch("targets.advantech.local_wifi.Thread"),
        ):
            start_listener({}, MONITOR_ADDRESS)
        self.assertEqual(server.call_args.args[0], (MONITOR_ADDRESS, MONITOR_PORT))


if __name__ == "__main__":
    unittest.main()
