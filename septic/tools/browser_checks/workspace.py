"""Workspace layout, defaults, guides and application shutdown."""

from tools.browser_checks.common import get, wait_for, control, set_control, click_button
from pathlib import Path


# Select automatic activity before exercising physical valve faults.
def select_activity(page):
    page.locator("#activity-choice").click()
    assert page.locator("#activity-menu [data-season]").count() == 4
    page.locator("[data-season=all]").click()


# Valve fault is a simulator physical control; infrequent filter behavior follows tank settings.
def valve_and_scaling(bases, page, left, right):
    page.locator("#filter-valve").click()
    wait_for(lambda: control(bases[0])["faults"]["lake"].get("valve_stuck") is True)
    wait_for(lambda: page.locator("#valve-cross").is_visible())
    page.locator("#filter-valve").click()
    wait_for(lambda: control(bases[0])["faults"]["lake"].get("valve_stuck") is False)
    page.locator("#system-configuration").click()
    sand_settings = page.locator('[data-group="Sand Filter"]')
    assert sand_settings.locator('[data-setting="filter_transit_minutes"]').count() == 1
    page.locator("#system-cancel").click()
    # Physical flow, not merely valve selection, controls cell activity and filled connector stubs.
    state = control(bases[0])
    page.evaluate("state=>drawWater(state)", state)
    assert page.locator("#cell-graphics rect.tank-outline").evaluate_all(
        "els=>els.filter(e=>e.style.strokeWidth==='3').length"
    ) == int(bool(state["physical"]["receiving_cell"]))
    assert page.locator("#pipe-stub").evaluate("e=>e.style.opacity") == (
        "1" if state["physical"]["pipe_fill"] > 0 else "0"
    )
    # Uniform scaling keeps both complete station control groups visible on smaller laptops.
    for width, height in ((1366, 768), (900, 650)):
        page.set_viewport_size({"width": width, "height": height})
        page.wait_for_timeout(700)
        for name, station in (("local", left), ("peer", right)):
            outer = page.locator("#" + name + "-frame").bounding_box()
            controls = station.locator(".monitor-controls").bounding_box()
            assert controls["y"] + controls["height"] <= outer["y"] + outer["height"] + 2, (
                width,
                height,
                outer,
                controls,
            )
    page.set_viewport_size({"width": 1200, "height": 900})
    # Activity is an overlay; clicking any other station dismisses menus across origins.
    geometry = page.locator("#water-view").bounding_box()
    panel = page.locator("#local-pane").bounding_box()
    page.locator("#activity-choice").click()
    dropdown = page.locator("#activity-menu").bounding_box()
    button = page.locator("#activity-choice").bounding_box()
    assert dropdown["y"] >= button["y"] + button["height"] - 1, (dropdown, button)
    assert page.locator("#water-view").bounding_box() == geometry
    assert page.locator("#local-pane").bounding_box() == panel
    # Click the exposed title edge because the overlay covers the float heading.
    heading = right.locator("#panel-logic h2")
    edge = {"x": heading.bounding_box()["width"] - 2, "y": 5}
    heading.click(position=edge)
    wait_for(lambda: page.locator("#activity-menu").is_hidden())
    # A cross-frame dismissal must consume the click without cutting station power.
    power = get(bases[1], "/api/simulation")["lifecycle"]["station_power"]
    left.locator("#faults-menu").click()
    left.locator(".fault-menu").wait_for()
    right.locator("#station-power").click()
    wait_for(lambda: left.locator(".fault-menu").count() == 0)
    assert get(bases[1], "/api/simulation")["lifecycle"]["station_power"] == power
    assert "Phones" in left.locator("#cell-counts").inner_text()


# Cancel is harmless and all maintenance options start unchecked.
def reset(bases, configs, page):
    page.locator("#simulator-defaults").click()
    assert not page.locator("#state-reset").is_checked()
    assert not page.locator("#state-water").is_checked()
    assert not page.locator("#state-unsubscribe").is_checked()
    page.locator("#state-cancel").click()
    # Full Defaults resets owned run/settings state but retains subscription files.
    phone_files = [
        Path(c["subscriptions_file"]).read_bytes()
        if Path(c["subscriptions_file"]).exists()
        else None
        for c in configs
    ]
    page.locator("#simulator-defaults").click()
    assert page.locator("#state-dialog").is_visible()
    assert page.locator("#state-apply").is_disabled()
    page.locator("#state-reset").check()
    assert page.locator("#state-water").is_checked() and page.locator("#state-water").is_disabled()
    with page.expect_navigation(url=bases[0] + "/simulator", wait_until="domcontentloaded"):
        page.locator("#state-apply").click()
    wait_for(
        lambda: (
            lambda state: (
                state["run_elapsed_seconds"] == 0
                and state["occupancy_mode"] == "fixed"
                and state["occupied_homes"] == 4
                and state["rate"] == 0
                and not state["faults"]
            )
        )(control(bases[0]))
    )
    state = control(bases[0])
    assert (
        state["occupancy_mode"] == "fixed" and state["occupied_homes"] == 4 and state["rate"] == 0
    )
    assert not state["faults"]
    assert phone_files == [
        Path(c["subscriptions_file"]).read_bytes()
        if Path(c["subscriptions_file"]).exists()
        else None
        for c in configs
    ]
    for base in bases:
        sim = get(base, "/api/simulation")
        assert sim["installed"] and sim["cellular_available"]
    set_control(bases[0], {"paused": True})
    page.wait_for_function("clockState?.physical")
    for prefix in ("lake", "sand"):
        geometry = page.evaluate(
            """prefix=>{const p=clockState.physical,heights=p.float_heights[prefix],depth=p[prefix+'_depth_inches'];const marker=document.getElementById(prefix+'-level');const r=marker.getBoundingClientRect();const x=prefix==='lake'?97:949;const outline=document.getElementById(prefix+'-tank');const y=outline.y.baseVal.value+outline.height.baseVal.value-1-(outline.height.baseVal.value-2.2)*(heights.high+.35)/depth;const target=new DOMPoint(x,y).matrixTransform(waterSvg.getScreenCTM());return {start:[r.x+r.width/2,r.y+r.height/2],end:[target.x,target.y],fraction:(heights.high+.35)/depth}}""",
            prefix,
        )
        before_preview = control(bases[0])["physical"][prefix + "_gallons"]
        before_height = page.locator("#" + prefix + "-water").get_attribute("height")
        page.mouse.move(*geometry["start"])
        page.mouse.down()
        page.mouse.move(*geometry["end"])
        page.wait_for_timeout(150)
        assert control(bases[0])["physical"][prefix + "_gallons"] == before_preview
        assert float(page.locator("#" + prefix + "-water").get_attribute("height")) > float(
            before_height
        )
        assert (
            page.evaluate(
                "prefix=>Number(document.getElementById(prefix+'-level').getAttribute('transform').match(/translate\\((\\d+)/)[1])-(prefix==='lake'?94:946)",
                prefix,
            )
            == 3
        )
        observed = page.evaluate("levelDrag.level")
        assert abs(observed - geometry["fraction"]) < 0.0001, (prefix, observed, geometry)
        # Canceling a high preview leaves both physical water and float state untouched.
        page.evaluate(
            "prefix=>document.getElementById(prefix+'-level').dispatchEvent(new PointerEvent('pointercancel'))",
            prefix,
        )
        page.mouse.up()
        assert control(bases[0])["physical"][prefix + "_gallons"] == before_preview
        page.wait_for_timeout(200)
        assert page.locator("#" + prefix + "-water").get_attribute("height") == before_height
        box = page.locator("#" + prefix + "-level").bounding_box()
        page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        page.mouse.down()
        page.mouse.move(*geometry["end"])
        page.mouse.up()
        page.wait_for_function("!levelSending")
        assert control(bases[0])["physical"][prefix + "_gallons"] > before_preview


# Shared guide/orientation controls and shutdown close only app-created windows.
def guide_windows(page, launcher):
    assert page.get_by_role("button", name="Getting Started", exact=True).count() == 0
    click_button(page, "Guides")
    assert page.locator("#simulator-guides a").count() == 7
    page.locator("#close-guides").click()
    launcher.close()


# Check that Exit stops the simulator and ends browser polling.
def shutdown(page, errors):
    stop_requests = []
    page.on(
        "request",
        lambda request: stop_requests.append(request.url) if "/api/" in request.url else None,
    )
    page.once("dialog", lambda dialog: dialog.accept())
    click_button(page, "Exit")
    page.wait_for_function("SimulatorUI.isStopped")
    assert "Simulator stopped" in page.locator("body").inner_text()
    page.wait_for_timeout(200)
    stopped_count = len(stop_requests)
    page.wait_for_timeout(1800)
    assert len(stop_requests) == stopped_count, stop_requests[stopped_count:]
    assert not errors, errors
