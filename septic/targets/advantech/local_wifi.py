"""Serve the station visitor page on the commissioned router LAN address."""

import ipaddress
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Event, Thread

from core.administration import request
from core.web_pages import VISITOR_ACTIONS, guide_document, guide_name, render_page


def start_listener(config, address, run_worker=None):
    """Start the visitor page; run_worker reports an unexpected loop exit as a monitor failure."""
    lan = ipaddress.IPv4Address(address)
    subnet = ipaddress.IPv4Network(f"{lan}/24", strict=False)
    if subnet.network_address not in ipaddress.IPv4Network("192.168.0.0/16"):
        raise ValueError("Local Wi-Fi requires a 192.168.x.x LAN address")
    from core.local_access import MONITOR_PORT

    port = MONITOR_PORT
    host = f"{lan}:{port}"
    page = render_page(Path(__file__).resolve().parents[2] / "core/web/visitor.html").encode(
        "utf-8"
    )

    class Handler(BaseHTTPRequestHandler):
        timeout = 2

        def log_message(self, format, *args):
            pass

        def reply(self, code, body, content_type="application/json", filename=None):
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
    server.timeout = 0.5
    stopped = Event()

    def serve():
        while not stopped.is_set():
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
        stopped.set()
        server.server_close()
        thread.join(timeout)
        return not thread.is_alive()

    return close
