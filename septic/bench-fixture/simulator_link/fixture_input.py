"""Optional workstation input for the existing paired monitor. No fixture model imports."""

from collections import deque
from http.client import HTTPConnection, HTTPException
import json
from pathlib import Path
import re
import time
from typing import TYPE_CHECKING

from core import modbus
from core.configuration import release_reader
from core.stall_watch import MAIN
from targets.simulator.simulation_clock import read_control, update_control

if TYPE_CHECKING:
    from targets.simulator.interactive_pair import Pair

UNAVAILABLE = "Fixture unavailable. Start it with ./start_fixture or check its connection."
GAP = "Fixture restarted or readings are missing. Return to local control before reconnecting."


def source_for(private_config: str | None) -> "Source | None":
    """A private simulator can connect only to its own explicitly configured fixture."""
    if private_config is None:
        return Source(Path(__file__).resolve().parents[2] / ".local/fixture/url")
    path = Path(private_config).parent / "fixture-url"
    return Source(path) if path.is_file() else None


def _port(path: Path) -> int:
    """Only accept the local checkout's launcher port. Never fetch a supplied URL."""
    match = re.fullmatch(r"http://localhost:([0-9]{1,5})/", path.read_text().strip())
    if not match or not 1 <= int(match[1]) <= 65535:
        raise ValueError(UNAVAILABLE)
    return int(match[1])


def _read(port: int, clock: dict | None = None) -> dict:
    """Read a bounded snapshot directly from loopback, without proxying or following redirects."""
    connection = HTTPConnection("127.0.0.1", port, timeout=1.5)
    try:
        if clock is None:
            connection.request("GET", "/api/inputs")
        else:
            connection.request(
                "POST",
                "/api/inputs",
                json.dumps(clock),
                {"Content-Type": "application/json", "X-Lakeside-Clock": "1"},
            )
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError(UNAVAILABLE)
        data = json.loads(response.read(1024 * 1024))
        if data["metadata"]["format"] not in ("lakeside-inputs-v1", "lakeside-inputs-v2"):
            raise ValueError(UNAVAILABLE)
        return data
    finally:
        connection.close()


def _number(value: int, maximum: int = 2**53) -> int:
    """Validate raw numbers before any clock or command change."""
    if type(value) is not int or not 0 <= value <= maximum:
        raise ValueError(GAP)
    return value


def _snapshot(data: dict, maximum: int) -> dict:
    """Retain only station-side readings. No alarms, subscriber details or fixture test messages."""
    state = data["state"]
    if not isinstance(state["run"], str) or state["run"] != data["metadata"]["run"]:
        raise ValueError(GAP)
    # Only the requested pace can be fractional. Time, DAS words and event IDs stay exact.
    speed = state["speed"]
    if type(speed) not in (int, float) or not (speed == 0 or 1 <= speed <= 600):
        raise ValueError(GAP)
    return dict(
        run=state["run"],
        calendar=_number(state["calendar"]),
        wall=_number(state["wall"]),
        zone=state["zone"],
        second=_number(state["second"]),
        word=_number(state["word"], maximum),
        total=_number(data["total"]),
        speed=speed,
        mode=str(state["mode"])[:16],
        inflow_paused=state.get("inflow_until") is not None,
        level=round(float(state["level"]), 1),
        faults=len(state["faults"]),
        running=[bool(state["running"][i]) for i in (0, 1)],
        power="power" not in state["faults"],
    )


def _transitions(previous: dict, current: dict, events: list, maximum: int) -> deque:
    """Reject a rolled history, restarted source or incoherent suffix as a whole."""
    delta = current["second"] - previous["second"]
    if (
        delta < 0
        or current["wall"] != previous["wall"] + delta
        or any(current[key] != previous[key] for key in ("run", "calendar", "zone"))
    ):
        raise ValueError(GAP)
    index, second, word = previous["total"], previous["second"], previous["word"]
    edges: deque[tuple[int, int]] = deque()
    for event in events:
        seq = _number(event["id"])
        if seq <= previous["total"]:
            continue
        stamp = _number(event["second"])
        if seq != index + 1 or not second <= stamp <= current["second"]:
            raise ValueError(GAP)
        index, second = seq, stamp
        if event["kind"] == "DAS":
            if stamp <= previous["second"] or (edges and stamp == edges[-1][0]):
                raise ValueError(GAP)
            word = _number(event["word"], maximum)
            edges.append((stamp, word))
    if index != current["total"] or word != current["word"]:
        raise ValueError(GAP)
    return edges


PROFILES = {
    "lakeside": ("lakeside",),
    "sand_filter": ("sand_filter",),
    "both": ("lakeside", "sand_filter"),
}


class Channel:
    """One independent release reader and a bounded suffix of raw changes."""

    def __init__(self, profile: str, *, shunt_trip: bool = False) -> None:
        """Check each map separately before accepting a station."""
        self.reader = release_reader({"target": "advantech", "panel_profile": profile})
        self.maximum = 2047 if profile == "sand_filter" else 511
        if profile == "lakeside" and shunt_trip:
            # Simulator only. Do not infer voltage from High Water or the modeled breaker.
            self.reader["mapping"] = dict(self.reader["mapping"], shunt_trip_voltage={"offset": 9})
            self.maximum = 1023
        modbus.validate(self.reader)
        if (self.reader["address"], self.reader["function"], self.reader["count"]) != (0, 2, 16):
            raise ValueError("Review the simulator's fixture read against the new DAS map.")
        self.latest: dict = {}
        self.edges: deque[tuple[int, int]] = deque()
        self.word = 0

    def record(self) -> dict:
        """Decode the same low-byte-first DAS response the released acquisition map expects."""
        return modbus.decode(self.reader, bytes((2, 2, self.word & 255, self.word >> 8)))


class Feed:
    """One simulator clock. Admit all selected station histories or none of them."""

    def __init__(self, port: int, data: dict, selection: str = "lakeside") -> None:
        """Start with the current observation only. Earlier fixture history stays in the fixture."""
        self.port = port
        self.selection = selection
        self.input_format = data["metadata"].get("format")
        shunt = self.input_format == "lakeside-inputs-v2"
        self.maximum = 1023 if shunt else 511
        self.channels = {
            profile: Channel(profile, shunt_trip=shunt) for profile in PROFILES[selection]
        }
        self._start(data)
        self.error = ""
        self.due = 0.0

    def _samples(self, data):
        """The top-level run owns the clock even when only Sand Filter is selected."""
        if data["metadata"].get("format") != self.input_format:
            raise ValueError(GAP)
        clock = _snapshot(data, self.maximum)
        samples = {}
        if "lakeside" in self.channels:
            samples["lakeside"] = (clock, data["events"])
        if "sand_filter" in self.channels:
            packet = data["sand"]
            if packet["metadata"]["format"] != "sandfilter-inputs-v1":
                raise ValueError(GAP)
            sand = _snapshot(packet, 2047)
            if any(sand[k] != clock[k] for k in ("second", "wall", "calendar", "zone", "speed")):
                raise ValueError(GAP)
            samples["sand_filter"] = (sand, packet["events"])
        return clock, samples

    def _start(self, data):
        """Bind channels to simultaneous initial words on the adopted timeline."""
        clock, samples = self._samples(data)
        for key, (state, _) in samples.items():
            channel = self.channels[key]
            if channel.latest and state["run"] != channel.latest["run"]:
                raise ValueError(GAP)
            channel.latest, channel.word = state, state["word"]
        self.latest = clock
        self.second = clock["second"]

    @property
    def word(self) -> int:
        """Expose the first selected word for a single-station inspection."""
        return next(iter(self.channels.values())).word

    def records(self) -> dict:
        """Deliver only the selected profiles. Other stations retain their local model."""
        return {key: channel.record() for key, channel in self.channels.items()}

    def adopt(self, wall: int, zone: str) -> None:
        """Start at the sample returned by the clock change, never the earlier availability check."""
        run, calendar = self.latest["run"], self.latest["calendar"]
        try:
            data = _read(self.port, dict(run=run, calendar=calendar, wall=wall, zone=zone))
            first = _snapshot(data, self.maximum)
            if (first["run"], first["calendar"], first["wall"], first["zone"]) != (
                run,
                calendar + 1,
                wall,
                zone,
            ):
                raise ValueError(GAP)
            self._start(data)
        except (
            OSError,
            HTTPException,
            KeyError,
            TypeError,
            ValueError,
            IndexError,
            OverflowError,
            RecursionError,
        ) as exc:
            raise ValueError(
                "Could not synchronize the fixture. Check the fixture and reconnect."
            ) from exc

    def fetch(self) -> dict | None:
        """The host loop fetches outside the pair and introduction locks, never a browser timer."""
        if self.second < self.latest["second"] or self.error == GAP or time.monotonic() < self.due:
            return None
        self.due = time.monotonic() + 0.2
        try:
            return _read(self.port)
        except (OSError, HTTPException, ValueError, KeyError, TypeError, RecursionError):
            return {}

    def accept(self, data: dict | None) -> None:
        """Invalid or missing evidence stops the paired clock without substituting local water."""
        if data is None:
            return
        if not data:
            self.error = UNAVAILABLE
            self.due = time.monotonic() + 1
            return
        try:
            current, samples = self._samples(data)
            if current["run"] != self.latest["run"]:
                raise ValueError(GAP)
            updates = []
            for key, (state, events) in samples.items():
                channel = self.channels[key]
                edges = _transitions(channel.latest, state, events, channel.maximum)
                updates.append((channel, state, edges))
        except (KeyError, IndexError, TypeError, ValueError, OverflowError):
            self.error = GAP
            return
        for channel, state, edges in updates:
            channel.latest, channel.edges = state, edges
        self.latest, self.error = current, ""

    def advance(self, pair: "Pair", data: dict | None) -> None:
        """Consume every elapsed poll, yielding frequently to texts and source changes."""
        self.accept(data)
        pair.drain()
        if self.error or self.second >= self.latest["second"]:
            # Paused virtual time still services real-time workers. Never synthesize a DAS poll
            # to satisfy the host watchdog while the connection is interrupted.
            for station in pair.stations:
                if station.engine is not None:
                    station.engine.deadlines.finish(MAIN)
            return
        state = read_control(pair.stations[0].c, copy_settings=False)
        until = time.monotonic() + 0.02
        while self.second < self.latest["second"] and time.monotonic() < until:
            self.second += 1
            for channel in self.channels.values():
                if channel.edges and channel.edges[0][0] == self.second:
                    _, channel.word = channel.edges.popleft()
            pair.clock.mono += 1
            pair.clock.wall += 1
            # Keep the local model ready for handoff. No output goes to either fixture.
            pair.stations[0].generator.activity_sample({"ok": False}, pair.clock.wall, state)
            pair.drain({**state, "_input_records": self.records()})

    def snapshot(self) -> dict:
        """Distinguish the last received fixture state from the monitor's actual poll position."""
        return {
            **self.latest,
            "lag": self.latest["second"] - self.second,
            "selection": self.selection,
            "stations": {k: dict(ch.latest, applied=ch.word) for k, ch in self.channels.items()},
            "error": self.error,
            "port": self.port,
        }


class Source:
    """Keep source selection local to one development pair and scoped to its lifetime."""

    route = "/api/fixture"

    def extend_page(self, path: str, page: str) -> str:
        """Add controls only to a local development pair with this input source."""
        name = {"/simulator": "dashboard.html", "/station": "simulator.html"}.get(path)
        if not name:
            return page
        controls = Path(__file__).with_name(name).read_text(encoding="utf-8")
        return page.replace("<!-- input-source -->", controls)

    def __init__(self, path: Path) -> None:
        """Enable connection only for a launcher with an explicit, trusted URL file."""
        self.path = path
        self.feed: Feed | None = None
        self.revision = 0

    def prepare(self, request: dict) -> Feed | None:
        """Reject arbitrary addresses and read a proposed source before taking any locks."""
        selection = request.get("station", "lakeside")
        if (
            set(request) - {"station"} != {"connect", "revision"}
            or not isinstance(selection, str)
            or selection not in PROFILES
            or type(request["connect"]) is not bool
            or type(request["revision"]) is not int
        ):
            raise ValueError("Choose a valid station input source.")
        if not request["connect"]:
            return None
        try:
            port = _port(self.path)
            return Feed(port, _read(port), selection)
        except (
            OSError,
            HTTPException,
            KeyError,
            IndexError,
            TypeError,
            ValueError,
            RecursionError,
            OverflowError,
        ) as exc:
            raise ValueError(UNAVAILABLE) from exc

    def _check(self, pair, revision, feed):
        """Reject stale selections and an unavailable station before touching either clock."""
        if self.revision != revision or (self.feed is None) == (feed is None):
            raise ValueError("The input source changed. Check the current source.")
        if feed:
            for site in pair.stations:
                if site.physical_profile in feed.channels and (
                    not site.installed or site.setup_required or site.position() == "OFF"
                ):
                    name = "Lift Station" if site is pair.stations[0] else "Sand Filter"
                    raise ValueError(f"Install, configure and power the {name} monitor first.")

    def select(self, pair: "Pair", revision: int, feed: Feed | None) -> dict:
        """The session and plant locks exclude advancement and competing selections during handoff."""
        lift = pair.stations[0]
        with pair.clock.lock:
            self._check(pair, revision, feed)
            wall, zone = int(pair.clock.wall), lift.c.get("display_timezone", "America/Los_Angeles")
        # A single bounded loopback exchange. Let the monitor serve reads during selection.
        if feed:
            feed.adopt(wall, zone)
        with pair.clock.lock:
            self._check(pair, revision, feed)
            state = update_control(lift.c, {"paused": True})
            self.feed = feed
            self.revision += 1
            if feed:
                pair.drain({**state, "_input_records": feed.records()})
            return self.snapshot()

    def snapshot(self) -> dict:
        """Show a single authority in every simulator tab, including during outages."""
        return {
            "revision": self.revision,
            "connected": self.feed is not None,
            **(self.feed.snapshot() if self.feed else {}),
        }

    def view(self) -> dict:
        """Attach the source cursor only to development clock reports."""
        return {"fixture": self.snapshot()}

    def require_local(self, request: dict | None = None) -> None:
        """Reserve physical controls for one source while keeping the monitor and test link usable."""
        if not self.feed:
            return
        request = request or {}
        if set(request) in (
            {"cellular_available"},
            {"wifi_available"},
            {"link_available"},
            {"direction", "state"},
            {"direction", "blocked", "corrupt", "delay_seconds", "percent"},
            {"watchdog_stall"},
            {"traffic"},
        ):
            return
        if set(request) == {"lifecycle", "value"} and request["lifecycle"] in (
            "monitor_power",
            "reset_hold",
            "reset_release",
        ):
            return
        raise ValueError("The fixture controls the inputs and clock. Switch to Simulator first.")
