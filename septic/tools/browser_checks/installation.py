"""Commissioning and both station installation orders."""

from tools.browser_checks.common import (
    get,
    post,
    wait_for,
    control,
    set_control,
    click_button,
    root,
)
from core.configuration import load


# Exercise both orders through the compact handset without resetting the physical plant.
def check_monitor_installation(browser, bases, sand_first):
    from core.subscriptions import display_phone

    with browser.new_context(viewport={"width": 1366, "height": 900}) as context:
        left, right, phone = context.new_page(), context.new_page(), context.new_page()
        artifacts = root / "build/browser-setup" / ("sand-first" if sand_first else "lift-first")
        artifacts.mkdir(parents=True, exist_ok=True)
        phone.set_viewport_size({"width": 252, "height": 577})
        errors = []
        phone.on("pageerror", lambda error: errors.append(str(error)))
        left.goto(bases[0] + "/station")
        right.goto(bases[1] + "/station")
        phone.goto(bases[0] + "/phone?view=phone&phone=%2B12065550101")
        wait_for(lambda: phone.locator("#station-destination").is_disabled())
        assert phone.locator("#station-destination option").count() == 0
        assert phone.locator("#send").is_disabled()
        panels = ((left, "Lift Station"), (right, "Sand Filter"))
        for order, index in enumerate((1, 0) if sand_first else (0, 1)):
            station, name = panels[index]
            set_control(bases[0], {"paused": True})
            before = control(bases[0])
            pane = station.get_by_role("region", name="Monitor not installed")
            install = pane.get_by_role("button", name="Install monitor…")
            install.wait_for()
            assert pane.inner_text().strip() == "Install monitor…"
            install.click()
            assert station.get_by_role("button", name="Cancel", exact=True).evaluate(
                "e=>document.activeElement===e"
            )
            station.keyboard.press("Escape")
            assert not get(bases[index], "/api/simulation")["installed"]
            install.click()
            click_button(station, "Install new monitor")
            station.get_by_text("New Monitor · Setup Required", exact=True).wait_for()
            assert (
                station.get_by_role("link", name="Initial Setup").get_attribute("href")
                == "/service?next=setup"
            )
            number = get(bases[index], "/api/local-phone")["station_number"]
            wait_for(
                lambda count=order + 1: (
                    phone.locator("#station-destination option").count() == count
                )
            )
            phone.locator("#station-destination").select_option(number)
            phone.locator("#open-wifi").click()
            setup = phone.frame_locator("#wifi-page")
            setup.get_by_role("link", name="Set Up This Monitor", exact=True).wait_for()
            assert setup.locator("main").is_hidden()
            assert "Connected via Wi-Fi" in setup.locator("#welcome").inner_text()
            assert phone.locator("#wifi-station").inner_text() == name
            if order:
                phone.screenshot(path=str(artifacts / "welcome.png"))
            assert get(bases[index], "/api/visitor") == {
                "setup_required": True,
                "new_monitor": True,
            }
            setup.locator("#begin-setup").click()
            click_button(setup, "Sign In to Simulated Monitor")
            setup.locator("#choose-role").wait_for()
            assert setup.locator("#own-number").is_hidden()
            if order:
                phone.screenshot(path=str(artifacts / "role.png"))
            assert setup.locator("#setup-steps").is_hidden()
            click_button(setup, name)
            setup.locator("#action-cancel").click()
            assert get(bases[index], "/api/simulation")["setup_required"]
            click_button(setup, name)
            setup.locator("#action-confirm").click()
            setup.locator("#choose-path").wait_for()
            if order:
                phone.screenshot(path=str(artifacts / "existing.png"))
                phone.locator("#wifi-disconnect").click()
                phone.locator("#open-wifi").click()
                setup.get_by_role("link", name="Continue Setup").click()
                setup.locator("#choose-path").wait_for()
            assert get(bases[index], "/api/visitor") == {
                "setup_required": True,
                "new_monitor": False,
            }
            api = get(bases[index])
            assert (
                api["settings"]["station_role"] == ("sand_filter" if index else "lakeside")
                and api["settings"]["system_name"] == name
            )
            assert api["subscriber_count"] == 0 and not api["status"].get("station_link", {}).get(
                "active"
            )
            if not order:
                setup.locator("#install-first").click()
                phone.screenshot(path=str(artifacts / "first.png"))
                setup.locator("#first-name").fill("Alice")
                setup.locator("#first-number").fill("2065550101")
                setup.locator("#first-site").fill("Cedar Bay")
                setup.get_by_role("button", name="Finish Setup").click()
            else:
                setup.locator("#join-existing").click()
                assert setup.locator("#monitor-number").input_value()
                phone.screenshot(path=str(artifacts / "connect.png"))
                setup.locator("#monitor-connect").click()
                prepare = setup.get_by_role("button", name="Prepare Approval Text", exact=True)
                prepare.wait_for()
                other = panels[1 - index][1]
                assert setup.locator("#join-heading").inner_text() == other + " found"
                assert (
                    setup.locator("#approval-explanation").inner_text()
                    == f"A {other} administrator can approve adding the {name} monitor."
                )
                assert (
                    "The button below will open your text messaging app with the approval message ready to send."
                    in setup.locator("#monitor-approve-panel").inner_text()
                )
                assert setup.locator("html").evaluate("e=>e.scrollWidth<=innerWidth")
                phone.screenshot(path=str(artifacts / "approval.png"))
                prepare.click()
                wait_for(
                    lambda: phone.locator("#command").input_value().startswith("MONITOR APPROVE ")
                )
                assert (
                    phone.locator("#station-destination").input_value()
                    == get(bases[1 - index], "/api/local-phone")["station_number"]
                )
                assert not get(bases[index])["monitor_setup"]["active"]
                phone.locator("#send").click()
                phone.locator("#open-wifi").click()
            setup.locator("#view-system").wait_for()
            api = get(bases[index])
            assert api["settings"]["site_name"] == "Cedar Bay"
            assert api["subscribers"]["+12065550101"]["administrator"]
            if order:
                assert api["status"]["station_link"]["list_synchronized"]
                phone.screenshot(path=str(artifacts / "done.png"))
            assert setup.locator("html").evaluate("e=>e.scrollWidth<=innerWidth")
            assert not errors, errors
            setup.locator("#view-system").click()
            setup.locator("#status").wait_for()
            assert setup.locator("#name").inner_text() == name
            assert setup.locator("#station-phone").inner_text() == display_phone(number)
            if order:
                peer = get(bases[1 - index], "/api/local-phone")["station_number"]
                assert setup.locator("#partner-name").inner_text() == panels[1 - index][1]
                assert setup.locator("#partner-phone").inner_text() == display_phone(peer)
                local, partner = [
                    setup.locator(selector).bounding_box()
                    for selector in ("#station-phone", "#partner-phone")
                ]
                assert (
                    partner["y"] >= local["y"] + local["height"]
                    and abs(partner["x"] - local["x"]) < 2
                ), (local, partner)
                assert setup.locator("html").evaluate("e=>e.scrollWidth<=innerWidth")
                phone.screenshot(path=str(artifacts / "paired-header.png"))
            else:
                assert setup.locator("#partner-heading").is_hidden()
            phone.locator("#wifi-disconnect").click()
            if order:
                # The connection report and a fresh STATUS must both work at the same paused instant.
                replies = phone.locator("#messages .bubble").filter(
                    has_text="Everything looks good at both stations."
                )
                replies.first.wait_for()
                previous = replies.count()
                phone.locator("#station-destination").select_option(
                    get(bases[0], "/api/local-phone")["station_number"]
                )
                phone.locator("#command").fill("STATUS")
                phone.locator("#send").click()
                replies.nth(previous).wait_for()
                assert (
                    not phone.locator("#messages .bubble")
                    .filter(has_text="MONITOR PROBLEM")
                    .count()
                )
            after = control(bases[0])
            assert after["rate"] == 0 and after["now"] == before["now"]
            wait_for(
                lambda count=order + 1: (
                    phone.locator("#station-destination option").count() == count
                )
            )
            wait_for(
                lambda name=name: (
                    name in phone.locator("#station-destination option").all_text_contents()
                )
            )

        set_control(bases[0], {"rate": 60, "paused": False})
        destination = get(bases[1], "/api/local-phone")["station_number"]
        post(
            bases[0],
            "/api/sms/message",
            {
                "sender": "2065550101",
                "destination": destination,
                "message": "SIMULATOR REMOVE MONITOR",
            },
        )
        assert get(bases[1], "/api/simulation")["installed"]
        assert phone.locator("#station-destination option").count() == 2

        click_button(right, "Remove monitor…")
        click_button(right, "Remove monitor")
        wait_for(lambda: phone.locator("#station-destination option").count() == 1)
        right.get_by_role("button", name="Install monitor…").wait_for()
        assert control(bases[0])["rate"] == 60
        click_button(left, "Remove monitor…")
        click_button(left, "Remove monitor")
        wait_for(lambda: phone.locator("#station-destination option").count() == 0)


def service_reply(request, body, visitor, send_result):
    """Keep the synthetic router's saved setting separate from its running listener."""
    assert request["token"] == body["token"]
    if request["action"] == "save_settings":
        assert request["data"] == {"local_wifi_enabled": True}
        body["settings"].update(request["data"])
        body.update(restart_required=True, local_wifi_status="Off")
        return {"restart_required": True}
    if request["action"] == "service_send":
        return send_result
    if request["action"] == "visitor_status":
        return {"text": visitor["status"]}
    return body


def check_service_evidence(page, origin, body, send_result):
    """Check startup, paused readings and the distinction between acceptance and delivery."""
    body.update(monitor_setup={"out_of_service": True, "allow_first_setup": True})
    body["settings"]["setup_pending"] = True
    page.goto(origin + "/admin#setup")
    page.locator("#join-existing").click()
    page.locator("#setup-back").click()
    page.locator("#install-first").click()
    page.locator("#first-monitor").wait_for()
    body["settings"].pop("setup_pending")
    body.update(monitor_setup={}, status={"quality": "unknown"})
    page.goto(origin + "/admin#overview")
    quality = page.locator("#quality")
    quality.filter(has_text="Waiting for confirmed").wait_for()
    body.update(last_acquisition={"ok": False})
    quality.filter(has_text="DAS readings are unavailable").wait_for()
    body.update(last_acquisition={"ok": True}, status={"quality": "good", "texts_off": True})
    quality.filter(has_text="Monitoring is active").filter(has_text="texts are off").wait_for()
    body["visit"] = {"active": True}
    quality.filter(has_text="suspended").filter(has_text="texts are off").wait_for()
    body.pop("visit")
    body.update(status={"quality": "good"})
    page.goto(origin + "/admin#messages")
    draft = page.locator("#service-text")
    draft.fill("Testing")
    for answer in ("queue is full", "Waiting for the Lift Station", "Queued here for 2"):
        page.locator("#send-service").click()
        page.locator("#action-confirm").click()
        page.locator("#notice").filter(has_text=answer).wait_for()
        assert draft.input_value() == ("" if send_result["queued"] else "Testing")
        if send_result["queued"]:
            assert "Delivery is unconfirmed" in page.locator("#notice").inner_text()
            draft.fill("Another test")
            send_result.update(route="local", recipients=2)
        else:
            send_result.update(queued=True, route="partner")
    page.goto(origin + "/admin#overview")


# Exercise the shared pages with deterministic, synthetic service data, never a field evidence record.
def check_commissioning_views(browser):
    from core.setup_status import progress
    from core.web_pages import render_page

    config = load(root / "targets/advantech/config.json")
    config.update(station_role="lakeside", station_number="+12065550180")
    preflight = {
        "checks": [
            {
                "required": True,
                "passed": False,
                "requirement": "RS-485 serial device",
                "resolution": "Confirm the device on the bench and fix it in the release.",
            }
        ],
        "passed": False,
        "all_recorded_checks_passed": False,
        "next_step": "Rerun checks.",
    }
    visitor = {
        "name": "Test station",
        "station_phone": "(206) 555-0180",
        "partner_configured": False,
        "partner_check_available": False,
        "partner_name": None,
        "checking": False,
        "status": "Local status",
        "information": "Local health",
        "diagnostics": [],
        "subscribers": "",
        "link_result": None,
    }
    body = {
        "settings": config,
        "status": {"quality": "stopped"},
        "setup": progress(config, preflight=preflight),
        "subscribers": {},
        "status_text": "Monitoring stopped",
        "token": "test-token",
        "new_monitor_setup": True,
    }
    with browser.new_context(viewport={"width": 390, "height": 844}) as context:
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        origin = "http://commissioning.invalid"

        send_result = {"queued": False, "reason": "The message queue is full."}

        # Intercept every request within the browser; no actual router, network or messages.
        def route_request(route):
            path = route.request.url.removeprefix(origin).split("?")[0]
            if path == "/wifi":
                route.fulfill(
                    content_type="text/html", body=render_page(root / "core/web/visitor.html")
                )
            elif path == "/admin":
                route.fulfill(
                    content_type="text/html",
                    body=render_page(root / "core/web/administration.html"),
                )
            elif path == "/api/service" and route.request.method == "POST":
                route.fulfill(
                    json=service_reply(route.request.post_data_json, body, visitor, send_result)
                )
            elif path == "/api/service":
                route.fulfill(json=body)
            elif path == "/api/visitor":
                route.fulfill(json=visitor)
            elif path == "/api/status":
                route.fulfill(json={"text": visitor["status"]})
            else:
                route.fulfill(status=404)

        page.route(origin + "/**", route_request)
        page.goto(origin + "/wifi#link")
        page.get_by_role("heading", name="Test station", exact=True).wait_for()
        assert page.locator("#station-phone").inner_text() == "(206) 555-0180"
        name, number = (
            page.locator("#name").bounding_box(),
            page.locator("#station-phone").bounding_box(),
        )
        assert number["x"] > name["x"] + name["width"] and abs(number["y"] - name["y"]) < 5, (
            name,
            number,
        )
        visitor["station_phone"] = ""
        page.locator("#web-refresh").click()
        page.wait_for_function(
            "document.querySelector('#station-phone').textContent==='Text number not configured'"
        )
        visitor["name"] = "A particularly long configured station name"
        visitor["station_phone"] = "(206) 555-0181"
        page.locator("#web-refresh").click()
        page.wait_for_function(
            "document.querySelector('#station-phone').textContent==='(206) 555-0181'"
        )
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert page.locator("[data-view=link]").is_visible()
        assert page.locator("#ping").is_hidden()
        click_button(page, "Health")
        assert "both stations" not in page.locator("#health-intro").inner_text()
        assert page.locator("#partner-heading").is_hidden()
        visitor.update(
            partner_configured=True,
            partner_check_available=True,
            partner_name="Other Station",
            partner_phone="(206) 555-0180",
        )
        page.locator("#partner-heading").wait_for(state="visible")
        assert "both stations" in page.locator("#health-intro").inner_text()
        page.locator("[data-view=link]").click()
        page.locator("#ping").wait_for(state="visible")
        assert page.locator("#ping").is_enabled()
        visitor["partner_check_available"] = False
        page.wait_for_function("document.getElementById('ping').disabled")
        assert page.locator("[data-view=link]").is_visible()
        assert page.locator("#partner-phone").inner_text() == "(206) 555-0180"
        visitor.update(partner_configured=False, partner_name=None, partner_phone="")
        page.locator("#partner-heading").wait_for(state="hidden")
        assert page.locator("#self-text").is_visible() and page.locator("#ping").is_hidden()
        assert page.locator("#partner-phone").text_content() == ""
        assert page.locator("[data-view=link]").is_visible()
        # A native unit without a known number asks once, on the same screen as the role.
        original = dict(config)
        config.update(station_role="standalone", station_number="", system_name="New Monitor")
        page.goto(origin + "/admin#setup")
        page.locator("#own-number").wait_for()
        assert page.locator("#setup-steps").is_hidden()
        click_button(page, "Sand Filter")
        page.locator("#notice").filter(has_text="text number").wait_for()
        config.clear()
        config.update(original)
        page.goto(origin + "/admin#overview")
        page.locator("#setup-message").filter(has_text="RS-485 serial device").wait_for()
        assert (
            "Relationship status unavailable" in page.locator("#relationship-detail").inner_text()
        )
        assert page.locator("#setup-steps,#commissioning-enabled").count() == 0
        page.locator("#quality").filter(has_text="Monitoring is stopped").wait_for()
        page.goto(origin + "/admin#diagnostics")
        page.locator("#visitor-toggle").click()
        page.locator("#visitor-status").filter(has_text="On. Current service — Off").wait_for()
        page.locator("#restart-banner").wait_for()
        page.goto(origin + "/admin#equipment")
        page.locator("#power-cycle-active").wait_for()
        config.update(commissioning_enabled=True, power_cycle_output_active=0)
        body.update(setup=progress(config, "standalone"), status={"quality": "good"})
        page.goto(origin + "/admin#overview")
        page.locator("#relationship-detail").filter(
            has_text="first monitor can operate independently"
        ).wait_for(state="attached")
        page.goto(origin + "/admin#setup")
        page.locator("#configured").wait_for()
        assert page.locator("#setup-steps").is_hidden()
        assert page.get_by_role("link", name="Add or Remove Monitor", exact=True).is_visible()
        page.goto(origin + "/admin#overview")
        assert page.locator("#setup-prompt").is_hidden()
        assert page.locator("#partner-status").is_hidden()
        check_service_evidence(page, origin, body, send_result)
        body.update(
            setup=progress(config, "paired"),
            status={"quality": "good", "station_link": {"number": "other", "enabled": True}},
        )
        page.locator("#partner-status").wait_for(state="visible")
        assert page.locator("#setup-prompt").is_hidden()
        body["setup"] = progress(config, "repair")
        page.locator("#relationship-prompt").wait_for(state="visible")
        assert page.locator("#setup-prompt").is_hidden()
        assert not errors, errors


# Exercise installation in both station orders after checking local setup.
def check_installation(browser, bases):
    check_commissioning_views(browser)
    for sand_first in (False, True):
        check_monitor_installation(browser, bases, sand_first)


# Close Chromium even if a browser assertion fails.
