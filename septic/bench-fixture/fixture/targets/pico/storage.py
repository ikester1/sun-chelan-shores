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
        self.stats = {}
        self.scan = self._count_previous(self.files[:]) if self.files else None
        self.buffered = 0
        self.first_event = None
        self.origin = None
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

    def _count_previous(self, files: list):
        """Count closed segments once, yielding between records to protect station timing."""
        for path in files:
            size = count = 0
            first = origin = None
            try:
                with open(path, "rb") as source:
                    for line in source:
                        size += len(line)
                        if intact(line):
                            count += 1
                            if first is None and line[9:18] == b'["event",':
                                first = self._event_info(json.loads(line[9:-1]), origin)
                            if origin is None and line[9:18] == b'["clock",':
                                clock = json.loads(line[9:-1])
                                origin = clock[2] - clock[1]
                                if first:
                                    first[3] = origin + first[0]
                        else:
                            self.interrupted = True
                        yield
            except (OSError, ValueError):
                self.failed = True
            if path in self.files:
                self.stats[path] = [size, count, first]

    def index_step(self) -> None:
        """Do at most one old record per loop pass, never a scan per browser."""
        if self.scan is not None:
            try:
                next(self.scan)
            except StopIteration:
                self.scan = None

    def summary(self) -> dict:
        """Report retained journal bytes and valid records, including the pending batch."""
        if self.scan is not None:
            return {"indexing": True}
        size = count = 0
        first = None
        for path in self.files:
            length, records, event = self.stats[path]
            size += length
            count += records
            if first is None and event:
                first = [path] + event
        if first is None and self.first_event:
            first = ["pending"] + self.first_event
        return dict(
            bytes=size + len(self.pending),
            records=count + self.buffered,
            oldest=first,
            damaged=self.interrupted,
        )

    def mark(self) -> tuple[str, int]:
        """Return a record boundary even when two experiments share the same second."""
        self.flush()
        return (self.files[-1] if self.files else "", self.used)

    def save(self, path, value):
        """Report a persistence failure without reapplying the accepted control."""
        try:
            replace(path, value)
            if path == "last.json":
                self.last = value is not None
        except OSError:
            self.failed = True

    @staticmethod
    def _event_info(record: list, origin: int | None) -> list:
        """Bound the preview and keep unsynchronized boots distinct from dated events."""
        second, kind, text = record[1:4]
        return [second, kind, text[:80], None if origin is None else origin + second]

    def add(self, record):
        """Batch short events and flush a large plan as a separate write."""
        if self.first_event is None and record[0] == "event":
            self.first_event = self._event_info(record, self.origin)
        if record[0] == "clock":
            self.origin = record[2] - record[1]
            if self.first_event and self.first_event[3] is None:
                self.first_event[3] = self.origin + self.first_event[0]
            if self.files and self.files[-1] in self.stats:
                first = self.stats[self.files[-1]][2]
                if first and first[3] is None:
                    first[3] = self.origin + first[0]
        self.buffered += 1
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
            self.stats.pop(self.files.pop(0), None)
        self.files.append("events-%09d" % number)
        self.stats[self.files[-1]] = [0, 0, None]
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
            item = self.stats[self.files[-1]]
            item[0] = self.used
            item[1] += self.buffered
            item[2] = item[2] or self.first_event
        except OSError:
            self.failed = True
            self.used = self.size
        self.pending = bytearray()
        self.first_event = None
        self.buffered = 0

    def export(self, header, start=None, end=None):
        """Stream a fixed snapshot. Report missing or corrupt records in the download."""
        self.flush()
        files = self.files[:]
        remaining = self.used
        skip = 0
        if start is not None:
            header["start_retained"] = start[0] in files
            if header["start_retained"]:
                files = files[files.index(start[0]) :]
                skip = start[1]
            if end is not None:
                files = [path for path in files if path <= end[0]]
                remaining = end[1]
        header["first_segment"] = files[0] if files else None
        header["storage_error"] = self.failed
        return self._records(encode(header), files, remaining, skip)

    def _records(self, header, files, remaining, skip):
        """Freeze the header and segment lengths before yielding to later browser edits."""
        yield header[:-1] + b',"records":['
        comma = b""
        gaps = 0
        for path in files:
            try:
                with open(path, "rb") as source:
                    if path == files[0] and skip:
                        source.seek(skip)
                        if path == files[-1]:
                            remaining -= skip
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
