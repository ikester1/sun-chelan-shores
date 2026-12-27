"""Simulator-only site settings, reproducible visits and hydraulic estimates."""

import copy
from datetime import datetime, timedelta
from functools import lru_cache
import json
import math
import os
from pathlib import Path
import random
from core.storage import replace_durable
from core.controller_timing import PANEL_TIMING, SAND_LAG_DELAY_SECONDS, SAND_LAG_SHOT_SECONDS
from targets.simulator.tank_reference import simulator_tank_settings

TANK_SETTINGS = simulator_tank_settings(Path(__file__).resolve().parents[2])

# Each field gives the group, label, default, minimum and maximum. Pipe dimensions use fractions.
FIELDS: dict[str, tuple[str, str, int | float, int | float, int | float]] = {
    "homes": ("Homes", "Homes built", 4, 1, 10),
    "family_people": ("Homes", "People per family", 4, 1, 20),
    "guest_probability": ("Homes", "Visits with a guest family (%)", 50, 0, 100),
    "gallons_per_person_day": ("Homes", "Wastewater per person (gal/day)", 60, 1, 200),
    "warm_weekday": ("Homes", "June–August weekday visits (%)", 50, 0, 100),
    "warm_weekend": ("Homes", "June–August weekend visits (%)", 85, 0, 100),
    "shoulder_weekday": ("Homes", "Spring/fall weekday visits (%)", 15, 0, 100),
    "shoulder_weekend": ("Homes", "Spring/fall weekend visits (%)", 50, 0, 100),
    "cold_weekday": ("Homes", "November–March weekday visits (%)", 5, 0, 100),
    "cold_weekend": ("Homes", "November–March weekend visits (%)", 15, 0, 100),
    "lake_on_seconds": (
        "Lift Station",
        "Dose Run (seconds)",
        PANEL_TIMING["lakeside"]["timer_on_seconds"],
        1,
        7200,
    ),
    "lake_off_seconds": (
        "Lift Station",
        "Dose Rest (seconds)",
        PANEL_TIMING["lakeside"]["timer_off_seconds"],
        1,
        86400,
    ),
    "sand_on_seconds": (
        "Sand Filter",
        "Dose Run (seconds)",
        PANEL_TIMING["sand_filter"]["timer_on_seconds"],
        1,
        7200,
    ),
    "sand_off_seconds": (
        "Sand Filter",
        "Dose Rest (seconds)",
        PANEL_TIMING["sand_filter"]["timer_off_seconds"],
        1,
        86400,
    ),
    "sand_lag_delay_seconds": (
        "Sand Filter",
        "Lag delay (seconds)",
        SAND_LAG_DELAY_SECONDS,
        1,
        7200,
    ),
    "sand_lag_shot_seconds": ("Sand Filter", "Lag Run (seconds)", SAND_LAG_SHOT_SECONDS, 1, 7200),
    "filter_delay_minutes": ("Sand Filter", "Drainage time: 90% (min)", 140, 1, 10080),
    "filter_transit_minutes": ("Sand Filter", "Flow delay (min)", 30, 0, 240),
    "filter_cell_capacity": ("Sand Filter", "Storage per cell (gal)", 560, 1, 10000),
    "lake_leak_position": ("Interconnect Pipe", "Pipe Leak Position (%)", 50, 0, 100),
    "lake_leak_inches_day": ("Interconnect Pipe", "Pipe Leak Rate (inches/day)", 120, 0, 1200),
}
for _prefix, _label in (("lake", "Lift Station"), ("sand", "Sand Filter")):
    for _key, _name, _default, _low, _high in (
        (
            "float_differential_inches",
            "Float on-to-off drawdown (inches, estimated)",
            TANK_SETTINGS[_prefix + "_float_differential_inches"],
            0.1,
            20,
        ),
        (
            "gallons_per_inch",
            "Gallons per inch of liquid depth",
            TANK_SETTINGS[_prefix + "_gallons_per_inch"],
            1,
            200,
        ),
        (
            "depth_inches",
            "Internal depth (inches, estimated)",
            TANK_SETTINGS[_prefix + "_depth_inches"],
            12,
            200,
        ),
        (
            "backup_inches",
            "Inlet/backup level (inches, estimated)",
            TANK_SETTINGS[_prefix + "_backup_inches"],
            10,
            200,
        ),
        (
            "ro_inches",
            "Redundant Off height (inches)",
            TANK_SETTINGS[_prefix + "_ro_inches"],
            1,
            190,
        ),
        ("stop_inches", "Stop height (inches)", TANK_SETTINGS[_prefix + "_stop_inches"], 2, 191),
        (
            "lead_inches",
            "Lead height (inches, estimated)",
            TANK_SETTINGS[_prefix + "_lead_inches"],
            3,
            192,
        ),
        ("lag_inches", "Lag height (inches)", TANK_SETTINGS[_prefix + "_lag_inches"], 4, 193),
        (
            "high_inches",
            "High Water height (inches, estimated)",
            TANK_SETTINGS[_prefix + "_high_inches"],
            5,
            194,
        ),
        (
            "pipe_id_inches",
            "Pipe inside diameter (inches)",
            3.068 if _prefix == "lake" else 2.067,
            0.25,
            12,
        ),
        ("pipe_feet", "Pipe length (feet)", 2600 if _prefix == "lake" else 200, 1, 20000),
        ("rise_feet", "Elevation rise (feet)", 294 if _prefix == "lake" else 44, 0, 1500),
        (
            "distribution_head_feet",
            "Distribution/valve head allowance (feet, estimated)",
            20,
            0,
            500,
        ),
    ):
        FIELDS[_prefix + "_" + _key] = (
            "Interconnect Pipe"
            if _prefix == "lake"
            and _key in ("pipe_id_inches", "pipe_feet", "rise_feet", "distribution_head_feet")
            else "Drainfield Pipe"
            if _prefix == "sand"
            and _key in ("pipe_id_inches", "pipe_feet", "rise_feet", "distribution_head_feet")
            else _label,
            _name,
            _default,
            _low,
            _high,
        )

# Orenco NTD-GOP-PMP-1 pp. 3–4, approximate (US gpm, feet TDH) points.
# PF3030 represents PF303012. PF2015 is a family proxy for installed PF20152.
CURVES = {
    "lake_curve": [
        [0, 522],
        [5, 520],
        [10, 500],
        [15, 473],
        [20, 425],
        [25, 347],
        [30, 271],
        [35, 198],
        [40, 70],
    ],
    "sand_curve": [[0, 338], [5, 322], [10, 310], [15, 283], [20, 231], [25, 162], [30, 94]],
}


# Locate durable simulator settings separately from installed monitor configuration.
def settings_path(config):
    return Path(
        os.environ.get(
            "SEPTIC_VIRTUAL_SYSTEM",
            str(
                Path(
                    config.get(
                        "subscriptions_file",
                        str(
                            Path(config.get("volatile_directory", "/tmp/septic-monitor-fixture"))
                            / "phones"
                        ),
                    )
                )
                .expanduser()
                .parent
                / "virtual-system.json"
            ),
        )
    )


# Return independent built-in values for one configurable physical site.
def defaults():
    return validate({**{key: field[2] for key, field in FIELDS.items()}, **CURVES})


# Reject invalid ordering and unusable curves before changing an active model.
def validate(settings):
    if not isinstance(settings, dict) or set(settings) != set(FIELDS) | set(CURVES):
        raise ValueError("Supply the supported virtual system settings")
    for key, (_, label, _, low, high) in FIELDS.items():
        value = settings[key]
        if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
            raise ValueError("%s must be between %s and %s" % (label, low, high))
    if any(settings[k] != int(settings[k]) for k in ("homes", "family_people")):
        raise ValueError("Homes and family size must be whole numbers")
    for prefix in ("lake", "sand"):
        heights = [
            settings[prefix + "_" + name + "_inches"]
            for name in ("ro", "stop", "lead", "lag", "high", "backup", "depth")
        ]
        drawdown = settings[prefix + "_float_differential_inches"]
        if drawdown >= heights[0] or any(b <= a for a, b in zip(heights, heights[1:])):
            raise ValueError(
                prefix
                + " float/backup/depth heights must increase, with float release levels above the floor"
            )
    for key in CURVES:
        points = settings[key]
        if not isinstance(points, list) or not 2 <= len(points) <= 20:
            raise ValueError("Pump curves need 2–20 flow/head points")
        if any(
            not isinstance(p, list)
            or len(p) != 2
            or any(
                type(v) not in (int, float) or not math.isfinite(v) or not 0 <= v <= 3000 for v in p
            )
            for p in points
        ):
            raise ValueError("Pump curve points must be nonnegative flow/head pairs")
        if points[0][0] != 0 or any(
            b[0] <= a[0] or b[1] >= a[1] for a, b in zip(points, points[1:])
        ):
            raise ValueError(
                "Pump curves must start at zero flow, with rising flow and falling head"
            )
    return copy.deepcopy(settings)


# Fingerprint replacements and external edits, including files whose mtime was preserved.
def _settings_signature(path):
    try:
        stat = path.stat()
        return stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns
    except FileNotFoundError:
        return None


# Retain a bounded, privately owned snapshot, including defaults for missing files.
@lru_cache(maxsize=8)
def _load(path, modified):
    if modified is None:
        return defaults()
    saved = json.loads(Path(path).read_text())
    saved.pop("float_differential_inches", None)  # Older files kept one setting for both stations.
    if "filter_transit_minutes" not in saved and "filter_delay_minutes" in saved:
        saved["filter_delay_minutes"] *= math.log(10)
    return validate({**defaults(), **saved, **TANK_SETTINGS})


# Borrow settings only for internal read-only physical/scheduler use; never mutate this result.
def _settings_snapshot(config):
    path = settings_path(config)
    return _load(str(path), _settings_signature(path))


# Public callers receive independent mutable copies, never the internal cached object.
def load_settings(config):
    return copy.deepcopy(_settings_snapshot(config))


# Save validated simulator configuration outside installation.
def save_settings(config, settings):
    settings = validate(settings)
    if any(settings[key] != value for key, value in TANK_SETTINGS.items()):
        raise ValueError("Tank and float values come from the shared tank reference")
    path = settings_path(config)
    path.parent.mkdir(parents=True, exist_ok=True)
    saved = {key: value for key, value in settings.items() if key not in TANK_SETTINGS}
    replace_durable(path, json.dumps(saved, indent=2) + "\n")
    _load.cache_clear()
    return settings


# Interpolate pump head without extrapolating beyond the supplied curve.
def pump_head(curve, flow):
    for a, b in zip(curve, curve[1:]):
        if flow <= b[0]:
            return a[1] + (b[1] - a[1]) * (flow - a[0]) / (b[0] - a[0])
    return curve[-1][1]


# Solve identical parallel pumps against a common Hazen–Williams line, C=150.
def flow_gpm(settings, prefix, pumps):
    if not pumps:
        return 0.0
    curve = settings[prefix + "_curve"]
    diameter = settings[prefix + "_pipe_id_inches"]
    # 4.52 produces psi; 2.31 converts that loss to feet of water.
    resistance = 4.52 * 2.31 * settings[prefix + "_pipe_feet"] / (150**1.85 * diameter**4.87)
    static = settings[prefix + "_rise_feet"] + settings[prefix + "_distribution_head_feet"]
    low, high = 0.0, curve[-1][0] * pumps
    if pump_head(curve, 0) <= static:
        return 0.0
    for _ in range(32):
        total = (low + high) / 2
        if pump_head(curve, total / pumps) > static + resistance * total**1.85:
            low = total
        else:
            high = total
    return (low + high) / 2


class Households:
    # Keep deterministic calendar visits and a bounded daily pulse cache.
    def __init__(self, settings, zone, seed):
        self.c = settings
        self.zone = zone
        self.seed = seed
        self.cache = {}
        self.overrides = {}
        self.last_occupied = None
        self.departures = {}

    # Choose coherent Monday–Thursday and Friday–Sunday stays, with guests per visit.
    def visits(self, day, home, season_choice="all"):
        monday = day - timedelta(days=day.weekday())
        friday = monday + timedelta(days=4)
        rng = random.Random(self.seed + monday.toordinal() * 1009 + home * 7919)
        season = (
            (
                "warm"
                if 6 <= friday.month <= 8
                else "cold"
                if friday.month in (11, 12, 1, 2, 3)
                else "shoulder"
            )
            if season_choice == "all"
            else season_choice
        )
        result = []
        for key, start, end in (("weekday", 0, 3), ("weekend", 4, 6)):
            if rng.random() * 100 < self.c[season + "_" + key]:
                guests = rng.random() * 100 < self.c["guest_probability"]
                a = (
                    datetime.combine(monday + timedelta(days=start), datetime.min.time(), self.zone)
                    .replace(hour=16)
                    .timestamp()
                )
                b = (
                    datetime.combine(monday + timedelta(days=end), datetime.min.time(), self.zone)
                    .replace(hour=18)
                    .timestamp()
                )
                result.append((a, b, int(self.c["family_people"]) * (2 if guests else 1)))
        return result

    # Count houses occupied now, separately from their individual water-use bursts.
    def occupied(self, wall, state):
        return len(self.occupied_ids(wall, state))

    # Return actual home identities for both inflow and the live occupancy drawing.
    def natural_ids(self, wall, state):
        if state["occupancy_mode"] == "inputs":
            return []
        if state["occupancy_mode"] == "fixed":
            return list(range(min(int(self.c["homes"]), int(state["occupied_homes"]))))
        day = datetime.fromtimestamp(wall, self.zone).date()
        return [
            i
            for i in range(int(self.c["homes"]))
            if any(a <= wall < b for a, b, _ in self.visits(day, i, state.get("season", "all")))
        ]

    # Toggle one home until its next natural arrival/departure, without changing mode.
    def toggle(self, home, wall, state):
        if type(home) is not int or not 0 <= home < int(self.c["homes"]):
            raise ValueError("Invalid home")
        natural = home in self.natural_ids(wall, state)
        current = home in self.occupied_ids(wall, state)
        self.overrides[home] = (not current, natural)
        self.cache.clear()

    # Merge temporary occupancy changes with the scheduled home identities.
    def occupied_ids(self, wall, state):
        result = set(self.natural_ids(wall, state))
        for home, (forced, prior) in list(self.overrides.items()):
            if (home in result) != prior:
                del self.overrides[home]
                self.cache.clear()
            elif forced:
                result.add(home)
            else:
                result.discard(home)
        return sorted(result)

    # Weight repeatable twenty-minute bursts toward mornings and evenings.
    def pulses(self, day, state):
        key = (
            day,
            state["occupancy_mode"],
            state["occupied_homes"],
            state.get("season", "all"),
            tuple(sorted(self.overrides.items())),
        )
        if key in self.cache:
            return self.cache[key]
        weights = [
            0.1,
            0.05,
            0.05,
            0.05,
            0.1,
            0.4,
            1.4,
            2.2,
            2,
            1.2,
            0.8,
            0.8,
            1,
            1,
            0.7,
            0.7,
            1,
            1.5,
            2,
            2,
            1.5,
            1,
            0.7,
            0.3,
        ]
        result = []
        for home in range(int(self.c["homes"])):
            rng = random.Random(self.seed + day.toordinal() * 101 + home * 997)
            if home in self.overrides or state["occupancy_mode"] == "fixed":
                if not (
                    self.overrides[home][0]
                    if home in self.overrides
                    else home < state["occupied_homes"]
                ):
                    continue
                guest = (
                    random.Random(
                        self.seed + (day.toordinal() - day.weekday()) * 1009 + home * 7919
                    ).random()
                    * 100
                    < self.c["guest_probability"]
                )
                visits = [
                    (
                        -float("inf"),
                        float("inf"),
                        int(self.c["family_people"]) * (2 if guest else 1),
                    )
                ]
            else:
                visits = self.visits(day, home, state.get("season", "all"))
            variation = rng.uniform(0.85, 1.15)
            for hour, weight in enumerate(weights):
                begin = (
                    datetime.combine(day, datetime.min.time(), self.zone)
                    .replace(hour=hour)
                    .timestamp()
                    + rng.randint(0, 39) * 60
                )
                finish = begin + 1200
                for a, b, people in visits:
                    left, right = max(a, begin), min(b, finish)
                    if right > left:
                        gallons = (
                            people
                            * self.c["gallons_per_person_day"]
                            * variation
                            * weight
                            / sum(weights)
                        )
                        result.append((left, right, gallons / 1200))
        result.sort()
        self.cache[key] = result
        if len(self.cache) > 4:
            self.cache.pop(next(iter(self.cache)))
        return result

    # Return current inflow and the next pulse boundary or local midnight.
    def rate(self, wall, state):
        if state.get("_suppress_inflow") or state.get("inflow_paused"):
            self.last_occupied = None
            return 0.0, wall + 3600
        occupied = set(self.occupied_ids(wall, state))
        if self.last_occupied is not None:
            for home in self.last_occupied - occupied:
                self.departures[home] = wall + 7200
        self.last_occupied = occupied
        self.departures = {
            home: end
            for home, end in self.departures.items()
            if end > wall and home not in occupied and home < int(self.c["homes"])
        }
        day = datetime.fromtimestamp(wall, self.zone).date()
        deadline = datetime.combine(
            day + timedelta(days=1), datetime.min.time(), self.zone
        ).timestamp()
        rate = 0.0
        if state["occupancy_mode"] == "seasonal":
            for home in range(int(self.c["homes"])):
                for begin, end, _ in self.visits(day, home, state.get("season", "all")):
                    for boundary in (begin, end):
                        if wall < boundary < deadline:
                            deadline = boundary
        for start, end, value in self.pulses(day, state):
            if start <= wall < end:
                rate += value
                deadline = min(deadline, end)
            elif start > wall:
                deadline = min(deadline, start)
        # Fifty gallons per departing home over two hours models final laundry/dishwashing.
        for end in self.departures.values():
            rate += 50 / 7200
            deadline = min(deadline, end)
        return rate, deadline


# Solve unlike parallel pumps against one common discharge head, with independent head and flow capacity.
def flow_with_factors(settings, prefix, factors, capacities=None):
    if capacities is None:
        capacities = [1.0] * len(factors)
    pumps = [(f, c) for f, c in zip(factors, capacities) if f > 0 and c > 0]
    if not pumps:
        return 0.0
    curve = settings[prefix + "_curve"]
    static = settings[prefix + "_rise_feet"] + settings[prefix + "_distribution_head_feet"]
    resistance = (
        4.52
        * 2.31
        * settings[prefix + "_pipe_feet"]
        / (150**1.85 * settings[prefix + "_pipe_id_inches"] ** 4.87)
    )
    if all(curve[0][1] * factor <= static for factor, _ in pumps):
        return 0.0

    # Invert the piecewise-linear head curve separately for each operating pump.
    def capacity(head, factor):
        head /= factor
        if head >= curve[0][1]:
            return 0.0
        for a, b in zip(curve, curve[1:]):
            if head >= b[1]:
                return a[0] + (a[1] - head) * (b[0] - a[0]) / (a[1] - b[1])
        return curve[-1][0]

    low, high = 0.0, sum(c for _, c in pumps) * curve[-1][0]
    for _ in range(32):
        flow = (low + high) / 2
        head = static + resistance * flow**1.85
        if sum(c * capacity(head, f) for f, c in pumps) > flow:
            low = flow
        else:
            high = flow
    return (low + high) / 2
