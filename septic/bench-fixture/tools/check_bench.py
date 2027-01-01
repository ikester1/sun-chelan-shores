"""Run the Bench Test page on Unix MicroPython with simulated K.9 pins and touch input."""

import argparse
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
from pico_trial import interpreter

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT.parent)]

from tools.build_appliance import bundle
from tools.build_pico import save

TRIAL = """
import time
from fixture.targets.pico.bench import Bench, BenchServer, Outputs
class Pin:
    OUT=1
    def __init__(self, n, mode, value):
        self.state=value
    def value(self,v):
        self.state=v
out=Outputs(Pin)
app=Bench(out,"test",role=ROLE)
server=BenchServer("127.0.0.1",PORT,("127.0.0.1:PORT",))
while True:
    app.remaining()
    server.service(app)
    assert out.word==sum(pin.state<<i for i,pin in enumerate(out.pins))
    time.sleep_ms(5)
"""


def exercise(page, url: str, illustration: bool) -> None:
    """Check separate selection, execution, release and repeat taps in both orientations."""
    page.goto(url)
    state = page.locator("#state")
    expect(state).to_have_text("All test signals off")
    expect(page.locator("#run")).to_be_enabled()
    expect(page.locator("#confirm")).not_to_be_visible()
    expect(page.locator("#hint")).to_contain_text("1.9 V")
    expect(page.locator("#identity")).to_contain_text("K.9")
    expect(page.locator("#dasTab")).to_have_text("Check DAS wiring")
    # Practice the guide's four selections before sending any simulated command.
    posts = []
    page.on(
        "request", lambda request: posts.append(request.url) if request.method == "POST" else None
    )
    page.select_option("#group", label="Harness")
    expect(page.locator("#title")).to_have_text("Solo")
    page.select_option("#channel", "3")
    expect(page.locator("#channel option:checked")).to_have_text("IN3 · K4 · R62")
    for control, title in (("#next", "Other 11"), ("#back", "Solo")):
        page.tap(control)
        expect(page.locator("#title")).to_have_text(title)
        expect(page.locator("#channel")).to_have_value("3")
        expect(state).to_have_text("All test signals off")
    assert not posts
    page.select_option("#channel", "11")
    page.tap("#run")
    expect(page.locator("#detail")).to_have_text("IN11")
    expect(page.locator("#next")).to_be_disabled()
    page.tap("#stop")
    expect(state).to_have_text("All test signals off")
    page.tap("#next")
    expect(page.locator("#title")).to_have_text("Other 11")
    expect(state).to_have_text("All test signals off")
    page.tap("#run")
    expect(page.locator("#detail")).to_have_text(", ".join(f"IN{i}" for i in range(11)))
    page.tap("#stop")
    expect(state).to_have_text("All test signals off")
    page.set_viewport_size({"width": 768, "height": 1024})
    page.select_option("#group", index=6)
    for label in ["IN6, IN8", "IN0, IN6, IN8", "IN6, IN8"]:
        page.tap("#run")
        expect(page.locator("#detail")).to_have_text(label)
    page.tap("#stop")
    expect(state).to_have_text("All test signals off")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.tap("#mode")
    expect(page.locator("#accept")).to_be_disabled()
    page.select_option("#station", "sandfilter")
    expect(page.locator("#accept")).to_be_disabled()
    page.check("#agree")
    expect(page.locator("#accept")).to_be_enabled()
    page.tap("#cancel")
    page.tap("#dasTab")
    expect(page.locator("#lights span")).to_have_text([f"IN{i}" for i in range(16)])
    for _ in range(3):
        page.tap("#advance")
    expect(page.locator("#lights .on")).to_have_text("IN0")
    page.tap("#mismatch")
    expect(state).to_have_text("All test signals off")
    expect(page.locator("#testTitle")).to_contain_text("Mismatch")
    page.tap("#advance")
    page.tap("#advance")
    page.tap("#advance")
    expect(page.locator("#advance")).to_have_text("All off")
    page.tap("#advance")
    expect(page.locator("#testTitle")).to_have_text("IN1")
    if illustration:
        for _ in range(7):
            page.tap("#advance")
        expect(page.locator("#lights .on")).to_have_text("IN3")
        page.locator("#face").screenshot(path=ROOT / "pcb/output/das-inputs.png")
    page.tap("#finish")
    page.tap("#walk")
    page.check("#agree")
    page.tap("#accept")
    expect(page.locator("#lights .on")).to_have_text("IN1", timeout=4000)
    page.tap("#stop")
    page.tap("#manualTab")
    page.select_option("#group", index=1)
    page.tap("#next")
    page.tap("#run")
    expect(state).to_contain_text("Sending test signals")
    page.close()
    time.sleep(31)
    with urlopen(url + "api/live", timeout=2) as response:
        assert json.load(response)["word"] == 0


def service(page, url: str, illustration: bool) -> None:
    """Check the paused screen and return to the assigned station from the same page."""
    page.goto(url)
    expect(page.locator("#recovery")).to_be_visible()
    check_operator_words(page)
    expect(page.locator("#workspace")).not_to_be_visible()
    expect(page.locator("#mode")).to_contain_text("Lift Station")
    page.tap("#resume")
    expect(page.locator("#advance")).to_have_text("Start guided check")
    expect(page.locator("#dasTab")).to_have_text("Check numbered lights")
    check_operator_words(page)
    for _ in range(3):
        page.tap("#advance")
    expect(page.locator("#testTitle")).to_have_text("IN0 · High water")
    expect(page.locator("#mode")).to_be_disabled()
    if illustration:
        # Confirm each simulated pattern, confirm release and send the next one.
        for _ in range(13):
            for action in ("Matches", "All off", "Send test signal"):
                expect(page.locator("#advance")).to_have_text(action)
                page.tap("#advance")
        expect(page.locator("#testTitle")).to_have_text("Standby lights")
        expect(page.locator("#lights .on")).to_have_text(["IN6", "IN8"])
        page.locator("#face").screenshot(path=ROOT / "pcb/output/das-standby.png")
    page.tap("#finish")
    expect(page.locator("#state")).to_have_text("All test signals off")
    page.tap("#manualTab")
    check_operator_words(page)
    expect(page.locator('#channel option[value="3"]')).to_have_text("IN3 · Dose request")
    page.select_option("#group", label="Standby lights")
    page.tap("#run")
    expect(page.locator("#detail")).to_have_text("IN6, IN8")
    page.tap("#stop")
    page.tap("#mode")
    expect(page.locator("#choose")).not_to_be_visible()
    expect(page.locator("#ack")).to_contain_text("rear power adapter")
    check_operator_words(page)
    expect(page.locator("#accept")).to_be_disabled()
    page.check("#agree")
    page.tap("#accept")
    destination = page.locator("#destination a")
    expect(destination).to_have_text("fixture-liftstation.local")
    expect(destination).to_have_attribute("href", "http://fixture-liftstation.local/")
    expect(page.locator("#destination")).to_contain_text("type http:// before the address")
    page.close()


@contextmanager
def trial(root: Path, role: str | None = None):
    """Start an isolated build or service session with disposable mode storage."""
    (root / "role.json").write_text(json.dumps("service-" + role if role else "build"))
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    url = f"http://127.0.0.1:{port}/"
    (root / "trial.py").write_text(TRIAL.replace("PORT", str(port)).replace("ROLE", repr(role)))
    with subprocess.Popen([*interpreter(), "-X", "heapsize=360K", "trial.py"], cwd=root) as proc:
        try:
            yield url
        finally:
            proc.terminate()


def check(root: Path, illustration: bool) -> None:
    """Serve the packaged assets on a private ephemeral port, with no USB access."""
    package = root / "test.zip"
    save(bundle({"UTC"}, k9=True), package)
    with ZipFile(package) as archive:
        archive.extractall(root)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        with trial(root) as url:
            exercise(
                browser.new_page(
                    viewport={"width": 1024, "height": 768}, has_touch=True, device_scale_factor=3
                ),
                url,
                illustration,
            )
        with trial(root, "lakeside") as url:
            service(browser.new_page(has_touch=True, device_scale_factor=2), url, illustration)
        assert json.loads((root / "role.json").read_text()) == "lakeside"
        with trial(root, "sandfilter") as url:
            page = browser.new_page(has_touch=True)
            page.goto(url)
            page.tap("#resume")
            page.tap("#manualTab")
            expect(page.locator('#channel option[value="10"]')).to_have_text(
                "IN10 · Lag pump request"
            )
            check_operator_words(page)
            page.close()
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--illustration", action="store_true", help="Refresh the guide’s IN3 and standby examples"
    )
    with TemporaryDirectory() as tmp:
        check(Path(tmp), parser.parse_args().illustration)
    print("Bench and service touch controls, return and unattended release passed.")
