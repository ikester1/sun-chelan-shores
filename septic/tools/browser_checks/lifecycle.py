"""Panel resets, monitor replacement and pairing."""

from tools.browser_checks.backend import admin, enroll_owner, begin_pair, confirm_pair
from tools.browser_checks.common import get, post, wait_for, control, set_control, click_button


# Check panel defaults and persistent settings across a private backend restart.
def check_panel_reset(browser, bases, restart):
    with browser.new_context(viewport={"width": 1366, "height": 900}) as context:
        dashboard = context.new_page()
        stations = [context.new_page() for _ in bases]
        phone = context.new_page()

        # Capture the physical state before simulating equipment changes.
        def read_panel_baseline():
            physical = control(bases[0])["physical"]
            return {
                key: physical[key] for key in ("float_states", "motors", "panel_alarms", "sequence")
            }

        baseline = wait_for(read_panel_baseline)

        # Exercise both monitor settings and simulated physical faults before reset.
        def seed_overrides():
            for base in bases:
                admin(base, "pump_mode", pump=2, mode="off")
                post(base, "/api/simulation", {"breaker": "OFF"})
            faults = {
                prefix: {
                    "pump1_mode": "hand",
                    "pump2_mode": "off",
                    "alternator_mode": "B",
                    "floats": {"ro": False, "stop": True, "lead": True, "lag": True, "high": True},
                }
                for prefix in ("lake", "sand")
            }
            set_control(bases[0], {"faults": faults, "inflow_paused": True})

        # Verify the resulting settings from each station and its backend.
        def check_clean_panels():
            for page, base in zip(stations, bases):
                page.goto(base + "/station")
                wait_for(
                    lambda page=page: (
                        page.locator("[data-alternator=ALTERNATE]").get_attribute("aria-pressed")
                        == "true"
                    )
                )
                assert page.locator("[data-monitor-mode]").count() == 0
                assert all(
                    node.input_value() == "auto" for node in page.locator("select[data-mode]").all()
                )
                assert get(base)["settings"]["panel"]["pump_modes"] == {
                    "pump1": "auto",
                    "pump2": "auto",
                }
                assert get(base, "/api/simulation")["record"]["monitor_breaker"] == "ON"
            state = control(bases[0])
            assert state["faults"] == {} and not state.get("inflow_paused", False)
            assert read_panel_baseline() == baseline

        seed_overrides()
        dashboard.goto(bases[0] + "/simulator")
        dashboard.locator("#simulator-defaults").click()
        dashboard.locator("#state-reset").check()
        dashboard.locator("#state-apply").click()
        dashboard.locator("#state-dialog").wait_for(state="hidden")
        check_clean_panels()

        seed_overrides()
        restart()
        for base in bases:
            wait_for(lambda base=base: get(base).get("token"))
        check_clean_panels()
        phone.goto(bases[0] + "/phone?phone=%2B12065550101")
        phone.locator("#command").fill("STATUS")
        phone.locator("#send").click()
        phone.get_by_text("Everything looks good", exact=False).first.wait_for()
        assert not any(
            "Pump 2 is recorded as OFF." in item["message"]
            for item in get(bases[0], "/api/local-phone")["messages"]
        )


# Check station independence after returning a paired system to standalone use.
def check_reset_standalone(browser, bases):
    with browser.new_context(viewport={"width": 1366, "height": 900}) as context:
        dashboard, station, phone = [context.new_page() for _ in range(3)]
        assert get(bases[0])["status"]["station_link"]["active"]
        station.goto(bases[1] + "/station")
        click_button(station, "Remove monitor…")
        click_button(station, "Remove monitor")
        station.get_by_role("button", name="Install monitor…", exact=True).wait_for()
        assert get(bases[0])["status"]["station_link"]["active"]

        dashboard.goto(bases[0] + "/simulator")
        dashboard.locator("#simulator-defaults").click()
        dashboard.locator("#state-reset").check()
        dashboard.locator("#state-apply").click()
        dashboard.locator("#state-dialog").wait_for(state="hidden")
        assert not get(bases[1], "/api/simulation")["installed"]
        assert not get(bases[0])["status"].get("station_link", {}).get("configured")

        phone.goto(bases[0] + "/phone?phone=%2B12065550101")
        phone.locator("#command").fill("STATUS")
        phone.locator("#send").click()
        phone.get_by_text("Everything looks good", exact=False).first.wait_for()
        replies = get(bases[0], "/api/local-phone")["messages"]
        reply = next(
            item["message"] for item in replies if "Everything looks good" in item["message"]
        )
        assert reply == "Sun Chelan Shores - Lift Station\nNORMAL\n  Everything looks good."


# Exercise monitor removal, restart and recovery through the phone interface.
def check_monitor_lifecycle(browser, bases):
    with browser.new_context(viewport={"width": 1366, "height": 900}) as context:
        phone = context.new_page()
        phone.on("dialog", lambda dialog: dialog.accept())
        numbers = [get(base, "/api/local-phone")["station_number"] for base in bases]
        enroll_owner(bases[0])
        phone.goto(bases[0] + "/phone?phone=%2B12065550101")

        # Connect the selected phone destination to its service settings.
        def open_settings(number):
            phone.locator("#station-destination").select_option(number)
            phone.locator("#open-wifi").click()
            station = phone.frame_locator("#wifi-page")
            click_button(station, "Settings")
            station.get_by_role("link", name="Add or Remove Monitor", exact=True).click()
            sign_in = station.get_by_role("button", name="Sign In to Simulated Monitor", exact=True)
            # A signed-in replacement has no result text until its first setup action.
            heading = station.get_by_role("heading", name="Add or Remove Monitor", exact=True)
            wait_for(lambda: sign_in.is_visible() or heading.is_visible())
            if sign_in.is_visible():
                sign_in.click()
            heading.wait_for()
            return station

        new = open_settings(numbers[1])
        new.locator("#monitor-number").fill(numbers[0])
        new.get_by_text("Bench Checks", exact=True).click()
        click_button(new, "Send Test Text to This Monitor")
        wait_for(
            lambda: (
                "sent and received" in new.locator("#monitor-self-text-result").inner_text().lower()
            )
        )
        click_button(new, "Check Readiness")
        wait_for(
            lambda: "Two-way texting works" in new.locator("#monitor-setup-result").inner_text()
        )
        assert not get(bases[0])["status"].get("station_link", {}).get("active")
        # The readiness probe has a short per-source cooldown. Advance only the private clock.
        set_control(bases[0], {"rate": 60, "paused": False})
        phone.wait_for_timeout(500)
        click_button(new, "Connect")
        click_button(new, "Prepare Approval Text")
        wait_for(lambda: phone.locator("#station-destination").input_value() == numbers[0])
        wait_for(lambda: phone.locator("#command").input_value().startswith("MONITOR APPROVE "))
        approval = phone.locator("#command").input_value()
        rejection = post(
            bases[0], "/api/sms/message", {"sender": "2065550102", "message": approval}
        )
        assert "registered administrator" in rejection["message"]
        phone.locator("#send").click()
        for base in bases:
            wait_for(lambda base=base: get(base)["status"].get("station_link", {}).get("active"))
        phone.get_by_text(
            "Lift Station and Sand Filter monitors are connected.", exact=False
        ).first.wait_for()

        # Leave service mode through the phone controls.
        def return_to_messages():
            phone.locator("#open-wifi").click()
            phone.locator("#wifi-disconnect").click()

        # Recover silently from one bad copy, then exercise the standard removal/rejoin path.
        phone.locator("#open-wifi").click()
        new.get_by_text("Simulate Storage Damage", exact=True).click()
        click_button(new, "Damage One Key Copy")
        new.locator("#action-confirm").click()
        assert get(bases[1])["status"]["station_link"]["active"]
        click_button(new, "Damage Both Key Copies")
        new.locator("#action-confirm").click()
        wait_for(lambda: not get(bases[1])["status"].get("station_link", {}).get("active"))
        return_to_messages()
        phone.get_by_text(
            "Set up this monitor again on site and add it to the system.", exact=False
        ).first.wait_for()

        existing = open_settings(numbers[0])
        click_button(existing, "Remove Partner Monitor")
        existing.locator("#action-confirm").click()
        wait_for(
            lambda: (
                "erasure are unconfirmed" in existing.locator("#monitor-setup-result").inner_text()
            )
        )
        return_to_messages()
        new = open_settings(numbers[1])
        click_button(new, "Take This Monitor Out of Service")
        new.locator("#action-confirm").click()
        wait_for(
            lambda: (
                get(bases[1])["monitor_setup"]["out_of_service"]
                and get(bases[1])["subscriber_count"] == 0
            )
        )
        wait_for(
            lambda: "setup has been erased" in new.locator("#monitor-setup-result").inner_text()
        )
        assert get(bases[0])["subscriber_count"] == 1
        admin(bases[1], "lifecycle", operation="restart")
        assert get(bases[1])["monitor_setup"]["out_of_service"]
        assert (
            post(bases[1], "/api/sms/message", {"sender": "2065550101", "message": "STATUS"})[
                "message"
            ]
            == ""
        )
        return_to_messages()
        phone.locator("#station-destination").select_option(numbers[1])
        phone.locator("#open-wifi").click()
        new = phone.frame_locator("#wifi-page")
        new.locator("#begin-setup").click()
        sign_in = new.get_by_role("button", name="Sign In to Simulated Monitor", exact=True)
        wait_for(lambda: sign_in.is_visible() or new.locator("#choose-role").is_visible())
        if sign_in.is_visible():
            sign_in.click()
        click_button(new, "Sand Filter")
        new.locator("#action-confirm").click()
        new.locator("#monitor-number").fill(numbers[0])
        click_button(new, "Connect")
        click_button(new, "Prepare Approval Text")
        wait_for(lambda: phone.locator("#command").input_value().startswith("MONITOR APPROVE "))
        phone.locator("#send").click()
        for base in bases:
            wait_for(lambda base=base: get(base)["status"].get("station_link", {}).get("active"))
        assert get(bases[1])["subscriber_count"] == 1
        assert not get(bases[1])["monitor_setup"]["out_of_service"]

        return_to_messages()
        existing = open_settings(numbers[0])
        click_button(existing, "Remove Partner Monitor")
        existing.locator("#action-confirm").click()
        wait_for(
            lambda: (
                "Shutdown and erasure confirmed."
                in existing.locator("#monitor-setup-result").inner_text()
            )
        )
        assert get(bases[1])["monitor_setup"]["out_of_service"]
        assert get(bases[1])["subscriber_count"] == 0
        assert get(bases[0])["subscriber_count"] == 1


# Show the live exchange only when pairing, then retain the canceled operation for review.
def check_pairing_review(browser, bases):

    with browser.new_context(viewport={"width": 1366, "height": 900}) as context:
        page = context.new_page()
        page.goto(bases[0] + "/simulator")
        station = page.frame_locator("#local-frame")
        station.locator("#cell-counts").get_by_text("Phones", exact=False).wait_for()
        toggle = page.get_by_role("button", name="Messages Between Monitors")
        assert not toggle.is_visible()
        assert "Link" not in station.locator("#cell-counts").inner_text()
        for base, number, name in zip(bases, ("2065550101", "2065550102"), ("Alice", "Bob")):
            post(base, "/api/sms/message", {"sender": number, "message": "SUBSCRIBE " + name})
            wait_for(lambda base=base: get(base)["subscriber_count"] == 1)
        begin_pair(bases)
        toggle.wait_for()
        toggle.click()
        confirm_pair(bases)
        setup = context.new_page()
        setup.goto(bases[0] + "/service?next=pairing")
        click_button(setup, "Sign In to Simulated Monitor")
        click_button(setup, "Cancel Pairing")
        viewer = page.frame_locator("#exchange-frame")
        viewer.get_by_role("heading", name="Pairing canceled", exact=True).wait_for()
        viewer.locator("#timeline details").first.wait_for()
        assert viewer.locator("#directions").is_hidden()
        click_button(page, "Close pairing review")
        assert page.locator("#exchange-pane").is_hidden()
        wait_for(lambda: "Link" not in station.locator("#cell-counts").inner_text())
        with context.expect_page() as reopened:
            setup.get_by_role("link", name="View last pairing messages", exact=True).click()
        review = reopened.value
        review.get_by_role("heading", name="Pairing canceled", exact=True).wait_for()
        review.locator("#timeline details").first.wait_for()
        data = get(bases[0], "/api/pairing-review")
        assert len(data["groups"]) == 1 and any(
            step["decoded"].get("kind") == "pair_abort"
            for step in data["groups"][0]["steps"]
            if step["decoded"]
        )
        assert not get(bases[0], "/api/monitor-link")["available"]
