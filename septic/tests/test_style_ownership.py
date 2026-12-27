"""Audience/style guidance and PDF appearance values keep their single owners."""

import tempfile
import unittest
from pathlib import Path

from tools.check_style_ownership import check, copies, literals, owner_runs


class StyleOwnershipTests(unittest.TestCase):
    # The current project must have no copied guidance or typed-in PDF style values.
    def test_project_has_no_copies(self):
        self.assertEqual(check(), [])

    # A copied rule is caught despite changed punctuation, capitals and Markdown.
    def test_copied_rule_is_reported_with_its_line(self):
        runs = owner_runs()
        text = "Intro.\n\n**Keep printed guides self-contained.** Put common and *frequent* responsibilities before infrequent tasks."
        problems = copies(text, runs, "notes.md")
        self.assertEqual(len(problems), 1)
        self.assertIn("notes.md:3:", problems[0])

    # Ordinary text that shares only short phrases with the owners is allowed.
    def test_short_shared_phrases_are_allowed(self):
        self.assertEqual(
            copies("Limit water use until the plumber confirms normal use.", owner_runs(), "x.md"),
            [],
        )

    # Builders must read colors, sizes, margins and padding from the settings file.
    def test_typed_in_pdf_values_are_reported(self):
        for line in (
            "INK = colors.HexColor('#19343F')",
            "STYLES['body'].fontSize = 10",
            "ParagraphStyle('x', fontName='Guide', leading=12)",
            "doc(topMargin=40)",
            "('TOPPADDING', (0, 0), (-1, -1), 3)",
            '<font name="Guide-Mono" size="9">',
        ):
            self.assertTrue(literals(line, "builder.py"), line)
        for line in (
            "('TOPPADDING', (0, 0), (-1, -1), CELL_TOP_BOTTOM)",
            "canvas.setFont('Guide-Bold', 13)",
            "# fontSize = 10 is set in pdf-style.ini",
        ):
            self.assertFalse(literals(line, "builder.py"), line)

    # Dated verification records may quote guidance; current documents may not.
    def test_history_is_skipped_but_current_documents_are_checked(self):
        rule = "Keep printed guides self-contained. Put common and frequent responsibilities before infrequent tasks."
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "docs/verification").mkdir(parents=True)
            (root / "style_guide.md").write_text(rule)
            (root / "docs/verification/old.md").write_text(rule)
            (root / "notes.md").write_text(rule)
            problems = check(root)
        self.assertEqual(len(problems), 1)
        self.assertTrue(problems[0].startswith("notes.md:1:"))


if __name__ == "__main__":
    unittest.main()
