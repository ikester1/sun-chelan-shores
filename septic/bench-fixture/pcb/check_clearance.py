#!/usr/bin/env python3
"""Audit projected copper gaps for the fixture using the KiCad pcbnew API.

This read-only check complements PCB DRC: it also checks cross-layer projection.
It does not establish finished creepage, component safety or assembly acceptance.
"""

import argparse
import itertools
import math
from collections import defaultdict
from pathlib import Path

import pcbnew as pcb


def xy(point):
    """Convert a board coordinate to millimetres."""
    return point.x / 1e6, point.y / 1e6


def cross(a, b, c):
    """Return the signed orientation of three points."""
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def point_segment(point, a, b):
    """Measure the shortest distance from a point to a segment."""
    u, v = b[0] - a[0], b[1] - a[1]
    d = u * u + v * v
    t = min(1, max(0, ((point[0] - a[0]) * u + (point[1] - a[1]) * v) / d)) if d else 0
    return math.hypot(point[0] - a[0] - t * u, point[1] - a[1] - t * v)


def segments(a, b, c, d):
    """Measure shortest distance between two closed segments."""
    overlap = all(
        max(min(a[i], b[i]), min(c[i], d[i])) <= min(max(a[i], b[i]), max(c[i], d[i]))
        for i in (0, 1)
    )
    if overlap and cross(a, b, c) * cross(a, b, d) <= 0 and cross(c, d, a) * cross(c, d, b) <= 0:
        return 0
    return min(
        point_segment(a, c, d),
        point_segment(b, c, d),
        point_segment(c, a, b),
        point_segment(d, a, b),
    )


def edges(poly):
    """Enumerate closed polygon edges."""
    return list(zip(poly, poly[1:] + poly[:1]))


def inside(point, poly):
    """Test membership of a convex polygon."""
    signs = [cross(a, b, point) for a, b in edges(poly)]
    return max(signs) <= 0 or min(signs) >= 0


def distance(a, b):
    """Measure edge distance for capsule or rectangle copper geometry."""
    _, _, p, r, _ = a
    _, _, q, s, _ = b
    if len(p) == 2 and len(q) == 2:
        return segments(*p, *q) - r - s
    if len(p) == 2:
        return (0 if any(inside(x, q) for x in p) else min(segments(*p, *e) for e in edges(q))) - r
    if len(q) == 2:
        return distance(b, a)
    return (
        0
        if inside(p[0], q) or inside(q[0], p)
        else min(segments(*i, *j) for i in edges(p) for j in edges(q))
    )


def domain(net):
    """Treat the entire floating side, including its low-voltage nodes, as isolated."""
    if net in {"/DGND", "/VBUS", "/VSYS", "/ISO5"} or net.startswith(
        ("/GP", "/SINK", "/LED", "unconnected-(U2-", "unconnected-(U3-", "unconnected-(U4-")
    ):
        return "Pico"
    return "floating"


def energized(net):
    """Include the divider and discharge midpoints, including all twelve outputs."""
    return (
        net in {"/HV", "Net-(R29-Pad2)", "Net-(R51-Pad2)"}
        or net.startswith("/LIM")
        or (net.startswith("/IN") and net[3:].isdigit())
    )


def report(name, pairs, limit):
    """Report the limiting pair and enforce the selected drawing margin."""
    gap, a, b = min((distance(a, b), a[1], b[1]) for a, b in pairs)
    print(f"{name}: {gap:.3f} mm ({a}, {b}); design minimum {limit:.2f} mm")
    assert gap >= limit - 1e-5, name


def check(path):
    """Read board geometry and independently check cross-layer and functional gaps."""
    board = pcb.LoadBoard(str(path))
    assert board.GetCopperLayerCount() == 2 and not list(board.Zones())
    assert not any(d.GetLayer() in (pcb.F_Cu, pcb.B_Cu) for d in board.GetDrawings())
    groups = defaultdict(list)
    nets = set()
    pth = 0
    reference = {}
    reference_lines = []
    holes = []
    both = {pcb.F_Cu, pcb.B_Cu}
    for footprint in board.GetFootprints():
        if footprint.GetReference() == "U10":
            for item in footprint.GraphicalItems():
                if item.GetLayer() == pcb.F_SilkS and isinstance(item, pcb.PCB_SHAPE):
                    reference_lines.append((xy(item.GetStart()), xy(item.GetEnd())))
        for pad in footprint.Pads():
            x, y = xy(pad.GetPosition())
            ref = f"{footprint.GetReference()}.{pad.GetNumber()}"
            if pad.GetAttribute() == pcb.PAD_ATTRIB_NPTH:
                holes.append(("", ref, [(x, y)] * 2, pad.GetDrillSize().x / 2e6, both))
                continue
            assert pad.GetAttribute() == pcb.PAD_ATTRIB_PTH, ref
            assert pad.GetDrillSize().x > 0
            if footprint.GetReference() == "Q5":
                drill = pad.GetDrillSize()
                assert drill.x == drill.y == 1350000, ref
            if footprint.GetReference() == "U10":
                reference[pad.GetNumber()] = (x, y, pad.GetNetname())
            pth += 1
            a, z = pad.GetSize().x / 2e6, pad.GetSize().y / 2e6
            angle = pad.GetOrientationDegrees() % 180
            assert min(abs(angle - t) for t in (0, 90, 180)) < 1e-5, ref
            if abs(angle - 90) < 1e-5:
                a, z = z, a
            net = pad.GetNetname()
            assert net, ref
            nets.add(net)
            if pad.GetShape() == pcb.PAD_SHAPE_CIRCLE:
                assert a == z, ref
                poly, radius = [(x, y)] * 2, a
            else:
                # Bound oblong pads by rectangles to avoid overstating the gap.
                assert pad.GetShape() in (pcb.PAD_SHAPE_RECT, pcb.PAD_SHAPE_OVAL), ref
                poly = [(x + dx * a, y + dy * z) for dx, dy in [(-1, -1), (1, -1), (1, 1), (-1, 1)]]
                radius = 0
            groups[domain(net)].append((net, ref, poly, radius, both))
    assert len(holes) == 4 and pth == 267
    # Component side, power inputs at the top. The flat face points toward them.
    (left, y1, ret), (middle, y2, ref_net), (right, y3, unused) = (
        reference[n] for n in ("1", "2", "3")
    )
    assert y1 == y2 == y3 and left < middle < right
    assert all(math.isclose(pitch, 2.54) for pitch in (middle - left, right - middle))
    assert ret == "/RET" and ref_net == "/REF" and unused.startswith("unconnected-(U10-")
    flats = [
        y
        for (x, y), (u, v) in reference_lines
        if y == v and min(x, u) <= left and max(x, u) >= right
    ]
    assert len(flats) == 1 and flats[0] < y1, "U10 flat face must point toward J8 and J1"
    print(f"{pth} plated through holes and {len(holes)} mounting holes")
    assert {"/HV", "/P5", "/RET", "/DGND", "Net-(R29-Pad2)", "Net-(R51-Pad2)"} <= nets
    assert all(
        f"/{kind}{i}" in nets for kind in ("GP", "SINK", "LED", "LIM", "IN") for i in range(12)
    )
    power = {"/DGND", "/VBUS", "/VSYS", "/ISO5", "/ADAPTER", "/FUSED", "/P5", "/RET", "/VIN", "/HV"}
    widths = set()
    for track in board.GetTracks():
        net = track.GetNetname()
        assert net in nets and not isinstance(track, pcb.PCB_ARC)
        if isinstance(track, pcb.PCB_VIA):
            width = max(track.GetWidth(layer) for layer in both) / 1e6
            layers = both
        else:
            layers = {track.GetLayer()}
            width = track.GetWidth() / 1e6
            assert width >= (1 if net in power else 0.5), (net, width)
            widths.add(width)
        a, b = xy(track.GetStart()), xy(track.GetEnd())
        groups[domain(net)].append((net, f"{track.GetLayerName()} {a}", [a, b], width / 2, layers))
    print("Track widths (mm)", sorted(widths))
    logic, floating = groups["Pico"], groups["floating"]
    report("Pico to floating, projected", itertools.product(logic, floating), 5)
    report("Floating to mounting drills, projected", itertools.product(floating, holes), 5)
    same_layer = itertools.combinations(floating, 2)
    report(
        "HV to other copper, same layer",
        (
            (a, b)
            for a, b in same_layer
            if a[0] != b[0] and (energized(a[0]) or energized(b[0])) and a[4].intersection(b[4])
        ),
        1,
    )
    ballast = {f"R{i}.{pin}" for i in range(71, 83) for pin in (1, 2)}
    outputs = [a for a in floating if a[0].startswith("/IN") and len(a[4]) == 1]
    pads = [b for b in floating if b[1] in ballast]
    assert len(pads) == 24 and {a[0] for a in outputs} == {f"/IN{i}" for i in range(12)}
    report("Output tracks to ballast pads", itertools.product(outputs, pads), 1.50)
    # A centered 7 mm head or washer is a fit check for insulating hardware.
    hardware = [(net, ref, points, 3.5, layers) for net, ref, points, _, layers in holes]
    report("Copper to centered 7 mm hardware", itertools.product(logic + floating, hardware), 0.75)
    print("Drawing margins pass. Assembled safety remains unverified.")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to enable the geometry checks.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "board",
        type=Path,
        nargs="?",
        default=Path(__file__).resolve().parent / "das-fixture.kicad_pcb",
    )
    check(parser.parse_args().board)
