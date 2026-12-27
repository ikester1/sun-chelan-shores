"""Homeowner Preview scenarios: scripted scenes over the ordinary monitor.

Each scenario changes only simulator inputs (occupancy, pump faults, a plumber's repair) and
sends phone commands through the ordinary incoming queue. Every phone text is composed by the
common monitor code. The narration below is simulator-only explanation, never monitor wording.
"""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from core.alarm_reminders import shutoff_high_water
from targets.simulator.simulation_clock import read_control, update_control

PHONE = "+12065550101"
NEIGHBOR = "+12065550102"
NEIGHBOR_NAME = "Morgan"
WATER_ALARMS = ("lag_float", "lag_check", "high_water")

# Physical script per scenario; rates are simulated seconds per real second between texts.
SCENARIOS = {
    "travel": {"title": "Before you head to the lake", "rate": 200000},
    "pump": {"title": "A problem develops Friday evening", "rate": 200000},
}

# Short context for the actual texts; narration never substitutes for monitor advice.
NARRATION = {
    "travel:start": "Bill is away from Chelan. His Wednesday update arrives automatically.",
    "travel:weekly": (
        "This Wednesday check-in is automatic. Before Friday’s drive, Bill can ask for a fresh update."
    ),
    "travel:friday": (
        "It’s Friday afternoon. Send STATUS from Bill’s phone for a fresh Lift Station check. "
        "If no reply arrives, conditions are unknown."
    ),
    "travel:status": (
        "These are current Lift Station readings. Pumping faults can stay hidden while the system "
        "is idle, so normal readings don’t guarantee everything will work on arrival."
    ),
    "pump:start": (
        "A blockage prevents the Lift Station pumps from moving wastewater. Morgan is away from Chelan."
    ),
    "lag_float:raise": (
        "This warning arrives before the horn. In the HOA group chat, Morgan agrees to call "
        "the plumber if the level keeps rising."
    ),
    "lag_check:raise": (
        "Still away, Morgan calls the plumber. A neighbor at Chelan agrees to meet the plumber. "
        "The households arrange help; the monitor reports conditions."
    ),
    "high_water:raise": (
        "The horn now sounds at Lakeside. Stop all water use in all homes and contact anyone "
        "staying in your home."
    ),
    "fresh_water:off": (
        "This scene assumes the planned well shutoff is in service; installation and testing "
        "are still pending. Keep water use stopped even if the taps still run."
    ),
    "high_water:reminder": "The plumber is on the way. All homes keep water use stopped.",
    "plumber": (
        "The plumber has cleared the blockage. Keep water use stopped while the tank level falls."
    ),
    "recovering": (
        "Pumping is restored, but returning to normal can take a few hours of timed pumping. "
        "Follow the latest water-use instructions."
    ),
    "recovery:lower": (
        "The level is falling. The controller rests between pumping cycles, so the repair "
        "doesn’t produce an immediate all-clear."
    ),
    "clear": (
        "Normal tank level has returned. Follow any continuing restrictions and agree who "
        "will arrange the well restart."
    ),
}


class PreviewRunner:
    # Run one scenario in the session's private workspace; never touches saved settings.
    def __init__(self, session, name):
        if name not in SCENARIOS:
            raise ValueError("Choose a preview scenario")
        self.session = session
        self.name = name
        self.spec = SCENARIOS[name]
        self.state = "playing"
        self.beats = []
        self.holding = False
        self.pending_key = None
        self.sent = []
        self.alarms = set()
        self.flags = set()
        self.phone = NEIGHBOR if name == "pump" else PHONE
        self.raised = set()
        self.cleared = set()
        self.seen = {key for key, _ in self.phone_messages()}
        self.station = session.active.stations[0]
        self.begin()

    # Read the private phone's delivered texts from both monitors' ordinary inspection records.
    def phone_messages(self):
        found = []
        for index, station in enumerate(self.session.active.stations):
            for message in station.phone_snapshot()["messages"]:
                if message["recipient"] == self.phone:
                    found.append(((index, message["id"]), message))
        return found

    # Current alarm identifiers across both monitors, from common engine state.
    def active_alarms(self):
        return {
            name
            for station in self.session.active.stations
            if station.engine is not None
            for name in station.engine.s["alarms"]
        }

    # Apply only physical inputs and ordinary clock controls for the opening of each scenario.
    def begin(self):
        c = self.session.stations[0].c
        if self.name == "pump":
            update_control(c, {"faults": {"lake": {"pump1": "no_flow", "pump2": "no_flow"}}})
        self.beat("travel:start" if self.name == "travel" else "pump:start", hold=False)
        self.resume()

    # Record a narrated moment; the reader, not a timer, decides when to continue.
    def beat(self, key, wall=None, *, hold=True):
        self.beats.append(
            {
                "key": key,
                "wall": self.session.clock.wall if wall is None else wall,
                "narration": NARRATION[key],
            }
        )
        if hold:
            self.holding = True
            update_control(self.session.stations[0].c, {"paused": True})

    # Advance only between moments, using existing safe accelerated evaluation.
    def resume(self):
        self.holding = False
        if self.state == "playing":
            update_control(self.session.stations[0].c, {"rate": self.spec["rate"], "paused": False})

    # An episode-bound click advances exactly one current moment; stale clicks cannot skip ahead.
    def continue_story(self, moment):
        if (
            self.state != "playing"
            or not self.holding
            or type(moment) is not int
            or moment != len(self.beats)
        ):
            raise ValueError("Wait for the next story moment")
        if self.awaiting_status():
            self.receive_text("STATUS", moment)
            return
        self.holding = False
        if not self.scripted():
            self.resume()

    # Send a phone command through the same bounded incoming queue a real text uses.
    def text(self, sender, message, key):
        self.station.submit(sender, message)
        self.pending_key = key
        if sender == self.phone:
            self.sent.append({"time": self.session.clock.wall, "message": message})

    # Only the paused Friday check accepts a command during scripted playback.
    def awaiting_status(self) -> bool:
        return (
            self.name == "travel"
            and self.state == "playing"
            and self.holding
            and self.beats[-1]["key"] == "travel:friday"
        )

    # Bind text admission to the displayed moment, allowing only STATUS during Friday’s pause.
    def receive_text(self, message: str, moment: object = None) -> None:
        if moment is not None and (type(moment) is not int or moment != len(self.beats)):
            raise ValueError("The simulator view has changed")
        if self.state != "playing":
            self.station.submit(self.phone, message)
            return
        if not self.awaiting_status() or moment is None:
            raise ValueError("Wait for Friday’s status check")
        if message != "STATUS":
            raise ValueError(
                "Send STATUS for this check. Other commands are available after the example."
            )
        self.text(self.phone, message, "travel:status")
        self.holding = False

    # Narrate the same observed shutoff that caused the real monitor notice, not a parsed SMS.
    def shutoff_observed(self):
        engine = self.station.engine
        return bool(engine and engine.shunt_trip_notified and shutoff_high_water(engine.s))

    # Choose the narration for a newly delivered text from scenario actions and alarm transitions.
    def message_key(self, added, cleared):
        if self.pending_key:
            key, self.pending_key = self.pending_key, None
            return key
        if self.name == "travel" and "weekly-received" not in self.flags:
            engine = self.station.engine
            date = datetime.fromtimestamp(
                self.session.clock.wall, ZoneInfo(self.station.c["display_timezone"])
            )
            if (
                engine
                and not self.alarms
                and date.weekday() == 2
                and engine.daily_status.state["checked_date"] == date.date().isoformat()
            ):
                self.flags.add("weekly-received")
                return "travel:weekly"
        for name in WATER_ALARMS[::-1]:
            if name in added:
                if name == "high_water" and self.shutoff_observed():
                    return "fresh_water:off"
                return name + ":raise"
        if cleared and not (self.alarms & set(WATER_ALARMS)):
            return "clear"
        if "repaired" in self.flags:
            return "recovering"
        if "high_water" in self.alarms:
            return "fresh_water:off" if self.shutoff_observed() else "high_water:reminder"
        return None

    # Called after each ordinary advance slice while the Preview owns the workspace.
    def step(self):
        if self.state != "playing":
            return
        self.tick()
        current = self.active_alarms()
        water = set(WATER_ALARMS)
        self.raised.update((current - self.alarms) & water)
        self.cleared.update((self.alarms - current) & water)
        self.raised.intersection_update(current)
        self.cleared.difference_update(current)
        self.alarms = current
        fresh = [(key, m) for key, m in self.phone_messages() if key not in self.seen]
        self.seen.update(key for key, _ in fresh)
        # The paused clock can drain same-instant texts, but it must not advance the narration.
        if self.holding:
            return
        if fresh:
            key = self.message_key(self.raised, self.cleared)
            self.raised.clear()
            self.cleared.clear()
            if key is not None and all(beat["key"] != key for beat in self.beats):
                self.beat(key, min(m["time"] for _, m in fresh))
            if key == "clear" and self.name == "pump":
                self.finish()
            if key == "travel:status":
                self.finish()
        if self.state == "playing" and not self.holding:
            self.recovery_moment()

    # Show one modeled drawdown milestone between recovery texts.
    def recovery_moment(self):
        if (
            self.name != "pump"
            or "repaired" not in self.flags
            or not any(b["key"] == "recovering" for b in self.beats)
        ):
            return
        panel = self.session.clock.physical.lake
        if not panel.floats["lead"] and "recovery-lower" not in self.flags:
            self.flags.add("recovery-lower")
            self.beat("recovery:lower")

    # Take the next scripted action once the viewer has had time to read the latest text.
    def scripted(self):
        last = self.beats[-1]["key"] if self.beats else None
        c = self.session.stations[0].c
        if self.name == "travel" and last == "travel:weekly":
            local = datetime.fromtimestamp(
                self.session.clock.wall, ZoneInfo(self.station.c["display_timezone"])
            )
            self.friday_at = (
                (local + timedelta(days=2))
                .replace(hour=15, minute=0, second=0, microsecond=0)
                .timestamp()
            )
            # A fresh illustrative Friday hour gives real pump observations before STATUS.
            # If the fixture is unavailable, advance normally from Wednesday instead.
            self.session.travel_friday(self.friday_at - 3600)
            self.flags.add("friday-wait")
            self.resume()
            update_control(c, {"paused": False, "rate": 200000})
            return True
        # A combined high-water/shutoff moment already covers both actual notices.
        if self.name == "pump" and last == "high_water:raise" and self.shutoff_observed():
            self.beat("fresh_water:off")
            return True
        if (
            self.name == "pump"
            and last in ("fresh_water:off", "high_water:reminder")
            and "repaired" not in self.flags
        ):
            self.flags.add("repaired")
            # The plumber restores pumping; households keep water use stopped, as the texts ask.
            update_control(c, {"faults": {}, "inflow_paused": True})
            self.beat("plumber")
            return True
        return False

    # Complete a non-cached travel scene using fresh ordinary samples at Friday's check.
    def tick(self):
        if (
            self.name == "travel"
            and "friday-wait" in self.flags
            and self.session.clock.wall >= self.friday_at
        ):
            self.flags.remove("friday-wait")
            self.beat("travel:friday")

    # Stop the scripted example at the current state; do not repair or invent recovery on Next.
    def stop(self):
        if self.state == "playing":
            self.state = "stopped"
            self.holding = False
            update_control(self.session.stations[0].c, {"paused": True})

    # End playback paused; a tripped well breaker still needs a separate manual restart.
    def finish(self):
        self.state = "complete"
        self.holding = False
        update_control(self.session.stations[0].c, {"paused": True, "inflow_paused": False})

    # Bounded presentation state for the Preview page.
    def snapshot(self):
        return {
            "scenario": self.name,
            "title": self.spec["title"],
            "state": self.state,
            "holding": self.holding,
            "awaiting_status": self.awaiting_status(),
            "moment": len(self.beats),
            "waiting_for_friday": "friday-wait" in self.flags,
            "beats": list(self.beats),
            "sent": list(self.sent),
        }


# Simulator-only gauge for the Preview's system strip, from the physical tank model.
def tank_gauges(model):
    if model is None:
        return None
    result = {}
    for prefix in ("lake", "sand"):
        panel = getattr(model, prefix)
        per_inch = model.c[prefix + "_gallons_per_inch"]
        inches = panel.water / per_inch
        depth = model.c[prefix + "_depth_inches"]
        # Use the modeled switch state so the label follows the falling threshold as well.
        level = (
            "alarm"
            if panel.floats["high"]
            else "low"
            if not panel.floats["ro"]
            else "higher"
            if panel.floats["lag"]
            else "normal"
        )
        result[prefix] = {
            "fill": max(0.0, min(1.0, inches / depth)),
            "level": level,
            "alarm": panel.rising_heights["high"] / depth,
            "running": any(panel.running),
        }
    return result


def preview_state(session):
    # Combine the runner, clock and gauges without taking the advance lock.
    runner = session.preview
    c = session.stations[0].c
    return {
        "scenario": runner.snapshot() if runner else None,
        "wall": session.clock.wall,
        "zone": c.get("display_timezone", "America/Los_Angeles"),
        "tanks": tank_gauges(session.clock.physical),
        "clock_paused": bool(read_control(c).get("paused")) or read_control(c).get("rate", 0) == 0,
        "phone": runner.phone if runner else PHONE,
        "phone_name": NEIGHBOR_NAME if runner and runner.phone == NEIGHBOR else "Bill",
        "station_number": c.get("station_number"),
        "station_name": c.get("system_name"),
    }
