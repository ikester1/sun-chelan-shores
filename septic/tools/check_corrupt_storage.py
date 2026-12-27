"""Focused real-browser phone-list recovery on private paired simulator hosts."""

import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.configuration import load
from core.subscriptions import read_records


# Read or post only to a private loopback fixture.
def api(base, path="/api/admin", data=None):
    request = urllib.request.Request(
        base + path,
        data=None if data is None else json.dumps(data).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.load(response)


# Bound asynchronous backend and browser waits.
def wait(fn):
    until = time.monotonic() + 30
    while time.monotonic() < until:
        try:
            value = fn()
            if value:
                return value
        except (OSError, KeyError):
            pass
        time.sleep(0.1)
    raise AssertionError("Recovery acceptance timed out")


# Verify two-list review and quiet automatic recovery through the real service pages.
def main():
    out = ROOT / "build/verification/corrupt-storage-browser"
    out.mkdir(parents=True, exist_ok=True)
    result = {"roles": [], "browser_errors": []}
    with tempfile.TemporaryDirectory(dir="/dev/shm") as folder:
        folder = Path(folder)
        ports = []
        paths = []
        configs = []
        for _ in range(2):
            with socket.socket() as stream:
                stream.bind(("127.0.0.1", 0))
                ports.append(stream.getsockname()[1])
        for i, name in enumerate(("config.json", "mountainside-config.json")):
            sub = folder / str(i)
            sub.mkdir()
            c = load(ROOT / "targets/simulator" / name)
            c.update(
                volatile_directory=str(sub / "ram"),
                subscriptions_file=str(sub / "phones"),
                counter_snapshot_directory=str(sub / "totals"),
                partner={"number": "", "service": "absent"},
                recipients=[],
                simulator_partner_port=ports[1 - i],
            )
            c["reader"]["input_file"] = str(sub / "inputs.json")
            c["web"]["port"] = ports[i]
            path = sub / "config.json"
            path.write_text(json.dumps(c))
            paths.append(path)
            configs.append(c)
        env = {
            **os.environ,
            "SEPTIC_SIMULATION_CONTROL": str(folder / "clock.json"),
            "SEPTIC_VIRTUAL_SYSTEM": str(folder / "system.json"),
        }
        with (out / "backend.log").open("w") as log:
            proc = subprocess.Popen(
                [sys.executable, "start_simulator", "--paired-configs", *map(str, paths)],
                cwd=ROOT,
                env=env,
                stdout=log,
                stderr=log,
            )
            try:
                with sync_playwright() as pw:
                    browser = pw.chromium.launch()
                    bases = ["http://127.0.0.1:" + str(port) for port in ports]
                    pages = []
                    for i, _c in enumerate(configs):
                        base = bases[i]
                        wait(lambda base=base: api(base).get("token"))
                        phone = ("2065550101", "2065550102")[i]
                        name = ("Alice", "Bob")[i]
                        api(
                            base,
                            "/api/sms/message",
                            {"sender": phone, "message": "SUBSCRIBE " + name},
                        )
                        wait(lambda base=base: bool(api(base).get("subscribers")))
                        if i:
                            api(
                                base,
                                "/api/sms/message",
                                {"sender": phone, "message": "UPDATES OFF"},
                            )
                        api(
                            base,
                            data={
                                "action": "administrator",
                                "token": api(base)["token"],
                                "data": {"number": phone, "granted": True},
                            },
                        )
                        page = browser.new_page(viewport={"width": 1280, "height": 850})
                        pages.append(page)
                        page.on(
                            "pageerror", lambda error: result["browser_errors"].append(str(error))
                        )
                        page.goto(base + "/service?next=pairing")
                        page.get_by_role("button", name="Sign In to Simulated Monitor").click()
                        page.wait_for_url(base + "/admin#pairing")
                    a, b = pages

                    def begin_pairing():
                        api(
                            bases[0],
                            data={
                                "action": "pair_command",
                                "token": api(bases[0])["token"],
                                "data": {
                                    "sender": "2065550199",
                                    "command": "PAIR ADD " + configs[1]["station_number"],
                                },
                            },
                        )

                    def confirm_pairing(code):
                        api(
                            bases[1],
                            data={
                                "action": "pair_command",
                                "token": api(bases[1])["token"],
                                "data": {"sender": "", "command": "PAIR CONFIRM " + code},
                            },
                        )

                    begin_pairing()
                    # Use the protected service backend's progress reply, not direct state mutation.
                    previous_code = None

                    def code_received():
                        for row in api(bases[0], "/api/local-phone").get("messages", []):
                            import re

                            found = re.search(r"enter code ([0-9]{6})", row.get("message", ""))
                            if found and found.group(1) != previous_code:
                                return found.group(1)
                        return None

                    code = wait(code_received)
                    confirm_pairing(code)
                    a.locator("#pair-list-choice").wait_for(state="visible")
                    details = a.locator("#pair-list-details").inner_text().lower()
                    assert all(
                        word in details
                        for word in ("alice", "bob", "weekly off", "administrator yes")
                    )
                    for width in (1280, 393):
                        a.set_viewport_size({"width": width, "height": 850})
                        assert a.evaluate("document.documentElement.scrollWidth<=innerWidth")
                        a.screenshot(
                            path=str(out / ("choice-" + str(width) + ".png")), full_page=True
                        )
                    # Cancellation preserves both complete lists; a second attempt chooses Sand Filter.
                    original = [api(base)["subscribers"] for base in bases]
                    a.get_by_role("button", name="Cancel Pairing", exact=True).click()
                    wait(lambda: api(bases[0]).get("pair_list_choices") is None)
                    assert [api(base)["subscribers"] for base in bases] == original
                    begin_pairing()
                    previous_code = code
                    code = wait(code_received)
                    confirm_pairing(code)
                    a.locator("#pair-list-choice").wait_for(state="visible")
                    a.get_by_role("button", name="Use Sand Filter List", exact=True).click()
                    a.locator("#action-confirm").click()
                    wait(lambda: all(api(base)["subscribers"] == original[1] for base in bases))
                    assert api(bases[1])["settings"]["subscriptions_read_only"]
                    for i, c in enumerate(configs):
                        base = bases[i]
                        path = Path(c["subscriptions_file"])
                        path.write_text("torn")
                        api(base, "/api/sms/message", {"sender": "2065550102", "message": "LIST"})
                        api(base, "/api/simulation-control", {"rate": 60, "paused": False})
                        wait(lambda path=path: path.read_text().startswith("# subscribers-sha256:"))
                        api(base, "/api/simulation-control", {"paused": True})
                        state = api(base)
                        assert not state["status"]["storage_recovery"]
                        assert read_records(path, 100, True) == original[1]
                        texts = [
                            row.get("message", "")
                            for row in api(base, "/api/local-phone").get("messages", [])
                        ]
                        assert not any("Monitoring needs a service check" in text for text in texts)
                        result["roles"].append(
                            {"role": c["station_role"], "quiet_complete_recovery": True}
                        )
                    result.update(
                        cancel_preserves_both_lists=True,
                        chosen_sand_list_on_both=True,
                        arbitrary_progress_phone=True,
                        widths=[1280, 393],
                    )
                    # The same protected service data exposes IN8 and the shared warning follows actual framed handoff.
                    b.goto(bases[1] + "/admin#maintenance")
                    b.locator("#pump-mode-1").wait_for(state="attached")
                    assert b.locator('#input-rows,#setup-steps a[href="#verify"]').count() == 0
                    assert any(
                        row[0] == "auto_supply" and row[2] == 8
                        for row in api(bases[1])["input_channels"]
                    )
                    assert "reader" not in api(bases[1])["settings"]
                    assert (
                        next(
                            row[2]
                            for row in api(bases[1])["input_channels"]
                            if row[0] == "auto_supply"
                        )
                        == 8
                    )
                    assert any(row[0] == "auto_supply" for row in api(bases[1])["input_channels"])
                    for width in (1280, 393):
                        b.set_viewport_size({"width": width, "height": 850})
                        assert b.evaluate("document.documentElement.scrollWidth<=innerWidth")
                    api(
                        bases[1],
                        "/api/simulation",
                        {
                            "inputs": {
                                "auto_supply": False,
                                "stop_supply": False,
                                "lead_request": False,
                                "lag_output": False,
                            }
                        },
                    )
                    api(bases[1], "/api/simulation-control", {"rate": 60, "paused": False})
                    wait(lambda: "automatic_supply_failure" in api(bases[1])["status"]["alarms"])
                    wait(
                        lambda: any(
                            "The pumps could not start automatically" in row["message"]
                            for row in api(bases[0], "/api/local-phone")["messages"]
                        )
                    )
                    api(bases[1], "/api/simulation-control", {"paused": True})
                    b.goto(bases[1] + "/admin#overview")
                    b.locator("#actual").filter(has_text="Automatic pumping was blocked").wait_for()
                    b.screenshot(path=str(out / "IN8-warning-phone.png"), full_page=True)
                    api(bases[1], "/api/simulation", {"inputs": {"auto_supply": True}})
                    api(bases[1], "/api/simulation-control", {"rate": 60, "paused": False})
                    wait(
                        lambda: "automatic_supply_failure" not in api(bases[1])["status"]["alarms"]
                    )
                    wait(
                        lambda: any(
                            "The pumps can start automatically again." in row["message"]
                            for row in api(bases[0], "/api/local-phone")["messages"]
                        )
                    )
                    api(bases[1], "/api/simulation-control", {"paused": True})
                    result["IN8"] = {
                        "mapping": 8,
                        "widths": [1280, 393],
                        "warning_handoff": True,
                        "five_minute_supply_clear": True,
                    }
                    # The fixed channel still belongs to release data; the former task is retired.
                    b.goto(bases[1] + "/admin#plumber")
                    b.locator("#visit-day").wait_for()
                    assert b.locator('#input-rows,#setup-steps a[href="#verify"]').count() == 0
                    assert any(
                        row[0] == "auto_supply" and row[2] == 8
                        for row in api(bases[1])["input_channels"]
                    )
                    assert (
                        b.locator(
                            "#input-mapping,#serial-device,#restore-mapping,#sms-executable"
                        ).count()
                        == 0
                    )
                    result["IN8"]["fixed_release_assignment"] = True

                    browser.close()
                assert not result["browser_errors"]
            finally:
                proc.terminate()
                proc.wait(10)
    (out / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
