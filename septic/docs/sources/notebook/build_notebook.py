"""Build the trade and monitor guides."""

import argparse
import json
import os
import re
import subprocess
import sys
from collections.abc import Iterator
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf
from reportlab.platypus import Flowable, Image, KeepTogether, Paragraph, Spacer, Table

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))
from build_homeowner_guide import (
    ROOT,
    CELL_SIDES,
    FONT,
    FONT_NAMES,
    SETTINGS,
    STYLE_FILE,
    STYLES,
    LIGHT,
    RULE,
    WIDTH,
    columns,
    footer,
    homeowner_headings,
    markup,
    page_numbers,
    page_template,
    parse,
    use_notebook_layout,
)

from tools.guide_fingerprints import build_root, schematic_receipt_checksum

BUILD = build_root(ROOT)
EXPORTS = BUILD / "schematics"
SOURCES = Path(__file__).resolve().parent
MONITOR_RECEIPT_INPUTS = (
    SOURCES / "monitor.txt",
    SOURCES / "monitor_service.txt",
    ROOT / "tools/guide_examples.py",
    ROOT / "core/sms_text.py",
    ROOT / "core/software_version.py",
    ROOT / "core/homeowner_status.py",
)


# A narrow rebuild may change wording, not the shared drawings or Electrical Guide.
def monitor_receipt():
    path = build_root(ROOT) / "schematic-build.json"
    if not path.is_file():
        raise ValueError("Missing schematic receipt; build the service guides first")
    stamp = json.loads(path.read_text())
    allowed = {p.relative_to(ROOT).as_posix() for p in MONITOR_RECEIPT_INPUTS}
    if not allowed <= stamp.keys():
        raise ValueError("Incomplete schematic receipt; rebuild the service guides")
    for name, digest in stamp.items():
        source = ROOT / name
        if name not in allowed and (
            not source.is_file() or schematic_receipt_checksum(ROOT, name) != digest
        ):
            raise ValueError(
                "Shared schematic evidence changed (" + name + "); rebuild the service guides"
            )
    return stamp


# Advance only Monitor-owned evidence after a successful render, retaining verified shared hashes.
def save_monitor_receipt(stamp):
    for path in MONITOR_RECEIPT_INPUTS:
        name = path.relative_to(ROOT).as_posix()
        stamp[name] = schematic_receipt_checksum(ROOT, name)
    path = build_root(ROOT) / "schematic-build.json"
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(stamp, indent=2) + "\n")
    temporary.replace(path)


SCHEMATICS = ROOT / "docs/engineering/monitor-schematic"
# Appearance values live in docs/guides/pdf-style.ini under [notebook guides].
use_notebook_layout()
CELL_TOP_BOTTOM = SETTINGS.number("notebook guides", "cell_padding_top_bottom")
# PyMuPDF names for the built-in PDF fonts the settings file may choose.
BUILT_IN_FONTS = {
    "Helvetica": "helv",
    "Helvetica-Oblique": "heit",
    "Helvetica-Bold": "hebo",
    "Helvetica-BoldOblique": "hebi",
    "Courier": "cour",
    "Courier-Oblique": "coit",
    "Courier-Bold": "cobo",
    "Courier-BoldOblique": "cobi",
    "Times-Roman": "tiro",
    "Times-Italic": "tiit",
    "Times-Bold": "tibo",
    "Times-BoldItalic": "tibi",
    "Symbol": "symb",
    "ZapfDingbats": "zadb",
}
# Text added to appendix pages: page numbers match the footer, sheet titles the headings,
# short reference tags use the heading font at footer size, and notes use body text.
STAMPS = {
    "number": ("footer", "footer", "footer"),
    "tag": ("heading", "footer", "heading"),
    "title": ("heading", "heading", "heading"),
    "note": ("body", "body", "body"),
}


# Write appendix text using the font, size and color named in the appearance settings.
def stamp(page, point, text, role):
    font_section, size_section, color_section = STAMPS[role]
    font = SETTINGS.font(font_section, "font")
    size = (
        STYLES["body"].fontSize if size_section == "body" else SETTINGS.number(size_section, "size")
    )
    color = tuple(int(SETTINGS.hex(color_section, "color")[i : i + 2], 16) / 255 for i in (1, 3, 5))
    if font in BUILT_IN_FONTS:
        page.insert_text(point, text, fontsize=size, fontname=BUILT_IN_FONTS[font], color=color)
    else:
        name = next(key for key, value in FONT_NAMES.items() if value == font)
        page.insert_text(
            point,
            text,
            fontsize=size,
            fontname=font,
            color=color,
            fontfile=str(FONT / SETTINGS.text("fonts", name)),
        )


from tools.guide_examples import sms_examples


def monitor_picture(name: str, width: float) -> Image:
    """Fit the approved picture without clipping controls or retaining camera metadata."""
    path = ROOT / "docs/images" / name
    with pymupdf.open(path) as picture:
        page = picture[0]
        scale = width * 3 / page.rect.width
        pixels = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale))
    return Image(
        BytesIO(pixels.tobytes()), width=width, height=width * pixels.height / pixels.width
    )


def illustrated_notes(source: str) -> Iterator[Flowable]:
    """Place a full-width figure or a phone view with adjacent instructions."""
    for block in re.split(r"(?ms)(^\[\[VIEW:.*?^\[\[/VIEW\]\]$)", source):
        if not block.startswith("[[VIEW:"):
            yield from parse(block)
            continue
        first, notes = block.split("\n", 1)
        notes = notes.removesuffix("[[/VIEW]]").strip()
        name = first[7:-2]
        if notes:
            left, gap, right = columns(211, 20, 285)
            table = Table(
                [[monitor_picture(name, left - 2 * CELL_SIDES), "", parse(notes)]],
                colWidths=[left, gap, right],
                hAlign="LEFT",
                style=[("VALIGN", (0, 0), (-1, -1), "TOP")],
            )
            yield table
        else:
            yield monitor_picture(name, WIDTH)
        yield Spacer(1, SETTINGS.number("figures", "space_after"))


def guide_block(source):
    """Render the four-column credential record without changing other guide tables."""
    pattern = r"(?m)(^\| Station \| Username \| Service Password \| Date \|\n(?:^\|[^\n]*\|\n?)+)"
    for block in re.split(pattern, source):
        if block.startswith("| Station | Username | Service Password | Date |"):
            rows = [line.strip("|").split("|") for line in block.strip().splitlines()]
            rows = [row for row in rows if not all(re.fullmatch(r"\s*:?-+:?\s*", c) for c in row)]
            table = Table(
                [[Paragraph(markup(c.strip()), STYLES["cell"]) for c in row] for row in rows],
                colWidths=columns(80, 100, 240, 96),
                repeatRows=1,
                hAlign="LEFT",
            )
            table.setStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), LIGHT),
                    (
                        "LINEBELOW",
                        (0, 0),
                        (-1, -1),
                        SETTINGS.number("tables", "row_line_width"),
                        RULE,
                    ),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), CELL_SIDES),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [None]),
                ]
            )
            yield table
        else:
            yield from illustrated_notes(block)


# Keep each complete phone example with its immediate introductory paragraph.
def message_block(block, text):
    before = list(guide_block("\n".join(block)))
    intro = [before.pop()] if before and isinstance(before[-1], Paragraph) else []
    while (
        before
        and isinstance(before[-1], Paragraph)
        and getattr(before[-1].style, "keepWithNext", False)
    ):
        intro.insert(0, before.pop())
    message = Paragraph(markup(text).replace("\n", "<br/>"), STYLES["sms"])
    return [
        *before,
        KeepTogether([*intro, message]),
        Spacer(1, SETTINGS.number("notebook guides", "message_gap")),
    ]


def content(source: str) -> Iterator:
    """Add full example replies to the common guide renderer."""
    block = []
    for line in source.splitlines():
        status_key = {
            "[[WARNING_EXAMPLE]]": "HIGH WATER",
            "[[STATUS_EXAMPLE]]": "STATUS NORMAL",
            "[[STATUS_DURING]]": "STATUS HIGH",
            "[[STATUS_AFTER]]": "STATUS AFTER",
        }.get(line)
        if status_key:
            yield from message_block(block, sms_examples()[status_key])
            block.clear()
            continue
        if line.startswith("[[SMS:"):
            yield from message_block(block, sms_examples()[line[6:-2]])
            block.clear()
        else:
            block.append(line)
    yield from guide_block("\n".join(block))


def proposed_schematic(out, heading, stem):
    with pymupdf.open(EXPORTS / (stem + ".pdf")) as drawing:
        original = drawing[0].rect
        page = out.new_page(width=original.width + 32, height=original.height + 64)
        stamp(page, (24, 25), heading, "title")
        stamp(
            page,
            (24, 42),
            "Proposed monitor add-on. See the review set BOM for installation holds.",
            "note",
        )
        page.show_pdf_page(
            pymupdf.Rect(16, 48, page.rect.width - 16, page.rect.height - 16), drawing, 0
        )
        return page


def append_electrical_exhibits(out, drawings, exhibits, locations, toc):
    photos = {}
    for page in exhibits:
        ref, _, title = page.get_text().splitlines()[0].partition(" · ")
        if ref in ("C1", "C2", "C3", "C4"):
            photos[ref] = (page.number, title)

    def record(ref, title, page):
        locations[ref] = page.number
        toc.append([1, ref + " - " + title, page.number + 1])
        stamp(page, (page.rect.width - 55, page.rect.height - 19), str(page.number + 1), "number")

    def controller(ref, title):
        page = out.new_page(width=864, height=684)
        stamp(page, (24, 27), ref + " - " + title, "title")
        with pymupdf.open(drawings[ref]) as drawing:
            page.show_pdf_page(
                pymupdf.Rect(24, 50, page.rect.width - 24, page.rect.height - 40), drawing, 0
            )
        record(ref, title, page)

    def floats(ref, station, title):
        with pymupdf.open(BUILD / "float-records" / (station + "-redraw.pdf")) as drawing:
            out.insert_pdf(drawing)
        page = out[-1]
        stamp(page, (30, 16), ref, "tag")
        record(ref, title, page)

    def photo(ref, source):
        index, title = photos[source]
        out.insert_pdf(exhibits, from_page=index, to_page=index)
        page = out[-1]
        page.add_redact_annot(pymupdf.Rect(0, 0, page.rect.width, 42), fill=False)
        page.add_redact_annot(pymupdf.Rect(500, 740, page.rect.width, page.rect.height), fill=False)
        page.apply_redactions(images=0, graphics=0)
        stamp(page, (24, 34), ref + " - " + title, "title")
        record(ref, title, page)

    for prefix, station, controller_title, display, photo1, photo2 in (
        ("A", "lakeside", "Lakeside DAX-2 controller and alarm enclosure", "Lakeside", "C1", "C2"),
        ("B", "sandfilter", "Sand Filter Installed Controller", "Sand Filter", "C3", "C4"),
    ):
        controller(prefix + "1", controller_title)
        floats(prefix + "2", station, display + " Float Wiring")
        photo(prefix + "3", photo1)
        photo(prefix + "4", photo2)


def organize_electrical(out, toc, locations, body_count):
    """Interleave the two equivalent station chapters with their respective exhibits."""
    body = toc[:4]
    entries = {item[1].split(" - ")[0]: item for item in toc[4:]}
    order, ordered_toc, body_indices = [], [], []

    def append(item, stop, level, is_body=False):
        start = item[2] - 1
        if is_body:
            body_indices.extend(range(len(order), len(order) + stop - start))
        ordered_toc.append([level, item[1], len(order) + 1])
        order.extend(range(start, stop))

    def exhibit(ref):
        item = entries[ref]
        stop = min((v[2] - 1 for v in entries.values() if v[2] > item[2]), default=len(out))
        append(item, stop, 2)
        if ref in ("D1", "D2"):
            for old in range(item[2] - 1, stop):
                page = out[old]
                title = page.get_text(clip=(24, 0, 550, 26)) or page.get_text()
                title = " ".join(title.splitlines()[0].split())
                ordered_toc.append([3, title, len(order) - stop + old + 1])

    for index, item in enumerate(body):
        append(item, body[index + 1][2] - 1 if index + 1 < len(body) else body_count, 1, True)
        if index in (2, 3):
            prefix = "A" if index == 2 else "B"
            for n in range(1, 5):
                exhibit(prefix + str(n))
            exhibit("D1" if index == 2 else "D2")
    append(entries["S1"], len(out), 1)
    ordered_toc.append([2, "Interpreting Panel Indications", len(order)])
    if sorted(order) != list(range(len(out))):
        raise ValueError("Electrical chapter page inventory changed")
    locations.update({ref: order.index(old) for ref, old in locations.items()})
    out.select(order)
    # Replace only the old page-number text, preserving exhibit identities and images.
    for new, old in enumerate(order):
        if new == old:
            continue
        page = out[new]
        candidates = [
            pymupdf.Rect(w[:4])
            for w in page.get_text("words")
            if w[4] == str(old + 1)
            and w[0] > page.rect.width - 90
            and (w[1] > page.rect.height - 48 or w[1] < 20)
        ]
        if len(candidates) != 1:
            raise ValueError(f"Page number not unique on electrical page {old + 1}: {candidates}")
        rect = candidates[0]
        page.add_redact_annot(rect, fill=False)
        page.apply_redactions(images=0, graphics=0)
        stamp(page, (rect.x0, rect.y1 - 2), str(new + 1), "number")
    return ordered_toc, body_indices


def guide_body(source: str, key: str, title: str) -> list[Flowable]:
    """Lay out the printed title and tables without changing bookmark text."""
    flow = list(content(source))
    if key == "monitor":
        # Keep the full guide name together below the HOA name.
        heading = markup(title).replace(" Septic ", "<br/>Septic ", 1)
        flow[0] = Paragraph(heading, STYLES["title"])
    for item in flow:
        if isinstance(item, Table):
            item.setStyle(
                [
                    ("TOPPADDING", (0, 0), (-1, -1), CELL_TOP_BOTTOM),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), CELL_TOP_BOTTOM),
                ]
            )
    return flow


def monitor_outline(
    document: pymupdf.Document, source: str, sheet_numbers: dict[str, int]
) -> list[list]:
    """Verify the printed destinations and bookmark each heading on its own sheet."""
    pages = re.split(r"<!--\s*pagebreak\s*-->", source)
    if len(document) != len(pages):
        raise ValueError("A monitor guide section no longer fits on its printed page")
    outline = []
    for number, sheet in enumerate(pages, 1):
        printed = " ".join(document[number - 1].get_text().split())
        for line in sheet.splitlines():
            if not line.startswith("#"):
                continue
            heading = line.lstrip("# ")
            level = len(line) - len(line.lstrip("#"))
            if level == 1 and sheet_numbers.get(heading) != number:
                raise ValueError(f"Printed page reference moved for {heading!r}")
            if heading not in printed:
                raise ValueError(f"Missing heading {heading!r} on page {number}")
            outline.append([level, heading, number])
    return outline


def build(key, filename, title, sections=None, drawings=None):
    """Compile the body, attach evidence, and link to named appendix entries."""
    from tools.check_guide_contracts import require

    require(system_only=key not in ("monitor", "monitor_service"))
    target = GUIDES / filename
    if key in ("plumber", "electrical"):
        from tools import build_float_records

        build_float_records.build()
    source = (SOURCES / (key + ".txt")).read_text()
    sheet_numbers = {}
    if key in ("monitor", "monitor_service"):
        sheet_numbers = homeowner_headings(source)
        if key == "monitor_service":
            sheet_numbers["Common Monitor Schematic"] = len(sheet_numbers) + 1
        source = page_numbers(source, sheet_numbers)
    if key == "plumber":
        from tools.build_service_set import float_elevation_section

        source = float_elevation_section(source)
    if key == "electrical":
        # The last table is rendered once for both service guides.
        source = source.split("# Interpreting Panel Indications")[0].rstrip()
    check_headings = sections is None
    if check_headings:
        sections = [line[2:] for line in source.splitlines() if line.startswith("# ")]
    flow = guide_body(source, key, title)
    with TemporaryDirectory() as tmp:
        body = Path(tmp) / "body.pdf"
        template = page_template(
            body,
            top_margin=SETTINGS.number("notebook guides", "top_margin"),
            title=title,
            author="Sun Chelan Shores HOA",
        )
        template.build(flow, onFirstPage=footer, onLaterPages=footer)
        with pymupdf.open(body) as out:
            print(key, [(p.number + 1, (p.get_text().splitlines() + ["", "", ""])[2]) for p in out])
            body_pages = len(out)
            if key in ("monitor", "monitor_service"):
                toc = monitor_outline(out, source, sheet_numbers)
            else:
                # Bookmark actual heading pages; expanded tables may span more pages.
                source_headings = [
                    line[2:] for line in source.splitlines() if line.startswith("# ")
                ]
                if len(source_headings) != len(sections):
                    raise ValueError("Section inventory changed: " + key)
                toc = []
                page_index = 0
                import re

                for alias, heading in zip(sections, source_headings):
                    needle = re.sub(r"\s+", " ", heading)
                    while page_index < body_pages and needle not in re.sub(
                        r"\s+", " ", out[page_index].get_text()
                    ):
                        page_index += 1
                    if page_index == body_pages:
                        raise ValueError("Missing guide heading " + heading)
                    toc.append([1, alias, page_index + 1])
            locations = {}
            if key == "electrical":
                with pymupdf.open(SOURCES / "electrical-appendices.pdf") as exhibits:
                    append_electrical_exhibits(out, drawings, exhibits, locations, toc)
            else:
                appendix = SOURCES / (key + "-appendices.pdf")
                if appendix.exists():
                    with pymupdf.open(appendix) as exhibits:
                        for exhibit in exhibits:
                            heading = exhibit.get_text().splitlines()[0]
                            if key == "plumber" and (
                                heading.startswith(("A5 ·", "A6 ·", "A7 ·"))
                                or heading.endswith("(2/2)")
                            ):
                                continue
                            ref = heading.split(" · ", 1)[0]
                            locations.setdefault(ref, len(out))
                            toc.append([1, heading, len(out) + 1])
                            out.insert_pdf(
                                exhibits, from_page=exhibit.number, to_page=exhibit.number
                            )
                            page = out[-1]
                            if key == "plumber" and heading.endswith("(1/2)"):
                                suffix = page.search_for("(1/2)")[0]
                                page.add_redact_annot(suffix, fill=False)
                                page.apply_redactions(images=0, graphics=0)
                                toc[-1][1] = heading.removesuffix(" (1/2)")
                            w, h = page.rect.width, page.rect.height
                            page.add_redact_annot(
                                pymupdf.Rect(w - 64, h - 28, w - 22, h - 12), fill=False
                            )
                            page.apply_redactions(images=0, graphics=0)
                            stamp(page, (w - 55, h - 19), str(len(out)), "number")
            if key == "monitor_service":
                locations["A1"] = len(out)
                toc.append([1, "A1 - Common Monitor Schematic", len(out) + 1])
                page = proposed_schematic(out, "A1 - Common Monitor Schematic", "common-monitor")
                stamp(page, (page.rect.width - 55, page.rect.height - 19), str(len(out)), "number")
            # Current field references replace superseded float scans; KiCad remains circuit authority.
            float_sheets = {
                "plumber": [("F1", "lakeside", "redraw"), ("F2", "sandfilter", "redraw")],
            }
            for ref, station, kind in float_sheets.get(key, ()):
                title_text = (
                    "Lakeside" if station == "lakeside" else "Sand Filter"
                ) + " Float Wiring"
                locations[ref] = len(out)
                toc.append([1, ref + " - " + title_text, len(out) + 1])
                with pymupdf.open(
                    BUILD / "float-records" / (station + "-" + kind + ".pdf")
                ) as drawing:
                    out.insert_pdf(drawing)
                page = out[-1]
                stamp(page, (30, 16), ref, "tag")
                stamp(page, (page.rect.width - 55, page.rect.height - 19), str(len(out)), "number")
            if key == "electrical":
                from tools.electrical import evidence, sequence_pdf

                lake_result, sand_result = evidence.checked_reports()
                for ref, title, native, result in (
                    ("D1", "Lakeside Operating States", drawings["A1"], lake_result),
                    ("D2", "Sand Filter Operating States", drawings["B1"], sand_result),
                ):
                    instruction = Path(tmp) / f"{ref}.pdf"
                    sequence_pdf.render(native, result, instruction, lake=ref == "D1")
                    locations[ref] = len(out)
                    toc.append([1, ref + " - " + title, len(out) + 1])
                    with pymupdf.open(instruction) as exhibit:
                        out.insert_pdf(exhibit)
                    for page_number in range(locations[ref], len(out)):
                        page = out[page_number]
                        stamp(page, (page.rect.width - 55, 19), str(page_number + 1), "number")
            # Append generated service references while preserving existing appendix targets.
            service_sheets = {
                "plumber": [
                    ("S1", "Hydraulic Flow and Float Records", "hydraulic-service.pdf"),
                    ("S2", "Control Panel Timing Reference", "operation-service.pdf"),
                ],
                "electrical": [("S1", "Control Panel Timing Reference", "operation-service.pdf")],
            }
            for ref, heading, filename in service_sheets.get(key, []):
                locations[ref] = len(out)
                toc.append([1, ref + " - " + heading, len(out) + 1])
                with pymupdf.open(
                    (EXPORTS if filename == "common-monitor.pdf" else BUILD / "service-drawings")
                    / filename
                ) as service_pdf:
                    out.insert_pdf(service_pdf)
                # Use continuous guide page numbers; retain each drawing's source identity.
                for page_number in range(locations[ref], len(out)):
                    page = out[page_number]
                    page.add_redact_annot(
                        pymupdf.Rect(
                            page.rect.width - 65,
                            page.rect.height - 32,
                            page.rect.width - 20,
                            page.rect.height - 8,
                        ),
                        fill=False,
                    )
                    page.apply_redactions(images=0, graphics=0)
                    stamp(
                        page,
                        (page.rect.width - 55, page.rect.height - 19),
                        str(page_number + 1),
                        "number",
                    )
            body_indices = range(body_pages)
            if key == "electrical":
                toc, body_indices = organize_electrical(out, toc, locations, body_pages)
            for index in body_indices:
                page = out[index]
                for x0, y0, x1, y1, value, *_ in page.get_text("words"):
                    ref = value.strip("(),.")
                    if ref in locations:
                        page.insert_link(
                            {
                                "kind": pymupdf.LINK_GOTO,
                                "from": pymupdf.Rect(x0, y0, x1, y1),
                                "page": locations[ref],
                            }
                        )
            out.set_toc(toc)
            assert all(
                page.rect.contains(pymupdf.Rect(block[:4]))
                for page in out
                for block in page.get_text("blocks")
            )
            if key in ("monitor", "monitor_service"):
                out.rewrite_images(dpi_threshold=210, dpi_target=200, quality=90)
            temp = target.with_suffix(".tmp")
            out.save(temp, garbage=4, deflate=True)
        temp.replace(target)


def export_schematic(cli, source, output):
    """Export the current KiCad source or stop the guide build."""

    def argument(path):
        if str(cli).lower().endswith(".exe") and sys.platform == "linux":
            return subprocess.check_output(["wslpath", "-w", str(path)], text=True).strip()
        return str(path)

    # Export with fresh preferences so no private theme, path or library setting is required.
    with TemporaryDirectory(prefix="kicad-guide-config-") as config:
        env = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith(("KICAD", "MY_SYMBOL", "MY_FOOTPRINT", "MY_3DMODEL"))
        }
        env["KICAD_CONFIG_HOME"] = config
        if str(cli).lower().endswith(".exe") and sys.platform == "linux":
            env["WSLENV"] = env.get("WSLENV", "") + ":KICAD_CONFIG_HOME/p"
        subprocess.run(
            [str(cli), "sch", "export", "pdf", "-o", argument(output), argument(source)],
            env=env,
            check=True,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--kicad-cli", default="kicad-cli", help="KiCad 10 command or Windows executable path"
    )
    parser.add_argument(
        "--monitor-only",
        action="store_true",
        help="Build both monitor guides, checking retained service exhibits first",
    )
    parser.add_argument(
        "--system-only", action="store_true", help="Build only the hydraulic and electrical guides"
    )
    parser.add_argument(
        "--output", type=Path, required=True, help="Staging folder for the reader PDFs"
    )
    args = parser.parse_args()
    GUIDES = args.output
    GUIDES.mkdir(parents=True, exist_ok=True)
    EXPORTS.mkdir(parents=True, exist_ok=True)
    if args.monitor_only:
        from tools import build_service_set

        build_service_set.check()
        receipt = monitor_receipt()
        # Reuse the verified native export of the common schematic.
        build("monitor", "monitor_guide.pdf", "Sun Chelan Shores Septic Monitor Guide")
        build(
            "monitor_service",
            "monitor_service_guide.pdf",
            "Sun Chelan Shores Monitor Installation & Service Guide",
        )
        save_monitor_receipt(receipt)
        sys.exit(0)
    from tools import check_kicad

    check_kicad.check_version(args.kicad_cli)
    subprocess.run([sys.executable, str(ROOT / "tools/build_service_set.py")], check=True)
    with TemporaryDirectory() as temp:
        exports = Path(temp)
        references = {
            "A1": ROOT / "docs/engineering/lakeside-schematic/lakeside-controller.kicad_sch",
            "B1": ROOT / "docs/engineering/sandfilter-schematic/sandfilter-controller.kicad_sch",
        }
        drawings = {}
        for ref, source in references.items():
            drawings[ref] = exports / (ref + ".pdf")
            export_schematic(args.kicad_cli, source, drawings[ref])
        export_schematic(
            args.kicad_cli, SCHEMATICS / "common-monitor.kicad_sch", EXPORTS / "common-monitor.pdf"
        )
        build(
            "plumber",
            "plumber_hydraulic_guide.pdf",
            "Sun Chelan Shores Plumber & Hydraulic Service Guide",
            [
                "System Orientation",
                "Lakeside Tanks and Force Main",
                "Sand Filter and Drainfield",
                "Hydraulic Interpretation and Records",
            ],
        )
        build(
            "electrical",
            "electrical_controller_reference_guide.pdf",
            "Sun Chelan Shores Electrical & Controller Reference Guide",
            [
                "System Orientation",
                "Equipment and Drawings",
                "Lakeside Control Panel",
                "Sand Filter Control Panel",
            ],
            drawings,
        )
        if args.system_only:
            sys.exit(0)
        build("monitor", "monitor_guide.pdf", "Sun Chelan Shores Septic Monitor Guide")
        build(
            "monitor_service",
            "monitor_service_guide.pdf",
            "Sun Chelan Shores Monitor Installation & Service Guide",
        )

        cad = json.loads((ROOT / "docs/engineering/kicad-portability.json").read_text())
        resources = {ROOT / cad["custom_library"], ROOT / "docs/engineering/kicad-portability.json"}
        for entry in cad["drawings"]:
            path = ROOT / entry["path"]
            resources.update([path, path.with_suffix(".kicad_pro"), path.parent / "sym-lib-table"])
        from tools import build_service_set

        build_service_set.check()
        service_inputs = [ROOT / name for name in build_service_set.inputs()]
        service_outputs = [
            BUILD / "service-drawings" / name
            for name in sorted(build_service_set.PRODUCTS)
            if name.endswith(".pdf")
        ]
        from tools.electrical import evidence

        inputs = [
            *evidence.source_inputs(),
            *evidence.REPORTS,
            *service_inputs,
            *service_outputs,
            BUILD / "service-drawings/set-receipt.json",
            *resources,
            *references.values(),
            *SCHEMATICS.glob("*.kicad_sch"),
            ROOT / "tools/check_kicad.py",
            *MONITOR_RECEIPT_INPUTS,
            ROOT / "tools/check_guide_contracts.py",
            ROOT / "docs/documentation-impact.json",
            EXPORTS / "common-monitor.pdf",
            SOURCES / "electrical.txt",
            SOURCES / "electrical-appendices.pdf",
            Path(__file__).resolve(),
            STYLE_FILE,
        ]
        from tools import build_float_records

        inputs += [
            *build_float_records.inputs(),
            *build_float_records.OUT.glob("*.pdf"),
            build_float_records.OUT / "receipt.json",
            ROOT / "tools/build_homeowner_guide.py",
            *ROOT.glob("docs/images/symbols/*.svg"),
        ]
        stamp = {
            name: schematic_receipt_checksum(ROOT, name)
            for name in sorted(path.relative_to(ROOT).as_posix() for path in inputs)
        }
        (BUILD / "schematic-build.json").write_text(json.dumps(stamp, indent=2) + "\n")
