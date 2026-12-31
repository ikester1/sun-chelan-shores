"""Drive the existing paired simulator and cellphone from a private workstation fixture."""

from contextlib import ExitStack
import sys
from pathlib import Path
from urllib.error import HTTPError

from playwright.sync_api import expect, sync_playwright

from check_browser import console

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.browser_checks.backend import private_pair
from tools.browser_checks.common import get, post, wait_for, control


def reject(base: str, path: str, data: dict) -> None:
    """Stale simulator controls must be refused even if another page is still open."""
    try:
        post(base, path, data)
    except HTTPError as error:
        assert error.code == 400, error
        return
    raise AssertionError(f"Accepted a conflicting edit on {path}")


def setup(bases: list, configs: list, url: str, restart) -> None:
    """Configure only two private stations, with a fictional local phone."""
    (Path(configs[0]["subscriptions_file"]).parent / "fixture-url").write_text(url)
    wait_for(lambda: get(bases[0]).get("token"))
    restart()
    wait_for(lambda: control(bases[0]).get("fixture"))
    post(bases[0], "/api/sms/message", {"sender": "2065550101", "message": "SUBSCRIBE Morgan"})
    wait_for(lambda: get(bases[0]).get("subscriber_count") == 1)


def run_check(browser, bases: list, url: str, stop_fixture) -> None:
    """Connect, exercise, confirm an actual text, then recover local control without a reset."""
    base = bases[0]
    dashboard = browser.new_page(viewport={"width": 1370, "height": 860})
    phone = browser.new_page(viewport={"width": 410, "height": 775})
    fixture = browser.new_page()
    errors = []
    for page in (dashboard, phone, fixture):
        page.set_default_timeout(7500)
        page.on("pageerror", lambda err: errors.append(str(err)))
    dashboard.goto(base + "/simulator")
    phone.goto(base + "/phone?phone=%2B12065550101")
    fixture.goto(url)
    expect(fixture.locator("#link")).to_have_text("Fixture online")
    expect(dashboard.locator("#source-name")).to_contain_text("Simulator")
    identity = get(base, "/api/phone")["session_id"]
    fixture.click("#pauseBtn")
    expect(fixture.locator("#pauseBtn")).to_have_text("Paused")
    elapsed = fixture.locator("#runElapsed").inner_text()
    post(base, "/api/simulation-control", {"paused": True})
    before = control(base)
    initial = get(url.rstrip("/"), "/api/state")
    dashboard.click("#switch-source")
    expect(dashboard.locator("#source-name")).to_contain_text("Lakeside fixture")
    expect(dashboard.locator("#water-view")).to_be_hidden()
    paired = control(base)
    aligned = get(url.rstrip("/"), "/api/state")
    packet = get(url.rstrip("/"), "/api/inputs")
    for station in (packet, packet["sand"]):
        assert set(station["state"]) == {
            "run",
            "calendar",
            "wall",
            "zone",
            "second",
            "word",
            "speed",
        }
        assert all(set(change) == {"id", "second", "word"} for change in station["events"])
    assert paired["now"] == before["now"] and int(paired["now"]) == aligned["wall"]
    assert paired["timezone"] == aligned["zone"]
    assert aligned["second"] == initial["second"] and not aligned["speed"]
    assert aligned["calendar"] == initial["calendar"] + 1
    fixture.reload()
    expect(fixture.locator("#stamp")).to_have_text(aligned["clock"])
    expect(fixture.locator("#clockLabel")).to_have_text(aligned["date"])
    expect(fixture.locator("#runElapsed")).to_have_text(elapsed)
    assert get(url.rstrip("/"), "/api/state")["calendar"] == aligned["calendar"]
    fixture.click("#pauseBtn")
    expect(fixture.locator("#pauseBtn")).to_have_text("Running")
    lift = dashboard.frame_locator("#local-frame")
    expect(lift.locator("#fixture-reading")).to_contain_text("Local controls disabled")
    for site in bases:
        reject(site, "/api/simulation-control", {"rate": 100})
        reject(site, "/api/simulation", {"reset_simulator": True})
        reject(site, "/api/simulation", {"lifecycle": "station_power", "value": False})
    reject(base, "/api/fixture", {"revision": 0, "connect": False})
    reject(base, "/api/introduction", {"action": "start"})
    fixture.fill("#speed", "50")
    fixture.click("#powerState")
    expect(phone.locator("#messages")).to_contain_text(
        "Lift Station has lost power. The pumps will not run until power returns.", timeout=12000
    )
    expect(phone.locator("#messages")).to_contain_text("LIMIT WATER USE")
    fixture.click("#powerState")
    expect(phone.locator("#messages")).to_contain_text(
        "Power is back on at Lift Station.", timeout=12000
    )
    phone.screenshot(path="/tmp/lakeside-control-power.png")
    fixture.click("#inflow")
    fixture.click("#planBtn")
    fixture.click("#add")
    fixture.select_option("#planFlow", "exercise")
    fixture.click("#begin")
    expect(fixture.locator("#planState")).to_have_text("Experiment running")
    with fixture.expect_response("**/api/control") as response:
        fixture.fill("#speed", "64")
    assert 59 < response.value.json()["speed"] < 61
    fixture.close()
    expect(phone.locator("#messages")).to_contain_text("A pump didn't start", timeout=16000)
    expect(lift.locator("#fixture-reading")).to_contain_text("0x14C")
    dashboard.screenshot(path="/tmp/lakeside-linked-dashboard.png", full_page=True)
    phone.screenshot(path="/tmp/lakeside-linked-phone.png")
    assert get(base, "/api/phone")["session_id"] == identity
    assert get(base, "/api/simulation")["record"]["inputs"]["pump1_running"] is False
    dashboard.click("#switch-source")
    expect(dashboard.locator("#source-name")).to_contain_text("Simulator")
    expect(dashboard.locator("#water-view")).to_be_visible()
    expect(lift.locator("#fixture-reading")).to_be_hidden()
    assert control(base)["rate"] == 0
    assert get(base, "/api/phone")["session_id"] == identity
    assert get(url.rstrip("/"), "/api/state")["plan"]["state"] == "running"
    assert not errors, errors
    dashboard.screenshot(path="/tmp/lakeside-local-dashboard.png", full_page=True)
    dashboard.click("#switch-source")
    expect(dashboard.locator("#source-name")).to_contain_text("Lakeside fixture")
    # The linked monitor alone must report the later starts, even after a source handoff.
    fixture = browser.new_page()
    fixture.goto(url)
    expect(fixture.locator("#link")).to_have_text("Fixture online")
    linked = control(base)
    assert linked["fixture"]["calendar"] == aligned["calendar"] + 1
    assert linked["fixture"]["wall"] - linked["fixture"]["lag"] == int(linked["now"])
    fixture.fill("#speed", "100")
    expect(phone.locator("#messages")).to_contain_text("PUMP UPDATE", timeout=55000)
    expect(phone.locator("#messages")).to_contain_text("Both pumps have started.")
    expect(phone.locator("#messages")).not_to_contain_text(
        "Pumping at Lift Station looks normal now."
    )
    assert "monitor" not in get(url.rstrip("/"), "/api/state")
    # Finish replaying admitted seconds before timing detection of a disconnected source.
    fixture.click("#pauseBtn")
    expect(fixture.locator("#pauseBtn")).to_have_text("Paused")
    final_second = get(url.rstrip("/"), "/api/inputs")["state"]["second"]
    wait_for(lambda: control(base)["fixture"]["second"] == final_second, timeout=60)
    wait_for(lambda: control(base)["fixture"]["lag"] == 0, timeout=60)
    fixture.close()
    stop_fixture()
    expect(dashboard.locator("#source-warning")).to_contain_text("Monitor time paused")
    expect(lift.locator("#fixture-reading")).to_contain_text("Fixture link interrupted")
    reject(base, "/api/simulation-control", {"paused": False})
    dashboard.click("#switch-source")
    expect(dashboard.locator("#water-view")).to_be_visible()
    assert get(base, "/api/phone")["session_id"] == identity
    assert not errors, errors
    dashboard.close()
    phone.close()


if __name__ == "__main__":
    with ExitStack() as rig, private_pair("fixture") as args, sync_playwright() as pw:
        url = rig.enter_context(console())
        setup(args[0], args[1], url, args[2])
        browser = pw.chromium.launch()
        run_check(browser, args[0], url, rig.close)
        browser.close()
        print("Paired simulator and cellphone verified on private ports.")
