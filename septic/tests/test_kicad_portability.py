"""Protect CAD dependencies and electrical intent without requiring KiCad for unit tests."""

import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from tools import check_kicad as cad

ROOT = Path(__file__).resolve().parents[1]
MONITOR = ROOT / "docs/engineering/monitor-schematic"


class KiCadPortabilityTests(unittest.TestCase):
    # Copy declared resources so tests cannot mutate the real engineering sources.
    def fixture(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        # Match canonical resource paths, including Windows short-name aliases.
        root = Path(temp.name).resolve()
        manifest = json.loads(cad.MANIFEST.read_text(encoding="utf-8"))
        names = {manifest["custom_library"], str(cad.MANIFEST.relative_to(ROOT))}
        for row in manifest["drawings"]:
            path = Path(row["path"])
            names.update(
                [str(path), str(path.with_suffix(".kicad_pro")), str(path.parent / "sym-lib-table")]
            )
        for name in names:
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, target)
        return root, root / cad.MANIFEST.relative_to(ROOT)

    # The actual engineering tree retains every approved dependency and electrical signature.
    def test_current_native_sources_are_closed(self):
        manifest = cad.check()
        self.assertEqual(len(manifest["drawings"]), 3)
        self.assertEqual(
            [
                Path(row["path"]).name
                for row in manifest["drawings"]
                if "monitor-schematic" in row["path"]
            ],
            ["common-monitor.kicad_sch"],
        )
        self.assertEqual(
            sorted(p.name for p in MONITOR.glob("*.kicad_sch")), ["common-monitor.kicad_sch"]
        )
        self.assertEqual(
            sorted(p.name for p in MONITOR.glob("*.kicad_pro")), ["common-monitor.kicad_pro"]
        )
        self.assertFalse(
            any("lakeside-controller-pickoffs" in row["path"] for row in manifest["drawings"])
        )
        self.assertEqual(manifest["kicad_version"], "10.0.6")

    # An unexpected local version must explain how to check portability before exporting.
    def test_version_change_reminder(self):
        with (
            patch.object(cad.subprocess, "check_output", return_value="unexpected"),
            self.assertRaisesRegex(ValueError, "found unexpected.*GitHub KiCad portability"),
        ):
            cad.check_version("kicad-cli")

    # Native atoms and quoted fields survive serialization with their original meaning.
    def test_parser_and_serializer_preserve_quoting(self):
        tree = cad.parse('(symbol "A B" (number 1) (field "1"))')
        self.assertEqual(cad.parse(cad.dumps(tree)), tree)
        self.assertIsInstance(tree[2][1], cad.Atom)
        self.assertNotIsInstance(tree[3][1], cad.Atom)
        with self.assertRaises(ValueError):
            cad.parse("(unclosed")
        with self.assertRaises(ValueError):
            cad.parse("outside")

    # Label-placement edits must retain numeric atoms so both GUI and CLI can load them.
    def test_quoted_coordinates_rejected(self):
        cad.check_coordinates(cad.parse("(wire (pts (xy 1 2) (xy 3 4)))"))
        with self.assertRaisesRegex(ValueError, "Quoted numeric"):
            cad.check_coordinates(cad.parse('(global_label "IN6" (at "1" 2 0))'))

    # Blank legacy pin notices stay visible while numbered duplicate errors remain hash-significant.
    def test_duplicate_pin_alias_reporting(self):
        def report(description):
            return {
                "sheets": [
                    {
                        "violations": [
                            {
                                "type": "duplicate_pins",
                                "severity": "error",
                                "description": description,
                            }
                        ]
                    }
                ]
            }

        blank = cad.erc_summary(report("Pin  on symbol 'IR4' is connected to different nets"))
        numbered = cad.erc_summary(report("Pin 1 on symbol 'R4' is connected to different nets"))
        empty = cad.erc_summary({"sheets": []})
        self.assertEqual(blank["counts"], {"error": 1})
        self.assertEqual(blank["electrical_issue_hash"], empty["electrical_issue_hash"])
        self.assertNotEqual(numbered["electrical_issue_hash"], empty["electrical_issue_hash"])

    # Saving native coordinates with different decimal formatting must not imply a circuit change.
    def test_semantic_numeric_formatting(self):
        self.assertEqual(
            cad.digest(cad.parse("(at 1.000 2.50 0)")), cad.digest(cad.parse("(at 1 2.5 0.0)"))
        )
        self.assertNotEqual(cad.digest(cad.parse("(pin 1)")), cad.digest(cad.parse('(pin "1")')))

    # KiCad save ordering must not cause a false circuit change.
    def test_native_object_order_does_not_change_intent(self):
        source = MONITOR / "common-monitor.kicad_sch"
        tree = cad.parse(source.read_text(encoding="utf-8"))
        reordered = [tree[0], *reversed(tree[1:])]
        self.assertEqual(cad.signatures(tree), cad.signatures(reordered))

    # Recovery preserves pin names, numbers, coordinates and types in every variant.
    def test_reusable_library_preserves_all_source_pins(self):
        manifest = json.loads(cad.MANIFEST.read_text(encoding="utf-8"))
        definitions = {
            item[1]: item
            for item in cad.children(
                cad.parse((ROOT / manifest["custom_library"]).read_text(encoding="utf-8")), "symbol"
            )
        }
        self.assertEqual(
            set(definitions), {row["symbol"] for row in manifest["custom_symbol_provenance"]}
        )
        for row in manifest["custom_symbol_provenance"]:
            tree = cad.parse((ROOT / row["source"]).read_text(encoding="utf-8"))
            caches = {
                item[1]: item for item in cad.children(cad.child(tree, "lib_symbols"), "symbol")
            }
            recovered = definitions[row["symbol"]]
            self.assertEqual(
                sorted(cad.walk(caches[row["cached_definition"]], "pin"), key=cad.dumps),
                sorted(cad.walk(recovered, "pin"), key=cad.dumps),
            )
            for unit in cad.children(recovered, "symbol"):
                self.assertTrue(unit[1].startswith(row["symbol"] + "_"))

    # Wiring edits fail even if an exporter merges ambiguous reference designators.
    def test_wiring_change_cannot_pass_baseline(self):
        root, manifest_path = self.fixture()
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        path = root / manifest["drawings"][0]["path"]
        tree = cad.parse(path.read_text(encoding="utf-8"))
        point = next(cad.walk(cad.child(tree, "wire"), "xy"))
        point[1] = cad.Atom("999.0")
        path.write_text(cad.dumps(tree), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "electrical baseline changed"):
            cad.check(manifest_path, root)

    def test_missing_installed_project_rejected(self):
        root, manifest_path = self.fixture()
        (root / "docs/engineering/sandfilter-schematic/sandfilter-controller.kicad_pro").unlink()
        with self.assertRaisesRegex(ValueError, "Missing resource"):
            cad.check(manifest_path, root)

    # Library tables cannot depend on paths outside the repository.
    def test_external_library_escape_rejected(self):
        root, manifest_path = self.fixture()
        path = root / "docs/engineering/lakeside-schematic/sym-lib-table"
        path.write_text(
            path.read_text(encoding="utf-8").replace(
                "../libraries/Septic.kicad_sym", "../../../../../../outside.kicad_sym"
            ),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "escapes repository"):
            cad.check(manifest_path, root)

    # Reusable library changes require explicit review as well as cached-source checks.
    def test_library_mutation_rejected(self):
        root, manifest_path = self.fixture()
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        p = root / manifest["custom_library"]
        p.write_text(
            p.read_text(encoding="utf-8").replace("(in_bom yes)", "(in_bom no)", 1),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "custom library changed"):
            cad.check(manifest_path, root)

    # An arbitrary representative power flag may change; additional issues must remain detectable.
    def test_erc_normalization_retains_counts(self):
        def report(identifier, count=1):
            return {
                "sheets": [
                    {
                        "violations": [
                            {
                                "type": "power_pin_not_driven",
                                "severity": "error",
                                "items": [{"uuid": identifier}],
                            }
                            for _ in range(count)
                        ]
                    }
                ]
            }

        self.assertEqual(
            cad.erc_summary(report("a"))["electrical_issue_hash"],
            cad.erc_summary(report("b"))["electrical_issue_hash"],
        )
        self.assertNotEqual(
            cad.erc_summary(report("a"))["electrical_issue_hash"],
            cad.erc_summary(report("a", 2))["electrical_issue_hash"],
        )

    # Auto-generated net names may change; endpoint groups and component values may not.
    def test_netlist_comparison_protects_endpoints_and_values(self):
        xml = '<export><components><comp ref="K1"><value>Relay</value><libsource lib="Septic" part="Relay"/></comp></components><nets><net name="Net-(K1)" code="1"><node ref="K1" pin="1"/><node ref="K2" pin="2"/></net></nets></export>'
        with tempfile.TemporaryDirectory() as temp:
            a = Path(temp) / "a.net"
            b = Path(temp) / "b.net"
            a.write_text(xml, encoding="utf-8")
            b.write_text(xml.replace("Net-(K1)", "Net-(K1)_2"), encoding="utf-8")
            self.assertEqual(cad.netlist_signature(a), cad.netlist_signature(b))
            b.write_text(xml.replace('pin="2"', 'pin="3"'), encoding="utf-8")
            self.assertNotEqual(cad.netlist_signature(a), cad.netlist_signature(b))
            b.write_text(
                xml.replace("<value>Relay</value>", "<value>Changed</value>"), encoding="utf-8"
            )
            self.assertNotEqual(cad.netlist_signature(a), cad.netlist_signature(b))

    # Native enclosure and color edits are protected by the source signatures.
    def test_native_monitor_presentation_is_in_source(self):
        source = MONITOR / "common-monitor.kicad_sch"
        tree = cad.parse(source.read_text(encoding="utf-8"))
        before = cad.signatures(tree)
        rectangle = cad.child(tree, "rectangle")
        point = cad.child(rectangle, "start")
        point[1] = cad.Atom("999.0")
        after = cad.signatures(tree)
        self.assertEqual(before["electrical"], after["electrical"])
        self.assertNotEqual(before["graphics"], after["graphics"])
        wire = cad.child(tree, "wire")
        cad.child(cad.child(wire, "stroke"), "color")[1] = cad.Atom("17")
        self.assertNotEqual(before["electrical"], cad.signatures(tree)["electrical"])
