"""Exercise the document renderer with its optional documented build dependencies."""

import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

AVAILABLE = all(importlib.util.find_spec(name) is not None for name in ("reportlab", "pymupdf"))


@unittest.skipUnless(AVAILABLE, "Requires the documented PDF-build environment")
class HoaLayoutTests(unittest.TestCase):
    # A renamed editable guide must carry its title through PDF metadata and footers.
    def test_source_title_controls_metadata_and_footer(self):
        from tools import build_homeowner_guide as b
        import pymupdf

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "hoa-system-operating-manual.md"
            source.write_text("# HOA Test Title\n\nShort body.\n")
            with (
                patch.object(b, "SOURCES", root),
                patch.object(b, "OUT", root),
                patch.object(b, "PREVIEW", root),
            ):
                b.build("hoa-system-operating-manual", "Superseded title")
            with pymupdf.open(root / "hoa-system-operating-manual.pdf") as pdf:
                self.assertEqual(pdf.metadata["title"], "HOA Test Title")
                self.assertNotIn("Superseded title", pdf[0].get_text())

    # Editorial comments stay invisible and a procedure begins and ends on one page.
    def test_procedure_and_major_heading_stay_with_content(self):
        from tools import build_homeowner_guide as b
        import pymupdf

        source = "# Title\n\n" + ("Introductory line. " * 12 + "\n\n") * 16
        source += "<!-- BEGIN PROTECTED SECTION -->\n# Service\n\n## Procedure\n\n"
        source += "\n".join(
            str(i) + ". Step " + str(i) + " " + ("instruction " * 12) for i in range(1, 5)
        )
        source += "\n\n<!-- END PROTECTED SECTION -->\n"
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "hoa-system-operating-manual.md").write_text(source)
            with (
                patch.object(b, "SOURCES", root),
                patch.object(b, "OUT", root),
                patch.object(b, "PREVIEW", root),
            ):
                b.build("hoa-system-operating-manual", "Title")
            with pymupdf.open(root / "hoa-system-operating-manual.pdf") as pdf:
                self.assertGreaterEqual(len(pdf), 2)
                texts = [p.get_text() for p in pdf]
                step_page = next(text for text in texts if "Step 1" in text)
                self.assertIn("Step 4", step_page)
                self.assertIn("Service", step_page)
                self.assertNotIn("PROTECTED", "".join(texts))
