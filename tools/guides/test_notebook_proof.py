"""Check the actual binder and its reprint section without writing to the project."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import pymupdf

from build_guides import COMPLETE, HOUSEHOLD, ROOT, reader_files


class PrintedNotebookTests(unittest.TestCase):
    def test_household_copy(self) -> None:
        """The pencil directory immediately follows the calendar in both print runs."""
        for name, count in ((HOUSEHOLD, 31), (COMPLETE, 75)):
            with self.subTest(name=name), pymupdf.open(ROOT / "notebook" / name) as book:
                self.assertEqual(len(book), count)
                self.assertIn("Sun Chelan Shores", book[0].get_text())
                self.assertIn("Annual service calendar", book[2].get_text())
                self.assertIn([2, "Contacts", 4], book.get_toc())
                contacts = " ".join(book[3].get_text().split())
                self.assertNotIn("Date checked", contacts)
                for item in (
                    "Plumber (both systems)",
                    "Septic pumping service",
                    "Electrician",
                    "Well specialist",
                    "Sand filter property owner",
                    "JROC",
                    "Gate combination for the sand filter access road",
                    "HOA water contact",
                    "Certified lab",
                    "Chelan-Douglas Health District",
                    "State drinking water office",
                ):
                    self.assertIn(item, contacts)
                self.assertEqual(contacts.count("Alternate"), 3)
                self.assertEqual(
                    [p.number + 1 for p in book if "Gate combination" in p.get_text()], [4]
                )
                updates = book[4]
                self.assertIn("Keeping our copies current", updates.get_text())
                self.assertNotIn("Keep passwords", updates.get_text())
                project = "https://github.com/ikester1/sun-chelan-shores"
                self.assertIn(project, updates.get_text())
                self.assertIn(project, [link.get("uri") for link in updates.get_links()])
                for index in (0, 6, 10):
                    self.assertTrue(book[index].get_images())

    def test_section_covers(self) -> None:
        """Each printed marker and PDF shortcut should open the same section."""
        sections = {
            2: "Annual responsibilities",
            6: "Freshwater",
            12: "Septic system",
            27: "Guests",
            29: "Field guide",
            32: "Plumbing",
            47: "Electrical",
        }
        for name in (HOUSEHOLD, COMPLETE):
            with pymupdf.open(ROOT / "notebook" / name) as book:
                index = " ".join(book[0].get_text().split())
                self.assertIn("Calendar 3 · Contacts 4 · Notebook updates 5", index)
                self.assertIn("Alarm 14 · No water 15 · Care 19 · Inspection 20", index)
                destinations = {link["page"] + 1 for link in book[0].get_links()}
                self.assertTrue({2, 3, 4, 5, 8, 14, 15}.issubset(destinations))
                self.assertTrue(all(1 <= page <= len(book) for page in destinations))
                for number, (page, title) in enumerate(sections.items(), 1):
                    self.assertIn(f"{number:02} {title}", index)
                    if page > len(book):
                        continue
                    cover = " ".join(book[page - 1].get_text().split())
                    self.assertIn(f"SECTION {number:02} / 07", cover)
                    self.assertIn(title, cover)
                    self.assertIn([1, title, page], book.get_toc())
                    self.assertIn(page, destinations)
                self.assertIn("Septic Alarm or No Tap Water?", book[27].get_text())
                self.assertIn("Site Orientation and Field Guide", book[29].get_text())

    def test_annual_responsibilities(self) -> None:
        """A new maintainer can open the overview from the banner without hunting in the index."""
        for name in (HOUSEHOLD, COMPLETE):
            with self.subTest(name=name), pymupdf.open(ROOT / "notebook" / name) as book:
                index = book[0]
                entry = "HOA maintainer · Start with Annual responsibilities on page 2"
                self.assertIn(entry, " ".join(index.get_text().split()))
                links = {
                    index.get_textbox(link["from"]): link["page"] + 1 for link in index.get_links()
                }
                self.assertEqual(links[entry], 2)
                self.assertEqual(links["Calendar"], 3)
                self.assertEqual(links["Contacts"], 4)
                self.assertEqual(links["Notebook updates"], 5)
                overview = " ".join(book[1].get_text().split())
                for duty in (
                    "our usual plumber",
                    "both pumping stations",
                    "sand beds",
                    "collect the samples",
                    "certified lab",
                    "Memorial Day meeting",
                    "both lab results",
                    "repairs or repeat tests",
                ):
                    self.assertIn(duty, overview)
                self.assertIn("PDF pages 2–5", overview)

    def test_service_calendar(self) -> None:
        """Check the recurring jobs, lab order and location of the directory."""
        with pymupdf.open(ROOT / "notebook" / HOUSEHOLD) as home:
            title = "Annual service calendar"
            self.assertIn([2, title, 3], home.get_toc())
            schedule = " ".join(home[2].get_text().split())
            for item in (
                title,
                "Well service",
                "Septic inspection",
                "total coliform with E. coli",
                "nitrate as nitrogen",
                "05106J",
                "service contacts",
                "4 weeks before",
                "2 weeks before",
            ):
                self.assertIn(item, schedule)
            self.assertEqual(
                [page.number + 1 for page in home if "Memorial Day" in page.get_text()], [2, 3]
            )

    def test_freshwater(self) -> None:
        """Follow the printed index and bookmarks to the well, service and safety sheets."""
        with pymupdf.open(ROOT / "notebook" / HOUSEHOLD) as home:
            index = " ".join(home[0].get_text().split())
            self.assertIn("page 8", index)
            self.assertIn([1, "Freshwater", 6], home.get_toc())
            for page, title in enumerate(
                (
                    "Our shared well",
                    "If water may be unsafe",
                    "Testing our drinking water",
                    "Collecting and delivering samples",
                    "Inside our well",
                ),
                start=7,
            ):
                self.assertIn([2, title, page], home.get_toc())
                self.assertIn(title, home[page - 1].get_text())
            self.assertIn("Well service", home[6].get_text())
            self.assertIn("388794", home[10].get_text())
            self.assertIn("ABX 125", home[10].get_text())
            for sheet in (7, 8, 9):
                self.assertIn("05106J", home[sheet].get_text())
            self.assertIn("five lots", home[6].get_text())
            self.assertIn("30 hours", " ".join(home[9].get_text().split()))
            self.assertIn("24 hours", " ".join(home[7].get_text().split()))
            urls = {link.get("uri") for page in (7, 8, 9) for link in home[page].get_links()}
            self.assertIn("https://apps.ecology.wa.gov/laboratorysearch/", urls)
            self.assertIn("https://app.leg.wa.gov/wac/default.aspx?cite=246-291-360", urls)
            field = " ".join(home[-1].get_text().split())
            self.assertIn("""Finished depth 54' 6" (1995 log)""", field)
            self.assertIn("""Reported depth 54' 9" (site notes)""", field)

    def test_sampling_tap(self) -> None:
        """Print the shared sampling plan and leave the house number for pencil entry."""
        for name in (HOUSEHOLD, COMPLETE):
            with self.subTest(name=name), pymupdf.open(ROOT / "notebook" / name) as book:
                self.assertNotIn("identify safe, accessible taps", book[2].get_text())
                sheet = book[9]
                text = " ".join(sheet.get_text().split())
                self.assertRegex(text, r"Utility room sink · House number _+ Draw ")
                self.assertIn("both samples from the cold tap", text)
                self.assertIn("separate lab bottles", text)
                self.assertIn("no water treatment", text)
                self.assertIn("Run cold water only", text)
                self.assertIn("With the same cold tap still running", text)
                self.assertNotIn("check with the Chelan-Douglas Health District", text)
                links = {link.get("uri") for link in sheet.get_links()}
                for publication in ("331-225", "331-222"):
                    self.assertIn(
                        f"https://doh.wa.gov/sites/default/files/2026-10/{publication}.pdf", links
                    )

    def test_homeowner_navigation(self) -> None:
        """Preserve the fourteen septic sheets and substitute the shared form only in the binder."""
        with (
            pymupdf.open(ROOT / "guides/hoa-system-operating-manual.pdf") as manual,
            pymupdf.open(ROOT / "notebook" / HOUSEHOLD) as home,
        ):
            self.assertEqual(len(manual.get_toc()), 15)
            self.assertEqual(manual.get_toc()[-1], [1, "Contacts", 15])
            self.assertIn("Gate combination", manual[-1].get_text())
            self.assertIn("Gate combination", home[3].get_text())
            for _, heading, number in manual.get_toc()[:-1]:
                self.assertIn(heading, " ".join(manual[number - 1].get_text().split()))
                destination = number + 12
                self.assertEqual(manual[number - 1].get_text(), home[destination - 1].get_text())
                self.assertIn([heading, destination], [row[1:] for row in home.get_toc()])
            for sheet in (1, 3, 4, 6, 9, 10, 11, 12, 13, 14):
                self.assertTrue(manual[sheet - 1].get_images())
            self.assertFalse(any("[[" in page.get_text() for page in home))

    def test_alarm_instructions(self) -> None:
        """Find the response beside the panel photo and in the standalone guest copy."""
        with pymupdf.open(ROOT / "guides/hoa-system-operating-manual.pdf") as manual:
            panel = " ".join(manual[3].get_text().split())
            self.assertIn("Call the plumber if amber stays on for 10 minutes", panel)
            self.assertIn("keeps returning during light use", panel)
            alarm = " ".join(manual[1].get_text().split())
            self.assertIn("Stop all water use", alarm)
            self.assertIn("Call the plumber", alarm)
        with pymupdf.open(ROOT / "guides/guest-handout.pdf") as guest:
            instructions = " ".join(guest[0].get_text().split())
            self.assertIn("Stop all water use", instructions)
            self.assertIn("Backup Contact", instructions)
            self.assertIn("Do not try to restart the well pump", instructions)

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
            self.assertIn("Septic Monitor Guide", users[0].get_text())
            self.assertIn("Using the monitor", users[1].get_text())
            self.assertIn("When a Warning Arrives", users[2].get_text())
            self.assertIn("Lift Station", users[1].get_text())
            self.assertNotIn("both stations", users[1].get_text())
            self.assertEqual(text.count("Carrier"), 2)
            self.assertIn("When a household changes hands", text)
            self.assertNotIn("Service Credentials", text)
        with pymupdf.open(ROOT / "guides/monitor_service_guide.pdf") as service:
            text = " ".join(page.get_text() for page in service)
            self.assertIn("Helping a visiting plumber", text)
            self.assertIn("Service Credentials", text)
            self.assertIn("Service Password", text)

    def test_optional_section_is_self_contained(self) -> None:
        """Core instructions work without a monitoring tab or service records."""
        for name in (COMPLETE, "guest-handout.pdf", "site-orientation-and-field-guide.pdf"):
            folder = "notebook" if name == COMPLETE else "guides"
            with self.subTest(name=name), pymupdf.open(ROOT / folder / name) as book:
                text = " ".join(" ".join(page.get_text().split()) for page in book)
                self.assertNotRegex(
                    text, r"Monitor (?:User |Test Fixture |Installation & Service )?Guide"
                )
                self.assertNotIn("Service Password", text)

    def test_monitor_binder_navigation(self) -> None:
        """Check printed landmarks and the transition from one monitor to a pair."""
        for name, first, second in (
            ("monitor_guide.pdf", "Using Wi-Fi at the Equipment", "Adding Sand Filter Monitoring"),
            (
                "monitor_service_guide.pdf",
                "Verify the first installation",
                "Add the Sand Filter monitor",
            ),
        ):
            with self.subTest(name=name), pymupdf.open(ROOT / "guides" / name) as guide:
                pages = {title: page for level, title, page in guide.get_toc() if level == 1}
                self.assertLess(pages[first], pages[second])
                picture = (
                    "Using Wi-Fi at the Equipment"
                    if name == "monitor_guide.pdf"
                    else "Set up Lift Station"
                )
                self.assertTrue(guide[pages[picture] - 1].get_images())
                for title, number in pages.items():
                    self.assertIn(title, " ".join(guide[number - 1].get_text().split()))
                for page in guide:
                    self.assertNotIn("[[", page.get_text())
                    self.assertNotIn(r"\n", page.get_text())

    def test_filter_landmarks(self) -> None:
        """Keep both orientation views and the visiting trade sheet in agreement."""
        with pymupdf.open(ROOT / "guides/hoa-system-operating-manual.pdf") as guide:
            route = " ".join(guide[8].get_text().split())
            self.assertIn("JROC’s filter", route)
            self.assertIn("Sun Chelan Shores’ filter", route)
            self.assertIn("Visiting the Sand Beds", guide[9].get_text())
            self.assertIn("USDA and USGS", route)
            self.assertIn("The National Map", route)
            # Both route pages must show the same credited aerial, plus the second page's sketch.
            north_up = guide[8].get_image_info(hashes=True)
            hillside = guide[12].get_image_info(hashes=True)
            self.assertEqual(len(north_up), 1)
            self.assertEqual(len(hillside), 2)
            self.assertIn(north_up[0]["digest"], [photo["digest"] for photo in hillside])
            detail = " ".join(guide[12].get_text().split())
            self.assertIn("USDA and USGS", detail)
            self.assertIn("Shared trench", detail)
            self.assertEqual(len(guide[9].get_images()), 5)
            self.assertIn("uphill from the control panel", " ".join(guide[9].get_text().split()))
        with pymupdf.open(ROOT / "guides/site-orientation-and-field-guide.pdf") as field:
            self.assertIn(
                "Sun Chelan Shores’ sand filter is uphill",
                " ".join(field[1].get_text().split()),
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
            sections = [row for row in household.get_toc() if row[0] == 1]
            for page in household:
                self.assertEqual(page.get_text(), book[page.number].get_text())
            start = len(household)
            self.assertIn(f"Household 1–{start}", index)
            for label, name in (
                ("Plumbing", "plumber_hydraulic_guide.pdf"),
                ("Electrical", "electrical_controller_reference_guide.pdf"),
            ):
                with pymupdf.open(ROOT / "guides" / name) as guide:
                    sections.append([1, label, start + 1])
                    self.assertIn(f"{label} {start + 1}–{start + 1 + len(guide)}", index)
                    start += 1  # Skip the divider, which belongs only to the binder.
                    self.check_trade(book, start, guide)
                    start += len(guide)
            self.assertEqual(start, len(book))
            self.assertEqual(sections, [row for row in book.get_toc() if row[0] == 1])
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
    def test_changed_standalone_contacts(self) -> None:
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
