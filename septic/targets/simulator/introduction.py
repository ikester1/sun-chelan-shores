"""The equipment tour and the homeowner Preview; temporary profiles use the ordinary paired engines."""

from contextlib import contextmanager
import copy
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import tempfile
import threading
import time
from zoneinfo import ZoneInfo
from core.configuration import load
from core import sms_text as wording
from core.storage import replace_durable
from targets.simulator.simulation_clock import (
    start_paused,
    control_path,
    read_control,
    update_control,
)

PHONE = "+12065550101"
HISTORY_SECONDS = 60 * 86400
EXPLORATION_RATE = 1200  # Two-thirds position of the paired simulator's discrete speed stops.


class StationView:
    # Keep HTTP endpoints stable while a temporary story replaces the active session.
    def __init__(self, session, index):
        object.__setattr__(self, "session", session)
        object.__setattr__(self, "index", index)

    # Bind each method/property to the currently active station, never a copied monitor.
    def __getattr__(self, name):
        return getattr(self.session.active.stations[self.index], name)

    # Forward mutable host attributes as well as methods when handlers request a diagnostic refresh.
    def __setattr__(self, name, value):
        setattr(self.session.active.stations[self.index], name, value)


class IntroductionSession:
    # Own one pair at a time; saved installation files never become story working files.
    def __init__(self, paths, factory, initialize, reset_statistics):
        self.handoff_phone = PHONE
        self.paths = list(map(Path, paths))
        self.factory = factory
        self.initialize = initialize
        self.reset_statistics = reset_statistics
        self.lock = threading.RLock()
        self.condition = threading.Condition()
        self.input_source = None
        self.plant_edits = threading.RLock()
        self.readers = 0
        self.switching = False
        self.environment = {
            k: os.environ.get(k) for k in ("SEPTIC_SIMULATION_CONTROL", "SEPTIC_VIRTUAL_SYSTEM")
        }
        self.preference = load(paths[0]).get("simulator_preferences_file")
        self.active = factory(paths)
        self.stations = [StationView(self, i) for i in range(2)]
        self.mode = "story"
        self.preview = None
        self.preview_request = None
        self.travel_history = None
        self.temporary = None
        self.phase = "idle"
        self.episode = 0
        self.prepared = False
        self.history_start = None
        self.history_end = None
        self.bind()

    # Expose the existing host clock contract to launch/stop integration.
    @property
    def clock(self):
        return self.active.clock

    # Attach only simulator-owned control to the active clock.
    def bind(self):
        self.clock.introduction = self

    # Read the one-time preference without requiring a file for development hosts.
    def preferences(self):
        try:
            return json.loads(Path(self.preference).read_text()) if self.preference else {}
        except (OSError, ValueError):
            return {}

    # Mark the story consumed when it starts or is skipped, including an interrupted first visit.
    def seen(self):
        if self.preference:
            value = self.preferences()
            value.update(seen=True, introduction_pending=False)
            replace_durable(Path(self.preference), json.dumps(value) + "\n")

    # Return bounded presentation state, not installed monitor configuration.
    def snapshot(self):
        if self.mode == "preview" and self.temporary is not None:
            from targets.simulator.preview import preview_state

            return {
                "phase": self.phase,
                "mode": "preview",
                "active": True,
                "ready": self.prepared,
                "episode": self.episode,
                "preview": preview_state(self),
            }
        return {
            "phase": self.phase,
            "mode": "story",
            "active": self.temporary is not None,
            "pending": bool(self.preferences().get("introduction_pending")),
            "ready": self.prepared,
            "history_days": min(60, max(0, (self.clock.mono - self.history_start) / 86400))
            if self.history_start is not None
            else 0,
            "episode": self.episode,
            "phone": PHONE if self.temporary is not None else self.handoff_phone,
        }

    # Complete an in-flight API operation before changing its station bindings.
    @contextmanager
    def request(self):
        with self.condition:
            while self.switching:
                self.condition.wait()
            self.readers += 1
        try:
            yield
        finally:
            with self.condition:
                self.readers -= 1
                self.condition.notify_all()

    def require_local(self) -> None:
        """Keep installation and Preview edits out of a remotely driven run."""
        if self.input_source:
            self.input_source.require_local()

    def select_source(self, request: dict) -> dict:
        """Read the candidate first. Then serialize against workspace, hydraulic and clock edits."""
        source = self.input_source
        if not source:
            raise ValueError("There is no external input source.")
        candidate = source.prepare(request)
        with self.lock, self.plant_edits:
            if self.temporary is not None:
                raise ValueError("Finish Preview or the tour before changing the input source.")
            return source.select(self.active, request["revision"], candidate)

    def _advance_pair(self, feed, data, limit):
        """A retired source cannot insert a late response after switching away or reconnecting."""
        current = self.input_source.feed if self.input_source else None
        if current is None:
            self.active.advance(limit=limit)
        elif current is feed:
            with self.clock.lock:
                current.advance(self.active, data)

    # Keep ordinary request concurrency; only deliberate workspace switches need exclusion.
    def http_handler(self, base):
        session = self
        transitions = {"/api/introduction", "/api/monitor-installation"}
        if session.input_source:
            transitions.add(session.input_source.route)

        class SessionHandler(base):
            timeout = 5

            # Read the current station under a lease, without holding the simulation advance lock.
            def do_GET(self):
                with session.request():
                    return super().do_GET()

            # Story transitions cannot lease the workspace they need to replace.
            def do_POST(self):
                if self.path in transitions:
                    return super().do_POST()
                with session.request():
                    if session.input_source and self.path in (
                        "/api/simulation",
                        "/api/simulation-control",
                        "/api/virtual-system",
                    ):
                        with session.plant_edits:
                            return super().do_POST()
                    return super().do_POST()

        if session.input_source:
            from json import dumps

            def select(handler, request):
                """Use the ordinary JSON, host and origin checks for a source transition."""
                handler.send_body(dumps(session.select_source(request)))

            SessionHandler._POST_ROUTES = {
                **base._POST_ROUTES,
                session.input_source.route: (256, select),
            }
        return SessionHandler

    # Switch profiles after outstanding requests finish; retain the original ownership locks/ports.
    def switch(self, paths, environment, prepare=None, reset_statistics=None):
        with self.condition:
            self.switching = True
            while self.readers:
                self.condition.wait()
        stop = getattr(self.clock, "stop_simulator", None)
        try:
            self.active.close()
            for key, value in environment.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
            control_path(load(paths[0])).unlink(missing_ok=True)
            for path in paths:
                (reset_statistics or self.reset_statistics)(load(path))
            self.initialize(paths)
            self.active = self.factory(paths)
            self.bind()
            if stop:
                self.clock.stop_simulator = stop
            start_paused(self.stations[0].c)
            if prepare is not None:
                prepare()
        finally:
            with self.condition:
                self.switching = False
                self.condition.notify_all()

    # Swap only the selected monitor after in-flight requests release their station references.
    def change_installation(self, index, request):
        from targets.simulator.installation import read_layout, save_layout, station_path

        if (
            set(request) != {"installed", "confirmed"}
            or type(request["installed"]) is not bool
            or request["confirmed"] is not True
        ):
            raise ValueError("Confirm the monitor installation change")
        with self.lock:
            self.require_local()
            if self.temporary is not None:
                raise ValueError("Monitor installation is available in the ordinary simulator")
            layout = read_layout(self.paths)
            item = layout[index]
            installing = request["installed"]
            if item["installed"] == installing:
                return {"installed": installing}
            path = self.active.stations[index].path
            if installing:
                if item["generation"] >= 49:
                    raise ValueError(
                        "No unused fictional monitor numbers remain for this simulator"
                    )
                item["generation"] += 1
                path = station_path(self.paths[index], index, item["generation"])
            item["installed"] = installing
            with self.condition:
                self.switching = True
                while self.readers:
                    self.condition.wait()
            try:
                with self.clock.lock:
                    save_layout(self.paths, layout)
                    self.active.change_monitor(index, path, installing)
            finally:
                with self.condition:
                    self.switching = False
                    self.condition.notify_all()
            return {"installed": installing}

    # Construct a canonical, fictional private workspace; no saved phone/profile data is copied.
    def story_paths(self):
        root = Path(__file__).resolve().parents[2]
        parent = Path(load(self.paths[0])["volatile_directory"]).parent
        self.temporary = tempfile.TemporaryDirectory(prefix="septic-introduction-", dir=parent)
        folder = Path(self.temporary.name)
        paths = []
        for i, name in enumerate(("config.json", "mountainside-config.json")):
            original = load(self.paths[i])
            c = load(root / "targets/simulator" / name)
            sub = folder / str(i)
            sub.mkdir()
            c.update(
                volatile_directory=str(sub / "ram"),
                counter_snapshot_directory=str(sub / "meters"),
                subscriptions_file=str(sub / "phones"),
                recipients=[],
                station_number="+1206555018" + str(i),
                simulator_peer_number="+1206555018" + str(1 - i),
                simulator_partner_port=load(self.paths[1 - i])["web"]["port"],
            )
            c["web"] = copy.deepcopy(original["web"])
            c["reader"]["mode"] = "simulation"
            c["reader"]["input_file"] = str(sub / "inputs.json")
            c["partner"] = {
                "name": load(
                    root
                    / "targets/simulator"
                    / ("mountainside-config.json" if i == 0 else "config.json")
                )["system_name"],
                "number": c["simulator_peer_number"],
                "service": "enabled",
                "interval_seconds": 7200,
                "reply_seconds": 300,
            }
            if self.mode == "preview":
                # Preview starts with the proposed first phase, not a configured partner.
                c["partner"] = {"service": "absent"}
            from core.configuration import write

            path = sub / "config.json"
            write(path, c)
            paths.append(path)
        from core.subscriptions import from_config

        store = from_config(load(paths[0]))
        store.command(PHONE, "SUBSCRIBE Bill")
        store.command(PHONE, "UPDATES ON")
        if self.mode == "preview":
            from targets.simulator.preview import NEIGHBOR, NEIGHBOR_NAME

            store.command(NEIGHBOR, "SUBSCRIBE " + NEIGHBOR_NAME)
        return paths, {
            "SEPTIC_SIMULATION_CONTROL": str(folder / "clock.json"),
            "SEPTIC_VIRTUAL_SYSTEM": str(folder / "system.json"),
        }

    # Keep HTTP readers out until the new story workspace is completely staged.
    def start(self):
        self.seen()
        paths, environment = self.story_paths()
        try:
            self.switch(paths, environment, self.prepare_story)
        except Exception:
            self.leave()
            raise

    def starting_water(self):
        panel = self.clock.physical.lake
        level = (panel.rising_heights["lead"] + panel.falling_heights["lag"]) / 2
        return level * panel.c["lake_gallons_per_inch"]

    # Prepare real observations and baseline SMS while the workspace replacement lease is exclusive.
    def prepare_story(self):
        self.episode += 1
        self.phase = "welcome"
        self.prepared = False
        c = self.stations[0].c
        # An illustrative summer Friday; ordinary startup still uses today's date and paused clock.
        year = datetime.fromtimestamp(self.clock.wall, ZoneInfo(c["display_timezone"])).year
        friday = datetime(year, 7, 1, 18, tzinfo=ZoneInfo(c["display_timezone"]))
        friday = friday + timedelta(days=(4 - friday.weekday()) % 7)
        travel = self.mode == "preview" and self.preview_request == "travel"
        target = (
            (friday + timedelta(days=5)).replace(hour=9, minute=58, second=45) if travel else friday
        )
        wall = target.timestamp() - HISTORY_SECONDS
        self.clock.wall = wall
        self.clock.started_mono = self.clock.mono
        self.clock.physical = (
            None  # The story deliberately begins before the ordinary startup date.
        )
        for station in self.active.stations:
            station.cut_power()
        for station in self.active.stations:
            self.reset_statistics(load(station.path))
        for station in self.active.stations:
            station.tick()
        state = read_control(c)
        state.update(
            wall=wall,
            mono=self.clock.mono,
            anchor=time.monotonic(),
            rate=0.0,
            resume_rate=10.0,
            occupancy_mode="fixed",
            occupied_homes=4,
            activity=True,
            faults={},
        )
        replace_durable(control_path(c), json.dumps(state))
        self.active.stations[0].generator.activity_sample({"ok": False}, wall, state)
        model = self.clock.physical
        model.lake.water = self.starting_water()
        model._updated = None
        model.initial = (
            model.lake.water + model.sand.water + sum(model.filter_cells) + model.pipe.water
        )
        # Actual acquisition, pairing and queues warm up without changed warning rules.
        for _ in range(12):
            self.clock.wall += 1
            self.clock.mono += 1
            self.active.drain(state)
        if any(s.engine.s["quality"] != "good" for s in self.active.stations):
            raise RuntimeError("Introduction readings did not become ready")
        self.history_start = self.clock.mono
        self.history_end = self.history_start + HISTORY_SECONDS
        from targets.simulator.introduction_history import (
            load as history_load,
            apply as history_apply,
        )

        history = history_load(
            state["system"], [station.c["system_name"] for station in self.active.stations]
        )
        self.travel_history = history if travel else None
        if history is not None:
            # Place the validated normal observations before a real Wednesday scheduling deadline.
            scheduled = None
            if travel:
                date = datetime.fromtimestamp(history["wall"], ZoneInfo(c["display_timezone"]))
                scheduled = (
                    (date + timedelta(days=(2 - date.weekday()) % 7 or 7))
                    .replace(hour=9, minute=58, second=45, microsecond=0)
                    .timestamp()
                )
            history_apply(self, history, wall=scheduled)
            self.finish_history()
        else:
            update_control(c, {"rate": 1000000, "paused": False})

    # Finish actual normal operation before preparing the paused illustrative evening.
    def finish_history(self):
        c = self.stations[0].c
        update_control(c, {"paused": True})
        model = self.clock.physical
        # Stage the same readable starting level without changing any accumulated meters.
        water = self.starting_water()
        model.initial += water - model.lake.water
        model.lake.water = water
        update_control(c, {"faults": {}})
        state = read_control(c)
        for _ in range(12):
            self.clock.wall += 1
            self.clock.mono += 1
            self.active.drain(state)
        # Hide preparation history, then deliver one real brief update through the common sender.
        if self.mode == "preview":
            # The shared physical plant stays intact; only the future monitor is absent.
            self.active.change_monitor(1, self.active.stations[1].path, False)
        for station in self.active.stations:
            station.phone_snapshot()
            station.messages.clear()
        # The travel story must receive its weekly update from the scheduler, not this sample request.
        # The pump story opens with the first warning, rather than an out-of-schedule weekly text.
        if self.mode != "preview" or self.preview_request is None:
            self.active.stations[0].engine.homeowner.request(weekly=True)
        for _ in range(12):
            self.clock.wall += 1
            self.clock.mono += 1
            self.active.drain(state)
        if self.active.stations[0].engine.homeowner.pending:
            raise RuntimeError("Introduction fresh status reply was not delivered")
        self.prepared = True
        if self.mode == "preview":
            self.phase = "preview"

    # Cut to a separate, freshly observed Friday scene, retaining the Wednesday SMS; no invented intervening history.
    def travel_friday(self, wall):
        if self.travel_history is None:
            return False
        from targets.simulator.introduction_history import apply as history_apply

        c = self.stations[0].c
        with self.clock.lock:
            for station in self.active.stations:
                station.phone_snapshot()
            self.clock.wall = wall
            self.clock.physical = None
            state = read_control(c)
            self.active.stations[0].generator.activity_sample({"ok": False}, wall, state)
            history_apply(
                self, self.travel_history, wall=wall, mono=self.clock.mono + 1, retain_messages=True
            )
            model = self.clock.physical
            water = self.starting_water()
            model.initial += water - model.lake.water
            model.lake.water = water
            update_control(c, {"paused": True})
            state = read_control(c)
            for _ in range(12):
                self.clock.wall += 1
                self.clock.mono += 1
                self.active.drain(state)
            update_control(c, {"paused": True})
        return True

    # Stop using story files before removing them; opening the sandbox starts a fresh paused run.
    def leave(self):
        self.seen()
        if self.temporary is None:
            return
        temporary = self.temporary
        self.switch(self.paths, self.environment)
        self.temporary = None
        self.phase = "idle"
        self.prepared = False
        self.history_start = None
        self.history_end = None
        self.mode = "story"
        self.preview = None
        self.preview_request = None
        self.travel_history = None
        temporary.cleanup()

    # Validate the small story action vocabulary, idempotently handling duplicate first-launch tabs.
    def command(self, data):
        if (
            not isinstance(data, dict)
            or set(data)
            - {"action", "automatic", "scenario", "paused", "episode", "message", "moment"}
            or data.get("action")
            not in (
                "start",
                "overview",
                "finish",
                "leave",
                "preview",
                "preview_continue",
                "preview_stop",
                "preview_text",
            )
        ):
            raise ValueError("Choose an introduction action")
        with self.lock:
            self.require_local()
            action = data["action"]
            if action == "preview":
                self.open_preview(data.get("scenario"))
            elif action == "preview_text":
                self.preview_text(data)
            elif action == "preview_continue":
                if (
                    self.mode != "preview"
                    or self.preview is None
                    or data.get("episode") != self.episode
                ):
                    raise ValueError("The simulator view has changed")
                self.preview.continue_story(data.get("moment"))
            elif action == "preview_stop":
                if (
                    self.mode != "preview"
                    or self.preview is None
                    or data.get("episode") != self.episode
                ):
                    raise ValueError("The simulator view has changed")
                self.preview.stop()
            elif action == "start":
                if data.get("automatic") and (
                    self.temporary is not None or not self.preferences().get("introduction_pending")
                ):
                    return self.snapshot()
                if self.temporary is not None:
                    self.leave()
                self.start()
            elif action == "overview":
                if self.mode != "story" or self.phase != "welcome" or not self.prepared:
                    raise ValueError("Wait for the equipment tour to be ready")
                update_control(self.stations[0].c, {"rate": EXPLORATION_RATE, "paused": False})
                self.phase = "overview"
            elif action == "finish":
                if self.phase != "overview":
                    raise ValueError("Open the final introduction step first")
                playback = read_control(self.stations[0].c)
                self.leave()
                store = self.active.stations[0].engine.subscriptions
                if not store.cached_recipients():
                    store.command(PHONE, "SUBSCRIBE Bill")
                    store.command(PHONE, "UPDATES ON")
                self.handoff_phone = next(iter(store.cached_recipients()))
                # Finish ordinary paused startup acquisition/delivery before the phone clears its view.
                self.active.advance()
                update_control(
                    self.stations[0].c,
                    {"rate": playback["resume_rate"], "paused": playback["rate"] == 0},
                )
            elif action == "leave":
                if self.mode == "preview" or "episode" in data:
                    if data.get("episode") != self.episode:
                        raise ValueError("The simulator view has changed")
                self.leave()
            return self.snapshot()

    # Keep interactive replies out of the scripted example while using the same fictional phone.
    def preview_text(self, data):
        if self.mode != "preview" or not self.prepared or data.get("episode") != self.episode:
            raise ValueError("Wait for the Preview phone to be ready")
        if self.preview is not None and self.preview.state == "playing":
            raise ValueError("Try texting after the example finishes")
        message = data.get("message")
        if not isinstance(message, str) or not 0 < len(message.strip()) <= 160:
            raise ValueError("Enter a text of up to 160 characters")
        from targets.simulator.adapter import prepare_incoming_sms

        station = self.stations[0]
        station.submit(
            self.preview.phone if self.preview is not None else PHONE,
            prepare_incoming_sms(message.strip(), station.c)["message"],
        )

    # Keep one Preview workspace; a named scenario always restarts from the same prepared Friday.
    def open_preview(self, scenario):
        from targets.simulator.preview import SCENARIOS

        if scenario is not None and scenario not in SCENARIOS:
            raise ValueError("Choose a preview scenario")
        if scenario is None and self.mode == "preview" and self.temporary is not None:
            return
        if self.temporary is not None:
            self.leave()
        self.mode = "preview"
        self.preview = None
        self.preview_request = scenario
        try:
            self.start()
        except Exception:
            self.mode = "story"
            raise
        self.start_preview()

    # Begin the requested scenario once its prepared history is in place.
    def start_preview(self):
        if self.mode == "preview" and self.prepared and self.preview_request:
            from targets.simulator.preview import PreviewRunner

            name, self.preview_request = self.preview_request, None
            self.preview = PreviewRunner(self, name)

    # Observe real delivered warning/recovery text; never compose a replacement monitor message.
    def advance(self):
        feed = self.input_source.feed if self.input_source else None
        data = feed.fetch() if feed else None
        with self.lock:
            limit = self.history_end if self.phase == "welcome" and not self.prepared else None
            if (
                self.mode == "preview"
                and self.preview is not None
                and "friday-wait" in self.preview.flags
            ):
                limit = self.clock.mono + max(0, self.preview.friday_at - self.clock.wall)
            self._advance_pair(feed, data, limit)
            if (
                self.phase == "welcome"
                and not self.prepared
                and self.clock.mono >= self.history_end - 1
            ):
                self.finish_history()
            if self.mode == "preview":
                self.start_preview()
                if self.preview is not None:
                    self.preview.step()
                return

    # Identify the baseline for recovery inspection without changing the phone's actual history.
    def baseline_text(self):
        station = self.active.stations[0]
        messages = station.phone_snapshot()["messages"]
        heading = wording.sms_text("NORMAL", station.engine.c, heading="Weekly Update") + "\n"
        return next(
            (
                m["message"]
                for m in reversed(messages)
                if m["recipient"] == PHONE and m["message"].startswith(heading)
            ),
            "",
        )

    # Shutdown saves only the active workspace; temporary story files are never restored into saved settings.
    def close(self):
        with self.lock:
            self.active.close()
            if self.temporary:
                self.temporary.cleanup()
                self.temporary = None
            for key, value in self.environment.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
