"""Supervised K.9 commissioning. No station, history, raw GPIO or automatic sequence."""

import binascii
import json
import os
import sys
import time

from fixture.setup.boot import BENCH_HOSTNAME
from fixture.targets.pico.adapter import Outputs
from fixture.targets.pico.server import Client, Server, chunks, headers
from fixture.targets.pico.storage import encode, read

ALL = 4095
HOLD_MS = 30000


def _pattern(action, channel, phase):
    """Only the two Lakeside transitions may change a live command without clearing."""
    if type(channel) is not int or not 0 <= channel < 12:
        raise ValueError()
    if phase == "base" and action == "add":
        return 0x141
    if phase == "add" and action == "remove":
        return 0x140
    if phase == "off":
        choices = {"solo": 1 << channel, "others": ALL ^ (1 << channel), "all": ALL, "base": 0x140}
        if action in choices:
            return choices[action]
    raise ValueError()


class Bench:
    """The Pico alone owns the pins and the non-renewable deadline for each reading."""

    def __init__(self, outputs, boot_id, clock=time):
        """Start a new session with no remembered selection or pending operation."""
        self.outputs = outputs
        self.clock = clock
        self.boot_id = boot_id
        self.revision = 0
        self.deadline = None
        self.phase = "off"
        self.channel = 0
        self.stop()

    def stop(self) -> None:
        """Invalidate even outstanding starts when STOP arrives before them."""
        self.outputs.clear()
        self.deadline = None
        self.phase = "off"
        self.revision += 1

    def remaining(self) -> int:
        """Use wrap-safe ticks independently of browser polls and wall time."""
        if self.deadline is None:
            return 0
        left = self.clock.ticks_diff(self.deadline, self.clock.ticks_ms())
        if left <= 0:
            self.stop()
            return 0
        return left

    def snapshot(self) -> dict:
        """Report commands only. No terminal voltage can be read by the Pico."""
        left = self.remaining()
        return dict(
            boot=self.boot_id,
            revision=self.revision,
            tick=self.clock.ticks_ms(),
            phase=self.phase,
            channel=self.channel,
            word=self.outputs.word,
            left=left,
        )

    def control(self, cmd: dict) -> int:
        """Reject stale, delayed and repeated starts. A stop never needs a fresh page."""
        if not isinstance(cmd, dict):
            return 400
        action = cmd.get("action")
        if action == "stop":
            self.stop()
            return 200
        self.remaining()
        now = self.clock.ticks_ms()
        if not self._fresh(cmd, now):
            return 409
        try:
            word = _pattern(action, cmd.get("channel"), self.phase)
        except (TypeError, ValueError):
            return 400
        self._apply(word, action, cmd["channel"], now)
        return 200

    def _fresh(self, cmd, now):
        """A tap must refer to a current reading from this boot, not a cached tab."""
        tick = cmd.get("tick")
        return (
            cmd.get("boot") == self.boot_id
            and cmd.get("revision") == self.revision
            and type(tick) is int
            and tick >= 0
            and 0 <= self.clock.ticks_diff(now, tick) <= 3000
        )

    def _apply(self, word, action, channel, now):
        """Clear every pin on partial failure, even if a driver raises mid-write."""
        self.deadline = self.clock.ticks_add(now, HOLD_MS)
        try:
            for n, pin in enumerate(self.outputs.pins):
                if (word ^ self.outputs.word) & (1 << n):
                    pin.value((word >> n) & 1)
        except BaseException:
            self.stop()
            raise
        self.outputs.word = word
        self.phase = action
        self.channel = channel
        self.revision += 1


def _headers(raw, hosts):
    """Use the fixture's same-origin checks with a smaller command budget."""
    status, path, size = headers(raw, hosts)
    if size > 384:
        return 413, None, 0
    return status, path, size


def _response(app, path, body):
    """Serve only the commissioning page, its script and the bounded controls."""
    if path == "/":
        return 200, "text/html", chunks("bench.html")
    if path == "/bench.js":
        return 200, "text/javascript", chunks("bench.js")
    if path == "/api/control":
        status = app.control(json.loads(bytes(body).decode()))
    elif path == "/api/live":
        status = 200
    else:
        return 404, "application/json", b"{}"
    return status, "application/json", encode(app.snapshot())


class BenchClient(Client):
    """Exclude the station control, file export and paging handlers."""

    _headers = staticmethod(_headers)
    _response = staticmethod(_response)


class BenchServer(Server):
    """Reuse the nonblocking device transport with the bench-only routes."""

    client_type = BenchClient


def _serve(app, board):
    """Clear on radio loss before reconnecting. Feeding the watchdog requires loop progress."""
    server = None
    address = None
    second = 0
    due = time.ticks_ms()
    try:
        while True:
            app.remaining()
            board.watchdog.feed()
            current = board.wlan.ifconfig()[0] if board.wlan.isconnected() else None
            if current != address:
                app.stop()
                if server:
                    server.close()
                    server = None
                address = current
            if current:
                board.retry = board.attempts = 0
                if not server:
                    server = BenchServer(current, 80, (current, board.name, board.name + ".local"))
                server.service(app)
            elif time.ticks_diff(time.ticks_ms(), due) >= 0:
                due = time.ticks_add(time.ticks_ms(), 1000)
                second += 1
                try:
                    board._reconnect(second)
                except OSError:
                    pass
            time.sleep_ms(10)
    finally:
        app.stop()
        if server:
            server.close()


def main() -> None:
    """Only an explicit USB installation may run these controls on the board."""
    if sys.platform != "rp2" or "Pico 2 W" not in os.uname().machine:
        raise ValueError("Bench Test requires a Pico 2 W")
    import machine

    outputs = Outputs(machine.Pin)
    try:
        if not read("wifi.json", {}).get("ssid"):
            from fixture.setup.portal import run

            run(None, False)
            return
        from fixture.targets.pico.runtime import Board

        app = Bench(outputs, binascii.hexlify(os.urandom(12)).decode())
        board = Board(BENCH_HOSTNAME)
        _serve(app, board)
    finally:
        outputs.clear()
