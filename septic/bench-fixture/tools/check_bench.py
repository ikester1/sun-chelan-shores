"""Run the Bench Test page on Unix MicroPython with simulated K.9 pins and touch input."""

from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.request import urlopen
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright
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
app=Bench(out,"test")
server=BenchServer("127.0.0.1",PORT,("127.0.0.1:PORT",))
while True:
    app.remaining()
    server.service(app)
    assert out.word==sum(pin.state<<i for i,pin in enumerate(out.pins))
    time.sleep_ms(5)
"""


def exercise(page, url: str) -> None:
    """Check separate selection, execution, release and repeat taps in both orientations."""
    page.goto(url)
    state = page.locator("#state")
    expect(state).to_have_text("All commands off")
    expect(page.locator("#run")).to_be_enabled()
    expect(page.locator("input")).to_have_count(0)
    expect(page.locator("#hint")).to_contain_text("1.9 V")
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
        expect(state).to_have_text("All commands off")
    assert not posts
    page.select_option("#channel", "11")
    page.tap("#run")
    expect(page.locator("#detail")).to_have_text("IN 11")
    expect(page.locator("#next")).to_be_disabled()
    page.tap("#stop")
    expect(state).to_have_text("All commands off")
    page.tap("#next")
    expect(page.locator("#title")).to_have_text("Other 11")
    expect(state).to_have_text("All commands off")
    page.tap("#run")
    expect(page.locator("#detail")).to_have_text("IN " + ", ".join(map(str, range(11))))
    page.tap("#stop")
    expect(state).to_have_text("All commands off")
    page.set_viewport_size({"width": 768, "height": 1024})
    page.select_option("#group", index=6)
    for label in ["IN 6, 8", "IN 0, 6, 8", "IN 6, 8"]:
        page.tap("#run")
        expect(page.locator("#detail")).to_have_text(label)
    page.tap("#stop")
    expect(state).to_have_text("All commands off")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.select_option("#group", index=1)
    page.tap("#next")
    page.tap("#run")
    expect(state).to_contain_text("Commanded on")
    page.close()
    time.sleep(31)
    with urlopen(url + "api/live", timeout=2) as response:
        import json

        assert json.load(response)["word"] == 0


def check(root: Path) -> None:
    """Serve the packaged assets on a private ephemeral port, with no USB access."""
    package = root / "test.zip"
    save(bundle({"UTC"}, bench=True), package)
    with ZipFile(package) as archive:
        archive.extractall(root)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    url = f"http://127.0.0.1:{port}/"
    (root / "trial.py").write_text(TRIAL.replace("PORT", str(port)))
    with subprocess.Popen([*interpreter(), "-X", "heapsize=360K", "trial.py"], cwd=root) as proc:
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch()
                exercise(
                    browser.new_page(viewport={"width": 1024, "height": 768}, has_touch=True), url
                )
                browser.close()
        finally:
            proc.terminate()


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        check(Path(tmp))
    print("Bench touch controls and unattended release passed.")
