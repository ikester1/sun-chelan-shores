"""Distribution changes follow delivered inputs, not unrelated publications."""

import json
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch
from tools import check_router, prepare_distribution as release


class DistributionTests(unittest.TestCase):
    # Exercise inclusion boundaries using a miniature checkout with real file changes.
    def test_delivery_boundary(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            root = repo / "septic"
            files = {
                "septic/core/software_version.py": "PROTOCOL_VERSION=2\nTARGET_REVISIONS={'advantech':23,'simulator':40}\n",
                "septic/targets/simulator/web/phone.html": "phone",
                "guides/hoa-system-operating-manual.pdf": "hoa",
                "guides/monitor_guide.pdf": "monitor",
                "guides/monitor_service_guide.pdf": "service",
            }
            files.update(
                {
                    "guides/" + name: name
                    for name in (
                        "hoa-system-operating-manual.pdf",
                        "guest-handout.pdf",
                        "site-orientation-and-field-guide.pdf",
                        "plumber_hydraulic_guide.pdf",
                        "electrical_controller_reference_guide.pdf",
                        "monitor_guide.pdf",
                        "monitor_service_guide.pdf",
                    )
                    if "guides/" + name not in files
                }
            )
            for name, value in files.items():
                p = repo / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(value)
            initial = release.fingerprint(root)
            for name in ("electrical.pdf", "plumber.pdf", "sticker.pdf", "manifest.json"):
                (repo / "guides" / name).write_text("unrelated change")
            p = root / "core/software_version.py"
            p.write_text(p.read_text().replace("'advantech':23", "'advantech':24"))
            self.assertEqual(initial, release.fingerprint(root))
            (repo / "guides/monitor_guide.pdf").write_text("new bundled content")
            self.assertNotEqual(initial, release.fingerprint(root))
            initial = release.fingerprint(root)
            (repo / "guides/site-orientation-and-field-guide.pdf").write_text("updated field guide")
            self.assertNotEqual(initial, release.fingerprint(root))
            initial = release.fingerprint(root)
            note = root / "docs/sources/simulator/homeowner-invitation.md"
            note.parent.mkdir(parents=True)
            note.write_text("bundled orientation\n")
            self.assertNotEqual(initial, release.fingerprint(root))
            initial = release.fingerprint(root)
            asset = root / "targets/simulator/introduction-history.json"
            asset.write_text('{"format":1}')
            self.assertNotEqual(initial, release.fingerprint(root))
            initial = release.fingerprint(root)
            (root / "targets/simulator/web/phone.html").write_text("changed phone")
            self.assertNotEqual(initial, release.fingerprint(root))
            initial = release.fingerprint(root)
            helper = root / "targets/simulator/windows/open-browser.ps1"
            helper.parent.mkdir(parents=True)
            helper.write_text("new compact-window launcher\n")
            self.assertNotEqual(initial, release.fingerprint(root))
            initial = release.fingerprint(root)
            for path in (helper, note, root / "core/software_version.py"):
                path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
            self.assertEqual(initial, release.fingerprint(root))

    # Native checks must stop push preparation before any distribution identity can change.
    def test_native_push_gate(self):
        with (
            patch.object(release, "changed_since", return_value=b"") as changes,
            patch.object(release.subprocess, "run") as run,
        ):
            release.verify_drawings("base")
            run.assert_not_called()
            changes.return_value = b"septic/docs/engineering/kicad-portability.json\0"
            run.side_effect = release.subprocess.CalledProcessError(1, "verify")
            with (
                patch.object(
                    release.subprocess, "check_output", return_value=b'{"kicad_version":"old"}'
                ),
                patch("builtins.print") as reminder,
                self.assertRaises(release.subprocess.CalledProcessError),
            ):
                release.verify_push("base")
            self.assertIn("GitHub KiCad portability", reminder.call_args.args[0])
            self.assertEqual(run.call_args.args[0][-1], "tools.electrical.verify")
            self.assertTrue(run.call_args.kwargs["check"])

    # No router input changes means no dependency on a second interpreter.
    def test_router_push_scope(self):
        with (
            patch.object(release, "changed_since", return_value=b"") as changes,
            patch.object(release.subprocess, "run") as run,
        ):
            release.verify_router("origin/main")
            run.assert_not_called()
            base, *paths = changes.call_args.args
            self.assertEqual(base, "origin/main")
            self.assertIn("septic/core", paths)
            self.assertIn("septic/targets/advantech", paths)
            self.assertIn("septic/tests/test_router_units.py", paths)
            self.assertNotIn("septic/targets/simulator", paths)

    # Both a failed native check and a missing interpreter must stop preparation.
    def test_router_push_gate(self):
        with (
            patch.object(release, "verify_drawings"),
            patch.object(release, "changed_since", return_value=b"septic/core/monitor.py\0"),
            patch.dict(os.environ, PYTHON39="/custom/python3.9"),
            patch.object(release.subprocess, "run") as run,
        ):
            run.side_effect = release.subprocess.CalledProcessError(1, "router")
            with self.assertRaises(release.subprocess.CalledProcessError):
                release.verify_push("base")
            run.assert_called_once_with(
                ["/custom/python3.9", "-ESB", "-m", "tools.check_router"],
                cwd=release.ROOT,
                check=True,
            )
            run.side_effect = FileNotFoundError()
            with self.assertRaisesRegex(SystemExit, "PYTHON39"):
                release.verify_push("base")

    # The workstation interpreter must never stand in for the supported minimum.
    def test_wrong_router_python(self):
        with (
            patch.object(check_router.sys, "version_info", (3, 10)),
            self.assertRaisesRegex(SystemExit, "require Python 3.9"),
        ):
            check_router.main()

    # Check isolation and target selection without requiring Python 3.9 for ordinary tests.
    def test_router_only_tree(self):
        with tempfile.TemporaryDirectory() as directory:
            tree = Path(directory)
            check_router.stage_router(tree)
            self.assertEqual(
                {p.name for p in (tree / "targets").iterdir()}, {"__init__.py", "advantech"}
            )
            self.assertTrue((tree / "tests/test_router_units.py").is_file())
            metadata = runpy.run_path(str(tree / "core/build_target.py"))
            self.assertEqual(metadata["DEFAULT_TARGET"], "advantech")
            self.assertEqual(metadata["IMPLEMENTED_TARGETS"], ("advantech",))

    # A valid starting comparison without a previous distribution begins at one.
    def test_first_distribution(self):
        with tempfile.TemporaryDirectory() as directory:
            identity = Path(directory) / "distribution.json"
            identity.write_text('{"version":1}')
            missing = release.subprocess.CompletedProcess([], 128)
            valid = release.subprocess.CompletedProcess([], 0)
            with (
                patch.object(release, "IDENTITY", identity),
                patch.object(release, "fingerprint", return_value="first"),
                patch.object(release.subprocess, "run", side_effect=[missing, valid]),
            ):
                release.prepare("base")
            self.assertEqual(
                json.loads(identity.read_text()), {"version": 1, "fingerprint": "first"}
            )

    # An unpushed allocation is reused, while a successfully pushed baseline can advance.
    def test_push_retry(self):
        with tempfile.TemporaryDirectory() as directory:
            identity = Path(directory) / "distribution.json"
            identity.write_text('{"version":3}')
            result = type(
                "Result", (), {"returncode": 0, "stdout": '{"version":2,"fingerprint":"old"}'}
            )()
            with (
                patch.object(release, "IDENTITY", identity),
                patch.object(release, "fingerprint", return_value="new"),
                patch.object(release.subprocess, "run", return_value=result),
            ):
                release.prepare("origin/main")
                release.prepare("origin/main")
                self.assertEqual(json.loads(identity.read_text())["version"], 3)
                result.stdout = identity.read_text()
                release.prepare("origin/main")
                self.assertEqual(json.loads(identity.read_text())["version"], 3)
                with patch.object(release, "fingerprint", return_value="later"):
                    release.prepare("origin/main")
                self.assertEqual(json.loads(identity.read_text())["version"], 4)
