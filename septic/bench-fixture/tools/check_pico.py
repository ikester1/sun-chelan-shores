"""Exercise the real appliance package with a private gateway and a landscape touch browser."""

import argparse
from contextlib import contextmanager
from ipaddress import ip_network
import json
from pathlib import Path
import signal
import socket
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
import time
from urllib.request import urlopen

from playwright.sync_api import Browser, expect, sync_playwright

from check_browser import check_builtins, check_operator_words, check_selectors
from pico_trial import command
from wifi_gateway import Gateway, Handler


@contextmanager
def appliance(root: Path):
    """Run a new boot on temporary flash with the same Unix port as the launcher."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    with subprocess.Popen(command(port, "America/Los_Angeles"), cwd=root) as device:
        url = f"http://127.0.0.1:{port}/"
        try:
            for _ in range(60):
                if device.poll() is not None:
                    raise RuntimeError("MicroPython stopped unexpectedly")
                try:
                    with urlopen(url + "api/state", timeout=2) as response:
                        assert json.load(response)["mode"] == "standby"
                    break
                except OSError:
                    time.sleep(0.05)
            else:
                raise RuntimeError("No response from trial")
            yield port
        finally:
            if device.poll() is None:
                device.send_signal(signal.SIGINT)
                device.wait(timeout=5)


@contextmanager
def gateway(port: int, sand_port: int = 0):
    """Use a private gateway with no simulator or workstation fixture attached."""

    class Local(Handler):
        hostname = "localhost"
        network = ip_network("127.0.0.0/8")
        pico_port = port
        sand_pico_port = sand_port

    with Gateway(("127.0.0.1", 0), Local) as listener:
        Local.primary = listener.server_port
        thread = Thread(target=listener.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{listener.server_port}/pico/"
        finally:
            listener.shutdown()
            thread.join()


def check_confirmed_controls(page, base: str):
    """Hold real poll replies and reject edits. A tap or timer alone cannot move a float."""
    blocked = []

    def hold(route):
        """Let the test decide when the browser receives each response."""
        blocked.append(route)

    def take():
        """Wait for the next intercepted request without assuming a network delay."""
        deadline = time.monotonic() + 4
        while not blocked and time.monotonic() < deadline:
            page.wait_for_timeout(10)
        return blocked.pop(0)

    page.route("**/api/state", hold)
    page.goto(base)
    first = take()
    expect(page.locator("#inflow")).to_be_hidden()
    first.continue_()
    page.unroute("**/api/state", hold)
    expect(page.locator("#link")).to_have_text("Fixture online")
    flow, switch = page.locator("#flowMode"), page.locator("#switch1")
    lead = page.locator("#float-lead")
    expect(lead).to_have_class("floatRow")
    page.route("**/api/control", hold)
    for selector, chosen, confirmed in ((flow, "heavy", "normal"), (switch, "off", "auto")):
        selector.select_option(chosen)
        edit = take()
        expect(selector).to_have_value(confirmed)
        edit.fulfill(status=409, json={"error": "Rejected by test fixture"})
        expect(page.locator("#notice")).to_have_text("Rejected by test fixture")
        expect(page.locator("main")).not_to_have_attribute("inert", "")
        expect(selector).to_have_value(confirmed)
    page.unroute("**/api/control", hold)

    page.route("**/api/live", hold)
    stale = take()
    old = stale.fetch()
    lead.tap()
    with page.expect_response("**/api/control") as reply:
        page.tap("#apply")
    data = reply.value.json()
    assert "values" in data and 0 <= data["next_read_ms"] <= 1000
    pending = take()
    # Withhold the reading beyond the tick. Only the actual reply can change the display.
    page.wait_for_timeout(100)
    expect(lead).to_have_class("floatRow")
    pending.continue_()
    expect(lead).to_have_class("floatRow up held")
    stale.fulfill(response=old)
    page.wait_for_timeout(100)
    expect(lead).to_have_class("floatRow up held")
    lead.tap()
    release = take()
    expect(lead).to_have_class("floatRow up held")
    release.continue_()
    page.unroute("**/api/live", hold)
    expect(lead).to_have_class("floatRow")
    page.goto("about:blank")


def exercise(page, port: int, base: str):
    """Check software boundaries, clock autonomy, rejection of stale writes and flash download."""
    page.goto(base.rstrip("/"))
    expect(page.locator("#deviceMode")).to_have_text("Software trial · Real time")
    expect(page.locator("#outputMode")).to_have_text("Outputs disconnected")
    expect(page.locator("#source")).to_contain_text("Workstation clock")
    expect(page.locator("#pacing")).to_be_hidden()
    page.screenshot(path="/tmp/lakeside-trial-station.png")
    assert page.request.get(base + "api/inputs").status == 404
    local = f"http://127.0.0.1:{port}/"
    state = page.request.get(local + "api/state").json()
    assert state["health"]["outputs"] == "disconnected"
    assert page.request.get(local + "wifi.json").status == 404
    assert (
        page.request.post(
            local + "api/control", data={}, headers={"Origin": "http://other.test"}
        ).status
        == 403
    )
    with socket.create_connection(("127.0.0.1", port)) as stalled:
        stalled.sendall(b"POST /api/control HTTP/1.1\r\n")
        page.select_option("#flowMode", "heavy")
        expect(page.locator("#flowMode")).to_have_value("heavy")
        expect(page.locator("#inflow")).to_have_text("Inflow OFF")
        page.tap("#inflow")
        expect(page.locator("#inflow")).to_have_text("Inflow ON")
        expect(page.locator("#flowDetail")).to_contain_text("10 gal/min")
        stale = dict(op="inflow", paused=True, revision=state["revision"])
        assert (
            page.request.post(
                base + "api/control", data=stale, headers={"Origin": base[:-6]}
            ).status
            == 409
        )
        page.tap("#powerState")
        expect(page.locator("#powerText")).to_have_text("OFF")
        expect(page.locator("#flowDetail")).to_contain_text("10 gal/min")
        page.tap("#active button")
        expect(page.locator("#powerText")).to_have_text("ON")
    page.tap("#inflow")
    expect(page.locator("#inflow")).to_have_text("Inflow OFF")
    page.goto("about:blank")
    check_builtins(page, base)
    plan = json.loads(
        (Path(__file__).resolve().parents[1] / "experiments/lakeside-14-day.json").read_text()
    )
    expect(page.locator("#inflow")).to_have_text("Inflow OFF")
    page.screenshot(path="/tmp/lakeside-pico-ready.png")
    page.tap("#begin")
    expect(page.locator("#planState")).to_have_text("Experiment running")
    expect(page.locator("#planState")).to_have_css("background-color", "rgb(19, 114, 67)")
    expect(page.locator("#planTitle")).to_have_text("14-day trial")
    expect(page.locator("#planElapsed")).to_contain_text("Elapsed")
    expect(page.locator("#intro")).to_contain_text("Inflow is on")
    expect(page.locator("#inflow")).to_have_text("Inflow ON")
    page.tap("#inflow")
    expect(page.locator("#back")).to_have_text("Keep inflow ON")
    expect(page.locator("#apply")).to_have_text("Stop inflow")
    page.screenshot(path="/tmp/lakeside-pico-confirm.png")
    page.tap("#back")
    assert page.request.get(base + "api/state").json()["mode"] == "exercise"
    page.tap("#inflow")
    page.tap("#apply")
    expect(page.locator("#intro")).to_contain_text("Inflow is OFF")
    expect(page.locator("#inflow")).to_have_text("Inflow OFF")
    page.screenshot(path="/tmp/lakeside-pico-inlet.png")
    page.tap("#inflow")
    expect(page.locator("#intro")).to_contain_text("Inflow is on")
    page.reload()
    expect(page.locator("#planState")).to_have_text("Experiment running")
    expect(page.locator("#planTitle")).to_have_text("14-day trial")
    page.screenshot(path="/tmp/lakeside-pico-running.png")
    page.tap("#builtIn")
    expect(page.locator(".loadPlan").first).to_be_disabled()
    page.tap("#dismiss")
    assert page.request.get(base + "api/last").json() == plan
    expect(page.locator("#flowMode")).to_have_value("exercise")
    page.locator(".running").last.scroll_into_view_if_needed()
    assert page.locator("#steps").evaluate("b=>b.scrollTop>0")
    page.locator(".running").last.get_by_text("Edit", exact=True).click()
    page.fill('#fields [aria-label="Duration"]', "18")
    page.wait_for_timeout(900)
    expect(page.locator('#fields [aria-label="Duration"]')).to_have_value("18")
    page.tap("#apply")
    expect(page.locator(".running").last).to_contain_text("18 hr")
    expect(page.locator("#planTitle")).to_have_text("Experiment steps")
    plan["rows"][-1]["duration"] = 18 * 3600
    page.screenshot(path="/tmp/lakeside-trial-plan.png")
    page.tap('nav [data-page="station"]')
    check_selectors(page)
    page.tap('nav [data-page="history"]')
    expect(page.locator("#health")).to_contain_text("0 missed readings")
    expect(page.locator("#events")).to_contain_text("Expected lights")
    check_operator_words(page)
    expect(page.locator("#recordCount")).not_to_have_text("…")
    expect(page.locator("#started")).to_contain_text("Started")
    expect(page.locator("#logSize")).to_contain_text("KiB")
    with page.expect_download() as experiment:
        page.tap("#downloadExperiment")
    trial = json.loads(experiment.value.path().read_text())
    assert trial["start_retained"] and trial["format"] == "lakeside-experiment-v1"
    assert all(record[0] != "boot" for record in trial["records"])
    assert any(
        r[0] == "control" and r[1][1:] == ["select", "alternator", "b"] for r in trial["records"]
    )
    assert [r[2] for r in trial["records"] if r[0] == "plan"][-1] == plan
    with page.expect_download() as file:
        page.tap("#download")
    capture = json.loads(file.value.path().read_text())
    assert capture["damaged_records_or_segments"] == 0
    assert [row[2] for row in capture["records"] if row[0] == "plan"][-1] == plan
    assert capture["state"]["second"] > state["second"] and capture["state"]["mode"] == "exercise"
    assert page.request.get(base + "api/last").json() == plan
    page.select_option("#flowMode", "heavy")
    expect(page.locator("#back")).to_have_text("Keep Accelerated")
    expect(page.locator("#apply")).to_have_text("Use Heavy usage")
    assert page.request.get(base + "api/last").json() == plan
    with page.expect_response("**/api/control") as change:
        page.tap("#apply")
    assert change.value.json()["plan"][:2] == ["running", "heavy"]
    expect(page.locator("#flowMode")).to_have_value("heavy")
    plan["flow"] = "heavy"
    assert page.request.get(base + "api/last").json() == plan
    page.goto("about:blank")
    time.sleep(1.2)
    after = page.request.get(base + "api/state").json()
    assert after["second"] > capture["state"]["second"] and after["plan"]["state"] == "running"
    return state["run"], state["revision"]


def check_sand(page, lake: Path, sand: Path) -> None:
    """Operate both packaged stations at once, then restart only Sand Filter."""
    examples = Path(__file__).resolve().parents[1] / "experiments"
    plan = json.loads((examples / "sandfilter-14-day.json").read_bytes())
    with appliance(lake) as local:
        with appliance(sand) as peer, gateway(local, peer) as base:
            url = base + "sandfilter/"
            lake_start = page.request.get(base + "api/state").json()
            page.goto(url)
            expect(page).to_have_title("Sand Filter · Software trial")
            expect(page.locator("#breakerState")).to_contain_text("gal draining")
            expect(page.locator("#pacing")).to_be_hidden()
            assert page.request.get(url + "api/inputs").status == 404
            page.tap("#planBtn")
            page.locator("#file").set_input_files(examples / "lakeside-14-day.json")
            expect(page.locator("#notice")).to_contain_text("Sand Filter")
            page.tap("#builtIn")
            expect(page.locator(".loadPlan")).to_have_count(1)
            page.get_by_role("button", name="Load 14-day trial").tap()
            expect(page.locator(".step")).to_have_count(22)
            expect(page.locator("#planState")).to_have_text("Not started")
            page.tap("#begin")
            expect(page.locator("#planState")).to_have_text("Experiment running")
            expect(page.locator("#flowMode")).to_have_value("normal")
            assert page.request.get(url + "api/last").json() == plan
            page.tap('nav [data-page="station"]')
            check_selectors(page)
            page.tap('nav [data-page="history"]')
            with page.expect_download() as saved:
                page.tap("#download")
            capture = json.loads(saved.value.path().read_bytes())
            assert capture["format"] == "sandfilter-appliance-v1"
            assert capture["state"]["health"]["outputs"] == "disconnected"
            assert capture["channels"]["S2"] == 0x400
            page.goto("about:blank")
        with appliance(sand) as restarted, gateway(local, restarted) as base:
            page.goto(base + "sandfilter/")
            expect(page.locator("#inflow")).to_have_text("Inflow OFF")
            page.tap("#planBtn")
            page.tap("#lastPlan")
            expect(page.locator(".step")).to_have_count(22)
            expect(page.locator("#planState")).to_have_text("Not started")
            lake_end = page.request.get(base + "api/state").json()
            assert lake_end["run"] == lake_start["run"] and lake_end["mode"] == "standby"
            assert lake_end["second"] > lake_start["second"]
            assert page.request.get(base + "api/last").json()["format"] == "lakeside-plan-v2"


def illustrate(browser: Browser, base: str) -> None:
    """Capture the station, inflow and failure controls using a disconnected Pico trial."""
    output = Path(__file__).resolve().parents[1] / "pcb/output"
    page = browser.new_page(
        viewport={"width": 1050, "height": 900}, has_touch=True, device_scale_factor=2
    )
    page.goto(base)
    expect(page.locator("#outputMode")).to_have_text("Outputs disconnected")
    expect(page.locator("#inflow")).to_have_text("Inflow OFF")
    page.select_option("#flowMode", "exercise")
    expect(page.locator("#flowMode")).to_have_value("exercise")
    page.locator(".water-controls").screenshot(path=output / "inflow.png")
    page.locator(".station-pane").screenshot(path=output / "station.png")
    page.tap("#failBtn")
    page.get_by_label("Failure", exact=True).select_option("no_start")
    page.tap("#apply")
    expect(page.locator("#active")).to_contain_text("Pump 1 · Fails to start")
    page.locator(".failures").screenshot(path=output / "failure.png")
    page.locator("#active button").tap()
    expect(page.locator("#faultCount")).to_have_text("None active")
    page.select_option("#flowMode", "normal")
    expect(page.locator("#flowMode")).to_have_value("normal")
    page.close()


def check(root: Path, sand: Path, illustration: bool = False) -> None:
    """Reboot on the same storage. Loading the last plan must never execute it."""
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1024, "height": 768}, has_touch=True)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        with appliance(root) as port, gateway(port) as base:
            if illustration:
                illustrate(browser, base)
            check_confirmed_controls(page, base)
            run, revision = exercise(page, port, base)
        with appliance(root) as port, gateway(port) as base:
            page.goto(base)
            expect(page.locator("#inflow")).to_have_text("Inflow OFF")
            page.tap("#planBtn")
            page.tap("#lastPlan")
            expect(page.locator(".step")).to_have_count(32)
            expect(page.locator("#planFlow")).to_have_value("heavy")
            expect(page.locator("#flowMode")).to_have_value("normal")
            page.locator("#file").set_input_files(
                Path(__file__).resolve().parents[1] / "experiments/lakeside-14-day.json"
            )
            expect(page.locator("#planFlow")).to_have_value("exercise")
            expect(page.locator(".step")).to_have_count(32)
            assert page.request.get(base + "api/last").json()["flow"] == "heavy"
            state = page.request.get(base + "api/state").json()
            assert state["run"] != run and state["plan"]["state"] == "idle" and not state["faults"]
            stale = dict(op="inflow", paused=False, revision=revision)
            assert (
                page.request.post(
                    base + "api/control", data=stale, headers={"Origin": base[:-6]}
                ).status
                == 409
            )
            records = page.request.get(base + "api/export").json()["records"]
            assert [r[1] for r in records if r[0] == "boot"] == [run, state["run"]]
        check_sand(page, root, sand)
        browser.close()
        assert not errors, errors


if __name__ == "__main__":
    import sys

    sys.path[:0] = [str(Path(__file__).resolve().parents[n]) for n in (1, 2)]
    from tools.build_appliance import bundle

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--illustration", action="store_true", help="Refresh the guide’s station controls"
    )
    with TemporaryDirectory() as temp:
        root = Path(temp)
        files = bundle()
        for station in ("lakeside", "sandfilter"):
            for name, content in files.items():
                path = root / station / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
            (root / station / "role.json").write_text(json.dumps(station))
        check(root / "lakeside", root / "sandfilter", parser.parse_args().illustration)
        print("MicroPython trial passed. No board, simulator or live station used.")
