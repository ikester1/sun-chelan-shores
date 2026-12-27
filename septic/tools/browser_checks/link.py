"""Link controls and ordering of in-flight requests."""

from tools.browser_checks.common import get, wait_for, root, reset_direction, reset_link


# Read the persisted conditions for one direction, independent of the current UI draft.
def conditions(base, number):
    return next(
        d["conditions"] for d in get(base, "/api/exchanges")["directions"] if d["number"] == number
    )


# Delay genuine reads and writes in the browser, without changing the paired backend.
def check_direction_request_order(view, base, groups):
    numbers = [group.get_attribute("data-number") for group in groups.all()]

    # Wait for the browser to finish writing a direction change.
    def idle(group):
        return group.evaluate("e=>!e.dataset.pending")

    # Compare every direction control with the expected reset state.
    def defaults_visible(group, blocked=False):
        return (
            group.locator(".link-direction").get_attribute("aria-pressed") == str(blocked).lower()
            and group.locator(".corrupt-button").get_attribute("aria-pressed") == "false"
            and group.locator(".part-delay").input_value() == "0"
            and group.locator(".message-percent").input_value() == "100"
        )

    # Give delayed callbacks their own direction and peer for each run.
    def check_direction(number):
        group = view.locator(f'fieldset[data-number="{number}"]')
        arrow = group.locator(".link-direction")
        # Capture an actual blocked read, then deliver it only after restoration is acknowledged.
        reset_direction(base, number, blocked=True)
        wait_for(lambda: defaults_visible(group, True))
        view.evaluate(
            """n=>{
   const original=window.__originalDirectionFetch=window.fetch.bind(window);
   window.__heldRead=null;window.__holdRead=true;
   window.fetch=async (...args)=>{
    const response=await original(...args);
    if(window.__holdRead&&args[0]==='/api/exchanges'){
     window.__holdRead=false;
     const conditions=(await response.clone().json()).directions.find(d=>d.number===n).conditions;
     await new Promise(resolve=>{window.__releaseRead=resolve;window.__heldRead=conditions});
    }
    return response;
   };
  }""",
            number,
        )
        view.wait_for_function("window.__heldRead!==null")
        assert view.evaluate("window.__heldRead.blocked") is True
        arrow.click()
        wait_for(lambda: idle(group) and conditions(base, number)["blocked"] is False)
        assert arrow.get_attribute("aria-pressed") == "false"
        view.evaluate(
            """n=>{
   const button=document.querySelector('fieldset[data-number="'+n+'"] .link-direction');
   window.__painted=[];
   window.__observeDirection=new MutationObserver(records=>{for(const r of records)window.__painted.push(button.getAttribute('aria-pressed'))});
   window.__observeDirection.observe(button,{attributes:true,attributeFilter:['aria-pressed']});
   window.__releaseRead();
  }""",
            number,
        )
        view.wait_for_function("!busy")
        assert arrow.get_attribute("aria-pressed") == "false"
        assert "true" not in view.evaluate("window.__painted")
        assert conditions(base, number)["blocked"] is False
        view.evaluate(
            "window.__observeDirection.disconnect();window.fetch=window.__originalDirectionFetch"
        )
        # Hold the first block before it reaches the server. New edits must queue, not race it.
        reset_direction(base, number)
        wait_for(lambda: defaults_visible(group))
        view.evaluate(
            """n=>{
   const original=window.__originalDirectionFetch;
   window.__heldWrite=null;window.__writes=[];window.__attempts=[];
   window.fetch=async (...args)=>{
    if(args[0]==='/api/simulation'&&args[1]?.method==='POST'){
     const value=JSON.parse(args[1].body);
     if(value.direction===n){
      window.__attempts.push(value);
      if(window.__attempts.length===1)await new Promise(resolve=>{window.__releaseWrite=resolve;window.__heldWrite=value});
      const response=await original(...args);
      window.__writes.push({requested:value,ack:await response.clone().json()});
      return response;
     }
    }
    return original(...args);
   };
  }""",
            number,
        )
        arrow.click()
        view.wait_for_function("window.__heldWrite!==null")
        assert arrow.get_attribute("aria-pressed") == "true"
        arrow.click()
        group.locator(".corrupt-button").click()
        for selector, value in ((".part-delay", 31), (".message-percent", 37)):
            group.locator(selector).evaluate(
                "(e,v)=>{e.value=v;e.dispatchEvent(new Event('input'));e.dispatchEvent(new Event('change'))}",
                value,
            )
        # The peer can change independently while this direction's write is held.
        other = next(n for n in numbers if n != number)
        other_group = view.locator(f'fieldset[data-number="{other}"]')
        reset_direction(base, other)
        wait_for(lambda: defaults_visible(other_group))
        other_group.locator(".link-direction").click()
        wait_for(lambda: idle(other_group) and conditions(base, other)["blocked"])
        assert view.evaluate("window.__attempts.length") == 1 and not idle(group)
        assert arrow.get_attribute("aria-pressed") == "false"
        # Read while the first POST is still held; that snapshot must also be rejected after all writes.
        view.wait_for_function("!busy")
        view.evaluate(
            """n=>{
   const previous=window.fetch;let capture=true;window.__heldDuringWrite=null;
   window.fetch=async (...args)=>{
    const response=await previous(...args);
    if(capture&&args[0]==='/api/exchanges'){
     capture=false;const conditions=(await response.clone().json()).directions.find(d=>d.number===n).conditions;
     await new Promise(resolve=>{window.__releaseDuringWrite=resolve;window.__heldDuringWrite=conditions});
    }
    return response;
   };
  }""",
            number,
        )
        view.wait_for_function("window.__heldDuringWrite!==null")
        view.evaluate("window.__releaseWrite()")
        view.wait_for_function("window.__writes.length===2")
        wait_for(lambda: idle(group))
        expected = {"blocked": False, "corrupt": True, "delay_seconds": 31, "percent": 37}
        assert conditions(base, number) == expected and conditions(base, other)["blocked"], (
            conditions(base, number),
            conditions(base, other),
            view.evaluate("window.__writes"),
        )
        writes = view.evaluate("window.__writes")
        assert writes[0]["ack"]["blocked"] is True and writes[1]["ack"] == expected
        view.evaluate("window.__releaseDuringWrite()")
        view.wait_for_function("!busy")
        assert arrow.get_attribute("aria-pressed") == "false"
        assert group.locator(".corrupt-button").get_attribute("aria-pressed") == "true"
        assert group.locator(".part-delay").input_value() == "31"
        assert group.locator(".message-percent").input_value() == "37"
        assert conditions(base, number) == expected
        view.evaluate("window.fetch=window.__originalDirectionFetch")
        reset_direction(base, number)
        reset_direction(base, other)
        wait_for(lambda: defaults_visible(group) and defaults_visible(other_group))

    for number in numbers:
        check_direction(number)
    # Failed writes in a paused view must not leave an unacknowledged indicator.
    group = groups.first
    number = group.get_attribute("data-number")
    arrow = group.locator(".link-direction")
    view.locator("#pause").click()
    view.wait_for_function("!busy")
    view.evaluate("""()=>{
  const original=window.__originalDirectionFetch;
  window.fetch=(...args)=>args[0]==='/api/simulation'?Promise.resolve(new Response(JSON.stringify({error:'Controlled rejection'}),{status:400})):original(...args);
 }""")
    arrow.click()
    wait_for(lambda: idle(group) and "Controlled rejection" in view.locator("#notice").inner_text())
    assert (
        arrow.get_attribute("aria-pressed") == "false" and not conditions(base, number)["blocked"]
    )
    view.evaluate("window.fetch=window.__originalDirectionFetch")
    arrow.click()
    wait_for(lambda: idle(group) and conditions(base, number)["blocked"])
    assert arrow.get_attribute("aria-pressed") == "true"
    arrow.click()
    wait_for(lambda: idle(group) and not conditions(base, number)["blocked"])
    view.locator("#pause").click()


# Verify real DOM controls, compact geometry and saved per-direction choices on private hosts.
def check_link_controls(browser, bases):
    view = browser.new_page(viewport={"width": 1000, "height": 400})
    errors = []
    view.on("pageerror", lambda error: errors.append(str(error)))
    view.goto(bases[0] + "/exchange?embedded=1")
    groups = view.locator("#directions fieldset")
    groups.first.wait_for()
    try:
        assert groups.count() == 2
        for group in groups.all():
            assert group.locator(".message-percent").input_value() == "100"
            assert group.locator(".part-delay").input_value() == "0"
            assert group.locator(".corrupt-button").get_attribute("aria-pressed") == "false"
            assert group.locator(".link-direction").get_attribute("aria-pressed") == "false"
        first = groups.first
        number = first.get_attribute("data-number")

        delay = first.locator(".part-delay")
        box = delay.bounding_box()
        view.mouse.click(box["x"] + box["width"] - 1, box["y"] + box["height"] / 2)
        wait_for(lambda: conditions(bases[0], number)["delay_seconds"] == 45)
        first.locator(".corrupt-button").click()
        wait_for(lambda: conditions(bases[0], number)["corrupt"])
        percent = first.locator(".message-percent")
        box = percent.bounding_box()
        view.mouse.click(box["x"] + 1, box["y"] + box["height"] / 2)
        wait_for(lambda: conditions(bases[0], number)["percent"] == 0)
        assert (
            conditions(bases[0], number)["delay_seconds"] == 45
            and conditions(bases[0], number)["corrupt"]
        )
        direction = first.locator(".link-direction")
        original = direction.bounding_box()
        direction.click()
        wait_for(
            lambda: (
                conditions(bases[0], number)["blocked"]
                and direction.get_attribute("aria-pressed") == "true"
            )
        )
        assert direction.bounding_box() == original
        assert (
            direction.evaluate("e=>getComputedStyle(e.querySelector('b'),'::after').content")
            == '"×"'
        )

        assert (
            conditions(bases[0], number)["delay_seconds"] == 45
            and conditions(bases[0], number)["corrupt"]
            and conditions(bases[0], number)["percent"] == 0
        )
        for width in (700, 1000, 1366):
            view.set_viewport_size({"width": width, "height": 400})
            for group in groups.all():
                assert group.bounding_box()["height"] <= 56.5, group.bounding_box()
                out = group.locator(".delay-output").bounding_box()
                button = group.locator(".corrupt-button").bounding_box()
                assert button["x"] - (out["x"] + out["width"]) >= 17.5, (out, button)
                assert abs(button["y"] - out["y"]) < 4, (out, button)
            assert (
                view.locator("#directions").evaluate("e=>parseFloat(getComputedStyle(e).gap)") >= 18
            )
        artifact = root / "build/browser-link-controls"
        artifact.mkdir(parents=True, exist_ok=True)
        view.locator("header").screenshot(path=str(artifact / "controls.png"))
        check_direction_request_order(view, bases[0], groups)
        assert not errors, errors
    finally:
        reset_link(bases[0])
        view.close()
