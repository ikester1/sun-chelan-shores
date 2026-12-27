"""Exercise the Wi-Fi gateway on a second loopback address with private station data."""

from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from ipaddress import ip_network
import json
from threading import Thread
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

from check_browser import console
from check_connection import private_pair, setup
from wifi_gateway import Handler

ADDRESS = "127.0.0.2"
NAME = "workstation.test"


@contextmanager
def gateway(port: int, fixture: int, primary: int | None = None):
    """Forward to the real temporary ports without binding any Wi-Fi interface."""

    class TestHandler(Handler):
        hostname = NAME
        network = ip_network("127.0.0.0/8")
        fixture_port = fixture

    TestHandler.primary = primary or port

    with ThreadingHTTPServer((ADDRESS, port), TestHandler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://{NAME}:{port}"
        finally:
            server.shutdown()
            thread.join()


def boundaries(port: int, origin: str) -> None:
    """Keep browser edits on the trusted origin and internal fixture traffic off Wi-Fi."""
    host = urlsplit(origin).netloc
    for path, method, headers, expected in (
        ("/fixture/", "GET", {"Host": "elsewhere.test"}, 403),
        ("/fixture/api/state", "GET", {"Origin": "http://elsewhere.test"}, 403),
        ("/fixture/api/control", "POST", {"Origin": origin, "Content-Length": "8193"}, 413),
        ("/fixture/api/control", "POST", {}, 403),
        ("/fixture/api/control", "POST", {"Origin": "http://elsewhere.test"}, 403),
        ("/fixture/api/inputs", "GET", {}, 404),
        ("/fixture/sandfilter/api/inputs", "GET", {}, 404),
        ("/fixture/sandfilter/api/inputs", "POST", {"Origin": origin}, 404),
        ("/pico/sandfilter/api/inputs", "GET", {}, 404),
        ("/pico/sandfilter/wifi.json", "GET", {}, 404),
        ("/pico/sandfilter/api/control", "POST", {"Origin": "http://elsewhere.test"}, 403),
        ("/fixture/api/export", "GET", {}, 404),
        ("/pico/api/inputs", "GET", {}, 404),
        ("/pico/wifi.json", "GET", {}, 404),
        ("/pico/api/control", "POST", {"Origin": "http://elsewhere.test"}, 403),
        ("/fixture/api/inputs", "POST", {"Origin": origin, "X-Lakeside-Clock": "1"}, 404),
        ("/fixture/api/history", "POST", {"Origin": origin}, 404),
        ("/api/simulator-stop", "POST", {"Origin": origin}, 403),
        ("/fixture/", "GET", {"Host": f"{ADDRESS}:{port}"}, 200),
    ):
        client = HTTPConnection(ADDRESS, port, timeout=4)
        try:
            client.request(method, path, headers={"Host": host, **headers})
            with client.getresponse() as result:
                assert result.status == expected, (path, method, result.status)
        finally:
            client.close()


def check_sand(context, dashboard, station, origin: str) -> None:
    """Select both sources, exercise only Sand Filter and verify separate tablet exports."""
    dashboard.tap("#switch-source")
    dashboard.select_option("#fixture-choice", "sand_filter")
    dashboard.tap("#switch-source")
    expect(dashboard.locator("#source-name")).to_contain_text("Sand Filter fixture")
    expect(dashboard.frame_locator("#local-frame").locator("#fixture-reading")).to_contain_text(
        "Local model"
    )
    dashboard.tap("#switch-source")
    dashboard.select_option("#fixture-choice", "both")
    dashboard.tap("#switch-source")
    expect(dashboard.locator("#source-name")).to_contain_text("Both fixtures")
    peer = dashboard.frame_locator("#peer-frame").locator("#fixture-reading")
    expect(peer).to_contain_text("Controlled by Sand Filter fixture")
    expect(peer).to_contain_text("0x106")
    with context.expect_page() as opened:
        dashboard.tap("#open-sand")
    sand = opened.value
    expect(sand).to_have_url(origin + "/fixture/sandfilter/")
    expect(sand.locator("#link")).to_have_text("Fixture online")
    expect(sand.locator("#otherStation")).to_contain_text("Lakeside")
    expect(sand.locator(".pane-title")).to_have_text("Sand Filter")
    expect(sand.locator("#pauseBtn")).to_have_text("Paused")
    assert sand.evaluate("document.documentElement.scrollWidth <= innerWidth")
    sand.screenshot(path="/tmp/step3-sand.png")
    # Changing one panel advances a joint poll, never the other panel's controls.
    sand.tap("#powerState")
    expect(peer).to_contain_text("0x000")
    sand.tap("#powerState")
    expect(peer).to_contain_text("0x106")
    sand.tap("#planBtn")
    examples = Path(__file__).resolve().parents[1] / "experiments"
    sand.locator("#file").set_input_files(examples / "lakeside-14-day.json")
    expect(sand.locator("#notice")).to_contain_text("Sand Filter")
    sand.tap("#builtIn")
    sand.get_by_role("button", name="Load 14-day trial").tap()
    expect(sand.locator("#planState")).to_have_text("Not started")
    expect(sand.locator(".step")).to_have_count(22)
    sand.screenshot(path="/tmp/step3-plan.png")
    sand.tap("#begin")
    expect(sand.locator("#planState")).to_have_text("Experiment running")
    expect(station.locator("#pauseBtn")).to_have_text("Running")
    sand.tap("#pauseBtn")
    expect(station.locator("#pauseBtn")).to_have_text("Paused")
    sand.tap('nav [data-page="history"]')
    with sand.expect_download() as saved:
        sand.tap("#download")
    data = json.loads(saved.value.path().read_text())
    assert data["metadata"]["format"] == "sandfilter-history-v1"
    assert data["state"]["faults"] == {}
    assert len(data["state"]["plan"]["rows"]) == 22
    assert data["state"]["mode"] == "normal"
    sand.close()


def exercise(browser, origin: str, local: str) -> None:
    """Use the tablet to operate the same station that a desktop browser is watching."""
    context = browser.new_context(viewport={"width": 1024, "height": 768}, has_touch=True)
    context.set_default_timeout(9000)
    tablet = context.new_page()
    desktop = browser.new_page()
    desktop.goto(local)
    expect(desktop.locator("#link")).to_have_text("Fixture online")
    tablet.goto(origin + "/fixture")
    expect(tablet).to_have_url(origin + "/fixture/")
    expect(tablet.locator("#link")).to_have_text("Fixture online")
    assert tablet.evaluate("document.documentElement.scrollWidth <= innerWidth")
    tablet.tap("#pauseBtn")
    expect(desktop.locator("#pauseBtn")).to_have_text("Paused")
    tablet.tap("#help")
    expect(tablet.locator('#fields a[href="/pico/"]')).to_have_count(1)
    with context.expect_page() as opened:
        tablet.tap('#fields a[href$="/simulator"]')
    dashboard = opened.value
    expect(dashboard).to_have_url(origin + "/simulator")
    dashboard.tap("#switch-source")
    expect(dashboard.locator("#source-name")).to_contain_text("Lakeside fixture")
    with context.expect_page() as opened:
        dashboard.tap("#open-fixture")
    station = opened.value
    expect(station).to_have_url(origin + "/fixture/")
    expect(station.locator("#link")).to_have_text("Fixture online")
    # Let the desktop receive the adopted calendar before testing a competing edit.
    desktop.reload()
    expect(desktop.locator("#link")).to_have_text("Fixture online")
    station.tap("#failBtn")
    desktop.click("#inflow")
    expect(desktop.locator("#inflow")).to_have_text("Inflow ON")
    with station.expect_response("**/fixture/api/control") as stale:
        station.tap("#apply")
    assert stale.value.status == 409
    station.tap("#back")
    station.tap("#failBtn")
    station.tap("#apply")
    expect(desktop.locator("#faultCount")).to_have_text("1 active")
    station.tap('nav [data-page="history"]')
    with station.expect_download() as saved:
        station.tap("#download")
    assert json.loads(saved.value.path().read_text())["state"]["faults"] == {"pump1": "no_start"}
    check_sand(context, dashboard, station, origin)
    station.tap("#pauseBtn")
    expect(desktop.locator("#pauseBtn")).to_have_text("Running")
    context.close()
    before = desktop.locator("#stamp").inner_text()
    expect(desktop.locator("#stamp")).not_to_have_text(before)
    expect(desktop.locator("#faultCount")).to_have_text("1 active")
    desktop.click("#active button")
    expect(desktop.locator("#faultCount")).to_have_text("None active")
    desktop.close()


if __name__ == "__main__":
    with private_pair("fixture") as pair, console() as url, sync_playwright() as pw:
        bases, configs, restart = pair
        setup(bases, configs, url, restart)
        primary = urlsplit(bases[0]).port
        second = urlsplit(bases[1]).port
        with (
            gateway(primary, urlsplit(url).port) as address,
            gateway(second, urlsplit(url).port, primary),
        ):
            boundaries(primary, address)
            chromium = pw.chromium.launch(
                args=[f"--host-resolver-rules=MAP {NAME} {ADDRESS}", "--no-proxy-server"]
            )
            exercise(chromium, address, url)
            chromium.close()
        print("Verified Wi-Fi links, controls, concurrent edits, history and tab closure.")
