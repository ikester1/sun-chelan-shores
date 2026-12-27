"""Build print field procedures from reviewed prose and native circuit artwork."""

from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageOps
import pymupdf as pdf
from reportlab.lib import colors
from reportlab.platypus import Flowable, Image as PrintImage, Spacer

from tools import build_homeowner_guide as style, check_kicad
from tools.electrical.sequence_pdf import MM, schematic_point, wire_geometry
from tools.field_troubleshooting import (
    DRAWINGS,
    ROOT,
    SOURCE,
    equipment_name,
    observation,
    state_at,
)


class Schematic(Flowable):
    """Reserve the place where the native vector artwork will be inserted."""

    def __init__(self, height):
        super().__init__()
        self.width = style.WIDTH
        self.height = height
        self.location = None

    def draw(self):
        x, y = self.canv.absolutePosition(0, 0)
        self.location = (self.canv.getPageNumber() - 1, x, y)


def figure_photo(spec, maximum_height):
    source = ImageOps.exif_transpose(Image.open(ROOT / spec["path"]))
    w, h = source.size
    left, top, right, bottom = spec["crop"]
    if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
        raise ValueError("photo crop must be within the source")
    photo = source.crop((round(left * w), round(top * h), round(right * w), round(bottom * h)))
    photo.thumbnail((1600, 1400))
    encoded = BytesIO()
    photo.save(encoded, format="JPEG", quality=90)
    encoded.seek(0)
    factor = min(style.WIDTH / photo.width, maximum_height / photo.height)
    width, height = photo.width * factor, photo.height * factor

    class AnnotatedPhoto(PrintImage):
        def draw(self):
            super().draw()
            self.canv.setFont(
                style.SETTINGS.font("heading", "font"), style.SETTINGS.number("heading", "size")
            )
            for px, py, label in spec["marks"]:
                if not (left <= px <= right and top <= py <= bottom):
                    raise ValueError(f"photo callout {label} lies outside the crop")
                x = (px - left) / (right - left) * width
                y = (bottom - py) / (bottom - top) * height
                self.canv.setFillColor(colors.black)
                self.canv.setStrokeColor(colors.white)
                self.canv.circle(x, y, 10, fill=1, stroke=1)
                self.canv.setFillColor(colors.white)
                self.canv.drawCentredString(x, y - 5, label)

    return [AnnotatedPhoto(encoded, width=width, height=height), *style.parse(spec["caption"])]


def native_drawings(native_root, cases):
    wanted = {DRAWINGS[case.data["station"]] for case in cases}
    manifest = check_kicad.check()
    paths = {}
    for index, row in enumerate(manifest["drawings"]):
        if row["path"] not in wanted:
            continue
        folder = native_root / f"{index:02d}"
        if check_kicad.netlist_signature(folder / "drawing.net") != row["netlist_baseline"]:
            raise ValueError(
                f"{row['path']}: native artwork netlist differs from the checked baseline"
            )
        paths[row["path"]] = folder / "drawing.pdf"
    return paths


def clip_segment(start, end, rectangle):
    direction = end - start
    lower, upper = 0, 1
    for origin, delta, minimum, maximum in (
        (start.x, direction.x, rectangle.x0, rectangle.x1),
        (start.y, direction.y, rectangle.y0, rectangle.y1),
    ):
        if delta:
            near, far = sorted(((minimum - origin) / delta, (maximum - origin) / delta))
            lower, upper = max(lower, near), min(upper, far)
        elif not minimum <= origin <= maximum:
            return None
    if lower < upper:
        return start + direction * lower, start + direction * upper
    return None


def print_schematic(document, native, case, figure):
    info = case.data["schematic"]
    panels = info["states"]
    if not 1 <= len(panels) <= 2:
        raise ValueError(f"{case.identifier}: use one or two schematic states")
    page_index, x, y = figure.location
    page = document[page_index]
    width = (figure.width - (14 if len(panels) == 2 else 0)) / len(panels)
    clip = pdf.Rect([coordinate * MM for coordinate in info["crop"]])
    if not native[0].rect.contains(clip) or clip.is_empty:
        raise ValueError(f"{case.identifier}: invalid schematic crop")
    available_height = figure.height - 23
    scale = min(width / clip.width, available_height / clip.height)
    w, h = clip.width * scale, clip.height * scale
    top = page.rect.height - y - figure.height
    nets = {index: state_at(case, panel)["wires"] for index, panel in enumerate(panels)}
    geometry = wire_geometry(native[0], case.drawing, nets)
    for index, panel in enumerate(panels):
        left = x + index * (width + 14) + (width - w) / 2
        rect = pdf.Rect(left, top, left + w, top + h)
        page.show_pdf_page(rect, native, 0, clip=clip)
        transform = clip.torect(rect)
        linework = page.new_shape()
        present = nets[index]
        for keys, dashes, thickness in (
            (present, None, 1.65),
            (nets[0] - present, "[3 2] 0", 1.35),
        ):
            for wire in sorted(keys):
                clipped = clip_segment(*geometry[wire], clip)
                if clipped:
                    start, end = clipped
                    linework.draw_line(start * transform, end * transform)
            linework.finish(color=(0.12, 0.12, 0.12), width=thickness, dashes=dashes)
        linework.commit()
        for marker in info.get("probes", []):
            terminal = case.drawing.terminal(marker["ref"], number=marker["pin"])
            point = schematic_point(case.drawing.pins[terminal].position)
            if point not in clip:
                raise ValueError(f"{case.identifier}: probe marker outside crop")
            target = point * clip.torect(rect)
            page.draw_circle(target, 3, width=0.8, color=(0, 0, 0), fill=(1, 1, 1))
        caption = pdf.Rect(
            x + index * (width + 14),
            top + h + 4,
            x + index * (width + 14) + width,
            top + figure.height,
        )
        # Use the embedded guide font so designator punctuation is portable.
        font = style.FONT / style.SETTINGS.text("fonts", "regular")
        remainder = page.insert_textbox(
            caption,
            panel["caption"],
            fontsize=style.SETTINGS.number("caption", "size"),
            fontname="FieldCaption",
            fontfile=str(font),
            align=pdf.TEXT_ALIGN_CENTER,
        )
        if remainder < 0:
            raise ValueError(
                f"{case.identifier}: schematic caption is too long: {panel['caption']}"
            )


def evaluated_observations(case):
    rows = ["| Result | Drawing-based comparison |", "|---|---|"]
    for row in case.data["observations"]:
        actual = observation(state_at(case, row), row["signal"], case.drawing)
        if type(actual) is bool:
            actual = "Present / on" if actual else "Absent / off"
        rows.append(f"| {actual} | {row['label']} |")
    return "\n".join(rows)


def case_content(case, equipment):
    first, second = case.prose.split("<!-- electrical-tests -->")
    on, period = case.settings[:2]
    values = {
        "on_minutes": on / 60,
        "cycle_minutes": period / 60,
        "rest_minutes": (period - on) / 60,
    }
    for name, value in values.items():
        token = "{{" + name + "}}"
        first, second = first.replace(token, f"{value:g}"), second.replace(token, f"{value:g}")
    if "{{" in first or "{{" in second:
        raise ValueError(f"{case.identifier}: unresolved prose placeholder")
    equipment_text = []
    for key in case.data["equipment"]:
        entry = equipment["equipment"][key]
        title, part = equipment_name(case.drawing, entry)
        description = f"{part}. {entry['identity']}" if part else entry["identity"]
        equipment_text.append(f"**{title}.** {description}")
    return first, second, "\n\n".join(equipment_text)


def page_file(target, flows, title, page_offset):
    def footer(canvas, document):
        document.page += page_offset
        try:
            style.footer(canvas, document)
        finally:
            document.page -= page_offset

    style.page_template(target, title=title).build(flows, onFirstPage=footer, onLaterPages=footer)


def render(output, native_root, guide, equipment, cases, *, cover):
    natives = native_drawings(native_root, cases)
    with TemporaryDirectory(dir=output.parent) as scratch, pdf.open() as document:
        stage = Path(scratch) / "page.pdf"
        if cover:
            index = "\n".join(
                f"| {case.identifier} · p. {2 + i * 2} | {case.data['title']} |"
                for i, case in enumerate(cases)
            )
            safety = (SOURCE / "safety.md").read_text(encoding="utf-8")
            safety = safety.replace("{{panel_safety}}", guide.get("safety", ""))
            page_file(
                stage,
                style.parse(
                    f"# {guide['title']}\n\n"
                    f"| Case ID and page | Symptom |\n|---|---|\n{index}\n\n{safety}"
                ),
                guide["title"],
                0,
            )
            with pdf.open(stage) as part:
                if len(part) != 1:
                    raise ValueError(
                        "field guide index and safety instructions must fit on one page"
                    )
                document.insert_pdf(part)
        for case in cases:
            first, second, equipment_text = case_content(case, equipment)
            title = case.data["title"]
            figure = Schematic(163)
            content = [
                (
                    style.parse(f"# {title}\n\n**{case.identifier}**\n\n{first}")
                    + figure_photo(case.data["photo"], 162)
                    + style.parse(f"\n## Identify the equipment\n\n{equipment_text}")
                ),
                (
                    style.parse(f"# {case.identifier}\n\n{second}")
                    + [Spacer(1, 5), figure]
                    + style.parse(
                        "Solid dark overlays show modeled voltage on control wiring. Dashes mark wiring "
                        "that loses voltage in the comparison. Circles locate selected probes."
                        + case.data["schematic"].get("note", "")
                    )
                ),
            ]
            for page_number, flow in enumerate(content, 1):
                page_file(stage, flow, f"{case.identifier}  ·  {page_number}/2", len(document))
                with pdf.open(stage) as part:
                    if len(part) != 1:
                        raise ValueError(
                            f"{case.identifier}: page {page_number} overflow; shorten or rearrange the case"
                        )
                    if page_number == 2:
                        native = natives[DRAWINGS[case.data["station"]]]
                        with pdf.open(native) as source:
                            print_schematic(part, source, case, figure)
                    document.insert_pdf(part)
        comparisons = "# Expected states from the controller drawings\n\n"
        comparisons += "\n\n".join(
            f"## {case.identifier}\n\n{evaluated_observations(case)}" for case in cases
        )
        page_file(stage, style.parse(comparisons), guide["title"], len(document))
        with pdf.open(stage) as part:
            document.insert_pdf(part)
        if cover:
            bench = equipment["bench_reference"]["rci"]
            page_file(
                stage,
                style.parse(
                    f"# {bench['title']}\n\n{bench['identity']}\n\n"
                    f"## Measure the removed relay\n\n{bench['method']}\n\n"
                    f"## Select a spare\n\n{bench['replacement']}\n\n"
                    f"{guide['spares']} Store each spare with its full part number, socket "
                    "diagram and approved settings. Verify delivery after substitution."
                ),
                guide["title"],
                len(document),
            )
            with pdf.open(stage) as part:
                document.insert_pdf(part)
        document.set_metadata({"title": guide["title"]})
        document.save(output, garbage=4, deflate=True)
