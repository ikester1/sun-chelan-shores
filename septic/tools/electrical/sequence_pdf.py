"""Overlay model states on a verified native KiCad plot. Dimensions are in PDF points."""

import json
import re

import pymupdf
from pymupdf import Point, Rect

MM = 72 / 25.4
RED = (0.83, 0.025, 0.04)
INK = (0.22, 0.24, 0.26)
WHITE = (1, 1, 1)


def schematic_point(point):
    return pymupdf.Point(point.x * MM / 1_000_000, point.y * MM / 1_000_000)


def point_key(point):
    """Compare plot and schematic coordinates at the plot's precision."""
    return round(point.x, 1), round(point.y, 1)


def line_key(start, end):
    return tuple(sorted((point_key(start), point_key(end))))


def artwork_lines(page):
    return {
        line_key(start, end)
        for drawing in page.get_drawings()
        for kind, *args in drawing["items"]
        if kind == "l"
        for start, end in (args,)
    }


def wire_geometry(native, drawing, paths):
    lines = artwork_lines(native)
    points = {}
    for key in set().union(*paths.values()):
        wire = drawing.wires[key]
        start, end = schematic_point(wire.start), schematic_point(wire.end)
        if line_key(start, end) not in lines:
            raise ValueError(f"Native PDF is missing analyzed wire {key}")
        points[key] = (start, end)
    return points


def net_flags(artwork, drawing):
    """Use KiCad's own outline, including the flag orientation and label width."""
    polygons = {}
    for path in artwork:
        items = path["items"]
        if len(items) not in (5, 6) or not all(i[0] == "l" for i in items):
            continue
        if point_key(items[0][1]) != point_key(items[-1][2]):
            continue
        points = [i[1] for i in items]
        polygons[point_key(points[0])] = points
        # KiCad anchors outgoing continuation arrows at the midpoint of the flat edge.
        if len(points) == 5:
            polygons[point_key((points[2] + points[3]) / 2)] = points
    return [
        (drawing.by_label(name), polygons[point_key(schematic_point(position))])
        for position, name in drawing.flags.items()
    ]


def mute_plot(native):
    """Reserve red for the overlay, retaining KiCad's paths and searchable text in memory."""

    def gray(match):
        total = sum(map(float, match.groups()[:3]))
        tone = b"1" if total > 2.6 else b".86" if total > 2 else b".29"
        return b" ".join((tone, tone, tone, match[4]))

    page = native[0]
    (stream,) = page.get_contents()
    data, count = re.subn(rb"([\d.]+) ([\d.]+) ([\d.]+) (rg|RG)\b", gray, page.read_contents())
    if not count:
        raise ValueError("Check the KiCad plot color format")
    native.update_stream(stream, data.replace(b"196.85 w", b"60 w"))
    # Native Sand Filter timer references overlap the dial notes. Reflow the actual plot text.
    for ref in ("TR1", "TR2"):
        for box in page.search_for(ref)[:1]:
            region = Rect(box.x0 - 32, box.y0 - 8.5, box.x1 + 35, box.y0 + 10)
            lines = [
                line
                for line in page.get_text(clip=region).splitlines()
                if line.startswith(("Selector:", "Time"))
            ]
            if len(lines) == 3:
                page.draw_rect(region, color=None, fill=WHITE)
                page.insert_text(
                    region.tl + Point(2, 5),
                    ref + "   " + "\n".join(lines),
                    fontsize=5.3,
                    lineheight=1.12,
                    color=INK,
                )
    if page.get_images():
        page.recolor(1)  # The Lakeside socket inset is an embedded color image.


FLOATS = (
    "High Water Alarm",
    "Lag Pump On",
    "Lead Pump On",
    "Pumps Off",
    "Redundant Off & Low Level Alarm",
)
LEVEL = {
    "standby": "Fluid falls below Stop",
    "stop": "Fluid rises above Stop",
    "lead": "Fluid rises above Lead",
    "pause": "Fluid falls below Lead, above Stop",
    "lag": "Fluid rises above Lag",
    "delay": "Fluid remains above Lag",
    "shot": "Fluid remains above Lag",
    "high": "Fluid rises above High Water",
}


class Overlay:
    """Derive the marks from the same native terminal positions and nets as the solver."""

    def __init__(self, page, drawing, state, lake, title_left):
        self.page = page
        self.drawing = drawing
        self.state = state
        self.lake = lake
        self.title_left = title_left
        self.hot = set(map(tuple, state["live"]))

    def pin(self, ref, number=None, **fields):
        if number is not None:
            fields["number"] = str(number)
        terminal = self.drawing.terminal(ref, **fields)
        return schematic_point(self.drawing.pins[terminal].position)

    def live(self, ref, number):
        return (
            self.drawing.terminal_nets[self.drawing.terminal(ref, number=str(number))] in self.hot
        )

    def trace(self, points, hot=True, sense=False):
        self.page.draw_polyline(
            points,
            width=1.3 if hot else 0.65,
            color=RED if hot else INK,
            dashes="[3 1.4] 0" if sense else None,
            lineCap=1,
            lineJoin=1,
        )

    def floats(self):
        wet = 5 - self.state["level"]
        for index, name in enumerate(FLOATS):
            ref = "F?" if self.lake else f"F{index + 1}"
            value = name if self.lake else None
            a, b = (self.pin(ref, n, value=value) for n in (2, 1))
            if index == wet:
                corner = a - Point(4, 4.5)
            closed = f"{value or ref}:1-2" in self.state["contacts"]
            # Only Lakeside Redundant Off opens on rise. Its raised blade clears the lower pad.
            reverse = self.lake and index == 4
            if closed != ((index >= wet) != reverse) or abs(b - a - Point(28.8, 0)) > 0.01:
                raise ValueError(f"Check {name} contact and orientation")
            self.page.draw_rect(
                (a.x + 0.5, a.y - 1, b.x - 0.5, a.y + 12.55), fill=WHITE, color=None
            )
            pivot = a + Point(5.4, 3.6)
            pad = b + Point(-5.4, 6 if reverse else 3.6)
            tip = pad if closed else pivot + (Point(15, -6) if reverse else Point(18, 4.6))
            sense = self.lake and closed
            self.trace(
                [a, (pivot.x, a.y), pivot, tip],
                sense or (not self.lake and self.live(ref, 2)),
                sense,
            )
            self.trace(
                [b, (pad.x, b.y), pad], sense or (not self.lake and self.live(ref, 1)), sense
            )
            for dot in (pivot, pad):
                self.page.draw_circle(dot, 1, fill=INK, color=None)
            stem = (pivot + tip) / 2
            end = stem + Point(0, 3.6)
            self.trace([stem, end], False)
            self.page.draw_circle(end, 1.4, fill=INK, color=None)
        bottom = b.y + (21 if self.lake else 28)
        self.page.draw_rect(
            Rect(corner, (b.x + 44, bottom)), fill=(0.12, 0.65, 1), fill_opacity=0.2, color=None
        )
        label = LEVEL[self.state["event"]]
        if self.lake:
            x = self.title_left
        else:
            width = pymupdf.get_text_length(label, fontname="hebo", fontsize=7)
            x = min(corner.x + 4, b.x + 40 - width)
        self.page.insert_text(
            (x, bottom - 4), label, fontsize=7, fontname="hebo", color=(0.01, 0.29, 0.44)
        )

    def relay(self, ref):
        """Move each changeover blade independently of the timer's supply indication."""
        single = ref in ("TR1", "TR2")
        poles = [(15, 16, 18)] if single else [(1, 4, 3), (8, 5, 6)]
        active = ref in self.state["transferred"]
        for common, rest, work in poles:
            a, b, c = (self.pin(ref, n) for n in (common, rest, work))
            sign = 1 if b.x > a.x else -1
            inset = 10.8 if single else 7.2
            start = a + Point(sign * inset, 0)
            tip = b.x - sign * (inset + 9)
            rect = Rect(start.x + sign, a.y - 5.08, tip + sign * 3, a.y + 1.5).normalize()
            if active:
                self.page.draw_rect(rect, color=None, fill=WHITE)
            if active or self.live(ref, common):
                self.trace(
                    [a, start, (tip, c.y - 1.5 if active else b.y + 2.9)], self.live(ref, common)
                )
            for n, p in ((rest, b), (work, c)):
                if self.live(ref, n):
                    self.trace([p, (tip, p.y)])
        if ref in self.state["coils"]:
            if self.lake and ref.startswith(("R", "AR")) and self.live(ref, 7):
                # The short lead into the coil is part of the symbol, not a KiCad wire.
                feed, neutral = self.pin(ref, 7), self.pin(ref, 2)
                self.trace([feed, feed + (neutral - feed) * 0.375])
            bottom = self.pin(ref, "A1" if single else 2).y + 7.2
            box = Rect(start.x, b.y - (7.2 if single else 3.6), b.x - sign * inset, bottom)
            self.page.draw_rect(box.normalize(), color=RED, width=1.4)

    def warrick(self, ref):
        p = self.pin(ref, name="C")
        active = ref in self.state["transferred"]
        if active:
            self.page.draw_rect(
                Rect(p + Point(-39.6, 3.6), p + Point(10.8, 50.4)), color=RED, width=1.4
            )
        self.page.draw_rect(Rect(p + Point(-16, 18), p + Point(1.5, 32)), color=None, fill=WHITE)
        for name in ("NC", "NO"):
            q = self.pin(ref, name=name)
            tip = q + Point(0, 24)
            self.trace([q + Point(0, 18), tip], (name == "NO") == active)
            self.page.draw_circle(tip, 0.9, color=None, fill=INK)
        self.trace(
            [
                p + Point(0, 18),
                p + Point(0, 30),
                p + Point(-14.4, 30),
                p + Point(-7.2 if active else -14.4, 24),
            ]
        )

    def indicators(self):
        """Trace the energized side and symbol of each lamp or horn with a neutral return."""
        nets = self.drawing.terminal_nets
        neutral = self.drawing.by_label("NEUT")
        for pin in self.drawing.pins.values():
            if (
                pin.symbol not in ("Device:Lamp", "Device:Speaker")
                or nets[pin.terminal] not in self.hot
            ):
                continue
            other = self.drawing.terminal(
                pin.reference, value=pin.value, number="2" if pin.number == "1" else "1"
            )
            if nets[other] != neutral:
                continue
            feed = schematic_point(pin.position)
            end = schematic_point(self.drawing.pins[other].position)
            center = (feed + end) / 2
            if pin.symbol == "Device:Lamp":
                radius = abs(feed - center) / 2
                self.trace([feed, (feed + center) / 2])
                self.page.draw_circle(center, radius, color=RED, width=1.4)
                for sign in (-1, 1):
                    diagonal = Point(1, sign) * (radius * 0.7)
                    self.trace([center - diagonal, center + diagonal])
            else:
                # The speaker faces up, with both pins below the sounder.
                if abs(end - feed - Point(7.2, 0)) > 0.01:
                    raise ValueError("Check audio alarm orientation")
                self.trace([feed, feed - Point(0, 7.2)])
                self.trace(
                    [
                        center + Point(x, y)
                        for x, y in (
                            (-7.2, -17.28),
                            (-7.2, -7.2),
                            (7.2, -7.2),
                            (7.2, -17.28),
                            (-7.2, -17.28),
                            (-14.4, -24.48),
                            (14.4, -24.48),
                            (7.2, -17.28),
                        )
                    ]
                )

    def motors(self):
        for i in (1, 2):
            contactor = f"Contactor{i}"
            if self.lake:
                for n in (1, 3):
                    self.trace([self.pin(f"CB{i}", n), self.pin(f"CB{i}", n + 1)])
            else:
                for n in (1, 3, 5, 13):
                    self.trace(
                        [self.pin(f"MS{i}", n), self.pin(f"MS{i}", n + 1)], self.live(f"MS{i}", n)
                    )
            if i not in self.state["pumps"]:
                for name in ("1L1", "3L2", "13NO"):
                    top = self.pin(contactor, name=name)
                    self.trace([top, top + Point(0, 7.2)])
                continue
            a, b = (self.pin(contactor, name=n) for n in ("1L1", "13NO"))
            self.page.draw_rect(
                Rect(a + Point(-7.2, 3.6), b + Point(7.2, 18)), color=RED, width=1.3
            )
            if not self.lake:
                # Move the name clear of the closed poles.
                self.page.draw_rect(
                    Rect(a + Point(-5.8, 8), b + Point(5.8, 13.6)), fill=WHITE, color=None
                )
                self.page.insert_text(
                    a + Point(-41, 12.5), f"P{i} Contactor", fontsize=5, fontname="hebo", color=INK
                )
            for top, bottom in (("1L1", "2T1"), ("3L2", "4T2"), ("13NO", "14NO")):
                self.trace([self.pin(contactor, name=top), self.pin(contactor, name=bottom)])
            coil = "M?" if self.lake else f"M{i}"
            center = (
                self.pin(coil, 1, value=f"P{i} Contactor Coil")
                + self.pin(coil, 2, value=f"P{i} Contactor Coil")
            ) / 2
            self.page.draw_circle(center, 7.2, color=RED, width=1.4)
            ref = "SW?" if self.lake else f"SW{i}"
            a, b = (self.pin(ref, n, value=f"P{i}") for n in (3, 1))
            step = (b.x - a.x) / 4
            self.trace([a, a + Point(step, 0), b - Point(step, 0), b])
            a, b = (self.pin(f"CS{i}", n) for n in ("A", "B"))
            self.page.draw_line(a + Point(7.2, 0), a + Point(21.6, -5.76), width=2, color=WHITE)
            self.trace([a, b])

    def draw(self, geometry, flags):
        for net, points in flags:
            if net in self.hot:
                self.page.draw_polyline(points, closePath=True, color=RED, width=1.15, lineJoin=1)
        for uid, points in geometry.items():
            if self.drawing.wire_nets[uid] in self.hot:
                self.trace(points)
            elif uid in self.state["sensing"]:
                self.trace(points, sense=True)
        self.relay("Time_Delay_Relay")
        if self.lake:
            for ref in ("R2", "R3", "R4", "AR1", "AR2", "AR3"):
                self.relay(ref)
            if self.live("SR", 9):
                a, b = self.pin("SR", 9), self.pin("SR", 1)
                # Follow the normally closed silence contact to the horn.
                contact = b - Point(12.6, 0)
                self.trace([a, a + Point(14.4, 0), contact + Point(0, 2.6), contact, b])
            for pin in self.drawing.pins.values():
                if pin.reference == "AS?" and pin.number == "1":
                    self.trace([self.pin("AS?", n, value=pin.value) for n in (1, 2)])
            for ref in ("IR1", "IR2", "IR3", "IR4"):
                self.warrick(ref)
            for a, b in ((1, 3), (6, 8)):
                self.trace([self.pin("R1", a), self.pin("R1", b)])
            self.trace([self.pin("F?", n, value="5 A glass fuse") for n in (1, 2)])
        else:
            for ref in ("R1", "R2", "R3", "TR1", "TR2"):
                self.relay(ref)
            for ref in ("U1", "U2", "U3"):
                a, b = self.pin(ref, 1), self.pin(ref, 2)
                self.trace(
                    [a, a + Point(9, 0), a + Point(15, -4), b - Point(15, 4), b - Point(9, 0), b]
                )
        alt = "Alternating_Relay" if self.lake else "Alternating_Relay1"
        x, y = self.pin(alt, name="S1")
        other = self.pin(alt, name="LA").x
        self.page.draw_rect(
            (min(x, other) + 7.2, y - 7.2, max(x, other) - 7.2, y + 50.4), color=RED, width=1.4
        )
        self.motors()
        self.indicators()
        self.floats()


def plates(document, native, drawing, report, lake):
    times = report["timing_seconds"] if not lake else {"lead_on": report["timer_on_seconds"]}
    on = times["lead_on"] / 60
    delay = times.get("lag_delay", 0) / 60
    shot = times.get("lag_shot", 0) / 60
    station = "Lakeside" if lake else "Sand Filter"
    relay = "IR3" if lake else "R3"
    captions = {
        "standby": (
            "Standby",
            f"Stop opens and releases {relay}. Redundant Off remains submerged.",
        ),
        "stop": (
            "Rising to Stop",
            f"Stop closes. Lead has yet to close, so {relay} stays released.",
        ),
        "lead": (
            "Lead dose",
            f"Lead closes and {relay} latches. Pump 1 begins a {on:g}-minute dose.",
        ),
        "pause": (
            "Dose pause",
            f"Lead opens. Stop keeps {relay} latched while the powered timer rests.",
        ),
        "lag": (
            "Lag demand",
            "Lag starts Pump 2 alongside Pump 1 during the dose."
            if lake
            else "Pump 1 finishes the Lead dose. The interlock keeps the Lag timer off.",
        ),
        "delay": (
            "Lag delay",
            f"The Lead dose ends. TR1 begins its {delay:g}-minute delay with Lag still closed.",
        ),
        "high": (
            "High Water",
            "IR1 and R3 pick up. AR2 latches the High Level lamp. The horn sounds until silenced or the alarm clears."
            if lake
            else "R2 picks up and R1 releases. R2 maintains permission during the Lag delay. There is no local horn.",
        ),
        "shot": (
            "Lag run",
            f"TR2 calls for a {shot:g}-minute run. The alternator switched at Lead shutoff, so Pump 1 now runs as Lag.",
        ),
    }
    geometry = wire_geometry(native[0], drawing, {"all": drawing.wires})
    artwork = native[0].get_drawings()
    flags = net_flags(artwork, drawing)
    # The innermost KiCad frame around Title starts clear of the Lakeside interstation notes.
    (title,) = native[0].search_for("Title:")
    title_left = max(
        path["rect"].x0
        for path in artwork
        if path["items"][0][0] == "qu" and path["rect"].contains(title)
    )
    mute_plot(native)
    for n, state in enumerate(report["operation"], 1):
        page = document.new_page(width=792, height=612)
        title, explanation = captions[state["event"]]
        page.insert_text(
            (29, 13),
            f"D{1 if lake else 2}.{n}   {station}   /   {title}",
            fontname="hebo",
            fontsize=12,
            color=(0.06, 0.23, 0.33),
        )
        page.insert_text((29, 23), explanation, fontsize=9, color=INK)
        status = {(): "Both pumps off", (1,): "Pump 1 on", (1, 2): "Both pumps on"}[
            tuple(state["pumps"])
        ]
        page.insert_text((591, 17), "AUTO   /   " + status, fontsize=10, fontname="hebo", color=INK)
        page.show_pdf_page(page.rect, native, 0, overlay=False)
        Overlay(page, drawing, state, lake, title_left).draw(geometry, flags)
        page.draw_line((29, 598), (51, 598), color=RED, width=1.5)
        page.insert_text((56, 601), "Energized AC", fontsize=9, color=INK)
        if lake:
            page.draw_line((132, 598), (154, 598), color=RED, width=1.5, dashes="[3 1.4] 0")
            page.insert_text((159, 601), "Closed sensing path", fontsize=9, color=INK)
        x = 265 if lake else 132
        page.draw_rect((x, 593, x + 14, 603), color=RED, width=1.4)
        page.insert_text(
            (x + 20, 601),
            "Actuated relay or contactor, powered timer or alternator",
            fontsize=9,
            color=INK,
        )
        page.insert_text(
            (546, 601),
            "Model only. Verify isolation before work.",
            fontsize=9,
            fontname="hebo",
            color=INK,
        )


def render(native_path, result_path, output, lake):
    """Render a station's full sequence from its checked model and plot."""
    from tools import build_service_set, check_kicad
    from tools.electrical.connectivity import read

    check_kicad.check()
    result = json.loads(result_path.read_text(encoding="utf-8"))
    drawing = read(
        check_kicad.ROOT / (build_service_set.LAKESIDE if lake else build_service_set.SANDFILTER)
    )
    with pymupdf.open(native_path) as native, pymupdf.open() as document:
        plates(document, native, drawing, result, lake)
        document.save(output, garbage=4, deflate=True)
