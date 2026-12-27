"""Lay out the homeowner illustrations without altering any of the site photographs."""

from io import BytesIO
from pathlib import Path

import pymupdf
from reportlab.lib import colors
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Flowable, Image, Table, TableStyle

from tools.build_homeowner_guide import INK, TEAL, STYLES

ROOT = Path(__file__).resolve().parents[1]
PANEL = "docs/engineering/references/lakeside-panel/"
PHOTOS = {
    "OVERHEAD": "docs/images/homeowner/route-overhead.jpg",
    "DOWNHILL": "docs/images/homeowner/road-downhill.jpg",
    "BED": "docs/images/homeowner/sand-filter-bed.jpg",
    "ENTRANCE": "docs/images/homeowner/access-road.jpg",
    "OUTSIDE": "docs/images/homeowner/uphill-outside.jpg",
    "INSIDE": "docs/images/homeowner/uphill-inside.jpg",
    "HOMES": "docs/images/houses-from-lake.png",
    "COVERS": "docs/images/houses-from-above.png",
    "LIGHTS": PANEL + "lakeside-installed-enclosures.jpg",
    "ALARMS": PANEL + "lakeside-separate-meter-and-alarm-enclosure.jpeg",
}
DRAWINGS = {
    name: f"docs/images/homeowner/{name}.svg"
    for name in ("two-pumps", "route", "floats", "sand-bed")
}
ARTWORK = {**PHOTOS, **DRAWINGS}
PHOTO_ROWS = {
    "ROAD": ("ENTRANCE", "DOWNHILL"),
    "UPHILL": ("BED", "OUTSIDE", "INSIDE"),
}


def illustration(name: str, width: float) -> Flowable:
    """Read the reviewed asset at its natural aspect ratio, honoring camera rotation."""
    if name in PHOTO_ROWS:
        return PhotoRow(width * 0.93 if name == "ROAD" else width, PHOTO_ROWS[name])
    if name == "TRENCH":
        return SharedTrench(width)
    path = ROOT / ARTWORK[name]
    if name == "HOMES":
        return Image(str(path), width=width, height=width * 350 / 1051)
    if name == "COVERS":
        return CoverPhoto(width)
    if name == "route":
        width *= 0.89
    with pymupdf.open(path) as source:
        page = source[0]
        # Render the large camera originals only at their printed size.
        size = width * 0.46 if name in PHOTOS else width
        scale = size * 3 / page.rect.width
        picture = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale))
    data = BytesIO(picture.tobytes("jpeg", jpg_quality=94) if name in PHOTOS else picture.tobytes())
    if name in PHOTOS:
        return PanelPhoto(width, name, ImageReader(data))
    return Image(data, width=width, height=width * picture.height / picture.width)


def route_spread(width: float, notes: list[Flowable]) -> Table:
    """Keep the complete aerial and its reading guide side by side."""
    photo = OverheadRoute(width * 0.53)
    table = Table([[photo, notes]], colWidths=[photo.width, width - photo.width])
    table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (0, 0), 0),
                ("LEFTPADDING", (1, 0), (1, 0), 16),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    return table


def photo_label(
    c: Canvas,
    text: str,
    x: float,
    y: float,
    *,
    target: tuple[float, float] | None = None,
) -> None:
    """Keep a dark label legible over light soil, shadow or open water."""
    size = STYLES["body"].fontSize
    c.setFont("Guide-Bold", size)
    width = c.stringWidth(text, "Guide-Bold", size) + 12
    if target:
        for color, thickness in ((INK, 4), (colors.white, 2)):
            c.setStrokeColor(color)
            c.setLineWidth(thickness)
            c.line(x + width / 2, y + 9, *target)
    c.setLineWidth(1)
    c.setStrokeColor(colors.white)
    c.setFillColor(INK)
    c.roundRect(x, y, width, 18, 3, stroke=1, fill=1)
    c.setFillColor(colors.white)
    c.drawCentredString(x + width / 2, y + 5, text)


class OverheadRoute(Flowable):
    """Place the HOA's route and landmarks on the north-up aerial."""

    # Print coordinates from the lower left, with no GPS data in the guide.
    # Recheck all 22 bends and both filter locations if the photo extent changes.
    route = (
        (151, 103),
        (149, 80),
        (136, 82),
        (139, 117),
        (134, 117),
        (144, 181),
        (144, 206),
        (143, 224),
        (145, 246),
        (149, 273),
        (153, 302),
        (153, 312),
        (151, 334),
        (151, 364),
        (149, 384),
        (132, 390),
        (128, 408),
        (120, 419),
        (121, 430),
        (118, 444),
        (116, 465),
        (110, 466),
    )

    def __init__(self, width: float) -> None:
        """Keep the 19:36 frame used to locate the equipment."""
        super().__init__()
        self.width = width
        self.height = width * 36 / 19

    def draw(self) -> None:
        """Keep the blue line distinct from both the pavement and the hillside."""
        c = self.canv
        c.saveState()
        c.scale(self.width / 273.6, self.width / 273.6)
        self.draw_route(c)
        photo_label(c, "Sun Chelan Shores’ filter", 12, 486, target=(110, 466))
        photo_label(c, "JROC’s filter", 9, 428, target=(112, 447))
        photo_label(c, "Control panel", 177, 439, target=(119, 449))
        photo_label(c, "Lake Chelan", 187, 268)
        photo_label(c, "Lakeshore Road", 12, 226, target=(148, 228))
        photo_label(c, "Our tanks", 9, 95, target=(151, 103))
        photo_label(c, "JROC homes", 30, 25, target=(156, 37))
        c.setFillColor(colors.white)
        c.setFont("Guide-Bold", STYLES["body"].fontSize)
        c.drawCentredString(249, 477, "N")
        c.setStrokeColor(colors.white)
        c.setLineWidth(2)
        c.lines([(249, 490, 249, 508), (244, 500, 249, 508), (254, 500, 249, 508)])
        c.restoreState()

    def draw_route(self, c: Canvas) -> None:
        """Use the same photo and pipe alignment in both orientations."""
        c.drawImage(str(ROOT / ARTWORK["OVERHEAD"]), 0, 0, 273.6, 518.4)
        path = c.beginPath()
        path.moveTo(*self.route[0])
        for point in self.route[1:]:
            path.lineTo(*point)
        c.setLineJoin(1)
        for color, thickness in ((colors.white, 4.5), (colors.dodgerblue, 2.5)):
            c.setStrokeColor(color)
            c.setLineWidth(thickness)
            c.drawPath(path)
        c.setFillColor(colors.dodgerblue)
        c.setStrokeColor(colors.white)
        c.setLineWidth(1.5)
        for point in (self.route[0], self.route[-1]):
            c.circle(*point, 4, stroke=1, fill=1)


class SharedTrench(OverheadRoute):
    """Show the separate ends of the two lines with the lake below the road."""

    def __init__(self, width: float) -> None:
        """Fit the central strip of the same USDA photo above the route sketch."""
        super().__init__(width)
        self.height = width * 188 / 518.4

    def draw(self) -> None:
        """Rotate the map and pipes together, then add upright labels for this view."""
        c = self.canv
        c.saveState()
        c.scale(self.width / 518.4, self.width / 518.4)
        c.saveState()
        frame = c.beginPath()
        frame.rect(0, 0, 518.4, 188)
        c.clipPath(frame, stroke=0)
        c.translate(0, 232)
        c.rotate(-90)
        self.draw_route(c)
        self.draw_jroc(c)
        c.restoreState()

        photo_label(c, "JROC", 10, 25, target=(36, 74))
        photo_label(c, "Sun Chelan Shores", 76, 25, target=(104, 76))
        photo_label(c, "Road crossing", 51, 143, target=(117, 95))
        photo_label(c, "Shared trench", 186, 143, target=(234, 88))
        photo_label(c, "JROC’s filter", 304, 138, target=(442, 121))
        photo_label(c, "Sun Chelan Shores’ filter", 356, 164, target=(465, 127))
        photo_label(c, "Lake Chelan", 224, 20)
        c.restoreState()

    def draw_jroc(self, c: Canvas) -> None:
        """Mark JROC's two short runs outside the common trench in photo coordinates."""
        c.saveState()
        homes, beds = (153, 37), (113, 447)
        branches = [(homes, self.route[1]), (beds, self.route[-3])]
        c.setLineWidth(4.5)
        c.setStrokeColor(colors.white)
        for start, end in branches:
            c.line(*start, *end)
        c.setStrokeColor(INK)
        c.setLineWidth(2.5)
        c.setDash(4, 2)
        for start, end in branches:
            c.line(*start, *end)
        c.setDash()
        c.setFillColor(INK)
        c.setStrokeColor(colors.white)
        c.setLineWidth(1.5)
        for point in (homes, beds):
            c.circle(*point, 4, stroke=1, fill=1)
        c.restoreState()


class PhotoRow(Flowable):
    """Place related site photos side by side, retaining the full frame."""

    def __init__(self, width: float, names: tuple[str, ...]) -> None:
        """Fit one row using the upright aspect ratios of the supplied photos."""
        super().__init__()
        self.width = width
        self.hAlign = "CENTER"
        self.gap = 8
        self.photos: list[tuple[Path, float]] = []
        for name in names:
            path = ROOT / ARTWORK[name]
            with pymupdf.open(path) as source:
                frame = source[0].rect
                self.photos.append((path, frame.width / frame.height))
        available = width - (len(self.photos) - 1) * self.gap
        self.height = available / sum(ratio for _, ratio in self.photos)

    def draw(self) -> None:
        """Keep the original frames together with the same printed height."""
        c = self.canv
        left = 0.0
        for path, aspect in self.photos:
            width = self.height * aspect
            with pymupdf.open(path) as source:
                page = source[0]
                scale = width * 3 / page.rect.width
                image = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale))
            photo = ImageReader(BytesIO(image.tobytes("jpeg", jpg_quality=94)))
            c.drawImage(photo, left, 0, width, self.height)
            if path == ROOT / ARTWORK["BED"]:
                label_filters(c, width, self.height)
            left += width + self.gap


def label_filters(c: Canvas, width: float, height: float) -> None:
    """Point just short of the two rows of caps and the panel in the 2016 view."""
    c.saveState()
    c.scale(width / 195, height / 146)
    photo_label(c, "Sun Chelan Shores", 71, 111, target=(146, 91))
    photo_label(c, "Panel", 8, 91, target=(62, 71))
    photo_label(c, "JROC", 29, 20, target=(62, 55))
    c.restoreState()


class CoverPhoto(Flowable):
    """Point at the row of covers in the overhead photo between the middle houses."""

    def __init__(self, width: float) -> None:
        """Use the reviewed 1112 by 718 photographic frame for the leader line."""
        super().__init__()
        self.width = width
        self.height = width * 718 / 1112

    def draw(self) -> None:
        """Place the pointer beside the covers so the reader can still see them."""
        c = self.canv
        c.scale(self.width / 516, self.width / 516)
        c.drawImage(str(ROOT / PHOTOS["COVERS"]), 0, 0, 516, 516 * 718 / 1112)
        c.setFillColor(INK)
        c.setStrokeColor(colors.white)
        c.setLineWidth(1.5)
        c.roundRect(34, 141, 147, 29, 6, stroke=1, fill=1)
        c.setFillColor(colors.white)
        c.setFont("Guide-Bold", STYLES["body"].fontSize)
        c.drawCentredString(107, 151, "Tank access covers")
        for ink, size in ((colors.white, 5), (INK, 2)):
            c.setStrokeColor(ink)
            c.setLineWidth(size)
            c.line(181, 155, 309, 155)
            c.line(303, 150, 309, 155)
            c.line(303, 160, 309, 155)


class PanelPhoto(Flowable):
    """Match the notes alongside each photograph to the visible rows of lamps."""

    def __init__(self, width: float, name: str, photo: ImageReader) -> None:
        """Store the upright photograph and reserve the right side for its legend."""
        super().__init__()
        self.width = width
        self.height = width * 0.46 * 4 / 3
        self.photo = photo
        self.name = name

    def draw(self) -> None:
        """Use the same point coordinates for the photograph and its leader lines."""
        c = self.canv
        c.scale(self.width / 516, self.width / 516)
        c.drawImage(self.photo, 0, 0, 237, 316)
        if self.name == "LIGHTS":
            note(
                c,
                266,
                289,
                "Blue lights",
                "Each pump has its own light.",
                "They can be hard to see in sunlight.",
            )
            note(
                c,
                228,
                210,
                "Red lights",
                "Read the label below the red light.",
                "Tell the plumber exactly what it says.",
            )
            note(
                c,
                108,
                129,
                "Green LEAD and amber LAG",
                "Green can stay on between runs.",
                "A few minutes of amber can be normal.",
                "If amber stays on or keeps returning,",
                "the next page explains when to call.",
            )
            note(
                c,
                11,
                39,
                "SILENCE ALARM",
                "Red button on the lower cabinet.",
                "It quiets the horn.",
            )
        else:
            note(
                c,
                218,
                230,
                "Which pump?",
                "The blue light on the left is for Pump 1.",
                "The one on the right is for Pump 2.",
            )
            note(
                c,
                149,
                161,
                "Three red alarm lights",
                "The middle one is HIGH LEVEL ALARM.",
                "The one on the right is LOW LEVEL.",
            )
            note(
                c,
                93,
                100,
                "RESET buttons",
                "These are separate from the red",
                "SILENCE ALARM button below this box.",
            )


def note(c: Canvas, y: float, text_y: float, title: str, *lines: str) -> None:
    """Align each pointer with its equipment row while keeping nearby notes apart."""
    c.setStrokeColor(TEAL)
    c.setFillColor(TEAL)
    c.setLineWidth(1.5)
    c.circle(243, y, 2.5, fill=1, stroke=0)
    c.line(243, y, 267, text_y + 4)
    c.setFont("Guide-Bold", STYLES["body"].fontSize)
    c.drawString(274, text_y, title)
    c.setFont("Guide", STYLES["body"].fontSize)
    c.setFillColor(INK)
    for index, line in enumerate(lines):
        c.drawString(274, text_y - 16 - 14 * index, line)
