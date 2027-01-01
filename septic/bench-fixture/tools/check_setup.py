"""Exercise the combined image on Unix MicroPython with a private touch browser."""

from contextlib import contextmanager
import json
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.request import urlopen
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright

from check_browser import check_operator_words
from check_pico import appliance
from pico_trial import interpreter

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT.parent)]

from tools.build_appliance import bundle
from tools.build_pico import save

# The Unix port lacks the RP2 entropy source. Substitute it only in this disposable process.
TRIAL = """
import time, random
from fixture.setup import portal
from fixture.setup.boot import current
class Entropy:
    def urandom(self, n):
        return bytes(random.getrandbits(8) for i in range(n))
portal.os=Entropy()
role = None if BENCH else current()
p=portal.Portal(role,['Lab & Test','<script>'],False)
s=portal.SetupServer('127.0.0.1',PORT,('127.0.0.1:PORT',))
def service():
    s.service(p)
    time.sleep_ms(5)
while True:
    service()
    if p.pending:
        assert p.pending == dict(ssid="Lab & Test", password="fake & + trial%#='!")
        portal._wait(service,1500)
        p.progress="Wi-Fi connected. Waiting for an address"
        portal._wait(service,1800)
        p.address="192.0.2.8"
        p.pending={}
"""


@contextmanager
def setup(root: Path, *, bench: bool = False):
    """Exercise actual setup request handling without touching a network interface."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    url = f"http://127.0.0.1:{port}/"
    (root / "trial.py").write_text(TRIAL.replace("PORT", str(port)).replace("BENCH", str(bench)))
    with subprocess.Popen([*interpreter(), "-X", "heapsize=360K", "trial.py"], cwd=root) as proc:
        try:
            for _ in range(50):
                if proc.poll() is not None:
                    raise RuntimeError("Setup failed")
                try:
                    with urlopen(url, timeout=2) as response:
                        assert response.status == 200
                    break
                except OSError:
                    time.sleep(0.05)
            yield url
        finally:
            proc.terminate()


def check_downloads(page, root: Path, role: str, wrong: str) -> None:
    """Verify both files after renaming, then give the tab a mismatched response."""
    page.tap('nav [data-page="history"]')
    for button, kind, tag in (
        ("#download", "history", "appliance"),
        ("#downloadExperiment", "experiment", "experiment"),
    ):
        with page.expect_download() as saved:
            page.tap(button)
        assert saved.value.suggested_filename == role + "-" + kind + ".json"
        renamed = root / "renamed.json"
        saved.value.save_as(renamed)
        data = json.loads(renamed.read_text())
        renamed.unlink()
        assert data["station"] == role and data["format"] == role + "-" + tag + "-v1"
    downloads = []

    def record(download):
        """Detect any file emitted despite the role mismatch."""
        downloads.append(download)

    page.on("download", record)
    page.route(
        "**/api/export",
        lambda route: route.fulfill(json=dict(data, station=wrong, format=role + "-appliance-v1")),
    )
    try:
        page.tap("#download")
        expect(page.locator("#notice")).to_contain_text("Wrong simulation")
        assert not downloads
    finally:
        page.unroute("**/api/export")
        page.remove_listener("download", record)


def check_service(page, url: str, state: dict) -> None:
    """Stop accidental entry from the live station menu or an unchecked modal."""
    sent = []
    state = dict(state, appliance="Pico 2 W", health=dict(state["health"], outputs="K.9"))
    state.pop("live_fields", None)
    state["plan"] = dict(state["plan"], state="running")
    state["mode"] = "standby"

    def receive(route):
        """Record the operator confirmation without opening any device."""
        sent.append(route.request.post_data_json)
        route.fulfill(json={"service": True})

    page.route("**/api/state", lambda route: route.fulfill(json=state))
    page.route("**/api/control", receive)
    try:
        page.goto(url)
        page.tap("#setup")
        expect(page.locator("#testFixture")).to_be_disabled()
        expect(page.locator("#outputMode")).to_have_text("Fixture outputs enabled")
        page.get_by_role("button", name="Wi-Fi and simulation").tap()
        expect(page.locator("#fields")).to_contain_text("Unplug the rear power adapter first")
        expect(page.locator("#fields")).to_contain_text("input module")
        check_operator_words(page)
        page.tap("#back")
        state["plan"]["state"] = "idle"
        page.goto(url)
        page.tap("#setup")
        page.tap("#testFixture")
        expect(page.locator("#fields")).to_contain_text("rear power adapter is unplugged")
        check_operator_words(page)
        page.tap("#apply")
        expect(page.locator("#error")).to_contain_text("Confirm")
        assert not sent
        page.check("#testConfirmed")
        page.tap("#apply")
        expect(page.locator("#offline")).to_contain_text("Service Test")
        check_operator_words(page)
        assert sent == [dict(op="service", confirm=True, revision=state["revision"])]
    finally:
        page.goto("about:blank")
        page.unroute("**/api/state")
        page.unroute("**/api/control")


def check_icon(page, url: str, state: dict) -> None:
    """Emulate the physical Pico in a touch browser without opening an access point."""
    requests = []
    state.pop("live_fields", None)
    state["setup_ssid"] = "Fixture-0042"

    def receive(route):
        """Capture only confirmed submissions and emulate the final response."""
        requests.append(route.request.post_data_json)
        if len(requests) == 1:
            route.fulfill(status=409, json={"error": "The fixture changed."})
        elif len(requests) == 2:
            route.abort()
        else:
            route.fulfill(json={"setup": True})

    expect(page.locator("#setup")).to_be_disabled()
    page.route("**/api/state", lambda route: route.fulfill(json=dict(state, appliance="Pico 2 W")))
    page.route("**/api/control", receive)
    try:
        page.goto(url)
        expect(page.locator("#setup")).to_be_enabled()
        page.tap("#help")
        expect(page.locator("#fields")).to_contain_text("Reset and Setup")
        expect(page.locator("#fields")).to_contain_text("mountain icon")
        check_operator_words(page)
        page.tap("#apply")
        page.tap("#setup")
        expect(page.locator("#fields")).to_contain_text("join Fixture-0042")
        page.tap("#back")
        assert not requests
        state["plan"]["state"] = "running"
        state["mode"] = "normal"
        expect(page.locator("#inflow")).to_have_text("Inflow ON")
        page.tap("#setup")
        expect(page.locator("#fields")).to_contain_text("ends the current experiment")
        expect(page.locator("#apply")).to_have_text("Stop and restart")
        page.tap("#apply")
        expect(page.locator("#error")).to_contain_text("The fixture changed.")
        page.tap("#back")
        state["setup_pending"] = True
        page.tap("#setup")
        page.tap("#apply")
        expect(page.locator("#dialog")).not_to_be_visible()
        expect(page.locator("#offline")).to_contain_text("Look for Fixture-0042")
        with page.expect_response("**/api/state"):
            pass
        expect(page.locator("#offline")).to_be_visible()
        state["setup_pending"] = False
        expect(page.locator("#notice")).to_contain_text("Setup did not start")
        assert len(requests) == 2
        page.tap("#setup")
        state["setup_pending"] = True
        page.tap("#apply")
        expect(page.locator("#offline strong")).to_have_text("Fixture-0042")
        expect(page.locator("#offline")).to_contain_text(
            "System restarting. Join the Fixture-0042 Wi-Fi network to continue."
        )
        expect(page.locator("#offline")).to_contain_text("192.168.4.1")
        assert requests == [dict(op="setup", confirm=True, revision=state["revision"])] * 3
        state["run"] = "new-boot"
        state["setup_pending"] = False
        expect(page.locator("#offline")).not_to_be_visible()
    finally:
        page.goto("about:blank")
        page.unroute("**/api/state")
        page.unroute("**/api/control")


def check_plan_refresh(page, url: str, rows: list) -> None:
    """An edit from another tab must refresh the definition once, then resume live reads."""
    page.tap('nav [data-page="station"]')
    count = page.locator("#trackCount")
    expect(count).to_contain_text(f"0/{len(rows)} done")
    paths = []

    def record(response):
        """Count browser reloads independently of the simulated second operator."""
        paths.append(response.url)

    page.on("response", record)
    try:
        state = page.request.get(url + "api/state").json()
        edit = dict(op="edit", index=len(rows) - 1, row=None, revision=state["revision"])
        result = page.request.post(url + "api/control", data=edit, headers={"Origin": url[:-1]})
        assert result.ok
        expect(count).to_contain_text(f"0/{len(rows) - 1} done")
        with page.expect_response("**/api/live") as update:
            pass
        assert "rows" not in update.value.json()
        assert paths.count(url + "api/state") == 1
        assert any("/api/next/" in path for path in paths)
    finally:
        page.remove_listener("response", record)


def check_bench_setup(page, root: Path) -> None:
    """Exercise a new Pico's Wi-Fi form from the actual Bench Test package."""
    with setup(root, bench=True) as url:
        page.goto(url)
        expect(page.locator("h1")).to_have_text("Bench Test Wi-Fi setup")
        expect(page.locator("button")).to_have_count(1)
        page.select_option("select", label="Lab & Test")
        page.get_by_label("Wi-Fi Password", exact=True).fill("fake & + trial%#='!")
        page.get_by_text("Connect and restart", exact=True).tap()
        expect(page.locator("a")).to_have_text("fixture-build.local", timeout=8000)
        expect(page.locator("a")).to_have_attribute("href", "http://fixture-build.local/")
        expect(page.locator("body")).to_contain_text("type http:// before the address")
        assert not (root / "role.json").exists()
        page.goto("about:blank")


def check(page, root: Path) -> None:
    """Start a real plan, switch twice and verify neither history nor the plan reappears."""
    (root / "role.json").write_text('"lakeside"')
    (root / "wifi.json").write_text('{"ssid":"stored","password":"never-echo"}')
    for role, other in (
        ("lakeside", "Sand Filter"),
        ("sandfilter", "Lift Station (Lakeside)"),
        ("lakeside", None),
    ):
        with appliance(root) as port:
            url = f"http://127.0.0.1:{port}/"
            page.goto(url)
            plan = json.loads((ROOT / "experiments" / (role + "-14-day.json")).read_text())
            state = page.request.get(url + "api/state").json()
            assert state["format"] == plan["format"] and not state["plan"]["rows"]
            assert state["health"]["outputs"] == "disconnected" and not state["faults"]
            assert page.request.get(url + "api/last").json() is None
            history = page.request.get(url + "api/export").json()["records"]
            assert [r[1] for r in history if r[0] == "boot"] == [state["run"]]
            assert page.request.get(url + "apply").status == 404
            if not other:
                check_service(page, url, state)
                page.goto(url)
                check_icon(page, url, state)
                break
            wrong = "sandfilter" if role == "lakeside" else "lakeside"
            foreign = json.loads((ROOT / "experiments" / (wrong + "-14-day.json")).read_text())
            rejected = page.request.post(
                url + "api/control",
                data=dict(foreign, op="begin", revision=state["revision"]),
                headers={"Origin": url[:-1]},
            )
            assert (
                rejected.status == 400
                and rejected.json()["error"] == "Choose a plan for this simulation."
            )
            assert page.request.get(url + "api/last").json() is None
            page.tap("#planBtn")
            page.tap("#builtIn")
            page.get_by_role("button", name="Load 14-day trial").tap()
            expect(page.locator(".step")).to_have_count(len(plan["rows"]))
            check_operator_words(page)
            result = page.request.post(
                url + "api/control",
                data=dict(plan, op="begin", revision=state["revision"]),
                headers={"Origin": url[:-1]},
            )
            assert result.ok and result.json()["plan"]["state"] == "running"
            assert page.request.get(url + "api/last").json() == plan
            check_plan_refresh(page, url, plan["rows"])
            check_downloads(page, root, role, wrong)
            page.goto("about:blank")
        with setup(root) as url:
            page.goto(url)
            assert "never-echo" not in page.content()
            check_operator_words(page)
            expect(page.locator("script")).to_have_attribute("src", "/entry.js")
            page.get_by_text("Switch to " + other, exact=True).tap()
            page.locator("details[open] input[type=checkbox]").check()
            page.locator("button[value=switch]").tap()
            expect(page.locator("strong")).to_contain_text("Simulation changed")
            assert not list(root.glob("events-*")) and not (root / "last.json").exists()
            assert (root / "wifi.json").exists()
    with setup(root) as url:
        page.goto(url)
        field = page.get_by_label("Wi-Fi Password", exact=True)
        expect(page.locator("input[type=password]")).to_have_count(0)
        expect(field).to_have_attribute("autocomplete", "off")
        expect(page.locator("button[value=exit]")).to_have_text("Restart with saved Wi-Fi")
        expect(page.locator("button[value=join]")).to_have_text("Restart with other Wi-Fi")
        page.select_option("select", label="Lab & Test")
        field.fill("fake & + trial%#='!")
        expect(field).to_have_css("color", "rgba(0, 0, 0, 0)")
        expect(page.locator("#dots")).to_have_text("•" * len("fake & + trial%#='!"))
        field.press("Enter")
        page.get_by_text("Show", exact=True).tap()
        expect(page.locator("#dots")).not_to_be_visible()
        expect(field).to_have_css("color", "rgb(23, 47, 53)")
        expect(field).to_have_value("fake & + trial%#='!")
        page.locator("#reveal").uncheck()
        expect(page.locator("#dots")).to_be_visible()
        page.locator("button[value=join]").tap()
        expect(page.locator("body")).to_contain_text("Checking Wi-Fi")
        expect(page.locator("body")).to_contain_text("Waiting for an address")
        expect(page.locator("body")).to_contain_text("Wi-Fi verified")
        expect(page.locator("a")).to_have_text("lakeside.local")
        expect(page.locator("a")).to_have_attribute("href", "http://lakeside.local/")
        expect(page.locator("body")).to_contain_text("192.0.2.8")
        assert "fake &" not in page.content()


if __name__ == "__main__":
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        root = Path(tmp)
        package = root / "test.zip"
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 820, "height": 1024}, has_touch=True)
        save(bundle({"UTC"}, k9=True), package)
        with ZipFile(package) as archive:
            archive.extractall(root)
        check_bench_setup(page, root)
        save(bundle({"UTC", "America/Los_Angeles"}), package)
        with ZipFile(package) as archive:
            archive.extractall(root)
        check(page, root)
        browser.close()
        print("Bench Test Wi-Fi, both role changes, fresh starts and setup forms passed.")
