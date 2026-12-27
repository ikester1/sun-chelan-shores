"""Check the proposed common monitor terminal graph; never infer an installation."""

from collections import defaultdict

from tools import check_kicad as cad
from tools.electrical import connectivity
from tools.generate_pickoff_schedule import STATIONS, drawn_rows

SOURCE = cad.ROOT / "docs/engineering/monitor-schematic/common-monitor.kicad_sch"

# External device terminal identities from the documented manufacturer pinouts.
# PS1 uses the UNO2 terminal identifiers from Phoenix Contact 1399933.
NETS = {
    "MON_L": "PS1:1.1",
    "MON_N": "PS1:1.2",
    "DC24": "PS1:2.1 PS1:2.2 K1:A2 K1:15",
    "DC24_LOAD": "K1:16 U1:PWR.1 J1:1 J2:1 U2:+Vs",
    "DC0": "PS1:2.3 PS1:2.4 K1:A1 U1:PWR.2 J1:3 J2:3 U2:GND",
    "RESET_TRIGGER": "U1:SER.5 K1:B1",
    "MON_PE": "U1:CASE",
    "RS485_P": "U1:SER.1 J1:2 J2:2 U2:DATA+",
    "RS485_N": "U1:SER.2 J1:4 J2:4 U2:DATA-",
    "RS485_REF_HOLD": "U1:SER.3 J1:5 J2:5",
    "M12_SHIELD_HOLD": "J1:SH J2:SH",
    **{f"IN{i}": f"U2:IN{i}" for i in range(11)},
    "IN.COM1": "U2:IN.COM1",
}
UNUSED = set(
    (
        "K1:18 U1:SER.4 U1:SER.6 U1:SER.7 U1:SER.8 U1:SER.9 U1:SER.10 U1:ETH0 U1:ETH1 "
        "U2:INIT* U2:DO0 U2:DO.GND U2:DO1 U2:IN.COM2"
    ).split()
) | {f"U2:IN{i}" for i in range(11, 16)}


def visible_graph(tree):
    """Require the same terminal partitions even without electrical net labels."""
    drawing = connectivity.extract(tree)
    label_tags = {"label", "global_label", "hierarchical_label"}
    labels = [node[1] for node in tree if isinstance(node, list) and node and node[0] in label_tags]
    if len(labels) != len(set(labels)):
        raise ValueError("Common monitor uses repeated labels rather than continuous wires")
    without_labels = connectivity.extract(
        [node for node in tree if not isinstance(node, list) or node[0] not in label_tags]
    )

    def partitions(graph):
        groups = defaultdict(set)
        for terminal, net in graph.terminal_nets.items():
            groups[net].add(terminal)
        return {frozenset(group) for group in groups.values()}

    if partitions(drawing) != partitions(without_labels):
        raise ValueError("Common monitor contains a label-only connection")
    return drawing


def validate(drawing=None):
    drawing = drawing or visible_graph(cad.parse(SOURCE.read_text(encoding="utf-8")))

    def identity(pin):
        return f"{pin.reference}:{pin.number}"

    if set(drawing.label_nets) != set(NETS) or len(set(drawing.label_nets.values())) != len(NETS):
        raise ValueError("Monitor named nets are missing, extra or unintentionally joined")
    rows = []
    for name, expected in NETS.items():
        net = drawing.by_label(name)
        actual = sorted(
            identity(pin) for key, pin in drawing.pins.items() if drawing.terminal_nets[key] == net
        )
        if actual != sorted(expected.split()):
            raise ValueError(f"{name}: unexpected terminal partition {actual}")
        if any(
            drawing.pins[key].position in drawing.no_connects
            for key in drawing.pins
            if drawing.terminal_nets[key] == net
        ):
            raise ValueError(f"{name}: connected terminal marked no-connect")
        rows.append([name, ", ".join(actual)])
    unused = {
        identity(pin)
        for key, pin in drawing.pins.items()
        if drawing.terminal_nets[key] not in drawing.label_nets.values()
    }
    if (
        unused != UNUSED
        or {identity(pin) for pin in drawing.pins.values() if pin.position in drawing.no_connects}
        != UNUSED
    ):
        raise ValueError("Monitor unused terminal identities/no-connect flags changed")
    # Both controller schedules are tied to the fixed software channels and common group.
    for station in STATIONS:
        expected = {name for name, _ in drawn_rows(station)}
        if not expected <= set(NETS) or "IN.COM1" not in expected:
            raise ValueError(f"{station}: acquisition terminals do not cover drawn pickoffs")
    return rows
