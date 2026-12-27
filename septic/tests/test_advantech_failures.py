"""Target adapter failures without modem access, real texts, or live files."""

import contextlib
import io
import os
import tempfile
import unittest
from unittest.mock import patch
from targets.advantech.adapter import Transport, receive_hook, system_observations, cgi, read_inputs


class AdvantechFailureTests(unittest.TestCase):
    # Reject invalid command configuration before attempting a subprocess.
    def test_sender_validation_and_native_command_failure(self):
        for command in ([], "sms", [123]):
            with (
                self.subTest(command=command),
                patch("core.system_information.command_output") as execute,
            ):
                with self.assertRaises(ValueError):
                    Transport({"commissioning_enabled": True, "sms_command": command}).send(
                        "2065550101", "x", 0
                    )
                execute.assert_not_called()
        with patch("core.system_information.command_output", side_effect=TimeoutError("deadline")):
            with self.assertRaises(TimeoutError):
                Transport({"commissioning_enabled": True}).send("2065550101", "x", 0)
        with patch(
            "core.system_information.command_output",
            return_value={"exit_code": 2, "output": "SIM unavailable"},
        ):
            with self.assertRaisesRegex(RuntimeError, "SIM unavailable"):
                Transport({"commissioning_enabled": True}).send("2065550101", "x", 0)

    # Unsupported acquisition cannot silently return simulated or healthy readings.
    def test_unsupported_acquisition_and_bad_receive_hook(self):
        with self.assertRaises(ValueError):
            read_inputs({})
        for args in ([], ["0"], ["yes", "2065550101"], ["0", "invalid"]):
            with self.subTest(args=args), patch("core.administration.request") as request:
                with self.assertRaises(ValueError):
                    receive_hook({}, args)
                request.assert_not_called()

    # Unavailable vendor commands remain explicitly unknown and preserve other observations.
    def test_status_command_failure_is_unknown(self):
        for error in (
            OSError("missing utility"),
            TimeoutError("deadline"),
            ValueError("bad output"),
        ):
            with (
                self.subTest(error=str(error)),
                patch("core.system_information.command_output", side_effect=error),
            ):
                result = system_observations({}, {"ram": {"available_bytes": 100}})
                self.assertIsNone(result["cellular"]["registered"])
                self.assertEqual(result["ram"]["available_bytes"], 100)
                self.assertTrue(all("error" in r for r in result["device_details"].values()))

    # Distinguish denied/searching, unknown formatting and valid temperature/status responses.
    def test_native_status_parsing_matrix(self):
        for status, expected in (
            ("registration denied", False),
            ("searching", False),
            ("unexpected", None),
            ("roaming", True),
        ):
            # Return per-mode firmware output, never create or change a data session.
            def output(command, timeout, status=status):
                return {
                    "exit_code": 0,
                    "output": {
                        "mobile": "Registration: " + status + "\nOperator: Test",
                        "sys": "Internal temperature: 42.5 C",
                        "module": "SIM status: Ready",
                    }[command[1]],
                }

            with (
                self.subTest(status=status),
                patch("core.system_information.command_output", side_effect=output),
            ):
                result = system_observations({}, {})
                self.assertIs(result["cellular"]["registered"], expected)
                self.assertEqual(result["temperature_c"], 42.5)
                self.assertEqual(result["sim_state"], "Ready")
        with patch(
            "core.system_information.command_output",
            return_value={"exit_code": 1, "output": "Unavailable"},
        ):
            self.assertIsNone(system_observations({}, {})["cellular"]["registered"])

    # Browser errors are readable, and unauthorized requests never reach monitor IPC.
    def test_cgi_authentication_and_request_validation(self):
        cases = [
            ({"REMOTE_USER": "guest"}, "403 Forbidden"),
            (
                {
                    "REMOTE_USER": "root",
                    "QUERY_STRING": "api",
                    "REQUEST_METHOD": "POST",
                    "CONTENT_TYPE": "text/plain",
                },
                "400 Bad Request",
            ),
            (
                {
                    "REMOTE_USER": "root",
                    "QUERY_STRING": "api",
                    "REQUEST_METHOD": "POST",
                    "CONTENT_TYPE": "application/json",
                    "CONTENT_LENGTH": "0",
                },
                "400 Bad Request",
            ),
        ]
        for env, expected in cases:
            out = io.StringIO()
            with (
                self.subTest(env=env),
                patch.dict(os.environ, env, clear=True),
                patch("core.administration.request") as request,
                contextlib.redirect_stdout(out),
            ):
                cgi({}, "/unused")
                self.assertIn(expected, out.getvalue())
                request.assert_not_called()

    # Invoke CGI with an in-memory request and a fixed token, never firmware authentication.
    def invoke_cgi(self, action=None, data=None, body=None, method="POST"):
        import json
        from types import SimpleNamespace

        payload = (
            body
            if body is not None
            else {"token": "test-token", "action": action, "data": data or {}}
        )
        encoded = json.dumps(payload).encode()
        env = {
            "REMOTE_USER": "root",
            "QUERY_STRING": "api",
            "REQUEST_METHOD": method,
            "CONTENT_TYPE": "application/json",
            "CONTENT_LENGTH": str(len(encoded)),
        }
        out = io.StringIO()
        with (
            patch.dict(os.environ, env, clear=True),
            patch("sys.stdin", SimpleNamespace(buffer=io.BytesIO(encoded))),
            patch("core.administration.token", return_value="test-token"),
            contextlib.redirect_stdout(out),
        ):
            cgi({}, "/unused-config")
        return out.getvalue()

    # Expired tokens and invalid lifecycle requests never execute commands.
    def test_cgi_rejects_token_and_lifecycle_mistakes(self):
        with (
            patch("targets.advantech.adapter.subprocess.run") as run,
            patch("core.administration.request") as request,
        ):
            self.assertIn("403 Forbidden", self.invoke_cgi(body={"token": "wrong"}))
            self.assertIn("400 Bad Request", self.invoke_cgi("lifecycle", {"operation": "reboot"}))
            run.assert_not_called()
            request.assert_not_called()

    # A lifecycle command has bounded execution and reports failure instead of claiming success.
    def test_cgi_lifecycle_failure_and_timeout(self):
        from types import SimpleNamespace
        import subprocess
        from core.service_control import LIFECYCLE_REQUEST_SECONDS

        with patch(
            "targets.advantech.adapter.subprocess.run",
            return_value=SimpleNamespace(returncode=1, stdout="failure", stderr="detail"),
        ) as run:
            response = self.invoke_cgi("lifecycle", {"operation": "restart"})
            self.assertIn('"passed": false', response)
            self.assertEqual(run.call_args.kwargs["timeout"], LIFECYCLE_REQUEST_SECONDS)
        with patch(
            "targets.advantech.adapter.subprocess.run",
            side_effect=subprocess.TimeoutExpired("init", LIFECYCLE_REQUEST_SECONDS),
        ):
            self.assertIn("400 Bad Request", self.invoke_cgi("lifecycle", {"operation": "stop"}))

    # Read live input snapshots when running and use the real acquisition entry only when stopped.
    def test_cgi_hardware_read_fallback_and_direct_checks(self):
        with patch(
            "core.administration.request",
            return_value={
                "inputs": {"high_water": False},
                "quality": "good",
                "last_acquisition": {"ok": True},
            },
        ):
            self.assertIn('"quality": "good"', self.invoke_cgi("hardware_read"))
        with (
            patch("core.administration.request", side_effect=OSError("stopped")),
            patch(
                "core.monitor_service.read_once",
                return_value={"ok": False, "error": "reader timeout"},
            ) as read,
        ):
            self.assertIn("temporarily unavailable", self.invoke_cgi("hardware_read"))
            read.assert_not_called()
        with (
            patch("core.administration.request", side_effect=FileNotFoundError("absent")),
            patch("core.service_requests.offline_owner", return_value=contextlib.nullcontext(True)),
            patch(
                "core.monitor_service.read_once",
                return_value={"ok": False, "error": "reader timeout"},
            ) as read,
        ):
            self.assertIn("reader timeout", self.invoke_cgi("hardware_read"))
            read.assert_called_once_with({})
        with patch(
            "core.diagnostics.preflight", return_value={"passed": False, "checks": []}
        ) as checks:
            self.assertIn('"passed": false', self.invoke_cgi("preflight"))
            checks.assert_called_once_with({})
        with patch("core.diagnostics.run_units", return_value={"passed": True}) as units:
            self.assertIn('"passed": true', self.invoke_cgi("unit_tests"))
            units.assert_called_once()

    # CGI carries a real action/data request through the IPC boundary.
    def test_cgi_runtime_passthrough(self):
        with patch("core.administration.request", return_value={"handled": True}) as request:
            self.assertIn('"handled": true', self.invoke_cgi("pair_command", {"message": "PAIR"}))
            self.assertEqual(request.call_args.args[1], "pair_command")

    # Native sends long texts intact through the vendor utility without custom phone splitting.
    def test_native_pdu_command_and_prerequisite_guidance(self):
        from targets.advantech.adapter import Transport
        from core.diagnostics import preflight

        message = "Long message " * 100
        with patch(
            "core.system_information.command_output", return_value={"exit_code": 0, "output": ""}
        ) as call:
            Transport({"commissioning_enabled": True}).send("2065550101", message, 0)
            self.assertEqual(
                call.call_args.args[0], ["/opt/pduSMS/bin/pduSMS", "+12065550101", message]
            )
        from core.configuration import load

        with tempfile.TemporaryDirectory(dir="/dev/shm") as folder:
            config = load("targets/advantech/config.json")
            config.update(
                sms_command=["/missing/pduSMS"],
                volatile_directory=folder,
                subscriptions_file=folder + "/phones",
                counter_snapshot_directory=folder + "/totals",
            )
            result = preflight(config)
        check = next(r for r in result["checks"] if "pduSMS" in r["requirement"])
        self.assertFalse(check["passed"])
        self.assertIn("v3", check["resolution"])
