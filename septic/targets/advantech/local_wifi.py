"""Serve the station visitor page on the commissioned router LAN address."""

import io
import ipaddress
import socket
import time
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Event, Lock, Thread
from typing import TYPE_CHECKING, Callable, Optional, Union

if TYPE_CHECKING:
    from _typeshed import WriteableBuffer

from core.administration import request
from core.web_pages import VISITOR_ACTIONS, guide_document, guide_name, render_page


IDLE_SECONDS = 2
HEADER_SECONDS = 10


class _TimedInput(io.RawIOBase):
    """Enforce one header deadline even if a browser trickles bytes into a buffered line."""

    def __init__(
        self, raw: Union[io.RawIOBase, io.BufferedIOBase], connection: socket.socket
    ) -> None:
        """Keep the socket's idle timeout as a second, shorter limit."""
        self.raw = raw
        self.connection = connection
        self.deadline = time.monotonic() + HEADER_SECONDS

    def readable(self) -> bool:
        """Allow BufferedReader to parse the request line and headers."""
        return True

    def readinto(self, buffer: "WriteableBuffer") -> Optional[int]:
        """Check elapsed time on each underlying receive, including within a single line."""
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Visitor request headers timed out")
        self.connection.settimeout(min(IDLE_SECONDS, remaining))
        return self.raw.readinto(buffer)

    def close(self) -> None:
        """Release the stream reference before HTTPServer closes the socket."""
        self.raw.close()
        super().close()


class _VisitorConnection:
    """Coordinate the single visitor worker with the thread that requests shutdown."""

    def __init__(self) -> None:
        """Protect admission and ownership with one lock, held only across short updates."""
        self.stopped = Event()
        self.lock = Lock()
        self.active: Optional[socket.socket] = None

    def serve(self, connection: socket.socket, handle: Callable[[], None]) -> None:
        """Publish the socket before blocking and reject requests racing with shutdown."""
        with self.lock:
            if self.stopped.is_set():
                return
            self.active = connection
        try:
            handle()
        except ConnectionError:
            pass  # Peer disconnect or the listener's shutdown interrupt.
        finally:
            with self.lock:
                self.active = None

    def stop(self) -> None:
        """Wake a blocked read without taking over socket cleanup from the worker."""
        with self.lock:
            self.stopped.set()
            if self.active is not None:
                try:
                    self.active.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass  # The client may already have disconnected.


def _visitor_network(address: str) -> tuple[ipaddress.IPv4Address, ipaddress.IPv4Network]:
    """Restrict the visitor service to the configured private station subnet."""
    lan = ipaddress.IPv4Address(address)
    subnet = ipaddress.IPv4Network(f"{lan}/24", strict=False)
    if subnet.network_address not in ipaddress.IPv4Network("192.168.0.0/16"):
        raise ValueError("Local Wi-Fi requires a 192.168.x.x LAN address")
    return lan, subnet


def start_listener(config, address, run_worker=None):
    """Start the visitor page; run_worker reports an unexpected loop exit as a monitor failure."""
    lan, subnet = _visitor_network(address)
    from core.local_access import MONITOR_PORT

    port = MONITOR_PORT
    host = f"{lan}:{port}"
    page = render_page(Path(__file__).resolve().parents[2] / "core/web/visitor.html").encode(
        "utf-8"
    )

    visitor = _VisitorConnection()

    class Handler(BaseHTTPRequestHandler):
        timeout = IDLE_SECONDS
        rbufsize = 0

        def handle(self) -> None:
            """Bound the entire header read, including a trickled request line."""
            self.rfile = io.BufferedReader(_TimedInput(self.rfile, self.connection))
            visitor.serve(self.connection, super().handle)

        def log_message(self, format, *args):
            pass

        def reply(self, code, body, content_type="application/json", filename=None):
            self.connection.settimeout(self.timeout)
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            if filename:
                self.send_header("Content-Disposition", 'attachment; filename="' + filename + '"')
            self.end_headers()
            self.wfile.write(body)

        def permitted(self):
            return (
                self.headers.get("Host") == host
                and ipaddress.IPv4Address(self.client_address[0]) in subnet
            )

        def dispatch(self, action):
            try:
                payload = request(config, action)
            except (OSError, ValueError):
                self.reply(503, b'{"error":"Monitor readings are unavailable."}')
            else:
                self.reply(200, json.dumps(payload).encode())

        def do_GET(self):
            if not self.permitted():
                self.reply(403, b"{}")
            elif self.path == "/":
                self.reply(200, page, "text/html; charset=utf-8")
            elif self.path.startswith("/guides/"):
                try:
                    document = guide_document(
                        Path(__file__).resolve().parents[2], guide_name(self.path)
                    )
                    self.reply(200, document.read_bytes(), "application/pdf", document.name)
                except (OSError, ValueError):
                    self.reply(404, b"{}")
            elif self.path == "/api/visitor":
                self.dispatch("visitor_state")
            else:
                self.reply(404, b"{}")

        def do_POST(self):
            if (
                not self.permitted()
                or self.path not in VISITOR_ACTIONS
                or self.headers.get("Origin") != f"http://{host}"
                or self.headers.get("Content-Length") != "2"
            ):
                self.reply(403, b"{}")
                return
            self.dispatch(VISITOR_ACTIONS[self.path])

    server = HTTPServer((str(lan), port), Handler)
    server.timeout = 0.2

    def serve():
        while not visitor.stopped.is_set():
            server.handle_request()

    target, args = (serve, ()) if run_worker is None else (run_worker, ("local-wifi", serve))
    try:
        thread = Thread(target=target, args=args, name="local-wifi", daemon=True)
        thread.start()
    except BaseException:
        server.server_close()
        raise

    def close(timeout=3):
        # A slow browser must not hold up monitor shutdown.
        visitor.stop()
        thread.join(timeout)
        server.server_close()
        return not thread.is_alive()

    return close
