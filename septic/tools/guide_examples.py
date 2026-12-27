"""Build guide replies through common monitor formatters and isolated command handlers."""

from functools import cache
import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


# Keep representative installed-system examples separate from presentation; render with production code.
def status_example_states():
    from core.sms_text import link_summary

    now = 1794600000

    def station(name):
        return {
            "system_name": name,
            "panel_profile": "lakeside" if name == "Lift Station" else "sand_filter",
            "quality": "good",
            "input_age_seconds": 0,
            "generated_at": now,
            "operational_monotonic": 1000,
            "monitor_active_seconds": 90 * 86400,
            "alarms": {},
            "pending_problems": [],
            "inputs": {
                "high_water": False,
                "s2_request": False,
                "lead_request": False,
                "s1_request": False,
                "control_power_ok": True,
                "auto_supply": True,
                "panel_alarm": False,
            },
            "pumps": {
                "pump1": {
                    "running": False,
                    "starts": 1200,
                    "observed_runtime_seconds": 324000,
                    "last_seen_running": now - 1080,
                },
                "pump2": {
                    "running": False,
                    "starts": 1198,
                    "observed_runtime_seconds": 323460,
                    "last_seen_running": now - 7200,
                },
            },
            "last_abnormal": {
                "name": "high_water",
                "detected_at": now - 10 * 86400,
                "cleared_at": now - 9 * 86400,
            },
        }

    normal = station("Lift Station")
    peer = station("Sand Filter")
    peer["generated_at"] = now - 120
    peer["pumps"]["pump1"]["last_seen_running"] = now - 1200
    peer["inputs"] = {
        "high_water": False,
        "lag_output": False,
        "lead_request": False,
        "stop_supply": False,
        "redundant_off_float": True,
        "control_power_ok": True,
        "auto_supply": True,
    }
    normal["station_link"] = {
        "enabled": True,
        "active": True,
        "name": "Sand Filter",
        "number": "+12065550102",
        "summary": link_summary("Sand Filter", "ok", "invalid msgs", 120, reply_received=True),
        "remote": {"status": peer, "received_mono": 880, "sysinfo": {"uptime": 90 * 86400}},
    }
    high = copy.deepcopy(normal)
    high["alarms"] = {"high_water": {}}
    high["inputs"].update(high_water=True, s2_request=True, lead_request=True)
    high["high_water_condition"] = {"active": True}
    high["last_abnormal"] = {"name": "high_water", "detected_at": now - 300, "cleared_at": None}
    high["pumps"]["pump1"]["running"] = True
    high["pump_modes"] = {"pump1": "auto", "pump2": "off"}
    after = copy.deepcopy(normal)
    after["last_abnormal"]["cleared_at"] = now - 600
    return normal, high, after


def sysinfo_example():
    """A fictional active installation, including distinct signal/diagnostic ages."""
    from core.sms_text import sysinfo_report
    from core.software_version import version_for

    normal, _, _ = status_example_states()
    normal["inputs"]["lead_request"] = True
    normal["pump_activity"] = {
        "rows": [[8, 2, 360000], [143, 5, 1020000], [1847, 23, 4320000]],
        "active": [False, False],
        "ages": [1080, 7 * 3600],
    }
    peer = normal["station_link"]["remote"]["status"]
    peer.update(panel_profile="sand_filter")
    peer["pumps"]["pump1"]["last_seen_running"] = peer["generated_at"] - 9 * 3600
    peer["pumps"]["pump2"]["last_seen_running"] = peer["generated_at"] - 4 * 3600
    peer["pump_activity"] = {
        "rows": [[5, 0, 0], [97, 0, 0], [1326, 0, 0]],
        "active": [False, False],
        "ages": [4 * 3600, None],
    }
    peer["inputs"].update(lead_request=True, stop_supply=True, s1_request=False, s2_request=False)
    for value in (normal, peer):
        value["counter_snapshot"] = {"totals_started_at": value["generated_at"] - 90 * 86400}
        value.pop("last_abnormal", None)

    def info(name, number):
        return {
            "name": name,
            "number": number,
            "uptime": 62 * 86400,
            "registered": True,
            "diagnostic_age": 12,
            "storage": 428 * 1024**2,
            "ram": 96 * 1024**2,
            "software_restarts": 1,
            "version": version_for("advantech"),
            "counts": {"sent": 842, "received": 719},
            "anomalies": {"invalid": {"count": 0}},
        }

    local = info("Lift Station", "+12065550101")
    remote = normal["station_link"]["remote"]
    remote["sysinfo"] = info("Sand Filter", "+12065550102")
    peer_text = sysinfo_report(peer, remote["sysinfo"], {}, local_only=True)
    return sysinfo_report(normal, local, normal["station_link"], peer_report=peer_text)


@cache
def sms_examples():
    """Exercise private monitor state without sending texts or reading installation data."""
    from core.administration import Control
    from core.configuration import load
    from core.monitoring_engine import Engine
    from core.sms_text import (
        alarm_message,
        pump_update,
        pump_release,
        partner_outage_message,
        partner_restored_message,
        reboot_confirmation,
        REBOOT_ACK,
    )
    from core.sms_text import SHARED_SYSTEM_HEADING, homeowner_message, sms_text
    from core.sms_receive import prepare as prepare_incoming_sms

    from core.sms_text import send_failure_notice
    from core.sms_text import status_report, RECOVERED, HIGH_FELL, link_summary

    state = {"quality": "good", "input_age_seconds": 0, "alarms": {}, "generated_at": 1794600000}
    summer = {
        "high_water_condition": {"observed_seconds": 1320, "start_observed": True},
        "pumps": {
            "pump2": {
                "running": True,
                "current_observed_run_seconds": 2100,
                "run_start_observed": True,
            }
        },
    }
    normal, high, after = status_example_states()
    peer = normal["station_link"]["remote"]["status"]
    standalone = copy.deepcopy(normal)
    standalone.pop("station_link")
    lag_first = copy.deepcopy(normal)
    lag_first["alarms"] = {"lag_float": {}}
    lag_first["inputs"].update(s2_request=True, lead_request=True, s1_request=True)
    for pump in lag_first["pumps"].values():
        pump["running"] = True
    lag_check = copy.deepcopy(lag_first)
    lag_check["alarms"] = {"lag_check": {}}
    lag_check["pump_modes"] = {"pump1": "auto", "pump2": "off"}
    lag_check["pumps"]["pump2"]["running"] = False
    maintenance = copy.deepcopy(normal)
    maintenance["station_link"]["remote"]["status"]["alarms"] = {"maintenance_pump1": {}}
    partial = copy.deepcopy(normal)
    partial["operational_monotonic"] += 3600
    partial["station_link"].update(
        failed=False,
        last_verified_at=partial["generated_at"] - 3600,
        summary=link_summary("Sand Filter", "ok", "", 3600),
    )
    cached = partial["station_link"]["remote"]
    cached["received_mono"] = partial["operational_monotonic"] - 3600
    cached["status"]["generated_at"] = partial["generated_at"] - 3600
    cached["status"]["input_age_seconds"] = 0
    for pump in cached["status"]["pumps"].values():
        pump["last_seen_running"] = cached["status"]["generated_at"] - 1200
    from core.sms_text import REQUEST_PROGRESS, PING_PROGRESS

    replies = {
        "REQUEST PROGRESS": REQUEST_PROGRESS,
        "PING PROGRESS": PING_PROGRESS,
        "STATUS DETAILS NORMAL": sysinfo_example(),
        "SEND FAILURE": send_failure_notice(),
        "PARTNER LOST": partner_outage_message("Lift Station", "Sand Filter", "+12065550101"),
        "PARTNER RESTORED": partner_restored_message("Lift Station"),
        "REBOOT REQUEST": reboot_confirmation("418573"),
        "REBOOT ACK": REBOOT_ACK,
        "LEVEL NORMAL": RECOVERED,
        "HIGH WATER": alarm_message("high_water", "raise"),
        "EXTRA PUMPING": alarm_message("lag_float", "raise"),
        "CHECK HIGHER WATER": alarm_message("lag_check", "raise"),
        "HIGH WATER LOWER": HIGH_FELL,
        "LAG CLEARED": homeowner_message(
            {
                **normal,
                "alarms": {"high_water": {}},
                "high_water_condition": {"active": False, "relief": True},
            }
        ),
        "HIGH WATER RECOVERING": alarm_message(
            "high_water",
            "reminder",
            state={
                **standalone,
                "alarms": {"high_water": {}},
                "pending_problems": ["checking"],
                "high_water_condition": {"active": False, "relief": True},
            },
        ),
        "STATUS NORMAL": status_report(normal),
        "STATUS STANDALONE": status_report(standalone),
        "STATUS PARTIAL": status_report(partial, refreshed=(True, False)),
        "STATUS LAG FIRST": status_report(lag_first),
        "STATUS LAG CHECK": status_report(lag_check),
        "WEEKLY PUMP CHECK": status_report(maintenance, weekly=True),
        "WEEKLY NORMAL": status_report(normal, weekly=True),
        "STATUS HIGH": status_report(high),
        "STATUS AFTER": status_report(after),
        "HIGH WATER ENDED": alarm_message("high_water", "clear", state=summer),
        "SUPPLY WARNING": alarm_message("automatic_supply_failure", "raise", state=summer),
        "SUPPLY CLEAR": alarm_message("automatic_supply_failure", "clear", state=normal),
        "SUPPLY STILL": alarm_message(
            "automatic_supply_failure",
            "clear",
            state={**state, "alarms": {"redundant_off_low_level": {}}},
        ),
        "PUMP MAINTENANCE": alarm_message("maintenance_pump1", "raise", state=normal),
        "PUMP MAINTENANCE LAKESIDE": alarm_message("maintenance_pump1", "raise", state=standalone),
        "PUMP MAINTENANCE CLEAR": alarm_message("maintenance_pump1", "clear", state=normal),
        "PANEL SIGNAL CONFLICT": alarm_message("float_sequence", "raise"),
        "PANEL SIGNAL AGREEMENT": alarm_message("float_sequence", "clear"),
        "INPUTS UNAVAILABLE": alarm_message("input_communication_failure", "raise"),
        "SAND WARNING": alarm_message(
            "control_power_failure",
            "raise",
            state={**peer, "inputs": {"control_power_ok": False, "auto_supply": False}},
        ),
        "SAND CLEAR": alarm_message("control_power_failure", "clear", state=peer),
        "LOW WATER": alarm_message("redundant_off_low_level", "raise"),
        "PANEL WARNING": alarm_message("panel_alarm", "raise"),
        "PUMP UPDATE": pump_update(3),
        "ONE PUMP RECOVERY": pump_release("resume2", False),
    }
    from core.sms_text import warning_context

    warning_examples = {
        "HIGH WATER": "high_water",
        "EXTRA PUMPING": "lag_float",
        "CHECK HIGHER WATER": "lag_check",
        "LONG RUN": "pump2_long_run",
        "PUMP MAINTENANCE": "maintenance_pump1",
        "PUMP MAINTENANCE LAKESIDE": "maintenance_pump1",
        "LOW WATER": "redundant_off_low_level",
        "PANEL WARNING": "panel_alarm",
        "DOSE MISSING": "pump_response_mismatch",
        "INPUTS UNAVAILABLE": "input_communication_failure",
        "PANEL SIGNAL CONFLICT": "float_sequence",
        "SAND WARNING": "control_power_failure",
        "SUPPLY WARNING": "automatic_supply_failure",
        "SUSTAINED LAG": "pumping_recovery",
    }
    for key, name in warning_examples.items():
        context = copy.deepcopy(peer if key == "DOSE MISSING" else normal)
        context["alarms"] = {name: {"since": context["generated_at"], "notified": True}}
        if key in ("LONG RUN", "DOSE MISSING", "SUSTAINED LAG"):
            context["inputs"].update(lead_request=True, s1_request=True)
            if key == "DOSE MISSING":
                context["inputs"]["stop_supply"] = True
            if key == "LONG RUN":
                context["pumps"].update(summer["pumps"])
            replies[key] = alarm_message(name, "raise", state=context)
        replies[key] = warning_context(replies[key], context, [name], "raise")
    with TemporaryDirectory(prefix="guide-examples-") as temp:
        folder = Path(temp)
        c = load(Path(__file__).resolve().parents[1] / "targets/simulator/config.json")
        c.update(
            system_name="Lift Station",
            site_name="Sun Chelan Shores",
            volatile_directory=str(folder / "ram"),
            subscriptions_file=str(folder / "phones"),
            counter_snapshot_directory=str(folder / "meters"),
            recipients=[],
            station_role="standalone",
            partner={"number": ""},
        )
        path = folder / "config.json"
        c["panel"]["pump_modes"] = {"pump1": "auto", "pump2": "auto"}
        path.write_text(json.dumps(c))
        engine = Engine(c)
        engine.control = Control(engine, path)
        member = "+12065550101"
        admin = "+12065550102"

        # Match the native six-word uppercase hook using the existing simulator boundary.
        def receive(number, text):
            return engine.receive_sms(number, prepare_incoming_sms(text, c)["message"])

        replies["SUBSCRIBE"] = receive(member, "SUBSCRIBE Morgan").strip()
        replies["HELP SUBSCRIBER"] = receive(member, "HELP").strip()
        replies["UPDATES ON"] = receive(member, "UPDATES ON").strip()
        receive(admin, "SUBSCRIBE Casey")
        engine.subscriptions.set_administrator(admin, True)
        receive(admin, "UPDATES OFF")
        replies["LIST"] = receive(member, "LIST").strip()
        receive(admin, "UPDATES ON")
        with patch("core.subscriptions.secrets.token_hex", return_value="418572"):
            replies["ADMIN GRANT"] = receive(admin, "ADMIN GRANT Morgan").strip()
        replies["ADMIN CONFIRMED"] = receive(admin, "ADMIN CONFIRM 418572").strip()
        replies["HELP ADMINISTRATOR"] = receive(admin, "HELP").strip()
        receive(admin, "PUMP 1 OFF")
        replies["PUMP OFF"] = engine.outbox[-1]["message"]
        receive(admin, "PUMP 1 AUTO")
        replies["PUMP AUTO"] = engine.outbox[-1]["message"]
        for failed, key in [(True, "PING FAILURE"), (False, "PING RECOVERY")]:
            engine.station_link.name = "Sand Filter"
            engine.station_link.finish_ping(
                {"key": "guide", "requester": None, "total": 1, "done": 0 if failed else 1},
                failed=failed,
            )
            replies[key] = engine.station_link.last_ping_result
        engine.communication_tests.start(member, requester=admin)
        replies["TEXT REQUEST"] = engine.communication_tests.tests[-1]["_record"]["message"]
        # Substitute only the transport boundary: a successful modem submission, not handset receipt.
        while engine.messages.send_one(lambda *_: "TEST_ONLY", engine.lock):
            pass
        engine.communication_tests.poll()
        replies["TEXT WAIT"] = engine.communication_tests.tests[-1]["detail"]
        replies["TEXT ACK"] = engine.communication_tests.reply(member)
        replies["TEXT COMPLETE"] = engine.communication_tests.tests[-1]["detail"]
        replies["PLUMBER SCHEDULE"] = receive(admin, "PLUMBER Nov 3").strip()
        replies["PLUMBER QUERY"] = receive(member, "PLUMBER").strip()
        replies["PLUMBER CANCEL"] = receive(admin, "PLUMBER CANCEL").strip()
        replies["UNSUBSCRIBE"] = receive(member, "UNSUBSCRIBE").strip()
        receive(member, "SUBSCRIBE Morgan")
        with patch("core.subscriptions.secrets.token_hex", return_value="418573"):
            replies["REMOVE REQUEST"] = receive(admin, "REMOVE Morgan").strip()
        replies["REMOVE CONFIRMED"] = receive(admin, "ADMIN CONFIRM 418573").strip()
    sand_filter = {
        "PARTNER LOST",
        "PARTNER RESTORED",
        "REBOOT REQUEST",
        "REBOOT ACK",
        "PUMP MAINTENANCE",
        "PUMP MAINTENANCE CLEAR",
        "SAND WARNING",
        "SAND CLEAR",
        "LOW WATER",
        "DOSE MISSING",
    }
    return {
        name: sms_text(
            reply,
            {
                "site_name": "Sun Chelan Shores",
                "system_name": "Sand Filter" if name in sand_filter else "Lift Station",
            },
            heading="Weekly Update"
            if name.startswith("WEEKLY ")
            else "Septic Monitor"
            if name.startswith("HELP ") or name == "LIST"
            else SHARED_SYSTEM_HEADING
            if (name.startswith("STATUS ") and name != "STATUS STANDALONE")
            else None,
        )
        for name, reply in replies.items()
    }
