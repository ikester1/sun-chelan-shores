# Lakeside DAX-2 Controller

The [Lakeside controller, revision 1H](lakeside-controller.kicad_sch) governs
the installed Orenco DAX-2 circuit. Open its sibling `.kicad_pro` in KiCad 10.0.6.
See the [float wiring record](../lakeside-float-wiring.md) for lead numbers and
panel terminals.
All ten leads are labeled at both ends. Three leads numbered 56 terminate at IR3 L.

Installed equipment includes Siemens 5SX22 D32 breakers, Orenco PF303012 pumps,
Schneider Electric DPE38 contactors, a 5 A glass control fuse, Warrick 27A1E0
float interfaces and SJE Rhombus MilliAmpMaster floats. Pump switches read
AUTO/OFF/MAN. Redundant Off is NC; the other four floats are NO.

The controller drawing includes the separate meter and alarm enclosure. Gray
symbols identify components in that enclosure. The SR holding contact uses 9–5 and the Horn Silence switch uses terminals 9–14.
AL2 identifies the High Level lamp; AL3 identifies Redundant Off/Low Level.
The octal socket image in the `Socket` group is a reference illustration only;
it has no terminals and does not appear in the netlist.
DT1 is a drawing-only identifier for an unnumbered screw terminal. See the
[pending well interlock and RO alarm change](../../../../docs/field-guides/well-pump-interlock.md)
for the annotated field worksheet and as-built authorization hold.

Revision 1H also shows the proposed monitor taps on the non-IS side as shaded circles labeled by acquisition input. The
intrinsically safe float circuits are excluded from monitor connections.
See the [Lakeside label key](../monitor-schematic/README.md#lakeside-label-key)
for the signal names and installation holds.

Use [panel operation](../panel-sequence.md),
[monitor interconnection](../panel-monitor-interconnect.md) and
[hardware bring-up](../hardware-bring-up.md) for current operation and outstanding
monitor commissioning checks. The guide builder exports the current KiCad
source directly; source edits require refreshed review outputs. See
[CAD portability](../kicad-portability.md) for libraries, baselines and known ERC
limitations.
