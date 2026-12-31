"""Tank geometry, float bands and presentation."""

from tools.browser_checks.common import get, post, control, set_control, click_button, root
import json


# Check the visible colors and float-travel boundaries against the physical snapshot.
def check_float_bands(view, prefix):
    geometry = view.evaluate(
        """prefix=>{
  const p=clockState.physical,g=tankGeometry[prefix],depth=p[prefix+'_depth_inches'];
  const group=document.getElementById(prefix+'-zones'),band=group.querySelector('path'),bounds=band.getBBox();
  const tank=document.getElementById(prefix+'-tank'),radius=tank.rx.baseVal.value;
  const heights=['ro','stop','lag','high'].flatMap(name=>[p.float_falling_heights[prefix][name],p.float_heights[prefix][name]]);
  const offsets=[0,...[...new Set(heights)].sort((a,b)=>a-b).map(h=>
     (g.bottom-g.waterBottom+g.waterHeight*h/depth)/(g.bottom-g.top)),1];
  return {actual:[...group.querySelectorAll('stop')].map(stop=>+stop.getAttribute('offset')),
          colors:[...group.querySelectorAll('stop')].map(stop=>getComputedStyle(stop).stopColor),
          offsets,edges:[bounds.x,bounds.y,bounds.y+bounds.height],
          expectedEdges:[tank.x.baseVal.value,g.top+radius,g.bottom-radius],
          fill:getComputedStyle(band).fill,width:getComputedStyle(band).strokeWidth,events:group.getAttribute('pointer-events')};
 }""",
        prefix,
    )
    assert len(geometry["actual"]) == len(geometry["offsets"])
    assert all(abs(a - b) < 0.0001 for a, b in zip(geometry["actual"], geometry["offsets"])), (
        geometry
    )
    assert all(abs(a - b) < 0.001 for a, b in zip(geometry["edges"], geometry["expectedEdges"])), (
        geometry
    )
    red, amber, green = "rgb(200, 41, 41)", "rgb(209, 139, 22)", "rgb(39, 131, 72)"
    assert geometry["colors"] == [red, red, amber, amber, green, green, amber, red, red]
    assert (
        geometry["fill"] == "none" and geometry["width"] == "3px" and geometry["events"] == "none"
    )


# Check tank-zone geometry and real pane edges without disturbing a development session.
def check_tank_layout(browser, bases):
    view = browser.new_page(viewport={"width": 1366, "height": 900})
    errors = []
    view.on("pageerror", lambda error: errors.append(str(error)))
    set_control(bases[0], {"paused": True})
    view.goto(bases[0] + "/simulator")
    view.wait_for_function(
        "clockState?.physical && document.querySelectorAll('.tank-zones path').length===2"
    )
    for side in ("local", "peer"):
        view.frame_locator("#" + side + "-frame").locator("#simulator-content").wait_for()
    # Exhaust both scroll states and the stacked layout; width-only changes may reflow.
    for width in (1366, 1100, 700):
        view.set_viewport_size({"width": width, "height": 1100})
        view.wait_for_timeout(400)

        # Read the diagram scale factors at the current viewport.
        def scales():
            return [
                view.frame_locator("#" + side + "-frame")
                .locator("#simulator-content")
                .evaluate("e=>new DOMMatrix(getComputedStyle(e).transform).a")
                for side in ("local", "peer")
            ]

        original = scales()
        diagram = view.locator("#water-view svg").evaluate(
            "e=>[e.getScreenCTM().a,e.getScreenCTM().d]"
        )
        for overflow in ("scroll", "auto"):
            view.evaluate("value=>document.documentElement.style.overflowY=value", overflow)
            view.wait_for_timeout(350)
            assert all(abs(a - b) < 0.00001 for a, b in zip(original, scales())), (
                width,
                overflow,
                original,
                scales(),
            )
            assert (
                view.locator("#water-view svg").evaluate(
                    "e=>[e.getScreenCTM().a,e.getScreenCTM().d]"
                )
                == diagram
            ), (width, overflow, diagram)
        for height in (350, 1100, 500):
            view.set_viewport_size({"width": width, "height": height})
            view.wait_for_timeout(350)
            measured = view.evaluate("""() => {
    const rect=id=>{const r=document.getElementById(id).getBoundingClientRect();return {left:r.left,right:r.right}};
    return {width:document.documentElement.clientWidth,scroll:document.documentElement.scrollWidth,stations:rect('stations'),pane:rect('peer-pane'),workspace:rect('workspace')};
   }""")
            assert measured["scroll"] <= measured["width"] + 1, measured
            assert 0 <= measured["width"] - measured["stations"]["right"] <= 7, measured
            assert (
                abs(
                    measured["stations"]["left"]
                    - (measured["width"] - measured["stations"]["right"])
                )
                < 1
            ), measured
            assert abs(measured["pane"]["right"] - measured["stations"]["right"]) < 1, measured
            assert 0 <= measured["stations"]["left"] <= 7, measured
            assert all(abs(a - b) < 0.003 for a, b in zip(original, scales())), (
                width,
                height,
                original,
                scales(),
            )
            assert (
                view.locator("#water-view svg").evaluate(
                    "e=>[e.getScreenCTM().a,e.getScreenCTM().d]"
                )
                == diagram
            ), (width, height, diagram)
    # Paint representative levels locally; these checks never edit model inputs.
    view.set_viewport_size({"width": 1366, "height": 900})
    view.wait_for_timeout(350)
    for prefix in ("lake", "sand"):
        check_float_bands(view, prefix)
        # Longer configured swings can overlap at both ends. Each float height must remain represented.
        assert view.evaluate(
            """prefix=>{
   const state=structuredClone(clockState),p=state.physical,g=tankGeometry[prefix],depth=p[prefix+'_depth_inches'];
   const falling=p.float_falling_heights[prefix];
   for(const name of Object.keys(falling))falling[name]-=3;
   drawTankZones(prefix,state);
   const stops=[...document.querySelectorAll('#'+prefix+'-zones stop')];
   const heights=['ro','stop','lag','high'].flatMap(name=>[falling[name],p.float_heights[prefix][name]]).sort((a,b)=>a-b);
   return stops.length===heights.length+2 && heights.every((expected,index)=>{
    const offset=+stops[index+1].getAttribute('offset');
    const height=(offset*(g.bottom-g.top)-g.bottom+g.waterBottom)*depth/g.waterHeight;
    return Math.abs(height-expected)<.0001;
   }) && stops.filter(stop=>stop.style.stopColor.includes('color-mix')).length===4;
  }""",
            prefix,
        )
    # Both outlets leave the straight tank wall and transition smoothly into their pipe runs.
    for height in (500, 900, 1150):
        view.set_viewport_size({"width": 1366, "height": height})
        assert view.evaluate("""()=>{
   drawWater(clockState);
   const tank=document.getElementById('lake-tank'),stub=document.getElementById('pipe-stub'),pipe=document.getElementById('pipe-water');
   const bendLength=stub.getTotalLength(),source=stub.getPointAtLength(0),joint=stub.getPointAtLength(bendLength);
   const start=pipe.getPointAtLength(0),before=stub.getPointAtLength(bendLength-.15),after=pipe.getPointAtLength(.15);
   const slope=(a,b)=>(b.y-a.y)/(b.x-a.x);
   const rounded=['lake','sand'].every(prefix=>{
    const outline=document.getElementById(prefix+'-tank'),clip=document.getElementById(prefix+'-tank-clip').firstElementChild;
    const water=document.getElementById(prefix+'-water'),band=document.querySelector('#'+prefix+'-zones path');
    const first=band.getPointAtLength(0),last=band.getPointAtLength(band.getTotalLength());
    const x=outline.x.baseVal.value,y=outline.y.baseVal.value,radius=outline.rx.baseVal.value;
    return radius>0&&clip.rx.baseVal.value>0&&first.x===x&&last.x===x&&
     Math.abs(first.y-y-radius)<.001&&Math.abs(last.y-y-outline.height.baseVal.value+radius)<.001&&
     clip.y.baseVal.value===outline.y.baseVal.value+1&&
     clip.height.baseVal.value===outline.height.baseVal.value-2&&
     water.getAttribute('clip-path')==='url(#'+prefix+'-tank-clip)';
   });
   const pipeLength=pipe.getTotalLength(),valveEnd=pipe.getPointAtLength(pipeLength);
   const valveLead=pipe.getPointAtLength(pipeLength-.15);
   const valve=document.querySelector('#filter-valve circle');
   const valveAligned=valveEnd.x===valve.cx.baseVal.value-valve.r.baseVal.value&&
          valveEnd.y===valve.cy.baseVal.value&&Math.abs(slope(valveLead,valveEnd))<.01;
   const leak=pipePoint(clockState.physical.leak_position/100);
   const marker=document.getElementById('leak-marker').transform.baseVal.getItem(0).matrix;
   const outline=document.getElementById('pipe-outline'),bottom=tank.y.baseVal.value+tank.height.baseVal.value;
   const sand=document.getElementById('sand-tank'),drain=document.getElementById('drain-route');
   const drainStart=drain.getPointAtLength(0),drainLead=drain.getPointAtLength(.15);
   const drainLength=drain.getTotalLength(),drainEnd=drain.getPointAtLength(drainLength);
   const drainTail=drain.getPointAtLength(drainLength-.05);
   const drainOverlay=document.getElementById('drain-water');
   const drainAligned=drainStart.x===sand.x.baseVal.value+sand.width.baseVal.value&&
          drainStart.y<sand.y.baseVal.value+sand.height.baseVal.value-sand.rx.baseVal.value-5&&
          Math.abs(slope(drainStart,drainLead))<.01&&Math.abs(slope(drainTail,drainEnd))<.01&&
          drainEnd.x===1030&&drainEnd.y===30&&
          drainOverlay.getAttribute('href')==='#drain-route'&&
          document.querySelector('use.pipe-outline[href="#drain-route"]')!==null;
   const filter=document.getElementById('filter-return'),filterLength=filter.getTotalLength();
   const fromCell=filter.getPointAtLength(0),toTank=filter.getPointAtLength(filterLength);
   const cell=document.querySelector('#cell-graphics g:last-of-type .tank-outline');
   const filterAligned=fromCell.x===cell.x.baseVal.value+cell.width.baseVal.value&&
          toTank.x===sand.x.baseVal.value&&Math.abs(slope(fromCell,filter.getPointAtLength(.15)))<.01&&
          Math.abs(slope(filter.getPointAtLength(filterLength-.15),toTank))<.01;
   return rounded&&drainAligned&&valveAligned&&filterAligned&&source.x===tank.x.baseVal.value+tank.width.baseVal.value&&
          bottom-source.y>=tank.rx.baseVal.value+5&&bottom-source.y<25&&
          Math.abs(joint.x-start.x)<.001&&Math.abs(joint.y-start.y)<.001&&
          Math.abs(slope(before,joint)-slope(start,after))<.01&&
          Math.abs(leak.x-marker.e)<.001&&Math.abs(leak.y+8-marker.f)<.001&&
          Math.abs(outline.getTotalLength()-bendLength-pipe.getTotalLength())<.01;
  }""")
    view.set_viewport_size({"width": 1366, "height": 900})
    assert view.evaluate("""()=>{
  const state=structuredClone(clockState),water=document.getElementById('drain-water');
  state.physical.sand_flowing=false;drawWater(state);
  const idle=water.style.opacity==='0'&&!water.classList.contains('flowing');
  state.physical.sand_flowing=true;drawWater(state);
  const running=water.style.opacity==='1'&&water.classList.contains('flowing');
  drawWater(clockState);
  return idle&&running;
 }""")
    assert view.locator("#float-marks path").count() == 10
    assert view.locator("#float-marks path").evaluate_all(
        "marks=>marks.every(m=>m.getAttribute('stroke')==='#684b33')"
    )
    assert not errors, errors
    view.close()


# Test protected reminders and static welcome art on private hosts, including pre-change card bounds.
def check_presentation_review(browser, bases):
    view = browser.new_page(viewport={"width": 390, "height": 844})
    errors = []
    view.on("pageerror", lambda error: errors.append(str(error)))
    original = control(bases[0])
    stub = json.loads(json.dumps(get(bases[0])))
    # Normalize only the captured presentation fixture, not the running monitor.
    stub["subscribers"] = {"2065550101": {"name": "Alice", "administrator": True}}
    stub["settings"].update(subscription_recovery=False, subscriptions_read_only=False)
    for key in ("subscriber_recovery_pending", "storage_recovery"):
        stub["status"][key] = False
    stub["status"].setdefault("station_link", {})["sync_problem"] = False
    view.route(
        "**/api/service",
        lambda route: (
            route.fulfill(json=stub) if route.request.method == "GET" else route.continue_()
        ),
    )
    artifact = root / "build/browser-presentation-review"
    artifact.mkdir(parents=True, exist_ok=True)
    try:
        view.goto(bases[0] + "/service")
        click_button(view, "Sign In to Simulated Monitor")
        view.wait_for_function("!!csrf")
        assert not view.locator("#missing-administrator").is_visible()
        for record in stub["subscribers"].values():
            record["administrator"] = False
        view.evaluate("refresh()")
        view.locator("#missing-administrator").wait_for(state="visible")
        assert view.locator("#missing-administrator-text").inner_text() == "No text administrator"
        assert (
            view.locator("#missing-administrator").evaluate(
                "e=>parseFloat(getComputedStyle(e).fontSize)"
            )
            == 14
        )
        view.locator("#assign-administrator").click()
        view.wait_for_function(
            "location.hash==='#subscriptions'&&document.querySelector('#administrator-permissions').open"
        )
        stub["subscribers"] = {}
        view.wait_for_function("!refreshing")
        view.evaluate("refresh()")
        view.wait_for_function(
            "document.querySelector('#missing-administrator').dataset.empty==='true'"
        )
        view.locator("#assign-administrator").click()
        view.wait_for_function("document.querySelector('#manage-subscriptions').open")
        view.screenshot(path=str(artifact / "empty-administrator.png"))
        stub["settings"]["subscription_recovery"] = True
        view.evaluate("refresh()")
        view.wait_for_function(
            "document.querySelector('#missing-administrator-text').textContent==='Administrator list unverified'"
        )
        stub["settings"]["subscription_recovery"] = False
        stub["settings"]["subscriptions_read_only"] = True
        view.evaluate("refresh()")
        view.wait_for_function(
            "document.querySelector('#assign-administrator').textContent==='Review'"
        )
        view.goto(bases[0] + "/wifi")
        view.locator("#name").wait_for()
        assert view.locator("#missing-administrator").count() == 0
        post(bases[0], "/api/introduction", {"action": "start"})
        # Reviewed card-size budgets are durable; no prior chat/cache snapshot is required.
        limits = {1366: {"width": 820, "height": 455}, 390: {"width": 366, "height": 455}}
        view.goto(bases[0] + "/simulator")
        view.wait_for_function(
            "document.body.classList.contains('intro-welcome')&&document.querySelector('#intro-message-preview').complete&&document.querySelector('#intro-message-preview').naturalWidth>0"
        )
        for width, height in ((1366, 900), (390, 844)):
            view.set_viewport_size({"width": width, "height": height})
            view.wait_for_timeout(250)
            box = view.locator("#intro-card").bounding_box()
            assert (
                box["height"] <= limits[width]["height"] + 1
                and box["width"] <= limits[width]["width"] + 1
            ), (width, limits[width], box)
            image = view.locator("#intro-message-preview")
            assert image.evaluate("e=>e.tagName==='IMG'")
            assert view.locator("#intro-preview iframe").count() == 0
            phone = image.bounding_box()
            overview = view.locator("#intro-system-image")
            assert overview.evaluate(
                "e=>e.tagName==='IMG'&&e.getAttribute('src')==='/system-overview.png'"
            )
            assert view.locator("#intro-preview > :not(img)").count() == 0
            illustration = overview.bounding_box()
            assert illustration["height"] >= (225 if width == 1366 else 100), illustration
            assert illustration["x"] + illustration["width"] < phone["x"], illustration
            assert view.locator("#intro-action").is_visible()
            for text in ("#intro-title", "#intro-text"):
                lines = view.locator(text).evaluate("""e=>{
     const r=document.createRange();r.selectNodeContents(e);
     return [...r.getClientRects()].map(rect=>({top:rect.top,right:rect.right}));
    }""")
                assert all(line["right"] <= phone["x"] + 1 for line in lines), (
                    width,
                    text,
                    phone,
                    lines,
                )
            view.screenshot(path=str(artifact / ("welcome-" + str(width) + ".png")))
        view.get_by_role("button", name="Explore the equipment →", exact=True).click(timeout=60000)
        view.locator("#water-view").wait_for(state="visible")
        assert view.locator("#intro-system-image").is_hidden()
        view.wait_for_function(
            "document.querySelectorAll('#water-view .tank-zones linearGradient').length===2"
        )
        for prefix in ("lake", "sand"):
            check_float_bands(view, prefix)
        click_button(view, "Back")
        assert view.locator("#intro-system-image").is_visible()
        assert view.locator("#water-view").is_hidden()
        assert not errors, errors
    finally:
        post(bases[0], "/api/introduction", {"action": "leave"})
        set_control(
            bases[0],
            {
                "occupancy_mode": original["occupancy_mode"],
                "occupied_homes": original["occupied_homes"],
                "rate": original["rate"] or 1,
                "paused": original["rate"] == 0,
            },
        )
        view.close()
