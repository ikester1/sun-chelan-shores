# Lakeside Float Wiring

## Installed Float Switches

The five wire-number pairs and panel terminals are generated from the KiCad
schematic. The Plumber and Electrical
Guides print the combined wiring sheet. The [Lakeside schematic](lakeside-schematic/lakeside-controller.kicad_sch)
holds the switch values and part numbers.

## Internal Panel Wiring

Panel jumpers connect H to L at IR1, IR2 and IR4, and IR2 G to IR3 G (55). The
Stop switch is between 56 and 55. Three leads numbered 56 terminate at IR3 L on
three spade lugs. The terminal rating for this arrangement is unverified.

Float leads and sensing terminals are intrinsically safe. Keep monitor
connections off these circuits.

The [current controller](lakeside-schematic/lakeside-controller.kicad_sch)
governs circuit connectivity and identifies the proposed non-IS monitor taps.
The float-sheet builder checks panel connections and switch part numbers
against KiCad.
