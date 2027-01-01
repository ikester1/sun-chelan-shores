"""Check the disconnected appliance with controlled deadlines, flash and network replies."""

from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import Mock, patch

from fixture.targets.pico import internet, live
from fixture.targets.pico.adapter import Outputs
from fixture.targets.pico.appliance import Appliance
from fixture.targets.pico.calendar import Calendar, MONDAY, align
from fixture.targets.pico.runtime import Board, SetupRequested
from fixture.targets.pico.pages import MAX_TRANSFERS, PAGE, Pages
from fixture.targets.pico.server import Client, response
from fixture.targets.pico.storage import Journal, read
from tests.test_planner import row
from tests.test_targets import Clock, Pin
from tools import build_appliance, build_pico, install_pico
from tools.fixture_inputs import ZONE
from tools.sandfilter_inputs import CONTROLLER as SAND_DRAWING, profile as sand_profile


class ApplianceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """Generate the drawing-checked package with only the two test zones."""
        cls.files = build_appliance.bundle({"UTC", ZONE.key})

    def setUp(self):
        """Use only disposable station files and an elapsed timer that crosses wraps."""
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(tmp.name)
        for name, data in self.files.items():
            path = Path(name)
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(data)
        self.clock = Clock()
        for method in ("ticks_ms", "ticks_diff", "ticks_add"):
            self.enter_patch(patch.object(time, method, getattr(self.clock, method), create=True))

    def enter_patch(self, context):
        """Restore substituted device services even when a check fails."""
        self.addCleanup(context.stop)
        return context.start()

    def boot(self):
        """Disconnect the station and verify fresh startup before any time or network sample."""
        app = Appliance(False, "test reset")
        self.addCleanup(app.close)
        self.assertFalse(app.run.outputs.pins)
        self.assertEqual(
            (app.tank.mode, app.tank.panel.word, app.plan.state), ("standby", 0x140, "idle")
        )
        return app

    def test_compact_control_waits_for_reported_float(self) -> None:
        """An accepted hold and its release leave all readings unchanged until the tick."""
        app = self.boot()
        for op, held in (("fail", False), ("restore", True)):
            before = app.snapshot()
            cmd = dict(op=op, part="lead", revision=before["revision"], reply="live")
            if op == "fail":
                cmd.update(fault="wet", duration=0)
            self.clock.wait(240)
            body = json.dumps(cmd).encode()
            status, _, raw = response(app, "/api/control", body)
            self.assertEqual(status, 200)
            self.assertLessEqual(len(raw), PAGE)
            reply = json.loads(raw)
            self.assertNotIn("live_fields", reply)
            self.assertEqual(reply["next_read_ms"], 760)
            data = dict(zip(live.FIELDS, reply["values"]))
            self.assertTrue(data["pending"])
            for key in ("contacts", "faults", "word"):
                self.assertEqual(data[key], before[key])
            self.assertEqual(data["contacts"]["lead"], held)
            self.assertEqual(response(app, "/api/control", body)[0], 409)
            self.clock.wait(759)
            self.assertFalse(app.service())
            self.assertEqual(app.snapshot()["contacts"]["lead"], held)
            self.clock.wait(1)
            self.assertTrue(app.service())
            update = json.loads(response(app, "/api/live", b"")[2])
            self.assertNotIn("next_read_ms", update)
            data = dict(zip(live.FIELDS, update["values"]))
            self.assertFalse(data["pending"])
            self.assertEqual(data["contacts"]["lead"], not held)
            self.assertEqual("lead" in data["faults"], not held)

    def test_compact_flow_preserves_full_reply_for_older_clients(self) -> None:
        """Only opted-in controls return a compact snapshot of the applied flow."""
        app = self.boot()
        for compact in (True, False):
            flow = "exercise" if compact else "normal"
            cmd = dict(op="flow", flow=flow, revision=app.snapshot()["revision"])
            if compact:
                cmd["reply"] = "live"
            status, _, raw = response(app, "/api/control", json.dumps(cmd).encode())
            self.assertEqual(status, 200)
            reply = json.loads(raw)
            if compact:
                self.assertLessEqual(len(raw), PAGE)
                self.assertEqual(reply, json.loads(response(app, "/api/live", b"")[2]))
                reply = dict(zip(live.FIELDS, reply["values"]))
            else:
                self.assertIn("live_fields", reply)
            self.assertEqual(reply["flow"], flow)
            self.assertFalse(reply["pending"])
            self.assertEqual(reply["mode"], "standby")

    def test_live_plan_version(self) -> None:
        """One step transition changes progress. An edit requires a new definition."""
        app = self.boot()
        rows = [row("power", "off", "after", 2 + 5 * i, 3) for i in range(32)]
        status, state = app.control(
            dict(op="begin", revision=app.snapshot()["revision"], rows=rows)
        )
        self.assertEqual(status, 200)
        for _ in range(2):
            self.clock.wait(1000)
            app.service()
        _, _, body = response(app, "/api/live", b"")
        self.assertLessEqual(len(body), PAGE)
        update = json.loads(body)
        self.assertEqual(update["definition"], state["definition"])
        self.assertEqual(update["steps"], "a" + "p" * 31)
        self.assertNotIn("rows", update)
        self.assertEqual(dict(zip(live.FIELDS, update["values"]))["word"], 0)
        status, changed = app.control(
            dict(op="edit", revision=app.snapshot()["revision"], index=31, row=None)
        )
        self.assertEqual(status, 200)
        self.assertNotEqual(changed["definition"], state["definition"])

    def test_selector_override(self) -> None:
        """Publish actual positions on the tick and include the final move in the export."""
        app = self.boot()
        rows = [row("switch1", "off"), row("alternator", "a")]
        status, _ = app.control(dict(op="begin", revision=app.snapshot()["revision"], rows=rows))
        self.assertEqual(status, 200)
        self.clock.wait(1000)
        app.service()
        for part, position in (("switch1", "man"), ("alternator", "b")):
            before = app.snapshot()
            command = dict(
                op="select", part=part, position=position, reply="live", revision=before["revision"]
            )
            status, _, raw = response(app, "/api/control", json.dumps(command).encode())
            self.assertEqual(status, 200)
            queued = dict(zip(live.FIELDS, json.loads(raw)["values"]))
            self.assertTrue(queued["pending"])
            self.assertEqual(queued["positions"], before["positions"])
            self.clock.wait(1000)
            app.service()
            update = json.loads(response(app, "/api/live", b"")[2])
            sampled = dict(zip(live.FIELDS, update["values"]))
            self.assertEqual(sampled["positions"][part], position)
            self.assertNotIn(part, sampled["expiry"])
        self.assertLess(sampled["net_gpm"], 0)
        self.assertEqual(update["steps"], "dd")
        self.assertEqual(update["times"], [[0, 1, 2], [1, 1, 3]])
        records = json.loads(b"".join(app.export(experiment=True)))["records"]
        changes = [r[1] for r in records if r[0] == "control" and r[1][1] == "select"]
        self.assertEqual(
            changes, [[2, "select", "switch1", "man"], [3, "select", "alternator", "b"]]
        )
        self.assertEqual([r[2]["rows"] for r in records if r[0] == "plan"], [rows])

    def test_live_times(self) -> None:
        """Report observed pump calls, early clearance and cancelled pending steps."""
        state = self.boot().snapshot()
        state["plan"]["rows"] = [
            dict(row(when="call"), due=20, state="active"),
            dict(row(), due=3, state="done", ended=7),
            dict(row(when="call"), due=None, state="cancelled", ended=30),
            dict(row(duration=15), due=5, state="done", ended=20),
        ]
        change = live.readings(state)
        self.assertEqual(change["steps"], "adcd")
        self.assertEqual(change["times"], [(0, 20, None), (1, 3, 7), (2, None, 30), (3, 5, 20)])

    def test_paged_export(self) -> None:
        """Reassemble exact UTF-8 bytes across page boundaries and reject stale cursors."""
        pages = Pages()
        app = self.boot()
        app._event("Station", "·" * PAGE)
        expected = b"".join(app.export())
        status, data, token = pages.read(app.generation, app.export())
        self.assertEqual(status, 200)
        self.assertEqual(len(data), PAGE)
        app._event("Station", "Outside the snapshot")
        while token:
            old = token
            status, more, token = pages.read(app.generation, key=old)
            self.assertEqual(status, 200)
            self.assertLessEqual(len(more), PAGE)
            data += more
            self.assertEqual(pages.read(app.generation, key=old)[0], 410)
        self.assertEqual(data, expected)

    def test_two_viewers_during_full_plan(self) -> None:
        """Interleave a history and an experiment download while the station keeps sampling."""
        app = self.boot()
        path = Path(__file__).resolve().parents[1] / "experiments/lakeside-14-day.json"
        plan = json.loads(path.read_text())
        cmd = dict(op="begin", revision=app.snapshot()["revision"], **plan)
        self.assertEqual(app.control(cmd)[0], 200)
        for i in range(24):
            app._event("Station", "Before download " + str(i))
        pages = Pages()
        downloads = [
            pages.read(app.generation, app.export(experiment)) for experiment in (False, True)
        ]
        starts = app.tank.second
        data = [bytearray(), bytearray()]
        while any(downloads):
            self.clock.wait(1000)
            self.assertTrue(app.service())
            for i, part in enumerate(downloads):
                if part is None:
                    continue
                status, chunk, token = part
                self.assertEqual(status, 200)
                self.assertLessEqual(len(chunk), PAGE)
                data[i].extend(chunk)
                downloads[i] = pages.read(app.generation, key=token) if token else None
            self.assertEqual(len(app.history()["events"]), 20)
            self.assertEqual(app.run.missed, 0)
        self.assertGreater(app.tank.second, starts)
        self.assertFalse(pages.pending)
        for content in data:
            snapshot = json.loads(content)
            self.assertEqual(snapshot["state"]["second"], starts)
            self.assertEqual(snapshot["state"]["run"], app.generation)
            self.assertEqual(len(snapshot["state"]["plan"]["rows"]), 32)
            self.assertEqual(snapshot["damaged_records_or_segments"], 0)
            self.assertIn(["plan", starts, plan], snapshot["records"])

    def test_abandoned_pages(self) -> None:
        """Bound slow readers and release their generators even without another request."""
        pages = Pages()
        sources = []
        for _ in range(MAX_TRANSFERS + 1):
            source = Mock()
            source.__next__ = Mock(return_value=b"x" * (PAGE + 1))
            sources.append(source)
            status, _, _ = pages.read("boot", source)
        self.assertEqual(status, 503)
        sources[-1].close.assert_called_once()
        self.clock.wait(16000)
        pages.expire()
        self.assertFalse(pages.pending)
        for source in sources:
            source.close.assert_called_once()

    def test_setup_admission(self) -> None:
        """Stale tabs, missing consent and workstation trials cannot restart the board."""
        app = self.boot()
        request = dict(op="setup", revision=app.snapshot()["revision"], confirm=True)
        for invalid in (dict(confirm=False), dict(confirm=1), dict(revision="expired")):
            self.assertGreaterEqual(app.control(dict(request, **invalid))[0], 400)
        app.trial = True
        self.assertEqual(app.control(request)[0], 403)
        self.assertIsNone(app.setup_at)

    def test_setup_during_run(self) -> None:
        """An operator may explicitly end a live run by restarting in setup."""
        app = self.boot()
        rev = app.snapshot()["revision"]
        request = dict(
            op="begin", revision=rev, rows=[row("power", "off", "after", 10, 30)], flow="normal"
        )
        status, state = app.control(request)
        self.assertEqual(status, 200)
        self.assertEqual(state["plan"]["state"], "running")
        self.assertEqual(state["mode"], "normal")
        self.assertEqual(app.control(dict(op="setup", revision=rev, confirm=True))[0], 409)
        self.assertEqual(
            app.control(dict(op="setup", revision=state["revision"], confirm=True))[0], 200
        )
        self.assertIsNotNone(app.setup_at)
        self.assertIn("restart in setup", app.events[-1]["text"])
        self.assertIsNotNone(read("last.json"))

    def test_setup_with_inflow(self) -> None:
        """Manual inflow alone does not require an extra stop operation."""
        app = self.boot()
        app.run.session.inflow(False)
        app.observe()
        self.assertNotEqual(app.tank.mode, "standby")
        self.assertEqual(
            app.control(dict(op="setup", revision=app.snapshot()["revision"], confirm=True))[0], 200
        )

    def test_setup_response(self) -> None:
        """The first write includes a complete JSON acknowledgement before Wi-Fi drops."""
        app = self.boot()
        conn = Mock()
        client = Client(conn)
        body = json.dumps(
            dict(op="setup", confirm=True, revision=app.snapshot()["revision"])
        ).encode()
        self.assertFalse(app.snapshot()["setup_pending"])
        client.reply(*client._response(app, "/api/control", body))
        conn.write.side_effect = len
        client.send()
        headers, data = conn.write.call_args.args[0].split(b"\r\n\r\n")
        self.assertIn(b"Content-Length: %d" % len(data), headers)
        self.assertEqual(json.loads(data), {"setup": True})
        self.assertTrue(app.snapshot()["setup_pending"])
        self.assertFalse(client.send())

    def test_setup_handoff(self) -> None:
        """Reserve the restart through tick wrap and reject a racing station change."""
        app = self.boot()
        rev = app.snapshot()["revision"]
        request = dict(op="setup", revision=rev, confirm=True)
        self.assertEqual(app.control(request), (200, {"setup": True}))
        self.assertEqual(app.control(request)[0], 409)
        self.assertEqual(app.control(dict(op="inflow", paused=False, revision=rev))[0], 409)
        board = Board.__new__(Board)
        board.heartbeat = Mock()
        board.wlan = Mock()
        board.wlan.isconnected.return_value = False
        board._reconnect = Mock()
        self.clock.wait(1499)
        self.assertEqual(board.service(app, False), (None, ()))
        self.clock.wait(1)
        with self.assertRaises(SetupRequested):
            board.service(app, False)

    def test_start_and_correction(self):
        """A realignment changes the next household interval, leaving pending deadlines intact."""
        app = self.boot()
        candidate = row("power", "off", "at", 21610)
        with self.assertRaises(ValueError):
            app.run.session.begin([candidate])
        self.assertEqual(app.tank.mode, "standby")
        app.synchronize(MONDAY, "UTC")
        app.run.session.begin([candidate])
        self.assertEqual(app.tank.mode, "normal")
        self.clock.wait(1000)
        app.service()
        level = app.tank.volume
        app.synchronize(MONDAY + 86400 * 87 + 20527, ZONE.key)
        self.assertEqual(
            (app.tank.volume, app.tank.second, app.plan.rows[0]["due"]), (level, 1, 10)
        )
        for _ in range(9):
            self.clock.wait(1000)
            app.service()
        self.assertEqual(app.tank.panel.word, 0)
        self.assertEqual(read("zone.json"), ZONE.key)
        self.assertEqual(app.run.missed, 0)

    def test_schedule(self):
        """Check each indexed day including a repeated schedule and a mid-row seek."""
        app = self.boot()
        data = self.files["households.bin"]
        index = 0
        boundary = 0
        for day in range(112):
            target = day * 86400 + 17923
            while boundary <= target:
                length, rate = struct.unpack_from("<HH", data, index)
                boundary += length
                index += 4
            align(app.run, MONDAY + target + build_pico.PERIOD)
            self.assertEqual(
                (app.run.session.rate, app.run.session.boundary), (rate, boundary - target)
            )

    def test_local_deadlines(self):
        """Skip the nonexistent 02:30 and use the second 01:30 if the first has passed."""
        clock = Calendar()
        spring = datetime(2026, 3, 8, 1, 30, tzinfo=ZONE)
        clock.correct(0, int(spring.timestamp()), ZONE.key)
        self.assertEqual(clock.at(0, 9000), 86400)
        fall = datetime(2026, 11, 1, 1, 45, tzinfo=ZONE, fold=0)
        clock.correct(0, int(fall.timestamp()), ZONE.key)
        self.assertEqual(clock.at(0, 5400), 2700)
        self.assertEqual(clock.display(2700), ("Sun, Nov 1, 2026", "1:30:00 AM PST"))
        with self.assertRaises(ValueError):
            clock.correct(10, 0, ZONE.key)

    def test_plan_inflow(self):
        """Start in one request and leave flash and live controls intact on rejected changes."""
        app = self.boot()
        status, active = app.control(
            dict(
                op="begin",
                revision=app.snapshot()["revision"],
                rows=[row(when="call")],
                flow="exercise",
            )
        )
        self.assertEqual((status, active["mode"]), (200, "exercise"))
        saved = Path("last.json").read_bytes()
        change = dict(op="flow", flow="heavy", revision=active["revision"])
        stop = dict(op="inflow", paused=True, revision=active["revision"])
        self.assertEqual(app.control(change)[0], 400)
        self.assertEqual(app.control(stop)[0], 400)
        self.assertEqual(app.snapshot(), active)
        self.assertEqual(Path("last.json").read_bytes(), saved)
        self.assertEqual(app.control(dict(change, confirmed=True))[0], 200)
        self.assertEqual(app.control(dict(stop, confirmed=True))[0], 409)
        self.assertEqual(app.tank.mode, "heavy")

    def test_same_edge(self):
        """A pending write survives browser loss. A second operator cannot share its revision."""
        app = self.boot()
        before = app.snapshot()
        change = dict(
            op="fail", part="power", fault="off", duration=10, revision=before["revision"]
        )
        self.assertEqual(app.control(change)[0], 200)
        self.assertEqual(app.control(change)[0], 409)
        self.assertEqual(app.tank.second, 0)
        self.clock.wait(1000)
        app.service()
        self.assertEqual(app.tank.panel.word, 0)
        self.clock.wait(3150)
        app.service()
        self.assertEqual((app.run.missed, app.run.worst_ms), (2, 2150))
        capture = json.loads(b"".join(app.export()))
        self.assertIn(["gap", 2, 2], capture["records"])
        self.assertIn(["control", [1, "fail", "power", "off", 10]], capture["records"])

    def test_history_summary(self) -> None:
        """Recover old segments incrementally and count the pending tail once."""
        log = Journal(size=130, limit=3)
        log.add(["event", 1, "Station", "Standby"])
        log.add(["clock", 3, MONDAY + 3, "UTC", 0])
        log.flush()
        previous = log.summary()
        self.assertEqual(previous["oldest"][-1], MONDAY + 1)
        recovered = Journal(size=130, limit=3)
        self.assertTrue(recovered.summary()["indexing"])
        while recovered.scan is not None:
            recovered.index_step()
        self.assertEqual(recovered.summary(), previous)
        recovered.add(["event", 7, "Test", "Second boot"])
        self.assertEqual(recovered.summary()["records"], 3)
        recovered.flush()
        self.assertEqual(
            recovered.summary()["bytes"], sum(Path(f).stat().st_size for f in recovered.files)
        )
        for tick in range(10):
            recovered.add(["event", tick, "Station", "Running"])
            recovered.flush()
        data = json.loads(b"".join(recovered.export({})))
        summary = recovered.summary()
        self.assertEqual(summary["records"], len(data["records"]))
        self.assertEqual(summary["oldest"][1:4], data["records"][0][1:4])

    def test_experiment_range(self) -> None:
        """Two experiments sharing an elapsed second must not share a record."""
        app = self.boot()
        app.synchronize(MONDAY, "UTC")
        for part in ("pump1", "pump2"):
            status, _ = app.control(
                dict(op="begin", rows=[row(part, duration=2)], revision=app.snapshot()["revision"])
            )
            self.assertEqual(status, 200)
            interim = app.export(experiment=True)
            for _ in range(3):
                self.clock.wait(1000)
                app.service()
            self.assertEqual(json.loads(b"".join(interim))["state"]["plan"]["state"], "running")
            self.assertEqual(app.plan.state, "completed")
            app._event("Station", "Outside experiment")
            data = json.loads(b"".join(app.export(experiment=True)))
            self.assertTrue(data["start_retained"])
            self.assertNotIn("Outside experiment", str(data["records"]))
            self.assertEqual(
                [r[2]["rows"][0]["part"] for r in data["records"] if r[0] == "plan"], [part]
            )
            self.assertIn("Completed", str(data["records"]))
        self.assertIn("Outside experiment", str(json.loads(b"".join(app.export()))["records"]))

    def test_cancelled_export(self) -> None:
        """A cancellation closes the interval before later operations or log rotation."""
        app = self.boot()
        revision = app.snapshot()["revision"]
        status, active = app.control(dict(op="begin", rows=[row()], revision=revision))
        self.assertEqual(status, 200)
        self.assertEqual(app.control(dict(op="cancel", revision=active["revision"]))[0], 200)
        self.clock.wait(1000)
        app.service()
        self.assertEqual(app.plan.state, "cancelled")
        app._event("Station", "After cancellation")
        capture = json.loads(b"".join(app.export(experiment=True)))
        self.assertNotIn("After cancellation", str(capture["records"]))
        app.journal.limit = 1
        app.journal.size = 32
        app._event("Station", "Later")
        rotated = json.loads(b"".join(app.export(experiment=True)))
        self.assertFalse(rotated["start_retained"])
        self.assertEqual(rotated["records"], [])

    def test_journal(self):
        """Recover intact records before a torn tail and report the hole without replaying it."""
        log = Journal(size=48, limit=2)
        for i in range(18):
            log.add([i, "reading"])
            log.flush()
        self.assertEqual(len(log.files), 2)
        with open(log.files[-1], "ab") as stream:
            stream.write(b"torn")
        recovered = Journal()
        self.assertTrue(recovered.interrupted)
        recovered.add(["new boot"])
        data = json.loads(b"".join(recovered.export({"run": 1})))
        self.assertEqual(data["damaged_records_or_segments"], 1)
        self.assertEqual(data["records"][-2:], [[17, "reading"], ["new boot"]])
        with patch("builtins.open", side_effect=OSError):
            recovered.add(["incomplete"])
            recovered.flush()
        self.assertTrue(recovered.failed)

    def test_download_during_edit(self):
        """A slow reader sees one coherent state even when an edit arrives before its first read."""
        app = self.boot()
        download = app.export()
        app.run.session.begin([row("power", "off")])
        self.clock.wait(1000)
        app.service()
        exported = json.loads(b"".join(download))
        self.assertEqual(exported["state"]["faults"], {})
        self.assertEqual(exported["state"]["plan"]["rows"], [])
        self.assertFalse(any(r[0] == "control" for r in exported["records"]))
        self.assertEqual(app.tank.faults, {"power": "off"})

    def test_usb(self):
        """Check transfer order and that credentials stay out of packages and shell arguments."""
        self.assertFalse({"wifi.json", "last.json", "zone.json"} & self.files.keys())
        self.assertFalse(any("monitor" in n or "workstation" in n for n in self.files))
        package = Path("test.zip")
        build_pico.save(self.files, package)
        run = self.enter_patch(patch.object(install_pico.subprocess, "run"))
        self.enter_patch(patch.object(time, "sleep"))
        self.enter_patch(patch("builtins.input", side_effect=["trial-network", ""]))
        self.enter_patch(patch.object(install_pico, "getpass", return_value="trial-password"))
        install_pico.install("serial-test", True, package)
        copy = run.call_args.args[0]
        self.assertNotIn("trial-password", str(copy))
        self.assertNotIn("trial-network", str(copy))
        self.assertIn("os.rename('main.py','main.previous')", run.call_args_list[0].args[0][4])
        self.assertEqual(copy[-8:-3], ["cp", "main.py", ":main.new", "+", "exec"])
        self.assertIn("os.rename('main.new','main.py')", copy[-3])
        self.assertEqual(copy[-2:], ["+", "reset"])
        install_pico.install("serial-test", False, package)
        self.assertNotIn("wifi", str(run.call_args))
        for command in (copy, run.call_args.args[0]):
            self.assertEqual(command[9:15], ["cp", "-r", "fixture", "web", ":.", "+"])

    def test_station_data(self):
        """Check the two libraries, drawings and network identities in one fixture."""
        self.assertIn("fixture/core/sandfilter.py", self.files)
        self.assertIn(b"lakeside-plan", self.files["web/index.html"])
        self.assertNotIn(b"sandfilter-plan", self.files["web/index.html"])
        self.assertNotIn(b"lakeside-plan", self.files["web/sand.html"])
        self.assertIn(b"sandfilter-plan-v1", self.files["web/sand.html"])
        data = json.loads(self.files["sandfilter.json"])
        self.assertEqual(data["drawings"][0], sha256(SAND_DRAWING.read_bytes()).hexdigest())
        self.assertNotEqual(data["identity"], json.loads(self.files["lakeside.json"])["identity"])
        with self.assertRaises(ValueError):
            build_pico.prepare(
                sand_profile(),
                dict(format="lakeside-plan-v2", flow="normal", rows=[row("power", "off")]),
            )
        network, machine = Mock(), Mock()
        machine.reset_cause.return_value = 1
        with patch.dict(sys.modules, {"network": network, "machine": machine}):
            Board("sandfilter")
        network.hostname.assert_called_once_with("sandfilter")

    def test_sand_outputs(self):
        """Exercise all eleven Sand Filter bits and keep the unused channel low."""
        outputs = Outputs(Pin, sand=True)
        for word in range(2048):
            outputs.write(word)
            self.assertEqual(sum(p.state << p.number for p in outputs.pins), word)
        with self.assertRaises(ValueError):
            outputs.write(0x800)
        outputs.clear()
        self.assertFalse(any(pin.state for pin in outputs.pins))

    def test_sand_shot(self):
        """Follow the S04 timer edges through the actual package, saved plan and history."""
        Path("households.bin").unlink()
        Path("days.bin").unlink()
        app = Appliance(False, "test reset", "sandfilter")
        self.addCleanup(app.close)
        self.assertFalse(app.run.outputs.pins)
        self.assertEqual(app.snapshot()["word"], 0x106)
        rows = [row(part, "wet", duration=4000) for part in ("ro", "stop", "lead", "lag")]
        plan = dict(format="sandfilter-plan-v1", flow="normal", rows=rows)
        request = dict(plan, op="begin", revision=app.snapshot()["revision"])
        self.assertEqual(app.control(dict(request, format="lakeside-plan-v2"))[0], 400)
        self.assertEqual(app.control(request)[0], 200)
        self.assertEqual(read("last.json"), plan)
        for second, word, delay, shot in (
            (1, 0x37E, None, None),
            (541, 0x13E, 1620, None),
            (2160, 0x13E, 1, None),
            (2161, 0x57E, 0, 240),
            (2401, 0x13E, 0, 0),
        ):
            while app.tank.second < second:
                self.clock.wait(1000)
                app.service()
            state = app.snapshot()
            self.assertEqual(
                (app.run.outputs.word, state["delay"], state["shot"]), (word, delay, shot)
            )
        capture = json.loads(b"".join(app.export()))
        self.assertEqual(capture["channels"]["lag"], 32)
        self.assertIn(["word", 2161, 0x57E], capture["records"])
        self.assertFalse(capture["damaged_records_or_segments"])

    def test_lookup(self):
        """Validate DNS matching, zone format and NTP timestamp without contacting a service."""
        question = bytes.fromhex("12340100000100000000000001610000010001")
        reply = question[:2] + bytes.fromhex("81800001000100000000") + question[12:]
        reply += bytes.fromhex("c00c000100010000003c0004c0000201")
        self.assertEqual(internet.address(reply, question), "192.0.2.1")
        with self.assertRaises(ValueError):
            internet.address(reply, b"xx" + question[2:])
        self.assertEqual(
            internet.parse_zone(b'HTTP/1.1 200 OK\r\n\r\n{"status":"success","timezone":"UTC"}'),
            "UTC",
        )
        nonce = b"01234567"
        pkt = bytearray(48)
        pkt[0:2] = bytes([36, 1])
        pkt[24:32] = nonce
        pkt[40:44] = struct.pack(">I", MONDAY + 2208988800)
        self.assertEqual(internet.utc_sample(pkt, nonce), MONDAY)
        with self.assertRaises(ValueError):
            internet.utc_sample(pkt, b"badmatch")

    def test_outage(self):
        """Unresponsive DNS yields to local control and cannot move a previously accepted delay."""
        app = self.boot()
        app.run.session.begin([row("power", "off", "after", 5)])
        refresh = internet.Refresh(None)
        with patch.object(internet, "local_zone", side_effect=lambda dns: (n for n in range(100))):
            for _ in range(8):
                refresh.service(app, "unused")
                self.clock.wait(1000)
                app.service()
        self.assertFalse(app.calendar.synced)
        self.assertEqual((app.tank.second, app.tank.panel.word), (8, 0))
        self.assertGreater(refresh.due, app.tank.second)

    def test_board_services(self):
        """Check a delayed clock sample and watchdog ownership during loss of Wi-Fi."""
        app = self.boot()
        machine, network = Mock(), Mock()
        machine.reset_cause.return_value = 1
        wlan = network.WLAN.return_value
        wlan.ifconfig.return_value = ("192.0.2.10", "", "", "192.0.2.2")
        wlan.isconnected.return_value = True
        with patch.dict(sys.modules, {"machine": machine, "network": network}):
            board = Board()

        def lookup(value):
            """Yield once as a nonblocking response would, then complete the lookup."""
            yield
            return value

        with (
            patch.object(internet, "local_zone", return_value=lookup(ZONE.key)),
            patch.object(internet, "internet_time", return_value=lookup(MONDAY)),
        ):
            for _ in range(4):
                board.service(app, app.service())
        self.assertTrue(app.calendar.synced)
        self.assertEqual(read("zone.json"), ZONE.key)
        machine.WDT.return_value.feed.assert_not_called()
        wlan.isconnected.return_value = False
        self.clock.wait(1000)
        self.assertEqual(board.service(app, app.service()), (None, ()))
        machine.WDT.return_value.feed.assert_called_once()
        self.assertEqual(app.tank.second, 1)

    def test_radio_recovery(self) -> None:
        """A stalled join cycles only the radio. A later outage gets fresh retries."""
        app = self.boot()
        network = Mock()
        wlan = network.WLAN.return_value
        wlan.isconnected.return_value = False
        wlan.ifconfig.return_value = ("192.0.2.10", "", "", "192.0.2.2")
        machine = Mock()
        machine.reset_cause.return_value = 1
        with patch.dict(sys.modules, {"machine": machine, "network": network}):
            board = Board()
        board.refresh = Mock()
        board.service(app, False)
        wlan.connect.assert_not_called()
        board.ssid = "lab"
        for second in range(61):
            app.tank.second = second
            board.service(app, True)
            if second < 60:
                wlan.disconnect.assert_not_called()
        self.assertEqual(wlan.connect.call_count, 2)
        wlan.disconnect.assert_called_once()
        wlan.active.assert_called_with(False)
        wlan.active.return_value = False
        app.tank.second = 61
        board.service(app, True)
        wlan.active.assert_called_with(True)
        self.assertEqual(wlan.connect.call_count, 3)
        wlan.config.assert_called_with(pm=wlan.PM_NONE)
        self.assertEqual(wlan.config.call_count, 3)
        wlan.config.side_effect = ValueError("Unsupported radio mode")
        wlan.isconnected.return_value = True
        self.assertEqual(board.service(app, False)[0], "192.0.2.10")
        wlan.isconnected.return_value = False
        board.service(app, False)
        self.assertEqual(wlan.connect.call_count, 4)
        wlan.disconnect.assert_called_once()
