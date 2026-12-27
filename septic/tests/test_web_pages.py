"""Packaged shared presentation and configured identity checks with private state."""

import json
from pathlib import Path
import tempfile
import unittest
from core.configuration import load
from core.monitoring_engine import Engine
from core.administration import Control
from core.web_pages import render_page


class WebPageTests(unittest.TestCase):
    # Native and simulator pages must inline the exact shared renderer without external routes.
    def test_packaged_fragment_and_names(self):
        for name in (
            "core/web/visitor.html",
            "core/web/administration.html",
            "targets/simulator/web/phone.html",
        ):
            page = render_page(name)
            self.assertNotIn("<!-- subscriber-rows -->", page)
            if name.endswith("/visitor.html"):
                self.assertNotIn("window.PhoneRows=", page)
            else:
                self.assertIn("window.PhoneRows=", page)
        with tempfile.TemporaryDirectory(dir="/dev/shm") as folder:
            root = Path(folder)
            c = load("targets/simulator/config.json")
            c.update(
                system_name="Cedar Lift",
                site_name="Cedar Association",
                station_number="+12065550180",
                volatile_directory=str(root / "ram"),
                counter_snapshot_directory=str(root / "meters"),
                subscriptions_file=str(root / "phones"),
                recipients=[],
                partner={"name": "Ridge Filter", "number": "+12065550181", "service": "disabled"},
            )
            path = root / "config.json"
            path.write_text(json.dumps(c))
            engine = Engine(c)
            control = Control(engine, path)
            engine.control = control
            engine.subscriptions.command("+12065550101", "SUBSCRIBE Neighbor")
            state = control.visitor("visitor_state")
            self.assertEqual(state["name"], "Lift Station")
            self.assertEqual(state["partner_name"], "Sand Filter")
            self.assertEqual(state["site_name"], "Cedar Association")
            self.assertEqual(state["station_phone"], "(206) 555-0180")
            self.assertEqual(state.pop("partner_phone"), "(206) 555-0181")
            self.assertNotIn("+12065550181", json.dumps(state))
            self.assertNotIn("(206) 555-0181", json.dumps(state))
            self.assertIn("Neighbor", state["subscribers"])
            self.assertNotIn("+12065550101", json.dumps(state))
            self.assertNotIn("(206) 555-0101", json.dumps(state))

    # Native pages have no installation-specific branding or legacy role label.
    def test_monitor_templates_are_site_neutral(self):
        for name in ("core/web/visitor.html", "core/web/administration.html"):
            text = render_page(name)
            for value in ("Sun Chelan Shores", "Lakeside Lift Station"):
                self.assertNotIn(value, text)
        self.assertEqual(load("targets/advantech/config.json")["system_name"], "New Monitor")
