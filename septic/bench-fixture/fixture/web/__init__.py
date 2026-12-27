"""Prepare the shared planner page on the workstation, including for Pico flash."""

import json
from pathlib import Path

WEB = Path(__file__).resolve().parent


def planner_page(*, paired: bool = False, sand: bool = False) -> bytes:
    """Embed only this station’s plans as inert data. The Pico streams the finished page."""
    plans = {}
    names = ("sandfilter-14-day",) if sand else ("lakeside-14-day", "lakeside-high-water-return")
    for name in names:
        source = WEB.parents[1] / "experiments" / (name + ".json")
        plans[name] = json.loads(source.read_bytes())
    data = json.dumps(plans, separators=(",", ":")).replace("<", "\\u003c")
    page = (WEB / "index.html").read_text(encoding="utf-8")
    if sand:
        page = page.replace("Lakeside", "Sand Filter").replace("Lift Station", "Sand Filter")
        page = page.replace("<body>", '<body class="sand">')
    if paired:
        href, label = ("../", "Lakeside") if sand else ("sandfilter/", "Sand Filter")
        link = f'<a id="otherStation" href="{href}" target="_blank" rel="noopener">{label} ↗</a>'
        page = page.replace("<!-- other station -->", link).replace(
            "Bench fixture</small>", "Shared clock</small>"
        )
    return page.replace("<!-- built-in plans -->", data).encode()
