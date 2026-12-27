"""Render the editable interlock Markdown sources into 5 × 7 inch upload artwork."""

import argparse
from pathlib import Path
import re

import pymupdf
import reportlab
from reportlab.lib.colors import HexColor, black, white
from reportlab.pdfbase.pdfmetrics import registerFont, stringWidth
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

WIDTH, HEIGHT = 360, 504
MARGIN = 20
# Display/printing approximation; request ANSI safety green on the supplier proof.
GREEN = HexColor("#007A53")
FONT = "SignBold"
REGULAR = "SignRegular"
FONT_DIRECTORY = Path(reportlab.__file__).parent / "fonts"
registerFont(TTFont(FONT, str(FONT_DIRECTORY / "VeraBd.ttf")))
registerFont(TTFont(REGULAR, str(FONT_DIRECTORY / "Vera.ttf")))
SOURCES = ("lakeside-interlock-sign", "well-pump-interlock-sign")


# Read the small Markdown subset used by these signs. Each nonblank line is a
# heading, centered paragraph, or numbered step; indented lines continue a step.
def blocks(source):
    result = []
    hard_break = False
    for raw in source.read_text(encoding="utf-8").splitlines():
        text = raw.strip()
        forced_break = raw.endswith("  ") or text.endswith("\\")
        if text.endswith("\\"):
            text = text[:-1].rstrip()
        if not text:
            hard_break = False
            continue
        if raw.startswith("  ") and result and result[-1][0] == "step":
            kind, previous, number = result[-1]
            result[-1] = kind, previous + ("\n" if hard_break else " ") + text, number
        else:
            heading = re.fullmatch(r"(#{1,3}) (.+)", text)
            step = re.fullmatch(r"(\d+)\. (.+)", text)
            if heading:
                item = ("h" + str(len(heading[1])), heading[2], "")
            elif step:
                item = ("step", step[2], step[1] + ".")
            elif text.startswith("**") and text.endswith("**"):
                content = text[2:-2]
                item = ("urgent" if content == "STOP ALL WATER USE" else "strong", content, "")
            else:
                item = ("plain", text, "")
            if (
                hard_break
                and result
                and item[0] in ("plain", "strong")
                and result[-1][0] == item[0]
            ):
                kind, previous, number = result[-1]
                result[-1] = kind, previous + "\n" + item[1], number
            else:
                result.append(item)
        hard_break = forced_break
    if not result or result[0][:2] != ("h1", "SAFETY INSTRUCTIONS"):
        raise ValueError(f"{source.name}: keep the safety-instruction header")
    if any("*" in text or text.startswith("#") for _, text, _ in result):
        raise ValueError(f"{source.name}: use standalone bold text, headings and numbered steps")
    return result


# Wrap at words rather than shrink or clip individual phrases.
def wrap(text, font, size, width):
    lines, current = [], ""
    for word in text.split():
        if stringWidth(word, font, size) > width:
            raise ValueError(f"Word does not fit: {word}")
        candidate = f"{current} {word}".strip()
        if current and stringWidth(candidate, font, size) > width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


# Use common visual hierarchy and safe trim margins; size each block from its
# actual wording. Headings and steps remain independent of paragraph length.
def layout(items, scale):
    result = []
    for index, (kind, text, number) in enumerate(items):
        band = kind in ("h1", "h3")
        urgent = kind == "urgent"
        step = kind == "step"
        font = REGULAR if kind == "plain" else FONT
        base_size = {
            "h1": 20,
            "h2": 24,
            "h3": 18,
            "step": 15.5,
            "strong": 16,
            "plain": 14,
            "urgent": 21,
        }[kind]
        if kind == "strong" and text.isupper():
            base_size = 21
        size = base_size * scale
        leading = size * 1.23
        x = MARGIN + (23 if step else 0)
        width = WIDTH - x - MARGIN - (10 if band or urgent else 0)
        lines = [line for part in text.splitlines() for line in wrap(part, font, size, width)]
        height = len(lines) * leading + (11 if band or urgent else 0) * scale
        # Group headings with what follows; leave more room before a section
        # band than between the band and its own instructions.
        gap = {"h1": 10, "h2": 3, "h3": 4, "step": 4, "strong": 4, "plain": 3, "urgent": 6}[kind]
        if index + 1 < len(items) and items[index + 1][0] == "h3":
            gap = max(gap, 10)
        gap *= scale
        result.append((kind, number, font, size, leading, x, lines, height, gap))
    return result


# Fit the whole page consistently; do not render illegibly small text.
def fit(items):
    available = HEIGHT - 2 * MARGIN
    for percent in range(106, 85, -1):
        try:
            rows = layout(items, percent / 100)
        except ValueError:
            continue
        height = sum(row[-2] + row[-1] for row in rows) - rows[-1][-1]
        if height <= available:
            # Once the type fits, allocate leftover height to the boundaries
            # between sections, not to font sizes, line spacing or margins.
            boundaries = [i for i in range(len(rows) - 1) if rows[i + 1][0] == "h3"]
            if boundaries:
                extra = (available - height) / len(boundaries)
                for i in boundaries:
                    rows[i] = (*rows[i][:-1], rows[i][-1] + extra)
                height = available
            return rows, height
    raise ValueError("Sign is too wordy for a readable 5 × 7 inch layout")


# Paint vector text and green header panels, leaving corner mounting holes clear.
def draw(pdf, items):
    rows, total = fit(items)
    pdf.setFillColor(white)
    pdf.rect(0, 0, WIDTH, HEIGHT, fill=1, stroke=0)
    top = MARGIN + (HEIGHT - 2 * MARGIN - total) / 2
    for kind, number, font, size, leading, x, lines, height, gap in rows:
        band = kind in ("h1", "h3")
        pdf.setFont(font, size)
        if band:
            pdf.setFillColor(GREEN)
            pdf.rect(MARGIN, HEIGHT - top - height, WIDTH - 2 * MARGIN, height, fill=1, stroke=0)
        elif kind == "urgent":
            # Keep the safety-instruction palette: black text on white,
            # with a heavy black outline for the immediate action.
            pdf.setStrokeColor(black)
            pdf.setLineWidth(2.5)
            pdf.rect(
                MARGIN + 1.25,
                HEIGHT - top - height + 1.25,
                WIDTH - 2 * MARGIN - 2.5,
                height - 2.5,
                fill=0,
                stroke=1,
            )
        pdf.setFillColor(white if band else black)
        content_top = top + (height - len(lines) * leading) / 2
        for i, text in enumerate(lines):
            y = HEIGHT - (content_top + i * leading + size * 0.92)
            if kind == "step":
                if i == 0:
                    pdf.drawString(MARGIN, y, number)
                pdf.drawString(x, y, text)
            else:
                pdf.drawCentredString(WIDTH / 2, y, text)
        top += height + gap


# Embed fonts and deliver a vector PDF per 5 × 7 inch sign.
def build(directory):
    directory.mkdir(parents=True, exist_ok=True)
    for name in SOURCES:
        items = blocks(Path(__file__).with_name(name + ".md"))
        pdf_path = directory / (name + ".pdf")
        pdf = canvas.Canvas(
            str(pdf_path),
            pagesize=(WIDTH, HEIGHT),
            invariant=1,
            pageCompression=1,
            initialFontName=FONT,
        )
        pdf.setTitle(name)
        draw(pdf, items)
        pdf.showPage()
        pdf.save()
        with pymupdf.open(pdf_path) as document:
            assert len(document) == 1 and document[0].rect == pymupdf.Rect(0, 0, WIDTH, HEIGHT)
            assert not document.is_encrypted


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    build(parser.parse_args().directory)
