"""Exercise runner gates using sentinel suites; never execute endurance scenarios."""

import contextlib
import io
import os
from pathlib import Path
import runpy
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch


class RunnerSelectionTests(unittest.TestCase):
    normal = "tests.test_monitor.MonitorTests.test_sample"
    package = "tests.test_packaging.PackagingTests.test_delivery"
    endurance = "tests.test_long_run_simulation.LongRunSimulationTests.test_multi_day"

    # The expected opt-in set also defines which inert scenarios the CLI can select.
    scenarios = (
        "scenario_two_year_random_operation_with_restarts",
        "scenario_two_year_lift_only_warnings_and_recovery",
        "scenario_two_year_paired_faults",
    )

    # Replace only discovery/execution boundaries and inspect the suite selected by the real CLI.
    def select(self, *arguments, passed=True, process_code=0, extended=False, checkout=True):
        selected = []

        # Any accidental execution makes this bounded selection test fail immediately.
        def forbidden():
            raise AssertionError("Selection tests must never execute scenario bodies")

        # Give discovered sentinel cases stable production-shaped IDs without loading real modules.
        def case(identifier):
            test = unittest.FunctionTestCase(forbidden)
            test.id = lambda: identifier
            return test

        discovered = unittest.TestSuite(
            [unittest.TestSuite([case(self.normal), case(self.package)]), case(self.endurance)]
        )

        # Record chosen IDs recursively; the real TextTestRunner is never invoked.
        def run(suite):
            for test in suite:
                if isinstance(test, unittest.TestSuite):
                    run(test)
                else:
                    selected.append(test.id())
            return SimpleNamespace(wasSuccessful=lambda: passed)

        original = Path.cwd()
        runner = Path(__file__).resolve().parents[1] / "run_tests.py"
        with (
            patch.object(
                sys, "argv", [str(runner), *([] if extended else ["--skip-lint"]), *arguments]
            ),
            patch.object(Path, "exists", return_value=checkout),
            patch.object(unittest.defaultTestLoader, "discover", return_value=discovered),
            patch("unittest.TextTestRunner") as text_runner,
            patch(
                "subprocess.run", return_value=SimpleNamespace(returncode=process_code)
            ) as process,
            patch.dict(
                sys.modules,
                {"tests.test_long_run_simulation": SimpleNamespace(LongRunSimulationTests=case)},
            ),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            text_runner.return_value.run.side_effect = run
            try:
                with self.assertRaises(SystemExit) as exit_result:
                    runpy.run_path(str(runner), run_name="__main__")
            finally:
                os.chdir(original)
        return selected, exit_result.exception.code, process.call_args_list

    # A failed quality check must stop the extended run before units or browser tests.
    def test_quality_gate(self):
        selected, code, processes = self.select(
            "--browser", "--base", "origin/main", extended=True, process_code=1
        )
        self.assertEqual(selected, [])
        self.assertEqual(code, 1)
        self.assertEqual(len(processes), 1)
        self.assertEqual(processes[0].args[0][1:], ["-m", "tools.check_quality", "origin/main"])

    # Archive defaults select all discovered cases without adding any multi-year scenario.
    def test_archive_style_checks_and_default_selection(self):
        selected, code, processes = self.select(extended=True, checkout=False)
        self.assertEqual(selected, [self.normal, self.package, self.endurance])
        self.assertEqual(code, 0)
        self.assertEqual([call.args[0][3] for call in processes], ["format", "check"])

    # The bounded ordinary option excludes the whole endurance module.
    def test_skip_long_running_excludes_endurance(self):
        selected, code, _ = self.select("--skip-long-running")
        self.assertEqual(selected, [self.normal, self.package])
        self.assertEqual(code, 0)
        selected, code, _ = self.select("--portable")
        self.assertEqual(selected, [self.normal])
        self.assertEqual(code, 0)

    # Explicit opt-in adds exactly the three sentinel method names, without running them.
    def test_opt_in_selects_three_multi_year_sentinels(self):
        selected, code, _ = self.select("--include-multi-year")
        self.assertEqual(selected[:3], [self.normal, self.package, self.endurance])
        self.assertEqual(tuple(selected[3:]), self.scenarios)
        self.assertEqual(code, 0)

    # Conflicting flags fail before a runner or browser process can execute anything.
    def test_conflicting_flags_do_not_execute(self):
        selected, code, processes = self.select("--include-multi-year", "--skip-long-running")
        self.assertEqual(selected, [])
        self.assertEqual(code, 2)
        self.assertEqual(processes, [])

    # Failed units block browser acceptance, and browser failure reaches the caller's exit status.
    def test_browser_gate_and_failure_exit_status(self):
        _, code, processes = self.select("--browser", passed=False)
        self.assertEqual(code, 1)
        self.assertEqual(processes, [])
        _, code, processes = self.select("--browser", process_code=1)
        self.assertEqual(code, 1)
        self.assertEqual(len(processes), 1)
        self.assertEqual(Path(processes[0].args[0][1]).name, "check_browser.py")
