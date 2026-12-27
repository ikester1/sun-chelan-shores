"""Check the actual binder and its reprint section without writing to the project."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import pymupdf

from build_guides import COMPLETE, HOUSEHOLD, ROOT, reader_files


class PrintedNotebookTests(unittest.TestCase):
    def test_household_copy(self) -> None:
        """Check the loanable pages, illustrations and position of the handoff and Contacts."""
        with pymupdf.open(ROOT / "notebook" / HOUSEHOLD) as book:
            self.assertEqual(len(book), 21)
            self.assertIn("Sun Chelan Shores", book[0].get_text())
            self.assertEqual(book.get_toc()[-1], [1, "Contacts", 21])
            handoff = book[19]
            self.assertIn("Keeping our copies current", handoff.get_text())
            project = "https://github.com/ikester1/sun-chelan-shores"
            self.assertIn(project, handoff.get_text())
            self.assertIn(project, [link.get("uri") for link in handoff.get_links()])
            self.assertIn("Gate combination", book[20].get_text())
            for index in (0, 1):
                self.assertTrue(book[index].get_images())
            for index in (16, 17, 18):
                text = book[index].get_text()
                self.assertNotIn("Gate combination", text)
                self.assertNotIn("Cellular Modem Passwords", text)

    def test_homeowner_navigation(self) -> None:
        """Find the right sheet even after the private pages move to the back."""
        with (
            pymupdf.open(ROOT / "guides/hoa-system-operating-manual.pdf") as manual,
            pymupdf.open(ROOT / "notebook" / HOUSEHOLD) as home,
        ):
            self.assertEqual(len(manual.get_toc()), 15)
            self.assertIn("pages 7 and 14", " ".join(home[0].get_text().split()))
            for _, heading, number in manual.get_toc():
                self.assertIn(heading, " ".join(manual[number - 1].get_text().split()))
                destination = number + (2 if number <= 14 else 6)
                self.assertEqual(manual[number - 1].get_text(), home[destination - 1].get_text())
                self.assertIn([heading, destination], [row[1:] for row in home.get_toc()])
            for sheet in (1, 3, 4, 6, 8, 9, 10, 11, 12, 13):
                self.assertTrue(manual[sheet - 1].get_images())
            self.assertFalse(any("[[" in page.get_text() for page in home))

    def test_separate_monitor_guides(self) -> None:
        """Keep monitoring instructions and records out of household copies and reprints."""
        for path in (
            ROOT / "guides/hoa-system-operating-manual.pdf",
            ROOT / "notebook" / HOUSEHOLD,
        ):
            with pymupdf.open(path) as guide:
                text = " ".join(page.get_text() for page in guide)
                self.assertNotIn("monitor", f"{text} {guide.metadata} {guide.get_toc()}".lower())
                self.assertNotIn("Service Password", text)
        with pymupdf.open(ROOT / "guides/monitor_guide.pdf") as users:
            text = " ".join(page.get_text() for page in users)
            self.assertIn("Sun Chelan Shores", users[0].get_text())
            self.assertIn("When a Warning Arrives", users[1].get_text())
            self.assertEqual(text.count("Carrier"), 2)
            self.assertIn("When a household changes hands", text)
            self.assertNotIn("Service Credentials", text)
        with pymupdf.open(ROOT / "guides/monitor_service_guide.pdf") as service:
            text = " ".join(page.get_text() for page in service)
            self.assertIn("Helping a visiting plumber", text)
            self.assertIn("Service Credentials", text)
            self.assertIn("Service Password", text)

    def test_filter_landmarks(self) -> None:
        """Keep both orientation views and the visiting trade sheet in agreement."""
        with pymupdf.open(ROOT / "guides/hoa-system-operating-manual.pdf") as guide:
            route = " ".join(guide[7].get_text().split())
            self.assertIn("JROC’s filter", route)
            self.assertIn("Sun Chelan Shores’ filter", route)
            self.assertIn("page 13", route)
            self.assertIn("USDA and USGS", route)
            self.assertIn("The National Map", route)
            # Both route pages must show the same credited aerial, plus the second page's sketch.
            north_up = guide[7].get_image_info(hashes=True)
            hillside = guide[10].get_image_info(hashes=True)
            self.assertEqual(len(north_up), 1)
            self.assertEqual(len(hillside), 2)
            self.assertIn(north_up[0]["digest"], [photo["digest"] for photo in hillside])
            detail = " ".join(guide[10].get_text().split())
            self.assertIn("USDA and USGS", detail)
            self.assertIn("Shared trench", detail)
            self.assertEqual(len(guide[12].get_images()), 5)
            self.assertIn("uphill from the control panel", " ".join(guide[12].get_text().split()))
        with pymupdf.open(ROOT / "guides/site-orientation-and-field-guide.pdf") as field:
            self.assertIn(
                "Sun Chelan Shores’ sand filter is uphill", " ".join(field[1].get_text().split())
            )

    def test_complete_copy(self) -> None:
        """Follow the README to both PDFs and compare all sections with the originals."""
        home = ROOT / "notebook" / HOUSEHOLD
        complete = ROOT / "notebook" / COMPLETE
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for path in (home, complete):
            self.assertIn(f"(notebook/{path.name})", readme)
        with pymupdf.open(complete) as book, pymupdf.open(home) as household:
            self.assertEqual(book.metadata["title"], household.metadata["title"])
            index = book[0].get_text()
            self.assertRegex(index, r"Review copy\s+/\s+\d{4}-\d{2}-\d{2}")
            tabs = [[1, "Household", 1]]
            for page in household:
                self.assertEqual(page.get_text(), book[page.number].get_text())
            start = len(household)
            self.assertIn(f"Household 1–{start}", index)
            for label, name in (
                ("Plumbing", "plumber_hydraulic_guide.pdf"),
                ("Electrical", "electrical_controller_reference_guide.pdf"),
            ):
                with pymupdf.open(ROOT / "guides" / name) as guide:
                    tabs.append([1, label, start + 1])
                    self.assertIn(f"{label} {start + 1}–{start + len(guide)}", index)
                    self.check_trade(book, start, guide)
                    start += len(guide)
            self.assertEqual(start, len(book))
            self.assertEqual(tabs, [row for row in book.get_toc() if row[0] == 1])
            for sheet in book:
                self.assertEqual(sheet.rect, pymupdf.paper_rect("letter"))
                self.assertEqual(sheet.rotation, 0)

    def check_trade(self, book: pymupdf.Document, start: int, guide: pymupdf.Document) -> None:
        """Compare each drawing's labels and every link's destination after binding."""
        for page in guide:
            copy = book[start + page.number]
            self.assertEqual(copy.get_text().split(), page.get_text().split())
            self.assertNotIn("Cellular Modem Passwords", copy.get_text())
            before = page.get_links()
            after = copy.get_links()
            self.assertEqual(len(before), len(after))
            for source, target in zip(before, after, strict=True):
                if source["kind"] == pymupdf.LINK_GOTO:
                    self.assertEqual(target["page"], start + source["page"])
                else:
                    self.assertEqual(target["uri"], source["uri"])


class AssemblyTests(unittest.TestCase):
    def test_changed_private_pages(self) -> None:
        """A relocated form must stop assembly until someone revises the printed index."""
        from build_notebook_proof import assemble

        with TemporaryDirectory() as directory:
            home = Path(directory) / HOUSEHOLD
            complete = Path(directory) / COMPLETE
            readers, _ = reader_files()
            manual = "hoa-system-operating-manual.pdf"
            with pymupdf.open(stream=readers[manual]) as changed:
                changed.move_page(14, 6)
                readers[manual] = changed.tobytes()
            with self.assertRaisesRegex(ValueError, "Review page"):
                assemble(readers, home, complete)
            self.assertFalse(home.exists())
            self.assertFalse(complete.exists())
