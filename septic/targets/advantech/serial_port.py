"""Cooperate with the v3 SDK's um_lock users before opening the RTU device."""

from contextlib import contextmanager
from functools import lru_cache
import os
from pathlib import Path
import stat

LOCK_DIR = Path("/run/lock")


@lru_cache(maxsize=1)
def lock_directory():
    """Check the firmware mount once per process, including standalone diagnostics."""
    from core.linux_storage import require_ram_filesystem

    if not LOCK_DIR.is_dir() or not os.access(LOCK_DIR, os.W_OK | os.X_OK):
        raise ValueError(f"No writable firmware lock directory at {LOCK_DIR}")
    return require_ram_filesystem(LOCK_DIR)


def same_claim(path, descriptor):
    """Recognize only the exact inode we published, without following a replacement link."""
    try:
        return os.path.samestat(path.lstat(), os.fstat(descriptor))
    except FileNotFoundError:
        return False


@contextmanager
def serial_lease(device):
    """Publish one complete SDK PID record per read and keep foreign locks intact."""
    import fcntl

    name = Path(device).name
    if not name or name in (".", ".."):
        raise ValueError("Missing RS-485 device")
    directory = lock_directory()
    claim = directory / ("LCK.." + name)
    # A stable private inode lets a replacement worker recognize our abandoned
    # claim after a crash. The kernel releases this flock when its owner dies.
    slot = directory / (".septic_monitor." + name)
    fd = os.open(slot, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid():
            raise ValueError("Invalid monitor serial lock file")
        if same_claim(claim, fd):
            claim.unlink()
        if os.fstat(fd).st_nlink != 1:
            raise ValueError("Unexpected monitor serial lock links")
        record = f"{os.getpid():10d}\n".encode("ascii")
        os.ftruncate(fd, 0)
        if os.write(fd, record) != len(record):
            raise OSError("Incomplete monitor serial lock")
        try:
            os.link(slot, claim)
        except FileExistsError:
            raise BlockingIOError(f"Serial port already claimed at {claim}") from None
        try:
            yield
        finally:
            if same_claim(claim, fd):
                claim.unlink()
    finally:
        os.close(fd)
