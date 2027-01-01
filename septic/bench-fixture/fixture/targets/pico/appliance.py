"""One real-time station appliance with no monitor connection."""

import gc
import os
import random
import sys
import time

from fixture.core.planner import FIELDS, FORMAT
from fixture.core.view import StationView, label
from fixture.targets.pico.adapter import Outputs, open_fixture
from fixture.targets.pico.calendar import Calendar, align
from fixture.targets.pico.storage import Journal, read


class Appliance(StationView):
    """Admit changes and observe the panel only on the station owner's loop."""

    def __init__(self, trial, reason, name="lakeside", outputs=None):
        """Always open an idle unit. Previous plans can be downloaded, never resumed."""
        if outputs is None:
            outputs = Outputs(sand=name == "sandfilter")
        if trial and outputs.pins:
            raise ValueError("A workstation trial cannot drive outputs")
        self.trial = trial
        self.definition = 0
        self.setup_at = None
        self.test_requested = False
        self.setup_ssid = None
        if sys.platform == "rp2":
            from fixture.setup.boot import setup_name

            self.setup_ssid = setup_name()
        self.reset = reason
        self.journal = Journal()
        self.first_record = None
        self.after_plan = None
        self.started_at = None
        self.calendar = Calendar()
        self.offset = 0
        self.minimum = None
        self.busy = None
        self.flash = None
        self.next_flash = 0
        segment = int(self.journal.files[-1][7:]) + 1 if self.journal.files else 1
        generation = "%08x%08x%08x" % (segment, int(time.time()), random.getrandbits(32))
        with open("revision.txt") as source:
            self.revision_id = source.read().strip()
        self.journal.add(["boot", generation, self.revision_id, reason, outputs.mode])
        run = open_fixture(self.journal.add, name, outputs)
        super().__init__(run, generation)
        self.plan.at = self.calendar.at
        self.events = []
        self.observe()
        if self.journal.interrupted:
            self._event("Station", "Incomplete previous history detected")
        self.journal.flush()

    def close(self):
        """Leave a closed capture on a controlled stop."""
        self.run.close()
        self.journal.flush()

    def _time(self):
        """Label earlier events at observation time, including provisional ones."""
        return " ".join(self.calendar.display(self.tank.second))

    def _event(self, kind, text):
        """Keep a bounded browser view and a compact persistent physical record."""
        self.count += 1
        second = self.tank.second
        word = self.tank.panel.word
        level = round(self.tank.volume / self.tank.per_inch, 2)
        self.events.append(
            dict(
                id=self.count,
                second=second,
                time=self._time(),
                kind=kind,
                text=text,
                word=word,
                level=level,
            )
        )
        if len(self.events) > 20:
            self.events.pop(0)
        self.journal.add(["event", second, kind, text, word, level])

    def _plan_event(self, now):
        """Show just the changed rows, even for a full 32-step plan."""
        old = self.previous["rows"]
        changes = [
            "%d %s %s" % (i + 1, row["part"], row["state"])
            for i, row in enumerate(now["rows"])
            if i >= len(old) or row != old[i]
        ]
        self._event(
            "Experiment", label(now["plan"]) + " · " + (", ".join(changes) or "Step removed")
        )

    def _align(self):
        """Seek the local four-home pattern without advancing the physical station."""
        second = self.tank.second
        utc = self.calendar.origin + second
        self.offset = self.calendar.rule(utc)[1]
        align(self.run, utc + self.offset)
        self.journal.add(["clock", second, utc, self.calendar.zone, self.offset])
        self._event("Clock", self._time() + " · " + self.calendar.zone)
        self.revision += 1

    def synchronize(self, utc, zone):
        """Remember only a recognized zone. Existing holds remain in elapsed seconds."""
        before = self.calendar.zone
        self.calendar.correct(self.tank.second, utc, zone)
        if before != zone and not self.trial and read("zone.json") != zone:
            self.journal.save("zone.json", zone)
        self._align()

    def service(self):
        """Run one real-time service pass. Network traffic cannot manufacture ticks."""
        self.journal.index_step()
        if not self.run.service():
            return False
        now = self.tank.second
        if self.calendar.rule(self.calendar.origin + now)[1] != self.offset:
            self._align()
        self._observe_plan()
        if now % 30 == 0:
            self.journal.flush()
        if not self.trial and now >= self.next_flash:
            self.next_flash = now + 30
            try:
                stats = os.statvfs(".")
                self.flash = stats[0] * stats[4] // 1024
            except OSError:
                self.flash = None
        if hasattr(gc, "mem_free"):
            free = gc.mem_free()
            gc.collect()
            self.minimum = min(self.minimum, free) if self.minimum is not None else free
        return True

    def _observe_plan(self) -> None:
        """Include the final event but exclude subsequent activity at the same second."""
        self.observe()
        if self.first_record and self.plan.end is not None and self.after_plan is None:
            self.after_plan = self.journal.mark()

    def snapshot(self):
        """Expose timing, memory, persistence and clock status without any network secrets."""
        date, clock = self.calendar.display(self.tank.second)
        return dict(
            self.state(),
            date=date,
            clock=clock,
            zone=self.calendar.zone,
            synchronized=self.calendar.synced,
            last_sync=self.calendar.last,
            definition=self.definition,
            appliance="Pico trial" if self.trial else "Pico 2 W",
            last_plan=self.journal.last,
            started_at=self.started_at,
            log=self.journal.summary(),
            pending=self.run.pending is not None,
            setup_ssid=self.setup_ssid,
            setup_pending=self.setup_at is not None,
            health=dict(
                missed=self.run.missed,
                worst_ms=self.run.worst_ms,
                free_min=self.minimum,
                busy_pct=self.busy,
                flash_free_kib=self.flash,
                reset=self.reset,
                storage_error=self.journal.failed,
                revision=self.revision_id,
                outputs=self.run.outputs.mode,
            ),
        )

    def history(self):
        """Keep the interactive view short, even when flash contains weeks of events."""
        return dict(state=self.snapshot(), events=self.events, total=self.count)

    def _channels(self):
        """Name the reviewed masks in the same order as this panel's contact paths."""
        if self.tank.name == "sandfilter":
            names = (
                "high",
                "ro",
                "power",
                "stop",
                "demand",
                "lag",
                "current1",
                "current2",
                "permission",
                "S1",
                "S2",
            )
        else:
            names = (
                "high",
                "lag",
                "demand",
                "S1",
                "current1",
                "current2",
                "power",
                "alarm",
                "permission",
            )
        return dict(zip(names, self.tank.panel.bits))

    def export(self, experiment: bool = False):
        """Document the compact rows and distinguish commands from measurements."""
        return self.journal.export(
            dict(
                station=self.tank.name,
                format=self.tank.name + ("-experiment-v1" if experiment else "-appliance-v1"),
                state=self.snapshot(),
                units="Elapsed seconds, inches, commanded IN0-IN11. No electrical readings.",
                channels=self._channels(),
                fields=dict(
                    boot="run, package SHA256, reset, output mode (absent on older boots)",
                    start="model SHA256, household seed",
                    clock="second, UTC Unix seconds, IANA zone, offset seconds",
                    event="second, kind, detail, word, level",
                    control="[second, action, arguments...]",
                    plan="second, accepted plan",
                    word="second, word",
                    gap="second, missed polls",
                    end="second, trace count",
                ),
            ),
            self.first_record if experiment else None,
            self.after_plan if experiment else None,
        )

    def _save_plan(self):
        """Retain only portable choices, never the current physical state or countdowns."""
        rows = [{k: r[k] for k in FIELDS} for r in self.plan.rows]
        plan = (
            dict(format=getattr(self.tank, "plan_format", FORMAT), flow=self.plan.flow, rows=rows)
            if rows
            else None
        )
        self.journal.save("last.json", plan)
        self.journal.add(["plan", self.tank.second, plan])
        self.journal.flush()

    def control(self, data):
        """Reject stale or concurrent requests before changing any live state."""
        if not isinstance(data, dict):
            return 400, {"error": "Choose a simulation control."}
        if self.setup_at is not None:
            return 409, {"error": "Fixture setup is starting."}
        if self.run.pending or data.get("revision") != self.generation + "-" + str(self.revision):
            return 409, {"error": "The fixture changed. Review the live state and try again."}
        if data.get("op") == "service":
            return self._request_test(data)
        if data.get("op") == "setup":
            return self._request_setup(data)
        return self._station_control(data)

    def _request_test(self, data: dict) -> tuple:
        """Only an idle commissioned fixture may hand its pins to Service Test."""
        if self.trial or self.run.outputs.mode != "K.9" or data.get("confirm") is not True:
            return 403, {
                "error": "Confirm that the monitor test has ended on the connected fixture."
            }
        if (
            self.plan.state == "running"
            or self.tank.mode != "standby"
            or self.run.pending is not None
        ):
            return 409, {"error": "End the experiment and turn inflow off before testing."}
        self._event("Station", "Operator requested Service Test")
        self.test_requested = True
        self.setup_at = time.ticks_add(time.ticks_ms(), 1500)
        return 200, {"service": True}

    def _request_setup(self, data):
        """Reserve the restart on the station loop and allow time for the HTTP reply."""
        if self.trial or data.get("confirm") is not True:
            return 403, {"error": "Confirm setup on the physical fixture."}
        self._event("Station", "Operator requested restart in setup")
        self.setup_at = time.ticks_add(time.ticks_ms(), 1500)
        return 200, {"setup": True}

    def _station_control(self, data):
        """Apply a station command only after admission and retain accepted plans."""
        begin = data.get("op") == "begin"
        marker = self.journal.mark() if begin else None
        try:
            self._control(data)
        except (KeyError, TypeError, OverflowError):
            return 400, {"error": "Check the equipment and time settings."}
        except ValueError as exc:
            return 400, {"error": str(exc)}
        if data["op"] in ("begin", "edit"):
            self.definition += 1
        if begin:
            self.first_record = marker
            self.after_plan = None
            self.started_at = self._time() if self.calendar.synced else "Clock not synchronized"
        if data["op"] in ("begin", "edit") or (
            data["op"] in ("flow", "mode") and self.plan.state == "running"
        ):
            self._save_plan()
        if self.run.pending:
            self.revision += 1
        self._observe_plan()
        return 200, self.snapshot()
