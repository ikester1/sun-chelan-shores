"""Tour navigation, phone handoff and simulator dialogs."""

from tools.browser_checks.common import get, post, wait_for, control, click_button


# Confirm that leaving during preparation or playback opens no phone.
def check_early_exit(preview, base):
    # Leave during initial preparation, and during a story request, without a virtual phone handoff.
    for advance in (False, True):
        if advance:
            preview.locator("#next").click()
        assert preview.get_by_role("button", name="Exit tour", exact=True).is_enabled()
        pages_before = len(preview.context.pages)
        click_button(preview, "Exit tour")
        preview.wait_for_url(base + "/simulator")
        preview.locator("#water-view").wait_for(state="visible")
        assert not get(base, "/api/introduction")["active"]
        assert control(base)["rate"] == 0
        assert len(preview.context.pages) == pages_before
        preview.goto(base + "/welcome")


# Exercise scripted playback and interactive texting while a full simulator tab stays open.
def check_homeowner_preview(browser, bases):
    base = bases[0]
    dashboard = browser.new_page()
    preview = browser.new_page(viewport={"width": 393, "height": 850})
    errors = []
    for page in (dashboard, preview):
        page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        dashboard.goto(base + "/simulator")
        preview.goto(base + "/welcome")
        preview.wait_for_function(
            "document.querySelector('.overview').complete&&document.querySelector('.overview').naturalWidth>0"
        )
        check_early_exit(preview, base)
        for width, height in ((1280, 800), (393, 850), (320, 850)):
            preview.set_viewport_size({"width": width, "height": height})
            assert preview.evaluate("document.documentElement.scrollWidth<=innerWidth")
            preview.screenshot(path=f"/tmp/septic-preview-discover-{width}.png")
            assert preview.evaluate("document.documentElement.scrollHeight<=innerHeight+2"), (
                width,
                height,
                preview.evaluate(
                    "Object.fromEntries(['header','main','#discover','.discover-head','.discover-grid','.intro-copy','footer'].map(s=>[s,document.querySelector(s).getBoundingClientRect().height]))"
                ),
            )
            assert preview.locator(".overview").evaluate(
                "e=>getComputedStyle(e).objectFit==='contain'"
            )
            assert preview.locator(".intro-copy").is_visible()
            assert "1 / 4" in preview.locator("#steps").inner_text()
            assert preview.locator("#next").is_visible()
            assert preview.get_by_role("button", name="Exit tour", exact=True).is_visible()
            assert preview.locator("#skip").count() == 0
        dashboard.locator("#preview-in-use").wait_for(state="visible")
        assert not dashboard.locator("#water-view").is_visible()
        assert preview.locator("#next").inner_text() == "Next: Before the trip →"
        preview.locator("#next").click()
        preview.wait_for_function(
            "document.querySelector('#play-msgs').innerText.includes('Weekly Update')&&!document.querySelector('#next').disabled"
        )
        assert "2 / 4" in preview.locator("#steps").inner_text()
        assert preview.locator("#experience-title").inner_text() == "Before you head to the lake"
        assert preview.locator("#compose input").is_disabled()
        assert preview.locator("#compose button").is_visible()
        assert preview.locator("#discover").is_hidden()
        assert preview.locator("#next").is_enabled()
        assert preview.locator("#next").inner_text() == "Continue →"
        assert "This Wednesday check-in is automatic." in preview.locator("#meaning").inner_text()
        assert preview.locator("#beats,#replay,#homes,#continue-story").count() == 0
        assert preview.get_by_role("button", name="Exit tour", exact=True).is_enabled()
        assert preview.locator("#skip").count() == 0
        before = get(base, "/api/introduction")["preview"]
        preview.wait_for_timeout(7500)
        after = get(base, "/api/introduction")["preview"]
        assert (before["wall"], before["scenario"]["moment"]) == (
            after["wall"],
            after["scenario"]["moment"],
        )
        preview.locator("#next").click()
        preview.get_by_role("button", name="Send STATUS →", exact=True).wait_for(timeout=60000)
        assert preview.locator("#cmd").is_enabled()
        assert "conditions are unknown" in preview.locator("#meaning").inner_text()
        # A failed early submission keeps its draft and does not invent an outgoing bubble.
        preview.route(
            "**/api/introduction",
            lambda route: (
                route.fulfill(status=503, json={"error": "test"})
                if route.request.method == "POST"
                else route.continue_()
            ),
        )
        preview.locator("#cmd").fill("status")
        preview.locator("#cmd").press("Enter")
        preview.locator("#text-error").wait_for(state="visible")
        assert preview.locator("#cmd").input_value() == "status"
        assert not preview.locator("#play-msgs .bubble.out").count()
        preview.unroute("**/api/introduction")
        preview.locator("#cmd").press("Enter")
        preview.locator("#play-msgs .bubble.out").get_by_text("STATUS", exact=False).wait_for(
            timeout=40000
        )
        preview.wait_for_function(
            "[...document.querySelectorAll('#play-msgs .bubble')].filter(b=>b.textContent.includes('Everything looks good')).length===2"
        )
        preview.wait_for_function(
            "document.querySelector('#progress').textContent.startsWith('Example finished')"
        )
        assert "Wed 10:00 AM" in preview.locator("#play-msgs").inner_text()
        assert "Fri 3:00 PM" in preview.locator("#play-msgs").inner_text()
        assert "Sand Filter" not in preview.locator("#play-msgs").inner_text()
        assert preview.locator("#cmd").input_value() == ""
        assert preview.locator("#play-msgs .bubble.out").count() == 1
        assert "faults can stay hidden" in preview.locator("#meaning").inner_text()
        assert "Lift Station only" in preview.locator(".coverage").inner_text()
        assert preview.locator("#cmd").is_enabled()
        assert not preview.locator("#meaning dt").count()
        preview.screenshot(path="/tmp/septic-preview-watch-mobile.png")
        preview.set_viewport_size({"width": 1280, "height": 800})
        preview.screenshot(path="/tmp/septic-preview-watch-desktop.png")
        assert preview.evaluate("document.documentElement.scrollHeight<=innerHeight+2")
        # Explanation, phone and tank read left to right in the desktop presentation.
        assert (
            preview.locator("#meaning-panel").bounding_box()["x"]
            < preview.locator(".phone").bounding_box()["x"]
            < preview.locator("#strip").bounding_box()["x"]
        )
        preview.locator("#next").click()
        preview.wait_for_function("document.querySelector('#steps').innerText.includes('3 / 4')")
        assert (
            preview.locator("#experience-title").inner_text() == "A problem develops Friday evening"
        )
        preview.wait_for_function("document.querySelector('#actor').innerText.includes('Morgan')")
        preview.wait_for_function(
            "document.querySelector('#next').innerText==='Continue →'&&!document.querySelector('#next').disabled",
            timeout=90000,
        )
        preview.locator("#next").click()
        preview.wait_for_function(
            "document.querySelector('#play-msgs').innerText.includes('still high')&&!document.querySelector('#next').disabled",
            timeout=90000,
        )
        preview.locator(".phone").evaluate("e=>window.previewPhone=e")
        assert preview.locator("#next").is_enabled()
        assert "Morgan calls the plumber" in preview.locator("#meaning-panel").inner_text()
        # Follow the displayed step so a server update cannot race the next click.
        advance = preview.locator("#next")
        for _ in range(20):
            if advance.inner_text() == "Benefits →":
                break
            moment = int(advance.get_attribute("data-moment"))
            advance.click()
            preview.wait_for_function(
                "m=>Number(document.querySelector('#next').dataset.moment)>m&&!document.querySelector('#next').disabled",
                arg=moment,
                timeout=120000,
            )
        scenario = get(base, "/api/introduction")["preview"]["scenario"]
        keys = [beat["key"] for beat in scenario["beats"]]
        assert keys.count("recovery:lower") == 1 and "recovery:near_normal" not in keys
        shutoff = next(beat for beat in scenario["beats"] if beat["key"] == "fresh_water:off")
        assert "installation and testing are still pending" in shutoff["narration"]
        assert "well restart" in preview.locator("#meaning").inner_text()
        assert preview.get_by_role("button", name="Exit tour", exact=True).is_visible()
        assert "3 / 4" in preview.locator("#steps").inner_text()
        assert preview.locator(".phone").evaluate("e=>e===window.previewPhone")
        assert get(base, "/api/introduction")["preview"]["scenario"]["state"] == "complete"
        assert preview.locator("[data-cmd]").count() == 1
        preview.route(
            "**/api/introduction",
            lambda route: (
                route.fulfill(status=503, json={"error": "test"})
                if route.request.method == "POST"
                else route.continue_()
            ),
        )
        preview.locator("#cmd").fill("HELP")
        preview.locator("#cmd").press("Enter")
        preview.locator("#text-error").wait_for(state="visible")
        assert preview.locator("#cmd").input_value() == "HELP"
        assert not preview.locator("#try-msgs .bubble").count()
        preview.unroute("**/api/introduction")
        preview.locator("[data-cmd=STATUS]").click()
        preview.wait_for_function("document.querySelector('#try-msgs .bubble.in')")
        assert (
            preview.locator("#text-error").is_hidden()
            and preview.locator("#cmd").input_value() == "HELP"
        )
        preview.screenshot(path="/tmp/septic-preview-try.png")
        assert preview.locator("#next").inner_text() == "Benefits →"
        preview.locator("#next").click()
        assert "4 / 4" in preview.locator("#steps").inner_text()
        assert preview.locator("#worth").is_visible()
        assert preview.get_by_role("button", name="Exit tour", exact=True).is_visible()
        preview.screenshot(path="/tmp/septic-preview-benefits.png")
        assert preview.get_by_text("Imagine adding a Sand Filter Monitor…").is_visible()
        assert preview.locator("[data-explore]").count() == 1
        assert (
            "model of our actual tanks, pumps and controls"
            in preview.locator(".explore").inner_text()
        )
        preview.locator("#back").click()
        assert "STATUS" in preview.locator("#try-msgs").inner_text()
        assert "3 / 4" in preview.locator("#steps").inner_text()
        assert preview.locator(".phone").evaluate("e=>e===window.previewPhone")
        assert "HANDLING" not in preview.locator("#play-msgs").inner_text()
        preview.locator("#next").click()
        dashboard.reload()
        dashboard.locator("#preview-in-use").wait_for(state="visible")
        assert get(base, "/api/introduction")["preview"]["scenario"]["state"] == "complete"
        # A tab loaded before the upgrade may still send the old automatic leave request.
        assert (
            dashboard.evaluate("""async()=> (await fetch('/api/introduction',{method:'POST',
   headers:{'Content-Type':'application/json'},body:JSON.stringify({action:'leave',automatic:false})})).status""")
            == 400
        )
        dashboard.once("dialog", lambda dialog: dialog.accept())
        dashboard.locator("#preview-return").click()
        dashboard.locator("#preview-in-use").wait_for(state="hidden")
        preview.locator("#ended").wait_for(state="visible")
        assert get(base, "/api/introduction")["phase"] == "idle"
        # Four equipment highlights end at the exploration invitation; exit remains available.
        post(base, "/api/introduction", {"action": "start"})
        dashboard.goto(base + "/simulator?tour=1")
        for step in range(1, 5):
            dashboard.wait_for_function(
                f"document.querySelector('#intro-step').innerText==='Step {step + 4} of 8'"
            )
            assert dashboard.get_by_role("button", name="Exit tour", exact=True).is_visible()
            dashboard.get_by_role("button", name="Next →", exact=True).click(timeout=60000)
        dashboard.get_by_role("button", name="Start exploring →", exact=True).wait_for(
            timeout=60000
        )
        assert dashboard.locator("#intro-step").is_hidden()
        assert dashboard.get_by_role("button", name="Exit tour", exact=True).is_visible()
        assert (
            "Click equipment and move switches" in dashboard.locator("#intro-bullets").inner_text()
        )
        dashboard.screenshot(path="/tmp/septic-preview-tour-exit.png")
        pages_before = len(dashboard.context.pages)
        click_button(dashboard, "Exit tour")
        dashboard.locator("#intro-card").wait_for(state="hidden")
        assert not get(base, "/api/introduction")["active"]
        assert control(base)["rate"] == 0
        assert len(dashboard.context.pages) == pages_before
        # Finishing intentionally still performs the original phone handoff.
        post(base, "/api/introduction", {"action": "start"})
        dashboard.goto(base + "/simulator?tour=1")
        for step in range(5, 9):
            dashboard.wait_for_function(
                f"document.querySelector('#intro-step').innerText==='Step {step} of 8'"
            )
            dashboard.get_by_role("button", name="Next →", exact=True).click(timeout=60000)
        dashboard.get_by_role("button", name="Start exploring →", exact=True).wait_for(
            timeout=60000
        )
        with dashboard.expect_popup() as opened:
            click_button(dashboard, "Start exploring →")
        opened.value.close()
        dashboard.wait_for_function("clockState?.introduction?.phase==='idle'")
        assert dashboard.locator("#water-view").is_visible()
        click_button(dashboard, "Guides")
        assert dashboard.locator("#simulator-guides .guide-card[href]").count() == 7
        assert dashboard.get_by_text("Service and installation").is_visible()
        for card in dashboard.locator("#simulator-guides .guide-card[href]").all():
            assert card.get_attribute("target") == "_blank"
            response = dashboard.request.get(base + card.get_attribute("href"))
            assert (
                response.ok
                and response.headers["content-type"] == "application/pdf"
                and response.headers["content-disposition"].startswith("inline;")
            )
        assert dashboard.locator("#simulator-guides .download-label").count() == 0
        dashboard.screenshot(path="/tmp/septic-preview-guides.png")
        dashboard.locator("#close-guides").click()
        assert not errors, errors
    finally:
        preview.close()
        dashboard.close()
        state = get(base, "/api/introduction")
        if state["active"]:
            post(base, "/api/introduction", {"action": "leave", "episode": state["episode"]})


# Verify all simulator dialog surfaces share styling and the seven guide links work.
def check_simulator_dialogs(browser, bases):
    with browser.new_context(viewport={"width": 1366, "height": 900}) as context:
        page = context.new_page()
        page.goto(bases[0] + "/simulator")
        wait_for(lambda: page.locator("#water-view").is_visible())
        styles = []

        # Compare the actual computed surface and header across independently loaded pages.
        def inspect(view, selector, label):
            dialog = view.locator(selector)
            dialog.wait_for(state="visible")
            styles.append(
                dialog.evaluate(
                    """e=>{const s=getComputedStyle(e),h=getComputedStyle(e.querySelector('.config-heading,.guides-head,.dialog-head'));return [s.backgroundImage,s.borderRadius,s.boxShadow,h.backgroundImage]}"""
                )
            )
            assert "linear-gradient" in styles[-1][0] and "linear-gradient" in styles[-1][3]
            assert styles[-1] == styles[0], (label, styles[-1], styles[0])
            dialog.screenshot(path="/tmp/simulator-dialog-" + label + ".png")

        page.locator("#guides").click()
        inspect(page, "#simulator-guides", "guides")
        assert page.locator("#simulator-guides .guide-card[href]").count() == 7
        assert page.locator("#simulator-guides .doc-icon").count() == 0
        for card in page.locator("#simulator-guides a").all():
            response = page.request.get(bases[0] + card.get_attribute("href"))
            assert response.ok and response.headers["content-type"] == "application/pdf"
            assert response.headers["content-disposition"].startswith("inline;")
        assert page.locator("#guides-tour").is_visible()
        page.locator("#close-guides").click()
        page.locator("#simulator-defaults").click()
        inspect(page, "#state-dialog", "reset")
        assert page.locator("#state-apply").is_disabled()
        page.locator("#state-water").check()
        assert page.locator("#state-apply").is_enabled()
        page.locator("#state-cancel").click()
        page.locator("#system-configuration").click()
        inspect(page, "#system-dialog", "config")
        page.locator('#system-fields details[data-group="Lift Station"] summary').click()
        page.locator('[data-pump="lake_curve"]').click()
        inspect(page, "#pump-dialog", "pump")
        page.locator("#pump-close").click()
        page.locator("#system-cancel").click()
        phone = context.new_page()
        phone.set_viewport_size({"width": 400, "height": 800})
        phone.goto(bases[0] + "/phone?phone=%2B12065550101")
        phone.locator("#show-controls").click()
        inspect(phone, "#settings-dialog", "phone")
        phone.locator("#cancel-phone").click()
        station = context.new_page()
        station.goto(bases[0] + "/station")
        click_button(station, "Remove monitor…")
        assert station.get_by_role("button", name="Remove monitor", exact=True).is_visible()
        inspect(station, "#installation-dialog", "installation")
        assert station.locator("#installation-dialog").bounding_box()["width"] <= 370
        station.keyboard.press("Escape")
        # The existing tour remains accessible without opening an unrelated browser window.
        page.locator("#guides").click()
        page.locator("#guides-tour").click()
        page.wait_for_url("**/simulator?tour=1")
        page.locator("#intro-card").wait_for(state="visible")
