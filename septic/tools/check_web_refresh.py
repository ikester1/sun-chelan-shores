#!/usr/bin/env python3
"""Isolated browser checks for visible-task polling; no running monitor is contacted."""

import json
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.web_pages import render_page


# Exercise actual page JavaScript against an in-memory API and parent app container.
def main():
    state = {
        "name": "Harbor Transfer",
        "site_name": "Harbor Association",
        "mode": "NORMAL",
        "status": "System operating normally.",
        "information": "Monitor information",
        "diagnostics": [],
        "partner_name": "Sand Filter",
        "partner_configured": True,
        "partner_check_available": True,
        "subscribers": "",
        "checking": False,
        "link_result": "",
    }
    calls = []
    source = render_page(ROOT / "core/web/visitor.html")

    # Serve only local test fixtures; reject any unplanned request.
    def route(request):
        path = request.request.url.split("example.test", 1)[-1]
        if path == "/":
            request.fulfill(
                content_type="text/html",
                body='<body style="margin:0"><iframe id="screen" src="/wifi" style="width:100%;height:100vh;border:0"></iframe>',
            )
        elif path == "/wifi":
            request.fulfill(content_type="text/html", body=source)
        elif path == "/api/status":
            request.fulfill(json={"message": "Checking status"})
        elif path == "/api/visitor":
            calls.append(request.request.method)
            if request.request.method == "POST":
                state["checking"] = True
                request.fulfill(json={"message": "Checking text message link…"})
            else:
                request.fulfill(content_type="application/json", body=json.dumps(state))
        else:
            request.abort()

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 393, "height": 852})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.route("**/*", route)
        page.goto("http://example.test/")
        frame = page.frame_locator("#screen")
        frame.get_by_role("heading", name="Septic System Status").wait_for()
        assert frame.locator("[data-view=inputs],#float-tree,#float-readings").count() == 0
        frame.get_by_text("Harbor Transfer", exact=True).wait_for()
        assert frame.locator("#name").inner_text() == "Harbor Transfer"
        assert frame.locator("#station-identity").inner_text() == "Harbor Association"
        assert frame.locator("span.eyebrow").inner_text() == "Local Wi-Fi"
        assert frame.locator("html").evaluate("()=>document.title") == "Harbor Transfer"
        state.update(name="Cedar & Ridge <Monitor>", site_name="")
        page.wait_for_timeout(2200)
        assert frame.locator("#name").inner_text() == "Cedar & Ridge <Monitor>"
        assert frame.locator("#station-identity").inner_text() == ""
        assert frame.locator("html").evaluate("()=>document.title") == "Cedar & Ridge <Monitor>"
        assert frame.locator("#name > *").count() == 0
        state["status"] = "New status observation"
        page.wait_for_timeout(2200)
        assert frame.locator("#status-text").inner_text() == "New status observation"
        assert frame.locator("[title],svg title").count() == 0
        page.wait_for_timeout(200)
        count = len(calls)
        page.evaluate(
            "document.getElementById('screen').contentWindow.postMessage({type:'monitor-web-visible',visible:false},'*')"
        )
        page.wait_for_timeout(4300)
        assert len(calls) == count, "Hidden app continued polling"
        page.evaluate(
            "document.getElementById('screen').contentWindow.postMessage({type:'monitor-web-visible',visible:true},'*')"
        )
        page.wait_for_timeout(2300)
        assert len(calls) > count, "Visible status failed to resume"
        frame.get_by_role("button", name="Cellular Test").click()
        page.wait_for_timeout(200)
        count = len(calls)
        page.wait_for_timeout(2300)
        # Refresh local state for changing partner availability without sending a test.
        assert calls[count:] and set(calls[count:]) == {"GET"} and "POST" not in calls
        frame.get_by_role("button", name="Test Link to Sand Filter").click()
        page.wait_for_timeout(200)
        count = len(calls)
        page.wait_for_timeout(2300)
        assert calls.count("POST") == 1 and "GET" in calls[count:], (
            "Active test must be polled without resending"
        )
        state.update(checking=False, link_result="Link checks passed")
        page.wait_for_timeout(2300)
        assert frame.locator("#link-result").text_content() == "Link checks passed"
        count = len(calls)
        page.wait_for_timeout(4300)
        assert calls.count("POST") == 1 and set(calls[count:]) == {"GET"}, (
            "Completed test was sent again"
        )
        assert frame.locator("#fetch-state").count() == 0
        assert not errors, errors
        browser.close()
    print(
        "PASS: hidden-app suspension, visible resumption, live Cellular Test results without extra probes, no Updated indicator"
    )


if __name__ == "__main__":
    main()
