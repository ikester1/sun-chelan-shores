"""Create the Rev K.9 actual-size sheets from KiCad's two component-side renders."""

import argparse
from io import BytesIO
from pathlib import Path
from statistics import median

import pymupdf
from PIL import Image
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

OUTPUT = Path(__file__).parent / "output"
LEFT = (letter[0] / mm - 150) / 2
BOTTOM = (letter[1] / mm - 110) / 2 + 2
INK, TEAL, DIM = "#122f2a", "#186250", "#4b6161"


def hole_center(strip):
    """Find the middle of the transparent mounting hole in a 101-pixel strip."""
    clear = [k for k, pixel in enumerate(strip.tobytes()) if pixel == 0]
    if not clear or 50 not in clear:
        raise ValueError("Missing mounting hole in KiCad view")
    return (clear[0] + clear[-1] + 1) / 2 - 50


def placement(path):
    """Measure the board edges, ignoring components that overhang the outline."""
    with Image.open(path) as image:
        width, height = image.size
        mask = image.getchannel("A").point(lambda alpha: 255 if alpha >= 128 else 0)
    rows = [
        mask.crop((0, k, width, k + 1)).getbbox() for k in range(height // 6, height * 5 // 6, 31)
    ]
    columns = [
        mask.crop((k, 0, k + 1, height)).getbbox() for k in range(width // 6, width * 5 // 6, 43)
    ]
    left, right = (median(row[j] for row in rows) for j in (0, 2))
    top, bottom = (median(col[j] for col in columns) for j in (1, 3))
    if abs((right - left) / (bottom - top) - 150 / 110) >= 0.001:
        raise ValueError("Expected a straight-on view of a 150 × 110 mm board")
    dx, dy = 150 / (right - left), 110 / (bottom - top)
    for x in (4.25, 145.75):
        for y in (4.25, 105.75):
            u, v = round(left + x / dx), round(top + y / dy)
            cx = u + hole_center(mask.crop((u - 50, v, u + 51, v + 1)))
            cy = v + hole_center(mask.crop((u, v - 50, u + 1, v + 51)))
            if max(abs((cx - left) * dx - x), abs((cy - top) * dy - y)) >= 0.06:
                raise ValueError("Mounting centers do not match the Rev K.9 drawing")
    return (LEFT - left * dx, BOTTOM - (height - bottom) * dy, width * dx, height * dy)


def sheet(c, page, title, image):
    """Add the print scale and the board's corner marks, in millimeters."""

    def words(x, y, text, size, font="Ubuntu-R", color=INK, right=False):
        """Align type to the board outline."""
        c.setFillColor(HexColor(color))
        c.setFont(font, size)
        draw = c.drawRightString if right else c.drawString
        draw(x * mm, y * mm, text)

    def line(x1, y1, x2, y2, weight=0.16, color=DIM):
        """Keep stroke widths in the same units as the coordinates."""
        c.setStrokeColor(HexColor(color))
        c.setLineWidth(weight * mm)
        c.line(x1 * mm, y1 * mm, x2 * mm, y2 * mm)

    x, y = LEFT, BOTTOM
    c.drawImage(str(image), *(value * mm for value in placement(image)), mask="auto")
    words(x, 239, "SUN CHELAN SHORES   /   DAS TEST FIXTURE", 10, "Ubuntu-M", TEAL)
    words(x + 150, 239, "REV K.9    /    0%d" % page, 10, "UbuntuMono-R", TEAL, True)
    line(x, 235, x + 150, 235, 0.34, TEAL)
    words(x, 220, title, 25, "Ubuntu-M")
    words(x + 150, 220, "150 × 110 mm   /   5.91 × 4.33 in", 12, "Ubuntu-M", INK, True)
    words(x, 211, "Component side", 11, "Ubuntu-R", DIM)
    words(x + 150, 211, "Actual size   /   1:1", 11, "Ubuntu-R", DIM, True)
    if page == 2:
        # Show the hand-applied label over the old J8 rating at (111.55, 39.2) in KiCad.
        c.setFillColor(HexColor("#fff0d2"))
        c.rect((x + 61.55) * mm, (y + 103.8) * mm, 20 * mm, 4 * mm, stroke=0, fill=1)
        words(x + 63, y + 104.85, "J8  NO INPUT", 8, "Ubuntu-M", "#8b260c")
        words(
            x,
            202,
            "R10   620 Ω      /      R17   470 kΩ      /      C11   1 µF",
            10,
            "Ubuntu-M",
            TEAL,
        )
        words(x + 150, 202, "C6   100 nF      /      D2 and C5   empty", 10, "Ubuntu-R", INK, True)
    for a, p in [(x, -1), (x + 150, 1)]:
        for b, q in [(y, -1), (y + 110, 1)]:
            line(a + p * 2, b, a + p * 5, b)
            line(a, b + q * 2, a, b + q * 5)
    words(
        x,
        75,
        "J8 now serves as a USB voltage test point. Cover the old rating on both faces."
        if page == 1
        else "On the solder side, an insulated wire connects Pico pin 40 (VBUS) to square pad J8.1.",
        10,
        "Ubuntu-M",
        TEAL,
    )
    line(x, 68, x + 150, 68, 0.24, TEAL)
    words(x, 62, "SCALE CHECK", 9, "Ubuntu-M", TEAL)
    words(
        x + 150,
        62,
        "Mounting centers   141.5 × 101.5 mm   /   5.571 × 3.996 in",
        10,
        "Ubuntu-R",
        DIM,
        True,
    )
    # Separate rulers let either unit check the print at an exact whole number.
    line(x, 52, x + 4 * 25.4, 52, 0.21, INK)
    for k in range(33):
        tick = 2.6 if not k % 8 else 1.9 if not k % 4 else 1.2
        mark = x + k * 25.4 / 8
        line(mark, 52, mark, 52 + tick, 0.22 if not k % 8 else 0.13, INK)
        if not k % 8:
            c.setFont("UbuntuMono-R", 8.5)
            c.setFillColor(HexColor(INK))
            c.drawCentredString(mark * mm, 56 * mm, str(k // 8))
    words(x + 150, 53, "4 in", 12, "Ubuntu-M", INK, True)
    line(x, 48, x + 100, 48, 0.21, INK)
    for k in range(101):
        tick = 3.4 if not k % 10 else 2.35 if not k % 5 else 1.25
        line(x + k, 48, x + k, 48 - tick, 0.22 if not k % 10 else 0.13, INK)
        if not k % 10:
            c.setFont("UbuntuMono-R", 8.5)
            c.setFillColor(HexColor(INK))
            c.drawCentredString((x + k) * mm, 41 * mm, str(k))
    words(x + 150, 43, "100 mm", 12, "Ubuntu-M", INK, True)
    words(
        x,
        32,
        "Print one-sided at 100%. Verify either scale with a ruler before checking fit.",
        9.5,
        "Ubuntu-R",
        DIM,
    )

    c.showPage()


def build(bare):
    """Validate both renders before replacing the existing print copy."""
    for face in ("Ubuntu-R", "Ubuntu-M", "UbuntuMono-R"):
        pdfmetrics.registerFont(TTFont(face, f"/usr/share/fonts/truetype/ubuntu/{face}.ttf"))
    data = BytesIO()
    pdf = Canvas(data, pagesize=letter, pageCompression=1, invariant=1)
    pdf.setTitle("DAS test fixture   /   Rev K.9   /   Actual size")
    pdf.setAuthor("Sun Chelan Shores")
    sheet(pdf, 1, "Bare PCB", bare)
    sheet(pdf, 2, "Assembled PCB", OUTPUT / "das-fixture-top.png")
    pdf.save()
    with pymupdf.open(stream=data.getvalue(), filetype="pdf") as doc:
        if len(doc) != 2 or any(len(p.get_image_info()) != 1 for p in doc):
            raise ValueError("Expected two sheets with one board per page")
    (OUTPUT / "pdf/das-fixture-color.pdf").write_bytes(data.getvalue())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bare", type=Path, help="Component-side PNG rendered without models")
    build(parser.parse_args().bare)
