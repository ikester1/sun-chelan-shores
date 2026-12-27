"""Independent endpoint and geometry expectations for controller extraction."""

from pathlib import Path
import tempfile
import unittest

from tools import check_kicad as cad
from tools.electrical import connectivity as graph, verify


class ElectricalConnectivityTests(unittest.TestCase):
    def test_crossing_without_junction_and_with_junction(self):
        text = """(kicad_sch (lib_symbols)
          (wire (pts (xy 0 5) (xy 10 5)) (uuid horizontal))
          (wire (pts (xy 5 0) (xy 5 10)) (uuid vertical))
          (label "Across" (at 0 5 0))
          (label "Down" (at 5 0 0)))"""
        tree = cad.parse(text)
        isolated = graph.extract(tree)
        self.assertNotEqual(isolated.by_label("Across"), isolated.by_label("Down"))
        tree.append(cad.parse("(junction (at 5 5) (uuid join))"))
        connected = graph.extract(tree)
        self.assertEqual(connected.by_label("Across"), connected.by_label("Down"))
        self.assertEqual(connected.wire_nets["horizontal"], connected.wire_nets["vertical"])

    def test_monitor_pickoffs_are_single_pin_observations_not_joining_labels(self):
        for panel, expected in [
            ("lakeside", {"IN.COM1", *(f"IN{i}" for i in range(10))}),
            ("sandfilter", {"IN.COM1", *(f"IN{i}" for i in range(11))}),
        ]:
            path = cad.ROOT / f"docs/engineering/{panel}-schematic/{panel}-controller.kicad_sch"
            tree = cad.parse(path.read_text(encoding="utf-8"))
            drawing = graph.extract(tree)
            markers = [
                item
                for item in cad.children(tree, "symbol")
                if cad.child(item, "lib_id")[1] == "Septic:Monitor_Pickoff"
            ]
            self.assertEqual({graph.properties(item)["Reference"] for item in markers}, expected)
            self.assertEqual(set(drawing.pickoff_terminals), expected)
            self.assertEqual(
                drawing.terminal_nets[drawing.pickoff_terminals["IN.COM1"]],
                drawing.by_label("NEUT"),
            )
            self.assertFalse(expected & {item[1] for item in cad.children(tree, "global_label")})
            for marker in markers:
                (terminal,) = [
                    key for key in drawing.pins if key.instance == graph.identifier(marker)
                ]
                name = graph.properties(marker)["Reference"]
                self.assertEqual(drawing.pickoff_terminals[name], terminal)
                self.assertEqual(drawing.terminal_nets[terminal], drawing.by_label(name))
                fields = {field[1]: field for field in cad.children(marker, "property")}
                self.assertFalse(cad.child(fields["Reference"], "hide"))
                self.assertEqual(cad.child(fields["Value"], "hide")[1], "yes")
                self.assertTrue(
                    any(
                        other != terminal and net == drawing.terminal_nets[terminal]
                        for other, net in drawing.terminal_nets.items()
                    )
                )
            # A copied identifier must fail analysis, not silently short separate controller nets.
            value = graph.properties(markers[0])["Reference"]
            next(
                field for field in cad.children(markers[1], "property") if field[1] == "Reference"
            )[2] = value
            with self.assertRaisesRegex(ValueError, "Duplicate monitor pickoff"):
                graph.extract(tree)

    def test_lakeside_relay_supply_and_outputs(self):
        drawing = graph.read(
            cad.ROOT / "docs/engineering/lakeside-schematic/lakeside-controller.kicad_sch"
        )
        # Drawing A1 and the November float wiring record identify these endpoints.
        self.assertEqual(
            drawing.terminal_nets[drawing.terminal("IR4", name="NC")], drawing.by_label("IN8")
        )
        self.assertEqual(
            drawing.terminal_nets[drawing.terminal("K3", number="5")], drawing.by_label("IN9")
        )
        self.assertNotEqual(
            drawing.terminal_nets[drawing.terminal("K3", number="9")], drawing.by_label("IN9")
        )
        self.assertEqual(
            drawing.terminal_nets[drawing.terminal("IR3", name="NO")], drawing.by_label("IN2")
        )
        self.assertEqual(
            drawing.terminal_nets[drawing.terminal("R4", number="8")], drawing.by_label("IN6")
        )
        shared = drawing.terminal_nets[drawing.terminal("IR3", name="L")]
        self.assertEqual(
            shared, drawing.terminal_nets[drawing.terminal("F?", value="Pumps Off", number="2")]
        )
        self.assertEqual(
            shared, drawing.terminal_nets[drawing.terminal("F?", value="Lag Pump On", number="1")]
        )
        self.assertEqual(
            shared, drawing.terminal_nets[drawing.terminal("F?", value="Lead Pump On", number="1")]
        )

    def test_disposable_export_identity_retains_geometry(self):
        source = cad.ROOT / "docs/engineering/lakeside-schematic/lakeside-controller.kicad_sch"
        tree = cad.parse(source.read_text(encoding="utf-8"))
        original = graph.extract(tree)
        verification_tree, endpoints = verify.verification_copy(tree)
        labeled = graph.extract(cad.parse(cad.dumps(verification_tree)))
        self.assertEqual(original.wires, labeled.wires)
        self.assertEqual(original.terminal_nets, labeled.terminal_nets)
        self.assertEqual(original.no_connects, labeled.no_connects)
        self.assertEqual(
            {key: pin.position for key, pin in original.pins.items()},
            {key: pin.position for key, pin in labeled.pins.items()},
        )
        self.assertIn("F?", {pin.reference for pin in original.pins.values()})
        self.assertEqual(
            sum(not pin.reference.startswith("#") for pin in original.pins.values()), len(endpoints)
        )

    def test_export_rejects_a_join_or_missing_endpoint(self):
        source = cad.ROOT / "docs/engineering/lakeside-schematic/lakeside-controller.kicad_sch"
        drawing = graph.read(source)
        endpoints = {
            ("X1", "1"): drawing.terminal("IR4", name="NC"),
            ("X1", "2"): drawing.terminal("IR4", name="NO"),
        }
        separate = '<net><node ref="X1" pin="1"/></net><net><node ref="X1" pin="2"/></net>'
        invalid = (
            '<net><node ref="X1" pin="1"/><node ref="X1" pin="2"/></net>',
            '<net><node ref="X1" pin="1"/></net>',
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "controller.net"
            path.write_text(f"<export><nets>{separate}</nets></export>", encoding="utf-8")
            graph.compare_export(drawing, path, endpoints)
            for nets in invalid:
                path.write_text(f"<export><nets>{nets}</nets></export>", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "partition mismatch"):
                    graph.compare_export(drawing, path, endpoints)


class RequirementsDiscoveryTests(unittest.TestCase):
    def test_project_entries_link_to_the_same_requirements(self):
        target = cad.ROOT / "docs/requirements/electrical-instruction-and-failure-analysis.md"
        for start in (
            cad.ROOT.parent / "README.md",
            cad.ROOT.parent / "AGENTS.md",
            cad.ROOT / "README.md",
            cad.ROOT / "AGENTS.md",
            cad.ROOT / "REQUIREMENTS.md",
            cad.ROOT / "docs/README.md",
        ):
            with self.subTest(start=start):
                self.assertIn(
                    "(" + target.relative_to(start.parent).as_posix() + ")",
                    start.read_text(encoding="utf-8"),
                )
        self.assertIn("../status.md", target.read_text(encoding="utf-8"))
        self.assertIn("../development.md", target.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
