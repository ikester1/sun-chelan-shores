"""Compare extracted controller topology with fresh KiCad XML netlists."""

import argparse
import copy
import os
import shutil
from pathlib import Path
import subprocess
import tempfile
import uuid

from tools import check_kicad as cad
from tools.electrical import connectivity as graph


def verification_copy(tree):
    """Disambiguate the exporter keys in a disposable, geometry-identical copy."""
    labeled = copy.deepcopy(tree)
    libraries = {
        item[1]: item for item in cad.children(cad.child(labeled, "lib_symbols"), "symbol")
    }
    for library in libraries.values():
        if not cad.child(library, "power"):
            for number, pin in enumerate(cad.walk(library, "pin"), 1):
                cad.child(pin, "number")[1] = str(number)
    terminals = {}
    for index, instance in enumerate(cad.children(labeled, "symbol"), 1):
        library = graph.library_symbol(instance, libraries)
        if graph.properties(instance)["Reference"].startswith("#"):
            continue
        reference = f"X{index}"
        next(field for field in cad.children(instance, "property") if field[1] == "Reference")[
            2
        ] = reference
        for path in cad.walk(cad.child(instance, "instances"), "path"):
            cad.child(path, "reference")[1] = reference
        instance_id = graph.identifier(instance)
        instance[:] = [item for item in instance if not isinstance(item, list) or item[0] != "pin"]
        for pin_index, pin in enumerate(graph.instance_pins(instance, library), 1):
            number = cad.child(pin, "number")[1]
            pin_id = str(uuid.uuid5(uuid.UUID(instance_id), number))
            instance.append([cad.Atom("pin"), number, [cad.Atom("uuid"), cad.Atom(pin_id)]])
            terminals[reference, number] = graph.Terminal(instance_id, pin_index)
    return labeled, terminals


def verify(cli, stock_table, output):
    manifest = cad.check()
    cad.cli_check(manifest, cli, stock_table, output / "native")
    with tempfile.TemporaryDirectory(prefix="controller-connectivity-") as directory:
        scratch = Path(directory)
        env = cad.isolated_environment(scratch / "config", cli, stock_table)
        for row in manifest["drawings"]:
            original = cad.ROOT / row["path"]
            tree = cad.parse(original.read_text(encoding="utf-8"))
            if not (
                original.stem.endswith("-controller")
                or row["role"] == "proposed-monitor-electrical"
            ):
                continue
            drawing = graph.extract(tree)
            labeled, terminals = verification_copy(tree)
            source = scratch / original.name
            source.write_text(cad.dumps(labeled) + "\n", encoding="utf-8")
            destination = output / f"{source.stem}-terminal-identities.net"
            subprocess.run(
                [
                    str(cli),
                    "sch",
                    "export",
                    "netlist",
                    "--format",
                    "kicadxml",
                    "-o",
                    cad.argument(destination, cli),
                    cad.argument(source, cli),
                ],
                env=env,
                timeout=90,
                check=True,
            )
            graph.compare_export(drawing, destination, terminals)
            print(
                f"{source.stem}: verified {len(terminals)} native terminals and {len(drawing.wires)} wires"
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", default=cad.installed_cli())
    parser.add_argument("--stock-table", type=Path, default=os.environ.get("KICAD_STOCK_TABLE"))
    parser.add_argument("--output", type=Path, default=cad.ROOT / "build/electrical-connectivity")
    args = parser.parse_args()
    executable = Path(shutil.which(args.cli) or args.cli)
    table = args.stock_table or executable.parent.parent / "share/kicad/template/sym-lib-table"
    verify(args.cli, table, args.output.resolve())


if __name__ == "__main__":
    main()
