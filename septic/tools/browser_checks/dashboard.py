"""Simulator navigation, visitor views and station layout."""

from tools.browser_checks.common import get, post, wait_for, click_button
import json
from targets.simulator.distribution import read_version


# Reach each service page through its simulated router.
def router_navigation(bases, page):
    for base in bases:
        page.goto(base)
        page.get_by_role("button", name="Sign In to Simulated Router").click()
        page.get_by_role("link", name="Router Apps").click()
        page.get_by_role("link", name="Septic Monitor", exact=True).click()
        assert page.url == base + "/admin"


# A Wi-Fi outage leaves the cellular path available even on a narrow station.
def station_radios(browser, bases):
    station = browser.new_page(viewport={"width": 480, "height": 650})
    station.goto(bases[0] + "/station?embedded=1")
    station.locator("#local-wifi").wait_for()
    before_cell = get(bases[0], "/api/simulation")["cellular_available"]
    station.locator("#local-wifi").click()
    station.wait_for_function("document.querySelector('#local-wifi').classList.contains('faulted')")
    offline = get(bases[0], "/api/simulation")
    assert not offline["wifi_available"] and offline["cellular_available"] == before_cell
    station.locator("#local-wifi").click()
    station.wait_for_function(
        "!document.querySelector('#local-wifi').classList.contains('faulted')"
    )
    station.close()


# Distinguish explicit visitor refreshes from unnecessary background requests.
def visitor_requests(browser, bases):
    visitor = browser.new_page(viewport={"width": 390, "height": 844})
    visitor.goto(bases[0] + "/wifi")
    # Repeated selections and refresh must fetch again, rather than await a poll.
    requests = []
    visitor.on(
        "request",
        lambda request: (
            requests.append(request.url) if request.url.endswith("/api/visitor") else None
        ),
    )
    for button in ("System Status", "System Status", "Refresh"):
        with visitor.expect_response(bases[0] + "/api/visitor") as snapshot:
            with visitor.expect_request(bases[0] + "/api/status") as status_request:
                click_button(visitor, button)
        assert status_request.value.method == "POST"
        assert snapshot.value.ok
    click_button(visitor, "Health")
    visitor.get_by_role("heading", name="Health", exact=True).wait_for()
    click_button(visitor, "Settings")
    assert visitor.get_by_role("link", name="Station Role", exact=True).count() == 0
    assert visitor.get_by_role("link", name="Cellular Modem").get_attribute("href") == "/"
    visitor.get_by_role("link", name="Set up or replace this monitor", exact=True).click()
    visitor.get_by_role("button", name="Sign In to Simulated Monitor").wait_for()
    assert visitor.url.startswith(bases[0] + "/service?")
    visitor.get_by_role("button", name="Sign In to Simulated Monitor").click()
    visitor.wait_for_url(bases[0] + "/admin#setup")
    visitor.wait_for_function("currentSettings")
    assert visitor.locator("[title],svg title").count() == 0
    admin_requests = []
    visitor.on(
        "request",
        lambda request: (
            admin_requests.append(request.url) if request.url.endswith("/api/service") else None
        ),
    )
    visitor.evaluate("location.hash='identity'")
    visitor.locator("#site-name").wait_for(state="visible")
    visitor.wait_for_timeout(300)
    admin_requests.clear()
    visitor.locator("#site-name").fill("Preserved draft name")
    visitor.wait_for_timeout(3500)
    assert not admin_requests, admin_requests
    assert visitor.locator("#site-name").input_value() == "Preserved draft name"
    visitor.evaluate("location.hash='maintenance'")
    visitor.wait_for_timeout(300)
    visitor.get_by_text("Record Pump Switch Settings", exact=True).click()
    visitor.locator("#pump-mode-1").wait_for(state="visible")
    visitor.evaluate("window.pumpSelect=document.querySelector('#pump-mode-1')")
    count = len(admin_requests)
    visitor.wait_for_timeout(6500)
    assert len(admin_requests) > count
    assert visitor.evaluate("pumpSelect===document.querySelector('#pump-mode-1')")
    assert visitor.locator("#input-rows,#test-inputs,#test-panel").count() == 0
    visitor.goto(bases[0] + "/wifi")
    visitor.get_by_role("button", name="Subscriber List").click()
    visitor.get_by_text("Alice", exact=False).wait_for()
    assert visitor.locator("[title],svg title").count() == 0
    visitor.get_by_role("button", name="System Status").click()
    visitor.get_by_role("heading", name="Septic System Status").wait_for()
    count = len(requests)
    visitor.wait_for_timeout(4300)
    assert len(requests) > count
    # Static tasks issue an entry fetch, then stay quiet over multiple poll intervals.
    for task in ("Settings", "Subscriber List"):
        click_button(visitor, task)
        visitor.wait_for_timeout(300)
        count = len(requests)
        visitor.wait_for_timeout(4300)
        assert len(requests) == count, (task, requests[count:])
    visitor.get_by_role("button", name="System Status").click()
    visitor.get_by_role("heading", name="Septic System Status").wait_for()
    assert visitor.locator('nav[aria-label="Monitor tasks"] button').count() == 5
    visitor.get_by_role("button", name="Cellular Test").click()
    visitor.get_by_role("button", name="Test Link to Sand Filter").click()
    visitor.wait_for_function(
        "document.querySelector('#link-result').textContent.includes('Checking') || document.querySelector('#link-result').textContent.includes('checks passed')"
    )
    assert visitor.evaluate("document.documentElement.scrollWidth === innerWidth")
    visitor.goto(bases[1] + "/wifi")
    visitor.get_by_role("button", name="Cellular Test").wait_for()
    visitor.close()


# Open the exchange viewer and wait for usable controls in both station frames.
def open_workspace(bases, page):
    page.goto(bases[0] + "/simulator")
    page.wait_for_function("clockState?.physical")
    assert (
        page.locator("#distribution-version").inner_text().strip() == f"· Version {read_version()}"
    )
    assert page.locator("#exchange-toggle").get_attribute("aria-expanded") == "false"
    assert not page.locator("#exchange-frame").is_visible()
    page.locator("#exchange-toggle").click()
    assert page.locator("#exchange-toggle").get_attribute("aria-expanded") == "true"
    page.reload()
    page.wait_for_function("clockState?.physical")
    assert not page.locator("#exchange-frame").is_visible()
    page.locator("#exchange-toggle").click()
    assert page.locator("#show-water").is_checked()
    assert page.locator(".level-marker").count() == 2
    page.wait_for_function("document.querySelector('#peer-frame').src.includes('/station')")
    left = page.frame_locator("#local-frame")
    right = page.frame_locator("#peer-frame")
    exchange = page.frame_locator("#exchange-frame")
    left.locator("#high_water").wait_for()
    right.locator("#stop_float").wait_for()
    return left, right, exchange


# Clear only the local timeline, then observe fresh traffic from a real request.
def exchange_history(bases, left, exchange, errors):
    try:
        wait_for(lambda: exchange.locator("#timeline details.group").count() > 0)
    except AssertionError:
        print(
            "Browser errors:",
            errors,
            "Exchange notice:",
            exchange.locator("#notice").inner_text(),
            "Exchange API:",
            get(bases[0], "/api/exchanges"),
        )
        raise
    exchange.locator("#pause").click()
    exchange.locator("#clear").click()
    assert exchange.locator("#timeline").inner_text() == ""
    exchange.locator("#pause").click()
    # New exchanges appear after local-only clear.
    post(bases[0], "/api/sms/message", {"sender": "2065550101", "message": "PING"})
    wait_for(lambda: exchange.locator("#timeline details.group").count() > 0)
    left.locator("#faults-menu").click()
    assert left.get_by_role("menuitem", name="Low Storage", exact=True).is_visible()
    left.get_by_role("menuitem", name="No Faults", exact=True).click()


# Exact link frames and decoded fields remain a simulator-only inspection.
def wire_selection(page, exchange):
    groups = exchange.locator("#timeline details.group")
    group_key = groups.first.get_attribute("data-key")
    assert group_key
    group = exchange.locator(
        f"#timeline details.group[data-key={json.dumps(group_key, ensure_ascii=False)}]"
    )
    if group.get_attribute("open") is None:
        group.locator(":scope > summary").click()
    wire = group.locator("details.wire").first
    wire.locator("summary").click()
    assert wire.locator("summary").inner_text().startswith(("@", "SM2:"))
    assert "/160 characters" in wire.locator("..").inner_text()
    # Text selection remains attached to the same raw line across background refreshes.
    raw = wire.locator("summary")
    selected = raw.evaluate(
        "e=>{const r=document.createRange();r.setStart(e.firstChild,2);r.setEnd(e.firstChild,12);const s=getSelection();s.removeAllRanges();s.addRange(r);return s.toString()}"
    )
    page.wait_for_timeout(1300)
    assert raw.evaluate("()=>getSelection().toString()") == selected
    raw.evaluate("()=>getSelection().removeAllRanges()")
    wire.locator('table[aria-label="Decoded frame fields"] tr').first.click()
    assert wire.locator("mark").first.inner_text()
