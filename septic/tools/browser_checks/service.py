"""Cellular diagnostics, service access and subscriber permissions."""

from tools.browser_checks.common import get, post, wait_for, click_button, root, reset_link
from pathlib import Path


# Send only to private simulator recipients and verify the two-way acknowledgment.
def check_cellular(browser, bases):
    with browser.new_context(viewport={"width": 375, "height": 812}) as context:
        page = context.new_page()
        page.goto(bases[0] + "/wifi#information")
        page.locator("#info").wait_for()
        assert not page.locator("#information #self-text").count()
        page.wait_for_function(
            "document.querySelector('#info').textContent.includes('Regular Pumping')"
        )
        assert "Approximate Pump Totals" not in page.locator("#info").inner_text()
        assert page.locator("#info").evaluate("node=>node.scrollHeight<=node.clientHeight+1")
        for title, reading in [
            ("Tank and Controller", "High Water alarm"),
            ("Storage and Pump Totals", "Starts:"),
            ("Software and Monitor", "Diagnostic readings age"),
            ("Input Readings", "Latest successful read"),
        ]:
            detail = page.locator("#diagnostic-details details").filter(has_text=title)
            detail.locator("summary").click()
            assert reading in detail.inner_text(), detail.inner_text()
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.screenshot(path=str(root / "build/health-activity.png"), full_page=True)
        page.get_by_role("button", name="Cellular Test").click()
        page.get_by_role("button", name="Test Link to Sand Filter").click()
        page.wait_for_function(
            "document.querySelector('#link-result').textContent.includes('checks passed')"
        )
        page.get_by_role("button", name="Test Loopback").click()
        page.wait_for_function(
            "document.querySelector('#self-text-result').textContent.includes('sent and received')"
        )
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.screenshot(path=str(root / "build/cellular.png"))
        assert page.locator("#subscriber-test").is_hidden()
        assert not page.get_by_text("Text Another Number").count()
        page.goto(bases[0] + "/service?next=plumber")
        page.locator("#sign-in").click()
        page.locator("#visit-day").wait_for()
        page.goto(bases[0] + "/wifi#link")
        for label, number in [("Text a Subscriber", "+12065550101")]:
            page.get_by_role("link", name=label, exact=True).click()
            page.locator("#test-subscriber").select_option(number)
            assert page.locator("#test-number").count() == 0
            page.get_by_role("heading", name=label, exact=True).wait_for()
            assert not any(t["recipient"] == number for t in get(bases[0])["communication_tests"])
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            page.locator("#sms-test").click()
            wait_for(
                lambda n=number: any(
                    t["recipient"] == n and t["state"] == "waiting"
                    for t in get(bases[0])["communication_tests"]
                )
            )
            post(bases[0], "/api/sms/message", {"sender": number, "message": "TEST"})
            wait_for(
                lambda n=number: any(
                    t["recipient"] == n and t["state"] == "complete"
                    for t in get(bases[0])["communication_tests"]
                )
            )
            page.locator("#return-monitor").click()
            page.locator("#self-text").wait_for()
        assert "+12065550199" not in get(bases[0])["subscribers"]


# Compare text and web through actual HTTP, then exercise station-bound service navigation.
def check_web_status(browser, bases):
    context = browser.new_context(viewport={"width": 393, "height": 852}, accept_downloads=True)
    view = context.new_page()
    errors = []
    starts = []
    view.on("pageerror", lambda error: errors.append(str(error)))
    view.on(
        "request",
        lambda request: starts.append(request.url) if request.url.endswith("/api/status") else None,
    )
    try:
        view.goto(bases[0] + "/wifi")
        view.wait_for_function(
            "document.querySelector('#status-text').textContent.includes('Everything looks good')"
        )
        assert len(starts) == 1, starts
        view.wait_for_timeout(4200)
        assert len(starts) == 1, starts
        click_button(view, "System Status")
        view.wait_for_timeout(600)
        assert len(starts) == 2, (starts, errors)
        click_button(view, "Refresh")
        view.wait_for_timeout(600)
        assert len(starts) == 3, (starts, errors)
        assert view.locator("[data-view=inputs],#float-tree,#float-readings").count() == 0
        view.goto(bases[0] + "/wifi#inputs")
        view.get_by_role("heading", name="Septic System Status", exact=True).wait_for()
        view.get_by_role("link", name="Download Guides", exact=True).click()
        for label, filename in (
            ("Download Monitor User Guide", "monitor_guide.pdf"),
            ("Download Monitor Installation & Service Guide", "monitor_service_guide.pdf"),
        ):
            with view.expect_download() as pending:
                view.get_by_role("link", name=label, exact=True).click()
            download = pending.value
            assert download.suggested_filename == filename
            assert Path(download.path()).read_bytes().startswith(b"%PDF-")
        assert view.url.endswith("#guides")
        click_button(view, "Settings")
        view.wait_for_function(
            "document.querySelector('#service-access').textContent.includes('Sign-In is required')"
        )
        view.get_by_role("link", name="Set up or replace this monitor", exact=True).click()
        click_button(view, "Sign In to Simulated Monitor")
        view.wait_for_url(bases[0] + "/admin#setup")
        view.wait_for_function("!!csrf")
        view.get_by_role("link", name="Return to Monitor", exact=True).click()
        click_button(view, "Settings")
        view.wait_for_function(
            "document.querySelector('#service-access').textContent==='Service access is signed in.'"
        )
        assert (view.request.get(bases[1] + "/api/access").json())["signed_in"] is False
        view.get_by_role("link", name="Set up or replace this monitor", exact=True).click()
        view.wait_for_url(bases[0] + "/admin#setup")
        # Setup can leave the previous healthy report in the hidden overview.
        # Wait for this navigation's own STATUS exchange before comparing the views.
        view.wait_for_function("!!csrf && !refreshing")
        with view.expect_response(
            lambda r: (
                r.url == bases[0] + "/api/service"
                and r.request.method == "POST"
                and r.request.post_data_json.get("action") == "visitor_status"
            )
        ) as requested:
            view.get_by_role("link", name="Current status", exact=True).click()
        assert requested.value.ok
        view.wait_for_function(
            "!refreshing && document.querySelector('#actual').textContent.includes('Everything looks good')"
        )
        service = view.locator("#actual").inner_text()
        public = get(bases[0], "/api/visitor")["status"]
        assert service == public, (service, public)
        phone = view.context.new_page()
        phone.set_viewport_size({"width": 450, "height": 970})
        try:
            phone.goto(bases[0] + "/phone?view=phone")
            phone.locator("#command").wait_for(state="visible")
            phone.wait_for_function('!document.querySelector("#command").disabled')
            phone.locator("#open-wifi").click()
            portal = phone.frame_locator("#wifi-page")
            portal.locator("#name").wait_for()
            click_button(portal, "Settings")
            portal.locator("#service-access").wait_for()
            phone.locator("#open-messages").click()
            old = phone.locator("#messages .bubble").evaluate_all(
                "nodes=>nodes.filter(n=>n.textContent.includes('Everything looks good')).length"
            )
            phone.locator("#command").fill("STATUS")
            phone.locator("#send").click()
            phone.wait_for_function(
                "count=>[...document.querySelectorAll('#messages .bubble')].filter(n=>n.textContent.includes('Everything looks good')).length>count",
                arg=old,
            )
        finally:
            phone.close()
        view.bring_to_front()
        wait_for(
            lambda: all(get(base)["status"]["station_link"]["pending"] == 0 for base in bases),
            timeout=20,
        )
        # Begin the outage only after the preceding request/reply transaction is complete.
        reset_link(bases[0], blocked=True)
        view.get_by_role("link", name="Return to Monitor", exact=True).click()
        view.wait_for_function(
            "document.querySelector('#status-text').textContent.includes('No reply to this STATUS request.')",
            timeout=45000,
        )
        text = view.locator("#status-text").inner_text()
        assert "Cellular link between the monitors is OK." not in text, text
        post(bases[0], "/api/sms/message", {"sender": "2065550101", "message": "STATUS"})
        wait_for(
            lambda: any(
                "No reply to this STATUS request." in m["message"]
                for m in get(bases[0], "/api/local-phone")["messages"]
            ),
            timeout=40,
        )
        assert not errors, errors
    finally:
        reset_link(bases[0])
        view.close()
        context.close()


# A long list must stay usable without switching identities on Cancel or Escape.
def check_phone_choices(view, base):
    for i in range(103, 131):
        post(
            base,
            "/api/sms/message",
            {"sender": f"2065550{i}", "message": f"SUBSCRIBE HomeownerWithLongName{i}"},
        )
    before = get(base, "/api/phone")["subscribers"]
    view.set_viewport_size({"width": 250, "height": 500})
    view.goto(base + "/phone?view=phone&phone=%2B12065550101")
    rows = view.locator("#phone-choices button")
    view.wait_for_function("document.querySelectorAll('#phone-choices button').length===30")
    for cancel in ("button", "escape"):
        view.locator("#show-controls").click()
        assert "Admin" in view.locator('#phone-choices [data-number="+12065550101"]').inner_text()
        assert view.locator("#phone-choices").evaluate("e=>e.scrollHeight>e.clientHeight")
        rows.last.click()
        assert view.locator("#own-number").inner_text() == "(206) 555-0101"
        if cancel == "button":
            view.locator("#cancel-phone").click()
        else:
            view.keyboard.press("Escape")
        assert not view.locator("#settings-dialog").is_visible()
        assert view.locator("#own-number").inner_text() == "(206) 555-0101"
    assert get(base, "/api/phone")["subscribers"] == before


# Review actual public/private subscriber views, retired download routes and permission consent.
def check_subscriber_review(browser, bases):
    context = browser.new_context(viewport={"width": 393, "height": 852}, accept_downloads=True)
    view = context.new_page()
    errors = []
    dialogs = []
    view.on("pageerror", lambda error: errors.append(str(error)))
    view.on("dialog", lambda dialog: (dialogs.append(dialog.message), dialog.dismiss()))
    alice = "+12065550101"
    bob = "+12065550102"
    artifacts = root / "build/browser-subscriber-review"
    artifacts.mkdir(parents=True, exist_ok=True)
    try:
        post(bases[0], "/api/sms/message", {"sender": bob, "message": "SUBSCRIBE Bob"})
        wait_for(lambda: bob in get(bases[0])["subscribers"])
        post(bases[0], "/api/sms/message", {"sender": bob, "message": "UPDATES OFF"})
        view.goto(bases[0] + "/wifi#subscribers")
        view.wait_for_function(
            "document.querySelector('#numbers').textContent.includes('🕒 Weekly updates')"
        )
        public = get(bases[0], "/api/visitor")["subscribers"]
        assert view.locator("#numbers").text_content() == public
        assert "🕒 Weekly updates" in public and "Administrators" in public and "🛡" not in public
        assert "Alice" in public and "Bob" in public
        assert view.locator("#numbers").evaluate("e=>getComputedStyle(e).whiteSpace") == "pre-wrap"
        assert view.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert not view.locator("#numbers").evaluate("e=>e.innerText.includes('555')")
        assert view.locator("#partner-phone").inner_text() == "(206) 555-0181"
        assert isinstance(public, str)
        assert view.request.get(bases[0] + "/api/backup/download").status == 404
        view.screenshot(path=str(artifacts / "public-subscribers.png"))
        view.get_by_role("link", name="View Phone Numbers — Service Sign-In", exact=True).click()
        click_button(view, "Sign In to Simulated Monitor")
        view.wait_for_url(bases[0] + "/admin#subscriptions")
        view.wait_for_function("!!csrf")
        view.wait_for_function(
            "document.querySelector('#subscriber-list').innerText.includes('555-0102')"
        )
        assert view.locator("#subscriber-list .phone-row").first.locator("span").count() == 3
        view.locator("#administrator-permissions").evaluate("e=>e.open=true")
        view.locator("#admin-number").select_option(bob)
        click_button(view, "Grant Administrator Permission")
        view.locator("#permission-dialog").wait_for(state="visible")
        assert "Bob" in view.locator("#permission-person").inner_text()
        view.screenshot(path=str(artifacts / "permission-confirmation.png"))
        view.locator("#permission-cancel").click()
        assert get(bases[0])["subscribers"][bob]["administrator"] is False
        click_button(view, "Grant Administrator Permission")
        view.locator("#permission-confirm").click()
        view.locator("#permission-dialog").wait_for(state="hidden")
        assert get(bases[0])["subscribers"][bob]["administrator"] is True
        view.locator("#admin-number").select_option(bob)
        click_button(view, "Revoke Administrator Permission")
        view.locator("#permission-confirm").click()
        view.locator("#permission-dialog").wait_for(state="hidden")
        assert get(bases[0])["subscribers"][bob]["administrator"] is False
        view.locator("#admin-number").select_option(alice)
        click_button(view, "Revoke Administrator Permission")
        view.locator("#permission-confirm").click()
        view.locator("#permission-warning").wait_for(state="visible")
        assert get(bases[0])["subscribers"][alice]["administrator"] is True
        assert "site visit" in view.locator("#permission-warning").inner_text().lower()
        view.screenshot(path=str(artifacts / "last-administrator-warning.png"))
        view.locator("#permission-cancel").click()
        assert get(bases[0])["subscribers"][alice]["administrator"] is True
        click_button(view, "Revoke Administrator Permission")
        view.locator("#permission-confirm").click()
        view.locator("#permission-warning").wait_for(state="visible")
        click_button(view, "Revoke Last Administrator")
        view.locator("#permission-dialog").wait_for(state="hidden")
        assert get(bases[0])["subscribers"][alice]["administrator"] is False
        view.locator("#admin-number").select_option(alice)
        click_button(view, "Grant Administrator Permission")
        view.locator("#permission-confirm").click()
        view.locator("#permission-dialog").wait_for(state="hidden")
        assert get(bases[0])["subscribers"][alice]["administrator"] is True
        view.goto(bases[0] + "/admin#setup")
        view.locator("#configured").wait_for()
        assert view.locator("#setup-steps").is_hidden()
        assert view.get_by_role("link", name="Station and site").is_visible()
        view.goto(bases[0] + "/admin#plumber")
        view.locator("#visit-day").wait_for()
        assert view.locator("#setup-steps,#commissioning-enabled").count() == 0
        assert "5 AM to 8 PM" in view.locator("[data-page=plumber]").inner_text()
        assert view.request.get(bases[0] + "/api/backup/download").status == 404
        assert view.request.get(bases[1] + "/api/backup/download").status == 404
        assert (
            view.locator(
                "#role-dialog,#complete-backup-download,#serial-device,#input-mapping"
            ).count()
            == 0
        )
        view.screenshot(path=str(artifacts / "plumber-visit.png"))
        from datetime import datetime, timedelta, timezone

        now = view.request.get(bases[0] + "/api/service").json()["status"]["generated_at"]
        later = datetime.fromtimestamp(now, timezone.utc).date() + timedelta(days=8)
        view.locator("#visit-day").fill(later.isoformat())
        view.locator("#schedule-visit").click()
        view.wait_for_function(
            "document.getElementById('visit-summary').textContent.includes('Plumber visit recorded')"
        )
        wait_for(
            lambda: (
                get(bases[1])["visit"]["date"] == later.isoformat()
                and get(bases[0])["visit"]["confirmed"]
            )
        )
        # Cancel at the other station even though its subscriber list is read-only.
        second = context.new_page()
        second.goto(bases[1] + "/service?next=plumber")
        second.locator("#sign-in").click()
        second.locator("#cancel-visit").click()
        second.wait_for_function(
            "document.getElementById('visit-summary').textContent.includes('No plumber visit')"
        )
        assert second.locator("#cancel-visit").is_disabled()
        wait_for(lambda: not get(bases[0])["visit"]["date"] and get(bases[1])["visit"]["confirmed"])
        second.close()
        view.wait_for_function(
            "document.getElementById('visit-summary').textContent.includes('No plumber visit')"
        )
        assert view.locator("#cancel-visit").is_disabled()
        view.get_by_role("link", name="Maintenance", exact=True).click()
        view.get_by_role("heading", name="Maintenance", exact=True).wait_for()
        assert (
            view.locator("#pump-modes").is_visible()
            or view.get_by_text("Record Pump Switch Settings", exact=True).is_visible()
        )
        assert view.locator("footer a").count() == 0
        post(bases[0], "/api/sms/message", {"sender": alice, "message": "LIST"})
        wait_for(
            lambda: any(
                "🕒 Weekly updates" in m["message"]
                for m in get(bases[0], "/api/local-phone")["messages"]
            )
        )
        check_phone_choices(view, bases[0])
        assert not dialogs, dialogs
        assert not errors, errors
    finally:
        context.close()
