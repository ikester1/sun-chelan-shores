"""Keep host storage selection separate from common algorithms and native guarantees."""

import importlib.util
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from core import linux_storage, storage, target_selection

ROOT = Path(__file__).resolve().parents[1]


class StorageBoundaryTests(unittest.TestCase):
    # Linux execution must bind the exact existing functions, without weakened wrappers.
    def test_linux_primitives_are_unchanged(self):
        for name in (
            "lock_file",
            "replace_durable",
            "write_fixed_snapshot",
            "require_ram_filesystem",
            "write_text_report",
        ):
            self.assertIs(getattr(storage, name), getattr(linux_storage, name))
        self.assertIs(target_selection.storage_for({"target": "advantech"}), linux_storage)

    # Shared modules reach storage only through core.storage, so the simulator host imports on Windows.
    def test_core_does_not_bypass_storage(self):
        import ast

        allowed = {"core/storage.py", "core/target_selection.py", "core/linux_storage.py"}
        offenders = []
        for path in sorted((ROOT / "core").rglob("*.py")):
            name = path.relative_to(ROOT).as_posix()
            if name in allowed:
                continue
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if not isinstance(node, (ast.Import, ast.ImportFrom)):
                    continue
                names = [alias.name for alias in node.names]
                if (
                    isinstance(node, ast.ImportFrom)
                    and (
                        node.module == "core.linux_storage"
                        or node.module == "core"
                        and "linux_storage" in names
                    )
                    or isinstance(node, ast.Import)
                    and "core.linux_storage" in names
                ):
                    offenders.append(f"{name}:{node.lineno}")
        self.assertEqual(offenders, [], "Import storage functions from core.storage")

    # A host adapter can choose its mechanisms without platform branches in common algorithms.
    def test_adapter_factory_and_unknown_target(self):
        sentinel = SimpleNamespace(
            **{
                name: lambda *args: None
                for name in (
                    "lock_file",
                    "replace_durable",
                    "write_fixed_snapshot",
                    "require_ram_filesystem",
                    "write_text_report",
                )
            }
        )
        with patch.object(
            target_selection,
            "target_for",
            return_value=SimpleNamespace(
                HOOKS=frozenset({"create_storage"}), create_storage=lambda: sentinel
            ),
        ):
            self.assertIs(target_selection.storage_for({}), sentinel)
        with self.assertRaises(ValueError):
            target_selection.storage_for({"target": "unknown"})

    # Native launch shares the explicit Windows helper and preserves a usable fallback.
    def test_native_browser_helper_and_fallback(self):
        from targets.simulator.windows import launch
        import subprocess

        with (
            patch.object(subprocess, "CREATE_NO_WINDOW", 0, create=True),
            patch.object(subprocess, "run") as run,
            patch.object(launch.webbrowser, "open_new") as fallback,
        ):
            launch.open_simulator("http://127.0.0.1:18088")
            args = run.call_args.args[0]
            self.assertIn("-File", args)
            self.assertTrue(any(str(a).endswith("open-browser.ps1") for a in args))
            self.assertEqual(args[-1], "http://127.0.0.1:18088/welcome")
            launch.open_simulator("http://127.0.0.1:18088", "simulator")
            self.assertEqual(run.call_args.args[0][-1], "http://127.0.0.1:18088/simulator")
            fallback.assert_not_called()
            run.side_effect = OSError("PowerShell unavailable")
            launch.open_simulator("http://127.0.0.1:18088")
            fallback.assert_called_once_with("http://127.0.0.1:18088/welcome")

    # Only an interactive Windows launch can display a native startup error.
    def test_startup_error_dialog(self):
        from targets.simulator.windows import launch

        for platform, args, visible in (
            ("linux", [], False),
            ("win32", ["--no-browser"], False),
            ("win32", [], True),
        ):
            with (
                self.subTest(platform=platform, args=args),
                patch.object(launch, "sys", SimpleNamespace(platform=platform, argv=args)),
                patch.object(launch, "ctypes") as api,
            ):
                launch._show_startup_error(OSError("directory unavailable"))
                if visible:
                    dialog = api.windll.user32.MessageBoxW
                    dialog.assert_called_once()
                    self.assertIn("directory unavailable", dialog.call_args.args[1])
                else:
                    self.assertEqual(api.mock_calls, [])

    # Staging must ship clean input templates and approved guides, not a workstation's runtime.
    def test_windows_payload_boundary(self):
        path = ROOT / "targets/simulator/windows/build.py"
        spec = importlib.util.spec_from_file_location("windows_build_test", path)
        build = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(build)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            python = root / "python.zip"
            zone = root / "tzdata.whl"
            with zipfile.ZipFile(python, "w") as archive:
                archive.writestr("LICENSE.txt", "test runtime")
            with zipfile.ZipFile(zone, "w") as archive:
                archive.writestr("tzdata/__init__.py", "")
            with patch.object(build, "verify"):
                result = build.stage(root / "payload", python, zone, allow_stale=True)
            payload = root / "payload"
            self.assertFalse((payload / "app/targets/advantech").exists())
            self.assertFalse((payload / "app/targets/simulator/inputs.json").exists())
            self.assertFalse((payload / "app/targets/simulator/windows/build.py").exists())
            self.assertTrue((payload / "app/targets/simulator/windows/launch.py").is_file())
            self.assertTrue((payload / "app/targets/simulator/windows/open-browser.ps1").is_file())
            from targets.simulator.distribution import read_version

            self.assertEqual(result["distribution_version"], read_version())
            self.assertTrue((payload / "app/targets/simulator/distribution.json").exists())
            self.assertFalse((payload / "app/targets/simulator/windows/distribution.json").exists())
            self.assertEqual(
                set(result["sha256"]),
                {
                    "hoa-system-operating-manual.pdf",
                    "guest-handout.pdf",
                    "site-orientation-and-field-guide.pdf",
                    "plumber_hydraulic_guide.pdf",
                    "electrical_controller_reference_guide.pdf",
                    "monitor_guide.pdf",
                    "monitor_service_guide.pdf",
                },
            )
            for name in result["sha256"]:
                self.assertEqual(
                    (payload / "app/docs/guides" / name).read_bytes(),
                    (ROOT.parent / "guides" / name).read_bytes(),
                )
            self.assertTrue((payload / "app/targets/simulator/web/simulator-dialogs.css").is_file())

    # Rebuilds preserve the source-controlled integer; invalid values cannot become a release.
    def test_windows_distribution_version_and_safe_label(self):
        from targets.simulator.distribution import read_version
        from targets.simulator.web_server import distribution_label
        import json

        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "distribution.json"
            for value in (0, -1, True, 1.2, "2", None, 2147483648):
                path.write_text(json.dumps({"version": value}))
                with self.assertRaises(ValueError):
                    read_version(path)
            path.write_text('{"version": 1}')
            before = path.read_bytes()
            self.assertEqual(read_version(path), 1)
            self.assertEqual(read_version(path), 1)
            self.assertEqual(path.read_bytes(), before)
        with patch("targets.simulator.web_server.DISTRIBUTION_VERSION", 12):
            self.assertEqual(distribution_label("A<!-- simulator-version -->"), "A · Version 12")
        self.assertEqual(distribution_label("Unchanged"), "Unchanged")

    # Offline diagnostics honor the same explicit host-collector boundary as live diagnostics.
    def test_offline_collector_does_not_read_linux(self):
        from core.system_information import offline_report

        config = {
            "target": "simulator",
            "volatile_directory": "/unused",
            "subscriptions_file": "/unused/phones",
        }
        with patch(
            "core.system_information.linux_observations",
            side_effect=AssertionError("Unexpected Linux collection"),
        ):
            result = offline_report(
                config, collector=lambda c: {"source": "Test host", "errors": {}, "files": {}}
            )
        self.assertFalse(result["monitor_running"])
        self.assertEqual(result["observations"]["source"], "Test host")

    # A corrupt supplied runtime cannot enter a payload.
    def test_external_input_checksum(self):
        import hashlib

        path = ROOT / "targets/simulator/windows/build.py"
        spec = importlib.util.spec_from_file_location("windows_hash_test", path)
        build = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(build)
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "input"
            path.write_bytes(b"complete")
            build.verify(path, hashlib.sha256(b"complete").hexdigest())
            path.write_bytes(b"damaged")
            with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                build.verify(path, hashlib.sha256(b"complete").hexdigest())
