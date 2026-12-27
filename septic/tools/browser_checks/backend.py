"""Own the private simulator files, child process and readiness checks."""

from tools.browser_checks.common import get, post, wait_for, root
from contextlib import contextmanager
import os, sys, socket, subprocess, tempfile, json
from pathlib import Path
from core.configuration import load
from targets.simulator.simulate import scenario_record
from tests.observations import sand


# Hold both sockets until their distinct loopback ports have been selected.
def configure(folder, scenario):
    with socket.socket() as first, socket.socket() as second:
        for sock in (first, second):
            sock.bind(("127.0.0.1", 0))
        ports = [first.getsockname()[1], second.getsockname()[1]]
    configs = []
    for i, name in enumerate(("config.json", "mountainside-config.json")):
        c = load(root / "targets/simulator" / name)
        sub = folder / str(i)
        sub.mkdir()
        path = sub / "config.json"
        source = sub / "inputs.json"
        c.update(
            volatile_directory=str(sub / "ram"),
            subscriptions_file=str(sub / "phones"),
            counter_snapshot_directory=str(sub / "counters"),
            recipients=[],
            reader_command=[sys.executable, "-m", "core.panel_input_reader", "--config", str(path)],
            simulator_partner_port=ports[1 - i],
        )
        if scenario == "reset-standalone":
            c["panel"]["pump_modes"] = {"pump1": "auto", "pump2": "auto"}
        else:
            c["partner"] = {"number": "", "service": "absent"}
        c["reader"]["input_file"] = str(source)
        c["web"]["port"] = ports[i]
        c["sms_segment_messages"] = False
        path.write_text(json.dumps(c))
        record = {**sand(), "panel_profile": "sand_filter"} if i else scenario_record("normal")
        source.write_text(json.dumps({**record, "selector_position": "NORMAL"}))
        configs.append(c)
    if scenario == "installation":
        (folder / "0/simulator-installation.json").write_text(
            json.dumps([{"installed": False, "generation": 0}] * 2)
        )
    return [f"http://127.0.0.1:{port}" for port in ports], configs


# Reap the child on a restart, normal completion or an exception in a scenario.
def stop(proc):
    proc.terminate()
    try:
        proc.wait(timeout=20)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()


# A restart replaces the owned process without deleting its simulated equipment state.
@contextmanager
def private_pair(scenario):
    with tempfile.TemporaryDirectory(dir="/dev/shm") as td:
        folder = Path(td)
        bases, configs = configure(folder, scenario)

        # Launch only the two temporary station configurations and capture their output.
        def start():
            with (folder / "0/log").open("a") as log:
                return subprocess.Popen(
                    [
                        sys.executable,
                        "start_simulator",
                        "--paired-configs",
                        str(folder / "0/config.json"),
                        str(folder / "1/config.json"),
                    ],
                    cwd=root,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    env={
                        "SEPTIC_SCHEDULE_SEED": "42",
                        **os.environ,
                        "SEPTIC_SIMULATION_CONTROL": str(folder / "shared-clock.json"),
                    },
                )

        # Keep the temporary equipment files while replacing their owning process.
        def restart():
            nonlocal proc
            stop(proc)
            proc = start()

        proc = start()
        try:
            yield bases, configs, restart
        finally:
            stop(proc)
            log = (folder / "0/log").read_text()
            if log:
                Path("/tmp/septic-browser-backend.log").write_text(log)
            if "Traceback" in log:
                print(log[-3000:])


# Read the current token for each action, including after a station change.
def admin(base, action, **data):
    return post(base, "/api/admin", {"action": action, "token": get(base)["token"], "data": data})


# Start with a subscribed administrator on the primary station.
def enroll_owner(base, name="Alice"):
    post(base, "/api/sms/message", {"sender": "2065550101", "message": "SUBSCRIBE " + name})
    admin(base, "administrator", number="2065550101", granted=True)


# Start pairing separately so the review scenario can open its viewer before confirmation.
def begin_pair(bases):
    admin(bases[0], "pair_command", sender="2065550101", command="PAIR ADD 2065550181")


# Confirm only the code actually delivered through the private message queue.
def confirm_pair(bases):
    import re

    # Read the six-digit confirmation from the delivered text.
    def pairing_code():
        messages = get(bases[0], "/api/phone")["messages"]
        for msg in messages:
            match = re.search(r"enter code (\d{6})", msg["message"])
            if match:
                return match[1]

    code = wait_for(pairing_code)
    admin(bases[1], "pair_command", sender="", command="PAIR CONFIRM " + code)


# Wait for both replicated enrollment and fresh readings before the general browser checks.
def enroll_pair(bases):
    enroll_owner(bases[0])
    begin_pair(bases)
    confirm_pair(bases)
    wait_for(lambda: get(bases[1]).get("subscriber_count") == 1, 30)
    wait_for(lambda: get(bases[0])["status"].get("station_link", {}).get("active"), 30)
    for base in bases:
        wait_for(lambda base=base: get(base)["status"]["quality"] == "good")
