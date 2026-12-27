#!/usr/bin/env python3
"""Check KiCad source closure and approved electrical signatures; optionally run isolated CLI checks."""

import argparse
import collections
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "docs/engineering/kicad-portability.json"


class Atom(str):
    """Distinguish unquoted KiCad atoms from quoted field strings."""


# Parse native s-expressions without consulting the machine's KiCad configuration.
def parse(text):
    stack = []
    result = None
    for token in re.findall(r'\(|\)|"(?:\\.|[^"\\])*"|[^\s()]+', text):
        if token == "(":
            if result is not None and not stack:
                raise ValueError("Multiple KiCad root expressions")
            item = []
            if stack:
                stack[-1].append(item)
            stack.append(item)
        elif token == ")":
            if not stack:
                raise ValueError("Unbalanced KiCad expression")
            result = stack.pop()
        else:
            if not stack:
                raise ValueError("Token outside KiCad expression")
            stack[-1].append(json.loads(token) if token.startswith('"') else Atom(token))
    if stack or not result:
        raise ValueError("Incomplete KiCad expression")
    return result


# Serialize a library expression using native quoting and readable indentation.
def dumps(value, level=0):
    if isinstance(value, Atom):
        return str(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if not any(isinstance(item, list) for item in value):
        return "(" + " ".join(dumps(item, level + 1) for item in value) + ")"
    return (
        "("
        + "".join(
            ("\n" + "  " * (level + 1) if isinstance(item, list) else " " if i else "")
            + dumps(item, level + 1)
            for i, item in enumerate(value)
        )
        + ")"
    )


# Find immediate children with a particular KiCad tag.
def children(node, name):
    return [item for item in node if isinstance(item, list) and item and item[0] == name]


# Read the first immediate tagged child or return an empty node.
def child(node, name):
    return next(iter(children(node, name)), [])


# Walk tagged expressions recursively, including nested symbol units.
def walk(node, name):
    if isinstance(node, list):
        if node and node[0] == name:
            yield node
        for item in node:
            if isinstance(item, list):
                yield from walk(item, name)


# Canonicalize native numeric atoms without changing quoted pin numbers or component values.
def canonical(value):
    if isinstance(value, Atom):
        if re.fullmatch(r"-?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?", value):
            number = Decimal(value)
            return {"number": str(number.normalize()) if number else "0"}
        return {"atom": str(value)}
    if isinstance(value, (list, tuple)):
        return [canonical(item) for item in value]
    if isinstance(value, dict):
        return {key: canonical(item) for key, item in value.items()}
    return value


# Hash semantic data so ordinary KiCad numeric formatting does not masquerade as rewiring.
def digest(value):
    return hashlib.sha256(
        json.dumps(canonical(value), ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


# Protect all electrical primitives, symbol caches, placements and component fields by UUID.
def signatures(tree):
    tags = {
        "symbol",
        "lib_symbols",
        "wire",
        "bus",
        "junction",
        "label",
        "global_label",
        "hierarchical_label",
        "sheet",
        "no_connect",
        "bus_entry",
        "netclass_flag",
    }
    electrical = [node for node in tree if isinstance(node, list) and node and node[0] in tags]
    graphics = [
        node
        for node in tree
        if isinstance(node, list)
        and node
        and node[0]
        in {"text", "rectangle", "circle", "polyline", "arc", "bezier", "image", "text_box"}
    ]

    # KiCad can reorder top-level objects when saving; UUIDs preserve identity.
    def order(node):
        identifier = child(node, "uuid")
        return str(node[0]), str(identifier[1]) if identifier else ""

    return {
        "electrical": digest(sorted(electrical, key=order)),
        "graphics": digest(sorted(graphics, key=order)),
    }


# Resolve only declared project-relative resources and reject workstation-specific paths.
def inside(path, base=ROOT):
    resolved = path.resolve()
    if not resolved.is_relative_to(base.resolve()):
        raise ValueError(f"Resource escapes repository: {path}")
    if not resolved.is_file():
        raise ValueError(f"Missing resource: {path}")
    return resolved


# Normalize existing ERC counts while retaining raw issue reports for engineering review.
def erc_summary(report):
    issues = [item for sheet in report.get("sheets", []) for item in sheet.get("violations", [])]
    library = {"lib_symbol_issues", "lib_symbol_mismatch"}
    # Legacy duplicate/blank pin numbers make KiCad choose different item UUIDs
    # for the same issue. Counts stay stable; source and netlist hashes protect location/intent.
    # Legacy blank-number pins may produce different duplicate notices when a net
    # acquires another alias. Preserve every notice/count, but use native source
    # signatures and exact netlist endpoint membership to protect those pins.
    # Numbered duplicate-pin errors remain part of the electrical issue hash.
    identities = sorted(
        (v["type"], v["severity"])
        for v in issues
        if v["type"] not in library
        and not (
            v["type"] == "duplicate_pins" and re.match(r"Pin\s+on symbol", v.get("description", ""))
        )
    )
    return {
        "electrical_issue_hash": digest(identities),
        "counts": dict(collections.Counter(v["severity"] for v in issues)),
        "types": dict(collections.Counter(v["type"] for v in issues)),
    }


# Compare emitted component values and net endpoints without timestamps or source-directory metadata.
def netlist_signature(path):
    tree = ET.parse(path)
    components = sorted(
        (
            node.get("ref"),
            node.findtext("value"),
            node.findtext("footprint"),
            tuple(sorted(node.find("libsource").attrib.items())),
        )
        for node in tree.findall(".//components/comp")
    )
    # KiCad's generated names and winning aliases vary with legacy duplicate pins.
    # Preserve endpoint membership here; exact native label text is protected by signatures().
    nets = sorted(
        sorted(tuple(sorted(pin.attrib.items())) for pin in node.findall("node"))
        for node in tree.findall(".//nets/net")
    )
    return digest({"components": components, "nets": nets})


# Reject quoted coordinate numbers before KiCad reports an opaque load failure.
def check_coordinates(tree):
    for tag in ("at", "xy", "start", "end", "size"):
        for node in walk(tree, tag):
            if any(
                type(value) is str and re.fullmatch(r"-?\d+(?:\.\d+)?", value) for value in node[1:]
            ):
                raise ValueError("Quoted numeric coordinate in " + tag)


# Check resource closure, hierarchy, cached symbol aliases and the approved source baseline.
def check(manifest_path=MANIFEST, root=ROOT):
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for row in manifest["drawings"]:
        path = inside(root / row["path"], root)
        tree = parse(path.read_text(encoding="utf-8"))
        check_coordinates(tree)
        actual = signatures(tree)
        for kind, expected in row["baseline"].items():
            if actual[kind] != expected:
                raise ValueError(
                    f"{row['path']}: approved {kind} baseline changed; review before updating it"
                )
        caches = {n[1]: n for n in children(child(tree, "lib_symbols"), "symbol")}
        for instance in children(tree, "symbol"):
            lib_id = child(instance, "lib_id")[1]
            cached = child(instance, "lib_name")
            cache_key = cached[1] if cached else lib_id
            if cache_key not in caches:
                raise ValueError(f"{path}: missing embedded definition for {cache_key}")
            if lib_id.split(":")[0] not in manifest["library_nicknames"]:
                raise ValueError(f"{path}: undeclared library {lib_id}")
        for node in walk(tree, "property"):
            if node[1].lower() == "sheetfile":
                target = inside(path.parent / node[2], root)
                if target.relative_to(root).as_posix() not in {
                    d["path"] for d in manifest["drawings"]
                }:
                    raise ValueError(f"Unlisted hierarchical sheet: {target}")
            if node[1] in {"Footprint", "Sim.Library", "Spice_Lib_File"} and node[2] not in {
                "",
                "~",
            }:
                raise ValueError(f"{path}: new external resource requires declaration: {node[1]}")
        project = inside(path.with_suffix(".kicad_pro"), root)
        settings = json.loads(project.read_text(encoding="utf-8"))
        serialized = json.dumps(settings)
        if re.search(r"[A-Za-z]:[\\/]|/home/|/mnt/|\$\{MY_", serialized):
            raise ValueError(f"{project}: workstation-specific project setting")
        table = parse(inside(path.parent / "sym-lib-table", root).read_text(encoding="utf-8"))
        for entry in children(table, "lib"):
            uri = child(entry, "uri")[1]
            if not uri.startswith("${KIPRJMOD}/"):
                raise ValueError(f"{path}: non-portable library URI {uri}")
            library_path = inside(path.parent / uri.replace("${KIPRJMOD}/", "", 1), root)
            library = parse(library_path.read_text(encoding="utf-8"))
            names = {s[1] for s in children(library, "symbol")}
            for instance in children(tree, "symbol"):
                nickname, name = child(instance, "lib_id")[1].split(":", 1)
                if nickname == child(entry, "name")[1] and name not in names:
                    raise ValueError(f"{path}: missing library symbol {nickname}:{name}")
    library_file = inside(root / manifest["custom_library"], root)
    if (
        digest(parse(library_file.read_text(encoding="utf-8")))
        != manifest["custom_library_baseline"]
    ):
        raise ValueError("Approved custom library changed; review pin/unit/variant differences")
    return manifest


# Translate local paths only when invoking the installed Windows KiCad from WSL.
def argument(path, cli):
    if str(cli).lower().endswith(".exe") and os.name != "nt":
        return subprocess.check_output(["wslpath", "-w", str(path)], text=True).strip()
    return str(path)


# Respect explicit installations and fall back to the standard Windows location under WSL.
def installed_cli() -> str:
    if "KICAD_CLI" in os.environ:
        return os.environ["KICAD_CLI"]
    version = json.loads(MANIFEST.read_bytes())["kicad_version"].rsplit(".", 1)[0]
    windows = Path("/mnt/c/Program Files/KiCad") / version / "bin/kicad-cli.exe"
    return shutil.which("kicad-cli") or (str(windows) if windows.is_file() else "kicad-cli")


# Use the same version gate for guide exports and isolated electrical checks.
def check_version(cli: str, env: dict[str, str] | None = None) -> None:
    expected = json.loads(MANIFEST.read_bytes())["kicad_version"]
    try:
        version = subprocess.check_output([cli, "version"], env=env, text=True).strip()
    except FileNotFoundError as error:
        raise ValueError(f"Set KICAD_CLI to the installed KiCad {expected} executable.") from error
    if version != expected:
        raise ValueError(
            f"Expected KiCad {expected}, found {version}. Notify the owner and request the "
            "manual GitHub KiCad portability check. Confirm its installer pin before testing "
            "a new version. Do not update electrical baselines automatically."
        )


# Prepare a disposable configuration with official stock libraries, never private tables.
def isolated_environment(config, cli, stock_table, *, verify_version=False):
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("KICAD", "MY_SYMBOL", "MY_FOOTPRINT", "MY_3DMODEL"))
    }
    env["KICAD_CONFIG_HOME"] = str(config)
    if str(cli).lower().endswith(".exe") and os.name != "nt":
        env["WSLENV"] = env.get("WSLENV", "") + ":KICAD_CONFIG_HOME/p"
    destination = config / "10.0"
    destination.mkdir(parents=True)
    if verify_version:
        check_version(str(cli), env)
    if not stock_table.is_file():
        raise ValueError(
            f"Missing {stock_table}. Set KICAD_STOCK_TABLE to the official sym-lib-table."
        )
    shutil.copyfile(stock_table, destination / "sym-lib-table")
    return env


# Run the pinned CLI on scratch copies and compare existing electrical ERC evidence.
def cli_check(manifest, cli, stock_table, output, root=ROOT):
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="kicad-check-") as temp:
        scratch = Path(temp)
        tree = scratch / "tree"
        for row in manifest["drawings"]:
            path = root / row["path"]
            for source in [path, path.with_suffix(".kicad_pro"), path.parent / "sym-lib-table"]:
                target = tree / source.relative_to(root)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
        source = root / manifest["custom_library"]
        target = tree / source.relative_to(root)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        env = isolated_environment(scratch / "config", cli, stock_table, verify_version=True)
        results = []
        for index, row in enumerate(manifest["drawings"]):
            folder = output / f"{index:02d}"
            folder.mkdir(exist_ok=True)
            source = tree / row["path"]
            for name, args in [
                ("pdf", ["sch", "export", "pdf", "-o", argument(folder / "drawing.pdf", cli)]),
                (
                    "netlist",
                    [
                        "sch",
                        "export",
                        "netlist",
                        "--format",
                        "kicadxml",
                        "-o",
                        argument(folder / "drawing.net", cli),
                    ],
                ),
                (
                    "erc",
                    [
                        "sch",
                        "erc",
                        "--format",
                        "json",
                        "--severity-all",
                        "--exit-code-violations",
                        "-o",
                        argument(folder / "erc.json", cli),
                    ],
                ),
            ]:
                proc = subprocess.run(
                    [str(cli), *args, argument(source, cli)],
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=90,
                )
                (folder / (name + ".log")).write_text(proc.stdout + proc.stderr, encoding="utf-8")
                if proc.returncode not in ({0, 5} if name == "erc" else {0}):
                    raise ValueError(f"{row['path']}: {name} failed; see {folder}")
            if netlist_signature(folder / "drawing.net") != row["netlist_baseline"]:
                raise ValueError(
                    f"{row['path']}: exported connectivity or component values changed"
                )
            report = json.loads((folder / "erc.json").read_text(encoding="utf-8"))
            summary = erc_summary(report)
            if summary["types"].get("lib_symbol_issues", 0):
                raise ValueError(f"{row['path']}: unresolved symbol library")
            if summary["electrical_issue_hash"] != row["erc_baseline"]["electrical_issue_hash"]:
                raise ValueError(
                    f"{row['path']}: electrical ERC changed; compare reports, never silently waive it"
                )
            results.append({"path": row["path"], **summary})
        (output / "summary.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
        return results


# Keep source-only checks usable without installing KiCad or monitor development packages.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--capture",
        action="store_true",
        help="Print current signatures for human baseline review; never accept/write them automatically",
    )
    parser.add_argument("--cli", help="Pinned kicad-cli executable; omit for source-only checks")
    parser.add_argument("--stock-table", type=Path, help="Official KiCad 10 template/sym-lib-table")
    parser.add_argument("--output", type=Path, default=ROOT / "build/kicad-check")
    args = parser.parse_args()
    if args.capture:
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        print(
            json.dumps(
                {
                    row["path"]: signatures(parse((ROOT / row["path"]).read_text(encoding="utf-8")))
                    for row in manifest["drawings"]
                },
                indent=2,
            )
        )
        return
    manifest = check()
    if args.cli:
        if not args.stock_table or not args.stock_table.is_file():
            parser.error(
                "--stock-table must identify the installed official template/sym-lib-table"
            )
        cli_check(manifest, args.cli, args.stock_table, args.output)
    print(
        f"PASS: {len(manifest['drawings'])} portable KiCad drawings; electrical baseline preserved"
    )


if __name__ == "__main__":
    main()
