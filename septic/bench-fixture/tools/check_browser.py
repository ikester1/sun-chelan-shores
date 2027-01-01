"""Check the fixture UI against a temporary console on a private loopback port."""

from contextlib import contextmanager
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from playwright.sync_api import Page, expect, sync_playwright

ADAPTER = Path(__file__).resolve().parents[1] / "fixture/targets/workstation/adapter.py"


def check_operator_words(page: Page) -> None:
    """Check displayed words, menus and accessible labels, leaving machine data untouched."""
    words = page.locator("body").inner_text() + " " + page.title()
    labels = page.locator("[title]:visible,[aria-label]:visible").evaluate_all(
        "nodes=>nodes.map(n=>[n.title,n.getAttribute('aria-label')].join(' ')).join(' ')"
    )
    options = page.locator("select:visible option:not([hidden])").all_text_contents()
    codes = r"\b(?:K\.9|DAS|Pico|relays?|M-7058D|(?:J|K|R|IR|TR|S|CB|GP)\d+|0x[0-9a-f]+)\b"
    displayed = " ".join([words, labels, *options])
    assert not re.search(codes, displayed, re.I), displayed


@contextmanager
def console():
    """Use a fresh station without touching either simulator or an owner's session."""
    with subprocess.Popen(
        [sys.executable, "-B", "-u", str(ADAPTER), "--web-port", "0"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as proc:
        try:
            url = next(line.strip() for line in proc.stdout if line.startswith("http://localhost:"))
            yield url
        finally:
            if proc.poll() is None:
                proc.stdin.write("quit\n")
                proc.stdin.flush()
                proc.wait(timeout=10)
            assert proc.returncode == 0


def check_cycle(browser, url: str) -> None:
    """Present hand-entered L01 boundaries, including a refresh during an older run."""
    page = browser.new_page(viewport={"width": 1024, "height": 768})
    state = page.request.get(url + "api/state").json()
    assert (state["latched"], state["timer_on"], state["timer_period"]) == (False, 270, 3600)
    page.route("**/api/state", lambda route: route.fulfill(json=state))

    def verify(demand, label, time, pump):
        """A new tab must reconstruct the whole cycle from one reading, even while paused."""
        page.goto(url)
        expect(page.locator("#link")).to_have_text("Fixture online")
        expect(page.locator("#demand")).to_have_text(demand)
        expect(page.locator("#timerLabel")).to_have_text(label)
        expect(page.locator("#countdown")).to_have_text(time)
        expect(page.locator("#nextPump")).to_have_text(pump)
        assert page.locator(".cycle").evaluate("b=>b.getBoundingClientRect().bottom <= innerHeight")

    verify("OFF", "Pump cycle", "Idle", "Pump 1")
    expect(page.locator(".floatRow")).to_have_count(5)
    expect(page.locator("#floatMarks > :not(.floatRow), .floatRow .height")).to_have_count(0)
    assert page.locator(".floatRow").evaluate_all(
        "rows => rows.every(n => n.scrollWidth <= n.clientWidth)"
    )

    def check_waterline(inches):
        """Check water and pivot positions against the fixed 29–56 inch scale."""
        column = page.locator("#waterColumn").bounding_box()
        surface = page.locator("#waterFill").bounding_box()["y"]
        scale = column["height"] / 27
        assert abs(surface - (column["y"] + scale * (56 - inches))) < 1
        for part, upper in (("high", 53), ("lag", 50), ("lead", 44), ("stop", 38), ("ro", 33)):
            arm = page.locator("#float-" + part).bounding_box()
            pivot = column["y"] + (56 - upper + 1.5) * scale
            assert abs(arm["y"] + arm["height"] / 2 - pivot) < 1
        return page.locator("#floatMarks").evaluate(
            "m=>getComputedStyle(m,'::before').backgroundImage"
        )

    colors = check_waterline(35)
    assert "linear-gradient" in colors and "rgb(39, 131, 72)" in colors
    assert "rgb(200, 41, 41)" in colors and "rgb(209, 139, 22)" in colors
    idle = page.locator("#waterColumn").bounding_box()
    state.update(
        latched=True,
        mode="exercise",
        inflow="Normal inflow",
        speed=0,
        timer=0,
        s1=True,
        running=[True, False],
        level=44,
    )
    state["contacts"].update(stop=True, lead=True)
    state["rises"].update(stop=1, lead=1)
    verify("ON", "Dosing", "00:04:30", "Pump 2")
    expect(page.locator("#p1")).to_have_text("Running")
    expect(page.locator("#p2")).to_have_text("Stopped")
    check_waterline(44)
    assert page.locator("#waterColumn").bounding_box() == idle
    state["contacts"]["lead"] = False
    state.update(timer=269, level=40)
    verify("ON", "Dosing", "00:00:01", "Pump 2")
    check_waterline(40)
    expect(page.locator("#cycleHint")).to_contain_text("Lead stays ON until the Stop float drops")
    expect(page.locator("#float-lead")).to_have_class("floatRow")
    expect(page.locator("#leadLight")).to_have_class("lamp on")
    # Holding the contact up must not lift the displayed water with it.
    state["faults"] = {"lead": "wet"}
    state["contacts"]["lead"] = True
    expect(page.locator("#float-lead")).to_have_class("floatRow up held")
    assert check_waterline(40) == colors
    state["faults"] = {}
    state["contacts"]["lead"] = False
    state.update(timer=270, s1=False, selected="B", running=[False, False])
    verify("ON", "Dose pause", "00:55:30", "Pump 2")
    state.update(timer=1465, level=35.6)
    verify("ON", "Dose pause", "00:35:35", "Pump 2")
    expect(page.locator("#float-stop")).to_have_class("floatRow up")
    assert check_waterline(35.6) == colors
    page.screenshot(path="/tmp/lakeside-stop-gradient.png")
    state.update(timer_period=4200, timer_on=300, timer=310)
    verify("ON", "Dose pause", "01:04:50", "Pump 2")
    for key in ("latched", "timer_on", "timer_period", "positions", "net_gpm"):
        del state[key]
    state.update(timer=3599)
    verify("ON", "Dose pause", "00:00:01", "Pump 2")
    expect(page.locator("#netFlow")).to_have_text("— gpm")
    state.update(timer=0, s1=True, faults={"alternator": "stuck", "pump2": "no_start"})
    verify("ON", "Dosing", "00:04:30", "Pump 2")
    state.update(timer=None, s1=False, faults={"power": "off"})
    verify("OFF", "Pump cycle", "Power OFF", "—")
    page.close()


def check_timeline(browser, url: str, width: int) -> None:
    """Hold the live window still across waits, simultaneous faults and a pause."""
    page = browser.new_page(viewport={"width": width, "height": 768})
    state = page.request.get(url + "api/state").json()
    plan = json.loads((ADAPTER.parents[3] / "experiments/lakeside-14-day.json").read_text())
    rows = plan["rows"]
    for row in rows:
        row.update(state="pending", due=row["value"])
    state.update(
        second=1,
        mode="exercise",
        flow="exercise",
        inflow="Accelerated",
        speed=1,
        plan=dict(plan, state="running", start=0, end=None),
    )
    page.route("**/api/state", lambda route: route.fulfill(json=state))
    page.goto(url)
    current = page.locator("#current")
    expect(current).to_contain_text("Normal operation")
    expect(page.locator("#trackLeft")).to_have_text("13 days left")
    for seconds, expected in [
        (86400, "1 day"),
        (86399, "23 hr"),
        (3600, "1 hr"),
        (3599, "59 min"),
        (60, "1 min"),
        (59, "59 sec"),
        (0, "0 sec"),
    ]:
        assert page.evaluate("n=>overviewTime(n)", seconds) == expected
    assert page.locator("#track > .flex").evaluate("n=>n.scrollWidth <= n.clientWidth")
    frame = current.bounding_box()
    expect(page.locator("#upcoming .trackRow")).to_have_count(3)
    for row in rows[:2]:
        row.update(state="done", ended=row["due"] + row["duration"])
    state["second"] = 216000
    rows[2]["state"] = "active"
    state.update(faults={"alternator": "b"}, expiry={"alternator": 259200})
    state["positions"]["alternator"] = "b"
    expect(current).to_contain_text("Step 3")
    expect(page.locator("#previous .trackRow")).to_have_count(2)
    expect(current.locator("progress")).to_have_js_property("position", 0.5)
    assert current.bounding_box() == frame
    page.screenshot(path=f"/tmp/fixture-progress-{width}.png")
    state["second"] = 227000
    rows[3]["state"] = "active"
    state["faults"]["cs2"] = "open"
    state["expiry"]["cs2"] = 237600
    expect(current).to_contain_text("Step 4")
    expect(current.locator("progress")).to_have_count(2)
    assert current.bounding_box() == frame
    for row in rows[2:4]:
        row.update(state="done", ended=row["due"] + row["duration"])
    rows[4]["state"] = "active"
    state.update(second=259201, faults={}, expiry={}, inflow_until=295200)
    expect(current).to_contain_text("Pause ends in")
    assert current.bounding_box() == frame
    page.close()


def check_positions(browser, url: str, width: int) -> None:
    """Keep taps, scroll and keyboard focus on the same controls through an automatic poll."""
    page = browser.new_page(viewport={"width": width, "height": 768})
    state = page.request.get(url + "api/state").json()
    page.route("**/api/state", lambda route: route.fulfill(json=state))
    page.goto(url)
    expect(page.locator("#link")).to_have_text("Fixture online")
    elements = page.locator(
        "#waterColumn,#netFlow,#failBtn,#planBtn,#pauseBtn,#inflow,#flowMode,#switch1,#powerState"
    )

    def boxes():
        """Compare positions for both the control panel and the actions alongside it."""
        return elements.evaluate_all("nodes=>nodes.map(n=>n.getBoundingClientRect().toJSON())")

    before = boxes()
    flow = page.locator(".floats #waterColumn + #netFlow")
    expect(flow).to_have_text("0.0 gpm")
    expect(flow).to_have_css("font-size", "13px")
    expect(flow).to_have_css("font-weight", "400")
    expect(page.locator(".floats")).not_to_contain_text("Rises")
    state.update(
        mode="normal",
        net_gpm=-52.186,
        faults={k: v[0] for k, v in state["choices"].items()},
        inflow="Normal inflow during recovery",
        speed=0,
        alarm=True,
        clock="11:59:59 PM PST",
    )
    expect(page.locator("#faultCount")).to_have_text(str(len(state["choices"])) + " active")
    expect(flow).to_have_text("↑ 52.2 gpm")
    assert flow.evaluate("n=>n.scrollWidth<=n.clientWidth")
    page.evaluate("notice('Review the current failures.')")
    assert boxes() == before, (width, before, boxes())
    assert page.locator(".failures .actions button").evaluate_all(
        "a=>a.every(b=>b.scrollWidth<=b.clientWidth)"
    )
    page.locator("#active button").nth(6).focus()
    top = page.locator("#active").evaluate("n=>n.scrollTop")
    del state["faults"][list(state["faults"])[-1]]
    state["net_gpm"] = 0.002
    expect(flow).to_have_text("0.0 gpm")
    expect(page.locator("#faultCount")).to_have_text(str(len(state["faults"])) + " active")
    expect(page.locator("#active button").nth(6)).to_be_focused()
    assert page.locator("#active").evaluate("n=>n.scrollTop") == top
    assert boxes() == before, (width, before, boxes())
    page.close()


def check_builtins(page, url: str) -> None:
    """Compare both draft copies to the trial files without starting or changing the station."""
    before = page.request.get(url + "api/state").json()
    page.goto(url + "#experiment")
    expect(page.locator("#link")).to_have_text("Fixture online")
    examples = ADAPTER.parents[3] / "experiments"
    for name, filename in (
        ("High Water test", "lakeside-high-water-return.json"),
        ("14-day trial", "lakeside-14-day.json"),
    ):
        page.tap("#builtIn")
        if name == "14-day trial":
            expect(page.locator("#fields")).to_contain_text("replaces your draft")
            page.screenshot(path="/tmp/lakeside-built-ins.png")
        page.get_by_role("button", name="Load " + name).tap()
        expect(page.locator("#planTitle")).to_have_text(name)
        expect(page.locator("#planState")).to_have_text("Not started")
        expect(page.locator("#begin")).to_have_text("Start experiment & inflow")
        expect(page.locator("#intro")).to_contain_text("Inflow turns on automatically")
        expect(page.locator("#begin")).to_have_css("background-color", "rgb(180, 51, 47)")
        assert page.locator("#begin").evaluate(
            "b=>b.getBoundingClientRect().bottom<=document.querySelector('#steps').getBoundingClientRect().top"
        )
        expected = json.loads((examples / filename).read_text())
        rate = "Accelerated" if expected["flow"] == "exercise" else "Heavy usage"
        expect(page.locator("#intro")).to_contain_text("This plan uses " + rate)
        expect(page.locator(".step")).to_have_count(len(expected["rows"]))
        expect(page.locator("#planFlow")).to_have_value(expected["flow"])
        with page.expect_download() as file:
            page.tap("#save")
        assert json.loads(file.value.path().read_text()) == expected
        assert page.locator("#begin").evaluate("b=>b.getBoundingClientRect().bottom<=innerHeight")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    after = page.request.get(url + "api/state").json()
    for key in ("revision", "mode", "plan", "flow", "last_plan", "faults"):
        assert before.get(key) == after.get(key), key


def check_empty_plan(browser, url: str) -> None:
    """An empty draft changes nothing. Removing the last pending failure preserves Normal."""
    page = browser.new_page(viewport={"width": 1024, "height": 768}, has_touch=True)
    check_builtins(page, url)
    page.select_option("#planFlow", "normal")
    expect(page.locator("#planTitle")).to_have_text("Experiment steps")
    expect(page.locator("#planFlow")).to_have_value("normal")
    page.get_by_role("button", name="Remove failure 1", exact=True).tap()
    page.tap("#builtIn")
    page.get_by_role("button", name="Load 14-day trial").tap()
    expect(page.locator(".step")).to_have_count(32)
    expect(page.locator("#planFlow")).to_have_value("exercise")
    page.goto("about:blank")
    page.goto(url)
    expect(page.locator("#link")).to_have_text("Fixture online")
    before = page.request.get(url + "api/state").json()
    page.click('nav [data-page="experiment"]')
    expect(page.locator("#planTitle")).to_have_text("No failures scheduled")
    expect(page.locator("#intro")).to_contain_text("Tap Inflow OFF")
    page.click("#add")
    page.get_by_role("button", name="Remove failure 1").click()
    expect(page.locator("#steps")).to_be_empty()
    expect(page.locator("#begin")).to_be_hidden()
    expect(page.locator("#save")).to_be_disabled()
    assert page.request.get(url + "api/state").json()["revision"] == before["revision"]
    page.screenshot(path="/tmp/lakeside-empty.png", full_page=True)
    page.get_by_role("button", name="View controls").click()
    page.click("#inflow")
    expect(page.locator("#inflow")).to_have_text("Inflow ON")
    page.click("#planBtn")
    expect(page.locator("#steps")).to_be_empty()
    expect(page.locator("#intro")).to_contain_text("Water from four homes fills the tank.")
    page.click("#add")
    expect(page.locator("#steps [aria-label=Start]")).to_have_value("call")
    page.click("#begin")
    page.get_by_role("button", name="Remove", exact=True).click()
    expect(page.locator("#planTitle")).to_have_text("No failures scheduled")
    page.reload()
    expect(page.locator("#link")).to_have_text("Fixture online")
    page.click('nav [data-page="experiment"]')
    expect(page.locator("#steps")).to_be_empty()
    after = page.request.get(url + "api/state").json()
    assert after["plan"]["rows"] == [] and not after["faults"]
    assert after["mode"] == "normal" and after["speed"] == before["speed"]
    assert after["run"] == before["run"]
    check_inflow(page, url)
    page.close()


def check_flow(browser, url: str) -> None:
    """Exercise the title bar without a plan, then temporarily override it from a draft."""
    page = browser.new_page(viewport={"width": 1024, "height": 768}, has_touch=True)
    page.goto(url)
    expect(page.locator("#link")).to_have_text("Fixture online")
    page.tap("#pauseBtn")
    expect(page.locator("#actualSpeed")).to_have_text("Paused")

    def choose(flow):
        """Wait for server acknowledgment rather than relying on the native selection."""
        with page.expect_response("**/api/control") as reply:
            page.select_option("#flowMode", flow)
        result = reply.value.json()
        assert result["flow"] == flow
        expect(page.locator("#flowMode")).to_have_value(flow)
        return result

    off = choose("heavy")
    assert off["mode"] == "standby" and off["plan"]["state"] == "idle"
    page.tap("#inflow")
    expect(page.locator("#flowDetail")).to_contain_text("10 gal/min")
    page.screenshot(path="/tmp/lakeside-heavy.png")
    page.reload()
    expect(page.locator("#flowMode")).to_have_value("heavy")
    assert choose("exercise")["second"] == off["second"]
    expect(page.locator("#flowDetail")).to_have_text("Faster filling")
    page.tap("#planBtn")
    page.tap("#addPause")
    expect(page.locator("#planFlow")).to_have_value("exercise")
    page.select_option("#planFlow", "heavy")
    expect(page.locator("#flowMode")).to_have_value("exercise")
    with page.expect_download() as file:
        page.tap("#save")
    plan = json.loads(file.value.path().read_text())
    assert plan["flow"] == "heavy"
    page.select_option("#planFlow", "normal")
    page.locator("#file").set_input_files(file.value.path())
    expect(page.locator("#planFlow")).to_have_value("heavy")
    expect(page.locator("#flowMode")).to_have_value("exercise")
    expect(page.locator("#begin")).to_have_text("Start experiment")
    expect(page.locator("#intro")).to_contain_text("pause starts immediately")
    page.tap("#begin")
    expect(page.locator("#flowMode")).to_have_value("heavy")
    expect(page.locator("#flowLabel")).to_have_text("Paused by experiment")
    page.select_option("#flowMode", "normal")
    expect(page.locator("#back")).to_have_text("Keep Heavy usage")
    expect(page.locator("#flowMode")).to_have_value("heavy")
    page.tap("#back")
    assert page.request.get(url + "api/state").json()["flow"] == "heavy"
    page.select_option("#flowMode", "normal")
    with page.expect_response("**/api/control") as reply:
        page.tap("#apply")
    during = reply.value.json()
    assert during["inflow_until"] and during["plan"]["flow"] == "normal"
    page.tap("#cancel")
    page.tap("#apply")
    expect(page.locator("#flowMode")).to_have_value("exercise")
    expect(page.locator("#planState")).to_have_text("Experiment cancelled")
    old = dict(format="lakeside-plan-v1", rows=plan["rows"], exercise=False)
    page.locator("#file").set_input_files(
        dict(name="old.json", mimeType="application/json", buffer=json.dumps(old).encode())
    )
    expect(page.locator("#planFlow")).to_have_value("normal")
    expect(page.locator("#flowMode")).to_have_value("exercise")
    page.close()


def check_inflow(page, url: str) -> None:
    """Distinguish stopping the clock from withholding water, including a planned pause."""
    page.click('nav [data-page="station"]')
    page.click("#pauseBtn")
    expect(page.locator("#pauseBtn")).to_have_text("Paused")
    stopped = page.request.get(url + "api/state").json()
    page.click("#inflow")
    expect(page.locator("#inflow")).to_have_text("Inflow OFF")
    with page.expect_response("**/api/control") as preset:
        page.fill("#speed", "37.23")
    speed = preset.value.json()["run_speed"]
    assert 10 < speed < 11 and speed != int(speed)
    page.reload()
    expect(page.locator("#link")).to_have_text("Fixture online")
    assert abs(float(page.input_value("#speed")) - 37.23) < 0.001
    expect(page.locator(".speedBox")).not_to_contain_text("Target")
    expect(page.locator("#actualSpeed")).to_have_text("Paused")
    assert page.request.get(url + "api/state").json()["second"] == stopped["second"]
    page.click("#pauseBtn")
    expect(page.locator("#pauseBtn")).to_have_text("Running")
    expect(page.locator("#actualSpeed")).to_have_text(re.compile(r"^[1-9].* / real min$"))
    held = page.request.get(url + "api/state").json()
    assert held["second"] > stopped["second"] and held["added"] == stopped["added"]
    page.click("#inflow")
    expect(page.locator("#inflow")).to_have_text("Inflow ON")
    page.click("#planBtn")
    page.click("#addPause")
    page.select_option("#steps [aria-label=Start]", "after")
    page.screenshot(path="/tmp/lakeside-inflow-draft.png", full_page=True)
    page.get_by_role("button", name="Remove inflow pause 1").click()
    page.click("#addPause")
    with page.expect_download() as saved:
        page.click("#save")
    plan = saved.value.path()
    assert json.loads(plan.read_text())["rows"][0]["duration"] == 3600
    page.click("#add")
    page.locator("#file").set_input_files(plan)
    expect(page.locator(".step")).to_have_count(1)
    page.click("#begin")
    expect(page.locator(".running")).to_contain_text("Pause ends in")
    expect(page.locator("#planState")).to_have_text("Experiment running")
    expect(page.locator("#intro")).to_contain_text("Scheduled inflow pause")
    page.reload()
    expect(page.locator("#flowLabel")).to_have_text("Paused by experiment")
    before = page.request.get(url + "api/state").json()
    page.click("#inflow")
    expect(page.locator("#back")).to_have_text("Keep inflow ON")
    expect(page.locator("#inflow")).to_have_text("Inflow ON")
    page.click("#apply")
    expect(page.locator("#inflow")).to_have_text("Inflow OFF")
    page.click("#inflow")
    expect(page.locator("#inflow")).to_have_text("Inflow ON")
    expect(page.locator("#flowLabel")).to_have_text("Paused by experiment")
    after = page.request.get(url + "api/state").json()
    assert before["inflow_until"] == after["inflow_until"] and before["added"] == after["added"]
    assert page.locator(".heading").evaluate("h=>h.offsetHeight < 110")
    expect(page.locator("#faultCount")).to_have_text("None active")
    page.screenshot(path="/tmp/lakeside-inflow.png", full_page=True)
    page.click("#planBtn")
    page.get_by_role("button", name="End pause").click()
    expect(page.locator("#planState")).to_have_text("Experiment completed")
    expect(page.locator("#flowDetail")).to_have_text("Normal inflow")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def check_large_plan(browser, url: str) -> None:
    """Scroll a full plan, save and reopen it, then make a live edit at the limit."""
    page = browser.new_page(viewport={"width": 1024, "height": 768}, has_touch=True)
    page.goto(url)
    expect(page.locator("#link")).to_have_text("Fixture online")
    page.click("#planBtn")
    for _ in range(32):
        page.click("#add")
    expect(page.locator(".step")).to_have_count(32)
    expect(page.locator("#add")).to_be_hidden()
    expect(page.locator("#count")).to_contain_text("32 steps")
    assert page.locator("#steps").evaluate("s=>s.scrollTop>0 && s.scrollHeight>s.clientHeight")
    assert page.locator("#begin").evaluate("b=>b.getBoundingClientRect().bottom <= innerHeight")
    page.screenshot(path="/tmp/lakeside-32.png")
    with page.expect_download() as saved:
        page.click("#save")
    plan = saved.value.path()
    assert len(json.loads(plan.read_text())["rows"]) == 32
    page.get_by_role("button", name="Remove failure 32", exact=True).click()
    expect(page.locator("#add")).to_be_visible()
    page.locator("#file").set_input_files(plan)
    expect(page.locator(".step")).to_have_count(32)
    page.click("#begin")
    expect(page.locator(".running")).to_have_count(32)
    expect(page.locator("#inflow")).to_have_text("Inflow ON")
    expect(page.locator("#begin")).to_be_hidden()
    expect(page.locator("#planState")).to_have_text("Experiment running")
    expect(page.locator("#intro")).to_contain_text("Inflow is on")
    page.tap("#pauseBtn")
    expect(page.locator("#planState")).to_have_text("Experiment paused")
    expect(page.locator("#planState")).to_have_css("background-color", "rgb(180, 51, 47)")
    expect(page.locator("#intro")).to_contain_text("Tap Paused")
    expect(page.locator("#planDot")).to_have_css("background-color", "rgb(180, 51, 47)")
    page.tap("#inflow")
    expect(page.locator("#back")).to_be_focused()
    paused = page.request.get(url + "api/state").json()
    newer = page.request.post(
        url + "api/control",
        headers={"Origin": url.rstrip("/")},
        data=dict(op="rate", speed=10, revision=paused["revision"]),
    )
    assert newer.ok
    page.tap("#apply")
    expect(page.locator("#error")).to_contain_text("fixture changed")
    page.tap("#back")
    expect(page.locator("#inflow")).to_have_text("Inflow ON")
    page.tap("#pauseBtn")
    expect(page.locator("#planState")).to_have_text("Experiment running")
    page.locator(".running").last.get_by_text("Remove", exact=True).click()
    page.click("#addPause")
    page.click("#apply")
    expect(page.locator(".running")).to_have_count(32)
    expect(page.locator(".running").last).to_contain_text("Pause ends in")
    page.close()


def check_elapsed(browser, url: str) -> None:
    """Use fixture age across pages, including a calendar handoff with a paused clock."""
    page = browser.new_page(viewport={"width": 1024, "height": 768})
    state = page.request.get(url + "api/state").json()
    state.update(speed=0, second=0)
    page.route("**/api/state", lambda route: route.fulfill(json=state))
    page.goto(url)
    expect(page.locator("#runElapsed")).to_have_text("Elapsed 0 sec")
    expect(page.locator("#clockLabel")).to_have_text("Mon, Jan 5, 2026")
    expect(page.locator("#stamp")).to_have_text(re.compile(r"^6:00:\d\d AM PST$"))
    expect(page.get_by_text("Controller details")).to_have_count(0)
    station = page.locator(".station-pane").bounding_box()
    for second, expected in ((59, "59 sec"), (61, "1 min"), (3601, "1 hr"), (172800, "2 days")):
        state["second"] = second
        expect(page.locator("#runElapsed")).to_have_text("Elapsed " + expected)
    state.update(date="Wed, Dec 23, 2026", clock="11:59:59 PM PST")
    expect(page.locator("#clockLabel")).to_have_text(state["date"])
    expect(page.locator("#runElapsed")).to_have_text("Elapsed 2 days")
    assert page.locator(".station-pane").bounding_box() == station
    state["second"] = 14 * 86400
    page.click("#planBtn")
    expect(page.locator("#runElapsed")).to_have_text("Elapsed 2 wk")
    page.click('nav [data-page="history"]')
    expect(page.locator("#runElapsed")).to_have_text("Elapsed 2 wk")
    page.close()


def check_durations(browser, url: str) -> None:
    """Round-trip long and open-ended steps, then clear one without touching the others."""
    page = browser.new_page(viewport={"width": 1024, "height": 768}, has_touch=True)
    page.goto(url)
    expect(page.locator("#link")).to_have_text("Fixture online")
    page.click("#planBtn")
    page.click("#add")
    page.select_option("#steps [aria-label=Start]", "now")
    page.select_option('#steps [aria-label="Duration unit"]', label="Until cleared")
    expect(page.locator("#steps [aria-label=Duration]")).to_be_hidden()
    page.click("#add")
    second = page.locator(".step").nth(1)
    second.locator('[aria-label="Delay unit"]').select_option(label="days")
    second.locator('[aria-label="Duration unit"]').select_option(label="weeks")
    second.locator("[aria-label=Duration]").fill("14")
    page.click("#begin")
    expect(page.locator("#notice")).to_contain_text("thirteen weeks")
    second.locator("[aria-label=Duration]").fill("2")
    page.click("#addPause")
    pause = page.locator(".step").last
    pause.locator('[aria-label="Duration unit"]').select_option(label="days")
    pause.locator("[aria-label=Duration]").fill("3")
    expect(pause.locator('option[value="hold"]')).to_have_count(0)
    with page.expect_download() as saved:
        page.click("#save")
    plan = saved.value.path()
    rows = json.loads(plan.read_text())["rows"]
    assert [r["duration"] for r in rows] == [None, 1209600, 259200]
    assert rows[1]["value"] == 86400
    page.reload()
    expect(page.locator("#link")).to_have_text("Fixture online")
    page.click("#planBtn")
    page.locator("#file").set_input_files(plan)
    expect(second.locator('[aria-label="Duration unit"]')).to_have_value("604800")
    expect(page.locator(".step").first.locator("[aria-label=Duration]")).to_be_hidden()
    page.screenshot(path="/tmp/lakeside-long-draft.png")
    page.click("#begin")
    expect(page.locator("#steps")).to_contain_text("Active until cleared")
    page.reload()
    expect(page.locator("#active")).to_contain_text("Until cleared")
    page.click("#planBtn")
    expect(page.locator("#steps")).to_contain_text("After 1 day · 2 weeks")
    expect(page.locator("#steps")).to_contain_text("Pause ends in")
    page.screenshot(path="/tmp/lakeside-long-active.png")
    before = page.request.get(url + "api/state").json()
    page.get_by_role("button", name="Clear now").click()
    expect(page.locator("#steps .running").first).to_contain_text("Done")
    after = page.request.get(url + "api/state").json()
    assert before["faults"] == {"pump1": "no_start"} and not after["faults"]
    assert before["inflow_until"] == after["inflow_until"]
    assert before["plan"]["rows"][1:] == after["plan"]["rows"][1:]
    page.click('nav [data-page="station"]')
    page.click("#failBtn")
    page.check("#fields input[type=checkbox]")
    page.select_option('#fields [aria-label="Duration unit"]', label="weeks")
    page.fill("#fields [aria-label=Duration]", "2")
    page.click("#apply")
    expect(page.locator("#active")).to_contain_text(re.compile(r"Clears in [12]w"))
    page.close()


def check(browser, url: str, directory: Path) -> None:
    """Check first use, plan transfer, independent execution and retained evidence."""
    page = browser.new_page(viewport={"width": 1200, "height": 820}, has_touch=True)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(6000)
    page.goto(url)
    expect(page.locator("#link")).to_have_text("Fixture online")
    expect(page.locator("#level")).to_have_text("35.0 in")
    expect(page.locator("#simulator")).to_have_count(0)
    expect(page.locator("#inflow")).to_have_text("Inflow OFF")
    expect(page.locator("#pauseBtn")).to_have_text("Running")
    expect(page.locator("#monitor")).to_have_count(0)
    page.screenshot(path="/tmp/lakeside-station.png", full_page=True)
    page.click("#help")
    expect(page.locator("#fields")).to_contain_text("Try a failure")
    expect(page.locator("#fields a")).to_have_attribute("href", "http://localhost:8088/simulator")
    page.click("#apply")
    page.click("#planBtn")
    page.click("#add")
    page.click("#add")
    page.set_viewport_size({"width": 1024, "height": 768})
    page.screenshot(path="/tmp/lakeside-draft.png", full_page=True)
    for _ in range(3):
        page.click("#add")
    expect(page.locator(".step")).to_have_count(5)
    expect(page.locator("#add")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert page.locator("#begin").evaluate("b=>b.getBoundingClientRect().bottom <= innerHeight")
    page.screenshot(path="/tmp/lakeside-five.png", full_page=True)
    for i in range(5, 1, -1):
        page.get_by_role("button", name=f"Remove failure {i}").click()
    page.locator(".step input").fill("0")
    page.click("#begin")
    expect(page.locator("#notice")).to_contain_text("duration")
    expect(page.locator("#inflow")).to_have_text("Inflow OFF")
    page.click("#inflow")
    page.select_option("#planFlow", "exercise")
    page.locator(".step input").fill("10")
    with page.expect_download() as saved:
        page.click("#save")
    path = directory / "plan.json"
    saved.value.save_as(path)
    assert json.loads(path.read_text())["rows"][0]["when"] == "call"
    assert json.loads(path.read_text())["flow"] == "exercise"
    page.select_option("#planFlow", "normal")
    page.click("#add")
    page.locator("#file").set_input_files(path)
    expect(page.locator(".step")).to_have_count(1)
    page.click("#begin")
    expect(page.locator("#planState")).to_have_text("Experiment running")
    page.fill("#speed", "64")
    expect(page.locator(".running")).to_contain_text("Clears in", timeout=10000)
    page.click("#pauseBtn")
    expect(page.locator("#pauseBtn")).to_contain_text("Paused")
    page.screenshot(path="/tmp/lakeside-plan.png", full_page=True)
    page.click('nav [data-page="station"]')
    expect(page.locator("#demand")).to_have_text("ON")
    expect(page.locator("#nextPump")).to_have_text("Pump 2")
    expect(page.locator("#p1")).to_have_text("No start")
    expect(page.locator("#runLight1")).to_have_class("runLight on")
    expect(page.locator("#meter1 .cycles")).to_have_text("000001")
    page.screenshot(path="/tmp/lakeside-active.png", full_page=True)
    with page.expect_response("**/api/control") as response:
        page.fill("#speed", "100")
    assert response.value.json()["speed"] == 0
    assert response.value.json()["run_speed"] == 600
    page.click("#pauseBtn")
    expect(page.locator("#pauseBtn")).to_contain_text("Running")
    page.context.set_offline(True)
    expect(page.locator("#link")).to_have_text("Fixture offline")
    page.context.set_offline(False)
    expect(page.locator("#link")).to_have_text("Fixture online")
    page.reload()
    expect(page.locator("#link")).to_have_text("Fixture online")
    page.click('nav [data-page="experiment"]')
    expect(page.locator("#planState")).to_have_text("Experiment completed", timeout=6000)
    page.click("#pauseBtn")
    expect(page.locator("#pauseBtn")).to_contain_text("Paused")
    page.click('nav [data-page="history"]')
    page.select_option("#filter", "Failures")
    expect(page.locator("#events")).to_contain_text("Pump 1 · Fails to start")
    page.screenshot(path="/tmp/lakeside-history.png", full_page=True)
    with page.expect_download() as saved:
        page.click("#download")
    data = json.loads(saved.value.path().read_text())
    assert "monitor" not in data["state"]
    assert all(e["kind"] not in ("Monitor", "Test message") for e in data["events"])
    assert any(e["word"] == 0x14C for e in data["events"])
    assert any(e["text"] == "pump1 cleared" for e in data["events"])
    check_edits(page)
    assert not errors, errors
    page.close()


def check_edits(page) -> None:
    """Keep a manual failure in force during pending edits, cancellation and a new plan."""
    page.click('nav [data-page="station"]')
    page.click("#failBtn")
    page.select_option("#fields [aria-label=Equipment]", "cs1")
    page.select_option("#fields [aria-label=Failure]", "closed")
    page.screenshot(path="/tmp/lakeside-manual.png", full_page=True)
    page.click("#apply")
    expect(page.locator("#active")).to_contain_text("Until cleared")
    page.fill("#speed", "0")
    expect(page.locator("#pauseBtn")).to_contain_text("Paused")
    page.click("#pauseBtn")
    expect(page.locator("#pauseBtn")).to_contain_text("Running")
    page.click("#planBtn")
    page.click("#again")
    page.select_option("#steps [aria-label=Start]", "after")
    page.click("#begin")
    expect(page.locator(".running")).to_contain_text("Starts in")
    page.click("#add")
    page.select_option("#fields [aria-label=Equipment]", "power")
    page.select_option("#fields [aria-label=Start]", "at")
    page.fill("#fields input[type=time]", "18:00")
    page.click("#apply")
    expect(page.locator(".running")).to_have_count(2)
    page.locator(".running").last.get_by_text("Edit", exact=True).click()
    page.select_option("#fields [aria-label=Start]", "now")
    page.click("#apply")
    expect(page.locator(".running").last).to_contain_text("Clears in")
    page.click("#cancel")
    page.click("#apply")
    expect(page.locator("#planState")).to_have_text("Experiment cancelled")
    page.click('nav [data-page="station"]')
    expect(page.locator("#faultCount")).to_have_text("1 active")
    expect(page.locator("#active")).to_contain_text("Current switch 1")
    page.click("#active button")
    expect(page.locator("#faultCount")).to_have_text("None active")
    expect(page.locator("#inflow")).to_have_text("Inflow ON")
    page.click("#float-lead")
    expect(page.locator("#fields [aria-label=Equipment]")).to_have_value("lead")
    page.click("#back")
    page.click("#powerState")
    expect(page.locator("#powerText")).to_have_text("OFF")
    page.click("#powerState")
    expect(page.locator("#powerText")).to_have_text("ON")


def check_selectors(page) -> None:
    """Direct moves stay available on both pumps and the relay without adding failures."""
    for number in (1, 2):
        switch = page.locator(f"#switch{number}")
        for position in ("off", "man", "off", "auto"):
            expect(switch.locator("option:disabled")).to_have_count(0)
            switch.select_option(position)
            expect(switch).to_have_value(position)
            expect(page.locator(f"#p{number}")).to_have_text(
                "Running" if position == "man" else "Stopped"
            )
    for position in ("B", "A", "B", "ALTERNATE"):
        choice = page.locator(f'[data-alternator="{position}"]')
        choice.click()
        expect(choice).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#faultCount")).to_have_text("None active")


def check_station_panels(browser, url: str) -> None:
    """Test both panels with the clock paused, advancing one second for each move."""
    page = browser.new_page(viewport={"width": 1024, "height": 768})
    for path in ("", "sandfilter/"):
        page.goto(url + path)
        if not path:
            page.click("#pauseBtn")
        expect(page.locator("#pauseBtn")).to_contain_text("Paused")
        check_selectors(page)
        page.click("#failBtn")
        expect(page.locator("#fields")).to_contain_text(
            "High water pump supply" if path else "Timer supply"
        )
        check_operator_words(page)
        page.click("#back")
        if not path:
            page.select_option("#flowMode", "heavy")
            expect(page.locator("#flowMode")).to_have_value("heavy")
            page.click("#inflow")
            expect(page.locator("#inflow")).to_have_text("Inflow ON")
            page.select_option("#switch1", "man")
            expect(page.locator("#netFlow")).to_have_text("↓ 10.0 gpm")
            page.click('[data-alternator="A"]')
            expect(page.locator("#netFlow")).to_have_text("↑ 16.9 gpm")
        page.click('nav [data-page="history"]')
        page.select_option("#filter", "Controls")
        expect(page.locator("#events")).to_contain_text("Operator set Pump 2 switch to MAN")
        expect(page.locator("#events")).to_contain_text("Operator set pump selector to A")
        page.select_option("#filter", "Signals")
        expected = "IN1, IN2, IN8" if path else "IN6, IN8"
        expect(page.locator("#events")).to_contain_text("Expected lights · " + expected)
        check_operator_words(page)
    page.close()


if __name__ == "__main__":
    with console() as address, sync_playwright() as playwright, TemporaryDirectory() as temp:
        chromium = playwright.chromium.launch()
        with console() as panels:
            check_station_panels(chromium, panels)
        with console() as flow:
            check_flow(chromium, flow)
        with console() as fresh:
            check_empty_plan(chromium, fresh)
        with console() as large:
            check_large_plan(chromium, large)
        with console() as durations:
            check_elapsed(chromium, durations)
            check_durations(chromium, durations)
        check_cycle(chromium, address)
        for width in (1024, 1366):
            check_timeline(chromium, address, width)
            check_positions(chromium, address, width)
        check(chromium, address, Path(temp))
        chromium.close()
        print("Lakeside and Sand Filter browser checks passed.")
