"""Assemble the printed notebook with its cover sheets, index and one contact directory."""

from datetime import date
from io import BytesIO
from pathlib import Path
import re
import sys

import pymupdf
from reportlab.lib.colors import Color, HexColor, white
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Flowable, Image, PageBreak, Paragraph, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "septic"))
from tools.build_homeowner_guide import (
    GRAY,
    INK,
    LIGHT,
    RULE,
    SETTINGS,
    STYLES,
    WIDTH,
    columns,
    footer,
    markup,
    page_template,
    page_numbers,
    parse,
)

TITLE = "Sun Chelan Shores  /  Homeowner notebook  /  Review copy"
INDEX = "Homeowner notebook"
ANNUAL = "Annual responsibilities"
SECTIONS = (
    ANNUAL,
    "Freshwater",
    "Septic system",
    "Guests",
    "Field guide",
    "Plumbing",
    "Electrical",
)
ACCENTS = ("#155B60", "#176895", "#277356", "#915037", "#784C75", "#355587", "#925511")
FRONT = (ANNUAL, "Annual service calendar", "Contacts", "Keeping our copies current")
FRESHWATER = (
    "Our shared well",
    "If water may be unsafe",
    "Testing our drinking water",
    "Collecting and delivering samples",
    "Inside our well",
)
# After the index and the first two sections, each cover precedes a separate guide.
INSERT_HEADINGS = (INDEX, *FRONT, "Freshwater", *FRESHWATER, *SECTIONS[2:])
DRAWINGS = (
    "septic/docs/images/septic-system-overview.png",
    "docs/introduction/freshwater.svg",
    "freshwater/well-section.svg",
)


def section_ranges(
    manual: int, guest: int, site: int, plumbing: int, electrical: int
) -> dict[str, range]:
    """Use one-based PDF page ranges for the index, cover labels and clickable destinations."""
    # Replace the standalone septic directory with the shared form in the front section.
    sizes = (
        len(FRONT),
        1 + len(FRESHWATER),
        manual,
        1 + guest,
        1 + site,
        1 + plumbing,
        1 + electrical,
    )
    start = 2  # The index is a separate sheet ahead of the numbered sections.
    spans = {}
    for section, count in zip(SECTIONS, sizes, strict=True):
        spans[section] = range(start, start + count)
        start += count
    return spans


def tint(ink: Color, amount: float) -> Color:
    """Mix a section color with paper white for the successive ridges on each cover."""
    return Color(*(1 - (1 - part) * amount for part in ink.rgb()))


RIDGES = (
    (
        0.24,
        [
            (0, 170),
            (72, 140),
            (151, 167),
            (211, 134),
            (265, 142),
            (323, 113),
            (378, 135),
            (445, 119),
            (516, 153),
        ],
    ),
    (
        0.47,
        [
            (0, 184),
            (50, 167),
            (94, 147),
            (141, 138),
            (228, 103),
            (308, 87),
            (395, 112),
            (469, 155),
            (516, 180),
        ],
    ),
    (
        0.69,
        [
            (0, 139),
            (52, 128),
            (99, 107),
            (184, 98),
            (251, 76),
            (351, 80),
            (410, 98),
            (516, 136),
        ],
    ),
    (
        1,
        [
            (0, 108),
            (68, 92),
            (89, 82),
            (132, 77),
            (165, 63),
            (294, 59),
            (393, 72),
            (445, 92),
            (516, 102),
        ],
    ),
)


def lake_scene(canvas: Canvas, ink: Color) -> None:
    """Draw a decorative lake landscape in vectors, independent of the site maps."""
    canvas.saveState()
    canvas.scale(WIDTH / 516, WIDTH / 516)
    canvas.setFillColor(tint(ink, 0.07))
    canvas.rect(0, 0, 516, 255, stroke=0, fill=1)
    canvas.setFillColor(HexColor("#F1BE73"))
    canvas.circle(359, 174, 36, fill=1, stroke=0)
    for shade, points in RIDGES:
        path = canvas.beginPath()
        path.moveTo(0, 38)
        for x, y in points:
            path.lineTo(x, y)
        path.lineTo(516, 38)
        path.close()
        canvas.setFillColor(tint(ink, shade))
        canvas.drawPath(path, stroke=0, fill=1)
    canvas.setFillColor(tint(ink, 0.37))
    canvas.rect(0, 0, 516, 65, stroke=0, fill=1)
    # Two low promontories and the sun's broken reflection on the lake.
    canvas.setFillColor(ink)
    for x, scale in ((0, 1), (516, -1)):
        canvas.saveState()
        canvas.translate(x, 0)
        canvas.scale(scale, 1)
        path = canvas.beginPath()
        path.moveTo(0, 71)
        path.lineTo(184, 65)
        path.lineTo(0, 51)
        path.close()
        canvas.drawPath(path, stroke=0, fill=1)
        canvas.restoreState()
    canvas.setStrokeColor(white)
    canvas.setLineWidth(1.8)
    for y, x, length in [
        (55, 343, 32),
        (48, 320, 48),
        (41, 347, 38),
        (34, 335, 26),
        (27, 349, 44),
        (18, 309, 62),
        (11, 333, 39),
        (34, 104, 57),
        (48, 204, 32),
        (17, 50, 91),
    ]:
        canvas.line(x, y, x + length, y)
    canvas.restoreState()


class SectionCover(Flowable):
    """Give each section a numbered divider and a staggered marker at the outside edge."""

    def __init__(self, title: str, description: str, pages: range) -> None:
        """Match the divider to its index row and reserve a full sheet for it."""
        super().__init__()
        self.title = title
        self.description = description
        self.pages = pages
        self.number = SECTIONS.index(title) + 1
        self.ink = HexColor(ACCENTS[self.number - 1])
        self.width = WIDTH
        self.height = 663

    def draw(self) -> None:
        """Keep the outside edge visible when fanning paper without ink in the punch area."""
        c = self.canv
        c.translate(0, self.height)
        c.setFillColor(self.ink)
        c.rect(0, -5, WIDTH, 5, stroke=0, fill=1)
        y = -98 - (self.number - 1) * 94
        c.rect(WIDTH + 3, y, 21, 87, stroke=0, fill=1)
        c.setFillColor(white)
        c.setFont("Guide-Bold", 11)
        c.drawCentredString(WIDTH + 13.5, y + 65, f"{self.number:02}")
        c.setFillColor(self.ink)
        c.setFont("Guide-Bold", 10)
        c.drawString(0, -28, "SUN CHELAN SHORES    /    HOMEOWNER NOTEBOOK")
        c.drawRightString(WIDTH - 10, -28, f"SECTION   {self.number:02}   /   {len(SECTIONS):02}")
        # The longer annual overview needs more space above the lake.
        annual = self.title == ANNUAL
        title_y = -170 if annual else -232
        c.setFont("Guide-Bold", 72 if annual else 105)
        c.drawString(-4, -115 if annual else -164, f"{self.number:02}")
        c.setFillColor(INK)
        c.setFont("Guide-Bold", 37 if annual else 48)
        c.drawString(-2, title_y, self.title)
        self.draw_description(title_y - 29)
        c.saveState()
        c.translate(0, -611)
        lake_scene(c, self.ink)
        c.restoreState()
        c.setFillColor(GRAY)
        c.setFont("Guide-Bold", 10)
        c.drawString(0, -642, f"PDF pages {self.pages.start}–{self.pages[-1]}")
        c.drawRightString(WIDTH, -642, "HOUSEHOLD" if self.number <= 5 else self.title.upper())

    def draw_description(self, y: float) -> None:
        """Keep the maintainer's three responsibilities clear of the lake illustration."""
        style = STYLES["body"].clone("cover", fontSize=15, leading=20)
        lake_top = -611 + 255 * WIDTH / 516
        for text in self.description.split("\n\n"):
            copy = Paragraph(markup(text), style)
            _, height = copy.wrap(WIDTH - 16, self.height)
            y -= height
            if y < lake_top + 12:
                raise ValueError(f"Shorten the {self.title} cover to fit above the illustration.")
            copy.drawOn(self.canv, 0, y)
            y -= 12


def notebook_table(source: str, spans: dict[str, range]) -> Table:
    """Give pencil entries more room than the compact seven-row index needs."""
    rows = [[cell.strip() for cell in line.strip("|").split("|")] for line in source.splitlines()]
    del rows[1]  # Markdown alignment line.
    directory = len(rows[0]) == 4
    widths = columns(151, 151, 107, 107) if directory else columns(166, 278, 72)
    if not directory:
        if [row[0] for row in rows[1:]] != list(SECTIONS):
            raise ValueError("Match the index rows to the section covers.")
        for number, row in enumerate(rows[1:], 1):
            pages = spans[row[0]]
            row[0] = f"{number:02}   {row[0]}"
            row[-1] = str(pages.start)
    data = [[Paragraph(markup(value), STYLES["cell"]) for value in row] for row in rows]
    table = Table(
        data, colWidths=widths, rowHeights=[22] + [38 if directory else 21] * (len(rows) - 1)
    )
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), LIGHT),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID" if directory else "LINEBELOW", (0, 0), (-1, -1), 0.65, RULE),
    ]
    if not directory:
        for i, accent in enumerate(ACCENTS, 1):
            style.append(("LINEBEFORE", (0, i), (0, i), 3, HexColor(accent)))
    table.setStyle(TableStyle(style))
    return table


def image_flow(path: str) -> Image:
    """Preserve the site image and scale the two illustrated well sheets for print."""
    if path == DRAWINGS[0]:
        return Image(str(ROOT / path), 333, 222)
    with pymupdf.open(ROOT / path) as drawing:
        picture = drawing[0].get_pixmap(dpi=216)
    return Image(BytesIO(picture.tobytes()), WIDTH, WIDTH * picture.height / picture.width)


def insert_flow(title: str, source: str, spans: dict[str, range]) -> list[Flowable]:
    """Keep the overview separate from full-page dividers and the individual worksheets."""
    if title in SECTIONS:
        body = source.split("\n", 1)[1].strip()
        if not body.startswith("[[COVER]]"):
            raise ValueError(f"Expected a section cover for {title}.")
        return [SectionCover(title, body.removeprefix("[[COVER]]").strip(), spans[title])]
    flow: list[Flowable] = []
    for block in source.split("\n\n"):
        image = re.fullmatch(r"!\[.*?\]\(\.\./(.*?)\)", block)
        if image:
            flow.extend([image_flow(image[1]), Spacer(1, 4)])
        elif title == INDEX and block.startswith("# "):
            label = STYLES["head"].clone("site", fontSize=10, leading=12, spaceAfter=5)
            flow.append(Paragraph("SUN CHELAN SHORES", label))
            flow.extend(parse(block))
        elif title == INDEX and block.startswith("## "):
            banner = STYLES["head"].clone(
                "start",
                backColor=LIGHT,
                borderPadding=8,
                leftIndent=8,
                rightIndent=8,
                spaceBefore=6,
                spaceAfter=19,
            )
            flow.append(Paragraph(markup(block[3:]), banner))
        elif block.startswith("|") and title in (INDEX, "Contacts"):
            flow.extend([notebook_table(block, spans), Spacer(1, 12 if title == "Contacts" else 8)])
        else:
            flow.extend(parse(block))
    return flow


def make_inserts(
    target: Path, edition: str, spans: dict[str, range], manual: pymupdf.Document
) -> None:
    """Resolve printed references before layout, then check the resulting sheet positions."""
    text = (ROOT / "notebook/inserts.md").read_text(encoding="utf-8")
    if re.findall(r"^!\[.*?\]\(\.\./(.*?)\)$", text, flags=re.M) != list(DRAWINGS):
        raise ValueError("Review the notebook illustrations before changing their sources.")
    pages = {title: i for i, title in enumerate(INSERT_HEADINGS, 1)}
    pages.update({title: span.start for title, span in spans.items()})
    # Printed guide page 1 immediately follows its cover. Contacts uses the front sheet.
    for _, title, number in manual.get_toc()[:-1]:
        pages[title] = spans["Septic system"].start + number
    text = page_numbers(text, pages)
    tabs = (
        f"**Binder tabs by PDF page**  ·  Household 1–{spans['Field guide'][-1]}  ·  "
        f"Plumbing {spans['Plumbing'].start}–{spans['Plumbing'][-1]}  ·  "
        f"Electrical {spans['Electrical'].start}–{spans['Electrical'][-1]}"
    )
    if text.count("[[BINDER_TABS]]") != 1:
        raise ValueError("The index needs one [[BINDER_TABS]] line for the PDF page ranges.")
    sources = text.replace("[[BINDER_TABS]]", tabs).split("<!-- pagebreak -->")
    flow: list[Flowable] = []
    for title, source in zip(INSERT_HEADINGS, sources, strict=True):
        if flow:
            flow.append(PageBreak())
        if source.strip().splitlines()[0] != f"# {title}":
            raise ValueError(f"Expected a notebook sheet titled {title!r}.")
        flow.extend(insert_flow(title, source.strip(), spans))
    layout = page_template(target, title=f"{TITLE}  /  {edition}", author="Sun Chelan Shores HOA")
    layout.build(flow, onFirstPage=footer, onLaterPages=insert_footer)


def insert_footer(canvas: Canvas, doc) -> None:
    """The unbound cover file's page number is meaningless after the guides are inserted."""
    if doc.page <= len(INSERT_HEADINGS) and INSERT_HEADINGS[doc.page - 1] not in SECTIONS:
        footer(canvas, doc)


def check_pages(document: pymupdf.Document, headings: dict[int, str]) -> None:
    """Stop for editorial review if pagination changes the index or the form positions."""
    if len(document) != max(headings):
        raise ValueError("Page count changed. Review the notebook order and the printed index.")
    for number, heading in headings.items():
        if heading not in document[number - 1].get_text():
            raise ValueError(f"Review page {number}. Expected {heading!r}.")


def add_household(
    book: pymupdf.Document,
    front: pymupdf.Document,
    manual: pymupdf.Document,
    guest: pymupdf.Document,
    site: pymupdf.Document,
) -> None:
    """Use the shared directory in the binder while keeping the standalone septic form."""
    check_pages(front, dict(enumerate(INSERT_HEADINGS, start=1)))
    check_pages(
        manual,
        {
            2: "When the High-Water Alarm Sounds",
            3: "If Tap Water Stops Unexpectedly",
            7: "Everyday Care",
            8: "Septic inspection",
            9: "From the Lake to the Hillside",
            10: "Visiting the Sand Beds",
            11: "The Four Lakeside Tanks",
            15: "Gate combination",
        },
    )
    check_pages(guest, {1: "Septic Alarm or No Tap Water?"})
    check_pages(site, {2: "Equipment and Panel Quick Reference"})
    book.insert_pdf(front, to_page=INSERT_HEADINGS.index(FRESHWATER[-1]))
    # Keep each numbered cover visible in the collapsed PDF outline.
    toc = [[1, INDEX, 1]]
    for page, title in enumerate(INSERT_HEADINGS[1 : len(book)], 2):
        toc.append([1 if title in SECTIONS else 2, title, page])
    add_cover(book, front, "Septic system")
    toc.append([1, "Septic system", len(book)])
    toc.extend([2, title, len(book) + page] for _, title, page in manual.get_toc()[:-1])
    book.insert_pdf(manual, to_page=len(manual) - 2)
    for title, guide, label in (
        ("Guests", guest, "Guest handout"),
        ("Field guide", site, "Site Orientation and Field Guide"),
    ):
        add_cover(book, front, title)
        toc.extend([[1, title, len(book)], [2, label, len(book) + 1]])
        book.insert_pdf(guide)
    book.set_toc(toc)


def add_cover(book: pymupdf.Document, front: pymupdf.Document, title: str) -> None:
    """Pick the named divider from the inserts, independent of the preceding guide length."""
    index = INSERT_HEADINGS.index(title)
    book.insert_pdf(front, from_page=index, to_page=index)


def link_shortcuts(book: pymupdf.Document) -> None:
    """Make contacts and urgent actions reachable without opening the PDF outline."""
    destinations = {title: page - 1 for _, title, page in book.get_toc()}
    index = book[0]
    for label, title in (
        ("HOA maintainer", ANNUAL),
        ("Calendar", "Annual service calendar"),
        ("Contacts", "Contacts"),
        ("Notebook updates", "Keeping our copies current"),
        ("Septic horn", "When the High-Water Alarm Sounds"),
        ("no tap water", "If Tap Water Stops Unexpectedly"),
        ("Possible contamination", "If water may be unsafe"),
    ):
        hits = index.search_for(label)
        if not hits:
            raise ValueError(f"Review the index link for {label}.")
        for hit in hits:
            if title == ANNUAL:
                hit.x1 = SETTINGS.number("page", "width") - SETTINGS.number("page", "right_margin")
            index.insert_link({"kind": pymupdf.LINK_GOTO, "from": hit, "page": destinations[title]})


def link_index(book: pymupdf.Document, spans: dict[str, range]) -> None:
    """Link each index row to its cover, skipping trades absent from the Household reprint."""
    index = book[0]
    if ANNUAL in spans:
        link_shortcuts(book)
    for title, pages in spans.items():
        number = SECTIONS.index(title) + 1
        if pages.start > len(book):
            continue
        if title not in book[pages.start - 1].get_text():
            raise ValueError(f"Review the cover for {title} on page {pages.start}.")
        hits = index.search_for(f"{number:02}   {title}")
        if len(hits) != 1:
            raise ValueError(f"Missing index entry for {title}")
        rect = hits[0]
        # Calendar, Contacts and updates in the first row have individual destinations.
        if title != ANNUAL:
            rect.x1 = SETTINGS.number("page", "width") - SETTINGS.number("page", "right_margin")
        index.insert_link({"kind": pymupdf.LINK_GOTO, "from": rect, "page": pages.start - 1})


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
        spans = section_ranges(len(manual), len(guest), len(site), len(plumbing), len(electrical))
        inserts = household.with_name("inserts.pdf")
        make_inserts(inserts, edition, spans, manual)
        with pymupdf.open(inserts) as front:
            add_household(book, front, manual, guest, site)
            book.set_metadata(
                {"title": f"{TITLE}  /  {edition}", "author": "Sun Chelan Shores HOA"}
            )
            link_index(book, spans)
            book.save(household, deflate=True, garbage=4)

            contents = book.get_toc()
            for label, guide in (("Plumbing", plumbing), ("Electrical", electrical)):
                add_cover(book, front, label)
                offset = len(book)
                contents.append([1, label, offset])
                contents.extend(
                    [level + 1, title, page + offset] for level, title, page in guide.get_toc()
                )
                add_trade(book, guide)
        if len(book) != spans["Electrical"][-1] or any(
            page.rect != pymupdf.paper_rect("letter") for page in book
        ):
            raise ValueError("Check the printed index and Letter paper size before distribution.")
        book.set_toc(contents, collapse=1)
        link_index(book, {name: spans[name] for name in ("Plumbing", "Electrical")})
        book.save(complete, deflate=True, garbage=4)


if __name__ == "__main__":
    # Retain the original preview command for maintainers reviewing the inserts alone.
    from build_guides import BUILD, COMPLETE, HOUSEHOLD, reader_files

    output = BUILD / "preview/notebook"
    output.mkdir(parents=True, exist_ok=True)
    guides, _ = reader_files()
    assemble(guides, output / HOUSEHOLD, output / COMPLETE)
    print(output / COMPLETE)
