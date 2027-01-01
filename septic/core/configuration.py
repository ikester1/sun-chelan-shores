"""Load shared defaults and validate editable installation settings."""

import copy
from contextlib import contextmanager, nullcontext
from functools import wraps
import threading
import json
from pathlib import Path

_transactions = threading.local()


@contextmanager
def transaction(path, *, blocking=True):
    """Serialize a complete installation update across threads and processes."""
    from core.storage import lock_file

    path = Path(path).resolve()
    held = getattr(_transactions, "held", set())
    if path in held:
        yield
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with lock_file(str(path) + ".transaction.lock", blocking=blocking):
        _transactions.held = held | {path}
        try:
            yield
        finally:
            _transactions.held = held


def serialized(function):
    """Coordinate compound operations, including nested reads and writes."""

    @wraps(function)
    def call(path, *args, **kwargs):
        with transaction(path):
            return function(path, *args, **kwargs)

    return call


# Merge target settings into common defaults without sharing mutable dictionaries.
def merge(base, update):
    result = copy.deepcopy(base)
    for key, value in update.items():
        result[key] = (
            merge(result[key], value)
            if isinstance(value, dict) and isinstance(result.get(key), dict)
            else copy.deepcopy(value)
        )
    return result


# Monitor advisory thresholds are independent of physical controller timing.
LONG_RUN_DEFAULTS = {"lakeside": 3600, "sand_filter": 660}
MAX_SMS_TIMEOUT_SECONDS = 90


# Keep one native submission within the sender's real-time watchdog budget.
def sms_timeout_seconds(config):
    value = config.get("sms_timeout_seconds", MAX_SMS_TIMEOUT_SECONDS)
    if type(value) not in (int, float) or not 0 < value <= MAX_SMS_TIMEOUT_SECONDS:
        raise ValueError(
            f"sms_timeout_seconds must be positive and at most {MAX_SMS_TIMEOUT_SECONDS} seconds"
        )
    return value


def profile_defaults(profile):
    from core.controller_timing import PANEL_TIMING

    profile = "sand_filter" if profile == "sand_filter" else "lakeside"
    return {"panel": PANEL_TIMING[profile], "long_run_seconds": LONG_RUN_DEFAULTS[profile]}


# Materialize release-owned acquisition parameters, with only simulator source paths local.
def release_reader(config):
    from core.setup_status import input_channels

    mapping = {key: {"offset": offset} for key, _, offset in input_channels(config)}
    from core.target_selection import bindings_for

    return bindings_for(config).release_reader(config, mapping)


# Installation data never selects another target or a peer's storage paths.
BINDINGS = (
    "target",
    "volatile_directory",
    "subscriptions_file",
    "counter_snapshot_directory",
    "local_wifi_enabled",
    "reader",
    "reader_command",
    "web",
    "simulator_partner_port",
    "simulator_peer_number",
    "simulator_peer_name",
    "simulator_preferences_file",
    "simulator_setup_required",
)
STATION_NAMES = {"lakeside": "Lift Station", "sand_filter": "Sand Filter"}


# Normalize legacy display labels without changing assignment, numbers or panel selection.
def station_names(config):
    role = config.get("station_role")
    if role in STATION_NAMES:
        config["system_name"] = STATION_NAMES[role]
        if isinstance(config.get("partner"), dict) and config["partner"]:
            other = "sand_filter" if role == "lakeside" else "lakeside"
            config["partner"]["name"] = STATION_NAMES[other]
    return config


IDENTITY_FIELDS = (
    "station_role",
    "system_name",
    "site_name",
    "station_number",
    "commissioning_enabled",
)
THRESHOLDS = (
    "long_run_seconds",
    "lag_window_seconds",
    "lag_start_limit",
    "lag_notify_after_seconds",
    "pumping_watch",
    "reminders",
)


# Return the identity a peer may mirror; no serial settings, thresholds, credentials or subscriber data.
def identity(config):
    return {
        key: config.get(key, False if key == "commissioning_enabled" else "")
        for key in IDENTITY_FIELDS
    }


# Bind peer recovery to the most recent locally recorded identity without storing another full copy.
def identity_revision(value):
    import hashlib

    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()[:16]


# Each installation has a small separately checked bootstrap record for local bindings and prior handover.
def anchor_path(path):
    return Path(str(path) + ".anchor")


def anchor(config):
    raw = json.loads(installation_json(config))
    binding = {key: raw[key] for key in BINDINGS if key in raw}
    return {
        "binding": binding,
        "role": config.get("station_role", "standalone"),
        "own": config.get("station_number", ""),
        "commissioned": config.get("commissioning_enabled") is True,
        "identity_revision": (
            config.get("recovery_identity_revision")
            or config.get("_identity_revision")
            or identity_revision(identity(config))
        )
        if "identity" in config.get("recovery_flags", [])
        else identity_revision(identity(config)),
    }


# An anchor only establishes routing and local deployment evidence, never guessed identity.
def validate_anchor(value):
    import re
    from core.subscriptions import phone_number

    if (
        set(value) != {"binding", "role", "own", "commissioned", "identity_revision"}
        or value["role"] not in ("standalone", "lakeside", "sand_filter")
        or type(value["commissioned"]) is not bool
    ):
        raise ValueError("Invalid installation recovery anchor")
    if value["own"]:
        phone_number(value["own"])
    if not isinstance(value["identity_revision"], str) or not re.fullmatch(
        "[0-9a-f]{16}", value["identity_revision"]
    ):
        raise ValueError("Invalid identity fingerprint")
    validate_binding(value["binding"])


# A missing or corrupt path must never silently select someone else's subscriber or counter directory.
def validate_binding(value):
    if not isinstance(value, dict) or value.get("target") not in ("advantech", "simulator"):
        raise ValueError("Missing installation target")
    for field in ("volatile_directory", "subscriptions_file", "counter_snapshot_directory"):
        if not isinstance(value.get(field), str) or not value[field] or "\x00" in value[field]:
            raise ValueError("Invalid local installation binding")
    if value["target"] == "simulator" and (
        not isinstance(value.get("reader"), dict)
        or not value["reader"].get("input_file")
        or not isinstance(value.get("web"), dict)
    ):
        raise ValueError("Missing simulator host binding")


# Materialize a valid local record; fixed defaults remain release owned.
def materialize(overrides):
    defaults = json.loads(Path(__file__).with_name("defaults.json").read_text())
    profile = overrides.get("panel_profile", "lakeside")
    config = merge(merge(defaults, profile_defaults(profile)), overrides)
    # Older installations stored a timer for a check now qualified by observations.
    config["panel"].pop("float_sequence_grace_seconds", None)
    old = config.get("reader", {})
    reader = release_reader(config)
    from core.target_selection import bindings_for

    bindings_for(config).materialize_release(config, overrides, old, reader)
    config["reader"] = reader
    for key in (
        "selector",
        "hardware_checks",
        "input_verification",
        "saved_role_archive",
        "role_counter_base",
        "backup_data_base",
        "backup_recovery",
    ):
        config.pop(key, None)
    upgrade_local_wifi(config)
    return config


# Reject unusable complete records before selecting a recovery source.
def validate_record(raw):
    validate_binding(raw)
    if raw.get("station_role", "standalone") not in (
        "standalone",
        "lakeside",
        "sand_filter",
    ) or raw.get("panel_profile", "lakeside") not in ("lakeside", "sand_filter"):
        raise ValueError("Invalid station role")
    if "setup_pending" in raw and type(raw["setup_pending"]) is not bool:
        raise ValueError("Invalid setup state")
    if "commissioning_enabled" in raw and type(raw["commissioning_enabled"]) is not bool:
        raise ValueError("Invalid commissioning state")
    for key in ("panel", "partner", "hardware_checks", "input_verification", "reader"):
        if key in raw and not isinstance(raw[key], dict):
            raise ValueError("Invalid " + key)
    config = materialize(raw)
    # A missing or invalid threshold does not discard an otherwise valid installation.
    restore_thresholds(config)
    validate(config)


# Replace bad advisory settings individually from the release, without changing identity or observations.
def restore_thresholds(config):
    defaults = merge(
        json.loads(Path(__file__).with_name("defaults.json").read_text()),
        profile_defaults(config.get("panel_profile")),
    )
    # Older releases accepted malformed submission timeouts. Preserve the rest of the installation.
    try:
        sms_timeout_seconds(config)
    except ValueError:
        config["sms_timeout_seconds"] = MAX_SMS_TIMEOUT_SECONDS
    for key in THRESHOLDS[:4]:
        value = config.get(key)
        if (
            type(value) not in (int, float)
            or not 0 < value <= 31536000
            or (key == "lag_start_limit" and (type(value) is not int or value > 1000))
        ):
            config[key] = defaults[key]
    watch = config.get("pumping_watch")
    if not isinstance(watch, dict):
        config["pumping_watch"] = copy.deepcopy(defaults["pumping_watch"])
    else:
        for key, value in defaults["pumping_watch"].items():
            actual = watch.get(key)
            if (
                type(actual) is not bool
                if key == "enabled"
                else type(actual) not in (int, float)
                or not 0 < actual <= 31536000
                or (key == "same_pump_starts" and type(actual) is not int)
            ):
                watch[key] = value
    reminders = config.get("reminders")
    if not isinstance(reminders, dict) or any(
        not isinstance(reminders.get(key), list)
        or not reminders[key]
        or any(type(t) not in (int, float) or not 0 < t <= 31536000 for t in reminders[key])
        for key in ("critical_intervals_seconds", "warning_intervals_seconds")
    ):
        config["reminders"] = copy.deepcopy(defaults["reminders"])
    elif not isinstance(reminders.get("critical_alarms"), list) or any(
        not isinstance(name, str) for name in reminders["critical_alarms"]
    ):
        reminders["critical_alarms"] = copy.deepcopy(defaults["reminders"]["critical_alarms"])


# Fall back to release-owned native locations, or an isolated local recovery directory for unknown host bindings.
def fallback_binding(path):
    from core.target_selection import bindings_for_path

    return bindings_for_path(Path(path).resolve()).fallback_binding(Path(path).resolve(), BINDINGS)


# Keep release templates read-only; installed/private configurations get mirrored records.
def release_template(path):
    root = Path(__file__).resolve().parents[1] / "targets"
    return Path(path).resolve() in (
        root / "advantech/config.json",
        root / "simulator/config.json",
        root / "simulator/mountainside-config.json",
    )


# Select the newest valid configuration; when both fail, keep local monitoring only with proven role and handover.
def load(path, fallback=None, repair=True, *, blocking=True):
    with (
        nullcontext()
        if release_template(path) or not Path(path).parent.exists()
        else transaction(path, blocking=blocking)
    ):
        return station_names(_load(path, fallback, repair))


# Commands never queue behind settings writers. Only the supervisor and monitor repair
# records on startup. Their full configurations must agree with the fixed command route.
def service_config(path, operation):
    from core.target_selection import bindings_for_path, bindings_for

    path = Path(path).resolve()
    release = bindings_for_path(path)
    fixed = release.installed_runtime() if release.recognizes_path(path) else None
    if operation in ("sms-hook", "stop", "status", "uninstall"):
        if fixed:
            return fixed
        # Custom paths have no trusted defaults. Atomic copies may straddle a settings
        # commit, but both must identify the same installation before we can route.
        from core.durable_records import candidates

        copies = candidates(path, validate_record, legacy=True)
        if len({(raw["target"], raw["volatile_directory"]) for _, raw, _ in copies}) != 1:
            raise ValueError("Conflicting monitor runtime bindings")
        config = max(copies, key=lambda row: row[0])[1]
    else:
        startup = operation in ("supervise", "monitor")
        config = load(path, repair=startup, blocking=startup)
    if fixed:
        if any(config.get(key, value) != value for key, value in fixed.items()):
            raise ValueError("Configuration conflicts with the installed monitor runtime")
    else:
        release = bindings_for(config)
        if release.recognizes_path(release.default_config_path()):
            reserved = release.installed_runtime()["volatile_directory"]
            if Path(config["volatile_directory"]).resolve() == Path(reserved).resolve():
                raise ValueError("Custom configuration cannot use the installed monitor runtime")
    return config


# Read both records from one coordinated generation.
def _load(path, fallback=None, repair=True):
    from core.durable_records import read_pair, ERRORS

    try:
        # Legacy templates/fixtures have no integrity marker yet. Runtime writes use checksummed pairs.
        _, raw = read_pair(
            path, validate_record, legacy=True, repair=repair and not release_template(path)
        )
        config = materialize(raw)
        restore_thresholds(config)
        # An interrupted disable or incomplete new handover never revives an older active configuration.
        try:
            _, proof = read_pair(
                anchor_path(path), validate_anchor, repair=repair and not release_template(path)
            )
            if config.get("commissioning_enabled") and (
                not proof["commissioned"] or proof["role"] != config["station_role"]
            ):
                config["commissioning_enabled"] = False
                config["recovery_flags"] = sorted(
                    set(config.get("recovery_flags", [])) | {"commissioning"}
                )
        except ERRORS:
            pass
        return config
    except ERRORS:
        if fallback is not None:
            result = copy.deepcopy(fallback)
            result["_config_ram_repair"] = True
            return result
    try:
        _, saved = read_pair(anchor_path(path), validate_anchor, repair=repair)
    except ERRORS:
        saved = None
    binding = saved["binding"] if saved else fallback_binding(path)
    role = saved["role"] if saved else "standalone"
    context = None
    if not saved:
        from core.identity_recovery import read_context

        base = Path(binding["subscriptions_file"]).expanduser()
        record = read_context([Path(str(base) + f".monitor-key-{i}.json") for i in ("a", "b")])
        if record:
            context = record["context"]
            role = context["role"]
    known = role in ("lakeside", "sand_filter")
    config = materialize(
        {
            **binding,
            "station_role": role,
            "panel_profile": role if known else "lakeside",
            "system_name": STATION_NAMES.get(role, "Monitor identity unavailable"),
            "station_number": saved["own"] if saved else context["own"] if context else "",
            "site_name": "",
            "commissioning_enabled": bool(saved and saved["commissioned"] and known),
            "recipients": [],
            "panel": {"pump_modes": {"pump1": "unknown", "pump2": "unknown"}},
            "recovery_flags": ["identity", "pump_switches"]
            + ([] if saved and known else ["commissioning"]),
        }
    )
    if saved:
        config["_identity_revision"] = saved["identity_revision"]
        config["recovery_identity_revision"] = saved["identity_revision"]
    config["_configuration_lost"] = True
    return config


# Upgrade a valid runtime configuration once, without writing release source templates.
@serialized
def ensure_copies(path, config):
    from core.durable_records import decode, ERRORS, read_pair

    if (
        release_template(path)
        or config.get("_configuration_lost")
        or config.get("_config_ram_repair")
    ):
        return
    try:
        generation, _ = decode(path, legacy=True)
        read_pair(anchor_path(path), validate_anchor, repair=True)
        if generation:
            return
    except ERRORS:
        pass
    write(path, config)


# Write only installation settings; release data is materialized by load, not persisted.
def installation_json(config):
    saved = copy.deepcopy(config)
    reader = saved.pop("reader", {})
    if saved.get("target") == "simulator" and "input_file" in reader:
        saved["reader"] = {"input_file": reader["input_file"]}
    if saved.get("target") == "advantech":
        saved.pop("reader_command", None)
    for key in (
        "sms_command",
        "saved_role_archive",
        "role_counter_base",
        "backup_data_base",
        "backup_recovery",
        "_restart_required",
        "_identity_revision",
        "_configuration_lost",
        "_config_ram_repair",
    ):
        saved.pop(key, None)
    return json.dumps(saved, indent=2) + "\n"


# Save a complete configuration and the minimal bootstrap evidence. A disable is anchored before config commit.
@serialized
def write(path, config):
    from core.durable_records import write_pair

    sms_timeout_seconds(config)
    path = Path(path)
    raw = json.loads(installation_json(config))
    # A local role/commissioning change must never revive an earlier active assignment.
    record = anchor(config)
    if not record["commissioned"]:
        write_pair(anchor_path(path), record, validate_anchor, limit=8192)
    write_pair(path, raw, legacy=True)
    if record["commissioned"]:
        write_pair(anchor_path(path), record, validate_anchor, limit=8192)


# Clear only the repaired fields, keeping unknown pump-switch settings explicit until both are recorded.
def recovered_flags(config, changes):
    flags = set(config.get("recovery_flags", []))
    if (
        "identity" in flags
        and ("site_name" in changes or "system_name" in changes)
        and config.get("station_number")
    ):
        flags.discard("identity")
        config.pop("recovery_identity_revision", None)
        config.pop("_identity_revision", None)
    if "commissioning" in flags and changes.get("commissioning_enabled") is True:
        flags.discard("commissioning")
    if all(
        mode in ("auto", "off") for mode in config.get("panel", {}).get("pump_modes", {}).values()
    ):
        flags.discard("pump_switches")
    if flags:
        config["recovery_flags"] = sorted(flags)
    else:
        config.pop("recovery_flags", None)


# Choose a station only on an uninitialized monitor; retain device bindings.
@serialized
def configure_station(path, data):
    saved = load(path)
    if saved.get("station_role") != "standalone" or "commissioning" in saved.get(
        "recovery_flags", []
    ):
        raise ValueError(
            "The previous station assignment cannot be changed. Take the monitor out of service and reinitialize it first."
        )
    if (
        not isinstance(data, dict)
        or set(data) not in ({"role"}, {"role", "name"}, {"role", "station_number"})
        or data["role"] not in STATION_NAMES
    ):
        raise ValueError("Choose the connected station")
    if "station_number" in data:
        from core.subscriptions import phone_number

        number = phone_number(data["station_number"])
        if number == "TEST_RECIPIENT" or (
            saved.get("station_number") and number != phone_number(saved["station_number"])
        ):
            raise ValueError("Use this monitor’s own text number.")
        saved.update(station_number=number, setup_pending=True)
    role = data["role"]
    saved = merge(saved, profile_defaults(role))
    saved.update(
        station_role=role,
        panel_profile=role,
        system_name=STATION_NAMES[role],
        power_cycle_output_active=None,
        commissioning_enabled=False,
    )
    saved["reader"] = release_reader(saved)
    saved.pop("simulator_setup_required", None)
    recovered_flags(saved, {"system_name": saved["system_name"]})
    validate(saved)
    write(path, saved)
    return {"message": "Station saved. Continue with setup.", "restart_required": True}


# The visitor address is fixed by core.local_access; configuration only enables it.
def upgrade_local_wifi(config):
    if "local_wifi_address" not in config:
        return False
    from core.local_access import MONITOR_ADDRESS

    address = config.pop("local_wifi_address")
    if address and address != MONITOR_ADDRESS:
        raise ValueError(
            "local_wifi_address %s differs from the fixed sticker address %s; commission ETH0 as %s and set local_wifi_enabled instead"
            % (address, MONITOR_ADDRESS, MONITOR_ADDRESS)
        )
    config["local_wifi_enabled"] = bool(address)
    return True


# Reject names or timing values that cannot produce valid monitor messages/rules.
def validate(config):
    from core.subscriptions import phone_number

    sms_timeout_seconds(config)
    pulse = config.get("power_cycle_output_active")
    if pulse is not None and (type(pulse) is not int or pulse not in (0, 1)):
        raise ValueError("Power-cycle output polarity must be 0, 1 or unqualified (null)")
    if config.get("station_role", "standalone") not in ("standalone", "lakeside", "sand_filter"):
        raise ValueError("Choose a standalone, lift-station or sand-filter monitor role")
    if (
        config.get("target") == "advantech"
        and config.get("station_role") in ("lakeside", "sand_filter")
        and config.get("station_role") != config.get("panel_profile")
    ):
        raise ValueError("Station assignment and panel profile must match")
    if config.get("panel_profile", "lakeside") not in ("lakeside", "sand_filter"):
        raise ValueError("Choose a supported panel profile")
    partner = config.get("partner", {})
    if not isinstance(partner, dict):
        raise ValueError("Invalid partner settings")
    if partner.get("number"):
        number = phone_number(partner["number"])
        if number == "TEST_RECIPIENT" or config.get("station_role") == "standalone":
            raise ValueError("Partner needs a phone number and a paired monitor role")
        if config.get("station_number") and number == phone_number(config["station_number"]):
            raise ValueError("Partner must have a different phone number")
    for field in ("interval_seconds", "reply_seconds"):
        value = partner.get(field, 86400 if field == "interval_seconds" else 300)
        if type(value) not in (int, float) or not 30 <= value <= 604800:
            raise ValueError("Partner timing must be between 30 seconds and one week")
    if (
        not isinstance(partner.get("name", "Partner Monitor"), str)
        or not 1 <= len(partner.get("name", "Partner Monitor")) <= 60
        or any(ord(c) < 32 for c in partner.get("name", ""))
    ):
        raise ValueError("Partner name must be 1–60 printable characters")
    if config.get("station_number"):
        phone_number(config["station_number"])
    site = config.get("site_name", "")
    if not isinstance(site, str) or len(site) > 60 or any(ord(c) < 32 for c in site):
        raise ValueError("Site/HOA name must be at most 60 characters without line breaks")
    name = config.get("system_name", "Septic System Monitor")
    if (
        not isinstance(name, str)
        or not name.strip()
        or len(name) > 60
        or any(ord(c) < 32 for c in name)
    ):
        raise ValueError("System name must contain 1–60 characters without line breaks")
    try:
        name.encode("utf-8")
    except UnicodeError:
        raise ValueError("System name must contain valid Unicode text") from None
    for key in (
        "poll_seconds",
        "reader_timeout_seconds",
        "long_run_seconds",
        "lag_window_seconds",
        "lag_start_limit",
        "lag_notify_after_seconds",
    ):
        if type(config.get(key)) not in (int, float) or not 0 < config[key] <= 31536000:
            raise ValueError(key + " must be a positive number")
    if type(config["subscriber_limit"]) is not int or not 1 <= config["subscriber_limit"] <= 100:
        raise ValueError("subscriber_limit must be an integer from 1 to 100")
    if type(config["lag_start_limit"]) is not int or not 1 <= config["lag_start_limit"] <= 1000:
        raise ValueError("lag_start_limit must be an integer from 1 to 1000")
    retention = config.get("retention", {})
    for key, maximum in (("events", 10000), ("test_messages", 1000)):
        if type(retention.get(key)) is not int or not 1 <= retention[key] <= maximum:
            raise ValueError("Invalid RAM retention limit: " + key)
    if (
        type(config.get("status_max_bytes")) is not int
        or not 1024 <= config["status_max_bytes"] <= 16384
        or type(config.get("status_max_age_seconds")) not in (int, float)
        or not 0 < config["status_max_age_seconds"] <= 31536000
    ):
        raise ValueError("Invalid status limits")
    watch = config.get("pumping_watch", {})
    if not isinstance(watch, dict):
        raise ValueError("Invalid pumping watch settings")
    if type(watch.get("enabled", True)) is not bool:
        raise ValueError("Invalid pumping watch setting")
    for key in (
        "demand_seconds",
        "single_pump_lag_seconds",
        "same_pump_seconds",
        "same_pump_starts",
    ):
        value = watch.get(key, 1)
        if type(value) not in (int, float) or not 0 < value <= 31536000:
            raise ValueError("Invalid pumping watch limit")
    if "same_pump_starts" in watch and type(watch["same_pump_starts"]) is not int:
        raise ValueError("Pumping watch start limit must be an integer")
    panel = config["panel"]
    for key in (
        "timer_on_seconds",
        "timer_off_seconds",
        "response_grace_seconds",
    ):
        if type(panel.get(key)) not in (int, float) or not 0 < panel[key] <= 31536000:
            raise ValueError("panel." + key + " must be a positive number")
    if panel["timer_tolerance_seconds"] < 0 or any(
        panel["pump_modes"].get(p) not in ("auto", "hand", "off", "unknown")
        for p in ("pump1", "pump2")
    ):
        raise ValueError("Invalid panel tolerance or pump modes")
    for key in ("assume_control_power_ok", "assume_sand_filter_ok"):
        if type(panel[key]) is not bool:
            raise ValueError("panel." + key + " must be true or false")
    if type(config.get("local_wifi_enabled", False)) is not bool:
        raise ValueError("local_wifi_enabled must be true or false")
    from core.daily_status import DailyStatus

    DailyStatus(config.get("display_timezone", "America/Los_Angeles"))


# Expose only settings the authenticated administration page is allowed to edit.
def editable_settings(config):
    keys = (
        "station_role",
        "setup_pending",
        "panel_profile",
        "station_number",
        "partner",
        "target",
        "system_name",
        "site_name",
        "display_timezone",
        "long_run_seconds",
        "lag_notify_after_seconds",
        "lag_window_seconds",
        "lag_start_limit",
        "pumping_watch",
        "subscriber_limit",
        "panel",
        "reminders",
        "commissioning_enabled",
        "local_wifi_enabled",
        "sms_timeout_seconds",
        "power_cycle_output_active",
    )
    return {key: config[key] for key in keys if key in config}


# Save supported browser settings atomically and report whether a restart is needed.
@serialized
def save(path, current, changes, state_lock=None):
    allowed = {
        "station_number",
        "partner",
        "site_name",
        "display_timezone",
        "long_run_seconds",
        "lag_window_seconds",
        "lag_start_limit",
        "lag_notify_after_seconds",
        "pumping_watch",
        "subscriber_limit",
        "panel",
        "reminders",
        "sms_timeout_seconds",
        "power_cycle_output_active",
    }
    if current.get("target") == "advantech":
        allowed.add("local_wifi_enabled")
    if not isinstance(changes, dict) or not changes or set(changes) - allowed:
        raise ValueError("Unsupported settings; use the documented configuration fields")
    saved = load(path, fallback=current)
    if isinstance(changes.get("partner"), dict) and "name" in changes["partner"]:
        raise ValueError("The partner name follows its station role")
    candidate = station_names(merge(saved, changes))
    from core.subscriptions import phone_number

    if candidate.get("station_number"):
        candidate["station_number"] = phone_number(candidate["station_number"])
    if candidate.get("partner", {}).get("number"):
        candidate["partner"]["number"] = phone_number(candidate["partner"]["number"])
    validate(candidate)
    candidate["site_name"] = candidate.get("site_name", "").strip()
    candidate.pop("_restart_required", None)
    recovered_flags(candidate, changes)
    write(path, candidate)
    restart = any(
        key not in ("system_name", "site_name") and candidate.get(key) != current.get(key)
        for key in changes
    )
    with state_lock if state_lock is not None else nullcontext():
        current["_restart_required"] = current.get("_restart_required", False) or restart
        current["system_name"] = candidate["system_name"]
        current["site_name"] = candidate.get("site_name", "")
        if candidate.get("power_cycle_output_active") != current.get("power_cycle_output_active"):
            current["power_cycle_output_active"] = None
        current["recovery_flags"] = candidate.get("recovery_flags", [])
        current.pop("_configuration_lost", None)
    return {"saved": True, "restart_required": restart}
