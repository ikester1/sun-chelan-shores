"""Station controls, breaker layout and component faults."""

from tools.browser_checks.common import get, wait_for, control, set_control
import time


# Match each visible float label to its accessible switch in the rendered station.
def check_float_controls(station):
    station.get_by_role("heading", name="Floats", exact=True).wait_for()
    labels = ["High Water", "Lag", "Lead", "Stop", "Redundant Off"]
    floats = station.locator("#floats")
    assert floats.locator("strong").all_text_contents() == labels
    for label in labels:
        assert floats.get_by_role("switch", name=label, exact=True).is_visible(), label


# Compare each position and dimension with the original layout, allowing subpixel rounding.
def stable_bounds(tracked, before):
    after = [item.bounding_box() for item in tracked]
    return all(abs(a[k] - b[k]) < 1 for a, b in zip(before, after) for k in a)


# Verify both station layouts and a physical high-water trip in the same dashboard.
def check_station_breaker_layout(browser, bases):
    page = browser.new_page()
    try:
        page.goto(bases[0] + "/simulator")
        stations = [page.frame_locator("#" + side + "-frame") for side in ("local", "peer")]
        lake, sand = stations
        well = lake.get_by_role("switch", name="Well Pump")
        well.wait_for()
        for station in stations:
            check_float_controls(station)
        assert sand.locator("#fresh-water-interlock").is_hidden()

        # Let both frames consume the parent's width after a resize.
        def set_width(width):
            page.set_viewport_size({"width": width, "height": 900})
            for station in stations:
                wait_for(
                    lambda station=station: station.locator("#simulator-content").evaluate(
                        "e=>Math.abs(innerWidth-e.getBoundingClientRect().width)<20"
                    )
                )

        for width in (1920, 1100, 700):
            set_width(width)
            cb4 = lake.get_by_role("switch", name="CB4")
            title = lake.get_by_text("Fresh Water", exact=True)
            label = well.locator(".breaker-label")
            left, heading, name, right = [
                labelled.bounding_box()
                for labelled in (
                    cb4.locator(".breaker-body"),
                    title,
                    label,
                    well.locator(".breaker-body"),
                )
            ]
            assert left["x"] < heading["x"] < name["x"] < right["x"]
            assert label.inner_text().splitlines() == ["Well", "Pump"]
            assert (
                title.evaluate('e=>parseFloat(getComputedStyle(e,"::after").borderRightWidth)') > 0
            )
            assert abs(left["y"] - right["y"]) < 1
        for width in (1920, 1100):
            set_width(width)
            tracked = [
                station.locator(selector)
                for station in stations
                for selector in ("#simulator-content", "#pump-switches", ".toolbar")
            ]
            before = [item.bounding_box() for item in tracked]
            set_control(
                bases[0],
                {"physical_float": {"prefix": "lake", "name": "high", "value": True}},
            )
            wait_for(
                lambda: (
                    well.get_attribute("aria-checked") == "false"
                    and bool(lake.locator("#alarm-totals").text_content())
                )
            )
            assert stable_bounds(tracked, before), width
            # A rejected manual reset is already visible on the breaker, not a layout-changing message.
            well.click()
            wait_for(lambda: well.is_enabled() and well.get_attribute("aria-checked") == "false")
            assert page.locator("#local-station-notice").inner_text() == ""
            assert stable_bounds(tracked, before), width
            # Real control errors use the same station's single-line title bar and never resize either pane.
            lake.locator("#simulator-content").evaluate(
                "()=>stationNotice('Test control error: '+ 'long diagnostic text '.repeat(20))"
            )
            notice = page.locator("#local-station-notice")
            notice.wait_for()
            assert (
                notice.inner_text().startswith("Test control error:")
                and notice.get_attribute("title") == notice.text_content()
            )
            assert page.locator("#peer-station-notice").inner_text() == ""
            assert stable_bounds(tracked, before), width
            lake.locator("#simulator-content").evaluate("()=>stationNotice()")
            notice.wait_for(state="hidden")
            set_control(
                bases[0],
                {"physical_float": {"prefix": "lake", "name": "high", "value": False}},
            )
            well.click()
            wait_for(lambda: well.get_attribute("aria-checked") == "true")
    finally:
        page.close()


# Direct component menus persist physical faults independently of power, clock and panel mode.
def component_faults(bases, left, right):
    set_control(
        bases[0],
        {"paused": True, "occupancy_mode": "fixed", "occupied_homes": 0, "faults": {}},
    )
    set_control(bases[0], {"reset_water": "empty"})
    for station, prefix in ((left, "lake"), (right, "sand")):
        wait_for(lambda station=station: station.locator("#sequence-phase").inner_text() == "")
        assert station.locator("#panel-logic #station-power").count() == 1
        assert station.locator("#panel-logic #alarm-lamp").count() == 1
        assert station.locator("#panel-logic [data-mode]").count() == 2
        manual = "MAN" if prefix == "lake" else "HAND"
        assert station.locator("[data-mode=pump1] option").all_text_contents() == [
            "AUTO",
            "OFF",
            manual,
        ]
        relay = "ALTERNATING RELAY selector" if prefix == "lake" else "Alternator selector"
        assert station.locator("#alternator").get_attribute("aria-label") == relay
        assert station.locator(".relay-title").inner_text() == relay.removesuffix(" selector")
        assert station.locator("#pumps [data-mode]").count() == 0
        check_float_controls(station)
        geometry = station.locator("#pump-switches").bounding_box()
        station.locator("#pump1_running").click()
        wait_for(
            lambda station=station: station.locator("#pump1_running").evaluate(
                'e=>e.classList.contains("faulted")'
            )
        )
        assert control(bases[0])["faults"][prefix]["pump1"] == "no_start"
        station.get_by_label("Pump 1 panel switch", exact=True).select_option("hand")
        wait_for(
            lambda prefix=prefix: control(bases[0])["faults"][prefix].get("pump1_mode") == "hand"
        )
        # A partial obstruction and a motor failure can coexist.
        station.locator("#pump1_running .outlet-control").click()
        station.get_by_role("menuitem", name="50%", exact=True).click()
        wait_for(
            lambda prefix=prefix: control(bases[0])["faults"][prefix].get("pump1_blockage") == 50
        )
        assert control(bases[0])["faults"][prefix]["pump1"] == "no_start"
        wait_for(
            lambda station=station: (
                station.locator("#pump1_running .outlet-percent").text_content() == "50%"
            )
        )
        station.locator("#pump1_running").click()
        station.locator("#pump1_running .outlet-control").click()
        station.get_by_role("menuitem", name="100% — Fully blocked", exact=True).click()
        wait_for(
            lambda prefix=prefix: control(bases[0])["faults"][prefix].get("pump1_blockage") == 100
        )
        assert control(bases[0])["faults"][prefix]["pump1_mode"] == "hand"
        wait_for(
            lambda station=station: station.locator("#pump1_running").evaluate(
                'e=>e.classList.contains("no-flow")'
            )
        )
        assert not station.locator("#pump1_running").evaluate('e=>e.classList.contains("faulted")')
        assert (
            station.locator("#pump1_running .pump-outlet").evaluate("e=>getComputedStyle(e).stroke")
            == "rgb(199, 37, 37)"
        )
        station.locator("#pump1_running .outlet-control").click()
        station.get_by_role("menuitem", name="0% — Unblocked", exact=True).click()
        wait_for(
            lambda prefix=prefix: control(bases[0])["faults"][prefix].get("pump1_blockage") == 0
        )
        station.get_by_label("Pump 1 panel switch", exact=True).select_option("auto")
        wait_for(
            lambda prefix=prefix: control(bases[0])["faults"][prefix].get("pump1_mode") == "auto"
        )
        high = station.locator("#high_water")
        wait_for(
            lambda high=high: (
                high.get_attribute("aria-checked") == "false"
                and "faulted" not in high.get_attribute("class")
            )
        )
        high.click(button="right")
        wait_for(
            lambda high=high: (
                high.get_attribute("aria-checked") == "true"
                and "faulted" in high.get_attribute("class")
            )
        )
        high.click(button="right")
        wait_for(
            lambda high=high: (
                high.get_attribute("aria-checked") == "false"
                and "faulted" not in high.get_attribute("class")
            )
        )
        high.click(button="right")
        wait_for(lambda high=high: "faulted" in high.get_attribute("class"))
        station.locator("#lag_float").click()
        wait_for(
            lambda station=station: (
                "faulted" in station.locator("#lag_float").get_attribute("class")
            )
        )
        station.get_by_role("button", name="Reset floats").click()
        wait_for(lambda station=station: station.locator("#floats .faulted").count() == 0)
        assert high.get_attribute("aria-checked") == "false"
        high.click()
        wait_for(lambda high=high: "faulted" in high.get_attribute("class"))
        assert high.get_attribute("aria-checked") == "false"
        high.click(button="right")
        wait_for(lambda high=high: "faulted" not in high.get_attribute("class"))
        after = station.locator("#pump-switches").bounding_box()
        assert all(abs(after[k] - geometry[k]) < 2 for k in ("x", "y", "width", "height")), (
            geometry,
            after,
        )
        assert station.locator(".request-pump.run-lamp").count() == 2
        assert station.locator("#demand-lamps").is_visible()
        timing = station.locator(".sequence-timing")
        assert timing.evaluate("e=>getComputedStyle(e).display") == "flex"
        if station != left:
            assert "no installed lamp" in station.locator("#lead-demand").get_attribute("title")


# Acquisition failure never changes the active model/mode or the independent physical faults.
def acquisition_faults(bases, page, left):
    before = control(bases[0])
    left.locator("#faults-menu").click()
    left.get_by_role("menuitem", name="Panel Unreadable", exact=True).click()
    wait_for(lambda: get(bases[0], "/api/simulation")["record"]["ok"] is False)
    wait_for(lambda: "Panel Unreadable" in left.locator("#faults-menu").inner_text())
    assert control(bases[0])["occupancy_mode"] == before["occupancy_mode"]
    set_control(
        bases[0],
        {"faults": {"lake": {"pump1_mode": "hand", "floats": {"ro": True}}, "sand": {}}},
    )
    wait_for(lambda: left.locator("#pump1_running").get_attribute("data-state") == "running")
    assert get(bases[0], "/api/simulation")["record"]["ok"] is False
    set_control(
        bases[0],
        {"physical_float": {"prefix": "lake", "name": "high", "value": True}},
    )
    assert get(bases[0], "/api/simulation")["record"]["ok"] is False
    assert control(bases[0])["physical"]["float_states"]["lake"]["high"]
    set_control(
        bases[0],
        {"physical_float": {"prefix": "lake", "name": "high", "value": False}},
    )
    left.locator("#faults-menu").click()
    left.get_by_role("menuitem", name="No Faults", exact=True).click()
    wait_for(lambda: get(bases[0], "/api/simulation")["record"]["ok"] is True)
    silence = left.locator("[data-alarm-action=silence]")
    assert silence.is_enabled()
    assert silence.evaluate("e=>getComputedStyle(e).cursor") != "not-allowed"
    before_alarm = control(bases[0])["physical"]["alarm_box"]
    silence.click()
    wait_for(lambda: "inactive" in silence.get_attribute("title"))
    assert control(bases[0])["physical"]["alarm_box"] == before_alarm
    # A scrolling configuration body cannot move or cover its title/close controls.
    page.locator("#system-configuration").click()
    config = page.locator("#system-dialog")
    config.wait_for(state="visible")
    config.evaluate("e=>{e.style.left='100px';e.style.top='100px'}")
    head = config.locator(".config-heading").bounding_box()
    for summary in config.locator("#system-fields details>summary").all():
        summary.evaluate("e=>e.parentElement.open=true")
    config.locator(".config-body").evaluate("e=>e.scrollTop=e.scrollHeight")
    body = config.locator(".config-body").bounding_box()
    after = config.locator(".config-heading").bounding_box()
    assert abs(after["y"] - head["y"]) < 1 and body["y"] >= after["y"] + after["height"] - 1
    assert config.locator("#system-close").is_visible()
    page.locator("#system-close").click()


# Compact alternator, service outage and removal controls use existing simulator boundaries.
def service_controls(bases, page, left, right, exchange):
    set_control(bases[0], {"paused": True})
    for station, prefix in ((left, "lake"), (right, "sand")):
        station.locator('[data-alternator="B"]').click()
        wait_for(
            lambda prefix=prefix: control(bases[0])["faults"][prefix].get("alternator_mode") == "B"
        )
        station.locator('[data-alternator="ALTERNATE"]').click()
        wait_for(
            lambda station=station: (
                station.locator(".relay-handle").evaluate("e=>e.style.transform") == "rotate(90deg)"
            )
        )
        assert (
            station.locator(".relay-slot").evaluate("e=>parseFloat(getComputedStyle(e).width)")
            == 54
        )
        tower = station.locator("#cellular")
        box = tower.bounding_box()
        tower.click()
        wait_for(
            lambda station=station: (
                station.locator("#cellular").get_attribute("aria-pressed") == "false"
            )
        )
        assert tower.evaluate('e=>e.classList.contains("faulted")')
        assert tower.bounding_box() == box
        tower.click()
        wait_for(
            lambda station=station: (
                station.locator("#cellular").get_attribute("aria-pressed") == "true"
            )
        )
        assert (
            station.locator("#alternator").bounding_box()["width"]
            / station.locator("#simulator-content").bounding_box()["width"]
            < 0.1
        )
        assert station.locator("#alarm-lamp").evaluate('e=>!!e.closest(".panel-heading")')
    page.set_viewport_size({"width": 1200, "height": 900})
    time.sleep(2)
    # Totals are physical measurements, even when monitor acquisition has failed.
    assert left.locator('#pump1-totals [title="Pump starts"]').count() == 1
    assert left.locator("#pump1-totals .hours").inner_text().count(".") == 0
    assert (
        left.locator("#pump1-totals .fraction-hours").evaluate("e=>getComputedStyle(e).color")
        == "rgb(199, 37, 37)"
    )
    assert len(left.locator("#pump1-totals .fraction-hours").inner_text()) == 1
    assert left.locator(".monitor-group").count() == 2
    assert left.locator(".cell-radio").evaluate("e=>getComputedStyle(e).marginLeft") == "0px"
    # Cancel discards drafts, while incidental keys cannot operate simulator controls.
    saved_settings = get(bases[0], "/api/virtual-system")["settings"]
    page.locator("#system-configuration").click()
    page.locator("#system-dialog").wait_for(state="visible")
    page.locator("[data-setting=homes]").evaluate(
        "e=>{e.value=9;e.dispatchEvent(new Event('input'))}"
    )
    page.locator("#system-cancel").click()
    assert get(bases[0], "/api/virtual-system")["settings"] == saved_settings
    speed = page.locator("#speed")
    old_speed = speed.input_value()
    speed.focus()
    speed.press("ArrowRight")
    assert speed.input_value() == old_speed
    before_power = get(bases[0], "/api/simulation")["lifecycle"]["station_power"]
    left.locator("#station-power").focus()
    left.locator("#station-power").press("Space")
    assert get(bases[0], "/api/simulation")["lifecycle"]["station_power"] == before_power
    left.get_by_label("Pump 1 panel switch", exact=True).select_option("off")
    wait_for(
        lambda: (
            left.locator("[data-mode=pump1]").input_value() == "off"
            and not left.locator("#pump1-request").evaluate('e=>e.classList.contains("on")')
        )
    )
    assert left.locator(".motor-state").count() == 0
    assert left.locator("#high_water-ons").evaluate("e=>getComputedStyle(e).textAlign") == "right"
    assert left.locator("#pump1-totals").evaluate("e=>e.tabIndex") == -1
    assert exchange.locator(".message-type").count() > 0
    assert exchange.locator(".message-heading time").evaluate_all(
        """times=>times.every(time=>{const range=document.createRange();range.selectNodeContents(time);const text=range.getBoundingClientRect(),box=time.getBoundingClientRect();return range.getClientRects().length===1 && text.right<=box.right+1 && time.closest('summary').getBoundingClientRect().height<=parseFloat(getComputedStyle(time).lineHeight)+11})"""
    )
