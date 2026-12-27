"""Run the installed demonstration, open its guides, or stop its own backend."""

import argparse
import ctypes
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


# Use one Windows helper for native setup and WSL's explicit browser-launch link.
# The homeowner Preview is the default first screen; the full simulator has its own shortcut.
def open_simulator(url, page="welcome"):
    try:
        subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(Path(__file__).with_name("open-browser.ps1")),
                "-Url",
                url + "/" + page,
            ],
            check=True,
            timeout=15,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError):
        webbrowser.open_new(url + "/" + page)


# Start only after both local servers respond; do not show an unusable browser page.
def open_when_ready(url, other, stop, page="welcome"):
    for _ in range(100):
        if stop.wait(0.1):
            return
        try:
            for base in (url, other):
                with urllib.request.urlopen(
                    base + "/api/simulation-control", timeout=0.5
                ) as response:
                    json.load(response)
            open_simulator(url, page)
            return
        except OSError:
            pass


# CLI switches support controlled tests without opening a browser or touching user data.
def main():
    global DATA
    from targets.simulator.windows import runtime, storage

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=runtime.data_directory())
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--stop", action="store_true")
    parser.add_argument("--guide", choices=("hoa", "monitor"))
    parser.add_argument("--page", choices=("welcome", "simulator"), default="welcome")
    args = parser.parse_args()
    DATA = args.data_dir.resolve()
    if args.guide:
        name = "hoa-system-operating-manual.pdf" if args.guide == "hoa" else "monitor_guide.pdf"
        os.startfile(ROOT / "docs/guides" / name)
        return 0
    control = DATA / "instance.json"
    if args.stop:
        if control.exists():
            record = json.loads(control.read_text())
            request = urllib.request.Request(
                record["url"] + "/api/windows-exit",
                data=json.dumps({"token": record["token"]}).encode(),
                headers={"Content-Type": "application/json"},
            )
            try:
                with urllib.request.urlopen(request, timeout=5):
                    pass
            except OSError:
                pass
            for _ in range(100):
                try:
                    with storage.lock_file(DATA / "launcher.lock", blocking=False):
                        return 0
                except BlockingIOError:
                    time.sleep(0.1)
            raise RuntimeError("The simulator is still closing. Wait and try again.")
        return 0
    DATA.mkdir(parents=True, exist_ok=True)
    try:
        with storage.lock_file(DATA / "launcher.lock", blocking=False):
            selected = runtime.ports()
            paths, session = runtime.prepare(ROOT, DATA, selected)
            stop = threading.Event()
            token = secrets.token_hex(24)
            url = "http://127.0.0.1:" + str(selected[0])
            storage.replace_durable(control, json.dumps({"url": url, "token": token}))
            log = (DATA / "simulator.log").open("w", encoding="utf-8", buffering=1)
            sys.stdout = sys.stderr = log
            os.chdir(ROOT)
            try:
                if not args.no_browser:
                    threading.Thread(
                        target=open_when_ready,
                        args=(url, "http://127.0.0.1:" + str(selected[1]), stop, args.page),
                        daemon=True,
                    ).start()
                from targets.simulator.interactive_pair import run

                return run(
                    paths,
                    stop_event=stop,
                    handler_factory=runtime.handler_factory(ROOT, DATA, stop, token),
                    on_stop=lambda: storage.replace_durable(
                        control, json.dumps({"url": url, "token": token, "stopping": True})
                    ),
                )
            finally:
                control.unlink(missing_ok=True)
    except BlockingIOError:
        for _ in range(100):
            if control.exists():
                record = json.loads(control.read_text())
                if not record.get("stopping"):
                    if not args.no_browser:
                        open_simulator(record["url"], args.page)
                    return 0
            try:
                with storage.lock_file(DATA / "launcher.lock", blocking=False):
                    pass
            except BlockingIOError:
                time.sleep(0.1)
                continue
            return main()
        raise RuntimeError(
            "The previous simulator is still closing. Wait and start again."
        ) from None


# Keep the original traceback visible without opening a dialog during unattended checks.
def _show_startup_error(error: Exception) -> None:
    if sys.platform != "win32" or "--no-browser" in sys.argv:
        return
    ctypes.windll.user32.MessageBoxW(
        None,
        "The simulator could not start.\n\n"
        + str(error)
        + "\n\nThe diagnostic log is in your local SunChelan\\SepticSimulator data folder.",
        "Sun Chelan Shores Septic Simulator",
        0x10,
    )


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        import traceback

        traceback.print_exc()
        _show_startup_error(error)
        raise SystemExit(1) from error
