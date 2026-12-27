"""Keep a small recent view and rotate closed, independently readable flash segments."""

import binascii
import hashlib
import json
import os


def encode(value):
    """Use compact portable JSON on disk and across the local HTTP connection."""
    return json.dumps(value, separators=(",", ":")).encode()


def replace(path, value):
    """Finish writing the replacement before retiring the last committed copy."""
    data = encode(value)
    with open(path + ".new", "wb") as out:
        if out.write(data) != len(data):
            raise OSError("Incomplete write")
    os.rename(path + ".new", path)


def read(path, default=None):
    """Ignore a missing or unreadable optional setting after an interrupted boot."""
    try:
        with open(path) as source:
            return json.load(source)
    except (OSError, ValueError):
        return default


def checksum(data):
    """Mark torn event records without retaining a second copy of the journal."""
    return binascii.hexlify(hashlib.sha256(data).digest()[:4])


def segments():
    """Ignore all files except this fixture's numbered log segments."""
    names = os.listdir(".") if hasattr(os, "listdir") else (r[0] for r in os.ilistdir("."))
    return sorted(n for n in names if n.startswith("events-") and n[7:].isdigit())


def intact(line):
    """Check one committed row including its terminating newline."""
    return len(line) > 10 and line.endswith(b"\n") and checksum(line[9:-1]) == line[:8]


class Journal:
    """Bound flash use and RAM independently. Never let a failed write stop a dose."""

    def __init__(self, size=32768, limit=64):
        """Start a new segment on boot so a torn tail cannot spoil the next run."""
        self.size, self.limit = size, limit
        self.files = segments()
        self.used = size
        self.pending = bytearray()
        self.failed = False
        self.last = read("last.json") is not None
        self.interrupted = False
        if self.files:
            try:
                with open(self.files[-1], "rb") as previous:
                    for line in previous:
                        if not intact(line):
                            self.interrupted = True
            except OSError:
                self.failed = True

    def save(self, path, value):
        """Report a persistence failure without reapplying the accepted control."""
        try:
            replace(path, value)
            if path == "last.json":
                self.last = value is not None
        except OSError:
            self.failed = True

    def add(self, record):
        """Batch short events and flush a large plan as a separate write."""
        data = encode(record)
        self.pending.extend(checksum(data) + b" " + data + b"\n")
        if len(self.pending) >= 1024:
            self.flush()

    def rotate(self):
        """Retire whole segments, reserving space for settings and a future update."""
        number = int(self.files[-1][7:]) + 1 if self.files else 1
        while self.files:
            stats = os.statvfs(".")
            if len(self.files) < self.limit and stats[0] * stats[4] > 384 * 1024:
                break
            os.remove(self.files[0])
            self.files.pop(0)
        self.files.append("events-%09d" % number)
        self.used = 0

    def flush(self):
        """Close each batch and start a fresh segment if a write was interrupted."""
        if not self.pending:
            return
        try:
            if self.used + len(self.pending) > self.size:
                self.rotate()
            with open(self.files[-1], "ab") as out:
                if out.write(self.pending) != len(self.pending):
                    raise OSError("Incomplete history")
            self.used += len(self.pending)
        except OSError:
            self.failed = True
            self.used = self.size
        self.pending = bytearray()

    def export(self, header):
        """Stream a fixed snapshot. Report missing or corrupt records in the download."""
        self.flush()
        files = self.files[:]
        remaining = self.used
        header["first_segment"] = files[0] if files else None
        header["storage_error"] = self.failed
        return self._records(encode(header), files, remaining)

    def _records(self, header, files, remaining):
        """Freeze the header and segment lengths before yielding to later browser edits."""
        yield header[:-1] + b',"records":['
        comma = b""
        gaps = 0
        for path in files:
            try:
                with open(path, "rb") as source:
                    while path != files[-1] or remaining > 0:
                        line = source.readline()
                        if not line:
                            break
                        if path == files[-1]:
                            remaining -= len(line)
                        body = line[9:-1]
                        if not intact(line):
                            gaps += 1
                            continue
                        yield comma + body
                        comma = b","
            except OSError:
                gaps += 1
        yield b'],"damaged_records_or_segments":%d}' % gaps
