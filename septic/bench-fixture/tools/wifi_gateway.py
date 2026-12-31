"""Workstation Wi-Fi gateway. The local launcher supplies the permitted Wi-Fi and host."""

from contextlib import ExitStack, contextmanager
from http.client import HTTPConnection, HTTPException
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler
from pathlib import Path
import sys
from ipaddress import IPv4Network, ip_address
from threading import Thread
from typing import Iterator
from urllib.parse import urlsplit

# The standalone gateway can be launched with just this tools directory on sys.path.
if not __package__:
    sys.path.append(str(Path(__file__).resolve().parents[2]))

from targets.simulator.http_server import BoundedHTTPServer

LOCKED = {"/api/open-browser", "/api/simulator-stop", "/api/simulator-start"}
FIXTURE_FILES = {"/", "/app.js", "/style.css", "/station-parts.js", "/api/state", "/api/history"}
OMIT = {"connection", "content-length", "transfer-encoding", "server", "date", "cache-control"}


class Gateway(BoundedHTTPServer):
    """Pair each browser socket with its upstream connection until the reply is complete."""

    def __init__(self, address, handler):
        """Keep one upstream per admitted request, protected by the admission lock."""
        self.upstream = {}
        super().__init__(address, handler)

    def interrupted(self, client) -> bool:
        """The admission owner marks an expiry or shutdown before interrupting either socket."""
        with self._request_lock:
            return self._closing or self._requests.get(client) is None

    @contextmanager
    def forwarding(self, client, upstream):
        """Refuse a late upstream connect if its browser has already timed out."""
        with self._request_lock:
            if self.interrupted(client):
                raise ConnectionAbortedError
            self.upstream[client] = upstream
        try:
            yield
        finally:
            with self._request_lock:
                self.upstream.pop(client, None)

    def _interrupt(self, request):
        """Also wake handlers blocked on an unresponsive local service."""
        with self._request_lock:
            upstream = self.upstream.get(request)
        if upstream is not None:
            super()._interrupt(upstream)
        super()._interrupt(request)


class Handler(BaseHTTPRequestHandler):
    """Serve only the existing two Wi-Fi listeners. Keep the fixture on loopback."""

    hostname: str
    network: IPv4Network
    primary = 8088
    fixture_port = 8090
    pico_port = 8092
    sand_pico_port = 8093

    def log_message(self, *args) -> None:
        """Keep requests and sign-in details out of the gateway log."""

    def reply(self, status: int, data: bytes = b"", headers=()) -> None:
        """Never cache the control pages or current readings."""
        self.send_response(status)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        for key, value in headers:
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def same_origin(self, origin: str) -> bool:
        """Accept an edit only from the browser origin that served this page."""
        source = self.headers.get("Origin")
        if source is not None:
            return source == origin
        return self.headers.get("Referer", "").startswith(origin + "/")

    def handle_request(self) -> None:
        """Check the original Wi-Fi request before translating any address or origin."""
        address, port = self.server.server_address[:2]
        host = self.headers.get("Host", "").lower()
        origin = f"http://{host}"
        if (
            ip_address(self.client_address[0]) not in self.network
            or host not in {f"{address}:{port}", f"{self.hostname}:{port}"}
            or not self.path.startswith("/")
            or self.path.startswith("//")
        ):
            self.reply(403)
            return
        path = urlsplit(self.path).path
        if path in LOCKED or self.command == "POST" and not self.same_origin(origin):
            self.reply(403)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            size = -1
        if self.headers.get("Transfer-Encoding") or not 0 <= size <= 262144:
            self.reply(400)
            return
        prefix = "/" + path.split("/")[1]
        if prefix in ("/fixture", "/pico"):
            if self.headers.get("Origin", origin) != origin:
                self.reply(403)
                return
            self.fixture(path, port, size, prefix)
            return
        self.forward(port, self.path, size, fixture=False)

    def fixture(self, path: str, port: int, size: int, prefix: str) -> None:
        """Forward only browser operations. The simulator alone uses the DAS and clock endpoint."""
        if port != self.primary:
            self.reply(404)
            return
        if path == prefix and self.command == "GET":
            self.reply(302, headers=(("Location", prefix + "/"),))
            return
        route = path.removeprefix(prefix)
        pico = prefix == "/pico"
        destination = self.pico_port if pico else self.fixture_port
        resource = route.removeprefix("/sandfilter")
        if pico and route.startswith("/sandfilter/"):
            destination, route = self.sand_pico_port, resource
        readable = resource in FIXTURE_FILES or (
            pico
            and resource
            in ("/api/export", "/api/last", "/api/experiment", "/api/live", "/api/events")
        )
        if self.command == "GET" and readable and not size:
            self.forward(destination, route, 0, fixture=True)
        elif self.command == "POST" and resource == "/api/control":
            if not 0 < size <= 8192:
                self.reply(413 if size else 400)
                return
            self.forward(destination, route, size, fixture=True)
        else:
            self.reply(404)

    def backend_headers(self, port: int, fixture: bool) -> dict[str, str]:
        """Keep simulator cookies, internal clock headers and browser credentials off the fixture."""
        host = f"127.0.0.1:{port}"
        headers = {"Host": host}
        if self.command == "POST":
            headers["Origin"] = f"http://{host}"
            headers["Content-Type"] = self.headers.get("Content-Type", "")
        if not fixture:
            cookies = SimpleCookie()
            try:
                cookies.load(self.headers.get("Cookie", ""))
            except CookieError:
                pass
            cookies.pop("sim_ipad", None)
            if cookies:
                headers["Cookie"] = "; ".join(item.OutputString() for item in cookies.values())
        return headers

    def forward(self, port: int, path: str, size: int, *, fixture: bool) -> None:
        """Send one request to the corresponding local service without following redirects."""
        backend = HTTPConnection("127.0.0.1", port, timeout=2)
        try:
            headers = self.backend_headers(port, fixture)
            body = self.rfile.read(size) if size else None
            if body is not None and len(body) != size:
                self.reply(400)
                return
            backend.connect()
            backend.sock.settimeout(6 if fixture else 30)
            with self.server.forwarding(self.connection, backend.sock):
                backend.request(self.command, path, body, headers)
                response = backend.getresponse()
                data = response.read()
                forwarded = [(k, v) for k, v in response.getheaders() if k.lower() not in OMIT]
        except (OSError, HTTPException):
            if self.server.interrupted(self.connection):
                return
            if fixture:
                self.reply(
                    503,
                    b"Start "
                    + {
                        self.pico_port: b"./start_fixture --pico",
                        self.sand_pico_port: b"./start_fixture --pico sandfilter",
                    }.get(port, b"./start_fixture")
                    + b" on the workstation and reload this page.",
                    (("Content-Type", "text/plain"),),
                )
            else:
                self.reply(502, b"The workstation simulator is unavailable.")
            return
        finally:
            backend.close()
        if not fixture and port == self.primary and urlsplit(path).path == "/simulator":
            # Only the Wi-Fi copy of the development dashboard needs a different destination.
            data = data.replace(b"'http://localhost:'+f.port+'/'", b"'/fixture/'", 1)
        self.reply(response.status, data, forwarded)

    do_GET = do_POST = handle_request


@contextmanager
def serve(address: str, hostname: str, network: IPv4Network) -> Iterator[None]:
    """Release both station listeners together when the launcher detects a Wi-Fi change."""
    if ip_address(address) not in network:
        raise ValueError("The workstation is outside the configured Wi-Fi network.")

    class LocalHandler(Handler):
        """Keep the configured origin and subnet specific to this pair of listeners."""

    LocalHandler.hostname = hostname.lower()
    LocalHandler.network = network
    with ExitStack() as cleanup:
        for port in (8088, 8089):
            server = Gateway((address, port), LocalHandler)
            cleanup.callback(server.server_close)
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            cleanup.callback(thread.join)
            cleanup.callback(server.shutdown)
        print("Gateway listening on", address, flush=True)
        yield
