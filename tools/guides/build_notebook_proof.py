"""Make the household section and the complete loose-leaf notebook from checked guides."""

from datetime import date
from io import BytesIO
from pathlib import Path
import re
import sys

import pymupdf
from reportlab.platypus import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "septic"))
from tools.build_homeowner_guide import SETTINGS, WIDTH, footer, page_template, page_numbers, parse

TITLE = "Sun Chelan Shores  /  Homeowner notebook  /  Review copy"


def make_inserts(target: Path, edition: str, tabs: str, manual: pymupdf.Document) -> None:
    """Use the HOA styles and the two illustrations from the project introduction."""
    text = (ROOT / "notebook/inserts.md").read_text(encoding="utf-8")
    pages = {title: page for _, title, page in manual.get_toc()}
    text = page_numbers(text, pages)
    if text.count("[[BINDER_TABS]]") != 1:
        raise ValueError("The index needs one [[BINDER_TABS]] line for the PDF page ranges.")
    text = text.replace("[[BINDER_TABS]]", tabs)
    intro, route, water, diagram, after = re.split(r"^!\[.*?\]\((.*?)\)$", text, flags=re.M)
    if (
        route != "../septic/docs/images/septic-system-overview.png"
        or diagram != "../docs/introduction/freshwater.svg"
    ):
        raise ValueError("Review both notebook illustrations before changing their sources.")
    before = intro + "[[SYSTEM_IMAGE]]" + water
    with pymupdf.open(ROOT / "docs/introduction/freshwater.svg") as drawing:
        picture = drawing[0].get_pixmap(dpi=160)
    well = Image(BytesIO(picture.tobytes()), WIDTH, WIDTH * picture.height / picture.width)
    layout = page_template(target, title=f"{TITLE}  /  {edition}", author="Sun Chelan Shores HOA")
    layout.build(parse(before) + [well] + parse(after), onFirstPage=footer, onLaterPages=footer)


def check_pages(document: pymupdf.Document, headings: dict[int, str]) -> None:
    """Stop for editorial review if pagination changes the index or the private section."""
    if len(document) != max(headings):
        raise ValueError("Page count changed. Review the notebook order and the printed index.")
    for number, heading in headings.items():
        if heading not in document[number - 1].get_text():
            raise ValueError(f"Review page {number}. Expected {heading!r}.")


def add_household(
    book: pymupdf.Document,
    inserts: Path,
    manual: pymupdf.Document,
    guest: pymupdf.Document,
    site: pymupdf.Document,
) -> None:
    """Keep the HOA handoff and Contacts together after the pages an owner can lend."""
    with pymupdf.open(inserts) as front:
        check_pages(
            front,
            {
                1: "Our water and septic systems",
                2: "Our shared well",
                3: "Keeping our copies current",
            },
        )
        check_pages(
            manual,
            {
                2: "When the High-Water Alarm Sounds",
                3: "If Tap Water Stops Unexpectedly",
                7: "Everyday Care",
                14: "Annual Service",
                15: "Gate combination",
            },
        )
        check_pages(guest, {1: "Septic Alarm or No Tap Water?"})
        check_pages(site, {2: "Equipment and Panel Quick Reference"})
        # Insert the Contacts sheet after the HOA handoff.
        private_start = len(manual) - 1
        book.insert_pdf(front, to_page=1)
        book.insert_pdf(manual, to_page=private_start - 1)
        guest_page = len(book) + 1
        book.insert_pdf(guest)
        site_page = len(book) + 1
        book.insert_pdf(site)
        handoff_page = len(book) + 1
        book.insert_pdf(front, from_page=2)
        book.insert_pdf(manual, from_page=private_start)
        titles = manual.get_toc()
        book.set_toc(
            [
                [1, "Where to turn", 1],
                [1, "Our shared well", 2],
                [1, "HOA Septic System Guide", 3],
                *[[2, title, page + 2] for _, title, page in titles[1:private_start]],
                [1, "Guest handout", guest_page],
                [1, "Site Orientation and Field Guide", site_page],
                [1, "Keeping our copies current", handoff_page],
                [1, "Contacts", handoff_page + 1],
            ]
        )


def add_trade(book: pymupdf.Document, guide: pymupdf.Document) -> None:
    """Fit drawings with the top toward the rings. Keep vector detail and working links."""
    start = len(book)
    letter = book[0].rect
    margin = SETTINGS.number("page", "left_margin")
    for page in guide:
        sheet = book.new_page(width=letter.width, height=letter.height)
        area = pymupdf.Rect(letter)
        landscape = page.rect.width > page.rect.height
        if landscape:
            area.x0 = margin
            area.x1 -= SETTINGS.number("page", "right_margin") / 2
        else:
            # Panel photo captions sit closer to the punch edge than the guide text.
            left = min((block[0] for block in page.get_text("blocks")), default=0)
            area.x0 = max(0, margin - left)
        if page.get_links() and (area != letter or page.rect != letter):
            raise ValueError(f"Review link positions on resized trade page {page.number + 1}.")
        sheet.show_pdf_page(area, guide, page.number, rotate=90 if landscape else 0)

    # show_pdf_page keeps the artwork, but annotations must be copied separately.
    # Wait until every destination page exists before restoring cross-references.
    for page in guide:
        for link in page.get_links():
            if link["kind"] == pymupdf.LINK_GOTO:
                if not 0 <= link["page"] < len(guide):
                    raise ValueError("Trade guide has a missing link destination.")
                link["page"] += start
            elif link["kind"] != pymupdf.LINK_URI:
                raise ValueError("Review the new trade guide link type.")
            book[start + page.number].insert_link(link)


def assemble(readers: dict[str, bytes], household: Path, complete: Path) -> None:
    """Write both editions together so their first pages and dates always agree."""
    edition = date.today().isoformat()
    with (
        pymupdf.open(stream=readers["hoa-system-operating-manual.pdf"]) as manual,
        pymupdf.open(stream=readers["guest-handout.pdf"]) as guest,
        pymupdf.open(stream=readers["site-orientation-and-field-guide.pdf"]) as site,
        pymupdf.open(stream=readers["plumber_hydraulic_guide.pdf"]) as plumbing,
        pymupdf.open(stream=readers["electrical_controller_reference_guide.pdf"]) as electrical,
        pymupdf.open() as book,
    ):
        # The three new sheets have fixed headings checked by add_household.
        home_end = 3 + len(manual) + len(guest) + len(site)
        plumbing_end = home_end + len(plumbing)
        total = plumbing_end + len(electrical)
        tabs = (
            f"**PDF pages**  ·  Household 1–{home_end}  ·  "
            f"Plumbing {home_end + 1}–{plumbing_end}  ·  Electrical {plumbing_end + 1}–{total}"
        )
        inserts = household.with_name("inserts.pdf")
        make_inserts(inserts, edition, tabs, manual)
        add_household(book, inserts, manual, guest, site)
        book.set_metadata({"title": f"{TITLE}  /  {edition}", "author": "Sun Chelan Shores HOA"})
        book.save(household, deflate=True, garbage=4)

        contents = [[1, "Household", 1]]
        contents.extend([level + 1, title, page] for level, title, page in book.get_toc())
        for label, guide in (("Plumbing", plumbing), ("Electrical", electrical)):
            offset = len(book)
            contents.append([1, label, offset + 1])
            contents.extend(
                [level + 1, title, page + offset] for level, title, page in guide.get_toc()
            )
            add_trade(book, guide)
        if len(book) != total or any(page.rect != pymupdf.paper_rect("letter") for page in book):
            raise ValueError("Check the printed index and Letter paper size before distribution.")
        book.set_toc(contents, collapse=1)
        book.save(complete, deflate=True, garbage=4)


if __name__ == "__main__":
    # Retain the original preview command for maintainers reviewing the inserts alone.
    from build_guides import BUILD, COMPLETE, HOUSEHOLD, reader_files

    output = BUILD / "preview/notebook"
    output.mkdir(parents=True, exist_ok=True)
    guides, _ = reader_files()
    assemble(guides, output / HOUSEHOLD, output / COMPLETE)
    print(output / COMPLETE)
