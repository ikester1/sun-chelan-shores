"""Protect source-derived diagrams, receipts and preview boundaries."""

import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from tools import build_service_set as service


class ServiceSetTests(unittest.TestCase):
    # Historical uncertainty and station-specific contact action must survive diagram extraction.
    def test_hydraulic_records_preserve_uncertainty(self):
        r = service.hydraulic_records()
        self.assertEqual(len(r["flow"]), 6)
        self.assertIn("Home grinder pumps", r["flow"][0])
        self.assertTrue(any("unverified" in " ".join(row) for row in r["floats"]))
        self.assertEqual(
            [x[0] for x in r["lakeside_floats"][1:]],
            ["High Water", "Lag", "Lead", "Stop", "Redundant Off"],
        )
        self.assertEqual(r["lakeside_floats"][-1][-1], "NC")
        self.assertTrue(all(x[-1] == "NO" for x in r["sandfilter_floats"][1:]))

    # A renamed or malformed source table cannot silently supply a different specification.
    def test_table_contract(self):
        text = "## Known\n| A | B |\n| --- | --- |\n| x | y |\n## Other\n| z | q |"
        self.assertEqual(service.record_table(text, "Known"), [["A", "B"], ["x", "y"]])
        with self.assertRaisesRegex(ValueError, "Missing authoritative"):
            service.record_table(text, "Absent")
        with self.assertRaisesRegex(ValueError, "malformed"):
            service.record_table(text.replace("| x | y |", "| x |"), "Known")

    # Nominal lead timing follows native annotations, not a manually synchronized settings copy.
    def test_native_timing(self):
        r = service.operation_records()
        self.assertEqual((r["lakeside"]["on"], r["lakeside"]["total"]), (4.5, 60))
        self.assertEqual((r["sandfilter"]["on"], r["sandfilter"]["total"]), (9, 60))
        self.assertFalse(r["sandfilter"]["conflict"])
        self.assertTrue(r["observations"])
        from tools.generate_controller_timing import generate
        from core.configuration import profile_defaults, load
        from targets.simulator.virtual_system import defaults

        generate(check=True)
        physical = defaults()
        for role, prefix in (("lakeside", "lake"), ("sand_filter", "sand")):
            settings = profile_defaults(role)["panel"]
            self.assertEqual(physical[prefix + "_on_seconds"], settings["timer_on_seconds"])
            self.assertEqual(physical[prefix + "_off_seconds"], settings["timer_off_seconds"])
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "config.json"
                base = json.loads(Path("targets/advantech/config.json").read_text())
                path.write_text(json.dumps({**base, "panel_profile": role}))
                self.assertEqual(
                    load(path)["panel"]["timer_on_seconds"], settings["timer_on_seconds"]
                )
                path.write_text(
                    json.dumps({**base, "panel_profile": role, "panel": {"timer_on_seconds": 123}})
                )
                self.assertEqual(load(path)["panel"]["timer_on_seconds"], 123)

    # Inconsistent timing is marked; an unreadable setting must not receive a guessed default.
    def test_changed_native_timing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in (service.LAKESIDE, service.SANDFILTER):
                p = root / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes((service.ROOT / name).read_bytes())
            p = root / service.SANDFILTER
            p.write_text(p.read_text().replace("15% of 60", "10% of 60"))
            with patch.object(service, "ROOT", root):
                result = service.operation_records()
                self.assertEqual(result["sandfilter"]["on"], 6)
                self.assertTrue(result["sandfilter"]["conflict"])
                p = root / service.LAKESIDE
                p.write_text(p.read_text().replace("set for 60 minute", "set for unknown minute"))
                with self.assertRaisesRegex(ValueError, "clarification required"):
                    service.operation_records()

    # Reproduction needs native source, supporting scan and generator fingerprints with relative paths.
    def test_input_coverage(self):
        records = service.inputs()
        common = service.monitor_wiring.SOURCE.relative_to(service.ROOT).as_posix()
        for name in (
            service.LAKESIDE,
            service.SANDFILTER,
            common,
            "tools/build_service_set.py",
            "docs/sources/notebook/plumber-appendices.pdf",
            "docs/engineering/references/site/sandfilter-float-notes.jpeg",
            "docs/engineering/tank-reference.json",
        ):
            self.assertIn(name, records)
        self.assertTrue(all(not Path(p).is_absolute() and "build/" not in p for p in records))

    # Changed bytes, changed sources and missing manifest entries all invalidate the candidate set.
    def test_receipt_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs = {"source": "original"}
            for n in service.PRODUCTS:
                (root / n).write_bytes(b"candidate")
            receipt = {
                "inputs": inputs,
                "outputs": {n: service.sha(root / n) for n in service.PRODUCTS},
            }
            (root / "set-receipt.json").write_text(json.dumps(receipt))
            with (
                patch.object(service, "OUT", root),
                patch.object(service, "inputs", return_value=inputs),
            ):
                service.check()
                (root / "service-data.json").write_bytes(b"changed")
                with self.assertRaisesRegex(ValueError, "output changed"):
                    service.check()
                receipt["inputs"] = {"source": "different"}
                (root / "set-receipt.json").write_text(json.dumps(receipt))
                with self.assertRaisesRegex(ValueError, "stale or incomplete"):
                    service.check()
                receipt["inputs"] = inputs
                receipt["outputs"] = {}
                (root / "set-receipt.json").write_text(json.dumps(receipt))
                with self.assertRaisesRegex(ValueError, "incomplete"):
                    service.check()

    # The watcher always uses the isolated preview target.
    @unittest.skipIf(os.name == "nt", "Watch mode uses the documented Linux/WSL toolchain")
    def test_watch_preview_boundary(self):
        from tools import watch_docs as watch

        with tempfile.TemporaryDirectory() as tmp:
            with (
                patch.object(watch, "ROOT", Path(tmp)),
                patch.object(watch, "fingerprint", return_value={"source": "a"}),
                patch.object(watch, "current", return_value=True),
                patch.object(watch.subprocess, "run") as run,
                patch("sys.argv", ["watch_docs", "--once"]),
            ):
                self.assertEqual(watch.main(), 0)
                run.assert_not_called()
            output = Path(tmp) / "build/preview/guides"
            output.mkdir(parents=True, exist_ok=True)
            (output / "sample.pdf").write_bytes(b"candidate")
            with (
                patch.object(watch, "GUIDES", {"sample.pdf"}),
                patch.object(watch, "ROOT", Path(tmp)),
                patch.object(watch, "fingerprint", return_value={"source": "a"}),
                patch.object(watch, "current", return_value=False),
                patch.object(
                    watch.subprocess, "run", return_value=SimpleNamespace(returncode=0)
                ) as run,
                patch("sys.argv", ["watch_docs", "--once"]),
            ):
                self.assertEqual(watch.main(), 0)
                command = run.call_args.args[0]
                self.assertIn("preview-docs", command)
                self.assertNotIn("docs", command)


if __name__ == "__main__":
    unittest.main()
