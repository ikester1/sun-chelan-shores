"""Serve local assets and pass bounded browser requests to the station owner."""

from concurrent.futures import CancelledError, Future, TimeoutError
from http.server import BaseHTTPRequestHandler
from targets.simulator.http_server import BoundedHTTPServer
import json
import os
from queue import Empty, Full, Queue
from threading import Thread

from fixture.web import WEB, planner_page
from fixture.targets.workstation.browser import Workspace

PARTS = WEB.parents[2] / "targets/simulator/web/station-parts.js"
ASSETS = {
    "/": ("index.html", "text/html"),
    "/style.css": ("style.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
    "/station-parts.js": (PARTS, "text/javascript"),
}
MAX_BODY = 8192


class Request(BaseHTTPRequestHandler):
    """Keep the workstation console private to its own loopback origin."""

    def log_message(self, *args) -> None:
        """Leave the prompt undisturbed by regular status requests."""

    def _send(self, status, body, mime="application/json"):
        """Never cache controls or let a browser embed the fixture in a different page."""
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def _local(self):
        """Restrict both DNS names and cross-origin requests, even on a shared workstation."""
        host = self.headers.get("Host")
        port = self.server.server_port
        origin = self.headers.get("Origin")
        if host in (f"localhost:{port}", f"127.0.0.1:{port}") and origin in (
            None,
            "http://" + host,
        ):
            return True
        self.send_error(403)
        return False

    def do_GET(self) -> None:
        """Serve only the fixed browser assets and two station snapshots."""
        if not self._local():
            return
        paired = isinstance(self.server.view, Workspace)
        path = self.path.removeprefix("/sandfilter") if paired else self.path
        if path in ASSETS:
            name, mime = ASSETS[path]
            page = (
                planner_page(paired=paired, sand=path != self.path)
                if path == "/"
                else (WEB / name).read_bytes()
            )
            self._send(200, page, mime)
        elif path in ("/api/state", "/api/history") or self.path == "/api/inputs":
            self._ask(None)
        else:
            self.send_error(404)

    def do_POST(self) -> None:
        """Decode a small same-origin edit completely before admission."""
        if not self._local():
            return
        path = (
            self.path.removeprefix("/sandfilter")
            if isinstance(self.server.view, Workspace)
            else self.path
        )
        allowed = path == "/api/control" and self.headers.get("Origin")
        if self.path == "/api/inputs":
            allowed = self.headers.get("X-Lakeside-Clock") == "1" and "Origin" not in self.headers
        if not allowed or self.headers.get_content_type() != "application/json":
            self.send_error(403)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_BODY:
                raise ValueError
            data = self.rfile.read(length)
            payload = json.loads(data)
            if len(data) != length or not isinstance(payload, dict):
                raise ValueError
        except (ValueError, RecursionError):
            self._send(400, b'{"error":"Incomplete or invalid submission."}')
            return
        self._ask(payload)

    def _ask(self, payload):
        """Cancel requests still waiting for admission if a long console replay is underway."""
        future = Future()
        try:
            self.server.submit(self.path, payload, future)
            status, body = future.result(timeout=1 if self.path == "/api/inputs" else 4)
        except (CancelledError, Full, TimeoutError):
            future.cancel()
            status, body = (
                503,
                b'{"error":"Fixture busy. Check the current state before trying again."}',
            )
        self._send(status, body)


class LocalServer(BoundedHTTPServer):
    """Move all network reads and writes outside the station loop."""

    def __init__(self, port: int, view) -> None:
        """Wake select even when the operator paused automatic polling."""
        super().__init__(("127.0.0.1", port), Request)
        self.view = view
        self.requests = Queue(maxsize=8)
        self.fd, self.wake = os.pipe()
        self.url = f"http://localhost:{self.server_port}/"
        self.thread = Thread(target=self.serve_forever, daemon=True)
        self.thread.start()

    def submit(self, path: str, payload: dict | None, future: Future) -> None:
        """Serialize admission and the wakeup against closing the owner's pipe."""
        with self._request_lock:
            if self._closing:
                raise CancelledError
            self.requests.put_nowait((path, payload, future))
            os.write(self.wake, b"x")

    def handle(self) -> None:
        """Service one complete request, then check the station clock again."""
        os.read(self.fd, 1)
        path, payload, future = self.requests.get_nowait()
        if future.set_running_or_notify_cancel():
            status, response = self.view.request(path, payload)
            future.set_result((status, json.dumps(response, separators=(",", ":")).encode()))

    def close(self) -> None:
        """Stop accepting browser work as the console exits."""
        with self._request_lock:
            self._closing = True
        self.shutdown()
        self.thread.join()
        while True:
            try:
                _, _, future = self.requests.get_nowait()
            except Empty:
                break
            future.cancel()
        try:
            self.server_close()
        finally:
            # Closed admission makes even a late handler unable to write to these descriptors.
            os.close(self.fd)
            os.close(self.wake)
