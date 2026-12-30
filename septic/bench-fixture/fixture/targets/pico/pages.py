"""Let a browser acknowledge small pieces before asking for more on a slow link."""

import random
import time

# Leave room for HTTP headers in the small receive windows seen on the bench.
PAGE = 768
MAX_TRANSFERS = 4


class Transfer:
    """Hold a fixed snapshot iterator and at most one unfinished record."""

    def __init__(self, source):
        """Take ownership of a reply, including any open history segment."""
        self.source = iter((source,)) if isinstance(source, bytes) else source
        self.rest = b""
        self.used = time.ticks_ms()

    def take(self):
        """Split even a large plan record, leaving UTF-8 decoding to the browser."""
        data = bytearray()
        self.used = time.ticks_ms()
        while len(data) < PAGE:
            if not self.rest:
                try:
                    self.rest = next(self.source)
                except StopIteration:
                    return bytes(data), False
            count = PAGE - len(data)
            data.extend(self.rest[:count])
            self.rest = self.rest[count:]
        return bytes(data), True

    def close(self):
        """Release suspended file readers on timeout or listener shutdown."""
        if hasattr(self.source, "close"):
            self.source.close()


class Pages:
    """Keep independent browser reads on the station loop, never on a worker."""

    def __init__(self):
        """Use the boot ID and a fresh number for every continuation."""
        self.pending = {}
        # A Wi-Fi reconnect can replace the listener without changing the boot ID.
        self.serial = random.getrandbits(30)
        self.last_check = time.ticks_ms()

    def full(self) -> bool:
        """Reserve room for a control reply before accepting the operation."""
        return len(self.pending) >= MAX_TRANSFERS

    def expire(self, closing=False):
        """Drop abandoned transfers even when no new requests arrive."""
        if self.pending:
            now = time.ticks_ms()
            if not closing and time.ticks_diff(now, self.last_check) < 1000:
                return
            self.last_check = now
            for key, transfer in list(self.pending.items()):
                if closing or time.ticks_diff(now, transfer.used) > 15000:
                    self.pending.pop(key).close()

    def read(self, run, source=None, key=None):
        """Accept only the next cursor. Stale requests cannot splice two exports."""
        if key is not None:
            transfer = self.pending.pop(key, None)
            if transfer is None:
                return 410, b"", None
        else:
            transfer = Transfer(source)
        try:
            data, more = transfer.take()
            if not more:
                return 200, data, None
            if self.full():
                return 503, b"", None
            self.serial += 1
            token = run + "-" + str(self.serial)
            self.pending[token] = transfer
            transfer = None
            return 200, data, token
        finally:
            if transfer is not None:
                transfer.close()
