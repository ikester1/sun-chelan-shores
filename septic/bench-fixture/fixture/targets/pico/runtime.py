"""Run a real-time station. Only the explicit K.9 boot image may drive command pins."""

import gc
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


class SetupRequested(Exception):
    """Leave the station through its normal output and journal cleanup."""


class Board:
    """Join the configured lab network only. Use the onboard LED for experiment status."""

    setup_button = None

    def __init__(self, name="lakeside"):
        """Set up Wi-Fi and the watchdog only when running on the board."""
        import machine
        import network
        from fixture.targets.pico.internet import Refresh

        # Large browser replies can consume the heap between one-second collections.
        if hasattr(gc, "threshold"):
            gc.threshold(64 * 1024)
        self.name = name
        self.port = 80
        self.reason = "Reset %d" % machine.reset_cause()
        config = read("wifi.json", {})
        self.ssid = config.get("ssid")
        self.password = config.get("password")
        self.refresh = Refresh(read("zone.json"), config.get("zone"))
        self.retry = 0
        self.attempts = 0
        if hasattr(network, "hostname"):
            network.hostname(name)
        self.wlan = network.WLAN(network.WLAN.IF_STA)
        self.wlan.active(True)
        self.led = machine.Pin("LED", machine.Pin.OUT, value=0)
        self.lit = False
        self.watchdog = machine.WDT(timeout=8000)

    def heartbeat(self, app) -> None:
        """Pulse from the last station tick without delaying sampling or replaying missed beats."""
        on = False
        if app.plan.state == "running":
            phase = 1000 + time.ticks_diff(time.ticks_ms(), app.run.deadline)
            on = 0 <= phase < 75 or (bool(app.tank.faults) and 175 <= phase < 250)
        if on != self.lit:
            self.led.value(on)
            self.lit = on

    def _reconnect(self, second: int) -> None:
        """Give DHCP two attempts before cycling the radio between station readings."""
        if not self.ssid or second < self.retry:
            return
        self.retry = second + 30
        if self.attempts >= 2:
            try:
                self.wlan.disconnect()
            except OSError:
                pass  # A failed leave must not prevent the radio reset.
            self.wlan.active(False)
            self.attempts = 0
            self.retry = second + 1
            return
        self.attempts += 1
        if not self.wlan.active():
            self.wlan.active(True)
        # Prefer low latency on a powered bench, including after the radio has cycled.
        if hasattr(self.wlan, "PM_NONE"):
            try:
                self.wlan.config(pm=self.wlan.PM_NONE)
            except (OSError, ValueError):
                pass  # A driver without this setting can still join with its defaults.
        self.wlan.connect(self.ssid, self.password)

    def service(self, app, advanced):
        """Feed only on station progress and reconnect without restarting the appliance."""
        if advanced:
            self.watchdog.feed()
        if app.setup_at is not None and time.ticks_diff(time.ticks_ms(), app.setup_at) >= 0:
            if app.test_requested:
                raise SetupRequested("service")
            raise SetupRequested()
        if self.setup_button and self.setup_button.requested(app):
            raise SetupRequested()
        self.heartbeat(app)
        if not self.wlan.isconnected():
            self._reconnect(app.tank.second)
            return None, ()
        self.attempts = self.retry = 0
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


def main(name, k9=False, setup_button=None):
    """Cover construction as well as the loop because startup emits the first command."""
    trial = sys.platform != "rp2"
    outputs = k9_outputs(name) if k9 else None
    app = None
    try:
        from fixture.setup.boot import hostname

        platform = Workstation() if trial else Board(hostname(name) if k9 else name)
        platform.setup_button = setup_button
        app = Appliance(trial, platform.reason, name, outputs)
        try:
            serve(app, platform, trial)
        finally:
            if not trial:
                platform.led.value(0)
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
    window = time.ticks_ms()
    working = 0
    retry = 0
    try:
        while True:
            start = time.ticks_ms()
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
            # Measure loop work, excluding the cooperative sleep and its background work.
            end = time.ticks_ms()
            working += time.ticks_diff(end, start)
            elapsed = time.ticks_diff(end, window)
            if elapsed >= 5000:
                app.busy = (100 * working + elapsed // 2) // elapsed
                window = end
                working = 0
            time.sleep_ms(4)
    finally:
        if server:
            server.close()
