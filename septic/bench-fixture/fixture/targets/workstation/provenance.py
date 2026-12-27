"""Freeze the public inputs that identify a workstation fixture run."""

from hashlib import sha256
import json

from tools.fixture_inputs import BOARD, CONTROLLER, HERE
from tools.sandfilter_inputs import CONTROLLER as SAND_CONTROLLER


def generating_inputs(run, seed: int) -> dict:
    """Capture physical inputs and their sources once, without monitor state or local paths."""
    root = HERE.parent
    files = [
        *sorted((HERE / "fixture/core").glob("*.py")),
        *sorted((HERE / "fixture/targets/workstation").glob("*.py")),
        HERE / "tools/fixture_inputs.py",
        HERE / "tools/sandfilter_inputs.py",
        root / "targets/simulator/virtual_system.py",
        root / "targets/simulator/physical_system.py",
        root / "targets/simulator/tank_reference.py",
        BOARD,
        SAND_CONTROLLER if run.station.name == "sandfilter" else CONTROLLER,
    ]
    inputs = dict(
        format="workstation-generation-v1",
        station=run.station.name,
        parameters=run.parameters,
        initial_events=run.initial_events,
        households=dict(
            seed=seed,
            settings=run.source.settings if run.source is not None else None,
            source="profile" if run.source is not None else "external stream; not captured",
        ),
        origin=run.origin,
        zone=run.zone.key,
        sources={p.relative_to(root).as_posix(): sha256(p.read_bytes()).hexdigest() for p in files},
    )
    # JSON is both the export format and a detached copy of the generating inputs.
    return json.loads(json.dumps(inputs, sort_keys=True, allow_nan=False))


def source_id(inputs: dict) -> str:
    """Hash the same named input snapshot that accompanies the exported history."""
    payload = json.dumps(inputs, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return sha256(payload).hexdigest()
