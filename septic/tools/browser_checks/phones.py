"""Handset layout, identity, drafts and message ordering."""

from tools.browser_checks.common import get, post, wait_for, click_button


# Check popup sizing against the launching workspace and capture browser errors.
def handset_launch(page, errors):
    with page.expect_popup() as opened:
        page.locator("#cellphone").click()
    phone = opened.value
    phone.wait_for_load_state()
    phone.on("pageerror", lambda e: errors.append(str(e)))
    phone.locator("#own-number").wait_for()
    assert phone.locator("#own-number").evaluate("e=>e.scrollWidth<=e.clientWidth")
    reference = page.evaluate("phoneReferenceHeight()")
    assert float(phone.evaluate("launchParams.get('handset_height')")) == reference
    return phone


# Both launch paths default to Lakeside. Exercise switching and draft retention once.
def phone_wifi(browser, bases, configs, phone):
    other_phone = browser.new_page()
    other_phone.goto(bases[1] + "/phone?view=phone")
    for handset in (phone, other_phone):
        wait_for(
            lambda handset=handset: (
                handset.locator("#station-destination").input_value()
                == configs[0]["station_number"]
            )
        )
    other_phone.close()
    original = phone.locator("#command").input_value()
    phone.locator("#command").fill("Unsent draft")
    click_button(phone, "Wi-Fi browser")
    wifi = phone.frame_locator("#wifi-page")
    wifi.get_by_role("heading", name="Septic System Status").wait_for()
    assert float(wifi.locator("main").evaluate("e=>parseFloat(getComputedStyle(e).fontSize)")) >= 17
    assert phone.locator(".phone").evaluate("e=>[e.offsetWidth,e.offsetHeight]") == [
        393,
        852,
    ]
    wifi.get_by_role("button", name="Subscriber List").click()
    wifi.get_by_role("heading", name="Subscriber List").wait_for()
    click_button(phone, "Messages")
    assert phone.locator("#message-app").is_visible()
    click_button(phone, "Wi-Fi browser")
    wifi.get_by_role("heading", name="Subscriber List").wait_for()
    phone.get_by_role("button", name="Back", exact=False).click()
    wifi.get_by_role("heading", name="Septic System Status").wait_for()
    phone.get_by_role("button", name="Disconnect").click()
    assert phone.locator("#message-app").is_visible()
    assert not phone.locator("#wifi-page").get_attribute("src")
    # Switching the SMS station also retargets an already connected Wi-Fi browser.
    phone.locator("#station-destination").select_option(configs[0]["station_number"])
    click_button(phone, "Wi-Fi browser")
    wifi.get_by_role("heading", name="Septic System Status").wait_for()
    phone.locator("#station-destination").select_option(configs[1]["station_number"], force=True)
    assert phone.locator("#message-app").is_visible()
    assert not phone.locator("#wifi-page").get_attribute("src")
    click_button(phone, "Wi-Fi browser")
    wait_for(lambda: phone.locator("#wifi-page").get_attribute("src") == bases[1] + "/wifi")
    wifi.get_by_role("heading", name="Septic System Status").wait_for()
    click_button(phone, "Refresh")
    wifi.get_by_role("heading", name="Septic System Status").wait_for()
    click_button(phone, "Disconnect")
    phone.locator("#station-destination").select_option(configs[0]["station_number"])
    assert phone.locator("#command").input_value() == "Unsent draft"
    phone.locator("#command").fill(original)


# Independently resize width/height; fit the largest whole handset at fixed aspect.
def phone_sizing(phone):
    for width, height in ((420, 900), (250, 620), (600, 600)):
        phone.set_viewport_size({"width": width, "height": height})
        phone.wait_for_timeout(60)
        box = phone.locator(".handset").bounding_box()
        device = phone.locator(".phone").bounding_box()
        assert abs(device["height"] / device["width"] - 852 / 393) < 0.02, device
        external = phone.locator("#phone-controls").bounding_box()
        assert external["y"] + external["height"] <= device["y"], (external, device)
        assert box["x"] >= 0 and box["y"] >= 23, box
        assert box["x"] + box["width"] <= width + 1 and box["y"] + box["height"] <= height + 1, box
        if width in (250, 420):
            phone.locator("#show-controls").click()
            assert phone.locator("#settings-content").evaluate("e=>e.scrollWidth<=e.clientWidth")
            phone.locator("#cancel-phone").click()
        for control in (
            "#open-messages",
            "#open-wifi",
            "#show-controls",
            "#command",
            "#send",
        ):
            assert phone.locator(control).is_visible(), control
        assert phone.evaluate("document.documentElement.scrollWidth<=innerWidth")
    phone.set_viewport_size({"width": 420, "height": 900})
    phone.wait_for_timeout(100)
    assert phone.locator("#command").get_attribute("maxlength") is None
    assert phone.locator("#sms-receive-profile").count() == 0
    # Move requests use actual window coordinates; native OS permission needs manual checking.
    phone.evaluate("window.__moves=[];window.moveTo=(x,y)=>window.__moves.push([x,y])")
    phone.evaluate(
        "document.querySelector('#window-grip').setPointerCapture=()=>{};document.querySelector('#window-grip').hasPointerCapture=()=>false"
    )
    grip = phone.locator("#window-grip")
    grip.dispatch_event(
        "pointerdown",
        {"button": 0, "isPrimary": True, "pointerId": 1, "screenX": 100, "screenY": 100},
    )
    grip.dispatch_event("pointermove", {"pointerId": 1, "screenX": 150, "screenY": 120})
    grip.dispatch_event("pointerup", {"pointerId": 1})
    assert phone.evaluate("window.__moves.length") > 0
    phone.locator("#show-controls").click()
    assert phone.locator("#settings-dialog").is_visible()
    phone.locator("#cancel-phone").click()
    assert not phone.locator("#settings-dialog").is_visible()
    assert phone.locator("#open-messages").is_visible() and phone.locator("#open-wifi").is_visible()
    assert "ALICE" in phone.locator("#own-number").get_attribute("title").upper()
    assert phone.locator("#new-recipient,#add-phone,#open-phone").count() == 0


# Both stations reach this phone regardless of its outbound destination.
def phone_identity(bases, phone):
    post(bases[1], "/api/sms/message", {"sender": "2065550101", "message": "STATUS"})
    wait_for(
        lambda: (
            phone.locator(".entry.lake .bubble").count()
            and phone.locator(".entry.sand .bubble").count()
        )
    )
    lake_color = phone.locator(".entry.lake .bubble").first.evaluate("e=>getComputedStyle(e).color")
    sand_color = phone.locator(".entry.sand .bubble").first.evaluate("e=>getComputedStyle(e).color")
    assert lake_color != sand_color
    for role in ("lake", "sand"):
        assert phone.locator(".entry." + role + " .timestamp").first.evaluate(
            "e=>getComputedStyle(e).color"
        ) == phone.locator(".entry." + role + " .bubble").first.evaluate(
            "e=>getComputedStyle(e).color"
        )
    post(bases[0], "/api/sms/message", {"sender": "2065550102", "message": "SUBSCRIBE Bob"})
    phone.wait_for_timeout(1200)

    # Identity facts are noneditable; each selection changes this window only.
    def choose(number):
        phone.locator("#show-controls").click()
        phone.locator('#phone-choices button[data-number="' + number + '"]').click()
        phone.locator("#apply-phone").click()
        wait_for(lambda: number[-4:] in phone.locator("#own-number").inner_text())

    choose("+12065550102")
    choose("+12065550101")
    phone.locator("#command").fill("STATUS")
    phone.locator("#command").press("Enter")
    wait_for(
        lambda: (
            phone.locator("#command").input_value() == ""
            and not phone.locator("#send").is_disabled()
        )
    )
    assert phone.locator("#command").evaluate("(e)=>document.activeElement===e")
    phone.locator("#command").fill("HELP")
    phone.locator("#send").click()
    wait_for(lambda: not phone.locator("#send").is_disabled())
    assert phone.locator("#command").input_value() == "HELP"
    phone.locator("#show-controls").click()
    phone.locator("#current-number").fill("bad")
    phone.locator("#apply-phone").click()
    wait_for(lambda: bool(phone.locator("#notice").inner_text()))
    assert phone.locator("#settings-dialog").is_visible()
    phone.locator("#current-number").fill("2065550199")
    phone.locator("#apply-phone").click()
    wait_for(lambda: "0199" in phone.locator("#own-number").inner_text())
    assert "Not subscribed" in phone.locator("#own-number").get_attribute("title")
    assert "+12065550199" not in get(bases[0], "/api/phone")["subscribers"]
    choose("+12065550101")


# Failure preserves an Enter-submitted draft.
def phone_submission(phone):
    phone.route(
        "**/api/sms/message",
        lambda route: route.fulfill(status=503, json={"error": "temporary test failure"}),
    )
    phone.locator("#command").fill("STATUS DETAILS")
    phone.locator("#command").press("Enter")
    wait_for(lambda: "temporary test failure" in phone.locator("#compact-notice").inner_text())
    assert phone.locator("#command").input_value() == "STATUS DETAILS"
    phone.unroute("**/api/sms/message")
    phone.route(
        "**/api/sms/message",
        lambda route: route.fulfill(status=202, json={"status": "NOT_DELIVERED"}),
    )
    phone.locator("#command").press("Enter")
    wait_for(lambda: "could not deliver" in phone.locator("#compact-notice").inner_text())
    assert (
        phone.locator("#compact-notice").is_visible()
        and phone.locator("#command").input_value() == "STATUS DETAILS"
    )
    assert "could not deliver" not in phone.locator("#messages").inner_text()
    phone.unroute("**/api/sms/message")
    # A long original appears in the phone thread; hook transformation is separate.
    original = "HELP " + ("extra " * 500)
    phone.locator("#command").fill(original)
    phone.locator("#command").press("Enter")
    wait_for(
        lambda: (
            phone.locator("#command").input_value() == ""
            and not phone.locator("#send").is_disabled()
        )
    )
    wait_for(lambda: original.strip() in phone.locator("#messages").inner_text())
    assert "Message accepted." not in phone.locator("#settings-dialog").inner_text()
    phone.evaluate("clearPhoneScreen()")
    assert phone.locator("#messages .bubble").count() == 0


# Paused virtual timestamps must preserve request/reply arrival order.
def message_order(browser, bases):
    ordered = browser.new_page(viewport={"width": 420, "height": 900})
    stub = get(bases[0], "/api/phone")
    stub["messages"] = []
    stamp = stub["simulation_clock"]["now"]
    ordered.route("**/api/phone", lambda route: route.fulfill(json=stub))

    # Model a STATUS reply with a controlled order among unsolicited messages.
    def status_reply(route):
        payload = route.request.post_data_json
        stub["messages"].append(
            {
                "id": "paused-" + str(len(stub["messages"])),
                "time": stamp,
                "recipient": payload["sender"],
                "message": "STATUS reply " + str(len(stub["messages"]) + 1),
                "sender_name": "Lakeside",
                "color": "lake",
            }
        )
        route.fulfill(json={})

    ordered.route("**/api/sms/message", status_reply)
    ordered.goto(bases[0] + "/phone?view=phone&phone=%2B12065550101")
    ordered.locator("#send").wait_for(state="visible")
    for index in range(3):
        ordered.locator("#command").fill("STATUS")
        ordered.locator("#send").click()
        ordered.wait_for_function(
            'count=>document.querySelectorAll("#messages .entry").length===count',
            arg=(index + 1) * 2,
        )
    assert ordered.locator("#messages .entry").evaluate_all(
        '(rows)=>rows.map(r=>r.classList.contains("sent"))'
    ) == [True, False, True, False, True, False]

    # New delivery follows the newest message even after idle scrolling, but holds an active reading position.
    def incoming(index):
        stub["messages"].append(
            {
                "id": "auto-" + str(index),
                "time": stamp,
                "recipient": "+12065550101",
                "message": "Incoming " + str(index) + " " + ("detail " * 30),
                "sender_name": "Lakeside",
                "color": "lake",
            }
        )

    ordered.wait_for_timeout(4100)
    for index in range(20):
        incoming(index)
    ordered.evaluate("refresh()")
    ordered.wait_for_timeout(100)
    assert ordered.locator("#messages").evaluate("e=>e.scrollHeight-e.clientHeight-e.scrollTop<2")
    ordered.locator("#messages").evaluate(
        'e=>{e.scrollTop=0;e.dispatchEvent(new WheelEvent("wheel",{bubbles:true}))}'
    )
    incoming(20)
    ordered.evaluate("refresh()")
    ordered.wait_for_timeout(100)
    assert ordered.locator("#messages").evaluate("e=>e.scrollTop<3")
    selected = ordered.locator("#messages .bubble").first.inner_text()
    ordered.evaluate(
        '()=>{const r=document.createRange();r.selectNodeContents(document.querySelector("#messages .bubble"));getSelection().removeAllRanges();getSelection().addRange(r)}'
    )
    incoming(21)
    ordered.evaluate("refresh()")
    ordered.wait_for_timeout(100)
    assert ordered.evaluate("getSelection().toString()") == selected
    ordered.evaluate("getSelection().removeAllRanges()")
    ordered.wait_for_timeout(4100)
    incoming(22)
    ordered.evaluate("refresh()")
    ordered.wait_for_timeout(100)
    assert ordered.locator("#messages").evaluate("e=>e.scrollHeight-e.clientHeight-e.scrollTop<2")
    # A delayed solicited reply overrides reading cooldown; an intervening alarm does not.
    ordered.route("**/api/sms/message", lambda route: route.fulfill(json={"status": "QUEUED"}))
    ordered.locator("#command").fill("STATUS")
    ordered.locator("#send").click()
    ordered.wait_for_function("sending===false")
    ordered.locator("#messages").evaluate(
        'e=>{e.scrollTop=0;e.dispatchEvent(new WheelEvent("wheel",{bubbles:true}))}'
    )
    stub["messages"].append(
        {
            "id": "alarm-before-reply",
            "time": stamp,
            "recipient": "+12065550101",
            "message": "An unsolicited warning",
            "kind": "operational",
            "sender_name": "Lakeside",
            "color": "lake",
        }
    )
    ordered.evaluate("refresh()")
    ordered.wait_for_timeout(100)
    assert ordered.locator("#messages").evaluate("e=>e.scrollTop<3")
    stub["messages"].append(
        {
            "id": "delayed-status-reply",
            "time": stamp,
            "recipient": "+12065550101",
            "message": "Requested status reply",
            "kind": "normal",
            "sender_name": "Lakeside",
            "color": "lake",
        }
    )
    ordered.evaluate("refresh()")
    ordered.wait_for_timeout(100)
    assert ordered.locator("#messages").evaluate("e=>e.scrollHeight-e.clientHeight-e.scrollTop<2")
    ordered.close()
