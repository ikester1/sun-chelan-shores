import unittest
from tools.electrical import monitor_wiring as wiring
from tools.electrical import connectivity
from tools import check_kicad as cad


class MonitorWiringTests(unittest.TestCase):
    def test_terminal_partitions_and_unused_pins(self):
        rows = dict(wiring.validate())
        self.assertEqual(rows["IN.COM1"], "U2:IN.COM1")
        self.assertNotIn("U2:GND", rows["RS485_REF_HOLD"])
        self.assertIn("U2:GND", rows["DC0"])
        self.assertEqual(rows["DC24"], "K1:15, K1:A2, PS1:2.1, PS1:2.2")
        self.assertEqual(rows["DC0"], "J1:3, J2:3, K1:A1, PS1:2.3, PS1:2.4, U1:PWR.2, U2:GND")
        self.assertEqual(rows["MON_L"], "PS1:1.1")
        self.assertEqual(rows["MON_N"], "PS1:1.2")
        self.assertEqual(rows["DC24_LOAD"], "J1:1, J2:1, K1:16, U1:PWR.1, U2:+Vs")
        self.assertEqual(rows["MON_PE"], "U1:CASE")
        self.assertEqual(rows["RS485_P"], "J1:2, J2:2, U1:SER.1, U2:DATA+")
        self.assertEqual(rows["RS485_N"], "J1:4, J2:4, U1:SER.2, U2:DATA-")
        self.assertNotIn("U1:PWR.1", rows["DC24"])
        self.assertEqual(rows["RESET_TRIGGER"], "K1:B1, U1:SER.5")

    def test_rejects_ground_reference_merger(self):
        drawing = connectivity.read(wiring.SOURCE)
        drawing.label_nets["RS485_REF_HOLD"] = drawing.by_label("DC0")
        with self.assertRaisesRegex(ValueError, "unintentionally joined"):
            wiring.validate(drawing)

    def test_native_wires_provide_all_connections(self):
        tree = cad.parse(wiring.SOURCE.read_text(encoding="utf-8"))
        drawing = wiring.visible_graph(tree)
        self.assertEqual(len(drawing.label_nets), 23)
        self.assertEqual(len(drawing.pins), 65)
        # Retain native coloring and enclosure graphics without a parallel renderer.
        self.assertTrue(
            all(
                cad.child(cad.child(wire, "stroke"), "color") for wire in cad.children(tree, "wire")
            )
        )
        self.assertEqual(len(cad.children(tree, "rectangle")), 2)

    def test_rejects_repeated_label(self):
        tree = cad.parse(wiring.SOURCE.read_text(encoding="utf-8"))
        tree.append(cad.child(tree, "label"))
        with self.assertRaisesRegex(ValueError, "repeated labels"):
            wiring.visible_graph(tree)
