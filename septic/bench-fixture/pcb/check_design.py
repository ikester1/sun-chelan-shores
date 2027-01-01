#!/usr/bin/env python3
"""Check the K.9 drawing, BOM and DigiKey list against a KiCad XML netlist."""

import argparse
import csv
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from math import log
from pathlib import Path
from xml.etree import ElementTree

HERE = Path(__file__).resolve().parent
ORDER = HERE / "DigiKey-order-candidate.csv"
ORDER_FIELDS = ["Part Number", "Quantity", "Customer Reference"]


def check_order(purchases, write_order):
    """Compare the one-board upload with the purchases in the checked BOM."""
    assert len(purchases) == 21 and sum(q for q, _ in purchases.values()) == 61
    rows = [[sku, str(qty), label] for sku, (qty, label) in purchases.items()]
    if write_order:
        with ORDER.open("w", newline="", encoding="ascii") as file:
            writer = csv.writer(file, lineterminator="\n")
            writer.writerow(ORDER_FIELDS)
            writer.writerows(rows)
    with ORDER.open(newline="", encoding="ascii") as file:
        reader = csv.reader(file)
        assert next(reader) == ORDER_FIELDS, "Check DigiKey column names"
        assert sorted(reader) == sorted(rows), "DigiKey upload differs from BOM purchases"
    print(f"Verified {ORDER.name} for one fixture including the J1 adapter and C11 spare.")


def check_bom(parts):
    """Match purchases and stock to the drawing and account for both bench supplies."""
    seen = set()
    purchases = {}
    shortages = []
    equipment = []
    costs = {"Fit": Decimal(0), "Supply": Decimal(0), "Spare": Decimal(0)}
    counts = defaultdict(int)
    with (HERE / "BOM.csv").open(newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            qty = int(row["Qty"])
            status = row["Status"]
            refs = row["References"].split()
            if status == "Equipment":
                equipment.append((row["MPN"], row["Value"], qty))
            counts[status] += qty
            if status == "Supply":
                assert row["MPN"] == "PYA10A050200" and row["Value"] == "5 V DC / 2 A"
            if status in costs:
                buy = int(row["Buy Qty"])
                assert buy >= qty, row["MPN"]
                amount = Decimal(row["Unit USD"]) * buy
                extended = amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                assert extended > 0 and Decimal(row["Extended USD"]) == extended, row["MPN"]
                costs[status] += extended
                assert row["Source"].startswith("https://www.digikey.com/en/products/detail/"), row[
                    "MPN"
                ]
                sku = row["DigiKey Part Number"]
                assert sku and sku not in purchases, sku
                label = row["References"]
                if status == "Supply":
                    label = "J1 adapter"
                elif status == "Spare":
                    assert row["MPN"] == "FG24X7R1H225KRT00" and row["Value"] == "2.2u"
                    label = "C11 spare - do not fit"
                elif len(refs) == 12:
                    label = f"{refs[0]}-{refs[-1]}"
                purchases[sku] = (buy, f"Rev K.9 {label}")
                listed = int(row["Listed Stock"])
                assert listed >= 0, sku
                if listed < buy:
                    shortages.append(f"{sku} needs {buy}, listed {listed}")
            else:
                assert not row["DigiKey Part Number"] and not row["Listed Stock"], row
                assert row["Buy Qty"] == ("0" if status == "Stock" else ""), row
                assert not row["Unit USD"] and not row["Extended USD"], row
            if status in ("Fit", "Stock", "Pad", "DNP"):
                assert len(refs) == qty > 0, row
            else:
                assert not refs and status in (
                    "Supply",
                    "Spare",
                    "Equipment",
                    "Received",
                    "Harness",
                    "Hold",
                ), row
            for ref in refs:
                assert ref in parts and ref not in seen, ref
                seen.add(ref)
                info = parts[ref]
                for field in ("Manufacturer", "MPN", "Package"):
                    assert info[field] == row[field], (ref, field)
                if not ref.startswith("TP"):
                    assert info["Value"] == row["Value"], ref
                assert (status == "Pad") == (info["MPN"] == "PTH"), ref
                assert (status == "Stock") == (info["Manufacturer"] in {"Stock", "ELEGOO"}), ref
                assert (status == "DNP") == ("dnp" in info), ref
                assert info["Function"] == row["Notes"], ref
    assert purchases["P814-ND"] == (2, "Rev K.9 C1 C3")
    assert purchases["SUP70101EL-GE3-ND"] == (1, "Rev K.9 Q5")
    assert purchases["13-MF0207FTE52-47K5CT-ND"] == (2, "Rev K.9 R51 R52")
    assert purchases["13-MFR-25FRF52-620RCT-ND"] == (1, "Rev K.9 R10")
    assert purchases["445-180206-ND"] == (1, "Rev K.9 C11")
    assert purchases["445-181260-ND"] == (1, "Rev K.9 C11 spare - do not fit")
    assert seen == set(parts), set(parts) - seen
    assert equipment == [("TBD", "5 V DC / 1 A min", 1)]
    assert (counts["Fit"], counts["Stock"], counts["Pad"]) == (59, 7, 15)
    assert counts["Supply"] == counts["Spare"] == 1
    assert costs == {
        "Fit": Decimal("50.41"),
        "Supply": Decimal("5.70"),
        "Spare": Decimal("0.54"),
    }, costs
    print(
        f"{len(seen)} schematic references, {counts['Fit'] + counts['Stock']} fitted items including W1."
    )
    print(
        f"Board purchases USD {costs['Fit']:.2f}, with J1 adapter and spare USD {sum(costs.values()):.2f}."
    )
    print(f"{len(purchases)} DigiKey lines in the BOM snapshot. {len(shortages)} short.")
    for shortage in shortages:
        print(shortage)
    return purchases


def check_isolation(pins):
    """Conservatively join every pin on a part except verified galvanic barriers."""
    boundaries = {f"K{i}": {"1", "2"} for i in range(1, 13)}
    groups = defaultdict(set)
    for endpoint, net in pins.items():
        ref, pin = endpoint.split(".")
        # Empty footprints still have copper pads, but no component joins them.
        if ref not in {"C5", "D2"}:
            groups[ref, pin in boundaries.get(ref, set())].add(net)
    control = {"DGND"}
    while True:
        before = len(control)
        for neighbors in groups.values():
            if control & neighbors:
                control.update(neighbors)
        if len(control) == before:
            break
    expected = {"DGND", "ISO5", "VBUS", "VSYS"}
    for i in range(12):
        expected.update((f"GP{i}", f"SINK{i}", f"LED{i}"))
    assert control == expected, control ^ expected
    assert control.isdisjoint(
        {"ADAPTER", "FUSED", "P5", "EN", "TIMER", "FLAG_N", "RETRY", "RET", "HV", "VIN"}
    )
    for ref in boundaries:
        assert groups[ref, True] <= control and groups[ref, False].isdisjoint(control), ref


def check_channels(parts, pins):
    """Trace each GPIO through one optorelay to its wire pad, including the spare."""
    gpio_pins = (1, 2, 4, 5, 6, 7, 9, 10, 11, 12, 14, 15)
    terminals = "J4.2 J4.3 J4.4 J3.1 J3.2 J3.3 J3.4 J2.1 J2.2 J2.3 J2.4 J6.1".split()
    for i, (gpio, terminal) in enumerate(zip(gpio_pins, terminals)):
        driver = "U3" if i < 6 else "U4"
        relay = f"K{1 + i}"
        led, ballast = f"R{59 + i}", f"R{71 + i}"
        assert parts[relay]["MPN"] == parts[relay]["Value"] == "AQY284EH"
        assert parts[relay]["Package"] == "DIP-4"
        assert parts[ballast]["MPN"] == "FMP200JR-52-15K"
        assert parts[led]["MPN"] == "MFR-25FRF52-390R"
        assert parts[ballast]["Value"] == "15k 2W"
        assert parts[led]["Value"] == "390"
        assert pins[f"U2.{gpio}"] == pins[f"{driver}.{1 + i % 6}"] == f"GP{i}"
        assert pins[led + ".1"] == "ISO5"
        assert pins[led + ".2"] == pins[relay + ".1"] == f"LED{i}"
        assert pins[f"{driver}.{16 - i % 6}"] == pins[relay + ".2"] == f"SINK{i}"
        assert pins[ballast + ".2"] == "HV"
        assert pins[ballast + ".1"] == pins[relay + ".4"] == f"LIM{i}"
        assert pins[relay + ".3"] == pins[terminal] == f"IN{i}"


def check_controls(parts, pins):
    """Check the supply domains, protective devices and each cutoff path."""
    for ref, mpn in {
        "U2": "SC1634",
        "U3": "ULN2003AN",
        "U4": "ULN2003AN",
        "U8": "LM393P",
        "U10": "LM385BZ-1.2/NOPB",
        "U11": "MIC2545A-1YN",
        "F1": "0251001.MXL",
        "D2": "1N5819",
        "W1": "Wire",
        "Q5": "SUP70101EL-GE3",
        "C11": "FG28X5R1H105KRT00",
        "R10": "MFR-25FRF52-620R",
        "R17": "Kit 470k",
        "R29": "MFR-25FRF52-100K",
        "R30": "MFR-25FRF52-100K",
        "R31": "MFR-25FRF52-1K82",
        "R50": "MFR-25FRF52-243R",
        "R51": "MF0207FTE52-47K5",
        "R52": "MF0207FTE52-47K5",
        **{f"J{i}": "PTH" for i in range(1, 9)},
    }.items():
        assert parts[ref]["MPN"] == mpn, ref
    assert parts["Q5"]["Value"] == "SUP70101EL-GE3"
    assert "5 V DC / 2 A" in parts["J1"]["Function"]
    assert "Never supply power here" in parts["J8"]["Function"]
    assert {ref for ref, part in parts.items() if "dnp" in part} == {"C5", "D2"}
    assert "VIN and SHDN at the module" in parts["J5"]["Function"]
    assert "2 solder pads" == parts["J5"]["Package"]
    assert {"U6", "D14", "C8", "C12", "R44", "R45", "R48", "R89", "TP8"}.isdisjoint(parts)
    for value, refs in {
        "5 V BOOST": "J1",
        "NO INPUT": "J8",
        "Insulated jumper": "W1",
        "F 1 A": "F1",
        "243": "R50",
        "620": "R10",
        "470k": "R14 R17",
        "10k": "R15 R37 R49",
        "100k": "R16 R29 R30",
        "1k82": "R31",
        "47k5": "R51 R52",
        "1n": "C18",
        "22u": "C1 C3 C5",
        "1u": "C11",
        "100n": "C2 C6 C20 C24",
    }.items():
        for ref in refs.split():
            assert parts[ref]["Value"] == value, ref
    expected = {
        "ADAPTER": "J1.1 F1.1",
        "FUSED": "F1.2 Q5.2",
        "P5": "Q5.3 C1.1 C2.1 U11.5 U11.7 TP1.1 U8.8 C20.1 R14.1 R15.1 R37.1",
        "VIN": "U11.6 U11.8 C3.1 C24.1 R49.1 TP3.1 J5.1",
        "RET": "J1.2 J4.1 J5.2 J6.2 J7.2 TP2.1 Q5.1 U11.3 U8.4 U10.1 "
        "C1.2 C2.2 C3.2 C11.2 C18.2 C20.2 C24.2 R31.2 R49.2 R50.2 R52.2",
        "DGND": "J8.2 C5.2 C6.2 U3.7 U3.8 U4.7 U4.8 U2.3 U2.8 U2.13 U2.18 U2.23 U2.28 U2.33 U2.38",
        "VBUS": "U2.40 W1.1",
        "ISO5": "W1.2 J8.1 C5.1 C6.1 D2.2 U3.9 U4.9 " + " ".join(f"R{i}.1" for i in range(59, 71)),
        "VSYS": "D2.1 U2.39",
        "HV": "J7.1 R29.1 R51.1 " + " ".join(f"R{i}.2" for i in range(71, 83)),
        "ILIM": "U11.4 R50.1",
        "EN": "U11.1 U8.1 U8.7 R15.2 R17.2 TP7.1",
        "VSENSE": "R30.2 R31.1 C18.1 U8.2 TP5.1",
        "REF": "R37.2 U10.2 U8.3 U8.6 TP4.1",
        "FLAG_N": "U11.2 R10.1",
        "TIMER": "R10.2 R14.2 C11.1 R16.1 TP6.1",
        "RETRY": "R16.2 R17.1 U8.5",
    }
    for name, endpoints in expected.items():
        actual = {pin for pin, net in pins.items() if net == name}
        assert actual == set(endpoints.split()), (name, actual ^ set(endpoints.split()))
    for a, b in (("R51.2", "R52.1"), ("R29.2", "R30.1")):
        assert pins[a] == pins[b] and list(pins.values()).count(pins[a]) == 2, (a, b)
    for endpoint in "U2.16 U2.17 U2.19 U2.20 U3.10 U4.10 U10.3".split():
        assert endpoint not in pins, endpoint
    for i, name in enumerate(("P5", "RET", "VIN", "REF", "VSENSE", "TIMER", "EN"), 1):
        assert parts[f"TP{i}"]["Value"] == pins[f"TP{i}.1"] == name, name


def check_retry(parts):
    """Check the nominal drawing estimates with an ideal switch and a sustained flag."""
    # Resistances in kilohms and capacitance in microfarads give milliseconds.
    feed = float(parts["R14"]["Value"].removesuffix("k"))
    sink = float(parts["R10"]["Value"]) / 1000
    sense = float(parts["R16"]["Value"].removesuffix("k"))
    feedback = float(parts["R17"]["Value"].removesuffix("k"))
    pullup = float(parts["R15"]["Value"].removesuffix("k"))
    cap = float(parts["C11"]["Value"].removesuffix("u"))
    supply, ref, low, bias = 5.0, 1.235, 0.13, 25e-6  # volts and mA
    bleeder = sum(float(parts[r]["Value"].replace("k", ".")) for r in ("R51", "R52"))
    assert bleeder == 95.0, "Check the 95 kΩ series discharge path"
    trip = ref * (1 + 200 / 1.82)
    assert 125 < trip < 140
    # At a transition the positive input equals REF. Account for R15 on release.
    high = supply - (supply - ref) * pullup / (feedback + pullup)
    fall = ref + (ref - high) * sense / feedback - bias * sense
    rise = ref + (ref - low) * sense / feedback - bias * sense
    # When EN is low C11 charges through R14 with R16 + R17 loading it.
    down = sense + feedback
    r_charge = 1 / (1 / feed + 1 / down)
    top = r_charge * (supply / feed + (low + bias * feedback) / down)
    # When enabled, the collector floats and the flag sinks current through R10.
    up = down + pullup
    r_discharge = 1 / (1 / feed + 1 / up + 1 / sink)
    bottom = r_discharge * (supply / feed + (supply + bias * (feedback + pullup)) / up)
    assert bottom < fall < rise < top < supply
    cold = cap * r_charge * log(top / (top - rise))
    pause = cap * r_charge * log((top - fall) / (top - rise))
    # A flag at enable starts from the rising threshold, not a fully charged C11.
    startup = cap * r_discharge * log((rise - bottom) / (fall - bottom))
    fault = cap * r_discharge * log((supply - bottom) / (fall - bottom))
    assert (round(fall, 3), round(rise, 3)) == (0.448, 1.468)
    assert (round(cold), round(startup, 3), round(fault, 2), round(pause)) == (
        191,
        0.745,
        1.51,
        146,
    )
    print(
        f"Nominal estimates: {trip:.2f} V trip, {cold:.1f} ms cold, "
        f"{startup:.3f} ms flag at enable, {fault:.2f} ms flag at full charge, "
        f"{pause:.1f} ms retry pause."
    )


def drawing_parts(root: ElementTree.Element) -> dict[str, dict[str, str]]:
    """Only the wire soldered between existing pads has no board footprint."""
    special = {"U10": "K9_LM385BZ_P2.54", "Q5": "K9_TO220_D1.35"}
    parts = {}
    for part in root.findall("components/comp"):
        ref = part.attrib["ref"]
        fields = {p.attrib["name"]: p.get("value", "") for p in part.findall("property")}
        fields["Value"] = part.findtext("value", "")
        assert ref not in parts, ref
        parts[ref] = fields
        footprint = part.findtext("footprint", "")
        if ref == "W1":
            assert "exclude_from_board" in fields and not footprint
            continue
        assert "exclude_from_board" not in fields, ref
        library, _, name = footprint.partition(":")
        assert library == "DAS_Fixture", ref
        if ref in special:
            assert name == special[ref], (ref, name)
        else:
            assert name.startswith("N3_") or name == "K8_DIP8_W7.62", ref
        assert (HERE / "DAS_Fixture.pretty" / (name + ".kicad_mod")).is_file(), name
    return parts


def check(path, write_order=False):
    """Read a native KiCad XML export and run drawing-only checks."""
    root = ElementTree.parse(path)
    sheets = root.findall("design/sheet")
    assert len(sheets) == 1 and sheets[0].get("name") == "/", "Expected one fixture sheet"
    assert sheets[0].findtext("title_block/rev") == "K.9", "Stale fixture revision"
    parts = drawing_parts(root)
    pins = {}
    nets = set()
    for net in root.findall("nets/net"):
        if net.get("name").startswith("unconnected-"):
            continue
        name = net.get("name").split("/")[-1]
        assert name not in nets and len(net.findall("node")) > 1, name
        nets.add(name)
        for node in net.findall("node"):
            key = f"{node.get('ref')}.{node.get('pin')}"
            assert key not in pins, key
            pins[key] = name
    purchases = check_bom(parts)
    check_controls(parts, pins)
    check_retry(parts)
    check_channels(parts, pins)
    check_isolation(pins)
    check_order(purchases, write_order)
    print(
        f"{len(nets)} connected nets, {len(pins)} pins. Twelve paths, retry, trip and domain checks passed."
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to enable design assertions.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "netlist", type=Path, help="Fresh sch export netlist --format kicadxml output"
    )
    parser.add_argument(
        "--write-order",
        action="store_true",
        help="Regenerate the DigiKey upload after checking the design and BOM",
    )
    args = parser.parse_args()
    check(args.netlist, args.write_order)
