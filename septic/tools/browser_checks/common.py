"""Shared HTTP and Playwright actions on private simulator hosts."""

from pathlib import Path
import json
import urllib.request
import time

root = Path(__file__).resolve().parents[2]


# Read one private simulator API response.
def get(base, path="/api/admin"):
    for attempt in range(3):
        try:
            return json.load(urllib.request.urlopen(base + path, timeout=4))
        except (ConnectionResetError, ConnectionAbortedError):
            if attempt == 2:
                raise
            time.sleep(0.05)


# Submit a change only to the private test hosts.
def post(base, path, data):
    req = urllib.request.Request(
        base + path, data=json.dumps(data).encode(), headers={"Content-Type": "application/json"}
    )
    return json.load(urllib.request.urlopen(req, timeout=4))


# Wait for bounded asynchronous UI/monitor progress.
def wait_for(fn, timeout=15):
    end = time.monotonic() + timeout
    last_error = None
    while time.monotonic() < end:
        try:
            result = fn()
            if result:
                return result
        except (OSError, KeyError, AssertionError) as exc:
            last_error = exc
        time.sleep(0.1)
    raise AssertionError(
        f"Timed out after {timeout}s waiting for {fn.__qualname__}"
    ) from last_error


# Keep reads of the paired simulator clock on the same endpoint as writes.
def control(base):
    return get(base, "/api/simulation-control")


# Change only the requested settings on one private host.
def set_control(base, data):
    return post(base, "/api/simulation-control", data)


# Match accessible button names exactly so similar labels remain distinct.
def click_button(view, name):
    view.get_by_role("button", name=name, exact=True).click()


# Clear latency, corruption and packet loss while choosing whether a direction is blocked.
def reset_direction(base, number, *, blocked=False):
    post(
        base,
        "/api/simulation",
        dict(direction=number, blocked=blocked, corrupt=False, delay_seconds=0, percent=100),
    )


# Restore both directions together after transport and service scenarios.
def reset_link(base, *, blocked=False):
    for row in get(base, "/api/exchanges")["directions"]:
        reset_direction(base, row["number"], blocked=blocked)
