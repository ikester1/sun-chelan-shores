"""Every copy of the router's install paths and the visitor port agrees.

The firmware runs the etc/ scripts directly, so they keep literal paths
instead of sourcing a shared file. This test holds them, the CGI wrapper,
the configuration template and the adapter to the one declaration in
targets/advantech/adapter.py.
"""

from pathlib import Path
import json
import os
import subprocess
import sys
import re
import stat
import tempfile
import unittest
from unittest.mock import patch

from core.local_access import MONITOR_PORT
from core.web_pages import render_page
from targets.advantech import adapter, bindings

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    *sorted((ROOT / "targets/advantech/etc").iterdir()),
    ROOT / "targets/advantech/www/index.cgi",
    ROOT / "targets/advantech/config.json",
    ROOT / "targets/advantech/adapter.py",
    ROOT / "targets/advantech/bindings.py",
    ROOT / "core/diagnostics.py",
]


class AdvantechPathTests(unittest.TestCase):
    def test_install_paths_match_the_adapter(self):
        self.assertEqual(adapter.CONFIG, adapter.DATA + "/config.json")
        config = json.loads((ROOT / "targets/advantech/config.json").read_text())
        for key, value in bindings.installed_runtime().items():
            self.assertEqual(config[key], value)
        self.assertEqual(config["subscriptions_file"], bindings.DATA + "/subscriptions.txt")
        self.assertEqual(config["counter_snapshot_directory"], bindings.DATA + "/counters")
        self.assertEqual(bindings.materialize_release.__module__, "targets.advantech.bindings")
        for path in FILES:
            text = path.read_text(encoding="utf-8")
            for found in re.findall(r"/opt/septic[_-]\w+", text):
                with self.subTest(file=path.name, path=found):
                    self.assertEqual(found, adapter.BASE)
            for found in re.findall(r"/var/data/septic[_-][\w-]+", text):
                with self.subTest(file=path.name, path=found):
                    self.assertEqual(found, adapter.DATA)

    def test_pages_use_the_sticker_port(self):
        for name in ("core/web/visitor.html", "core/web/administration.html"):
            source = (ROOT / name).read_text(encoding="utf-8")
            self.assertNotIn("8080", source, name)
            self.assertIn(
                f"'{MONITOR_PORT}'" if "visitor" in name else f":{MONITOR_PORT}/",
                render_page(ROOT / name),
            )

    # Hook publication preserves the executable firmware contract and any prior complete hook on error.
    def test_atomic_receive_hook_publication(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sms"
            adapter.install_receive_hook(path)
            installed = path.read_text()
            self.assertIn('sms-hook -- "$@"\n', installed)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o700)
            with patch(
                "targets.advantech.adapter.os.replace", side_effect=OSError("replace failed")
            ):
                with self.assertRaisesRegex(OSError, "replace failed"):
                    adapter.install_receive_hook(path)
            self.assertEqual(path.read_text(), installed)
            self.assertEqual(list(path.parent.iterdir()), [path])
            adapter.remove_receive_hook(path)
            self.assertFalse(path.exists())

    # Existing foreign files, including a hook that appears during staging, stay intact.
    def test_receive_hook_preserves_foreign_files(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sms"

            def another_publisher(*_):
                path.write_text("#!/bin/sh\n# other application\n")
                raise FileExistsError(path)

            with patch("targets.advantech.adapter.os.link", side_effect=another_publisher):
                with self.assertRaisesRegex(RuntimeError, "belongs to another application"):
                    adapter.install_receive_hook(path)
            adapter.remove_receive_hook(path)
            self.assertIn("other application", path.read_text())
            self.assertEqual(list(path.parent.iterdir()), [path])
            path.unlink()
            path.symlink_to(Path(folder) / "missing")
            with self.assertRaisesRegex(RuntimeError, "belongs to another application"):
                adapter.install_receive_hook(path)
            adapter.remove_receive_hook(path)
            self.assertTrue(path.is_symlink())


class NativeAdmissionTests(unittest.TestCase):
    # Bind the actual CLI to disposable native paths, never a real hook, utility or supervisor.
    STUB = """
import sys
from pathlib import Path
from unittest.mock import Mock
from core import build_target
build_target.DEFAULT_TARGET = 'advantech'
build_target.IMPLEMENTED_TARGETS = ('advantech',)
from targets.advantech import bindings
bindings.CONFIG, bindings.RAM, entry = sys.argv[1:4]
del sys.argv[1:4]
from targets.advantech import adapter
from core import service_control, diagnostics
adapter.SMS_HOOK_PATH = Path(bindings.CONFIG).with_name('sms')
adapter.validate_config = diagnostics.preflight = service_control.start_service = Mock(
    side_effect=AssertionError('No hardware access or startup expected'))
adapter.subprocess.run = Mock(side_effect=AssertionError('No lifecycle request expected'))
raise SystemExit({'native': adapter.main, 'core': service_control.main, 'check': diagnostics.main}[entry]())
"""

    # Use separate installed and custom RAM folders to detect cross-installation routing.
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(dir="/dev/shm")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.installed = self.root / "installed.json"
        self.runtime = self.root / "installed"
        self.runtime.mkdir()
        self.hook = self.root / "sms"
        self.config = json.loads((ROOT / "targets/advantech/config.json").read_text())
        self.config.update(
            volatile_directory=str(self.runtime),
            admin_users=["operator"],
            subscriptions_file=str(self.root / "phones"),
            counter_snapshot_directory=str(self.root / "counters"),
        )
        self.installed.write_text(json.dumps(self.config))

    # Run outside the writer process so nested transaction handling cannot hide a lock wait.
    def invoke(self, path, *args, entry="native", user="operator"):
        body = json.dumps(
            {"action": "lifecycle", "data": {"operation": "stop"}, "token": "invalid"}
        )
        env = dict(
            os.environ,
            REQUEST_METHOD="POST",
            REMOTE_USER=user,
            QUERY_STRING="api=1",
            CONTENT_TYPE="application/json",
            CONTENT_LENGTH=str(len(body)),
        )
        return subprocess.run(
            [
                sys.executable,
                "-B",
                "-c",
                self.STUB,
                str(self.installed),
                str(self.runtime),
                entry,
                "--config",
                str(path),
                *args,
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            input=body,
            env=env,
            timeout=4,
        )

    # A settings commit cannot hold SMS or stop/status/uninstall behind its transaction.
    def test_native_routing_during_configuration_commit(self):
        from types import SimpleNamespace
        from core import configuration
        from core.administration import LocalServer
        from core.sms_queues import Incoming

        for installed in (True, False):
            with self.subTest(installed=installed):
                path = self.installed if installed else self.root / "other.json"
                runtime = self.runtime if installed else self.root / "other"
                runtime.mkdir(exist_ok=True)
                config = dict(self.config, volatile_directory=str(runtime))
                if installed:
                    path.unlink()  # Even unreadable settings must not break the fixed endpoints.
                else:
                    path.write_text(json.dumps(config))
                adapter.install_receive_hook(self.hook)
                accepted = []
                incoming = Incoming(
                    lambda sender, message, accepted=accepted: accepted.append((sender, message))
                )
                server = LocalServer(
                    SimpleNamespace(engine=SimpleNamespace(c=config)), incoming, sms_only=True
                )
                try:
                    with configuration.transaction(path):
                        result = self.invoke(path, "sms-hook", "--", "0", "2065550101", "STATUS")
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertTrue(incoming.process_one())
                        self.assertEqual(accepted, [("+12065550101", "STATUS")])
                        for entry, prefix in (("native", ["service"]), ("core", [])):
                            status = self.invoke(path, *prefix, "status", entry=entry)
                            self.assertEqual(status.stdout.strip(), "Stopped", status.stderr)
                            stop = self.invoke(path, *prefix, "stop", entry=entry)
                            self.assertEqual(stop.returncode, 0, stop.stderr)
                        result = self.invoke(path, "service", "uninstall")
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertEqual(self.hook.exists(), not installed)
                finally:
                    server.close()

    # CGI cannot substitute root while busy, ignore the configured user list or skip CSRF.
    def test_start_and_cgi_refuse_busy_settings(self):
        from core import configuration

        with configuration.transaction(self.installed):
            busy = self.invoke(self.installed, "cgi")
            self.assertIn("503 Service Unavailable", busy.stdout)
            self.assertFalse((self.runtime / "admin-token").exists())
            for entry, args in (
                ("native", ["service", "start"]),
                ("core", ["restart"]),
                ("check", []),
            ):
                result = self.invoke(self.installed, *args, entry=entry)
                self.assertEqual(result.returncode, 1)
                self.assertNotIn("Traceback", result.stderr)
        denied = self.invoke(self.installed, "cgi", user="root")
        self.assertIn("403 Forbidden", denied.stdout)
        self.assertFalse((self.runtime / "admin-token").exists())
        stale = self.invoke(self.installed, "cgi")
        self.assertIn("403 Forbidden", stale.stdout)
        self.assertTrue((self.runtime / "admin-token").exists())
        self.installed.write_text(json.dumps(dict(self.config, admin_users="operator")))
        self.assertIn(
            "503 Service Unavailable", self.invoke(self.installed, "cgi", user="oper").stdout
        )

    # A directory symlink for the persistent partition still selects the installed endpoint.
    def test_fixed_runtime_through_data_mount_alias(self):
        from core import configuration

        alias = self.root / "data"
        alias.symlink_to(self.root, target_is_directory=True)
        with (
            patch.object(bindings, "CONFIG", str(alias / self.installed.name)),
            patch.object(bindings, "RAM", str(self.runtime)),
        ):
            self.installed.unlink()
            self.assertEqual(
                configuration.service_config(self.installed, "stop"), bindings.installed_runtime()
            )

    # A changed installed route must not launch. An unproven custom route cannot claim its RAM.
    def test_reject_misdirected_commands(self):
        from core import configuration, durable_records

        private = self.root / "private.json"
        with (
            patch.object(bindings, "CONFIG", str(self.installed)),
            patch.object(bindings, "RAM", str(self.runtime)),
        ):
            other = dict(self.config, volatile_directory=str(self.root / "elsewhere"))
            self.installed.write_text(json.dumps(other))
            for operation in ("start", "restart", "cgi", "supervise", "monitor"):
                with self.assertRaisesRegex(ValueError, "installed monitor runtime"):
                    configuration.service_config(self.installed, operation)
            with self.assertRaisesRegex(ValueError, "No valid local copy"):
                adapter.native_config(private, "stop")
            private.write_text(durable_records.encode(1, self.config))
            with self.assertRaisesRegex(ValueError, "installed monitor runtime"):
                adapter.native_config(private, "sms-hook")
            Path(str(private) + ".bak").write_text(durable_records.encode(2, other))
            with self.assertRaisesRegex(ValueError, "Conflicting monitor runtime"):
                adapter.native_config(private, "uninstall")
        simulator = ROOT / "targets/simulator/config.json"
        for operation in ("status", "start", "restart", "monitor"):
            self.assertEqual(
                configuration.service_config(simulator, operation)["target"], "simulator"
            )
        with self.assertRaisesRegex(ValueError, "Expected an Advantech"):
            adapter.native_config(simulator, "sms-hook")


if __name__ == "__main__":
    unittest.main()
