#!/usr/bin/env python3
"""Run normal tests from any directory; multi-year simulation is explicit opt-in."""

import os
import sys
import argparse
from pathlib import Path
import unittest
import subprocess

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--include-multi-year",
        action="store_true",
        help="Include the optional Lift Station-only and paired two-year simulations",
    )
    parser.add_argument(
        "--skip-long-running",
        action="store_true",
        help="Exclude multi-day/endurance simulation tests as well as opt-in multi-year runs",
    )
    parser.add_argument(
        "--browser", action="store_true", help="Also run isolated Playwright/Chromium acceptance"
    )
    parser.add_argument(
        "--skip-lint", action="store_true", help="Skip developer formatting, lint and change checks"
    )
    parser.add_argument(
        "--base", default="HEAD", help="Compare Python changes with this Git revision"
    )
    parser.add_argument(
        "--portable",
        action="store_true",
        help="Run bounded tests without package acceptance on hosts lacking native build receipts",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    os.chdir(root)
    if not args.skip_lint:
        if (root.parent / ".git").exists():
            commands = [("tools.check_quality", args.base)]
        else:
            # A standalone source archive has no Git revision to compare.
            commands = [
                ("ruff", "format", "--check", "--no-cache", "."),
                ("ruff", "check", "--no-cache", "."),
            ]
        for command in commands:
            result = subprocess.run([sys.executable, "-m", *command])
            if result.returncode:
                raise SystemExit(result.returncode)
    suite = unittest.defaultTestLoader.discover(str(root / "tests"), top_level_dir=str(root))
    if args.skip_long_running or args.portable:
        if args.include_multi_year:
            parser.error("Multi-year scenarios conflict with bounded test selection")
        excluded = ("tests.test_long_run_simulation.",)
        if args.portable:
            excluded += ("tests.test_packaging.",)

        def ordinary(tests):
            for test in tests:
                if isinstance(test, unittest.TestSuite):
                    yield from ordinary(test)
                elif not test.id().startswith(excluded):
                    yield test

        suite = unittest.TestSuite(ordinary(suite))
    if args.include_multi_year:
        from tests.test_long_run_simulation import LongRunSimulationTests

        suite.addTest(LongRunSimulationTests("scenario_two_year_random_operation_with_restarts"))
        suite.addTest(LongRunSimulationTests("scenario_two_year_lift_only_warnings_and_recovery"))
        suite.addTest(LongRunSimulationTests("scenario_two_year_paired_faults"))
    passed = unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful()
    if passed and args.browser:
        passed = (
            subprocess.run([sys.executable, str(root / "tools/check_browser.py")]).returncode == 0
        )
    raise SystemExit(not passed)
