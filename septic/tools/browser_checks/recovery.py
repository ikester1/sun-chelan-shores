"""Monitor reboot and watchdog recovery."""

from tools.browser_checks.backend import enroll_owner
from tools.browser_checks.common import get, post, wait_for, control, set_control, root


# Exercise the actual SMS/host/UI path without running unrelated browser scenarios.
def check_reboot_indicator(browser, bases):
    view = browser.new_page(viewport={"width": 700, "height": 650})
    errors = []
    view.on("pageerror", lambda error: errors.append(str(error)))
    previous = control(bases[0])
    try:
        enroll_owner(bases[0], "RebootCheck")
        wait_for(lambda: get(bases[1])["subscribers"].get("+12065550101", {}).get("administrator"))
        for index, base in enumerate(bases):
            set_control(bases[0], {"paused": True})
            view.goto(base + "/station")
            view.wait_for_function("Number.isFinite(lifecycle.started_at)")
            reset = view.locator("#monitor-reset")
            original_box = reset.bounding_box()
            assert not reset.evaluate("e=>e.classList.contains('ready')")
            other_start = get(bases[1 - index], "/api/simulation")["lifecycle"]["started_at"]
            seen = {m["id"] for m in get(base, "/api/local-phone")["messages"]}
            post(base, "/api/sms/message", {"sender": "2065550101", "message": "REBOOT"})
            import re

            code = wait_for(
                lambda base=base, seen=seen: next(
                    (
                        m.group(1)
                        for text in get(base, "/api/local-phone")["messages"]
                        if text["id"] not in seen
                        and (m := re.search(r"\bREBOOT CONFIRM (\d{6})", text["message"]))
                    ),
                    None,
                )
            )
            post(
                base,
                "/api/sms/message",
                {"sender": "2065550101", "message": "REBOOT CONFIRM " + code},
            )
            view.wait_for_function(
                "document.querySelector('#monitor-reset').classList.contains('booting')"
            )
            assert reset.is_disabled() and reset.get_attribute("aria-busy") == "true"
            assert reset.evaluate("e=>getComputedStyle(e).opacity") == "1"
            assert "simulator time" in reset.get_attribute("title")
            assert reset.evaluate("e=>getComputedStyle(e).animationName") == "reset-pulse"
            assert (
                view.locator("#monitor-reset .reset-arrow").evaluate(
                    "e=>getComputedStyle(e).animationName"
                )
                == "boot-spin"
            )
            view.emulate_media(reduced_motion="reduce")
            assert reset.evaluate("e=>getComputedStyle(e).animationName") == "none"
            view.emulate_media(reduced_motion="no-preference")
            view.wait_for_timeout(600)
            assert get(base, "/api/simulation")["lifecycle"]["rebooting"]
            if index == 0:
                artifact = root / "build/browser-reboot"
                artifact.mkdir(parents=True, exist_ok=True)
                view.locator("section.toolbar").screenshot(path=str(artifact / "rebooting.png"))
            set_control(bases[0], {"rate": 60, "paused": False})
            view.wait_for_function(
                "document.querySelector('#monitor-reset').classList.contains('ready')"
            )
            assert reset.get_attribute("aria-label") == "Monitor restarted"
            assert reset.get_attribute("aria-busy") == "false" and not reset.is_disabled()
            box = reset.bounding_box()
            assert all(abs(box[key] - original_box[key]) < 1 for key in ("width", "height"))
            if index == 0:
                view.locator("section.toolbar").screenshot(path=str(artifact / "ready.png"))
            assert (
                get(bases[1 - index], "/api/simulation")["lifecycle"]["started_at"] == other_start
            )
            set_control(bases[0], {"paused": True})
            view.wait_for_function(
                "!document.querySelector('#monitor-reset').classList.contains('ready')",
                timeout=5000,
            )
        # The held reset remains releasable, then shares the same reboot indication.
        box = reset.bounding_box()
        view.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        view.mouse.down()
        wait_for(lambda: get(bases[1], "/api/simulation")["lifecycle"]["held"])
        assert not reset.is_disabled()
        view.mouse.up()
        view.wait_for_function(
            "document.querySelector('#monitor-reset').classList.contains('booting')"
        )
        set_control(bases[0], {"rate": 60, "paused": False})
        view.wait_for_function(
            "document.querySelector('#monitor-reset').classList.contains('ready')"
        )
        set_control(bases[0], {"paused": True})
        # At very high speed polling can miss the boot interval; the existing start identity still exposes completion.
        assert view.evaluate("""() => {
   lifecycle={...lifecycle,rebooting:false,started_at:lastMonitorStart+60};drawReset();
   return document.querySelector('#monitor-reset').classList.contains('ready');
  }""")
        assert not errors, errors
    except Exception:
        for base in bases:
            print(
                "Reboot diagnostic:",
                get(base, "/api/simulation"),
                get(base, "/api/phone")["messages"][-8:],
            )
        raise
    finally:
        set_control(
            bases[0],
            {"rate": previous["rate"] or 1, "paused": previous["rate"] == 0},
        )
        view.close()


# Verify both automatic watchdog outcomes through the actual compact station control.
def check_watchdog_fault(browser, bases):
    # Exercise both automatic recovery outcomes through the actual station fault menu.
    view = browser.new_page(viewport={"width": 700, "height": 650})
    errors = []
    view.on("pageerror", lambda error: errors.append(str(error)))
    base, peer = bases

    # Observe host recovery independently of the browser display.
    def lifecycle():
        return get(base, "/api/simulation")["lifecycle"]

    peer_start = get(peer, "/api/simulation")["lifecycle"]["started_at"]
    view.goto(base + "/station")
    view.wait_for_function("lifecycle.watchdog_available===true")
    menu = view.locator("#faults-menu")
    original = menu.bounding_box()
    artifact = root / "build/browser-watchdog"
    artifact.mkdir(parents=True, exist_ok=True)

    # Trigger a bounded stall through the simulator fault menu.
    def stall(kind, seconds):
        menu.click()
        if kind == "power_cycle":
            view.locator(".fault-menu").screenshot(path=str(artifact / "fault-menu.png"))
        view.get_by_role("menuitem", name="Software Stall (Watchdog)", exact=True).click()
        wait_for(
            lambda: lifecycle()["last_recovery_kind"] == kind and lifecycle()["watchdog_booting"]
        )
        assert lifecycle()["last_recovery"] == "monitoring loop stalled"
        assert lifecycle()["boot_seconds_remaining"] == seconds
        view.wait_for_function(
            f"document.querySelector('#faults-menu').textContent.includes('{seconds}s')"
        )
        view.locator("section.toolbar").screenshot(path=str(artifact / f"{kind}-boot.png"))
        assert get(peer, "/api/simulation")["lifecycle"]["started_at"] == peer_start
        view.wait_for_timeout(350)
        assert lifecycle()["boot_seconds_remaining"] == seconds
        set_control(base, {"rate": 60, "paused": False})
        wait_for(lambda: lifecycle()["watchdog_available"])
        set_control(base, {"paused": True})
        view.wait_for_function(
            "document.querySelector('#faults-menu').textContent.startsWith('Last:')"
        )
        assert all(abs(menu.bounding_box()[key] - original[key]) < 1 for key in ("width", "height"))
        assert menu.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
        view.locator("section.toolbar").screenshot(path=str(artifact / f"{kind}-complete.png"))

    try:
        stall("power_cycle", 70)
        assert "Last: Power cycle" in menu.inner_text()
        stall("monitor", 1)
        assert "App only" in menu.inner_text()
        assert "monitor-only restart" in menu.get_attribute("title")
        assert get(peer, "/api/simulation")["lifecycle"]["started_at"] == peer_start
        assert not errors, errors
    finally:
        view.close()
