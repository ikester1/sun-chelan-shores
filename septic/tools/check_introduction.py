#!/usr/bin/env python3
"""Exercise the optional first-launch story in an isolated real paired backend."""

import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.configuration import load


# Bound requests to private test ports and files, never the development session.
def api(base, path, data=None):
    request = urllib.request.Request(
        base + path,
        data=None if data is None else json.dumps(data).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.load(response)


# Poll one observable condition with a generous bound rather than assuming machine speed.
def wait(check, seconds=20):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        try:
            value = check()
            if value:
                return value
        except OSError:
            pass
        time.sleep(0.1)
    raise AssertionError("Introduction condition did not become true")


# Check messages, layout, identity, exit, replay and restart using the shipped templates.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--regenerate-history",
        action="store_true",
        help="Run a full private 60-day scenario and recapture its validated example history",
    )
    parser.add_argument(
        "--compact-window",
        action="store_true",
        help="Check the first-launch tour in the compact simulator window",
    )
    parser.add_argument(
        "--lan-http",
        action="store_true",
        help="Check the tour on a non-loopback HTTP origin through a private test gateway",
    )
    args = parser.parse_args()
    check_name = (
        "introduction"
        + ("-compact" if args.compact_window else "")
        + ("-lan" if args.lan_http else "")
    )
    out = ROOT / "build/verification" / check_name
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir="/dev/shm") as folder:
        folder = Path(folder)
        ports = []
        paths = []
        for _ in range(2):
            with socket.socket() as stream:
                stream.bind(("127.0.0.1", 0))
                ports.append(stream.getsockname()[1])
        preference = folder / "orientation.json"
        preference.write_text('{"introduction_pending":true}')
        for i, name in enumerate(("config.json", "mountainside-config.json")):
            sub = folder / str(i)
            sub.mkdir()
            c = load(ROOT / "targets/simulator" / name)
            c.update(
                volatile_directory=str(sub / "ram"),
                counter_snapshot_directory=str(sub / "meters"),
                subscriptions_file=str(sub / "phones"),
                recipients=[],
                simulator_partner_port=ports[1 - i],
                simulator_preferences_file=str(preference),
            )
            c["web"]["port"] = ports[i]
            c["reader"]["input_file"] = str(sub / "inputs.json")
            path = sub / "config.json"
            path.write_text(json.dumps(c))
            paths.append(path)
        env = {
            "SEPTIC_SCHEDULE_SEED": "42",
            **os.environ,
            "SEPTIC_SIMULATION_CONTROL": str(folder / "clock.json"),
            "SEPTIC_VIRTUAL_SYSTEM": str(folder / "system.json"),
            "SEPTIC_SIMULATION_PUMP_SEED": "42",
        }
        if args.regenerate_history:
            env["SEPTIC_INTRODUCTION_REBUILD"] = "1"
        command = [sys.executable, "start_simulator", "--paired-configs", *map(str, paths)]
        base = "http://127.0.0.1:" + str(ports[0])
        results = {}
        with (out / "backend.log").open("w") as log:
            proc = subprocess.Popen(command, cwd=ROOT, env=env, stdout=log, stderr=log)
            try:
                wait(lambda: api(base, "/api/introduction")["pending"])
                with sync_playwright() as p:
                    browser = p.chromium.launch()
                    page = browser.new_page(
                        **(
                            {
                                "viewport": {"width": 1280, "height": 620},
                                "screen": {"width": 1280, "height": 900},
                            }
                            if args.compact_window
                            else {"viewport": {"width": 1280, "height": 850}}
                        )
                    )
                    errors = []
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    browser_base = base
                    if args.lan_http:
                        browser_base = base.replace("127.0.0.1", "simulator.test")

                        # Pass a private browser origin to the real loopback backend as the Wi-Fi gateway does.
                        def forward(route):
                            headers = route.request.all_headers()
                            headers.pop("host", None)
                            if "origin" in headers:
                                headers["origin"] = headers["origin"].replace(
                                    "simulator.test", "127.0.0.1"
                                )
                            response = route.fetch(
                                url=route.request.url.replace("simulator.test", "127.0.0.1"),
                                headers=headers,
                            )
                            route.fulfill(response=response)

                        page.context.route("http://simulator.test:*/**", forward)
                    page.goto(
                        browser_base
                        + "/simulator"
                        + ("?simulator-window=1" if args.compact_window else "")
                    )
                    page.wait_for_function("clockState?.introduction?.active")
                    if args.lan_http:
                        assert page.evaluate(
                            '!isSecureContext && typeof crypto.randomUUID === "undefined"'
                        )
                    page.wait_for_function("clockState?.introduction?.phase==='welcome'")
                    assert "proposed monitors" in page.locator("#intro-text").inner_text()
                    assert not page.locator("#water-view").is_visible()
                    page.locator("#intro-system-image").wait_for(state="visible")
                    assert page.locator("#intro-system-image").evaluate(
                        "e=>e.complete&&e.naturalWidth>0"
                    )
                    page.screenshot(path=str(out / "welcome.png"))
                    prepared = wait(
                        lambda: (
                            value if (value := api(base, "/api/introduction"))["ready"] else None
                        ),
                        3600 if args.regenerate_history else 60,
                    )
                    assert prepared["history_days"] >= 59.99
                    if args.regenerate_history:
                        from capture_introduction_history import capture

                        capture(base)
                    page.get_by_role(
                        "button", name="Explore the equipment →", exact=True
                    ).wait_for()
                    page.wait_for_function("!document.getElementById('intro-action').disabled")
                    page.wait_for_timeout(3500)
                    assert api(base, "/api/introduction")["phase"] == "welcome"
                    page.get_by_role("button", name="Explore the equipment →", exact=True).click()
                    for index in range(4):
                        page.wait_for_function(
                            'n=>document.getElementById("intro-step").textContent==="Step "+n+" of 8"',
                            arg=index + 5,
                        )
                        page.locator("#intro-spotlight").wait_for(state="visible")
                        assert page.locator("#intro-spotlight").bounding_box()["height"] > 10
                        if index == 3:
                            handset = page.frame_locator("#intro-handset")
                            handset.locator(".phone").wait_for()
                            page.wait_for_timeout(500)
                            assert not errors, errors
                            bounds = handset.locator(".phone").evaluate(
                                "e=>{const r=e.getBoundingClientRect();return {top:r.top,bottom:innerHeight-r.bottom,left:r.left,right:innerWidth-r.right}}"
                            )
                            assert all(abs(value) < 5 for value in bounds.values()), bounds
                            assert not handset.locator("#phone-controls").is_visible()
                        page.screenshot(path=str(out / f"look-around-{index}.png"))
                        if index < 3:
                            page.get_by_role("button", name="Next →", exact=True).click()
                    phone = page.frame_locator("#intro-handset")
                    phone.locator("#messages").get_by_text(
                        "Everything looks good at both stations.", exact=False
                    ).first.wait_for()
                    physical = api(base, "/api/simulation-control")["physical"]
                    results["history_days"] = prepared["history_days"]
                    results["physical"] = physical
                    meter = api(base, "/api/status")["pumps"]
                    assert sum(row["starts"] for row in meter.values()) > 50
                    results["pump_totals"] = meter
                    opening = api(base, "/api/phone")["messages"]
                    before = api(base, "/api/simulation-control")["now"]
                    page.wait_for_timeout(5500)
                    assert api(base, "/api/introduction")["phase"] == "welcome"
                    assert api(base, "/api/simulation-control")["now"] == before
                    back = page.get_by_role("button", name="Back", exact=True)
                    for step in range(3, 0, -1):
                        back.click()
                        assert page.locator("#intro-step").inner_text() == f"Step {step + 4} of 8"
                    back.click()
                    assert page.locator("#intro-step").inner_text() == "Welcome"
                    assert page.locator("#intro-system-image").is_visible() and back.is_hidden()
                    page.get_by_role("button", name="Explore the equipment →", exact=True).click()
                    for step in range(1, 5):
                        assert page.locator("#intro-step").inner_text() == f"Step {step + 4} of 8"
                        page.get_by_role("button", name="Next →", exact=True).click()
                    page.wait_for_function("clockState?.introduction?.phase==='overview'")
                    assert api(base, "/api/phone")["messages"] == opening
                    assert page.locator("#intro-bullets li").count() == 3
                    assert page.locator("#intro-title").inner_text() == "Try the model"
                    assert page.locator("#intro-step").inner_text() == ""
                    assert page.locator("#intro-bullets button").count() == 0
                    assert page.locator("#intro-exit").is_visible()
                    assert page.locator("#workspace").is_visible()
                    assert page.locator("#speed").is_visible()
                    assert page.locator("#activity-choice").is_visible()
                    assert (
                        page.locator("#workspace").evaluate("e=>getComputedStyle(e).display")
                        == "grid"
                    )
                    assert api(base, "/api/simulation-control")["rate"] > 0
                    page.wait_for_function(
                        "Number(document.getElementById('speed').value)===Math.round(Number(document.getElementById('speed').max)*2/3)"
                    )
                    for width, height in ((1280, 850), (900, 700), (393, 852)):
                        page.set_viewport_size({"width": width, "height": height})
                        page.wait_for_timeout(150)
                        card = page.locator("#intro-card").bounding_box()
                        assert abs(card["x"] + card["width"] / 2 - width / 2) < 2
                        assert abs(card["y"] + card["height"] / 2 - height / 2) < 2
                        assert card["width"] <= width and card["height"] <= height
                        assert page.locator("#intro-action").is_visible()
                        assert page.locator("#intro-exit").is_visible()
                        assert (
                            page.locator("#intro-exit").bounding_box()["y"]
                            + page.locator("#intro-exit").bounding_box()["height"]
                            <= page.locator("#intro-title").bounding_box()["y"]
                        )
                        assert page.evaluate(
                            "getComputedStyle(document.body,'::after').position==='fixed'"
                        )
                        page.screenshot(path=str(out / f"overview-{width}.png"))
                    page.set_viewport_size({"width": 1280, "height": 850})
                    page.screenshot(path=str(out / "overview.png"))
                    with page.expect_popup() as opened:
                        page.get_by_role("button", name="Start exploring →", exact=True).click()
                    ordinary = opened.value
                    ordinary.locator("#own-number").wait_for()
                    ordinary.wait_for_function(
                        "document.getElementById('own-number').title.includes('Bill')"
                    )
                    ordinary.wait_for_timeout(1000)
                    assert ordinary.locator("#messages .entry").count() == 0
                    assert "introduction_handoff" not in ordinary.url
                    assert (
                        "Text HELP for assistance." in ordinary.locator(".phone-foot").inner_text()
                    )
                    ordinary.screenshot(path=str(out / "empty-handoff.png"))
                    ordinary.locator("#command").fill("STATUS DETAILS")
                    ordinary.locator("#send").click()
                    detail = (
                        ordinary.locator("#messages .entry:not(.sent) .bubble")
                        .filter(has_text="Regular Pumping")
                        .last
                    )
                    detail.wait_for()
                    text = detail.inner_text()
                    assert text.count("Regular Pumping") == 2
                    assert "Link Between Monitors" not in text and "last verified" not in text
                    assert "Cellular link to Sand Filter working." in text
                    assert "Septic System Status" not in text
                    assert "Tank and Controller" not in text and "Software:" in text
                    ordinary.screenshot(path=str(out / "sysinfo-handoff.png"))
                    ordinary.close()
                    page.wait_for_function("clockState?.introduction?.phase==='idle'")
                    if args.lan_http:
                        with page.expect_popup() as created:
                            page.get_by_role("button", name="New Cellphone", exact=True).click()
                        handset = created.value
                        handset.wait_for_function(
                            "document.getElementById('connection')?.textContent === 'Receiving test messages'"
                        )
                        assert handset.evaluate(
                            '!isSecureContext && new URL(location.href).searchParams.get("lease")?.length===32'
                        )
                        assert not errors, errors
                        print("PASS: local HTTP tour messages, handoff, and new cellphone")
                        browser.close()
                        return
                    assert api(base, "/api/simulation-control")["rate"] > 0
                    assert page.locator("div[role=separator]").count() == 0
                    assert page.locator("#state-layout").count() == 0
                    marker = page.locator("#leak-marker")
                    marker.wait_for(state="visible")
                    before_leak = api(base, "/api/simulation-control")["physical"]["leak_position"]
                    box = marker.bounding_box()
                    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
                    page.mouse.down()
                    page.mouse.move(
                        box["x"] + box["width"] / 2 + 70, box["y"] + box["height"] / 2, steps=5
                    )
                    page.mouse.up()
                    wait(
                        lambda: (
                            api(base, "/api/simulation-control")["physical"]["leak_position"]
                            > before_leak
                        )
                    )
                    for width, height in [(1280, 850), (900, 700), (640, 800)]:
                        page.set_viewport_size({"width": width, "height": height})
                        page.wait_for_timeout(600)
                        cards = [
                            page.locator("#" + name + "-pane").bounding_box()
                            for name in ["local", "peer"]
                        ]
                        assert abs(cards[0]["width"] - cards[1]["width"]) < 2
                        assert abs(cards[0]["height"] - cards[1]["height"]) < 2
                        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                        marker.hover()
                        page.screenshot(path=str(out / f"cards-{width}.png"))
                    page.set_viewport_size({"width": 1280, "height": 850})
                    station = page.frame_locator("#local-frame")
                    for frame, prefix in [
                        (page.frame_locator("#local-frame"), "lake"),
                        (page.frame_locator("#peer-frame"), "sand"),
                    ]:
                        for i in [1, 2]:
                            pump = frame.locator("#pump" + str(i) + "_running")
                            key = "pump" + str(i)
                            pump.click()
                            wait(
                                lambda prefix=prefix, key=key: (
                                    api(base, "/api/simulation-control")["faults"]
                                    .get(prefix, {})
                                    .get(key)
                                    == "no_start"
                                )
                            )
                            pump.locator(".outlet-control").click()
                            frame.get_by_role(
                                "menuitem", name="100% — Fully blocked", exact=True
                            ).click()
                            wait(
                                lambda prefix=prefix, key=key: (
                                    api(base, "/api/simulation-control")["faults"]
                                    .get(prefix, {})
                                    .get(key + "_blockage")
                                    == 100
                                )
                            )
                            pump.click()
                            wait(
                                lambda prefix=prefix, key=key: (
                                    api(base, "/api/simulation-control")["faults"]
                                    .get(prefix, {})
                                    .get(key)
                                    == "healthy"
                                )
                            )
                            assert pump.evaluate('e=>e.classList.contains("no-flow")')
                            pump.locator(".outlet-control").click()
                            frame.get_by_role("menuitem", name="0% — Unblocked", exact=True).click()
                            wait(
                                lambda prefix=prefix, key=key: (
                                    api(base, "/api/simulation-control")["faults"]
                                    .get(prefix, {})
                                    .get(key + "_blockage")
                                    == 0
                                )
                            )
                            assert pump.evaluate("e=>getComputedStyle(e).borderTopWidth") == "0px"
                    station.locator("#reset-floats").wait_for(state="hidden")
                    station.locator("#high_water").click()
                    station.locator("#reset-floats").wait_for(state="visible")
                    assert (
                        station.locator("#reset-floats").evaluate("e=>getComputedStyle(e).cursor")
                        != "not-allowed"
                    )
                    station.locator("#reset-floats").click()
                    station.locator("#reset-floats").wait_for(state="hidden")
                    assert not api(base, "/api/simulation-control")["faults"]["lake"]["floats"]
                    link = page.frame_locator("#exchange-frame")
                    heading = link.locator("header h1")
                    assert "Text Messages Between" in heading.inner_text()
                    assert "Lift Station" in heading.inner_text()
                    assert "Sand Filter" in heading.inner_text()
                    assert (
                        link.locator("#clear").get_attribute("title")
                        == "Erase the displayed message list"
                    )
                    state = api(base, "/api/simulation-control")
                    assert state["occupancy_mode"] == "fixed" and state["occupied_homes"] == 4
                    assert page.locator("header button").evaluate_all(
                        "nodes=>nodes.map(n=>n.textContent)"
                    ) == ["New Cellphone", "Guides", "Reset", "Exit"]
                    page.locator("#activity-choice").click()
                    page.get_by_role("menuitem", name="Follow Calendar", exact=False).hover()
                    assert "displayed date" in page.locator("#activity-menu").inner_text()
                    assert page.locator("#activity-menu").evaluate(
                        "e=>e.getBoundingClientRect().right<=innerWidth"
                    )
                    page.get_by_role("menuitem", name="Follow Calendar", exact=False).click()
                    wait(
                        lambda: api(base, "/api/simulation-control")["occupancy_mode"] == "seasonal"
                    )
                    page.locator("#activity-choice").click()
                    page.get_by_role("menuitem", name="Choose Homes", exact=False).click()
                    wait(lambda: api(base, "/api/simulation-control")["occupancy_mode"] == "fixed")
                    page.reload()
                    page.wait_for_function("clockState?.introduction?.phase==='idle'")
                    assert not page.locator("#intro-card").is_visible()
                    page.get_by_role("button", name="Guides", exact=True).click()
                    assert page.locator("#simulator-guides .guide-card[href]").count() == 7
                    assert page.locator("#replay-introduction").count() == 0
                    page.locator("#close-guides").click()
                    api(base, "/api/introduction", {"action": "start"})
                    page.goto(browser_base + "/simulator?tour=1")
                    page.wait_for_function(
                        "document.querySelector('#intro-step')?.innerText==='Step 5 of 8'"
                    )
                    page.locator("#intro-exit").click()
                    page.wait_for_function("clockState?.introduction?.phase==='idle'")
                    marker = page.locator("#leak-marker")
                    marker.wait_for(state="visible")
                    marker.hover()
                    assert marker.evaluate(
                        "e=>{const r=e.getBoundingClientRect();return document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)===e}"
                    )
                    assert not errors, errors
                    results.update(
                        consistent_four_steps=True,
                        brief_opening_only=True,
                        centered_final_card=True,
                        running_two_thirds_handoff=True,
                        grouped_sysinfo=True,
                        system_illustration=True,
                        subscribed_help_handoff=True,
                        held_float_reset=True,
                        configured_link_title=True,
                        explicit_start=True,
                        opening_held_seconds=5.5,
                        hidden_unrelated_controls=True,
                        browser_errors=errors,
                        viewports=[1280, 900, 640, 393],
                        baseline=True,
                        replay=True,
                        skip=True,
                        returning_page=True,
                    )
                    browser.close()
                proc.terminate()
                proc.wait(10)
                proc = subprocess.Popen(command, cwd=ROOT, env=env, stdout=log, stderr=log)
                wait(lambda: api(base, "/api/introduction")["phase"] == "idle")
                assert not api(base, "/api/introduction")["pending"]
                results["returning_process"] = True
                assert api(base, "/api/simulation-control")["rate"] == 0
            finally:
                if sys.exc_info()[0] is not None:
                    try:
                        diagnostic = {
                            path: api(base, path)
                            for path in (
                                "/api/introduction",
                                "/api/simulation-control",
                                "/api/admin",
                                "/api/phone",
                            )
                        }
                        (out / "failure-state.json").write_text(
                            json.dumps(diagnostic, indent=2) + "\n"
                        )
                    except Exception:
                        pass
                proc.terminate()
                proc.wait(10)
        (out / "results.json").write_text(json.dumps(results, indent=2) + "\n")
        print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
