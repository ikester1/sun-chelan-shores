"""Keep workstation fixtures and each Pico trial separate, independent of the simulator launchers."""

import argparse
import fcntl
import os
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parents[1]
TRIAL = __name__ == "__main__" and sys.argv[2:3] == ["--pico"]
SAND = TRIAL and sys.argv[3:] == ["sandfilter"]
NAME = "sandfilter" if SAND else "lakeside"
LABEL = "Sand Filter" if SAND else "Lakeside"
PORT = 8093 if SAND else 8092
RUNTIME = HERE.parent / ".local" / ("pico-sandfilter" if SAND else "pico" if TRIAL else "fixture")
SOCKET = RUNTIME / "console"
PANE = f"={NAME}:0.0"
CONSOLE = [sys.executable, "-B", str(HERE / "fixture/targets/workstation/adapter.py")]


def tmux(*args):
    """Keep the fixture apart from personal sessions and user tmux settings."""
    return ["tmux", "-S", str(SOCKET), "-f", "/dev/null", *args]


def running() -> bool:
    """Distinguish an absent session from failure to access an existing one."""
    if not SOCKET.exists():
        return False
    result = subprocess.run(tmux("has-session", "-t", f"={NAME}"), capture_output=True, text=True)
    if result.returncode == 0:
        return True
    if not SOCKET.exists() or "no server running" in result.stderr:
        return False
    raise RuntimeError(result.stderr.strip())


def stop() -> None:
    """Let the workstation handle its usual terminal interrupt and clean up its files."""
    subprocess.run(tmux("send-keys", "-t", PANE, "C-c"), check=True)
    deadline = time.monotonic() + 5
    while True:
        try:
            if not running():
                break
        except RuntimeError:
            # The last pane can disappear during has-session. Confirm absence on a
            # fresh probe before allowing a replacement to reuse this socket.
            if time.monotonic() >= deadline:
                raise
        if time.monotonic() > deadline:
            raise RuntimeError("Fixture did not exit. Check the fixture console.")
        time.sleep(0.05)
    print(f"STOPPED: {LABEL} Pico trial" if TRIAL else "STOPPED: Workstation fixtures")


def start(seed: int, port: int) -> None:
    """Verify that the station reached the first input prompt."""
    subprocess.run(
        tmux(
            "new-session",
            "-d",
            "-s",
            "lakeside",
            "-x",
            "128",
            "-y",
            "30",
            "--",
            *CONSOLE,
            "--console-socket",
            str(SOCKET),
            "--seed",
            str(seed),
            "--web-port",
            str(port),
        ),
        check=True,
    )
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        pane = subprocess.run(
            tmux("capture-pane", "-t", PANE, "-p"), capture_output=True, text=True
        )
        if pane.returncode:
            raise RuntimeError(
                "Fixture exited during startup. Check the fixture port or try ./start_fixture --port 8091."
            )
        if "Lakeside>" in pane.stdout:
            subprocess.run(
                tmux(
                    "set-option",
                    "-t",
                    "lakeside",
                    "status-right",
                    "detach to keep running | quit to end ",
                ),
                check=True,
            )
            url = next(
                line for line in pane.stdout.splitlines() if line.startswith("http://localhost:")
            )
            (RUNTIME / "url").write_text(url.strip())
            print(url)
            print(
                f"STARTED: Lakeside and Sand Filter in Standby, seed {seed} and {seed + 1}, station inputs only"
            )
            return
        time.sleep(0.05)
    raise RuntimeError("Fixture prompt did not appear. Use ./start_fixture to inspect the console.")


def options(action, args):
    """Match the simulator's automation flags while keeping the demo independent."""
    description = (
        "Start both stations or reconnect to the Lakeside console. Type detach to leave the run open."
        if action == "start"
        else "End this checkout's workstation fixtures and discard both runs."
    )
    parser = argparse.ArgumentParser(
        prog=action + "_fixture", description=description, allow_abbrev=False
    )
    parser.add_argument(
        "--pico",
        nargs="?",
        const="lakeside",
        choices=("lakeside", "sandfilter"),
        help="Run a separate real-time MicroPython trial (default Lakeside)",
    )
    if action == "start":
        group = parser.add_mutually_exclusive_group()
        group.add_argument(
            "--replace", action="store_true", help="Discard the current run and start fresh"
        )
        group.add_argument(
            "--demo", action="store_true", help="Run a separate short demonstration and exit"
        )
        parser.add_argument(
            "--non-interactive",
            action="store_true",
            help="Start detached without opening the console",
        )
        parser.add_argument(
            "--port", type=int, default=8090, help="Local browser port for a new run (default 8090)"
        )
        parser.add_argument("--seed", type=int, help="Household seed for a new run (default 1)")
    opts = parser.parse_args(args)
    if opts.pico and args not in (["--pico"], ["--pico", opts.pico]):
        parser.error(
            "Use --pico or --pico sandfilter alone. Clock, seed and port options apply only to the workstation fixture."
        )
    return opts


def launch(opts, detached) -> int:
    """Preserve a running experiment unless the owner explicitly selected replacement."""
    seed = opts.seed if opts.seed is not None else 1
    if not running():
        start(seed, opts.port)
    elif opts.replace:
        # Check the drawings and station startup before discarding the old run.
        subprocess.run(
            [*CONSOLE, "--seed", str(seed)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            check=True,
        )
        stop()
        start(seed, opts.port)
    else:
        print("ALREADY_RUNNING: Workstation fixtures")
        if (RUNTIME / "url").exists():
            print((RUNTIME / "url").read_text())
        if detached or opts.seed is not None:
            print("APPROVAL_REQUIRED: Discard both runs and start fresh with --replace?")
            print("Use ./start_fixture in a terminal to resume the existing console.")
            return 2
    return 0


def main(action, args) -> int:
    """Serialize launch and stop operations, then release the lock before attaching."""
    opts = options(action, args)
    if action == "start" and opts.demo:
        seed = [] if opts.seed is None else ["--seed", str(opts.seed)]
        return subprocess.call([*CONSOLE, "--demo", *seed])
    RUNTIME.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (RUNTIME / "launch.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if action == "stop":
            if running():
                stop()
            else:
                print(
                    "ALREADY_STOPPED: No Pico trial is running"
                    if TRIAL
                    else "ALREADY_STOPPED: No workstation fixtures are running"
                )
            return 0
        if TRIAL:
            if not running():
                from pico_trial import start_trial

                start_trial(tmux, RUNTIME, NAME, PORT)
            print(f"{LABEL} Pico trial · real time · outputs disconnected")
            print(f"http://localhost:{PORT}/")
            return 0
        detached = opts.non_interactive or not (sys.stdin.isatty() and sys.stdout.isatty())
        result = launch(opts, detached)
        if result:
            return result
    if detached:
        print("Run ./start_fixture in a terminal to connect, or ./stop_fixture to end the run.")
    else:
        sys.stdout.flush()
        os.execvp("tmux", tmux("attach-session", "-t", f"={NAME}"))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1], sys.argv[2:]))
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        sys.exit(f"FAILED: {exc}")
