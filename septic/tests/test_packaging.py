"""Target packages must exclude other targets and private/development state."""

import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
from core.software_version import version_for


class PackagingTests(unittest.TestCase):
    # Check simulator delivery contains common plus only selected target.
    def test_simulator_delivery_contains_common_plus_only_selected_target(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "simulator.tar.gz"
            subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "tools/package.py"),
                    "--target",
                    "simulator",
                    str(output),
                ],
                cwd=temp,
                check=True,
                capture_output=True,
            )
            with tarfile.open(output) as archive:
                names = archive.getnames()
                self.assertFalse(any(n.startswith("septic-monitor/bench-fixture/") for n in names))
                self.assertEqual(
                    archive.extractfile("septic-monitor/DigiKey-monitor-power.csv").read(),
                    (ROOT / "DigiKey-monitor-power.csv").read_bytes(),
                )
                self.assertIn("septic-monitor/core/monitoring_engine.py", names)
                self.assertIn("septic-monitor/core/monitor_service.py", names)
                self.assertIn("septic-monitor/core/sms_queues.py", names)
                self.assertIn("septic-monitor/core/linux_storage.py", names)
                self.assertIn("septic-monitor/targets/simulator/adapter.py", names)
                self.assertIn("septic-monitor/targets/simulator/web/simulator-ui.js", names)
                self.assertIn("septic-monitor/targets/simulator/web/station-parts.js", names)
                self.assertIn("septic-monitor/targets/simulator/web/simulator-dialogs.css", names)
                for guide in (
                    "hoa-system-operating-manual",
                    "guest-handout",
                    "site-orientation-and-field-guide",
                    "plumber_hydraulic_guide",
                    "electrical_controller_reference_guide",
                    "monitor_guide",
                    "monitor_service_guide",
                ):
                    path = "septic-monitor/docs/guides/" + guide + ".pdf"
                    self.assertEqual(names.count(path), 1)
                    self.assertEqual(
                        archive.extractfile(path).read(),
                        (ROOT.parent / "guides" / (guide + ".pdf")).read_bytes(),
                    )
                maintainer = "software-maintainer-reference.pdf"
                self.assertEqual(
                    archive.extractfile("septic-monitor/docs/guides/" + maintainer).read(),
                    (ROOT / "build/guides" / maintainer).read_bytes(),
                )
                self.assertNotIn("septic-monitor/targets/simulator/monitor_service.py", names)
                self.assertFalse(
                    any(
                        "/advantech/" in n
                        or "/tests/" in n
                        or "__pycache__" in n
                        or n.endswith(".lock")
                        for n in names
                    )
                )
                c = json.load(archive.extractfile("septic-monitor/targets/simulator/config.json"))
                self.assertTrue(c["subscriptions_file"].startswith("~/"))
                self.assertEqual(c["recipients"], ["TEST_RECIPIENT"])
                self.assertEqual(c["reader_command"][2], "core.panel_input_reader")
                self.assertNotIn("sms_receive_profile", c)
                inputs = json.load(
                    archive.extractfile("septic-monitor/targets/simulator/inputs.json")
                )["inputs"]
                self.assertFalse(inputs["high_water"])
                self.assertFalse(inputs["pump1_running"])
                archive.extractall(temp, filter="data")
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "core.panel_input_reader",
                    "--config",
                    "targets/simulator/config.json",
                ],
                cwd=Path(temp) / "septic-monitor",
                text=True,
                capture_output=True,
                check=True,
            )
            self.assertTrue(json.loads(result.stdout)["ok"])
            subprocess.run(
                [
                    sys.executable,
                    "-c",
                    "from core.diagnostics import UNIT_TESTS_INCLUDED, run_units; "
                    "assert not UNIT_TESTS_INCLUDED and 'does not include' in run_units()['report']",
                ],
                cwd=Path(temp) / "septic-monitor",
                check=True,
            )

    # Source delivery retains every notebook body and prepared appendix input.
    def test_source_archive_includes_notebook_inputs(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "source.tgz"
            subprocess.run(
                [sys.executable, str(ROOT / "tools/package.py"), "--target", "source", str(output)],
                check=True,
                capture_output=True,
            )
            with tarfile.open(output) as archive:
                names = set(archive.getnames())
                self.assertFalse(any(n.startswith("septic-monitor/bench-fixture/") for n in names))
                self.assertEqual(
                    archive.extractfile("septic-monitor/DigiKey-monitor-power.csv").read(),
                    (ROOT / "DigiKey-monitor-power.csv").read_bytes(),
                )
                prefix = "septic-monitor/docs/sources/notebook/"
                required = (
                    "electrical.txt",
                    "monitor.txt",
                    "monitor_service.txt",
                    "plumber.txt",
                    "electrical-appendices.pdf",
                    "plumber-appendices.pdf",
                )
                self.assertTrue({prefix + name for name in required} <= names)
                self.assertIn("septic-monitor/docs/guides/pdf-style.ini", names)
                engineering = "septic-monitor/docs/engineering/"
                self.assertIn(engineering + "libraries/Septic.kicad_sym", names)
                self.assertIn(engineering + "lakeside-schematic/sym-lib-table", names)
                self.assertIn(
                    engineering + "lakeside-schematic/lakeside-controller.kicad_pro", names
                )
                self.assertIn(
                    engineering + "lakeside-schematic/lakeside-controller.kicad_sch", names
                )
                self.assertFalse(any("lakeside-controller-pickoffs" in name for name in names))
                self.assertIn(engineering + "monitor-schematic/common-monitor.kicad_sch", names)
                self.assertIn(engineering + "monitor-schematic/common-monitor.kicad_pro", names)
                self.assertFalse(
                    any(
                        "monitor-electrical.kicad_" in name
                        or "common-monitor-style.json" in name
                        or "build_pictorial.py" in name
                        for name in names
                    )
                )
                self.assertNotIn(
                    engineering + "monitor-schematic/common-monitor-pictorial.svg", names
                )

    # Check unimplemented target fails without creating package.
    def test_unimplemented_target_fails_without_creating_package(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "unknown.tar.gz"
            result = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "tools/package.py"),
                    "--target",
                    "invalid",
                    str(output),
                ],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("invalid choice", result.stderr)
            self.assertFalse(output.exists())

    # Check advantech native package contains no simulator code.
    def test_advantech_native_package_contains_no_simulator_code(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "septic_monitor.v3.tgz"
            subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "tools/package.py"),
                    "--target",
                    "advantech",
                    str(output),
                ],
                check=True,
                capture_output=True,
            )
            with tarfile.open(output) as archive:
                names = archive.getnames()
                self.assertTrue(archive.getmember("septic_monitor").isdir())
                for member in archive:
                    self.assertEqual((member.uid, member.gid, member.mtime), (0, 0, 978307200))
                    self.assertFalse(member.mode & 0o022)
                for entry in ("init", "install", "check", "run", "tests", "uninstall"):
                    self.assertEqual(archive.getmember("septic_monitor/etc/" + entry).mode, 0o755)
                for zone in ("UTC", "America/Los_Angeles"):
                    self.assertEqual(
                        archive.extractfile(
                            "septic_monitor/targets/advantech/zoneinfo/" + zone
                        ).read(4),
                        b"TZif",
                    )
                self.assertIn("septic_monitor/etc/init", names)
                self.assertEqual(
                    {name.split("/")[0] for name in names}, {output.name.split(".")[0]}
                )
                self.assertNotIn("septic_monitor/etc/requires", names)
                launcher = archive.extractfile("septic_monitor/etc/run").read()
                self.assertIn(b"ICR-3241W (v3)", launcher)
                self.assertIn(b"/opt/python3/bin/python3", launcher)
                self.assertFalse(any(n.endswith("simulator-ui.js") for n in names))
                self.assertIn("septic_monitor/www/index.cgi", names)
                self.assertIn("septic_monitor/core/defaults.json", names)
                self.assertIn("septic_monitor/tests/test_router_units.py", names)
                self.assertEqual(
                    archive.extractfile("septic_monitor/etc/version").read().decode().strip(),
                    version_for("advantech"),
                )
                self.assertIn("septic_monitor/core/storage.py", names)
                target_metadata = {}
                exec(
                    archive.extractfile("septic_monitor/core/build_target.py").read(),
                    target_metadata,
                )
                self.assertNotIn("septic_monitor/core/lakeside_r1.py", names)
                self.assertEqual(
                    archive.extractfile("septic_monitor/core/target_selection.py").read(),
                    (ROOT / "core/target_selection.py").read_bytes(),
                )
                self.assertEqual(target_metadata["DEFAULT_TARGET"], "advantech")
                self.assertEqual(target_metadata["IMPLEMENTED_TARGETS"], ("advantech",))
                self.assertIn("septic_monitor/core/software_version.py", names)
                metadata = {}
                exec(
                    archive.extractfile("septic_monitor/core/software_version.py").read(), metadata
                )
                self.assertEqual(metadata["VERSION"], version_for("advantech"))
                from core.software_version import PROTOCOL_VERSION

                self.assertEqual(metadata["PROTOCOL_VERSION"], PROTOCOL_VERSION)
                self.assertNotIn("TARGET_REVISIONS", metadata)
                self.assertNotIn("version_for", metadata)
                self.assertIn("septic_monitor/core/system_information.py", names)
                self.assertIn("septic_monitor/docs/guides/software-maintainer-reference.pdf", names)
                for guide in (
                    "hoa-system-operating-manual",
                    "guest-handout",
                    "monitor_guide",
                    "monitor_service_guide",
                ):
                    path = "septic_monitor/docs/guides/" + guide + ".pdf"
                    self.assertEqual(names.count(path), 1)
                    self.assertEqual(
                        archive.extractfile(path).read(),
                        (ROOT.parent / "guides" / (guide + ".pdf")).read_bytes(),
                    )
                for obsolete in (
                    "user-guide",
                    "administrator-guide",
                    "installation-inspection-guide",
                ):
                    self.assertNotIn("septic_monitor/docs/guides/" + obsolete + ".pdf", names)
                self.assertNotIn("septic_monitor/docs/guides/maintainer-guide.pdf", names)
                self.assertFalse(
                    any(
                        "/simulator/" in n or "run_simulator" in n or "test_simulator" in n
                        for n in names
                    )
                )
                archive.extractall(temp, filter="data")
            subprocess.run(
                [
                    sys.executable,
                    "-c",
                    "from core.diagnostics import UNIT_TESTS_INCLUDED; assert UNIT_TESTS_INCLUDED",
                ],
                cwd=Path(temp) / "septic_monitor",
                check=True,
            )
            result = subprocess.run(
                [sys.executable, "-m", "unittest", "tests.test_router_units"],
                cwd=Path(temp) / "septic_monitor",
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)


class GuideFreshnessTests(unittest.TestCase):
    def test_changed_message_source_rejects_old_guide_receipt(self):
        from unittest.mock import patch
        import hashlib
        import json
        from tools import package

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "core").mkdir()
            (root / "build").mkdir()
            source = root / "core/sms_text.py"
            source.write_bytes(b"Original message source\n")
            stamp = {"core/sms_text.py": hashlib.sha256(source.read_bytes()).hexdigest()}
            (root / "build/schematic-build.json").write_text(json.dumps(stamp))
            with (
                patch.object(package, "ROOT", root),
                patch("tools.build_service_set.check"),
                patch("tools.check_guide_contracts.require"),
            ):
                package.verify_schematic_guides()
                source.write_bytes(b"Original message source\r\n")
                package.verify_schematic_guides()
                source.write_text("Revised message source")
                with self.assertRaisesRegex(ValueError, "core/sms_text.py"):
                    package.verify_schematic_guides()

    def test_real_guide_receipt_covers_message_and_version_sources(self):
        import hashlib
        import json

        records = json.loads((ROOT / "build/schematic-build.json").read_text())
        self.assertFalse(any(name.startswith("build/guides/") for name in records))
        manifest = json.loads((ROOT.parent / "tools/guides/manifest.json").read_text())
        for name in ("monitor_guide.pdf", "monitor_service_guide.pdf"):
            self.assertEqual(
                manifest["guides"][name]["sha256"],
                hashlib.sha256((ROOT.parent / "guides" / name).read_bytes()).hexdigest(),
            )
        for name in (
            "core/sms_text.py",
            "core/software_version.py",
            "core/homeowner_status.py",
            "docs/sources/notebook/monitor.txt",
            "docs/sources/notebook/monitor_service.txt",
        ):
            self.assertIn(name, records)
            self.assertEqual(records[name], hashlib.sha256((ROOT / name).read_bytes()).hexdigest())
