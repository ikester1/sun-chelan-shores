"""Exercise the Pico HTTP loop with deterministic clock and socket behavior."""

import io
import json
import time
import unittest
from unittest.mock import Mock, patch

from fixture.targets.pico import server
from fixture.targets.pico.pages import MAX_TRANSFERS, PAGE, Pages
from tests.test_targets import Clock


HOSTS = ("fixture.local",)
CONTROL = (
    b"POST /api/control HTTP/1.1\r\nHost: fixture.local\r\nOrigin: http://fixture.local\r\n"
    b"Content-Type: application/json\r\n"
)


def request(path):
    """Request a bounded page, including any continuation of the original result."""
    return f"GET {path} HTTP/1.1\r\nHost: fixture.local\r\nX-Fixture-Page: 1\r\n\r\n".encode()


class PicoServerTests(unittest.TestCase):
    def setUp(self):
        """Run the MicroPython clock across a wrap without changing wall time."""
        self.clock = Clock()
        for method in ("ticks_ms", "ticks_diff"):
            timer = patch.object(time, method, getattr(self.clock, method), create=True)
            timer.start()
            self.addCleanup(timer.stop)
        self.app = Mock(generation="run")
        self.conn = Mock()
        self.client = server.Client(self.conn)
        self.client.pages = Pages()
        self.addCleanup(self.client.close)

    def exchange(self, raw):
        """Drain one response in short writes, stopping before the next request."""
        output = bytearray()

        def write(block):
            """Accept only part of the offered output, as a slow browser would."""
            piece = block[:73]
            output.extend(piece)
            return len(piece)

        self.conn.read.return_value = raw
        self.conn.write.side_effect = write
        for _ in range(200):
            active = self.client.service(self.app, HOSTS)
            if not active or (output and self.client.output is None):
                break
        else:
            self.fail("Response never finished")
        head, body = output.split(b"\r\n\r\n", 1)
        self.assertIn(f"Content-Length: {len(body)}".encode(), head)
        self.assertEqual(active, b"Connection: keep-alive" in head)
        return bytes(head), bytes(body)

    def test_split_control_and_paged_reply(self):
        """Apply one complete edit once, even across short reads and several replies."""
        command = {"op": "inflow", "revision": 7}
        body = json.dumps(command).encode()
        self.app.control.return_value = 200, {"result": "x" * (2 * PAGE)}
        start = CONTROL + b"X-Fixture-Page: 1\r\nContent-Length: %d\r\n\r\n" % len(body)
        for block in (None, start[:15], start[15:] + body[:4]):
            self.conn.read.return_value = block
            self.assertTrue(self.client.service(self.app, HOSTS))
            self.app.control.assert_not_called()
        head, result = self.exchange(body[4:])
        for _ in range(2):
            self.assertIn(b"200 OK", head)
            token = head.split(b"X-Fixture-Next: ")[1].split(b"\r\n")[0].decode()
            head, piece = self.exchange(request("/api/next/" + token))
            result += piece
        self.assertNotIn(b"X-Fixture-Next", head)
        self.assertEqual(json.loads(result), self.app.control.return_value[1])
        self.app.control.assert_called_once_with(command)

    def test_reject_invalid_requests_before_control(self):
        """Check host, body limits and framing without applying a rejected operation."""
        good = CONTROL + b"Content-Length: 2\r\n\r\n{}"
        for raw, code in (
            (good.replace(b"Host: fixture.local", b"Host: another.local"), 403),
            (good.replace(b"http:", b"https:"), 403),
            (good.replace(b"application/json", b"text/plain"), 403),
            (good.replace(b"Origin:", b"Other:"), 403),
            (good.replace(b"Length: 2", b"Length: 8193"), 413),
            (good.replace(b"Length: 2", b"Length: -1"), 400),
            (good.replace(b"Length: 2", b"Length: 2\r\nContent-Length: 2"), 400),
            (good.replace(b"{}", b"[}"), 400),
            (good + b"x", 400),
            (request("/api/control"), 404),
            (request("/unknown"), 404),
        ):
            with self.subTest(raw=raw):
                self.client.reset()
                head, _ = self.exchange(raw)
                self.assertTrue(head.startswith(b"HTTP/1.0 %d " % code), head)
        self.app.control.assert_not_called()

    def test_busy_downloads_do_not_consume_a_control(self):
        """Refuse an edit when the browser could not retrieve its result."""
        for _ in range(MAX_TRANSFERS):
            self.client.pages.read("run", b"x" * (PAGE + 1))
        head, _ = self.exchange(CONTROL + b"X-Fixture-Page: 1\r\nContent-Length: 2\r\n\r\n{}")
        self.assertIn(b"503 Error", head)
        self.app.control.assert_not_called()

    def test_header_limit_across_reads(self):
        """Reject overlong headers whether the last read includes the terminator or not."""
        for ending in (b"", b"\r\n\r\n"):
            with self.subTest(ending=ending):
                self.client.reset()
                self.conn.read.return_value = b"x" * 1024
                for _ in range(4):
                    self.assertTrue(self.client.service(self.app, HOSTS))
                    self.assertIsNone(self.client.output)
                head, _ = self.exchange(b"x" + ending)
                self.assertIn(b"413 Error", head)
        self.app.control.assert_not_called()

    def test_history_and_download_selection(self):
        """Keep an experiment export distinct from the station history and saved plan."""
        self.app.first_record = None
        self.assertEqual(server.response(self.app, "/api/experiment", None)[0], 404)
        self.app.first_record = 5
        self.app.export.side_effect = [iter([b"experiment"]), iter([b"station"])]
        for path, expected in (("/api/experiment", b"experiment"), ("/api/export", b"station")):
            status, _, stream = server.response(self.app, path, None)
            self.assertEqual((status, b"".join(stream)), (200, expected))
        self.assertEqual(self.app.export.call_args_list[0].kwargs, {"experiment": True})
        self.assertEqual(self.app.export.call_args_list[1].kwargs, {})
        self.app.history.return_value = {"records": ["x" * PAGE]}
        head, body = self.exchange(b"GET /api/history HTTP/1.1\r\nHost: fixture.local\r\n\r\n")
        self.assertIn(b"200 OK", head)
        self.assertEqual(json.loads(body), self.app.history.return_value)
        self.app.count, self.app.events = 2, ["one", "two"]
        self.app.journal.summary.return_value = {"damaged": False}
        events = json.loads(server.response(self.app, "/api/events", None)[2])
        self.assertEqual(events["events"], self.app.events)
        with patch.object(server, "read", return_value={"flow": "normal"}) as read:
            self.assertEqual(
                json.loads(server.response(self.app, "/api/last", None)[2]), {"flow": "normal"}
            )
            read.assert_called_once_with("last.json")

    def test_listener_closed_if_bind_fails(self):
        """A failed bind must free the socket before the next Wi-Fi reconnect."""
        with (
            patch.object(server.socket, "socket") as socket,
            patch.object(server.socket, "getaddrinfo", return_value=[("local",)]),
        ):
            socket.return_value.bind.side_effect = OSError("address unavailable")
            with self.assertRaises(OSError):
                server.Server("127.0.0.1", 0, HOSTS)
            socket.return_value.close.assert_called_once()

    def test_complete_asset_download(self):
        """Yield a full chunk and its short tail, then close at end of file."""
        source = io.BytesIO(b"a" * 2048 + b"tail")
        with patch("builtins.open", return_value=source) as opened:
            status, mime, chunks = server.response(self.app, "/app.js", None)
            self.assertEqual((status, mime), (200, "text/javascript"))
            self.assertEqual(list(chunks), [b"a" * 2048, b"tail"])
            opened.assert_called_once_with("web/app.js", "rb")
        self.assertTrue(source.closed)

    def test_stream_closes_on_timeout(self):
        """A stalled reader must release the open asset even across timer wrap."""
        source = io.BytesIO(b"x" * 4100)
        self.app.tank.name = "sandfilter"
        with patch("builtins.open", return_value=source) as opened:
            self.conn.read.return_value = request("/")
            self.assertTrue(self.client.service(self.app, HOSTS))
            self.conn.write.side_effect = len
            self.client.service(self.app, HOSTS)
            self.conn.write.side_effect = None
            self.conn.write.return_value = None
            self.assertTrue(self.client.service(self.app, HOSTS))
            opened.assert_called_once_with("web/sand.html", "rb")
            self.assertEqual(source.tell(), 2048)
            self.clock.wait(5001)
            self.assertFalse(self.client.service(self.app, HOSTS))
            self.client.close()
            self.assertTrue(source.closed)

    def test_server_drops_disconnected_client_and_keeps_other_reader(self):
        """Accept one connection per pass and release the listener and unfinished pages."""
        with (
            patch.object(server.socket, "socket") as socket,
            patch.object(server.socket, "getaddrinfo", return_value=[("local",)]),
            patch.object(server.select, "poll") as poll,
        ):
            listener = socket.return_value
            poll.return_value.poll.return_value = [1]
            other = Mock()
            listener.accept.side_effect = [(self.conn, None), (other, None)]
            self.conn.read.side_effect = [None, b""]
            other.read.return_value = request("/api/state")
            self.app.snapshot.return_value = {"plan": {}, "data": "x" * PAGE}
            service = server.Server("127.0.0.1", 0, HOSTS)
            try:
                service.service(self.app)
                self.assertEqual(len(service.clients), 1)
                service.service(self.app)
                self.conn.close.assert_called_once()
                self.assertEqual([c.conn for c in service.clients], [other])
                self.assertTrue(service.pages.pending)
            finally:
                service.close()
            other.close.assert_called_once()
            listener.close.assert_called_once()
            self.assertFalse(service.pages.pending)
