"""Run a real-time station. Only the explicit K.9 boot image may request GPIO."""

import os
import sys
import time

from fixture.targets.pico.adapter import Outputs
from fixture.targets.pico.appliance import Appliance
from fixture.targets.pico.calendar import EPOCH
from fixture.targets.pico.server import Server
from fixture.targets.pico.storage import read


class Workstation:
    """Substitute the host clock and a private network interface for board peripherals."""

    def __init__(self):
        """Use only the local port chosen by the launcher."""
        self.port = int(os.getenv("FIXTURE_PORT") or "8092")
        self.zone = os.getenv("FIXTURE_ZONE") or "America/Los_Angeles"
        self.reason = "Trial startup"
        self.due = 0

    def service(self, app, advanced):
        """Read host time through the same correction and scheduling path as NTP."""
        if app.tank.second >= self.due:
            self.due = app.tank.second + 3600
            app.synchronize(int(time.time()) + EPOCH, self.zone)
        return "127.0.0.1", ("127.0.0.1:%d" % self.port, "localhost:%d" % self.port)


class Board:
    """Join the configured lab network only. No access point, pin or remote shell."""

    def __init__(self, name="lakeside"):
        """Set up Wi-Fi and the watchdog only when running on the board."""
        import machine
        import network
        from fixture.targets.pico.internet import Refresh

        self.name = name
        self.port = 80
        self.reason = "Reset %d" % machine.reset_cause()
        config = read("wifi.json", {})
        self.ssid = config.get("ssid")
        self.password = config.get("password")
        self.refresh = Refresh(read("zone.json"), config.get("zone"))
        self.retry = 0
        if hasattr(network, "hostname"):
            network.hostname(name)
        self.wlan = network.WLAN(network.WLAN.IF_STA)
        self.wlan.active(True)
        self.watchdog = machine.WDT(timeout=8000)

    def service(self, app, advanced):
        """Feed only on station progress and reconnect without restarting the appliance."""
        if advanced:
            self.watchdog.feed()
        if not self.wlan.isconnected():
            if self.ssid and app.tank.second >= self.retry:
                self.retry = app.tank.second + 30
                self.wlan.connect(self.ssid, self.password)
            return None, ()
        address, _, _, dns = self.wlan.ifconfig()
        self.refresh.service(app, dns)
        return address, (address, self.name, self.name + ".local")


def k9_outputs(name):
    """Start GP0–GP11 low before Wi-Fi setup, only on a dedicated Pico 2 W."""
    if sys.platform != "rp2" or "Pico 2 W" not in os.uname().machine:
        raise ValueError("K.9 outputs require a Pico 2 W")
    if name not in ("lakeside", "sandfilter"):
        raise ValueError("Unknown K.9 station")
    from machine import Pin

    return Outputs(Pin, sand=name == "sandfilter")


def main(name, k9=False):
    """Cover construction as well as the loop because startup emits the first command."""
    trial = sys.platform != "rp2"
    outputs = k9_outputs(name) if k9 else None
    app = None
    try:
        platform = Workstation() if trial else Board(name)
        app = Appliance(trial, platform.reason, name, outputs)
        serve(app, platform, trial)
    except KeyboardInterrupt:
        pass
    finally:
        if app is not None:
            app.close()
        elif outputs is not None:
            outputs.clear()


def listen(address, platform, hosts, app):
    """Report the station IP over USB once the listener is ready."""
    server = Server(address, platform.port, hosts)
    print(
        "%s ready at http://%s:%d/ - outputs %s"
        % (app.tank.name, address, platform.port, app.run.outputs.mode)
    )
    return server


def serve(app, platform, trial):
    """Recover the board listener independently from progress through the station."""
    server = None
    bound = None
    retry = 0
    try:
        while True:
            advanced = app.service()
            try:
                address, hosts = platform.service(app, advanced)
                if server and bound != address:
                    server.close()
                    server = None
                if address and server is None and app.tank.second >= retry:
                    server = listen(address, platform, hosts, app)
                    bound = address
                if server:
                    server.service(app)
            except OSError:
                if trial and server is None:
                    raise
                if server:
                    server.close()
                    server = None
                retry = app.tank.second + 3
            time.sleep_ms(4)
    finally:
        if server:
            server.close()
