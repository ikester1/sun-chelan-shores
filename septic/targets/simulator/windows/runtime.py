"""Standalone Windows host: private simulation state and local browser integration."""

import ctypes
import json
import os
from pathlib import Path
import secrets
import shutil
import socket


# Keep evaluation data separate from source checkouts, WSL and installed program files.
def data_directory():
    return Path(os.environ["LOCALAPPDATA"]) / "SunChelan" / "SepticSimulator"


# Observe the actual Windows host without inventing Linux measurements or hardware health.
def observations(config):
    from ctypes import wintypes

    class Memory(ctypes.Structure):
        _fields_ = [("length", wintypes.DWORD), ("load", wintypes.DWORD)] + [
            (key, ctypes.c_ulonglong)
            for key in (
                "total",
                "available",
                "page_total",
                "page_available",
                "virtual_total",
                "virtual_available",
                "extended",
            )
        ]

    memory = Memory()
    memory.length = ctypes.sizeof(memory)
    result = {
        "source": "Windows simulator host",
        "boot_id": str(os.getpid()),
        "errors": {},
        "files": {},
    }
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
        result["ram"] = {"total_bytes": memory.total, "available_bytes": memory.available}
    for key, path in (
        ("storage", config["subscriptions_file"]),
        ("temporary", config["volatile_directory"]),
    ):
        directory = Path(path)
        while not directory.exists():
            directory = directory.parent
        total, used, free = shutil.disk_usage(directory)
        result[key] = {"total_bytes": total, "free_bytes": free, "path": str(directory)}
    return result


# Find an adjacent loopback pair without reusing development ports or other applications.
def ports():
    for port in range(18088, 18188, 2):
        sockets = []
        try:
            for number in (port, port + 1):
                stream = socket.socket()
                sockets.append(stream)
                stream.bind(("127.0.0.1", number))
            return port, port + 1
        except OSError:
            pass
        finally:
            for stream in sockets:
                stream.close()
    raise RuntimeError("No free local simulator ports; close an older simulator and try again.")


# Refresh only runtime/network paths; preserve existing role-specific settings and subscriptions.
def prepare(root, data, selected_ports):
    from core.configuration import load, write
    from core.storage import replace_durable

    data = Path(data)
    data.mkdir(parents=True, exist_ok=True)
    session = data / "session"
    session.mkdir(exist_ok=True)
    os.environ["SEPTIC_SIMULATION_CONTROL"] = str(session / "clock.json")
    os.environ["SEPTIC_VIRTUAL_SYSTEM"] = str(data / "virtual-system.json")
    (session / "clock.json").unlink(missing_ok=True)
    paths = []
    from core.durable_records import present
    from core.configuration import anchor_path

    new_install = (
        not present(data / "lakeside/config.json")
        and not present(anchor_path(data / "lakeside/config.json"))
        and not (data / "lakeside/subscribers.txt.established").exists()
    )
    for i, template in enumerate(("config.json", "mountainside-config.json")):
        folder = data / ("lakeside" if i == 0 else "sand-filter")
        folder.mkdir(exist_ok=True)
        path = folder / "config.json"
        fresh = (
            not present(path)
            and not present(anchor_path(path))
            and not (folder / "subscribers.txt.established").exists()
            and not (folder / "counters/software-starts.json").exists()
        )
        config = load(path if not fresh else root / "targets/simulator" / template)
        if fresh:
            config.update(
                subscriptions_file=str(folder / "subscribers.txt"),
                counter_snapshot_directory=str(folder / "counters"),
            )
        for key in ("subscriptions_file", "counter_snapshot_directory"):
            if not Path(config[key]).resolve().is_relative_to(data.resolve()):
                raise ValueError("Saved simulator data must remain in its private data folder")
        config.update(
            volatile_directory=str(session / str(i)),
            simulator_partner_port=selected_ports[1 - i],
            simulator_preferences_file=str(data / "orientation.json"),
        )
        config["web"].update(host="127.0.0.1", port=selected_ports[i])
        config["reader"]["input_file"] = str(session / (str(i) + "-inputs.json"))
        if fresh:
            config["recipients"] = []
        write(path, config)
        paths.append(path)
        if fresh and i == 0 and not Path(config["subscriptions_file"]).exists():
            from core.subscriptions import from_config

            phones = from_config(config)
            phones.command("+12065550101", "SUBSCRIBE Bill")
            phones.command("+12065550101", "UPDATES ON")
    preference = data / "orientation.json"
    if new_install and not preference.exists():
        replace_durable(
            preference, json.dumps({"introduction_pending": True, "seen": False}) + "\n"
        )
    return paths, session


# Extend only the Windows host with orientation, approved guides and owned-instance shutdown.
def handler_factory(root, data, stop, token):
    # Bind one handler per station without altering the shared visitor or monitor API.
    def decorate(base):
        class WindowsHandler(base):
            # Require same-origin requests; stopping additionally requires the private instance token.
            def do_POST(self):
                if self.path != "/api/windows-exit":
                    return super().do_POST()
                host = self.headers.get("Host", "")
                allowed = {
                    "127.0.0.1:" + str(self.server.server_port),
                    "localhost:" + str(self.server.server_port),
                }
                if (
                    host not in allowed
                    or self.headers.get("Origin", "http://" + host) != "http://" + host
                ):
                    return self.send_body("{}", 403)
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 0 < length <= 1024:
                        raise ValueError("Invalid request")
                    value = json.loads(self.rfile.read(length))
                    if self.path == "/api/windows-exit":
                        if not secrets.compare_digest(str(value.get("token", "")), token):
                            return self.send_body("{}", 403)
                        self.send_body("{}")
                        from targets.simulator.adapter import PAIR_CLOCK

                        if PAIR_CLOCK is not None:
                            PAIR_CLOCK.stop_simulator()
                        else:
                            stop.set()
                        return
                except (ValueError, TypeError):
                    return self.send_body("{}", 400)

        return WindowsHandler

    return decorate
