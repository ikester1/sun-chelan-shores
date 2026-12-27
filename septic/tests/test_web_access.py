"""Service-session emulation, protected native probes and safe PDF selection."""

import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from core.web_pages import guide_document
from targets.simulator.service_access import ServiceAccess
from targets.advantech.adapter import cgi


class WebAccessTests(unittest.TestCase):
    # Cookies cannot cross station ports, survive a reboot or remain valid after expiry.
    def test_station_bound_sessions(self):
        access = ServiceAccess()
        owner = object()
        with patch("targets.simulator.service_access.time.monotonic", return_value=100):
            cookie = access.sign_in(9101, owner)
            self.assertTrue(access.signed_in(cookie, 9101, owner))
            self.assertFalse(access.signed_in(cookie, 9102, owner))
        with patch("targets.simulator.service_access.time.monotonic", return_value=1900):
            self.assertFalse(access.signed_in(cookie, 9101, owner))
        cookie = access.sign_in(9101, owner)
        self.assertFalse(access.signed_in(cookie, 9101, object()))
        self.assertFalse(access.signed_in("invalid", 9101, None))
        for _ in range(30):
            access.sign_in(9101, owner)
        self.assertEqual(len(access.sessions), 16)

    # The native probe trusts only vendor identity and the exact commissioned public origin.
    def test_native_probe_identity_and_cors(self):
        for user, origin, expected in [
            ("root", "http://192.168.1.1:8080", True),
            ("guest", "http://192.168.1.1:8080", False),
            ("root", "http://elsewhere:8080", None),
        ]:
            env = {
                "QUERY_STRING": "access=check",
                "REMOTE_USER": user,
                "SERVER_ADDR": "192.168.1.1",
                "HTTP_ORIGIN": origin,
            }
            output = io.StringIO()
            with (
                patch.dict("os.environ", env, clear=True),
                contextlib.redirect_stdout(output),
                patch("core.administration.request") as request,
            ):
                cgi({"admin_users": ["root"]}, "unused")
                request.assert_not_called()
            body = output.getvalue()
            if expected is None:
                self.assertIn("403 Forbidden", body)
                self.assertNotIn("Access-Control-Allow-Origin:", body)
            else:
                self.assertIn("Access-Control-Allow-Origin: http://192.168.1.1:8080", body)
                self.assertEqual(json.loads(body.split("\n\n")[1])["signed_in"], expected)
                self.assertNotIn("root", body)

    # Resolve only allowlisted filenames, preferring approved published copies in a checkout.
    def test_guide_inputs_and_preference(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "septic"
            published = root.parent / "guides"
            published.mkdir(parents=True)
            candidate = root / "build/guides"
            candidate.mkdir(parents=True)
            approved = published / "monitor_guide.pdf"
            approved.write_bytes(b"%PDF-approved")
            (candidate / approved.name).write_bytes(b"%PDF-candidate")
            service = published / "monitor_service_guide.pdf"
            service.write_bytes(b"%PDF-service")
            (candidate / service.name).write_bytes(b"%PDF-service-candidate")
            self.assertEqual(guide_document(root, "administrator"), approved)
            self.assertEqual(guide_document(root, "installer"), service)
            for invalid in ("../../secret", "monitor_guide.pdf", None):
                with self.assertRaises(ValueError):
                    guide_document(root, invalid)
            with self.assertRaises(FileNotFoundError):
                guide_document(root, "guest")

    # Public and protected download routes return attachments; status refresh stays read-only.
    def test_native_downloads_and_status_route(self):
        from types import SimpleNamespace
        from targets.advantech.local_wifi import start_listener

        with tempfile.TemporaryDirectory() as folder:
            document = Path(folder) / "monitor_guide.pdf"
            document.write_bytes(b"%PDF-fixture")
            fake = SimpleNamespace(timeout=0, server_close=lambda: None)
            with (
                patch("targets.advantech.local_wifi.HTTPServer", return_value=fake) as server,
                patch("targets.advantech.local_wifi.Thread"),
            ):
                close = start_listener({}, "192.168.1.1")
            handler = server.call_args.args[1]

            class Connection:
                # Feed one same-origin request without binding a production address.
                def __init__(self, path, method="GET"):
                    self.raw = (
                        method
                        + " "
                        + path
                        + " HTTP/1.1\r\nHost: 192.168.1.1:8080\r\nOrigin: http://192.168.1.1:8080\r\nContent-Length: 2\r\n\r\n{}"
                    ).encode()
                    self.output = b""

                # Present request bytes to the standard HTTP handler.
                def makefile(self, *args):
                    return io.BytesIO(self.raw)

                # Fake sockets require no wall-clock timeout.
                def settimeout(self, value):
                    pass

                # Preserve headers and body for attachment checks.
                def sendall(self, body):
                    self.output += body

            for filename, key in (
                ("monitor_guide.pdf", "administrator"),
                ("monitor_service_guide.pdf", "installer"),
            ):
                connection = Connection("/guides/" + filename)
                with patch(
                    "targets.advantech.local_wifi.guide_document", return_value=document
                ) as resolve:
                    handler(connection, ("192.168.1.10", 1111), fake)
                    self.assertEqual(resolve.call_args.args[1], key)
                self.assertIn(b"Content-Disposition: attachment;", connection.output)
                self.assertTrue(connection.output.endswith(b"%PDF-fixture"))
            connection = Connection("/api/status", "POST")
            with patch(
                "targets.advantech.local_wifi.request", return_value={"checking": True}
            ) as request:
                handler(connection, ("192.168.1.10", 1111), fake)
                request.assert_called_once_with({}, "visitor_status")
            close()
            output = io.BytesIO()
            text = io.TextIOWrapper(output, encoding="utf8", write_through=True)
            with (
                patch.dict(
                    "os.environ",
                    {
                        "REMOTE_USER": "root",
                        "QUERY_STRING": "guide=installer",
                        "REQUEST_METHOD": "GET",
                    },
                    clear=True,
                ),
                patch("core.web_pages.guide_document", return_value=document),
                contextlib.redirect_stdout(text),
            ):
                cgi({"admin_users": ["root"]}, "unused")
            body = output.getvalue()
            text.detach()
            self.assertIn(b"Content-Disposition: attachment;", body)
            self.assertTrue(body.endswith(b"%PDF-fixture"))

    # Retired pages cannot render even through the shared native template path.
    def test_float_test_pages_retired(self):
        from core.web_pages import render_page

        visitor = render_page("core/web/visitor.html")
        service = render_page("core/web/administration.html")
        self.assertNotIn("Live Panel Readings", visitor)
        self.assertNotIn('id="float-tree"', visitor)
        self.assertNotIn('id="input-rows"', service)
        self.assertNotIn('id="test-inputs"', service)
        self.assertNotIn("Pending wiring test procedure", service)
        self.assertNotIn('id="wiring-handover-note"', service)

    # Only vendor-authenticated CGI can turn a service token into a downloadable ZIP.
    def test_native_retired_backup_route_is_unavailable(self):
        for user in ("guest", "root"):
            output = io.StringIO()
            with (
                patch.dict(
                    "os.environ",
                    {
                        "REMOTE_USER": user,
                        "QUERY_STRING": "backup=download",
                        "REQUEST_METHOD": "GET",
                    },
                    clear=True,
                ),
                patch("core.administration.request") as request,
                contextlib.redirect_stdout(output),
            ):
                cgi({"admin_users": ["root"]}, "unused")
            request.assert_not_called()
            self.assertIn(
                "403 Forbidden" if user == "guest" else "400 Bad Request", output.getvalue()
            )
