"""History fingerprints identify frozen generating inputs without consulting a monitor."""

import copy
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

from fixture.targets.workstation.adapter import Run
from fixture.targets.workstation.browser import Browser
from fixture.targets.workstation.provenance import source_id
from tools.fixture_inputs import BOARD, START, profile
from tools.sandfilter_inputs import profile as sand_profile


class ProvenanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """Prepare one reviewed physical profile without live site settings."""
        cls.source = profile(shunt_trip=True)

    def view(self, source=None, seed=1):
        """Create a fresh station identity using the supplied generating recipe."""
        return Browser(Run.from_profile(source or self.source, seed))

    def test_same_inputs_have_same_fingerprint_and_public_recipe(self):
        """Different run tokens do not change the identity of identical generating inputs."""
        a, b = self.view(), self.view()
        self.assertNotEqual(a.generation, b.generation)
        self.assertEqual(a.metadata["fixture_sha256"], b.metadata["fixture_sha256"])
        recipe = a.metadata["generating_inputs"]
        self.assertEqual(source_id(recipe), a.metadata["fixture_sha256"])
        self.assertEqual(recipe["parameters"]["rates"], list(a.tank.rates))
        self.assertIn("bench-fixture/pcb/das-fixture.kicad_sch", recipe["sources"])
        self.assertTrue(all(not Path(name).is_absolute() for name in recipe["sources"]))

    def test_physical_and_household_inputs_change_identity(self):
        """Pump flow, geometry, timing, household settings, seed and station remain distinct."""
        baseline = self.view().metadata["fixture_sha256"]
        geometry = dict(self.source.settings, lake_gallons_per_inch=36)
        households = dict(self.source.settings, gallons_per_person_day=61)
        variants = (
            self.source._replace(rates=(0, 54, 104)),
            self.source._replace(settings=geometry),
            self.source._replace(on=self.source.on + 1),
            self.source._replace(settings=households),
            sand_profile(),
        )
        for source in variants:
            self.assertNotEqual(self.view(source).metadata["fixture_sha256"], baseline)
        seeded = self.view(seed=9)
        self.assertEqual(seeded.metadata["household_seed"], 9)
        self.assertNotEqual(seeded.metadata["fixture_sha256"], baseline)
        with self.assertRaisesRegex(ValueError, "seed must match"):
            Browser(Run.from_profile(self.source, 9), seed=1)

    def test_drawing_and_generator_source_changes_are_identified(self):
        """A source change matters even when its prepared numeric parameters stay the same."""
        baseline = self.view().metadata["fixture_sha256"]
        original = Path.read_bytes
        for suffix in (BOARD.name, "virtual_system.py", "fixture_inputs.py"):

            def changed(path, suffix=suffix):
                """Substitute changed evidence in memory, never edit reviewed sources."""
                return original(path) + (b" " if path.name == suffix else b"")

            with patch.object(Path, "read_bytes", changed):
                self.assertNotEqual(self.view().metadata["fixture_sha256"], baseline)

    def test_running_state_and_calendar_do_not_rewrite_starting_inputs(self):
        """Elapsed operation and later clock corrections retain the original recipe."""
        source = self.source._replace(settings=copy.deepcopy(self.source.settings))
        view = self.view(source)
        run = view.run
        before = copy.deepcopy(view.metadata)
        source.settings["gallons_per_person_day"] = 99
        self.assertEqual(run.source.settings["gallons_per_person_day"], 60)
        run.web = SimpleNamespace(view=view)
        run._report = lambda *_: None
        run.session.mode("heavy")
        run.advance(10)
        run.align(START + 86400, ZoneInfo("UTC"))
        exported = view.request("/api/history", None)[1]["metadata"]
        self.assertEqual(exported["generating_inputs"], before["generating_inputs"])
        self.assertEqual(exported["fixture_sha256"], before["fixture_sha256"])
        self.assertEqual(exported["current_zone"], "UTC")
        self.assertNotEqual(exported["current_origin"], exported["generating_inputs"]["origin"])
