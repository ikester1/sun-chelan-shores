"""Bounded checksummed local records with two atomic copies, not a write journal."""

import json
from pathlib import Path

from core.counter_snapshots import checksum

ERRORS = (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError)


# Load bounded JSON without accepting a partial or non-object record.
def read_json(path, limit=65536):
    with Path(path).open("rb") as source:
        raw = source.read(limit + 1)
    if not raw or len(raw) > limit:
        raise ValueError("Empty or oversized saved record")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("Invalid saved record")
    return value


# Each pair uses identical complete generations; preserve compatibility with plain first-install input.
def decode(path, limit=65536, legacy=False):
    value = read_json(path, limit)
    crc = value.pop("crc32", None)
    generation = value.pop("_generation", 0)
    if type(generation) is not int or not 0 <= generation < 2**63:
        raise ValueError("Invalid saved generation")
    if crc is None:
        if not legacy or generation or "format" in value:
            raise ValueError("Saved record integrity missing")
    elif crc != checksum({**value, **({"_generation": generation} if generation else {})}):
        raise ValueError("Saved record checksum failed")
    return generation, value


# Produce one complete, independently verifiable generation.
def encode(generation, value, limit=65536):
    body = {**value, "_generation": generation}
    text = (
        json.dumps({**body, "crc32": checksum(body)}, ensure_ascii=False, indent=2, allow_nan=False)
        + "\n"
    )
    if len(text.encode()) > limit:
        raise ValueError("Saved record exceeds its bound")
    return text


# Both files are coordinate-owned; no file names or paths are supplied by a remote message.
def paths(path):
    path = Path(path)
    return path, Path(str(path) + ".bak")


# Validate each copy independently, then reject ambiguous same-generation content.
def candidates(path, validator=None, limit=65536, legacy=False, allow_conflict=False):
    valid = []
    for slot in paths(path):
        try:
            generation, body = decode(slot, limit, legacy)
            if validator is not None:
                validator(body)
            valid.append((generation, body, slot))
        except ERRORS:
            continue
    if (
        not allow_conflict
        and len(valid) == 2
        and valid[0][0] == valid[1][0]
        and valid[0][1] != valid[1][1]
    ):
        raise ValueError("Conflicting saved generations")
    if not valid:
        raise ValueError("No valid local copy")
    return valid


# Return the newest complete generation; a damaged copy cannot displace the survivor.
def read_pair(path, validator=None, limit=65536, legacy=False, repair=False):
    valid = candidates(path, validator, limit, legacy)
    generation, body, selected = max(valid, key=lambda row: row[0])
    if (
        repair
        and generation
        and (len(valid) != 2 or any(row[:2] != (generation, body) for row in valid))
    ):
        from core.storage import lock_file, replace_durable

        try:
            with lock_file(str(path) + ".lock"):
                valid = candidates(path, validator, limit, legacy)
                generation, body, selected = max(valid, key=lambda row: row[0])
                for slot in paths(path):
                    if not any(row == (generation, body, slot) for row in valid):
                        replace_durable(slot, encode(generation, body, limit))
        except ERRORS:
            pass  # The surviving validated copy is still usable; retry on a later check.
    return generation, body


# Commit the inactive copy first; a failed second write cannot undo that committed generation.
def write_pair(path, body, validator=None, limit=65536, legacy=False):
    from core.storage import lock_file, replace_durable

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if validator is not None:
        validator(body)
    with lock_file(str(path) + ".lock"):
        try:
            valid = candidates(path, validator, limit, legacy, allow_conflict=True)
        except ValueError:
            valid = []
        generation, old, selected = max(valid, key=lambda row: row[0]) if valid else (0, None, None)
        if (
            generation
            and old == body
            and len(valid) == 2
            and all(row[:2] == (generation, body) for row in valid)
        ):
            return generation
        generation += 1
        primary, secondary = paths(path)
        first = primary if selected == secondary else secondary
        second = secondary if first == primary else primary
        text = encode(generation, body, limit)
        replace_durable(first, text)
        try:
            replace_durable(second, text)
        except OSError:
            pass
        return generation


# A generation is considered present even if it is unreadable; never confuse corruption with absence.
def present(path):
    return any(slot.exists() for slot in paths(path))


# Erase both complete copies at a deliberate removal boundary.
def erase(path):
    import os

    for slot in paths(path):
        if slot.exists():
            slot.unlink()
            if os.name != "nt":
                descriptor = os.open(slot.parent, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(descriptor)
                finally:
                    os.close(descriptor)
