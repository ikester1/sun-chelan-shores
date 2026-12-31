"""Small close-after-response server. Every socket yields to the station between chunks."""

import gc
import json
import select
import socket
import time

from fixture.targets.pico import live
from fixture.targets.pico.pages import PAGE, Pages
from fixture.targets.pico.storage import encode, read

ASSETS = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/station-parts.js": ("station-parts.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
}


def chunks(name):
    """Serve only a listed asset, without reading the entire page into the heap."""
    with open("web/" + name, "rb") as source:
        while True:
            data = source.read(2048)
            if not data:
                return
            yield data


def headers(raw, hosts):
    """Validate the origin and bounded body before collecting a control request."""
    lines = raw.decode().split("\r\n")
    method, path, version = lines[0].split()
    fields = {}
    for line in lines[1:]:
        key, value = line.split(":", 1)
        key = key.strip().lower()
        if key in fields:
            raise ValueError()
        fields[key] = value.strip()
    host = fields.get("host", "").lower()
    if host not in hosts or fields.get("origin", "http://" + host) != "http://" + host:
        return 403, None, 0
    size = int(fields.get("content-length", "0"))
    if "transfer-encoding" in fields or size < 0 or version not in ("HTTP/1.0", "HTTP/1.1"):
        raise ValueError()
    if method == "GET" and not size and path != "/api/control":
        return 200, path, 0
    if method != "POST" or path != "/api/control":
        return 404, None, 0
    if (
        not fields.get("origin")
        or fields.get("content-type", "").split(";")[0] != "application/json"
    ):
        return 403, None, 0
    if not 0 < size <= 8192:
        return 413, None, 0
    return 200, path, size


def response(app, path, body):
    """Allow only structured fixture actions. No terminal, input link or file service."""
    if path in ASSETS:
        name, mime = ASSETS[path]
        if path == "/" and app.tank.name == "sandfilter":
            name = "sand.html"
        return 200, mime, chunks(name)
    if path == "/api/experiment" and app.first_record:
        return 200, "application/json", app.export(experiment=True)
    if path == "/api/export":
        return 200, "application/json", app.export()
    return api_response(app, path, body)


def _readings(app, state):
    """Report observed values and, for a queued edit, when to ask for the next sample."""
    data = live.readings(state)
    if state["pending"]:
        clock = app.run.clock
        data["next_read_ms"] = max(0, clock.ticks_diff(app.run.deadline, clock.ticks_ms()))
    return data


def _control_response(app, body):
    """Return the same sampled fields as a poll for edits that preserve the plan definition."""
    command = json.loads(bytes(body))
    status, state = app.control(command)
    if (
        status == 200
        and command.get("reply") == "live"
        and command.get("op") in ("select", "fail", "restore", "flow", "inflow", "end_pause")
    ):
        return status, _readings(app, state)
    return status, state


def api_response(app, path, body):
    """Send the live field order with each complete browser snapshot."""
    status = 200
    if path == "/api/live":
        result = _readings(app, app.snapshot())
    elif path == "/api/events":
        result = dict(
            run=app.generation, total=app.count, events=app.events, log=app.journal.summary()
        )
    elif path == "/api/state":
        result = app.snapshot()
    elif path == "/api/history":
        result = app.history()
    elif path == "/api/last":
        result = read("last.json")
    elif path == "/api/control":
        status, result = _control_response(app, body)
    else:
        status, result = 404, {"error": "Unknown fixture page."}
    if (
        status == 200
        and path in ("/api/control", "/api/state")
        and isinstance(result.get("plan"), dict)
    ):
        result["live_fields"] = [live.FIELDS, live.HEALTH]
    return status, "application/json", encode(result)


class Client:
    """Hold one small request or one streaming response per browser connection."""

    def __init__(self, conn):
        """Start reading without waiting for a browser to finish the request."""
        self.conn = conn
        conn.setblocking(False)
        self.pages = None
        self.reset()

    def reset(self):
        """Forget the previous request before accepting a page acknowledgement."""
        self.paged = False
        self.again = False
        self.data = bytearray()
        self.path = None
        self.size = 0
        self.output = None
        self.block = b""
        self.last = time.ticks_ms()

    def reply(self, status, mime="application/json", output=None, token=None):
        """Frame JSON by length so a restart need not wait for TCP close."""
        self.data = None
        if output is None:
            output = b'{"error":"Invalid request."}'
        length = ""
        first = b""
        if isinstance(output, bytes):
            length = "Content-Length: %d\r\n" % len(output)
            # Send a bounded page with its headers. The normal send loop handles partial writes.
            if len(output) <= PAGE:
                first = output
                output = iter(())
            else:
                output = iter((output,))
        self.output = output
        self.again = token is not None
        connection = "close"
        if self.again:
            connection = "keep-alive\r\nX-Fixture-Next: " + token
        self.block = (
            "HTTP/1.0 %d %s\r\nContent-Type: %s; charset=utf-8\r\n"
            "%sConnection: %s\r\nCache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\n"
            "Content-Security-Policy: default-src 'self'; style-src 'self' 'unsafe-inline'; "
            "frame-ancestors 'none'; base-uri 'none'\r\n\r\n"
            % (status, "OK" if status == 200 else "Error", mime, length, connection)
        ).encode() + first

    _headers = staticmethod(headers)
    _response = staticmethod(response)

    def receive(self, app, hosts):
        """Read at most one chunk, then admit a complete request on the owner loop."""
        block = self.conn.read(1024)
        if block is None:
            return
        if not block:
            raise OSError()
        self.last = time.ticks_ms()
        self.data.extend(block)
        if self.path is None:
            end = bytes(self.data).find(b"\r\n\r\n")
            if end > 4096:
                self.reply(413)
                return
            if end < 0:
                if len(self.data) > 4096:
                    self.reply(413)
                return
            status, self.path, self.size = self._headers(self.data[:end], hosts)
            if status != 200:
                self.reply(status)
                return
            self.paged = (
                self.pages is not None
                and b"\r\nx-fixture-page: 1\r\n" in bytes(self.data[: end + 2]).lower()
            )
            self.data = self.data[end + 4 :]
        if len(self.data) >= self.size:
            if len(self.data) != self.size:
                raise ValueError()
            self.respond(app)

    def respond(self, app):
        """Page only opted-in station API calls. Never repeat a control to read its result."""
        if self.paged and self.path == "/api/control" and self.pages.full():
            self.reply(503, output=b'{"error":"Finish the download before trying again."}')
            return
        if self.paged and self.path.startswith("/api/next/"):
            status, data, token = self.pages.read(
                app.generation, key=self.path[len("/api/next/") :]
            )
        else:
            status, mime, data = self._response(app, self.path, self.data)
            if not self.paged or status != 200 or not self.path.startswith("/api/"):
                self.reply(status, mime, data)
                return
            status, data, token = self.pages.read(app.generation, source=data)
        self.reply(status, "application/octet-stream", data, token)

    def send(self):
        """Respect partial writes and stream small journal records in batches."""
        if not self.block:
            data = bytearray()
            for _ in range(20):
                try:
                    data.extend(next(self.output))
                except StopIteration:
                    break
                if len(data) >= 1536:
                    break
            if not data:
                return False
            self.block = data
        sent = self.conn.write(self.block)
        if sent:
            self.block = self.block[sent:]
            self.last = time.ticks_ms()
        return True

    def service(self, app, hosts):
        """Drop a stalled or disconnected reader without touching the run."""
        if time.ticks_diff(time.ticks_ms(), self.last) > 5000:
            return False
        if self.output is not None:
            if self.send():
                return True
            if not self.again:
                return False
            self.reset()
            return True
        try:
            self.receive(app, hosts)
        except (ValueError, TypeError, UnicodeError, RuntimeError):
            self.reply(400)
        return True

    def close(self):
        """Close an unfinished history or static file along with its socket."""
        self.conn.close()
        if hasattr(self.output, "close"):
            self.output.close()


class Server:
    """Bind to the station interface only, or to loopback for the Unix trial."""

    client_type = Client

    def __init__(self, address, port, hosts):
        """Keep a small backlog for simultaneous page asset requests."""
        self.hosts = hosts
        self.clients = []
        self.pages = Pages() if self.client_type is Client else None
        self.listener = socket.socket()
        try:
            self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.listener.bind(
                socket.getaddrinfo(address, port, socket.AF_INET, socket.SOCK_STREAM)[0][-1]
            )
            self.listener.listen(4)
            self.listener.setblocking(False)
            self.poll = select.poll()
            self.poll.register(self.listener, select.POLLIN)
        except BaseException:
            self.listener.close()
            raise

    def service(self, app):
        """Advance each browser at most one chunk per pass."""
        if self.pages:
            self.pages.expire()
        if len(self.clients) < 4 and self.poll.poll(0):
            conn, _ = self.listener.accept()
            client = self.client_type(conn)
            client.pages = self.pages
            self.clients.append(client)
        for client in self.clients[:]:
            try:
                if client.service(app, self.hosts):
                    continue
            except (OSError, MemoryError):
                gc.collect()
            client.close()
            self.clients.remove(client)

    def close(self):
        """Release all connections when the interface loses its address."""
        if self.pages:
            self.pages.expire(closing=True)
        for client in self.clients:
            client.close()
        self.listener.close()
