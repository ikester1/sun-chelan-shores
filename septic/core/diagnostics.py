"""Actionable prerequisite checks and explicit, read-only hardware diagnostics."""

import importlib
from pathlib import Path
import sys
from core.target_selection import capable

PYTHON_HELP = "Install the full Python 3 Router App for ICR-3241W (v3): https://icr.advantech.com/products/software/router-apps/category/v3"
# The one list of standard modules the monitor needs; etc/check runs --modules-only.
REQUIRED_MODULES = (
    "fcntl",
    "termios",
    "select",
    "socket",
    "threading",
    "concurrent.futures",
    "json",
    "base64",
    "zlib",
    "zoneinfo",
    "unittest",
    "secrets",
    "hashlib",
    "zipfile",
    "hmac",
    "io",
    "ctypes",
)


# Name required modules this runtime cannot import, without importing the monitor.
def missing_modules():
    missing = []
    for module in REQUIRED_MODULES:
        try:
            importlib.import_module(module)
        except ImportError:
            missing.append(module)
    return missing


# Report all prerequisites together without sending SMS or touching panel outputs.
def preflight(config):
    checks = []
    gil_ok = (
        sys.implementation.name == "cpython" and getattr(sys, "_is_gil_enabled", lambda: True)()
    )

    # Add a requirement, its observed value, and a specific corrective action.
    def check(name, ok, found, remedy, required=True):
        checks.append(
            {
                "requirement": name,
                "passed": bool(ok),
                "found": str(found),
                "resolution": "" if ok else remedy,
                "required": required,
            }
        )

    check(
        "CPython progress inspection",
        gil_ok,
        sys.implementation.name,
        "Install the full v3 Python 3 Router App with the CPython GIL enabled",
    )
    check("Python >= 3.9", sys.version_info >= (3, 9), sys.version.split()[0], PYTHON_HELP)
    for module in REQUIRED_MODULES:
        try:
            importlib.import_module(module)
            check("Python module " + module, True, "available", "")
        except ImportError as exc:
            check(
                "Python module " + module,
                False,
                exc,
                PYTHON_HELP
                + "; this module must be included in the runtime, not installed with pip",
            )
    try:
        from hashlib import sha256

        sha256(b"input verification").hexdigest()
        check("Input verification SHA-256 support", True, "available", "")
    except (ImportError, ValueError, AttributeError) as exc:
        check(
            "Input verification SHA-256 support",
            False,
            exc,
            PYTHON_HELP + "; a working SHA-256 implementation is required",
        )
    try:
        "é😀".upper().encode("utf-8")
        "é😀".encode("utf-16-be")
        check("Required Unicode text support", True, "UTF-8 and UTF-16 available", "")
    except (UnicodeError, LookupError, AttributeError) as exc:
        check(
            "Required Unicode text support",
            False,
            exc,
            PYTHON_HELP + " and verify UTF-8 and UTF-16 codec support",
        )
    try:
        from zoneinfo import ZoneInfo

        ZoneInfo(config.get("display_timezone", "America/Los_Angeles"))
        check("Station timezone data", True, config.get("display_timezone"), "")
    except Exception as exc:
        check(
            "Station timezone data",
            False,
            exc,
            "Check the packaged Pacific and UTC TZif files, PYTHONTZPATH and the selected station zone. Restore missing timezone data before relying on the 10 AM schedule",
        )
    try:
        from core.storage import require_ram_filesystem

        require_ram_filesystem(config["volatile_directory"])
        check("Volatile storage on tmpfs/ramfs", True, config["volatile_directory"], "")
    except Exception as exc:
        check(
            "Volatile storage on tmpfs/ramfs",
            False,
            exc,
            "Set volatile_directory to a writable private directory on verified RAM storage, normally /tmp/septic-monitor",
        )
    if capable(config, "native_prerequisites"):
        from core.target_selection import bindings_for

        bindings_for(config).preflight_checks(config, check)
    return {
        "passed": all(item["passed"] for item in checks if item["required"]),
        "all_recorded_checks_passed": all(item["passed"] for item in checks),
        "checks": checks,
        "next_step": "Rerun prerequisite checks after resolving each failed item. Software checks do not certify wiring or SMS delivery.",
    }


# Only the router distribution and a full development checkout ship these tests.
_TESTS = Path(__file__).resolve().parents[1] / "tests"
UNIT_TESTS_INCLUDED = all(
    (_TESTS / name).is_file() for name in ("__init__.py", "test_router_units.py")
)


# Run the bundled isolated suite with a bounded report and no production side effects.
def run_units():
    import subprocess

    if not UNIT_TESTS_INCLUDED:
        return {"passed": False, "report": "This installation does not include the router tests."}

    result = subprocess.run(
        [sys.executable, "-m", "unittest", "tests.test_router_units"],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=20,
    )
    return {"passed": result.returncode == 0, "report": (result.stdout + result.stderr)[-12000:]}


# Print a prerequisite report suitable for the installer or an SSH terminal.
def main(argv=None):
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config")
    parser.add_argument(
        "--modules-only",
        action="store_true",
        help="Check only required Python modules, before importing the monitor",
    )
    args = parser.parse_args(argv)
    if args.modules_only:
        missing = missing_modules()
        if missing:
            print("Missing required Python modules: " + ", ".join(missing))
            print("Fix: " + PYTHON_HELP + ". Rerun /opt/septic_monitor/etc/check")
            return 1
        # Visits need Pacific time at import, before the full configuration check can run.
        from zoneinfo import ZoneInfo

        for zone in ("America/Los_Angeles", "UTC"):
            try:
                ZoneInfo(zone)
            except (KeyError, OSError, ValueError) as exc:
                print("Missing or invalid timezone data for", zone, exc)
                print(
                    "Fix: restore the packaged zoneinfo files and run checks through /opt/septic_monitor/etc/check"
                )
                return 1
        return 0
    if not args.config:
        parser.error("--config is required")
    # Imported only after the module check: configuration needs fcntl through storage.
    from core.configuration import service_config

    try:
        result = preflight(service_config(args.config, "check"))
    except BlockingIOError:
        print("Configuration update in progress. Retry the prerequisite check.")
        return 1
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print("FAIL: valid installation configuration at " + args.config)
        print("Found: " + str(exc))
        print(
            "Fix: restore valid JSON from your site backup, or review the installed targets/advantech/config.json template. Keep existing subscriptions and counters. Rerun this check."
        )
        return 1
    for item in result["checks"]:
        print(
            ("%s: " % ("PASS" if item["passed"] else "VERIFY" if not item["required"] else "FAIL"))
            + item["requirement"]
            + " — "
            + item["found"]
        )
        if item["resolution"]:
            print("  Fix: " + item["resolution"])
    print(result["next_step"])
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
