"""Narrow guide rebuilds preserve the shared schematic freshness boundary."""

import hashlib
import configparser
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
appearance = configparser.ConfigParser(interpolation=None)
appearance.read(ROOT / "docs/guides/pdf-style.ini")
if not (Path(appearance["fonts"]["folder"]) / appearance["fonts"]["regular"]).is_file():
    raise unittest.SkipTest("Notebook rendering tests require the documented PDF font environment")
spec = importlib.util.spec_from_file_location(
    "notebook_receipts", ROOT / "docs/sources/notebook/build_notebook.py"
)
notebook = importlib.util.module_from_spec(spec)
spec.loader.exec_module(notebook)


class NotebookReceiptTests(unittest.TestCase):
    # Isolate every source, exhibit and receipt from real guide outputs.
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.sources = (self.root / "monitor.txt", self.root / "monitor.pdf")
        self.shared = self.root / "electrical.pdf"
        for path in (*self.sources, self.shared):
            path.write_bytes(b"previous")
        self.path = self.root / "build/schematic-build.json"
        self.path.parent.mkdir()
        self.original = {
            str(path.relative_to(self.root)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (*self.sources, self.shared)
        }
        self.path.write_text(json.dumps(self.original))
        for owner, name, value in (
            (notebook, "ROOT", self.root),
            (notebook, "MONITOR_RECEIPT_INPUTS", self.sources),
        ):
            context = patch.object(owner, name, value)
            context.start()
            self.addCleanup(context.stop)

    # A changed Monitor draft is allowed; the retained Electrical hash must not advance.
    def test_monitor_only_updates_its_own_entries(self):
        self.sources[0].write_bytes(b"new wording")
        before = self.path.read_bytes()
        stamp = notebook.monitor_receipt()
        self.assertEqual(self.path.read_bytes(), before)
        self.sources[1].write_bytes(b"rendered updated guide")
        notebook.save_monitor_receipt(stamp)
        result = json.loads(self.path.read_text())
        self.assertEqual(result["electrical.pdf"], self.original["electrical.pdf"])
        for path in self.sources:
            self.assertEqual(result[path.name], hashlib.sha256(path.read_bytes()).hexdigest())

    # A stale shared exhibit cannot be blessed by rendering only the Monitor Guide.
    def test_changed_shared_evidence_is_rejected_without_writing(self):
        before = self.path.read_bytes()
        self.shared.write_bytes(b"changed drawing")
        with self.assertRaisesRegex(ValueError, "Shared schematic evidence changed"):
            notebook.monitor_receipt()
        self.assertEqual(self.path.read_bytes(), before)

    # Missing/old receipts require the full service build rather than inventing shared evidence.
    def test_missing_or_incomplete_receipt_is_rejected(self):
        self.path.write_text("{}")
        with self.assertRaisesRegex(ValueError, "Incomplete schematic receipt"):
            notebook.monitor_receipt()
        self.path.unlink()
        with self.assertRaisesRegex(ValueError, "Missing schematic receipt"):
            notebook.monitor_receipt()
