"""Extract terminal and wire connectivity from the two single-sheet controllers."""

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import NamedTuple
import xml.etree.ElementTree as ET

from tools.check_kicad import child, children, parse


class Point(NamedTuple):
    x: int
    y: int


def point(node):
    """Use exact KiCad nanometres, including on legacy off-grid geometry."""
    values = [Decimal(value) * 1_000_000 for value in node[1:3]]
    if len(values) != 2 or any(value != int(value) for value in values):
        raise ValueError(f"Invalid schematic coordinate {node}")
    return Point(*map(int, values))


def placement(location, mirror, offset):
    x, y = offset
    angle = int(location[3]) % 360
    if angle % 90 or mirror not in ("", "x", "y"):
        raise ValueError(f"Unsupported symbol orientation: {location}, {mirror}")
    for _ in range(angle // 90):
        x, y = -y, x
    if mirror == "x":
        y = -y
    if mirror == "y":
        x = -x
    origin = point(location)
    return Point(origin.x + x, origin.y - y)


def identifier(node):
    return child(node, "uuid")[1]


def properties(node):
    return {item[1]: item[2] for item in children(node, "property")}


class Terminal(NamedTuple):
    instance: str
    index: int


@dataclass(frozen=True)
class Pin:
    terminal: Terminal
    reference: str
    value: str
    name: str
    number: str
    position: Point
    power_net: str = ""
    symbol: str = ""


@dataclass(frozen=True)
class Wire:
    uuid: str
    start: Point
    end: Point

    def contains(self, point):
        x, y = point
        ax, ay = self.start
        bx, by = self.end
        return (
            min(ax, bx) <= x <= max(ax, bx)
            and min(ay, by) <= y <= max(ay, by)
            and (x - ax) * (by - ay) == (y - ay) * (bx - ax)
        )


@dataclass
class Drawing:
    pins: dict[Terminal, Pin]
    wires: dict[str, Wire]
    terminal_nets: dict[Terminal, Point]
    wire_nets: dict[str, Point]
    label_nets: dict[str, Point]
    junctions: set[Point]
    no_connects: set[Point]
    instance_fields: dict[str, dict[str, str]]
    pickoff_terminals: dict[str, Terminal]
    flags: dict[Point, str]

    def by_label(self, name):
        try:
            return self.label_nets[name]
        except KeyError:
            raise ValueError(f"Missing schematic net label {name!r}") from None

    def terminal(self, reference, *, name=None, number=None, value=None, net=None):
        matches = [
            key
            for key, pin in self.pins.items()
            if pin.reference == reference
            and (name is None or pin.name == name)
            and (number is None or pin.number == number)
            and (value is None or pin.value == value)
            and (net is None or self.terminal_nets[key] == net)
        ]
        if len(matches) != 1:
            raise ValueError(
                f"Expected one terminal for {reference} {name} {number} {value}, got {len(matches)}"
            )
        return matches[0]


def library_symbol(instance, libraries):
    key = child(instance, "lib_name") or child(instance, "lib_id")
    return libraries[key[1]]


def instance_pins(instance, library):
    unit = (child(instance, "unit") or [None, "1"])[1]
    style = (child(instance, "body_style") or [None, "1"])[1]
    for part in children(library, "symbol"):
        _, pin_unit, pin_style = part[1].rsplit("_", 2)
        if pin_unit in ("0", unit) and pin_style in ("0", style):
            yield from children(part, "pin")


def extract(tree):
    if any(children(tree, kind) for kind in ("sheet", "bus", "bus_entry", "bus_alias")):
        raise ValueError("Controller extraction supports single-sheet drawings without buses")
    libraries = {entry[1]: entry for entry in children(child(tree, "lib_symbols"), "symbol")}
    pins = {}
    instance_fields = {}
    pickoff_terminals = {}
    for instance in children(tree, "symbol"):
        library = library_symbol(instance, libraries)
        fields = properties(instance)
        instance_fields[identifier(instance)] = fields
        symbol = child(instance, "lib_id")[1]
        power = fields["Value"] if child(library, "power") else ""
        location = child(instance, "at")
        mirror = (child(instance, "mirror") or [None, ""])[1]
        for index, pin in enumerate(instance_pins(instance, library), 1):
            terminal = Terminal(identifier(instance), index)
            position = placement(location, mirror, point(child(pin, "at")))
            if symbol == "Septic:Monitor_Pickoff":
                name = fields["Reference"]
                if name in pickoff_terminals:
                    raise ValueError(f"Duplicate monitor pickoff {name!r}")
                pickoff_terminals[name] = terminal
            pins[terminal] = Pin(
                terminal,
                fields["Reference"],
                fields["Value"],
                child(pin, "name")[1],
                child(pin, "number")[1],
                position,
                power,
                symbol,
            )
    wires = {
        identifier(wire): Wire(identifier(wire), *map(point, child(wire, "pts")[1:]))
        for wire in children(tree, "wire")
    }
    junctions = {point(child(node, "at")) for node in children(tree, "junction")}
    no_connects = {point(child(node, "at")) for node in children(tree, "no_connect")}
    labels = defaultdict(set)
    flags = {}
    for tag in ("label", "global_label", "hierarchical_label"):
        for label in children(tree, tag):
            anchor = point(child(label, "at"))
            labels[label[1]].add(anchor)
            if tag in ("global_label", "hierarchical_label"):
                flags[anchor] = label[1]
    for pin in pins.values():
        if pin.power_net:
            labels[pin.power_net].add(pin.position)

    # Crossing interiors are distinct unless a native junction (or explicit
    # wire endpoint) joins them. Labels and terminals attach at native points.
    anchors = junctions | {pin.position for pin in pins.values()}
    anchors.update(position for locations in labels.values() for position in locations)
    anchors.update(position for wire in wires.values() for position in (wire.start, wire.end))
    parent = dict.fromkeys(anchors)
    adjacency = defaultdict(set)
    for wire in wires.values():
        adjacency[wire.start].update(p for p in anchors if wire.contains(p))
    for locations in labels.values():
        adjacency[min(locations)].update(locations)
    for start, locations in list(adjacency.items()):
        for finish in locations:
            adjacency[finish].add(start)
    for root in sorted(anchors):
        if parent[root] is not None:
            continue
        pending = [root]
        parent[root] = root
        while pending:
            for neighbor in adjacency[pending.pop()]:
                if parent[neighbor] is None:
                    parent[neighbor] = root
                    pending.append(neighbor)
    # Pickoff names are observation identifiers, not electrically joining labels.
    named_nets = {name: parent[min(locations)] for name, locations in labels.items()}
    for name, terminal in pickoff_terminals.items():
        if name in named_nets:
            raise ValueError(f"Monitor pickoff collides with net label {name!r}")
        named_nets[name] = parent[pins[terminal].position]
    return Drawing(
        pins,
        wires,
        {key: parent[pin.position] for key, pin in pins.items()},
        {key: parent[wire.start] for key, wire in wires.items()},
        named_nets,
        junctions,
        no_connects,
        instance_fields,
        pickoff_terminals,
        flags,
    )


def read(path: Path):
    return extract(parse(path.read_text(encoding="utf-8")))


def compare_export(drawing, path, exported_terminals):
    """Require identical endpoint partitions with positively identified terminals."""
    expected = defaultdict(set)
    for endpoint, terminal in exported_terminals.items():
        expected[drawing.terminal_nets[terminal]].add(endpoint)
    observed = []
    seen = set()
    for net in ET.parse(path).findall("./nets/net"):
        endpoints = set()
        for node in net.findall("node"):
            key = (node.get("ref"), node.get("pin"))
            if key not in exported_terminals or key in seen:
                raise ValueError(f"Unresolved or repeated verification endpoint {key}")
            endpoints.add(key)
            seen.add(key)
        if endpoints:
            observed.append(frozenset(endpoints))
    expected_groups = {frozenset(group) for group in expected.values()}
    observed_groups = set(observed)
    if expected_groups != observed_groups:
        missing = sorted(tuple(sorted(group)) for group in expected_groups - observed_groups)
        extra = sorted(tuple(sorted(group)) for group in observed_groups - expected_groups)
        raise ValueError(
            f"KiCad endpoint partition mismatch. Expected groups: {missing[:5]}. "
            f"Exported groups: {extra[:5]}."
        )
