"""Standalone HTTP limits use real loopback sockets without a monitor or live ports."""

import socket
import sys
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from targets.simulator.adapter import SimulatorServer
from targets.simulator.interactive_pair import PairedHTTPServer
from targets.simulator.web_server import handler


class StandaloneHttpTests(unittest.TestCase):
    server_type = SimulatorServer

    def setUp(self):
        """Exercise the actual standalone handler on a private ephemeral port."""
        self.server = self.server_type(("127.0.0.1", 0), handler(SimpleNamespace(c={}), "unused"))
        self.server.idle_seconds = 0.25
        self.server.request_seconds = 0.75
        self.server.max_handlers = 2
        self.clients = []
        self.thread = threading.Thread(
            target=self.server.serve_forever, kwargs={"poll_interval": 0.01}
        )
        self.failures = []
        self.errors = patch.object(self.server, "handle_error", side_effect=self.capture_error)
        self.errors.start()
        self.addCleanup(self.errors.stop)
        self.thread.start()
        self.addCleanup(self.close)

    def close(self):
        """Interrupt remaining clients before joining their network-only handlers."""
        self.server.shutdown()
        self.server.server_close()
        for client in self.clients:
            client.close()
        self.thread.join(2)
        self.wait_for_count(0)
        self.assertFalse(self.failures)

    def capture_error(self, *_):
        """Expected socket interruption must not hide an unrelated handler exception."""
        error = sys.exc_info()[1]
        if not isinstance(error, OSError):
            self.failures.append(error)

    def connect(self):
        """Leave connection ownership with the test until its cleanup runs."""
        client = socket.create_connection(self.server.server_address, timeout=2)
        self.clients.append(client)
        return client

    def wait_for_count(self, expected):
        """Observe admission rather than guessing when a request thread started or exited."""
        until = time.monotonic() + 2
        while time.monotonic() < until:
            with self.server._request_lock:
                if len(self.server._requests) == expected:
                    return
            time.sleep(0.01)
        self.fail("HTTP handlers did not reach the expected count")

    def partial_body(self):
        """Declare a valid POST size but leave the JSON body unfinished."""
        client = self.connect()
        port = self.server.server_port
        client.sendall(
            (
                f"POST /api/sms/message HTTP/1.0\r\nHost: localhost:{port}\r\n"
                "Content-Type: application/json\r\nContent-Length: 100\r\n\r\n{"
            ).encode()
        )
        return client

    def test_idle_headers_and_body_release_their_slots(self):
        """Both request-line reads and buffered body reads must have an idle deadline."""
        header = self.connect()
        header.sendall(b"GET /api/")
        body = self.partial_body()
        self.wait_for_count(2)
        self.assertEqual(header.recv(4096), b"")
        # The parser may return a bounded error before closing an incomplete body.
        while body.recv(4096):
            pass
        self.wait_for_count(0)

    def test_trickling_headers_cannot_renew_total_deadline(self):
        """Traffic arriving before the idle timeout must still expire at the total deadline."""
        client = self.connect()
        client.sendall(b"GET /")
        self.wait_for_count(1)
        stop = threading.Event()

        def trickle():
            """Keep the read active until the server closes this connection."""
            while not stop.wait(0.05):
                try:
                    client.sendall(b"x")
                except OSError:
                    return

        writer = threading.Thread(target=trickle)
        writer.start()
        try:
            self.assertEqual(client.recv(4096), b"")
            self.wait_for_count(0)
        finally:
            stop.set()
            writer.join(2)

    def test_admission_is_bounded_and_recovers(self):
        """A full server rejects another connection and accepts ordinary work after release."""
        a, b = self.partial_body(), self.partial_body()
        self.wait_for_count(2)
        rejected = self.connect()
        self.assertEqual(rejected.recv(4096), b"")
        a.close()
        b.close()
        self.wait_for_count(0)
        client = self.connect()
        client.sendall(b"GET /api/format-interval?seconds=60 HTTP/1.0\r\n\r\n")
        response = b""
        while part := client.recv(4096):
            response += part
        self.assertIn(b"200 OK", response)
        self.assertIn(b"1 min", response)

    def test_expired_application_handler_keeps_its_admission_slot(self):
        """Closing its socket cannot admit another thread while application work still runs."""
        entered, release = threading.Event(), threading.Event()
        original = self.server.RequestHandlerClass.do_GET

        def hold(request):
            """Stand in for application work after the HTTP request has been read."""
            entered.set()
            release.wait(2)
            return original(request)

        self.server.max_handlers = 1
        self.server.request_seconds = 0.1
        with patch.object(self.server.RequestHandlerClass, "do_GET", hold):
            client = self.connect()
            client.sendall(b"GET /api/format-interval?seconds=60 HTTP/1.0\r\n\r\n")
            try:
                self.assertTrue(entered.wait(1))
                self.assertEqual(client.recv(4096), b"")
                self.wait_for_count(1)
                self.assertEqual(self.connect().recv(4096), b"")
                self.server.shutdown()
                self.server.drain_seconds = 0.02
                with self.assertRaises(TimeoutError):
                    self.server.server_close()
                self.assertFalse(self.server.drained)
            finally:
                release.set()
        self.wait_for_count(0)
        self.assertTrue(self.server.drained)

    def test_close_interrupts_partial_requests(self):
        """Shutdown must not leave an idle client occupying an admission slot."""
        self.server.idle_seconds = 30
        client = self.partial_body()
        self.wait_for_count(1)
        self.server.shutdown()
        self.server.server_close()
        while client.recv(4096):
            pass
        self.wait_for_count(0)


class PairedHttpTests(StandaloneHttpTests):
    """Run the same socket and admission checks with the two-station shutdown policy."""

    server_type = PairedHTTPServer
