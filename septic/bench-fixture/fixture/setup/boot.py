"""Choose one role before opening its schedule, journal or output driver."""

import errno
import os
import sys

from fixture.targets.pico.storage import read, replace, segments

ROLES = ("lakeside", "sandfilter")
BENCH_HOSTNAME = "fixture-build"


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


def _setup(k9):
    """Disable every fitted K.9 command before the setup window, even on errors."""
    import machine

    if k9:
        if "Pico 2 W" not in os.uname().machine:
            raise ValueError("Expected a Pico 2 W")
        for n in range(12):
            machine.Pin(n, machine.Pin.OUT, value=0)
    role = current()
    if not _requested():
        return False
    from fixture.setup.portal import run

    run(role, k9)
    return True


def boot(k9: bool = False) -> None:
    """Load only the selected role. A setup session never falls through into a run."""
    if sys.platform == "rp2" and _setup(k9):
        return
    from fixture.targets.pico import runtime

    role = current()
    button = None
    if sys.platform == "rp2":
        import machine
        from fixture.setup.button import SetupButton

        button = SetupButton(machine)
    try:
        runtime.main(role, k9=k9, setup_button=button)
    except runtime.SetupRequested:
        # The station has cleared outputs and closed its journal. Reset stops the watchdog.
        replace("setup-request.json", True)
        machine.reset()
