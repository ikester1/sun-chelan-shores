# Panel to Monitor Interconnection

## Installation Basis

The [monitor drawing set](monitor-schematic/README.md)
provides the connection schedule: Lakeside IN0–IN9 and Sand Filter IN0–IN10,
including S1/S2; both require IN.COM1 for the IN0–IN11 group. Use the KiCad sources for wiring; this reference does not define
an alternative conductor allocation. Field installation remains unverified.

The ICP DAS input module resides in the controller; see the
[Lakeside mounting concept](lakeside-icp-mounting.md) for the proposed bracket and
fit checks. A separate low-voltage cable
carries 24 VDC and RS-485 to the removable monitor enclosure. No AC supply or panel indication conductor
passes through the M12 connection. Lakeside taps must remain outside every
intrinsically safe float circuit. The per-pump switches
observe motor current. Neither current nor a controller request establishes flow.

## Pump Current Interface

The station drawings show the selected [current switches](../../PARTS.md#pump-current-switches)
and the matching input markers. Each blue ring identifies one insulated motor
leg through a fixed core. The motor conductor passes through intact. The same
CS reference identifies its isolated output. A and B are drawing aliases for
interchangeable leads. The source is protected local control L1. The input
returns through that controller's IN.COM1. Keep the existing contactor auxiliary,
meter and lamp wiring independent. No second connection to an auxiliary is needed.

At 120 V the 150 kΩ input implies about 0.8 mA. Published leakage below
10 µA would imply less than 1.5 V across a purely resistive input. Neither
estimate qualifies the real AC input. Confirm high-line tolerance, minimum
switched load, overcurrent protection and measured ON/OFF margins. Do not
connect until the [interface checks](hardware-bring-up.md#pump-current-switches)
pass. Loss of the sensing feed can hide motor current even with a live motor
branch. An inactive input is never evidence that equipment is safe to touch.

## Cable and Disconnect

The previous four-core selection was Alpha Wire 74001 GR002: four stranded 22 AWG conductors
plus shield, nominal jacket diameter 6.50 mm. The monitor-side Phoenix Contact
1694318 socket mates with the controller-side 1694266 plug. Pins 1/3 carry 24 V
and return; pins 2/4 carry RS-485. Pin 5 is a reserved candidate reference only; the
input-module endpoint is deliberately open. Advantech serial GND is distinct
from its power return; the ICP DAS terminal map has only the supply GND and
the manual illustrates two-wire communication. Do not assume a bond. The
[common electrical schematic](monitor-schematic/common-monitor.kicad_sch)
owns terminal relationships. Qualify reference/shield arrangements, cable choice,
actual connector and gland fit, communication, permitted wiring method, physical
protection and electrical ratings before installation. The four-core selection
cannot carry a fifth insulated conductor.
The selected cable has nominal 100-ohm characteristic impedance; it is an
industrial Ethernet cable, not a manufacturer-qualified 120-ohm RS-485 cable.
Verify the short run and termination on the bench; characteristic impedance is
not conductor DC resistance.

The reported Lakeside route is no more than five feet inside the uninsulated
wooden shelter. Both monitors have dedicated hardwired 120 VAC feeds independent
of panel logic protection. At Lakeside, the proposed dedicated monitor breaker
is installed with the [well interlock fieldwork](../../../docs/field-guides/well-pump-interlock.md);
monitor equipment, outgoing feed and sensing wires are deferred. At Sand Filter,
keep the existing receptacle. The monitor uses its own breaker, separate from the pump and control breakers. Verify L1 and neutral polarity at both stations. Verify supply, protective devices, conductors,
disconnection and bonding before installation. Never substitute neutral
for protective earth or combine separate supply commons without verification.

## Proposed identification and wire convention (both panels)

Use durable colored identification labels on the stationary panel surface, aligned
with each breaker without covering ratings, handle or contact-position indication.
Color identifies the circuit, not its state; retain text for recognition without color.

| Color | Function and label |
| --- | --- |
| Yellow | PANEL LOGIC (include actual breaker rating) |
| Blue | FRESHWATER INTERLOCK (include actual breaker rating; Lakeside only) |
| Purple | MONITOR POWER (include actual breaker rating) |

Use 18 AWG stranded copper, 600 V MTW or a suitable approved equivalent, **red
with a black tracer** for the new non-IS 120 VAC monitor signal pickoff leads.
Use white for the AC neutral and green or green/yellow for protective earth.
Identify both ends of every signal by its acquisition terminal identifier as drawn on the controller;
keep the sensing leads visually grouped where practical. Add a permanent panel
legend: RED/BLACK TRACER - MONITOR SENSING WIRES, 120 VAC. Do not apply this
color convention to intrinsically safe circuits, DC, power or neutral conductors.
Verify termination fit, actual protected source, wire ampacity and fault protection.
Do not rely on insulation color to establish isolation or voltage.

Purchasing: see the [hardware and procurement record](../../PARTS.md) for the
recommended stock source and quantities. The color convention is approved for
future monitor wiring; no sensing wires are installed during the interlock work.

## Termination and Acceptance

Keep the monitor compact; omit general-purpose intermediate terminal strips
unless distribution, bonding or equipment terminal capacity requires them.
Provide strain relief, suitable terminations, segregation and service access.
Do not assume a terminal or crimp accepts multiple conductors without checking
its rating. Do not add a conductor to an existing crimp or recrimp it; use
documented compatible terminals or an appropriate splice and pigtail.

The ICP DAS M-7058D-16 has wet AC inputs, not bare dry-contact inputs. Published
limits are 80–250 VAC ON, 30 VAC maximum OFF and 150 kΩ input impedance; verify
compatibility, polarity, common groups, protection and loading against the actual
panels. No monitor connection may alter panel operation. IN.COM1 covers IN0–IN11; IN.COM2 covers IN12–IN15. Neither is DC return, protective earth or monitor mains neutral. For Lakeside, verify the local termination for the
[shared non-IS neutral return](fieldwork/lakeside-monitor-wiring-worklist.md#pickoff-schedule).

The manufacturer's M-7000 DIO manual (§§ 1.9–1.10) specifies factory defaults
of Modbus RTU, module address 01 and 9600 baud, with 8N1 framing. Section 3.2
specifies the M-7058D-16 discrete inputs at zero-based channels 0–15 via
function 02. These agree with the fixed native acquisition settings in
[configuration.py](../../core/configuration.py). Verify actual module settings
and the router's RS-485 device path on the bench; factory defaults do not establish
the configuration of the delivered hardware.

Use the [hardware checklist](hardware-bring-up.md) for pending checks, including
Lakeside IN7 ahead of horn silence and IN6 at R4:8, Sand Filter supply IN8,
input polarity, RS-485 and connector separation. Software tests do not establish
physical installation acceptance.

## Manufacturer References

- [ICP DAS product specifications](https://www.icpdas.com/en/product/M-7058D-16-G)
- [Input-module datasheet](https://www.icpdas.com/web/product/download/io_and_unit/rs-485/document/data_sheet/M-7058%28D%29-16_M-7059%28D%29-16_en.pdf)
- [I-7000 and M-7000 DIO User Manual, Rev. B3.1](https://www.icpdas.com/web/product/download/io_and_unit/rs-485/document/manual/7000/I-7000_M-7000_DIO_en.pdf)
- [Selected components and connector references](monitor-schematic/README.md)
