#!/usr/bin/env python3
"""Render authoritative Markdown audience guides to PDF with optional preview images."""

from functools import lru_cache
from io import BytesIO
import argparse
import configparser
import html
from pathlib import Path
import re
import sys

import pymupdf
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Flowable,
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.guide_fingerprints import build_root

OUT = build_root(ROOT) / "guides"
SOURCES = ROOT / "docs/sources"
PREVIEW = build_root(ROOT) / "previews"
# Editable appearance settings shared by every reader PDF builder.
STYLE_FILE = ROOT / "docs/guides/pdf-style.ini"
# ReportLab's fixed inner padding on each side of a page frame; not an appearance setting.
FRAME_PADDING = 6
FONT_NAMES = {"regular": "Guide", "bold": "Guide-Bold", "mono": "Guide-Mono"}
PARAGRAPHS = {
    "title": "title",
    "heading": "head",
    "body": "body",
    "list": "list",
    "table text": "cell",
    "message example": "sms",
    "caption": "quote",
}
PARAGRAPH_KEYS = {
    "font": "fontName",
    "size": "fontSize",
    "leading": "leading",
    "color": "textColor",
    "background": "backColor",
    "space_before": "spaceBefore",
    "space_after": "spaceAfter",
    "left_indent": "leftIndent",
    "right_indent": "rightIndent",
    "bullet_indent": "bulletIndent",
    "padding": "borderPadding",
    "align": "alignment",
    "keep_with_next": "keepWithNext",
}
FIXED_SECTIONS = {
    "colors": {"ink", "teal", "gray", "light", "rule"},
    "fonts": {"folder", "regular", "bold", "mono"},
    "page": {"width", "height", "left_margin", "right_margin", "top_margin", "bottom_margin"},
    "inline text": {"code_font", "code_size", "code_color", "link_color"},
    "tables": {
        "cell_padding_sides",
        "cell_padding_top_bottom",
        "heading_line_width",
        "row_line_width",
        "grid_line_width",
        "space_after",
    },
    "figures": {"space_after"},
    "footer": {"font", "size", "color", "line_color"},
    "notebook guides": {
        "body_size",
        "body_leading",
        "table_text_size",
        "table_text_leading",
        "top_margin",
        "cell_padding_top_bottom",
        "message_gap",
    },
}
ALIGNMENTS = {"left": 0, "center": 1, "right": 2, "justify": 4}


class StyleSettings:
    # Read the appearance file and reject unknown, missing or misspelled entries.
    def __init__(self, path=STYLE_FILE):
        self.path = path
        self.parser = configparser.ConfigParser(interpolation=None)
        try:
            with path.open(encoding="utf-8-sig") as handle:
                self.parser.read_file(handle)
        except (OSError, configparser.Error) as exc:
            raise SystemExit(f"PDF style settings: {exc}") from exc
        problems = [
            f"missing section [{name}]"
            for name in [*FIXED_SECTIONS, *PARAGRAPHS]
            if not self.parser.has_section(name)
        ]
        for section in self.parser.sections():
            allowed = FIXED_SECTIONS.get(section) or (
                set(PARAGRAPH_KEYS) if section in PARAGRAPHS else None
            )
            if allowed is None:
                problems.append(f"unknown section [{section}]")
                continue
            problems += [
                f'[{section}] unknown setting "{key}"'
                for key in self.parser[section]
                if key not in allowed
            ]
            if section in FIXED_SECTIONS:
                problems += [
                    f'[{section}] missing "{key}"'
                    for key in sorted(allowed - set(self.parser[section]))
                ]
        if problems:
            self.fail("\n  ".join(problems))

    # Stop the build with a message naming the settings file.
    def fail(self, message):
        raise SystemExit(f"{self.path}:\n  {message}")

    # Return one setting exactly as written, without surrounding spaces.
    def text(self, section, key):
        return self.parser[section][key].strip()

    # Return a size or distance in points.
    def number(self, section, key):
        value = self.text(section, key)
        try:
            return float(value) if "." in value else int(value)
        except ValueError:
            self.fail(f"[{section}] {key} = {value} is not a number")

    # Return a #RRGGBB color, resolving names defined in [colors].
    def hex(self, section, key):
        value = self.text(section, key)
        if section != "colors" and value in self.parser["colors"]:
            section, key = "colors", value
            value = self.text(section, key)
        if not re.fullmatch(r"#[0-9A-Fa-f]{6}", value):
            self.fail(f"[{section}] {key} = {value} is not a #RRGGBB color or a [colors] name")
        return value

    # Return a color object for drawing and paragraph styles.
    def color(self, section, key):
        return colors.HexColor(self.hex(section, key))

    # Map regular/bold/mono to the registered guide fonts, or accept a built-in PDF font.
    def font(self, section, key):
        value = self.text(section, key)
        if value in FONT_NAMES:
            return FONT_NAMES[value]
        if value in pdfmetrics.standardFonts:
            return value
        self.fail(f"[{section}] {key} = {value} is not regular, bold, mono or a built-in PDF font")

    # Build one paragraph style from its settings section; omitted entries keep library defaults.
    def paragraph(self, section):
        options = {}
        for key in self.parser[section]:
            if key == "font":
                value = self.font(section, key)
            elif key in ("color", "background"):
                value = self.color(section, key)
            elif key == "align":
                value = ALIGNMENTS.get(self.text(section, key))
                if value is None:
                    self.fail(f"[{section}] align must be one of: " + ", ".join(ALIGNMENTS))
            elif key == "keep_with_next":
                try:
                    value = self.parser[section].getboolean(key)
                except ValueError:
                    self.fail(f"[{section}] keep_with_next must be yes or no")
            else:
                value = self.number(section, key)
            options[PARAGRAPH_KEYS[key]] = value
        return ParagraphStyle(PARAGRAPHS[section], **options)


SETTINGS = StyleSettings()
INK, TEAL, GRAY, LIGHT, RULE = (
    SETTINGS.color("colors", name) for name in ("ink", "teal", "gray", "light", "rule")
)
FONT = Path(SETTINGS.text("fonts", "folder"))
for name, key in FONT_NAMES.items():
    pdfmetrics.registerFont(TTFont(key, str(FONT / SETTINGS.text("fonts", name))))
pdfmetrics.registerFontFamily(
    "Guide", normal="Guide", bold="Guide-Bold", italic="Guide", boldItalic="Guide-Bold"
)
STYLES = {PARAGRAPHS[section]: SETTINGS.paragraph(section) for section in PARAGRAPHS}
CELL_SIDES = SETTINGS.number("tables", "cell_padding_sides")
# Usable text width and its edges follow the page size and margins in the settings file.
LEFT_EDGE = SETTINGS.number("page", "left_margin") + FRAME_PADDING
RIGHT_EDGE = (
    SETTINGS.number("page", "width") - SETTINGS.number("page", "right_margin") - FRAME_PADDING
)
WIDTH = RIGHT_EDGE - LEFT_EDGE


# Scale reference proportions (drawn for the original 516-point width) to the current text width.
def columns(*parts):
    total = sum(parts)
    return [WIDTH * part / total for part in parts]


# Built-in pictures were drawn for a 516-point text width; scale them to the current width.
FIGURE_SCALE = WIDTH / 516


# Apply the denser Plumber, Electrical and Monitor guide values to the shared styles.
def use_notebook_layout():
    STYLES["body"].fontSize = SETTINGS.number("notebook guides", "body_size")
    STYLES["body"].leading = SETTINGS.number("notebook guides", "body_leading")
    STYLES["cell"].fontSize = SETTINGS.number("notebook guides", "table_text_size")
    STYLES["cell"].leading = SETTINGS.number("notebook guides", "table_text_leading")


# Return a page template using the shared paper size and margins.
def page_template(target, top_margin=None, **metadata):
    return SimpleDocTemplate(
        str(target),
        pagesize=(SETTINGS.number("page", "width"), SETTINGS.number("page", "height")),
        leftMargin=SETTINGS.number("page", "left_margin"),
        rightMargin=SETTINGS.number("page", "right_margin"),
        topMargin=SETTINGS.number("page", "top_margin") if top_margin is None else top_margin,
        bottomMargin=SETTINGS.number("page", "bottom_margin"),
        **metadata,
    )


# PDF fonts need a small vector-derived substitute for the weekly updates clock.
@lru_cache(maxsize=1)
def updates_symbol():
    target = build_root(ROOT) / "message-symbols" / "updates.png"
    target.parent.mkdir(parents=True, exist_ok=True)
    with pymupdf.open(ROOT / "docs/images/symbols" / "updates.svg") as image:
        image[0].get_pixmap(matrix=pymupdf.Matrix(3, 3), alpha=True).save(target)
    size = f"{STYLES['sms'].fontSize * 1.2:g}"  # emoji slightly larger than the message text
    return '<img src="' + str(target) + '" width="' + size + '" height="' + size + '" valign="-2"/>'


# Escape source text while retaining safe emphasis and clickable reference links.
def markup(text):
    value = html.escape(text)
    if "🕒" in value:
        value = value.replace("🕒", updates_symbol())
    value = value.replace("\u3000", "&#160;&#160;")
    value = re.sub(
        r"\[([^\]]+)\]\((https?://[^)]+)\)",
        r'<link href="\2" color="' + SETTINGS.hex("inline text", "link_color") + r'">\1</link>',
        value,
    )
    value = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", value)
    code = (
        f'<font name="{SETTINGS.font("inline text", "code_font")}" '
        f'size="{SETTINGS.number("inline text", "code_size")}" '
        f'color="{SETTINGS.hex("inline text", "code_color")}">'
    )
    return re.sub(r"`([^`]+)`", lambda match: code + match.group(1) + "</font>", value)


# Add a quiet footer and a repeated publication identity outside the reading area.
def footer(canvas, doc):
    # The footer sits inside the bottom margin, aligned with the text edges.
    bottom = SETTINGS.number("page", "bottom_margin")
    canvas.setStrokeColor(SETTINGS.color("footer", "line_color"))
    canvas.line(LEFT_EDGE, bottom - 14, RIGHT_EDGE, bottom - 14)
    canvas.setFillColor(SETTINGS.color("footer", "color"))
    canvas.setFont(SETTINGS.font("footer", "font"), SETTINGS.number("footer", "size"))
    canvas.drawString(LEFT_EDGE, bottom - 28, doc.title)
    canvas.drawRightString(RIGHT_EDGE, bottom - 28, str(doc.page))


class ConnectionPicture(Flowable):
    # Keep the router detail and laptop instructions together above the setup steps.
    def __init__(self) -> None:
        super().__init__()
        self.width = WIDTH
        self.height = 154 * FIGURE_SCALE

    def draw(self) -> None:
        """Show ETH0 relative to PWR so a rotated installation is still recognizable."""
        with pymupdf.open(ROOT / "docs/images/icr-3241w-service-port.svg") as detail:
            page = detail[0]
            scale = 284 * 4 / page.rect.width
            picture = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale))
        canvas = self.canv
        canvas.saveState()
        canvas.scale(FIGURE_SCALE, FIGURE_SCALE)
        canvas.drawImage(
            ImageReader(BytesIO(picture.tobytes("png"))),
            0,
            6,
            width=284,
            height=284 * picture.height / picture.width,
        )
        canvas.setFillColor(TEAL)
        canvas.setFont("Guide-Bold", 13)
        canvas.drawString(302, 111, "Connect your laptop to ETH0")
        canvas.setFillColor(GRAY)
        canvas.setFont("Guide", 10)
        canvas.drawString(302, 90, "Even if the router is mounted sideways,")
        canvas.drawString(302, 75, "use the Ethernet socket nearest the")
        canvas.drawString(302, 60, "green power connector (PWR).")
        canvas.drawString(302, 33, "ICR-3241W front panel detail")
        canvas.restoreState()


class TankFlow(Flowable):
    # Reserve a compact strip for the Lakeside tank sequence.
    def __init__(self):
        super().__init__()
        self.width, self.height = WIDTH, 50 * FIGURE_SCALE

    # Show separate treatment tanks sharing a gravity manifold with the dosing tank.
    def draw(self):
        canvas = self.canv
        canvas.scale(FIGURE_SCALE, FIGURE_SCALE)
        canvas.setFont("Guide-Bold", 9)
        canvas.setStrokeColor(RULE)
        for x in (10, 116, 222):
            canvas.setFillColor(LIGHT)
            canvas.roundRect(x, 22, 90, 25, 5, stroke=1, fill=1)
            canvas.setFillColor(INK)
            canvas.drawCentredString(x + 45, 31, "Septic tank")
            canvas.setStrokeColor(TEAL)
            canvas.line(x + 45, 22, x + 45, 12)
        canvas.line(55, 12, 410, 12)
        canvas.line(410, 12, 404, 16)
        canvas.line(410, 12, 404, 8)
        canvas.setFillColor(TEAL)
        canvas.roundRect(414, 4, 102, 43, 5, stroke=1, fill=1)
        canvas.setFillColor(colors.white)
        canvas.drawCentredString(465, 29, "Lakeside")
        canvas.drawCentredString(465, 17, "dosing tank")
        canvas.setFillColor(INK)
        canvas.setFont("Guide", 8)
        canvas.drawCentredString(200, 0, "Shared gravity pipe")


CONTACT_TABLES = {
    "[[CONTACT_GUEST]]": (
        ("Contact", "Name", "Phone number"),
        ("Primary Contact", "Backup Contact"),
        (122, 214, 180),
    ),
    "[[CONTACT_PLUMBER]]": (
        ("Date", "Plumber / company and contact", "Phone / alternate"),
        ("",) * 3,
    ),
    "[[CONTACT_PUMPING]]": (
        ("Date", "Pumping service and contact", "Phone / alternate"),
        ("",) * 3,
    ),
    "[[CONTACT_OWNER]]": (
        ("Date", "Name / advance-notice contact", "Text number / alternate", "Gate combination"),
        ("",) * 3,
        (64, 190, 152, 110),
    ),
    "[[CONTACT_JROC]]": (("Date", "Name", "Phone / alternate"), ("",) * 3),
    "[[CONTACT_LAKESIDE]]": (("Monitor", "Cellphone number", "Carrier"), ("Lakeside",)),
    "[[CONTACT_SAND_FILTER]]": (("Monitor", "Cellphone number", "Carrier"), ("Sand Filter",)),
}


# Give printed contact entries consistent columns and space for handwriting.
def contact_card(labels, entries, widths=(88, 248, 180)):
    rows = [[Paragraph(text, STYLES["cell"]) for text in labels]]
    rows.extend(
        [[Paragraph(entry, STYLES["cell"])] + [""] * (len(labels) - 1) for entry in entries]
    )
    table = Table(
        rows,
        colWidths=columns(*widths),
        rowHeights=[23] + [22 if len(entries) == 3 else 26] * len(entries),
    )
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), LIGHT),
                ("GRID", (0, 0), (-1, -1), SETTINGS.number("tables", "grid_line_width"), RULE),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), CELL_SIDES),
            ]
        )
    )
    return table


# Render one Markdown table with enough width for command syntax and short descriptions.
def markdown_table(lines):
    data = []
    for line in lines:
        cells = [part.strip() for part in line.strip("|").split("|")]
        if all(re.fullmatch(r":?-+:?", cell) for cell in cells):
            continue
        data.append([Paragraph(markup(cell), STYLES["cell"]) for cell in cells])
    table = Table(
        data,
        colWidths=columns(174, 342) if len(data[0]) == 2 else columns(174, 192, 150),
        repeatRows=1,
        hAlign="LEFT",
    )
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), LIGHT),
                (
                    "LINEBELOW",
                    (0, 0),
                    (-1, 0),
                    SETTINGS.number("tables", "heading_line_width"),
                    RULE,
                ),
                ("LINEBELOW", (0, 1), (-1, -1), SETTINGS.number("tables", "row_line_width"), RULE),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), CELL_SIDES),
                ("RIGHTPADDING", (0, 0), (-1, -1), CELL_SIDES),
                (
                    "TOPPADDING",
                    (0, 0),
                    (-1, -1),
                    SETTINGS.number("tables", "cell_padding_top_bottom"),
                ),
                (
                    "BOTTOMPADDING",
                    (0, 0),
                    (-1, -1),
                    SETTINGS.number("tables", "cell_padding_top_bottom"),
                ),
            ]
        )
    )
    return table


def guide_block(tag: str) -> list[Flowable]:
    """Place a named illustration, contact form or live message example."""
    if tag in CONTACT_TABLES:
        return [contact_card(*CONTACT_TABLES[tag])]
    if tag == "[[TANK_FLOW]]":
        return [TankFlow()]
    if tag == "[[CONNECTION]]":
        return [ConnectionPicture()]
    if tag.startswith("[[ART:"):
        from tools.homeowner_figures import illustration

        picture = illustration(tag[6:-2], WIDTH)
        return [picture, Spacer(1, SETTINGS.number("figures", "space_after"))]
    if tag == "[[SYSTEM_IMAGE]]":
        width = WIDTH * 444 / 516
        return [
            Image(
                str(ROOT / "docs/images/septic-system-overview.png"),
                width=width,
                height=width * 296 / 444,
            ),
            Spacer(1, SETTINGS.number("figures", "space_after")),
        ]

    from tools.guide_examples import sms_examples
    from core.sms_text import alarm_message

    examples = {
        "[[STATUS_EXAMPLE]]": "STATUS NORMAL",
        "[[STATUS_DURING]]": "STATUS HIGH",
        "[[STATUS_AFTER]]": "STATUS AFTER",
    }
    if tag == "[[WARNING_EXAMPLE]]":
        text = alarm_message("high_water", "raise")
    elif tag in examples:
        text = sms_examples()[examples[tag]]
    else:
        raise ValueError(f"Unknown guide block: {tag}")
    return [Paragraph(markup(text.rstrip("\n")).replace("\n", "<br/>"), STYLES["sms"])]


def route_page(lines: list[str], start: int) -> tuple[Table, int]:
    """Use the rest of this sheet as Markdown beside the tall aerial."""
    from tools.homeowner_figures import route_spread

    end = start
    while end < len(lines) and lines[end] != "<!-- pagebreak -->":
        end += 1
    notes = parse("\n".join(lines[start:end]))
    return route_spread(WIDTH, notes), end


# Convert the deliberately small source syntax into readable, paginated flowables.
def parse(source):
    # Keep editorial markers invisible and recognize page breaks beside edited prose.
    source = re.sub(r"<!--\s*pagebreak\s*-->", "\n\n<!-- pagebreak -->\n\n", source)
    source = re.sub(r"<!--(?! pagebreak -->).*?-->", "", source, flags=re.S)
    lines = source.splitlines()
    flow = []
    index = 0
    while index < len(lines):
        line = lines[index].strip()
        index += 1
        if not line:
            continue
        if line == "<!-- pagebreak -->":
            flow.append(PageBreak())
        elif line == "[[ROUTE_MAP]]":
            aerial, index = route_page(lines, index)
            flow.append(aerial)
        elif line.startswith("[[") and line.endswith("]]"):
            flow.extend(guide_block(line))
        elif line.startswith("# "):
            flow.append(Paragraph(markup(line[2:]), STYLES["title"]))
        elif line.startswith(("## ", "### ")):
            flow.append(Paragraph(markup(line.split(" ", 1)[1]), STYLES["head"]))
        elif line.startswith("|"):
            group = [line]
            while index < len(lines) and lines[index].startswith("|"):
                group.append(lines[index])
                index += 1
            flow.extend(
                [markdown_table(group), Spacer(1, SETTINGS.number("tables", "space_after"))]
            )
        elif re.match(r"^(\d+\. |[-] )", line):
            prefix, text = re.split(r" ", line, maxsplit=1)
            flow.append(
                Paragraph(markup(text), STYLES["list"], bulletText="•" if prefix == "-" else prefix)
            )
        else:
            quote = line.startswith("> ")
            text = line[2:] if quote else line
            while index < len(lines) and lines[index].strip():
                text += " " + lines[index].strip()
                index += 1
            flow.append(Paragraph(markup(text), STYLES["quote" if quote else "body"]))
    return flow


# Keep each short HOA subsection/procedure together without changing other guide layouts.
def hoa_sections(flow):
    result = []
    group = []
    for item in flow:
        boundary = isinstance(item, PageBreak) or (
            isinstance(item, Paragraph) and item.style.name in ("head", "title")
        )
        title_only = (
            len(group) == 1 and isinstance(group[0], Paragraph) and group[0].style.name == "title"
        )
        if boundary and group and not (title_only and not isinstance(item, PageBreak)):
            result.append(KeepTogether(group))
            group = []
        if isinstance(item, PageBreak):
            result.append(item)
        else:
            group.append(item)
    if group:
        result.append(KeepTogether(group))
    return result


def page_numbers(source: str, headings: dict[str, int]) -> str:
    """Resolve printed references from guide headings, including the notebook index."""

    def number(match: re.Match) -> str:
        """Refuse an outdated reference before issuing the PDF."""
        heading = match.group(1)
        if heading not in headings:
            raise ValueError(f"Unknown homeowner guide heading: {heading}")
        return str(headings[heading])

    return re.sub(r"\[\[page:([^\]]+)\]\]", number, source)


def homeowner_headings(source: str) -> dict[str, int]:
    """Number the deliberately separated guide sheets that have printed references."""
    if "[[page:" not in source:
        return {}
    pages = re.split(r"<!--\s*pagebreak\s*-->", source)
    headings = [page.strip().splitlines()[0] for page in pages]
    if any(not title.startswith("# ") for title in headings) or len(set(headings)) != len(pages):
        raise ValueError("Each homeowner sheet needs one unique main heading at the top")
    return {title[2:]: index for index, title in enumerate(headings, 1)}


# Build and preview each issued PDF without overwriting its editable source.
def build(name, title, output=None):
    from tools.check_guide_contracts import require

    require(system_only=name != "software-maintainer-reference")
    target = (output or OUT) / (name + ".pdf")
    source = (SOURCES / (name + ".md")).read_text()
    # Keep HOA footer/metadata aligned when its editable title changes.
    if name == "hoa-system-operating-manual":
        title = next(
            (line[2:].strip() for line in source.splitlines() if line.startswith("# ")), title
        )
    doc = page_template(target, title=title, author="Sun Chelan Shores HOA", subject=title)
    headings = homeowner_headings(source) if name == "hoa-system-operating-manual" else {}
    flow = parse(page_numbers(source, headings))
    if name == "hoa-system-operating-manual":
        flow = hoa_sections(flow)
    doc.build(flow, onFirstPage=footer, onLaterPages=footer)
    if name == "hoa-system-operating-manual":
        # Keep the print illustration crisp without shipping an unnecessarily large PDF.
        optimized = target.with_suffix(".optimized.pdf")
        with pymupdf.open(target) as document:
            if headings:
                if len(document) != len(headings):
                    raise ValueError("Homeowner text overflowed a sheet. Review the page breaks.")
                for heading, number in headings.items():
                    if heading not in " ".join(document[number - 1].get_text().split()):
                        raise ValueError(f"Review homeowner page {number}: {heading}")
                document.set_toc([[1, title, page] for title, page in headings.items()])
            document.rewrite_images(dpi_threshold=210, dpi_target=200, quality=90)
            document.save(optimized, garbage=4, deflate=True)
        optimized.replace(target)
    with pymupdf.open(target) as pages:
        for index, page in enumerate(pages):
            page.get_pixmap(matrix=pymupdf.Matrix(1.1, 1.1)).save(
                PREVIEW / f"{name}-{index + 1}.png"
            )
        print(
            f"{name}: {len(pages)} pages; "
            f"{sum(len(page.get_text().split()) for page in pages)} words"
        )


# Render the requested Markdown sources into the guide builder's staging folder.
def main():
    titles = {
        "hoa-system-operating-manual": "HOA Septic System Guide",
        "guest-handout": "Guest Handout",
        "software-maintainer-reference": "Software Maintainer Reference",
    }
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("names", nargs="+", choices=titles)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    PREVIEW.mkdir(parents=True, exist_ok=True)
    for name in args.names:
        build(name, titles[name], args.output)


if __name__ == "__main__":
    main()
