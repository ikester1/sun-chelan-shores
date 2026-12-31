"""Windows local simulation files; Linux product persistence remains unchanged."""

from contextlib import contextmanager
from pathlib import Path
from typing import IO, Iterator, Union
import sys
import os
import tempfile
import time


# Serialize local processes with the OS byte-range lock; close releases ownership.
@contextmanager
def lock_file(path: Union[Path, str], blocking: bool = True) -> Iterator[IO[bytes]]:
    if sys.platform != "win32":
        raise RuntimeError("Byte-range locking requires Windows")
    import msvcrt

    with open(path, "a+b") as stream:
        if not stream.seek(0, os.SEEK_END):
            stream.write(b"\0")
            stream.flush()
        while True:
            stream.seek(0)
            try:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if not blocking:
                    raise BlockingIOError("Simulator already owns " + str(path)) from None
                time.sleep(0.02)
        try:
            yield stream
        finally:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


# Replace whole files on the same volume; briefly held Windows readers may delay replacement up to one second.
def replace_bytes(target, payload, durable=True):
    import ctypes
    from ctypes import wintypes

    target = Path(target)
    fd, name = tempfile.mkstemp(prefix="." + target.name, dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            if durable:
                os.fsync(stream.fileno())
        move = ctypes.WinDLL("kernel32", use_last_error=True).MoveFileExW
        move.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD]
        move.restype = wintypes.BOOL
        for attempt in range(41):
            if move(name, str(target.resolve()), 0x1 | (0x8 if durable else 0)):
                break
            error = ctypes.get_last_error()
            if error not in (5, 32, 33) or attempt == 40:
                raise ctypes.WinError(error)
            time.sleep(0.025)
    finally:
        Path(name).unlink(missing_ok=True)


# Save complete UTF-8 settings using the same replacement boundary as other targets.
def replace_durable(target: Path, text: str) -> None:
    replace_bytes(target, text.encode("utf-8"))


# Simulator scratch files are isolated disposable disk data, not a product RAM claim.
def require_ram_filesystem(directory: Union[Path, str]) -> Path:
    target = Path(directory).resolve()
    target.mkdir(parents=True, exist_ok=True)
    return target


# Publish a bounded complete report; never append an unbounded diagnostic history.
def write_text_report(path: Path, text: str, max_bytes: int) -> None:
    payload = text.encode("utf-8")
    if len(payload) > max_bytes:
        raise ValueError("Status exceeds configured byte limit")
    replace_bytes(path, payload, durable=False)


# Preserve the two-generation checksum/recovery algorithm in common code.
def write_fixed_snapshot(path: Path, payload: bytes) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    replace_bytes(path, payload)
