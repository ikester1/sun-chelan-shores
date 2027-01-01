"""Build and service checks with exclusive ownership of the twelve K.9 signals."""

import binascii
import json
import os
import sys
import time

from fixture.setup.boot import BENCH_HOSTNAME, BUILD, SERVICE, ROLES, change_mode, hostname
from fixture.targets.pico.adapter import Outputs
from fixture.targets.pico.das import ALL, GUIDE, Guide, STANDBY
from fixture.targets.pico.server import Client, Server, chunks, headers
from fixture.targets.pico.storage import encode, replace

WALK_MS = 24000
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

    def __init__(self, outputs, boot_id, clock=time, role=None):
        """Start a new session with no remembered selection or pending operation."""
        self.role = role
        self.held = role is not None
        self.restarting = None
        self.restart_at = None
        self.guide = None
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
        if self.guide and self.guide.phase == "on":
            self.guide.phase = "retry"
        self.deadline = None
        self.phase = "off"
        self.revision += 1

    def link_changed(self) -> None:
        """Require a new service decision after radio loss or a changed address."""
        self.stop()
        if self.role:
            self.held = True
            self.guide = None

    def remaining(self) -> int:
        """Use wrap-safe ticks independently of browser polls and wall time."""
        if self.deadline is None:
            return 0
        left = self.clock.ticks_diff(self.deadline, self.clock.ticks_ms())
        if left <= 0:
            self.stop()
            return 0
        if self.phase == "walk":
            self._walk(WALK_MS - left)
        return left

    def _walk(self, elapsed: int) -> None:
        """One Pico-timed pass. Never skip the dark gap or catch up missed steps."""
        step, offset = divmod(elapsed, 2000)
        if step > self.channel + 1 or (step != self.channel and self.outputs.word):
            self.stop()
            return
        self.channel = step
        word = 1 << step if offset < 1500 else 0
        if word != self.outputs.word:
            self._write(word)

    def snapshot(self) -> dict:
        """Report commands only. No terminal voltage can be read by the Pico."""
        left = self.remaining()
        return dict(
            boot=self.boot_id,
            role=self.role,
            held=self.held,
            restarting=self.restarting,
            guide=(
                dict(step=self.guide.step, phase=self.guide.phase, target=self.guide.target())
                if self.guide
                else None
            ),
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
        if self.restarting or not self._fresh(cmd, self.clock.ticks_ms()):
            if action == "mismatch":
                # Even a delayed report should remove the signal, never advance the guide.
                self.stop()
            return 409
        try:
            self._dispatch(action, cmd)
        except (TypeError, ValueError, KeyError):
            return 400
        return 200

    def _dispatch(self, action: str, cmd: dict) -> None:
        """Keep recovery, guided tests and manual patterns mutually exclusive."""
        if action in ("commission", "return", "resume", "setup"):
            self._transition(action, cmd)
        elif self.held:
            raise ValueError()
        elif self.guide or action in GUIDE:
            self._guided(action)
        elif action == "walk":
            if self.phase != "off" or cmd.get("confirm") is not True:
                raise ValueError()
            self.signal(1, "walk", 0)
        elif action == "standby" and self.phase == "off" and self.role:
            self.signal(STANDBY[self.role], action, 0)
        else:
            if self.role == "sandfilter" and action == "base":
                raise ValueError()
            word = _pattern(action, cmd.get("channel"), self.phase)
            self.signal(word, action, cmd["channel"])

    def _guided(self, action: str) -> None:
        """Canceling a guide clears the outputs and discards only this check's progress."""
        if action == "begin" and self.phase == "off" and not self.guide:
            self.guide = Guide(self.role)
            self.revision += 1
        elif action == "finish" and self.guide:
            self.stop()
            self.guide = None
        elif self.guide:
            self.guide.apply(self, action)
        else:
            raise ValueError()

    def _transition(self, action: str, cmd: dict) -> None:
        """A fresh confirmation can commission once or return only to the saved station."""
        if cmd.get("confirm") is not True or self.phase != "off" or self.guide:
            raise ValueError()
        self.stop()
        if action == "resume" and self.held:
            self.held = False
            return
        if action == "setup":
            replace("setup-request.json", True)
            self.restarting = "setup"
        else:
            if action == "commission" and not self.role and cmd.get("station") in ROLES:
                target = cmd["station"]
                change_mode(BUILD, target)
            elif action == "return" and self.role:
                target = self.role
                change_mode(SERVICE + target, target)
            else:
                raise ValueError()
            self.restarting = hostname(target)
        self.restart_at = self.clock.ticks_add(self.clock.ticks_ms(), 1500)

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

    def signal(self, word: int, action: str, channel: int) -> None:
        """Start one bounded pattern without extending the deadline during its steps."""
        duration = WALK_MS if action == "walk" else HOLD_MS
        self.deadline = self.clock.ticks_add(self.clock.ticks_ms(), duration)
        self._write(word)
        self.phase = action
        self.channel = channel
        self.revision += 1

    def _write(self, word: int) -> None:
        """Clear every pin on partial failure, even if a driver raises mid-write."""
        try:
            for n, pin in enumerate(self.outputs.pins):
                if (word ^ self.outputs.word) & (1 << n):
                    pin.value((word >> n) & 1)
        except BaseException:
            self.stop()
            raise
        self.outputs.word = word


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


def _restart(app, board) -> bool:
    """Allow the acknowledged browser command to finish before rebooting."""
    if app.restart_at is not None:
        return time.ticks_diff(time.ticks_ms(), app.restart_at) >= 0
    if board.setup_button and board.setup_button.requested():
        app.stop()
        replace("setup-request.json", True)
        return True
    return False


def _serve(app, board):
    """Clear on radio loss before reconnecting. Feeding the watchdog requires loop progress."""
    server = None
    address = None
    second = 0
    due = time.ticks_ms()
    try:
        while True:
            app.remaining()
            if _restart(app, board):
                return
            board.watchdog.feed()
            current = board.wlan.ifconfig()[0] if board.wlan.isconnected() else None
            if current != address:
                app.link_changed()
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


def main(role: str | None = None) -> None:
    """Return to the saved hostname with outputs held off after any service restart."""
    if sys.platform != "rp2" or "Pico 2 W" not in os.uname().machine:
        raise ValueError("Expected a Pico 2 W")
    import machine
    from fixture.setup.button import SetupButton
    from fixture.targets.pico.runtime import Board

    outputs = Outputs(machine.Pin)
    try:
        app = Bench(outputs, binascii.hexlify(os.urandom(12)).decode(), role=role)
        board = Board(hostname(role) if role else BENCH_HOSTNAME)
        board.setup_button = SetupButton(machine)
        _serve(app, board)
    finally:
        outputs.clear()
    machine.reset()
