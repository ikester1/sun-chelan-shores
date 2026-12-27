"""Cooperative IPv4 clock lookup. No station data leaves the fixture."""

import errno
import json
import random
import select
import socket
import struct


def address(reply, question):
    """Accept only a matching DNS response with an IPv4 answer."""
    if (
        reply[:2] != question[:2]
        or not reply[2] & 128
        or reply[3] & 15
        or reply[12 : len(question)] != question[12:]
    ):
        raise ValueError()
    pos = len(question)
    for _ in range(int.from_bytes(reply[6:8], "big")):
        while reply[pos] and reply[pos] < 64:
            pos += 1 + reply[pos]
        pos += 2 if reply[pos] & 192 == 192 else 1
        size = int.from_bytes(reply[pos + 8 : pos + 10], "big")
        data = reply[pos + 10 : pos + 10 + size]
        if reply[pos : pos + 4] == b"\0\1\0\1" and size == len(data) == 4:
            return ".".join(str(n) for n in data)
        pos += 10 + size
    raise ValueError()


def datagram(host, port, request):
    """Yield between UDP polls. A lost packet costs a retry, never a station second."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setblocking(False)
        sock.sendto(request, (host, port))
        while True:
            yield
            try:
                data, peer = sock.recvfrom(512)
            except OSError as exc:
                if exc.args[0] != errno.EAGAIN:
                    raise
                continue
            if peer[0] == host and peer[1] == port:
                return data
    finally:
        sock.close()


def resolve(dns, name):
    """Avoid blocking the station on the port's synchronous getaddrinfo for remote names."""
    question = struct.pack(">6H", random.getrandbits(16), 256, 1, 0, 0, 0)
    for part in name.split("."):
        question += bytes([len(part)]) + part.encode()
    question += b"\0\0\1\0\1"
    reply = yield from datagram(dns, 53, question)
    return address(reply, question)


def local_zone(dns):
    """Ask only for the lab public address's time zone, then check it against packaged rules."""
    host = yield from resolve(dns, "ip-api.com")
    sock = socket.socket()
    try:
        sock.setblocking(False)
        try:
            sock.connect((host, 80))
        except OSError as exc:
            if exc.args[0] != errno.EINPROGRESS:
                raise
        writable = select.poll()
        writable.register(sock, select.POLLOUT)
        while not writable.poll(0):
            yield
        request = b"GET /json/?fields=status,timezone HTTP/1.0\r\nHost: ip-api.com\r\nConnection: close\r\n\r\n"
        while request:
            yield
            sent = sock.write(request)
            if sent:
                request = request[sent:]
        data = b""
        while len(data) < 2048:
            yield
            block = sock.read(512)
            if block == b"":
                break
            if block:
                data += block
        return parse_zone(data)
    finally:
        sock.close()


def parse_zone(data):
    """Never accept a provider error as a zone name."""
    if not (data.startswith(b"HTTP/1.0 200") or data.startswith(b"HTTP/1.1 200")):
        raise ValueError()
    result = json.loads(data.split(b"\r\n\r\n", 1)[1])
    if result["status"] != "success" or not isinstance(result["timezone"], str):
        raise ValueError()
    return result["timezone"]


def utc_sample(reply, nonce):
    """Reject unrelated, unsynchronized and malformed replies. Handle the 2036 rollover."""
    if (
        len(reply) != 48
        or reply[0] & 7 != 4
        or reply[0] >> 6 == 3
        or not 1 <= reply[1] <= 15
        or reply[24:32] != nonce
    ):
        raise ValueError()
    return (int.from_bytes(reply[40:44], "big") - 2208988800) % 4294967296


def internet_time(dns):
    """Match one NTP response to this lookup without changing the hardware tick clock."""
    host = yield from resolve(dns, "time.cloudflare.com")
    nonce = struct.pack(">II", random.getrandbits(32), random.getrandbits(32))
    reply = yield from datagram(host, 123, b"\x23" + bytes(39) + nonce)
    return utc_sample(reply, nonce)


class Refresh:
    """Refresh hourly. An unreachable zone service can use a previously checked local zone."""

    def __init__(self, zone, override=None):
        """Wait for real UTC even if a previously confirmed zone is available."""
        self.zone = override or zone
        self.override = override
        self.task = None
        self.due = 0
        self.deadline = 0
        self.looking_up_zone = True

    def service(self, app, dns):
        """Give each remote lookup a small deadline, independent of the station loop."""
        now = app.tank.second
        if now < self.due:
            return
        lookup = self.looking_up_zone and not self.override
        if self.task is None:
            self.task = local_zone(dns) if lookup else internet_time(dns)
            self.deadline = now + 6
        try:
            if now >= self.deadline:
                self.task.close()
            else:
                next(self.task)
                return
        except StopIteration as done:
            self._received(app, lookup, done.value)
        except (OSError, ValueError, IndexError, KeyError, TypeError):
            pass
        self.task = None
        self.looking_up_zone = not lookup
        if lookup and self.zone:
            self.due = now
        elif self.due <= now:
            self.due = now + 60
            self.looking_up_zone = True

    def _received(self, app, lookup, value):
        """Discard unrecognized internet values and retain the last usable zone."""
        from fixture.targets.pico.calendar import rules_for

        try:
            if lookup:
                rules_for(value)
                self.zone = value
            else:
                app.synchronize(value, self.zone)
                self.due = app.tank.second + 3600
        except (ValueError, OSError):
            pass
