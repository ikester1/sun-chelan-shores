"""Clock, occupancy and physical activity controls."""

from tools.browser_checks.common import get, post, wait_for, control, set_control, click_button
import time


# Speed labels use readable units at boundaries; requested preview shares formatting.
def speed_controls(page):
    assert page.evaluate("[1,59,60,88,1439,1440,28800].map(formatSpeed)") == [
        "1 min / real min",
        "59 min / real min",
        "1 hr / real min",
        "1 hr 28 min / real min",
        "23 hr 59 min / real min",
        "1.0 days / real min",
        "20.0 days / real min",
    ]
    # A held slider preview cannot be replaced by an earlier server poll, nor move Pause.
    pause_x = page.locator("#time-pause").bounding_box()["x"]
    page.locator("#speed").evaluate(
        "e=>{e.value=e.max;e.dispatchEvent(new Event('input',{bubbles:true}))}"
    )
    preview = page.locator("#speed-value").inner_text()
    assert "Up to" not in preview
    page.wait_for_timeout(1300)
    assert page.locator("#speed-value").inner_text() == preview
    assert page.locator("#time-pause").bounding_box()["x"] == pause_x
    page.locator("#speed").evaluate(
        "e=>{e.value=0;e.dispatchEvent(new Event('input'));e.dispatchEvent(new Event('change'))}"
    )
    # Finish the slider's 1x request before setting the rate through the API.
    page.wait_for_function("!controlBusy && !pendingControl && clockState.rate===1")


# Measure actual evaluated monitor time, not just the extrapolated UI clock.
def monitor_rates(bases, page):
    for rate in (60, 300):
        set_control(bases[0], {"rate": rate})
        page.wait_for_timeout(300)
        started = time.monotonic()
        before = [get(base)["status"]["generated_at"] for base in bases]
        page.wait_for_timeout(2200)
        after = [get(base)["status"]["generated_at"] for base in bases]
        elapsed = time.monotonic() - started
        measured = [(b - a) / elapsed for a, b in zip(before, after)]
        print(
            "Requested speed",
            rate,
            "measured monitor rates",
            *[round(v, 1) for v in measured],
            flush=True,
        )
        assert all(0.65 * rate <= value <= 1.3 * rate for value in measured), measured
        wait_for(
            lambda: (
                "hr / real min" in page.locator("#speed-value").inner_text()
                or "min / real min" in page.locator("#speed-value").inner_text()
            )
        )
        observed = page.evaluate(
            "()=>{const first=speedSamples[0],last=speedSamples.at(-1);return (last.sim-first.sim)/(last.real-first.real)}"
        )
        assert 0.5 * rate <= observed <= 1.5 * rate, observed
    page.locator("#activity-choice").click()
    page.locator("[data-mode=fixed]").click()
    wait_for(lambda: control(bases[0])["occupancy_mode"] == "fixed")
    before_occupied = control(bases[0])["physical"]["occupied_homes"]
    page.locator("#homes-graphic path").first.click()
    wait_for(lambda: control(bases[0])["physical"]["occupied_homes"] != before_occupied)
    page.locator("#activity-choice").click()
    page.locator("[data-season=warm]").click()
    wait_for(lambda: "Summer" in page.locator("#activity-choice").inner_text())
    assert page.locator("#homes-graphic path").count() == 4


# House clicks force modeled occupancy while the chosen automatic mode remains intact.
def occupancy(bases, page):
    before = control(bases[0])
    occupied = 0 in before["physical"]["occupied_ids"]
    page.locator("#homes-graphic path").first.click()
    wait_for(lambda: (0 in control(bases[0])["physical"]["occupied_ids"]) != occupied)
    assert control(bases[0])["occupancy_mode"] == before["occupancy_mode"]
    page.locator("#system-configuration").click()
    page.locator("#system-dialog").wait_for(state="visible")
    assert page.locator("#system-form button[type=submit]").count() == 0
    # Homes slider/value columns must fit inside the scrolling content at narrow widths.
    page.locator('[data-group="Homes"] summary').click()
    for field in page.locator('[data-group="Homes"] .setting-control').all():
        assert field.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
    page.locator('[data-group="Homes"] summary').click()
    # Title bars move dialogs, and resetting defaults preserves expanded sections and top position.
    config = page.locator("#system-dialog")
    bar = config.locator(".config-heading")
    rect = config.bounding_box()
    head = bar.bounding_box()
    page.mouse.move(head["x"] + 80, head["y"] + 12)
    page.mouse.down()
    page.mouse.move(head["x"] + 105, 30)
    page.mouse.up()
    assert config.bounding_box()["x"] > rect["x"] + 15
    page.locator('[data-group="Lift Station"] summary').click()
    assert config.bounding_box()["width"] <= 542
    heading_y = config.locator(".config-heading").bounding_box()["y"]
    config.locator(".config-body").evaluate("e=>e.scrollTop=e.scrollHeight")
    assert abs(config.locator(".config-heading").bounding_box()["y"] - heading_y) < 1
    config.locator(".config-body").evaluate("e=>e.scrollTop=0")
    top = config.bounding_box()["y"]
    page.locator('[data-group="Lift Station"] .section-actions button').first.click()
    assert page.locator('[data-group="Lift Station"]').get_attribute("open") is not None
    assert abs(config.bounding_box()["y"] - top) < 2
    page.once("dialog", lambda event: event.accept())
    page.locator("#restore-all").click()
    assert page.locator('[data-group="Lift Station"]').get_attribute("open") is not None
    assert abs(config.bounding_box()["y"] - top) < 2
    assert "Dose Timing" in page.locator('[data-group="Lift Station"]').inner_text()
    assert page.locator('[data-group="Lift Station"] [data-pump]').inner_text() == "Pump Curve"
    page.locator('[data-group="Lift Station"] summary').click()

    assert page.locator("#system-fields details").count() == 5
    assert page.locator("[data-setting=homes]").get_attribute("type") == "range"
    assert page.locator("[data-setting=homes]").get_attribute("max") == "10"
    page.locator("#system-fields details[data-group=Homes] summary").click()
    page.locator("[data-setting=homes]").evaluate(
        "e=>{e.value=5;e.dispatchEvent(new Event('input'))}"
    )
    page.locator("#system-close").click()
    wait_for(lambda: get(bases[1], "/api/virtual-system")["settings"]["homes"] == 5)
    wait_for(lambda: page.locator("#homes-graphic path").count() == 5)
    page.locator("#system-configuration").click()
    page.locator("#system-dialog").wait_for(state="visible")
    page.locator('#system-fields details[data-group="Lift Station"] summary').click()
    page.locator("[data-pump=lake_curve]").click()
    page.locator("#pump-dialog").wait_for(state="visible")
    page.locator("#pump-default").click()
    assert page.locator("#curve-plot polyline").count() == 1
    page.locator("#pump-fields input").nth(1).fill("700")
    assert "700" in page.locator("#curve-plot").inner_text()
    page.locator("#pump-default").click()
    page.locator("#pump-close").click()
    fixed = page.locator("[data-setting=lake_high_inches]")
    settings = get(bases[0], "/api/virtual-system")["settings"]
    assert not fixed.is_editable()
    assert float(fixed.input_value()) == settings["lake_high_inches"]
    timing = page.locator("[data-setting=lake_off_seconds]")
    timing.fill("0")
    page.locator("#system-close").click()
    assert timing.evaluate("(input) => input.validity.rangeUnderflow")
    assert page.locator("#system-dialog").is_visible()
    rejected = page.request.post(
        bases[0] + "/api/virtual-system", data={**settings, "lake_high_inches": 52}
    )
    assert rejected.status == 400 and "shared tank reference" in rejected.json()["error"]
    assert get(bases[0], "/api/virtual-system")["settings"] == settings
    timing.fill(str(settings["lake_off_seconds"]))
    page.once("dialog", lambda dialog: dialog.accept())
    page.locator("#restore-all").click()
    page.locator("#system-close").click()
    wait_for(lambda: not page.locator("#system-dialog").is_visible())
    assert get(bases[0], "/api/virtual-system")["settings"]["homes"] == 4


# A delivered reply must appear without manually refreshing the phone.
def pause_and_meter(bases, page, phone, left, exchange):
    previous_text = phone.locator("#messages").inner_text()
    post(bases[0], "/api/sms/message", {"sender": "2065550101", "message": "LIST"})
    wait_for(lambda: phone.locator("#messages").inner_text() != previous_text)
    assert (
        phone.locator("#messages .bubble").first.evaluate(
            "e=>parseFloat(getComputedStyle(e).fontSize)"
        )
        >= 16
    )
    assert page.locator("#show-water").is_checked()
    wait_for(lambda: page.locator("#water-view").is_visible())
    assert page.locator("#lake-volume").text_content().isdigit()
    assert page.locator("#sand-volume").text_content().isdigit()
    assert page.locator("#cells-total").text_content() == ""
    assert page.locator("#time-pause").inner_text() == "Clock"
    # Pause through one station and verify the peer and displayed elapsed time freeze.
    frozen = set_control(bases[0], {"paused": True})
    wait_for(lambda: page.locator("#speed-value").inner_text() == "Paused")
    elapsed_label = page.locator("#run-elapsed").inner_text()
    page.wait_for_timeout(1100)
    assert page.locator("#run-elapsed").inner_text() == elapsed_label
    assert control(bases[1])["now"] == frozen["now"]
    # Both monitors must remain healthy as the accelerated pump meter advances.
    set_control(bases[0], {"rate": 300, "paused": False})
    post(bases[0], "/api/simulation", {"scenario": "lead"})
    wait_for(
        lambda: (
            (get(bases[0])["status"]["pumps"]["pump1"].get("current_observed_run_seconds") or 0)
            > 30
        )
    )
    assert all(get(base)["status"]["quality"] == "good" for base in bases)
    set_control(bases[0], {"rate": 1})
    post(bases[0], "/api/simulation", {"scenario": "normal"})
    assert "Out" in left.locator("#cell-direction").inner_text()
    assert exchange.locator(".lake-count").count() == 2
    assert exchange.locator(".sand-count").count() == 2
    assert "start" in page.locator("#lake-total").text_content()
    assert "start" in page.locator("#drain-total").text_content()


# Exercise fast display/pause briefly (hours only), never a multi-year scenario.
def fast_display(bases, page, left, exchange):
    set_control(bases[0], {"rate": 4320, "activity": False})
    wait_for(lambda: page.locator("#time-pause").get_attribute("data-running") == "true")
    wait_for(lambda: left.locator("main.fast-display").count() == 1)
    wait_for(lambda: exchange.locator("#pause").is_enabled())
    assert (
        exchange.locator("#pause").evaluate("e=>getComputedStyle(e).backgroundColor")
        == "rgb(180, 50, 50)"
    )
    exchange.locator("#pause").click()
    assert (
        exchange.locator("#pause").evaluate("e=>getComputedStyle(e).backgroundColor")
        == "rgb(22, 114, 60)"
    )
    # Keep high water stable: failed-flow pumps cannot drain it between UI polls.
    set_control(
        bases[0],
        {
            "paused": True,
            "faults": {"lake": {"pump1": "no_flow", "pump2": "no_flow", "panel_alarm": True}},
        },
    )
    # State reads remain live during throttling; only expensive details are frozen.
    post(
        bases[0],
        "/api/simulation",
        {"inputs": {"panel_alarm": True, "high_water": True, "pump1_running": True}},
    )
    set_control(bases[0], {"paused": False})
    wait_for(lambda: exchange.locator("#pause").is_enabled())
    wait_for(lambda: left.locator("#high_water").get_attribute("aria-checked") == "true")
    wait_for(lambda: left.locator("#pump1_running").get_attribute("aria-checked") == "true")
    wait_for(lambda: left.locator("#alarm-lamp").get_attribute("title") == "Alarm ON")
    page.locator("#time-pause").click()
    wait_for(lambda: control(bases[0])["rate"] == 0)
    frozen = control(bases[0])["now"]
    wait_for(lambda: page.locator("#time-pause").get_attribute("data-running") == "false")
    wait_for(lambda: left.locator("main.fast-display").count() == 0)
    wait_for(lambda: exchange.locator("#pause").is_enabled())
    assert exchange.locator("#pause").get_attribute("aria-pressed") == "true"
    # A manually frozen viewer stays frozen across speed-enforced throttling.
    exchange.locator("#pause").click()
    set_control(bases[0], {"rate": 4320, "paused": False})
    wait_for(lambda: exchange.locator("#pause").is_enabled())
    set_control(bases[0], {"paused": True})
    wait_for(lambda: exchange.locator("#pause").is_enabled())
    assert exchange.locator("#pause").get_attribute("aria-pressed") == "false"
    exchange.locator("#pause").click()
    set_control(bases[0], {"faults": {}})
    frozen = control(bases[0])["now"]
    post(bases[0], "/api/sms/message", {"sender": "2065550101", "message": "HELP"})
    assert control(bases[0])["now"] == frozen
    page.locator("#speed").evaluate(
        "e=>{e.value=0;e.dispatchEvent(new Event('input'));e.dispatchEvent(new Event('change'))}"
    )
    wait_for(lambda: control(bases[0])["resume_rate"] == 1)
    assert control(bases[0])["now"] == frozen
    page.locator("#time-pause").click()
    wait_for(lambda: control(bases[0])["rate"] == 1)
    assert abs(control(bases[0])["now"] - frozen) < 3
    set_control(bases[0], {"paused": True})
    post(bases[0], "/api/simulation", {"inputs": {"high_water": True}})
    water = control(bases[0])
    assert get(bases[0], "/api/simulation")["record"]["inputs"]["high_water"]
    assert water["manual_physics"]
    assert page.locator("#critical-conditions").count() == 0
    return water


# Every preset holds its full input record across repeated paused reader/display polls.
def presets(bases, page, left, water):
    for base in bases:
        for scenario in ("normal", "lead", "lag", "high", "low", "sequence"):
            selected = post(base, "/api/simulation", {"scenario": scenario})
            level = control(base)["physical"]
            for _ in range(3):
                page.wait_for_timeout(350)
                assert get(base, "/api/simulation")["record"] == selected, (base, scenario)
                assert control(base)["physical"] == level
    set_control(bases[0], {"paused": False})
    page.wait_for_timeout(1200)
    assert control(bases[0])["now"] > water["now"]
    set_control(bases[0], {"paused": True})
    for mode in ("fixed", "seasonal"):
        set_control(
            bases[0],
            {"occupancy_mode": mode, "occupied_homes": 4, "inflow_paused": True},
        )
        paused = control(bases[0])
        assert paused["occupancy_mode"] == mode and paused["inflow_paused"]
        set_control(bases[0], {"inflow_paused": False})
        assert control(bases[0])["occupancy_mode"] == mode
    set_control(bases[0], {"reset_water": "empty"})
    assert control(bases[0])["physical"]["pipe_gallons"] == 0
    assert not control(bases[0])["physical"]["float_states"]["lake"]["stop"]
    assert "stop_float" not in get(bases[0], "/api/simulation")["record"]["inputs"]
    assert not get(bases[1], "/api/simulation")["record"]["inputs"]["stop_supply"]
    # The existing monitor remains present when the confirmation is cancelled.
    left.locator("#monitor-installation").click()
    assert left.locator("#installation-dialog").is_visible()
    click_button(left, "Cancel")
    assert left.locator("[data-monitor-mode]").count() == 0
    # Horizontal dragging follows the inclined pipe and persists one position setting.
    marker = page.locator("#leak-marker")
    box = marker.bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.down()
    page.mouse.move(box["x"] + 80, box["y"] + box["height"] / 2)
    page.mouse.up()
    wait_for(lambda: get(bases[0], "/api/virtual-system")["settings"]["lake_leak_position"] > 50)
    page.locator("#system-configuration").click()
    page.locator('[data-group="Interconnect Pipe"] summary').click()
    assert "max gal/day" in page.locator("#leak-calculation").inner_text()
    from targets.simulator.physical_system import display_interval

    assert get(bases[0], "/api/format-interval?seconds=270")["text"] == display_interval(
        270, precise=True
    )
    assert "Leak at " in page.locator("#leak-calculation").inner_text()
    assert page.locator("[data-capacity=lake]").inner_text().endswith("gal full")
    page.locator("#system-close").click()
    page.locator("#simulator-defaults").click()
    page.locator("#state-cancel").click()
    page.set_viewport_size({"width": 1366, "height": 900})


# Tank-level controls use the same private physical acquisition path on both stations.
def tank_controls(bases, page, left):
    set_control(bases[0], {"paused": True, "occupancy_mode": "inputs"})
    for prefix in ("lake", "sand"):
        previous = control(bases[0])["physical"][prefix + "_level_inches"]
        page.locator("#" + prefix + "-level").press("End")
        assert control(bases[0])["physical"][prefix + "_level_inches"] == previous
        post(bases[0], "/api/simulation", {"tank": prefix, "level": 1, "held": False})
        wait_for(
            lambda prefix=prefix: (
                control(bases[0])["physical"][prefix + "_level_inches"]
                >= control(bases[0])["physical"][prefix + "_depth_inches"] - 0.01
            )
        )
        post(bases[0], "/api/simulation", {"tank": prefix, "level": 0, "held": False})
        wait_for(lambda prefix=prefix: control(bases[0])["physical"][prefix + "_level_inches"] == 0)
    left.locator("#station-power").click()
    wait_for(lambda: not get(bases[0], "/api/simulation")["lifecycle"]["station_power"])
    wait_for(
        lambda: not get(bases[0], "/api/simulation")["lifecycle"]["supply_available"],
        timeout=3,
    )
    left.locator("#station-power").click()
    wait_for(lambda: get(bases[0], "/api/simulation")["lifecycle"]["rebooting"])
    set_control(bases[0], {"rate": 300, "paused": False})
    wait_for(lambda: not get(bases[0], "/api/simulation")["lifecycle"]["rebooting"])
    wait_for(lambda: left.locator("#monitor-reset").is_enabled())
    reset = left.locator("#monitor-reset")
    box = reset.bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.down()
    wait_for(lambda: get(bases[0], "/api/simulation")["lifecycle"]["held"])
    page.mouse.up()
    wait_for(lambda: not get(bases[0], "/api/simulation")["lifecycle"]["held"])
    # Existing controls stay clickable in every activity mode, even when fast display blocks other edits.
    for mode in ("inputs", "fixed", "seasonal"):
        set_control(
            bases[0],
            {"occupancy_mode": mode, "rate": 100000, "paused": False},
        )
        wait_for(lambda: left.locator("main").get_attribute("class") == "fast-display")
        assert (
            left.locator("#station-power").evaluate("e=>getComputedStyle(e).pointerEvents")
            == "auto"
        )
        left.locator("#station-power").click()
        wait_for(lambda: not get(bases[0], "/api/simulation")["lifecycle"]["station_power"])
        set_control(bases[0], {"paused": True})
        left.locator("#station-power").click()
        wait_for(
            lambda: left.locator("#monitor-reset").evaluate("e=>e.classList.contains('booting')")
        )
        assert left.locator("#monitor-reset").is_disabled()
        assert left.locator("#boot-state").inner_text() == ""
        assert (
            left.locator("#monitor-reset .reset-arrow").evaluate(
                "e=>getComputedStyle(e).animationName"
            )
            == "boot-spin"
        )
        assert (
            left.locator("#station-power").evaluate("e=>getComputedStyle(e).outlineStyle") == "none"
        )
        set_control(bases[0], {"rate": 300, "paused": False})
        wait_for(lambda: not get(bases[0], "/api/simulation")["lifecycle"]["rebooting"])


# Check independent phone launches and configuration position after expansion.
def leak_and_settings(browser, bases, page):
    with page.expect_popup() as opened:
        page.locator("#cellphone").click()
    one = opened.value
    one.locator("#own-number").wait_for()
    one.wait_for_timeout(500)
    with page.expect_popup() as opened:
        page.locator("#cellphone").click()
    two = opened.value
    two.locator("#own-number").wait_for()
    two.wait_for_timeout(500)
    assert one.locator("#own-number").inner_text() != two.locator("#own-number").inner_text()
    one.close()
    two.close()
    launcher = browser.new_page()
    launcher.goto(bases[0] + "/phone-launch")
    assert launcher.locator("button").count() == 0
    # A deliberately low/right configuration position survives expansion and defaults.
    page.locator("#system-configuration").click()
    config = page.locator("#system-dialog")
    config.wait_for(state="visible")
    head = config.locator(".config-heading").bounding_box()
    page.mouse.move(head["x"] + 70, head["y"] + 12)
    page.mouse.down()
    page.mouse.move(1050, 780)
    page.mouse.up()
    chosen = config.bounding_box()
    page.locator("[data-group=Homes] summary").evaluate("e=>e.click()")
    page.locator("[data-group=Homes] .section-actions button").evaluate("e=>e.click()")
    page.wait_for_timeout(100)
    after = config.bounding_box()
    assert abs(after["x"] - chosen["x"]) < 2 and abs(after["y"] - chosen["y"]) < 2
    page.locator("#system-close").evaluate("e=>e.click()")
    return launcher
