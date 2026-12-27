#!/usr/bin/env python3
"""Private two-host browser acceptance; requires developer-only Playwright/Chromium."""

import argparse
from contextlib import contextmanager
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.browser_checks.common import get, wait_for, control, set_control
from tools.browser_checks.recovery import check_reboot_indicator, check_watchdog_fault
from tools.browser_checks.link import check_link_controls
from tools.browser_checks.tanks import check_tank_layout, check_presentation_review
from tools.browser_checks.preview import check_homeowner_preview, check_simulator_dialogs
from tools.browser_checks.service import check_cellular, check_web_status, check_subscriber_review
from tools.browser_checks.installation import check_commissioning_views, check_installation
from tools.browser_checks.lifecycle import (
    check_panel_reset,
    check_reset_standalone,
    check_monitor_lifecycle,
    check_pairing_review,
)
from tools.browser_checks.panels import check_station_breaker_layout
from tools.browser_checks.journey import check_workspace
from tools.browser_checks.backend import private_pair, enroll_pair


# Close Chromium on every exit, including a failed scenario.
@contextmanager
def private_browser():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            yield browser
        finally:
            browser.close()


# Group focused checks by the initial station state they require.
PAUSED = {
    "dialogs": check_simulator_dialogs,
    "station-breaker-layout": check_station_breaker_layout,
    "watchdog": check_watchdog_fault,
}
PAIRED = {
    "cellular": check_cellular,
    "subscriber-review": check_subscriber_review,
    "web-status": check_web_status,
    "preview": check_homeowner_preview,
    "presentation": check_presentation_review,
    "tank-layout": check_tank_layout,
    "link": check_link_controls,
    "reboot": check_reboot_indicator,
}


# Preserve the existing, mutually exclusive focused CLI options.
def selection():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    selection = parser.add_mutually_exclusive_group()
    for name in (
        "commissioning",
        "installation",
        "panel-reset",
        "reset-standalone",
        "monitor-lifecycle",
        "pairing-review",
        *PAUSED,
        *PAIRED,
    ):
        selection.add_argument(f"--{name}-only", dest="scenario", action="store_const", const=name)
    return parser.parse_args().scenario


# Select the least backend setup needed by the requested check.
def run(browser, scenario, bases, configs, restart):
    if scenario == "installation":
        for base in bases:
            wait_for(lambda base=base: get(base, "/api/simulation").get("installed") is False)
        return check_installation(browser, bases)
    for base in bases:
        wait_for(lambda base=base: get(base).get("token"))
    if scenario == "panel-reset":
        return check_panel_reset(browser, bases, restart)
    if scenario == "reset-standalone":
        return check_reset_standalone(browser, bases)
    if scenario == "monitor-lifecycle":
        set_control(bases[0], {"rate": 60, "paused": False})
        return check_monitor_lifecycle(browser, bases)
    initial = control(bases[0])
    assert (
        initial["rate"] == 0
        and initial["occupancy_mode"] == "fixed"
        and initial["occupied_homes"] == 4
    )
    if scenario in PAUSED:
        return PAUSED[scenario](browser, bases)
    set_control(bases[0], {"occupancy_mode": "inputs", "paused": False})
    if scenario == "pairing-review":
        return check_pairing_review(browser, bases)
    enroll_pair(bases)
    if scenario in PAIRED:
        return PAIRED[scenario](browser, bases)
    check_workspace(browser, bases, configs)


# Commissioning needs only synthetic pages. All other checks own a private simulator.
def main():
    scenario = selection()
    with private_browser() as browser:
        if scenario == "commissioning":
            check_commissioning_views(browser)
        else:
            with private_pair(scenario) as pair:
                run(browser, scenario, *pair)
    print("PASS:", scenario or "paired simulator browser acceptance")


if __name__ == "__main__":
    main()
