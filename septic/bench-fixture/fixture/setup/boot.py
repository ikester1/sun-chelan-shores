"""Choose one role before opening its schedule, journal or output driver."""

import errno
import os
import sys

from fixture.targets.pico.storage import read, replace, segments

ROLES = ("lakeside", "sandfilter")
BENCH_HOSTNAME = "fixture-build"


HOSTS = {"lakeside": "fixture-liftstation", "sandfilter": "fixture-sandfilter"}
BUILD = "build"
SERVICE = "service-"
MODES = (BUILD,) + ROLES + tuple(SERVICE + role for role in ROLES)


def hostname(role: str) -> str:
    """Keep one operational bookmark through testing and recovery."""
    return HOSTS[role[len(SERVICE) :] if role.startswith(SERVICE) else role]


def change_mode(expected: str, target: str) -> None:
    """Commit one transition atomically without invoking a destructive station change."""
    allowed = (
        (expected == BUILD and target in ROLES)
        or (expected in ROLES and target == SERVICE + expected)
        or (target in ROLES and expected == SERVICE + target)
    )
    if not allowed or _exists("switch.json") or read("role.json") != expected:
        raise ValueError("Check the fixture mode before continuing")
    replace("role.json", target)


def setup_name() -> str:
    """Keep the same short radio name through a role change or flash erase."""
    import machine

    uid = machine.unique_id()
    return "Fixture-%04d" % ((uid[-2] * 256 + uid[-1]) % 10000)


def _exists(path):
    """Distinguish missing files from flash errors on both MicroPython ports."""
    try:
        os.stat(path)
        return True
    except OSError as exc:
        if exc.args[0] != errno.ENOENT:
            raise
        return False


def _remove(name):
    """Allow a reset to resume after any individual file removal."""
    if _exists(name):
        os.remove(name)


def _role(path):
    """Fail closed on damaged state rather than guessing which monitor is connected."""
    role = read(path)
    if role not in ROLES:
        raise ValueError("Invalid fixture role")
    return role


def current() -> str:
    """Finish a confirmed reset before allowing either role to see any old records."""
    if _exists("switch.json"):
        _role("role.json")
        target = _role("switch.json")
        for path in segments() + ["last.json", "last.json.new"]:
            _remove(path)
        replace("role.json", target)
        os.remove("switch.json")
    return _role("role.json")


def switch(target: str) -> str:
    """Persist intent before the first deletion. Only the isolated setup loop calls this."""
    if target not in ROLES:
        raise ValueError("Unknown role")
    if target != current():
        replace("switch.json", target)
    return current()


def forget() -> None:
    """Clear network settings and interrupted writes without changing the station."""
    for name in ("wifi.new", "wifi.json.new", "zone.json.new", "zone.json", "wifi.json"):
        _remove(name)


def _requested():
    """Consume a physical request once, before starting the station watchdog."""
    if read("setup-request.json") is True:
        _remove("setup-request.json")
        return True
    return not read("wifi.json", {}).get("ssid")


def _start(k9: bool) -> str | None:
    """Drive every K.9 command low before reading persistent state or opening any network."""
    import machine

    if not k9:
        mode = current()
    else:
        if "Pico 2 W" not in os.uname().machine:
            raise ValueError("Expected a Pico 2 W")
        for n in range(12):
            machine.Pin(n, machine.Pin.OUT, value=0)
        mode = current() if _exists("switch.json") else read("role.json")
        if mode not in MODES:
            raise ValueError("Invalid fixture mode. Keep J1 unplugged.")
    if _requested():
        from fixture.setup.portal import run

        run(None if mode == BUILD else mode, k9)
        return None
    return mode


def boot(k9: bool = False) -> None:
    """Open exactly one set of controls. Never fall through from setup or testing."""
    if sys.platform != "rp2":
        if k9:
            raise ValueError("Expected a Pico 2 W")
        from fixture.targets.pico import runtime

        runtime.main(current())
        return

    mode = _start(k9)
    if mode is None:
        return
    if mode not in ROLES:
        from fixture.targets.pico import bench

        bench.main(None if mode == BUILD else mode[len(SERVICE) :])
        return

    import machine
    from fixture.setup.button import SetupButton
    from fixture.targets.pico import runtime

    try:
        runtime.main(mode, k9=k9, setup_button=SetupButton(machine))
    except runtime.SetupRequested as request:
        # Outputs and journal are closed before leaving the station.
        if request.args == ("service",):
            change_mode(mode, SERVICE + mode)
        else:
            replace("setup-request.json", True)
        machine.reset()
