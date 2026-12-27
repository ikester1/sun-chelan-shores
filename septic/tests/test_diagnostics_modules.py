"""One required-module list serves the installer check and the preflight report."""

import contextlib
import importlib
import io
from pathlib import Path
import unittest
from unittest.mock import patch

from core import diagnostics

ROOT = Path(__file__).resolve().parents[1]


class RequiredModuleTests(unittest.TestCase):
    # etc/check delegates to the shared list instead of keeping its own copy.
    def test_check_script_uses_shared_list(self):
        script = (ROOT / "targets/advantech/etc/check").read_text(encoding="utf-8")
        self.assertIn("core.diagnostics --modules-only", script)
        for module in diagnostics.REQUIRED_MODULES:
            self.assertNotIn(f'"{module}"', script)

    def test_this_runtime_has_every_module(self):
        self.assertEqual(diagnostics.missing_modules(), [])
        self.assertEqual(diagnostics.main(["--modules-only"]), 0)

    # A missing module is named and fails the check before the monitor is imported.
    def test_missing_module_is_reported(self):
        real = importlib.import_module

        def fake(name, *args):
            if name == "hmac":
                raise ImportError(name)
            return real(name, *args)

        output = io.StringIO()
        with (
            patch("core.diagnostics.importlib.import_module", side_effect=fake),
            contextlib.redirect_stdout(output),
        ):
            self.assertEqual(diagnostics.main(["--modules-only"]), 1)
        self.assertIn("Missing required Python modules: hmac", output.getvalue())

    # Every listed module also appears in the full preflight report.
    def test_preflight_reports_each_module(self):
        result = diagnostics.preflight({"volatile_directory": "/dev/shm", "target": "simulator"})
        reported = {item["requirement"] for item in result["checks"]}
        for module in diagnostics.REQUIRED_MODULES:
            self.assertIn("Python module " + module, reported)


if __name__ == "__main__":
    unittest.main()
