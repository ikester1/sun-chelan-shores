"""Print the fixture's Markdown procedure as one consecutively numbered bench guide."""

import re
from html import escape
from io import BytesIO
from pathlib import Path

import pymupdf

from reportlab.lib.colors import HexColor
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph

ROOT = Path(__file__).resolve().parent
INK, GREEN, RED = "#132f34", "#076452", "#932e19"
MUTED, LINE = "#455f64", "#c3d3d4"
LEFT, WIDTH = 40, 532


def words(text, size, color=INK, bold=False):
    """Format the inline markup used for part names, commands and sources."""
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escape(text, quote=False))
    text = re.sub(r"`([^`]+)`", r'<font name="Mono">\1</font>', text)
    text = re.sub(
        r"\[([^]]+)\]\((https://[^)]+)\)", r'<a color="#086170" href="\2"><u>\1</u></a>', text
    )
    text = re.sub(r"\[([^]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"\b([Pp]ages? (\d+)(?:–\d+)?)\b", r'<a href="#p\2"><u>\1</u></a>', text)
    if re.fullmatch(r"\d+–\d+", text):
        first = text.split("–")[0]
        text = f'<a href="#p{first}"><u>{text}</u></a>'
    style = ParagraphStyle(
        "body",
        fontName="Bold" if bold else "Regular",
        fontSize=size,
        leading=size * 1.24,
        textColor=HexColor(color),
    )
    return Paragraph(text, style)


def bar(c, x, top, width, height, color):
    """Draw a solid rule or background from the upper left corner."""
    c.setFillColor(HexColor(color))
    c.rect(x, top - height, width, height, fill=1, stroke=0)


def label(c, x, y, text, size=10, font="Bold", color=GREEN):
    """Place a single line and reject text extending past the margin."""
    assert x + pdfmetrics.stringWidth(text, font, size) <= LEFT + WIDTH + 1, text
    c.setFont(font, size)
    c.setFillColor(HexColor(color))
    c.drawString(x, y, text)


def grid(c, y, rows, size):
    """Use the Markdown divider lengths to set column widths."""
    head, divider, *data = [r.strip("|").split("|") for r in rows]
    weights = [len(d.strip()) for d in divider]
    widths = [WIDTH * n / sum(weights) for n in weights]
    for index, row in enumerate([head] + data):
        assert len(row) == len(widths), row
        cells = [
            words(s.strip(), size - 0.6, INK if index else "#ffffff", n == 0 or not index)
            for n, s in enumerate(row)
        ]
        heights = [p.wrap(w - 12, 800)[1] for p, w in zip(cells, widths)]
        height = max(heights) + (6 if len(widths) >= 7 else 7)
        bar(
            c,
            LEFT,
            y,
            WIDTH,
            height,
            GREEN if not index else ("#eff5f4" if index % 2 else "#ffffff"),
        )
        x = LEFT
        for p, w, h in zip(cells, widths, heights):
            if index:
                bar(c, x, y, 0.55, height, LINE)
            p.drawOn(c, x + 6, y - (h + height) / 2)
            x += w
        y -= height
        bar(c, LEFT, y, WIDTH, 0.55, LINE)
    return y - 9


def header(c: Canvas, number: int, title: str, total: int) -> None:
    """Match printed page numbers, PDF destinations and navigation bookmarks."""
    key = f"p{number}"
    c.bookmarkPage(key)
    c.addOutlineEntry(f"{number}  {title}", key)
    label(
        c,
        LEFT,
        751,
        "SUN CHELAN SHORES    /    DAS TEST FIXTURE                              REV K.9",
        10,
    )
    label(c, 478, 751, f"PAGE {number} OF {total}", 11, "Mono")
    bar(c, LEFT, 741, WIDTH, 1, GREEN)


def sheet(c, block, total, size):
    """Print the setup, steps and stop points for one guide page."""
    heading, body = block.split("\n", 1)
    page, title = heading.split("  ", 1)
    number = int(page)
    header(c, number, title, total)
    label(c, LEFT, 707, title, 23, "Bold", INK)
    y = 691
    if number in (*range(4, 11), *range(12, 18)):
        state, body = body.strip().removeprefix("**").split("**   ", 1)
        label(c, LEFT, y - 9, state.upper(), 10.5, "Bold", RED if number >= 15 else GREEN)
        y -= 18
    for part in re.findall(r"(?m)^(?:```.*?```|[^\n].*?(?=\n\n|\Z))", body.strip(), flags=re.S):
        part = part.strip()
        if part.startswith("|"):
            y = grid(c, y, part.splitlines(), size)
        elif part.startswith("!["):
            path = ROOT / part.split("](")[1][:-1]
            height = 293
            c.drawImage(
                ImageReader(str(path)),
                LEFT,
                y - height,
                WIDTH,
                height,
                mask="auto",
                preserveAspectRatio=True,
            )
            y -= height + 6
        elif part.startswith("```"):
            lines = part.splitlines()[1:-1]
            bar(c, LEFT, y, WIDTH, 10 + len(lines) * 11, "#eef5f5")
            y -= 3
            for line in lines:
                y -= 11
                label(c, LEFT + 10, y, line, 10.4, "Mono", INK)
            y -= 15
        elif part.startswith("### "):
            label(c, LEFT, y - 15, part[4:], 13.3)
            y -= 22
        else:
            for line in part.splitlines():
                marker = re.match(r"^(\d+\.|-) ", line)
                warn = line.startswith("> ")
                indent = 20 if marker else 12 if warn else 0
                if marker:
                    prefix = marker.group(1)
                    label(c, LEFT + 1, y - size, "•" if prefix == "-" else prefix, size)
                    line = line[marker.end() :]
                p = words(line[2:] if warn else line, size, RED if warn else INK)
                h = p.wrap(WIDTH - (24 if warn else indent), 800)[1]
                if warn:
                    bar(c, LEFT, y, WIDTH, h + 16, "#fff3ed")
                    bar(c, LEFT, y, 3, h + 16, RED)
                    y -= 8
                p.drawOn(c, LEFT + indent, y - h)
                y -= h + (15 if warn else 8)
    bar(c, LEFT, 48, WIDTH, 0.7, LINE)
    footer = "ISOLATE ALL SOURCES    /    VERIFY ZERO BEFORE ACCESS"
    label(c, LEFT, 30, footer, 9, "Bold", MUTED)
    label(c, 477, 30, "BENCH ONLY", 9, "Bold", MUTED)
    c.showPage()
    return y


def render(source: Path, dest: Path) -> None:
    """Include the calibrated component views at their original Letter coordinates."""
    title, *pages = source.read_text(encoding="utf8").split("\n## ")
    drawings = ("Bare PCB", "Assembled PCB")
    total = len(pages) + len(drawings)
    data = BytesIO()
    c = Canvas(data, pagesize=(612, 792), invariant=True, lang="en-US")
    c.setTitle(title.strip("# \n"))
    c.setAuthor("Sun Chelan Shores")
    for number, block in enumerate(pages, 1):
        if not block.startswith(f"{number}  "):
            raise ValueError(f"Expected page {number}")
        bottom = sheet(c, block, total, 11)
        if bottom < 52:
            raise ValueError(f"Page {number} overlaps the footer ({bottom:.0f}).")
    for number, name in enumerate(drawings, len(pages) + 1):
        header(c, number, name, total)
        c.showPage()
    c.save()
    with (
        pymupdf.open(stream=data.getvalue(), filetype="pdf") as doc,
        pymupdf.open(dest.with_name("das-fixture-color.pdf")) as views,
    ):
        for i, name in enumerate(drawings):
            page = doc[len(pages) + i]
            if views[i].rect != page.rect or name not in views[i].get_text():
                raise ValueError("Check the Letter drawing layout and order")
            # Skip the standalone drawing header without scaling the board or ruler.
            area = pymupdf.Rect(0, 130, page.rect.width, page.rect.height)
            page.show_pdf_page(area, views, i, clip=area)
        dest.write_bytes(doc.tobytes(garbage=4, deflate=True, no_new_id=True))
    print(f"Wrote {total} pages to {dest}")


def build():
    """Build from the reviewed Markdown and the KiCad component rendering."""
    fonts = Path("/usr/share/fonts/truetype/ubuntu")
    for name, stem in (("Regular", "Ubuntu-R"), ("Bold", "Ubuntu-M"), ("Mono", "UbuntuMono-R")):
        pdfmetrics.registerFont(TTFont(name, str(fonts / (stem + ".ttf"))))
    pdfmetrics.registerFontFamily("Regular", normal="Regular", bold="Bold")
    out = ROOT / "output/pdf"
    render(ROOT / "assembly-and-test.md", out / "das-fixture-assembly-and-test.pdf")


if __name__ == "__main__":
    build()
