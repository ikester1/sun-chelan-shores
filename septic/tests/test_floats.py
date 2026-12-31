"""FLOATS reports only readable signals and does not invent transition times."""

from core.configuration import load as load_template
import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from core.monitoring_engine import Engine
from core.sms_text import float_lines
from core.sms_text import local_status_message as status_message
from core.panel_logic import PanelObserver
from tests.observations import sample

CONFIG = load_template("targets/simulator/config.json")
CONFIG.update(
    station_role="standalone",
    partner={"number": ""},
    simulator_partner_port=None,
    simulator_peer_number="",
)


class FloatsTests(unittest.TestCase):
    # Run setUp.
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir="/dev/shm")
        self.addCleanup(self.temp.cleanup)
        self.c = copy.deepcopy(CONFIG)
        self.c["volatile_directory"] = self.temp.name
        self.c["counter_snapshot_directory"] = self.temp.name + "/counter-snapshots"
        self.c.pop("subscriptions_file", None)

    # Check observed change age and startup minimum.
    def test_observed_change_age_and_startup_minimum(self):
        with (
            patch("core.monitoring_engine.time.monotonic") as mono,
            patch("core.monitoring_engine.time.time") as wall,
        ):
            mono.return_value = 0
            wall.return_value = 1000
            engine = Engine(self.c)
            for t in range(69):
                mono.return_value = t
                wall.return_value = 1000 + t
                engine.step(sample(lead_request=t >= 5, s1_request=t >= 5), now=1000 + t, mono=t)
            detail = engine.request_sysinfo()
        text = (Path(self.temp.name) / "status.txt").read_text()
        self.assertIn("Pumping cycle: ACTIVE for 1 min", detail)
        self.assertNotIn("Pumping cycle:", text)
        self.assertNotIn("Stop:", text)
        self.assertNotIn("Redundant", text)
        self.assertLessEqual(
            (Path(self.temp.name) / "status.txt").stat().st_size, self.c["status_max_bytes"]
        )

    # Check missing data is unknown and gap does not preserve exact age.
    def test_missing_data_is_unknown_and_gap_does_not_preserve_exact_age(self):
        engine = Engine(self.c)
        engine.step(sample())
        engine.step(sample())
        engine.step({"ok": False})
        text = status_message(engine.snapshot())
        self.assertEqual(text.count(": UNKNOWN"), 7)
        self.assertFalse(engine.float_history)
        engine.step(sample(lead_request=True, s1_request=True))
        engine.step(sample(lead_request=True, s1_request=True))
        self.assertFalse(engine.float_history["lead_request"]["change_observed"])

    # Check six required inputs accept absent redundant off.
    def test_six_required_inputs_accept_absent_redundant_off(self):
        engine = Engine(self.c)
        record = sample()
        self.assertNotIn("redundant_off_float", record["inputs"])
        engine.step(record)
        engine.step(record)
        self.assertEqual(engine.s["quality"], "good")
        self.assertNotIn("redundant_off_low_level", engine.s["alarms"])
        self.assertEqual(engine.s["panel"]["timer_phase_source"], "measured")

    # Check unreadable safety interlock cannot prove failed start.
    def test_unreadable_safety_interlock_cannot_prove_failed_start(self):
        observer = PanelObserver(self.c["panel"])
        x = sample(lead_request=True, s1_request=True)["inputs"]
        x["auto_supply"] = False
        self.assertEqual(observer.observe(x, 0)["expected_running_counts"], [0])
        x["auto_supply"] = True
        self.assertEqual(observer.observe(x, 1)["expected_running_counts"], [1])

    # Check unknown age omits duration and long age uses compact units.
    def test_unknown_age_omits_duration_and_long_age_uses_compact_units(self):
        s = {"quality": "good", "inputs": sample()["inputs"]}
        self.assertNotIn(" for ", "\n".join(float_lines(s)))
        s["float_states"] = {
            "lead_request": {"value": False, "age_seconds": 7200, "change_observed": True}
        }
        self.assertIn("Pumping cycle: IDLE for 2 hours", "\n".join(float_lines(s)))


if __name__ == "__main__":
    unittest.main()
