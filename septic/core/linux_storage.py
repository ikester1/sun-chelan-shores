"""Shared Linux storage: locks, durable replacement, verified RAM reports.

Ubuntu and the router both use Linux. Reuse these mechanisms, subject to router
runtime/filesystem verification; keep paths in target configuration. Filesystem
guarantees are not established merely by running successfully on Ubuntu.
"""

from contextlib import contextmanager
from pathlib import Path
from typing import IO, Iterator, Union
import fcntl
import os
import tempfile


# Serialize writers; nonblocking mode implements single-instance ownership.
@contextmanager
def lock_file(path: Union[Path, str], blocking: bool = True) -> Iterator[IO[str]]:
    """Serialize writers; nonblocking mode implements single-instance ownership."""
    with open(path, "a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
        yield stream


# Replace and flush a complete persistent text file.
def replace_durable(target: Path, text: str) -> None:
    fd, name = tempfile.mkstemp(prefix="." + target.name, dir=target.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, target)
        directory = os.open(str(target.parent), os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(name):
            os.unlink(name)


# Reject accidental flash/disk writes; choose /dev/shm on Ubuntu.
def require_ram_filesystem(directory: Union[Path, str]) -> Path:
    """Reject accidental flash/disk writes; choose /dev/shm on Ubuntu.

    Router /tmp may be suitable if actually mounted tmpfs/ramfs. Resolve symlinks
    and use the longest matching mount point; do not assume a path name is RAM.
    This Linux prototype reads /proc/mounts rather than adding a package.
    """
    target = Path(directory).resolve()
    selected = None
    for line in Path("/proc/mounts").read_text().splitlines():
        fields = line.split()
        mount = Path(fields[1].replace("\\040", " "))
        if target == mount or mount in target.parents:
            if selected is None or len(str(mount)) > len(str(selected[0])):
                selected = (mount, fields[2])
    if selected is None or selected[1] not in ("tmpfs", "ramfs"):
        raise ValueError("volatile_directory must reside on tmpfs/ramfs: " + str(target))
    target.mkdir(mode=0o700, parents=True, exist_ok=True)
    return target


# Atomically replace one bounded text file; never append or keep generations.
def write_text_report(path: Path, text: str, max_bytes: int) -> None:
    """Atomically replace one bounded text file; never append or keep generations.

    No fsync is necessary for intentionally volatile data. A single writer owns
    this path; readers see a complete previous/new file. Restrictive mode keeps
    locally readable diagnostic details private to the monitor user.
    """
    payload = text.encode("utf-8")
    if len(payload) > max_bytes:
        raise ValueError("Status exceeds configured byte limit")
    path = Path(path)
    temporary = path.with_name(path.name + ".tmp")
    try:
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(payload)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


# Overwrite one inactive counter snapshot without replacing its filename.
def write_fixed_snapshot(path: Path, payload: bytes) -> None:
    """Overwrite one inactive counter snapshot without replacing its filename.

    Existing correctly-sized files are not truncated. A failed/partial write
    may corrupt this older generation; the caller retains the other good one.
    File and directory syncing do not promise protection from all hardware faults.
    """
    path = Path(path)
    parent_created = not path.parent.exists()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if parent_created:
        directory = os.open(str(path.parent.parent), os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        if os.fstat(fd).st_size != len(payload):
            os.ftruncate(fd, len(payload))
        offset = 0
        while offset < len(payload):
            written = os.write(fd, payload[offset:])
            if written <= 0:
                raise OSError("Short snapshot write")
            offset += written
        os.fsync(fd)
    finally:
        os.close(fd)
    # Also covers retry after an earlier directory-sync failure. This does not
    # change directory entries on an already-existing filename.
    directory = os.open(str(path.parent), os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)
