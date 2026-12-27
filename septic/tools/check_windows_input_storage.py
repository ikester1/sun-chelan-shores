#!/usr/bin/env python3
"""Reproduce Windows input-file sharing conflicts in private files, never live data."""

import argparse
import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import tempfile
import threading
import time
import sys


# Hold an actual read handle that deliberately denies delete-sharing on Windows.
def hold(path):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    ]
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    handle = kernel.CreateFileW(str(path), 0x80000000, 1, None, 3, 0, None)
    if handle == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    return lambda: kernel.CloseHandle(handle)


# Prove the old operation fails, bounded retry recovers, and permanent denial preserves the snapshot.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", required=True, type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(args.app))
    from targets.simulator.simulate import simulation_action, scenario_record

    with tempfile.TemporaryDirectory(prefix="septic-file-sharing-") as directory:
        path = Path(directory) / "inputs.json"
        path.write_text(json.dumps(scenario_record("normal")))
        before = path.read_bytes()
        close = hold(path)
        probe = Path(directory) / "probe"
        probe.write_bytes(before)
        try:
            try:
                probe.replace(path)
            except PermissionError:
                pass
            else:
                raise AssertionError("Fixture did not reproduce Windows replacement denial")
        finally:
            close()
            probe.unlink(missing_ok=True)
        close = hold(path)
        release = threading.Timer(0.12, close)
        release.start()
        start = time.monotonic()
        try:
            simulation_action(path, updates={"high_water": True})
        finally:
            release.join()
        elapsed = time.monotonic() - start
        assert json.loads(path.read_text())["inputs"]["high_water"] is True
        assert 0.08 < elapsed < 3, elapsed
        before = path.read_bytes()
        close = hold(path)
        try:
            try:
                simulation_action(path, updates={"high_water": False})
            except PermissionError:
                pass
            else:
                raise AssertionError("Persistent replacement denial was silently ignored")
            assert path.read_bytes() == before
        finally:
            close()
        assert not list(Path(directory).glob(".inputs.json*"))
        simulation_action(path, updates={"high_water": False})
        assert json.loads(path.read_text())["inputs"]["high_water"] is False
    print(
        "PASS: actual Windows denial reproduced; transient sharing retry, persistent-error preservation and subsequent recovery verified"
    )


if __name__ == "__main__":
    main()
