"""Windows acceptance in private data, with optional temporary install/uninstall.

Run with development Playwright and an installed Edge browser; recipients do not
need these tools. No WSL or active project runtime is contacted.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import time
import urllib.request
import urllib.error


# Read or mutate only the private acceptance host.
def api(base, path, data=None):
    request = urllib.request.Request(
        base + path,
        data=None if data is None else json.dumps(data).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.load(response)


# Bound startup by both process health and a responsive private API.
def ready(process, data):
    for _ in range(200):
        if process.poll() is not None:
            raise RuntimeError(
                (data / "simulator.log").read_text(encoding="utf-8")
                if (data / "simulator.log").exists()
                else "Launcher exited before startup"
            )
        try:
            record = json.loads((data / "instance.json").read_text())
            api(record["url"], "/api/simulation-control")
            return record["url"]
        except (OSError, ValueError):
            time.sleep(0.1)
    raise RuntimeError("Windows startup timed out")


# Windows uninstaller helpers may outlive the initial process; verify the resulting removal.
def wait_removed(path, seconds=30):
    until = time.monotonic() + seconds
    while path.exists() and time.monotonic() < until:
        time.sleep(0.1)
    assert not path.exists(), str(path)


# Measure real browser-visible waits, including preparation and delivery, not the homeowner's reading.
def check_preview_timing(page, base):
    page.goto(base + "/welcome")
    page.wait_for_function(
        "document.querySelector('.overview')?.complete&&document.querySelector('.overview').naturalWidth>0"
    )
    assert page.get_by_role("button", name="Exit tour", exact=True).is_visible()
    assert page.get_by_role("button", name="Skip story", exact=True).count() == 0
    timings = {}
    for scenario, label in [
        ("travel", "Next: Before the trip →"),
        ("pump", "Next: Friday evening →"),
    ]:
        previous = 0
        waits = []
        start = time.monotonic()
        page.get_by_role("button", name=label, exact=True).click(timeout=120000)
        while True:
            page.wait_for_function(
                """previous=>{const button=document.querySelector('#next');return Number(button?.dataset.moment)>previous&&(!button.disabled&&!button.hidden||document.querySelector('#progress').innerText.startsWith('Example finished'))}""",
                arg=previous,
                timeout=120000,
            )
            assert page.get_by_role("button", name="Exit tour", exact=True).is_visible()
            elapsed = round(time.monotonic() - start, 2)
            scene = api(base, "/api/introduction")["preview"]
            runner = scene["scenario"]
            previous = runner["moment"]
            key = runner["beats"][-1]["key"]
            waits.append({"moment": key, "seconds": elapsed})
            print(f"Preview {scenario} {key}: {elapsed}s", flush=True)
            if runner["state"] == "complete":
                break
            if len(waits) == 1:
                # The previous automatic pause was six seconds; holding longer must not advance anything.
                page.wait_for_timeout(8000)
                after = api(base, "/api/introduction")["preview"]
                assert (after["wall"], after["scenario"]["moment"]) == (scene["wall"], previous)
            start = time.monotonic()
            page.locator("#next").click()
        timings[scenario] = waits
        conversation = page.locator("#play-msgs").inner_text()
        if scenario == "travel":
            assert (
                "Wed 10:00 AM" in conversation
                and "Fri 3:00 PM" in conversation
                and "Everything looks good at Lift Station." in conversation
                and "Everything looks good." in conversation
            )
        else:
            for phrase in (
                "LIMIT WATER USE",
                "STOP WATER USE",
                "A septic tank is too full.",
                "Please do not restart the well pump.",
                "The septic tank level is back to normal.",
            ):
                assert phrase in conversation, phrase
    page.get_by_role("button", name="Next: Try texting →", exact=True).click()
    assert page.locator("[data-cmd]").count() == 1
    page.get_by_role("button", name="Try STATUS →", exact=True).click()
    page.wait_for_function("document.querySelector('#try-msgs .bubble.in')")
    return timings


# Install only when no prior product installation could be affected; remove the test install afterward.
def main():
    from playwright.sync_api import sync_playwright

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--payload", type=Path, required=True)
    parser.add_argument("--installer", type=Path)
    parser.add_argument(
        "--edge",
        type=Path,
        default=Path(os.environ["ProgramFiles(x86)"]) / "Microsoft/Edge/Application/msedge.exe",
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    results = []
    with tempfile.TemporaryDirectory(prefix="sun-chelan-acceptance-") as td:
        temp = Path(td)
        install = args.payload
        data = temp / "data"
        process = None
        command = None
        installed = False
        conflict = None
        try:
            if args.installer:
                import winreg

                assert json.loads((args.payload / "package.json").read_text())["acceptance"], (
                    "Use a separately identified acceptance installer"
                )
                key = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\{953E14E3-C021-4810-9916-E946DCFE6494}_is1"
                version_key = key.replace(
                    r"Software\Microsoft\Windows\CurrentVersion\Uninstall",
                    r"Software\SunChelan\SimulatorVersions",
                )
                data = Path(os.environ["LOCALAPPDATA"]) / "SunChelanBuild/SimulatorAcceptance"
                if data.exists():
                    raise RuntimeError(
                        "Acceptance data already exists; preserve and review it first"
                    )
                try:
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key):
                        raise RuntimeError(
                            "An existing installation is present; use Sandbox or payload-only acceptance."
                        )
                except FileNotFoundError:
                    pass
                menu = (
                    Path(os.environ["APPDATA"])
                    / "Microsoft/Windows/Start Menu/Programs/Sun Chelan Shores Simulator Acceptance"
                )
                if menu.exists():
                    raise RuntimeError(
                        "A Start-menu group already exists; use Sandbox or payload-only acceptance."
                    )
                import ctypes

                desktop_buffer = ctypes.create_unicode_buffer(32768)
                assert (
                    ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, desktop_buffer) == 0
                )
                desktop = Path(desktop_buffer.value)
                conflict = desktop / "Sun Chelan Shores Simulator Acceptance (Windows).lnk"
                if conflict.exists():
                    raise RuntimeError("Existing acceptance shortcut must be preserved")
                conflict.write_bytes(b"Unrelated shortcut acceptance fixture")
                install = temp / "installed"
                subprocess.run(
                    [
                        str(args.installer),
                        "/VERYSILENT",
                        "/SUPPRESSMSGBOXES",
                        "/NORESTART",
                        "/DIR=" + str(install),
                        "/LOG=" + str(args.output / "install.log"),
                    ],
                    check=True,
                )
                installed = True
                results.append("Per-user silent install without WSL/Python prerequisites")
                assert (install / "app/docs/guides/monitor_guide.pdf").exists()
                assert (install / "app/docs/guides/monitor_service_guide.pdf").exists()
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, version_key) as registry:
                    assert (
                        winreg.QueryValueEx(registry, "WindowsSimulatorVersion")[0]
                        == json.loads((install / "package.json").read_text())[
                            "distribution_version"
                        ]
                    )
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as registry:
                    assert winreg.QueryValueEx(registry, "DisplayVersion")[0] == str(
                        json.loads((install / "package.json").read_text())["distribution_version"]
                    )
                for link in (
                    "Sun Chelan Shores Septic Simulator.lnk",
                    "Stop Simulator.lnk",
                    "Guides/HOA System and Operating Manual.lnk",
                    "Guides/Monitor User Guide.lnk",
                    "Guides/Monitor Installation and Service Guide.lnk",
                ):
                    assert (menu / link).is_file(), link
                results.append("Start-menu simulator, Stop and both offline guide shortcuts exist")
                import ctypes

                desktop_buffer = ctypes.create_unicode_buffer(32768)
                assert (
                    ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, desktop_buffer) == 0
                )
                desktop = Path(desktop_buffer.value)
                shortcuts = list(
                    desktop.glob("Sun Chelan Shores Simulator Acceptance (Windows)*.lnk")
                )
                assert len(shortcuts) == 2, shortcuts
                assert conflict.read_bytes() == b"Unrelated shortcut acceptance fixture"
                results.append(
                    "Automatic Windows desktop shortcut avoids an unrelated same-name shortcut"
                )

            assert not (install / "app/bench-fixture").exists()
            assert not (install / "app/targets/simulator/bench").exists()
            command = [
                str(install / "runtime/python.exe"),
                "-X",
                "utf8",
                str(install / "app/targets/simulator/windows/launch.py"),
                "--data-dir",
                str(data),
                "--no-browser",
            ]
            storage_check = (
                Path(__file__).resolve().parents[3] / "tools/check_windows_input_storage.py"
            )
            subprocess.run(
                [
                    str(install / "runtime/python.exe"),
                    "-X",
                    "utf8",
                    str(storage_check),
                    "--app",
                    str(install / "app"),
                ],
                check=True,
                timeout=15,
            )
            results.append(
                "Real Windows input-file sharing conflict, bounded recovery and persistent-error preservation"
            )
            process = subprocess.Popen(command)
            base = ready(process, data)
            state = api(base, "/api/simulation-control")
            assert "fixture" not in state
            assert (
                state["rate"] == 0
                and state["occupancy_mode"] == "fixed"
                and state["occupied_homes"] == 4
            )
            instance = (data / "instance.json").read_bytes()
            subprocess.run(command, check=True, timeout=10)
            assert (data / "instance.json").read_bytes() == instance and process.poll() is None
            results.append("One instance; fully powered startup with clock paused")
            with sync_playwright() as p:
                browser = p.chromium.launch(executable_path=str(args.edge), headless=True)
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(base + "/simulator")
                assert not page.locator("#lift-source, #open-fixture, #switch-source").count()
                results.append("No development fixture controls or connection in Windows setup")
                try:
                    page.wait_for_function("clockState?.introduction?.active")
                except Exception:
                    print("INTRO STATE:", json.dumps(api(base, "/api/introduction")), flush=True)
                    print("INTRO ERRORS:", errors, flush=True)
                    print(
                        "INTRO FAILURE TEXT:",
                        page.locator("#intro-error").text_content(),
                        flush=True,
                    )
                    print("INTRO PAGE:", page.locator("body").inner_text()[:6000], flush=True)
                    page.screenshot(path=str(args.output / "introduction-start-failure.png"))
                    raise
                page.wait_for_function("clockState?.introduction?.ready", timeout=600000)
                page.get_by_role("button", name="Let’s Get Started!", exact=True).click()
                for step in range(1, 6):
                    page.wait_for_function(
                        "n=>document.querySelector('#intro-step')?.innerText==='Step '+n+' of 10'",
                        arg=step + 5,
                    )
                    page.get_by_role("button", name="Next →", exact=True).click()
                page.get_by_role("button", name="Start exploring →", exact=True).wait_for()
                assert page.locator("#intro-step").is_hidden()
                assert page.get_by_role("button", name="Exit tour", exact=True).is_visible()
                page.screenshot(path=str(args.output / "exploration-invitation.png"))
                with page.expect_popup() as opened:
                    page.get_by_role("button", name="Start exploring →", exact=True).click()
                help_phone = opened.value
                help_phone.locator("#own-number").wait_for()
                help_phone.wait_for_function(
                    "document.getElementById('own-number').title.includes('Bill')"
                )
                help_phone.wait_for_timeout(1000)
                assert help_phone.locator("#messages .entry").count() == 0
                (args.output / "empty-handoff.txt").write_text(
                    help_phone.locator("#messages").inner_text(), encoding="utf-8"
                )
                help_phone.screenshot(path=str(args.output / "empty-handoff.png"))
                help_phone.close()
                page.wait_for_function("clockState?.introduction?.phase==='idle'")
                results.append(
                    "Five equipment highlights and direct exploration handoff with registered phone"
                )
                for frame_id, prefix in [("local", "lake"), ("peer", "sand")]:
                    frame = page.frame_locator("#" + frame_id + "-frame")
                    pump = frame.locator("#pump1_running")
                    pump.wait_for(state="visible")
                    pump.click()
                    frame.locator("body").evaluate("()=>faultWork")
                    assert (
                        api(base, "/api/simulation-control")["faults"][prefix]["pump1"]
                        == "no_start"
                    )
                    pump.locator(".outlet-control").click()
                    frame.get_by_role("menuitem", name="100% — Fully blocked", exact=True).click()
                    frame.locator("body").evaluate("()=>faultWork")
                    pump.click()
                    frame.locator("body").evaluate("()=>faultWork")
                    state = api(base, "/api/simulation-control")["faults"][prefix]
                    assert state["pump1"] == "healthy" and state["pump1_blockage"] == 100
                    pump.locator(".outlet-control").click()
                    frame.get_by_role("menuitem", name="0% — Unblocked", exact=True).click()
                    frame.locator("body").evaluate("()=>faultWork")
                    assert (
                        api(base, "/api/simulation-control")["faults"][prefix]["pump1_blockage"]
                        == 0
                    )
                results.append(
                    "Direct motor failure and independent outlet blocking on both station panes"
                )
                # Measure waits between user-paced moments, never the reading time.
                timings = check_preview_timing(page, base)
                results.append(
                    "Preview timings (seconds, excluding reading): " + json.dumps(timings)
                )
                # A Preview belongs to its active episode; ordinary navigation cannot close it.
                # Use the same explicit confirmation as a recipient, not an obsolete raw API call.
                page.goto(base + "/simulator")
                page.locator("#preview-in-use").wait_for(state="visible")
                page.once("dialog", lambda dialog: dialog.accept())
                page.locator("#preview-return").click()
                page.locator("#preview-in-use").wait_for(state="hidden")
                assert not api(base, "/api/introduction")["active"]
                results.append(
                    "Preview held for reading, actual weekly update, STATUS, water restrictions, shutoff and recovery; confirmed dashboard action leaves Preview"
                )
                page.get_by_role("button", name="Guides", exact=True).click()
                assert page.locator("#simulator-guides .guide-card[href]").count() == 7
                page.screenshot(path=str(args.output / "getting-started.png"))
                page.locator("#close-guides").click()
                page.wait_for_function("clockState?.physical")
                assert page.locator(
                    "#distribution-version"
                ).inner_text().strip() == "· Version " + str(
                    json.loads((install / "package.json").read_text())["distribution_version"]
                )
                page.get_by_role("button", name="Guides", exact=True).click()
                page.locator("#simulator-guides").wait_for(state="visible")
                assert page.locator('#simulator-guides a[href^="/guides/"]').count() == 7
                for card in page.locator("#simulator-guides .guide-card[href]").all():
                    assert card.get_attribute("target") == "_blank"
                    with urllib.request.urlopen(base + card.get_attribute("href")) as response:
                        assert response.headers[
                            "Content-Type"
                        ] == "application/pdf" and response.headers[
                            "Content-Disposition"
                        ].startswith("inline;")
                assert page.locator("#simulator-guides .download-label").count() == 0
                assert page.locator("#simulator-guides #replay-introduction").count() == 0
                page.locator("#close-guides").click()
                with page.expect_popup() as popup:
                    page.get_by_role("button", name="New Cellphone", exact=True).click()
                phone = popup.value
                phone.wait_for_load_state()
                phone.locator("#command").fill("STATUS")
                phone.locator("#send").click()
                try:
                    phone.get_by_text("Everything looks good", exact=False).wait_for()
                except Exception:
                    print(
                        "STATUS CONVERSATION:", phone.locator("#messages").inner_text(), flush=True
                    )
                    print(
                        "STATUS CONTROL:",
                        json.dumps(api(base, "/api/simulation-control")),
                        flush=True,
                    )
                    raise
                assert phone.locator("#clear,#latest,#display").count() == 0
                phone.wait_for_function(
                    '()=>{const rows=[...document.querySelectorAll("#messages .entry")];return rows.length&&!rows.at(-1).classList.contains("sent")&&rows.at(-1).innerText.includes("Everything looks good")}'
                )
                # Preserve the conversation; repeated requests and replies must interleave.
                previous_entries = phone.locator("#messages .entry").count()
                for index in range(3):
                    phone.locator("#command").fill("STATUS")
                    phone.locator("#send").click()
                    phone.wait_for_function(
                        'count=>document.querySelectorAll("#messages .entry").length===count',
                        arg=previous_entries + (index + 1) * 2,
                    )
                assert phone.locator("#messages .entry").evaluate_all(
                    '(rows)=>rows.slice(-6).map(r=>r.classList.contains("sent"))'
                ) == [True, False, True, False, True, False]
                settings = api(base, "/api/virtual-system")["settings"]
                settings["homes"] = 6
                api(base, "/api/virtual-system", settings)
                api(base, "/api/simulation-control", {"rate": 3600, "paused": False})
                time.sleep(0.7)
                api(base, "/api/simulation-control", {"paused": True})
                assert api(base, "/api/simulation-control")["run_elapsed_seconds"] > 0
                page.screenshot(path=str(args.output / "dashboard.png"))
                assert page.request.get(base + "/api/backup/download").status == 404
                page.goto(base + "/service?next=setup")
                page.get_by_role("button", name="Sign In to Simulated Monitor", exact=True).click()
                page.locator("#configured").wait_for()
                assert page.get_by_role(
                    "link", name="Add or Remove Monitor", exact=True
                ).is_visible()
                page.goto(base + "/admin#overview")
                page.locator("#partner-status").wait_for(state="visible")
                assert page.locator("#setup-prompt").is_hidden()
                assert page.locator("#setup-steps,#commissioning-enabled,#input-rows").count() == 0
                assert page.request.get(base + "/api/backup/download").status == 404
                results.append(
                    "Configured monitor and paired status visible, retired setup steps and backup route absent"
                )
                assert not errors, errors
                browser.close()
            results.append(
                "Native Edge orientation, Guides, virtual cellphone STATUS, clock and physical settings"
            )
            record = json.loads((install / "package.json").read_text())
            for name, expected in record["sha256"].items():
                with urllib.request.urlopen(base + "/guides/" + name) as response:
                    assert response.headers["Content-Disposition"].startswith("attachment;")
                    content = response.read()
                assert hashlib.sha256(content).hexdigest() == expected
            try:
                urllib.request.urlopen(base + "/api/backup/download")
                raise AssertionError("Anonymous backup accepted")
            except urllib.error.HTTPError as error:
                assert error.code == 404
            try:
                api(base, "/api/windows-exit", {"token": "wrong"})
                raise AssertionError("Unauthorized shutdown accepted")
            except urllib.error.HTTPError as error:
                assert error.code == 403
            results.append(
                "Exact bundled-guide checksums, inline simulator guides, retained native-style downloads and shutdown authorization"
            )
            restored_path = json.loads((data / "lakeside/config.json").read_text())[
                "subscriptions_file"
            ]
            api(base, "/api/simulation", {"lifecycle": "monitor_power", "value": False})
            offline = api(base, "/api/admin", {"action": "diagnostics", "data": {}, "token": ""})
            assert (
                offline["monitor_running"] is False
                and offline["observations"]["source"] == "Windows simulator host"
            )
            api(base, "/api/simulation", {"lifecycle": "monitor_power", "value": True})
            results.append("Powered-off monitor diagnostics use actual Windows host measurements")
            subprocess.run(command + ["--stop"], check=True, timeout=15)
            process.wait(timeout=15)
            process = subprocess.Popen(command)
            base = ready(process, data)
            assert api(base, "/api/virtual-system")["settings"]["homes"] == 6
            assert (data / "orientation.json").exists()
            assert (
                json.loads((data / "lakeside/config.json").read_text())["subscriptions_file"]
                == restored_path
            )
            results.append("Settings and orientation preference persist across process restart")
            if installed:
                before_config = (data / "lakeside/config.json").read_bytes()
                declined = subprocess.run(
                    [str(args.installer), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"],
                    timeout=30,
                )
                assert declined.returncode != 0 and process.poll() is None
                assert (data / "lakeside/config.json").read_bytes() == before_config
                results.append(
                    "Unapproved silent replacement declines without changing installation/data"
                )
                version = json.loads((install / "package.json").read_text())["distribution_version"]
                with winreg.OpenKey(
                    winreg.HKEY_CURRENT_USER, version_key, 0, winreg.KEY_SET_VALUE
                ) as registry:
                    winreg.SetValueEx(
                        registry, "WindowsSimulatorVersion", 0, winreg.REG_DWORD, version + 1
                    )
                subprocess.run(
                    [
                        str(args.installer),
                        "/VERYSILENT",
                        "/SUPPRESSMSGBOXES",
                        "/NORESTART",
                        "/REPLACE=YES",
                        "/LOG=" + str(args.output / "replacement.log"),
                    ],
                    check=True,
                    timeout=90,
                )
                process.wait(timeout=20)
                warning = (args.output / "replacement.log").read_text(encoding="utf-8-sig")
                assert (
                    "Version "
                    + str(version + 1)
                    + " is installed. Version "
                    + str(version)
                    + " is older."
                    in warning
                )
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, version_key) as registry:
                    assert winreg.QueryValueEx(registry, "WindowsSimulatorVersion")[0] == version
                results.append("Older distribution warning recorded; approved rollback permitted")
                assert (data / "lakeside/config.json").read_bytes() == before_config
                assert (install / "runtime/python.exe").exists()
                assert (
                    len(list(desktop.glob("Sun Chelan Shores Simulator Acceptance (Windows)*.lnk")))
                    == 2
                )
                assert conflict.read_bytes() == b"Unrelated shortcut acceptance fixture"
                process = subprocess.Popen(command)
                base = ready(process, data)
                assert api(base, "/api/virtual-system")["settings"]["homes"] == 6
                assert (
                    json.loads((data / "lakeside/config.json").read_text())["subscriptions_file"]
                    == restored_path
                )
                results.append(
                    "Approved replacement stops backend, uninstalls/reinstalls, retains settings and restored list paths"
                )
            # UI stop closes owned phone; the standalone main tab receives the quiet fallback.
            with sync_playwright() as p:
                browser = p.chromium.launch(executable_path=str(args.edge), headless=True)
                page = browser.new_page()
                page.goto(base + "/simulator")
                page.wait_for_function("clockState?.physical")
                with page.expect_popup() as popup:
                    page.get_by_role("button", name="New Cellphone", exact=True).click()
                phone = popup.value
                phone.wait_for_load_state()
                page.once("dialog", lambda dialog: dialog.accept())
                page.get_by_role("button", name="Exit", exact=True).click()
                page.wait_for_function("SimulatorUI.isStopped")
                assert "Simulator stopped" in page.locator("body").inner_text()
                assert phone.is_closed()
                browser.close()
            process.wait(timeout=15)
            process = None
            results.append(
                "Shared Stop Simulator stops pair, closes owned phone and leaves quiet main-tab fallback"
            )
        finally:
            if process is not None:
                if command:
                    subprocess.run(command + ["--stop"], timeout=15)
                try:
                    process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            if installed:
                subprocess.run(
                    [
                        str(install / "unins000.exe"),
                        "/VERYSILENT",
                        "/SUPPRESSMSGBOXES",
                        "/NORESTART",
                        "/LOG=" + str(args.output / "uninstall.log"),
                    ],
                    check=True,
                )
                assert not (install / "runtime/python.exe").exists()
                wait_removed(data)
                results.append("Explicit uninstall removes all simulator-owned state")
                assert list(
                    desktop.glob("Sun Chelan Shores Simulator Acceptance (Windows)*.lnk")
                ) == [conflict]
                assert conflict.read_bytes() == b"Unrelated shortcut acceptance fixture"
                # A reinstall after explicit uninstall is genuinely fresh and offers the introduction.
                subprocess.run(
                    [
                        str(args.installer),
                        "/VERYSILENT",
                        "/SUPPRESSMSGBOXES",
                        "/NORESTART",
                        "/DIR=" + str(install),
                    ],
                    check=True,
                    timeout=90,
                )
                fresh = None
                try:
                    fresh = subprocess.Popen(command)
                    fresh_base = ready(fresh, data)
                    assert api(fresh_base, "/api/introduction")["pending"]
                    assert api(fresh_base, "/api/phone")["subscriber_names"] == {
                        "+12065550101": "Bill"
                    }
                finally:
                    subprocess.run(command + ["--stop"], timeout=15)
                    if fresh is not None:
                        fresh.wait(timeout=20)
                    subprocess.run(
                        [
                            str(install / "unins000.exe"),
                            "/VERYSILENT",
                            "/SUPPRESSMSGBOXES",
                            "/NORESTART",
                        ],
                        check=True,
                        timeout=90,
                    )
                wait_removed(data)
                results.append(
                    "Reinstall after complete uninstall seeds Bill and offers first-visit introduction"
                )
            if conflict is not None and conflict.exists():
                assert conflict.read_bytes() == b"Unrelated shortcut acceptance fixture"
                conflict.unlink()
    report = {
        "environment": platform.platform(),
        "python": sys.version,
        "results": results,
        "limitations": [
            "Existing Windows workstation, not a fresh VM or Sandbox",
            "Unsigned installer; normal GUI replacement dialog, Start-menu/desktop launching, physical reboot and clean-VM acceptance remain manual",
        ],
    }
    (args.output / "results.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
