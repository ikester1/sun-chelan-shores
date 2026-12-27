"""Print the fixture's Markdown procedure with one numbered step per Letter sheet."""

import re
from html import escape
from pathlib import Path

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
    """Use the separator lengths as column weights and preserve writing space."""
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


def sheet(c, block, total, size, *, checklist=False):
    """Print a step with its isolation instructions, checkboxes and stop point."""
    heading, body = block.split("\n", 1)
    step, title = heading.split("  ", 1)
    c.bookmarkPage(step)
    c.addOutlineEntry(heading, step)
    label(
        c,
        LEFT,
        751,
        "SUN CHELAN SHORES    /    DAS TEST FIXTURE                              REV K.9",
        10,
    )
    section = "LIST" if checklist else "STEP"
    label(c, 498, 751, f"{section}  {step} / {total}", 10, "Mono")
    bar(c, LEFT, 741, WIDTH, 1, GREEN)
    label(c, LEFT, 707, title, 23, "Bold", INK)
    y = 691
    if not checklist and 2 <= int(step) <= 11:
        state, body = body.strip().removeprefix("**").split("**   ", 1)
        label(c, LEFT, y - 9, state.upper(), 10.5, "Bold", RED if int(step) >= 9 else GREEN)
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
                check = line.startswith("- [ ] ")
                warn = line.startswith("> ")
                width = WIDTH - (20 if check else 24 if warn else 0)
                p = words(
                    line[6:] if check else line[2:] if warn else line, size, RED if warn else INK
                )
                h = p.wrap(width, 800)[1]
                if check:
                    c.setStrokeColor(HexColor(GREEN))
                    c.setLineWidth(1)
                    c.rect(LEFT + 1, y - 11, 9, 9, stroke=1)
                if warn:
                    bar(c, LEFT, y, WIDTH, h + 16, "#fff3ed")
                    bar(c, LEFT, y, 3, h + 16, RED)
                    y -= 8
                p.drawOn(c, LEFT + (20 if check else 12 if warn else 0), y - h)
                y -= h + (15 if warn else 8)
    bar(c, LEFT, 48, WIDTH, 0.7, LINE)
    footer = "ISOLATE ALL SOURCES    /    VERIFY ZERO BEFORE ACCESS"
    label(c, LEFT, 30, footer, 9, "Bold", MUTED)
    label(c, 477, 30, "BENCH ONLY", 9, "Bold", MUTED)
    c.showPage()
    return y


def render(source: Path, dest: Path, *, checklist: bool = False) -> None:
    """Keep the preparation lists separate from the numbered electrical checks."""
    title, *steps = source.read_text(encoding="utf8").split("\n## ")
    c = Canvas(str(dest), pagesize=(612, 792), invariant=True, lang="en-US")
    c.setTitle(title.strip("# \n"))
    c.setAuthor("Sun Chelan Shores")
    for i, step in enumerate(steps, 1):
        assert step.startswith(f"{i:02d}  ")
        bottom = sheet(c, step, len(steps), 11 if i != 12 else 10.5, checklist=checklist)
        if bottom < 52:
            raise ValueError(f"Step {i} overlaps the footer. Shorten the page before printing.")
    c.save()
    print(f"Wrote {len(steps)} sheets to {dest}")


def build():
    """Build from the reviewed Markdown and the KiCad component rendering."""
    fonts = Path("/usr/share/fonts/truetype/ubuntu")
    for name, stem in (("Regular", "Ubuntu-R"), ("Bold", "Ubuntu-M"), ("Mono", "UbuntuMono-R")):
        pdfmetrics.registerFont(TTFont(name, str(fonts / (stem + ".ttf"))))
    pdfmetrics.registerFontFamily("Regular", normal="Regular", bold="Bold")
    out = ROOT / "output/pdf"
    render(ROOT / "assembly-and-test.md", out / "das-fixture-assembly-and-test.pdf")
    render(ROOT.parent / "docs/first-fixture.md", out / "first-fixture.pdf", checklist=True)


if __name__ == "__main__":
    build()
