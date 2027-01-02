"""Print one duplex Letter sheet side per section, with references derived from the headings."""

import argparse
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
LINE = "#c3d3d4"
LEFT, WIDTH = 40, 532
SECTIONS = {
    "Septic Monitor Test Fixture Guide": "Using the fixture",
    "Running prepared experiments": "Monitor experiments",
    "Fixture assembly and test": "Assembly",
    "Where high voltage appears": "Connect and test the outputs",
    "Check the numbered lights": "Service",
    "Assembly reference and case fit": "Assembly drawings and connections",
}


def numbered_sections(source: Path) -> list[tuple[str, str]]:
    """Turn local Markdown links into named print references after assigning every page."""
    blocks = source.read_text(encoding="utf8").split("\n## ")[1:]
    sections = [block.split("\n", 1) for block in blocks]
    anchors = [re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-") for title, _ in sections]
    pages = {name: i for i, name in enumerate(anchors, 1)}
    if len(pages) != len(sections):
        raise ValueError("Duplicate page heading in the fixture guide")

    def reference(match: re.Match[str]) -> str:
        """A missing heading must stop the build instead of printing a stale pointer."""
        return f"{match[1]} (page {pages[match[2]]})"

    result = []
    for title, body in sections:
        if re.search(r"\b[Pp]ages? (?:\d+|[A-D])\b", body):
            raise ValueError(f"Use a section link for the printed reference under {title}")
        result.append((title, re.sub(r"\[([^\]\n]+)\]\(#([\w-]+)\)", reference, body)))
    return result


def words(
    text: str, size: float, color: str = INK, bold: bool = False, *, pages: bool = False
) -> Paragraph:
    """Format the inline markup used for part names, commands and sources."""
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escape(text, quote=False))
    text = re.sub(r"`([^`]+)`", r'<font name="Mono">\1</font>', text)
    text = re.sub(
        r"\[([^]]+)\]\((https?://[^)]+)\)", r'<a color="#086170" href="\2"><u>\1</u></a>', text
    )
    text = re.sub(r"\[([^]]+)\]\([^)]+\)", r"\1", text)
    if pages:
        # The adjoining column in the contents and checklist already describes the task.
        numbers = re.findall(r"\(page (\d+)\)", text)
        text = "–".join(f'<a href="#p{n}">{n}</a>' for n in numbers)
    else:
        text = re.sub(r"\bpage (\d+)\b", r'<a href="#p\1">page&#160;\1</a>', text)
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
            words(
                s.strip(),
                size - 0.6,
                INK if index else "#ffffff",
                n == 0 or not index,
                pages=index > 0 and n == 0 and head[0].strip() == "Pages",
            )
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


def header(c: Canvas, page: int, title: str) -> None:
    """Give each printed page a bookmark and a link back to the contents."""
    # Leave 3/4 inch inside on both sides of a long-edge duplex sheet. showPage resets it.
    c.translate(14 if page % 2 else -14, 0)
    if title in SECTIONS:
        c.bookmarkPage(f"section{page}")
        c.addOutlineEntry(SECTIONS[title], f"section{page}")
    key = f"p{page}"
    c.bookmarkPage(key)
    c.addOutlineEntry(f"{page}  {title}", key, level=1)
    label(c, LEFT, 751, "SUN CHELAN SHORES    /    SEPTIC MONITOR TEST FIXTURE")
    if page != 1:
        c.linkRect("", "p1", (LEFT, 747, 346, 764), thickness=0, relative=1)
    label(c, 516, 751, f"PAGE {page}", 11, "Mono")
    bar(c, LEFT, 741, WIDTH, 1, GREEN)


def instructions(c: Canvas, y: float, part: str, size: float) -> float:
    """Lay out steps and warnings in work order, keeping wrapped lines indented."""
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
    return y


def sheet(c: Canvas, page: int, title: str, body: str, size: float) -> float:
    """Print one page and return the remaining margin for the layout check."""
    header(c, page, title)
    label(c, LEFT, 707, title, 23, "Bold", INK)
    y = 691
    if re.match(r"^\*\*.+?\*\*   ", body.strip()):
        state, body = body.strip().removeprefix("**").split("**   ", 1)
        label(
            c,
            LEFT,
            y - 9,
            state.upper(),
            10.5,
            "Bold",
            RED if "unplugged" in state or "power off" in state else GREEN,
        )
        y -= 18
    for part in re.findall(r"(?m)^(?:```.*?```|[^\n].*?(?=\n\n|\Z))", body.strip(), flags=re.S):
        part = part.strip()
        if part.startswith("|"):
            y = grid(c, y, part.splitlines(), size)
        elif part.startswith("!["):
            path = ROOT / part.split("](")[1][:-1]
            image = ImageReader(str(path))
            width_px, height_px = image.getSize()
            height = min(293, WIDTH * height_px / width_px)
            c.drawImage(
                image,
                LEFT,
                y - height,
                WIDTH,
                height,
                mask="auto",
                preserveAspectRatio=True,
            )
            y -= height + 6
        elif part.startswith("*") and part.endswith("*") and not part.startswith("**"):
            caption = part[1:-1]
            x = LEFT + WIDTH - pdfmetrics.stringWidth(caption, "Italic", 10)
            if x < LEFT:
                raise ValueError(f"Caption too wide on page {page}")
            label(c, x, y - 9, caption, 10, "Italic", "#39535a")
            y -= 20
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
            y = instructions(c, y, part, size)
    c.showPage()
    return y


def render(source: Path, dest: Path, *, check: bool = False) -> None:
    """Include the calibrated component views at their original Letter coordinates."""
    pages = numbered_sections(source)
    drawings = ("Bare PCB", "Assembled PCB")
    if tuple(title for title, _ in pages[-2:]) != drawings:
        raise ValueError("The two board drawings must end the guide")
    data = BytesIO()
    c = Canvas(data, pagesize=(612, 792), invariant=True, lang="en-US")
    c.setTitle(pages[0][0])
    c.setAuthor("Sun Chelan Shores")
    c.setSubject("Using, assembling and testing the septic monitor test fixture")
    size = 11.5
    for number, (title, body) in enumerate(pages[:-2], 1):
        if title == "Fixture assembly and test":
            size = 11
        bottom = sheet(c, number, title, body, size)
        if bottom < 52:
            raise ValueError(f"Page {number} extends into the bottom margin ({bottom:.0f}).")
    for index, name in enumerate(drawings, len(pages) - 1):
        header(c, index, name)
        label(
            c,
            93,
            91,
            "Check either printed ruler before fitting parts. The scales span 100 mm and 4 in.",
            9.5,
            "Regular",
            INK,
        )
        c.showPage()
    c.save()
    with (
        pymupdf.open(stream=data.getvalue(), filetype="pdf") as doc,
        pymupdf.open(dest.with_name("das-fixture-color.pdf")) as views,
    ):
        doc.set_page_labels([{"startpage": 0, "style": "D"}])
        for i, name in enumerate(drawings):
            page = doc[len(pages) - 2 + i]
            if views[i].rect != page.rect or name not in views[i].get_text():
                raise ValueError("Check the Letter drawing layout and order")
            # Omit the standalone header and one-sided print note. Preserve the 1:1 ruler.
            area = pymupdf.Rect(0, 130, page.rect.width, 685)
            page.show_pdf_page(area, views, i, clip=area)
        data_pdf = doc.tobytes(garbage=4, deflate=True, no_new_id=True)
        if check:
            if data_pdf != dest.read_bytes():
                raise SystemExit(
                    "Fixture guide differs from its sources. Rebuild and review the PDF."
                )
        else:
            dest.write_bytes(data_pdf)
    print(f"{'Verified' if check else 'Wrote'} {len(pages)} pages in {dest}")


def build(*, check: bool = False):
    """Build from the reviewed Markdown and the KiCad component rendering."""
    fonts = Path("/usr/share/fonts/truetype/ubuntu")
    for name, stem in (
        ("Regular", "Ubuntu-R"),
        ("Bold", "Ubuntu-M"),
        ("Mono", "UbuntuMono-R"),
        ("Italic", "Ubuntu-RI"),
    ):
        pdfmetrics.registerFont(TTFont(name, str(fonts / (stem + ".ttf"))))
    pdfmetrics.registerFontFamily("Regular", normal="Regular", bold="Bold")
    out = ROOT / "output/pdf"
    render(ROOT / "assembly-and-test.md", out / "das-fixture-assembly-and-test.pdf", check=check)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="Check the printed PDF without replacing it"
    )
    build(check=parser.parse_args().check)
