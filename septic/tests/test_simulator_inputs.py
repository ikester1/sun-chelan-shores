"""Missing mutable acquisition files never prevent clean startup or delivery."""

import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch
from core.configuration import load
from core.panel_inputs import valid_record
from targets.simulator.simulate import default_record, ensure_input_file
from targets.simulator.adapter import SimulatorHost, read_inputs
from tools import package


class SimulatorInputTests(unittest.TestCase):
    def test_default_input_schemas_and_existing_state_preserved(self):
        with tempfile.TemporaryDirectory(dir="/dev/shm") as temp:
            for profile in ("lakeside", "sand_filter"):
                path = Path(temp) / (profile + ".json")
                ensure_input_file(path, profile)
                self.assertEqual(json.loads(path.read_text()), default_record(profile))
                record = read_inputs(
                    {"mode": "simulation", "input_file": str(path), "panel_profile": profile}
                )
                self.assertTrue(valid_record(record, {"panel_profile": profile}))
                fault = {"ok": False, "error": "intentional input fault"}
                path.write_text(json.dumps(fault))
                before = path.read_bytes()
                ensure_input_file(path, profile)
                self.assertEqual(path.read_bytes(), before)

    def test_standalone_host_creates_missing_source_for_each_panel(self):
        with tempfile.TemporaryDirectory(dir="/dev/shm") as temp:
            for profile in ("lakeside", "sand_filter"):
                folder = Path(temp) / profile
                folder.mkdir()
                config = load(
                    "targets/simulator/config.json"
                    if profile == "lakeside"
                    else "targets/simulator/mountainside-config.json"
                )
                config.update(
                    volatile_directory=str(folder / "ram"),
                    subscriptions_file=str(folder / "phones"),
                    counter_snapshot_directory=str(folder / "totals"),
                )
                config["reader"]["input_file"] = str(folder / "inputs.json")
                path = folder / "config.json"
                path.write_text(json.dumps(config))
                host = SimulatorHost(path)
                self.assertTrue(host.source)
                self.assertEqual(json.loads(Path(host.source).read_text()), default_record(profile))

    def test_archives_generate_one_clean_input_of_each_type_without_local_files(self):
        with tempfile.TemporaryDirectory(dir="/dev/shm") as temp:
            # Model a complete checkout boundary, but no mutable input snapshots.
            folder = Path(temp) / "septic"
            folder.mkdir()
            for target in ("source", "simulator"):
                with (
                    patch.object(package, "ROOT", folder),
                    patch.object(package, "verify_schematic_guides"),
                    patch.object(package, "delivery_guides", return_value={}),
                ):
                    artifact = package.build(folder / (target + ".tgz"), target)
                with tarfile.open(artifact) as archive:
                    for name, profile in (
                        ("inputs.json", "lakeside"),
                        ("mountainside-inputs.json", "sand_filter"),
                    ):
                        path = "septic-monitor/targets/simulator/" + name
                        self.assertEqual(archive.getnames().count(path), 1)
                        self.assertEqual(
                            json.load(archive.extractfile(path)), default_record(profile)
                        )
