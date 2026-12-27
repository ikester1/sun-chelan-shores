"""Known documentation contradictions fail without PDFs, hardware or real SMS."""

import importlib.util
import json
from pathlib import Path
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch
from tools.check_guide_contracts import ROOT, MAP, check, impacted, require
from tools.guide_examples import sms_examples


class GuideContractTests(unittest.TestCase):
    # Verify all current mapped headings, source inputs and executable examples exist.
    def test_current_guides_match_targeted_contracts(self):
        self.assertEqual(check(), [])

    # Check each diagnostic independently in a single pass through the guide inventory.
    def test_monitor_guide_contradictions(self):
        name = "docs/sources/notebook/monitor.txt"
        source = (ROOT / name).read_text()
        changes = [
            (
                "use the result if a progress notice arrives afterward",
                "use the progress notice instead",
                "request-progress-guidance",
            ),
            (
                "## Checking the System",
                "## Checking the System\n\na healthy STATUS simply says everything looks normal.",
                "status-overview-not-bare-reassurance",
            ),
            (
                "## Getting Started",
                "## Getting Started\n\nThe check-in uses the same report as requested STATUS.",
                "weekly-update-brief",
            ),
            ("Weekly updates start ON", "Weekly updates start OFF", "start OFF"),
            ("10 AM", "8 AM", "8 AM"),
            (
                "first administrator must be appointed on site",
                "first administrator can be appointed by text",
                "service-only-first-admin",
            ),
            ("`UPDATES OFF`", "`STATUS OFF`", "retired routine-update syntax"),
            ("`REMOVE Morgan`", "`UNSUBSCRIBE MaryAnnSmith`", "separate-admin-removal"),
        ]
        for before, after, _ in changes:
            self.assertIn(before, source)
            source = source.replace(before, after)
        errors = "\n".join(check({name: source + "\n[[SMS:REMOVED EXAMPLE]]\n"}))
        self.assertIn("missing executable message example", errors)
        for _, _, expected in changes:
            with self.subTest(rule=expected):
                self.assertIn(expected, errors)

    # Each escaped claim must trip the rule for its own section.
    def test_reintroduced_stale_claims_are_rejected(self):
        name = "docs/sources/software-maintainer-reference.md"
        text = (ROOT / name).read_text()
        for heading, claim in [
            (
                "Subscription Authority",
                "Link-only trouble appears in ordinary information responses rather than generating pushed notices.",
            ),
            ("User-Facing Contracts", "Administrative actions include permissions and pairing."),
            ("Architecture and Reset", "Backend startup selects Seasonal / All Seasons."),
        ]:
            text = text.replace("## " + heading, "## " + heading + "\n\n" + claim, 1)
        errors = "\n".join(check({name: text}))
        for rule in (
            "current-partner-notice-policy",
            "service-only-pairing",
            "current-simulator-startup",
        ):
            self.assertIn(rule, errors)

    # Mapped headings still anchor factual review.
    def test_broken_mapped_heading_is_rejected(self):
        name = "docs/sources/notebook/monitor.txt"
        source = (
            (ROOT / name).read_text().replace("## Getting Started\n", "## Changed Heading\n", 1)
        )
        self.assertIn("Missing heading: Getting Started", "\n".join(check({name: source})))

    # A formatter change propagates into guide examples instead of leaving copied text behind.
    def test_examples_use_current_monitor_formatters(self):
        sms_examples.cache_clear()
        self.addCleanup(sms_examples.cache_clear)
        with patch("core.sms_text.partner_outage_message", return_value="NEW WARNING"):
            self.assertEqual(
                sms_examples()["PARTNER LOST"], "Sun Chelan Shores - Sand Filter\nNEW WARNING"
            )
        sms_examples.cache_clear()
        data = sms_examples()
        self.assertIn("Morgan", data["SUBSCRIBE"])
        self.assertIn("(206) 555-0101", data["ADMIN GRANT"])
        self.assertIn("November 3", data["PLUMBER SCHEDULE"])
        self.assertTrue(data["PING FAILURE"].endswith("0 of 1 checks passed."))
        from core.homeowner_status import HIGH_RECOVERING

        self.assertEqual(
            data["HIGH WATER RECOVERING"], "Sun Chelan Shores - Lift Station\n" + HIGH_RECOVERING
        )
        from core.sms_text import LAG_CLEARED

        self.assertEqual(data["LAG CLEARED"], "Sun Chelan Shores - Lift Station\n" + LAG_CLEARED)

    # The published example's source models an unanswered request before the background outage flag.
    def test_status_partial_example_cannot_claim_the_link_is_working(self):
        text = sms_examples()["STATUS PARTIAL"]
        self.assertIn("No reply to this STATUS request.", text)
        self.assertIn("Last successful contact: 1 hour ago.", text)
        self.assertIn("You can text STATUS directly to Sand Filter at (206) 555-0102.", text)
        self.assertNotIn("working", text)
        self.assertNotIn("readings are available.", text)

    # The starting-point example must describe only the installed Lakeside monitor.
    def test_standalone_and_paired_examples_are_distinct(self):
        data = sms_examples()
        self.assertEqual(
            data["STATUS STANDALONE"],
            "Sun Chelan Shores - Lift Station\nNORMAL\n  Everything looks good.",
        )
        self.assertNotIn("Link working", data["STATUS STANDALONE"])
        self.assertNotIn("Pump 1 last ran", data["STATUS STANDALONE"])
        self.assertEqual(
            data["STATUS NORMAL"],
            "Sun Chelan Shores Septic System\nNORMAL\n  Everything looks good at both stations.",
        )
        self.assertEqual(
            data["WEEKLY NORMAL"],
            "Sun Chelan Shores Weekly Update\nNORMAL\n  Everything looks good at both stations.",
        )
        self.assertTrue(
            data["PUMP MAINTENANCE LAKESIDE"].startswith("Sun Chelan Shores - Lift Station\n")
        )

    # A changed partner implementation selects both homeowner and maintainer explanations.
    def test_impact_scope_covers_guide_sources_and_implementation(self):
        selected = impacted(["core/station_link.py"])
        paths = {g["path"] for topic in selected for g in topic["guides"]}
        self.assertIn("docs/sources/notebook/monitor.txt", paths)
        self.assertIn("docs/sources/notebook/monitor_service.txt", paths)
        self.assertIn("docs/sources/software-maintainer-reference.md", paths)
        plan = json.loads(MAP.read_text())
        for name in plan["guide_sources"]:
            self.assertTrue(impacted([name]), name)
        for path in ("../style_guide.md", "../tools/guides/build_guides.py"):
            self.assertEqual(len(impacted([path])), len(plan["topics"]))

    def test_monitor_editorial_revisions_pass_contract_checks(self):
        name = "docs/sources/notebook/monitor.txt"
        source = (ROOT / name).read_text()
        source = source.replace(
            "To subscribe (join the list of people who receive automatic messages)",
            "To join the automatic message list (subscribe)",
        )
        source = source.replace(
            "save both numbers as separate contacts", "keep both numbers as separate contacts"
        )
        source = source.replace("REMOVE Morgan", "REMOVE Riley")
        self.assertEqual(check({name: source}), [])

    # Approved-requirement edits must flag guide review.
    def test_enrollment_policy_and_requirements_trigger_review(self):
        for path in [
            "docs/requirements/requirements.md",
            "docs/decisions/decisions.md",
            "docs/architecture.md",
            "docs/deployment.md",
            "PARTS.md",
        ]:
            self.assertTrue(
                any(
                    g["path"].endswith("monitor.txt") for t in impacted([path]) for g in t["guides"]
                )
            )

    # The shared build gate must stop rather than merely print an inconsistency.
    def test_build_gate(self):
        with patch("tools.check_guide_contracts.check", return_value=["known contradiction"]):
            with self.assertRaisesRegex(ValueError, "known contradiction"):
                require()

    # Infrastructure guide checks must remain independent of the optional monitoring software.
    def test_system_only_checks_do_not_import_or_execute_monitor_code(self):
        with patch(
            "tools.guide_examples.sms_examples", side_effect=AssertionError("monitor code imported")
        ):
            self.assertEqual(check(system_only=True), [])

    # Current authority records must not quietly reinstate superseded installation rules.
    def test_stale_requirements_and_decisions_are_rejected(self):
        requirements = "docs/requirements/requirements.md"
        decisions = "docs/decisions/decisions.md"
        changes = {
            requirements: (ROOT / requirements)
            .read_text()
            .replace("authenticated local web service access", "SMS-only setup"),
            decisions: (ROOT / decisions).read_text().replace("local Wi-Fi", "Ethernet Setup"),
        }
        errors = "\n".join(check(changes))
        self.assertIn("requirements-reject-sms-pairing", errors)
        self.assertIn("decisions-match-current-startup", errors)

    # A failed factual check must prevent an actual package from being created.
    def test_packaging_rejects_before_writing_archive(self):
        from tools.package import build

        with (
            TemporaryDirectory() as folder,
            patch("tools.check_guide_contracts.check", return_value=["injected contradiction"]),
        ):
            output = Path(folder) / "monitor.tgz"
            with self.assertRaisesRegex(ValueError, "injected contradiction"):
                build(output, "advantech")
            self.assertFalse(output.exists())

    # A failed contract must prevent any guide build or file replacement.
    def test_guide_build_rejects_before_rendering(self):
        path = ROOT.parent / "tools/guides/build_guides.py"
        if not path.is_file():
            self.skipTest("Requires infrastructure checkout")
        spec = importlib.util.spec_from_file_location("guide_build_gate", path)
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        with (
            patch("tools.check_guide_contracts.check", return_value=["injected contradiction"]),
            patch("sys.argv", ["build_guides.py"]),
            patch.object(builder, "build") as build,
        ):
            with self.assertRaisesRegex(ValueError, "injected contradiction"):
                builder.main()
            build.assert_not_called()

    # Windows text conversion never changes a source hash or weakens byte-exact artifact checks.
    def test_guide_fingerprints_distinguish_sources_from_exact_artifacts(self):
        from tools.guide_fingerprints import (
            file_checksum,
            schematic_receipt_checksum,
            source_checksum,
        )

        with TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "monitor.txt"
            schematic = root / "controller.kicad_sch"
            pdf = root / "published.pdf"
            receipt = root / "build" / "receipt.json"
            receipt.parent.mkdir()
            for path in (source, schematic, pdf, receipt):
                path.write_bytes(b"first line\nsecond line\n")
            first = source_checksum(source)
            exact = {path: file_checksum(path) for path in (source, schematic, pdf, receipt)}
            for path in exact:
                path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
            self.assertEqual(source_checksum(source), first)
            self.assertEqual(schematic_receipt_checksum(root, "monitor.txt"), first)
            for path in (schematic, pdf, receipt):
                with self.subTest(path=path.name):
                    digest = schematic_receipt_checksum(root, path.relative_to(root).as_posix())
                    self.assertEqual(digest, file_checksum(path))
                    self.assertNotEqual(digest, exact[path])
            source.write_bytes(b"changed content\r\n")
            self.assertNotEqual(source_checksum(source), first)

    # Requirement edits invalidate the Monitor builder fingerprint without replacing PDFs.
    def test_monitor_builder_fingerprints_current_policy(self):
        path = ROOT.parent / "tools/guides/build_guides.py"
        if not path.is_file():
            self.skipTest("Requires infrastructure checkout")
        spec = importlib.util.spec_from_file_location("builder_policy_inputs", path)
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        before = builder.fingerprints()
        for name in builder.MONITOR_GUIDES:
            self.assertTrue(set(builder.MONITOR_POLICY) <= set(before[name]))
        actual = builder.source_checksum
        with patch.object(
            builder,
            "source_checksum",
            side_effect=lambda p: (
                "changed requirement"
                if p == ROOT / "docs/requirements/requirements.md"
                else actual(p)
            ),
        ):
            after = builder.fingerprints()
        for name in before:
            if name in builder.MONITOR_GUIDES:
                self.assertNotEqual(before[name], after[name])
            else:
                self.assertEqual(before[name], after[name])

    # Windows LibreOffice run from WSL receives Windows paths, including its fresh profile.
    def test_shared_writer_paths_match_the_writer_program(self):
        import os

        path = ROOT.parent / "tools/guides/build_guides.py"
        if not path.is_file():
            self.skipTest("Requires infrastructure checkout")
        spec = importlib.util.spec_from_file_location("builder_writer_paths", path)
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        stage = ROOT / "build"
        with patch.object(builder.subprocess, "check_output") as translate:
            self.assertEqual(
                builder.writer_paths("soffice", stage), (stage, (stage / "profile").as_uri())
            )
            translate.assert_not_called()
        if os.name == "nt":
            self.skipTest("WSL path translation applies to Linux checkouts")
        with patch.object(
            builder.subprocess, "check_output", return_value="\\\\wsl.localhost\\Ubuntu\\stage\n"
        ) as translate:
            folder, profile = builder.writer_paths(
                "/mnt/c/Program Files/LibreOffice/program/soffice.exe", Path("/stage")
            )
        translate.assert_called_once_with(["wslpath", "-w", "/stage"], text=True)
        self.assertEqual(str(folder / "guide.odt"), "\\\\wsl.localhost\\Ubuntu\\stage\\guide.odt")
        self.assertEqual(profile, "file://wsl.localhost/Ubuntu/stage/profile")

    # Installer checksum checks must work in embedded Python without the document toolchain.
    def test_builder_fingerprints_need_only_standard_library(self):
        import subprocess
        import sys

        if not (ROOT.parent / "tools/guides/build_guides.py").is_file():
            self.skipTest("Requires infrastructure checkout")
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                "-S",
                "-c",
                "import runpy; p=runpy.run_path('tools/guides/build_guides.py'); assert len(p['fingerprints']())==6",
            ],
            cwd=ROOT.parent,
            text=True,
            capture_output=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
