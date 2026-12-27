# Standing Monitor Image Conventions

Standing conventions for monitor illustrations. Consult [PARTS](../../PARTS.md)
for selected equipment; distinguish concepts from installed hardware.

## Selected Equipment and Accuracy

Show the Advantech ICR-3241W, Omron H3DT-N1 and Phoenix Contact UNO2 1399933 in the monitor
enclosure. Show the ICP DAS M-7058D-16 inside the controller. Use actual manufacturer photographs or drawings
as visual references rather than imagining generic hardware with the correct
model label. Check body shape, proportions, terminal locations and terminal type.
The UNO2 uses push-in terminals; do not depict a generic screw-terminal PSU as
an accurate reproduction. Actual hardware references take precedence over any
conceptual rendering.

Approximate component dimensions for layout reasoning, not labels on the image:
- [UNO2 supply](dc-power-supply-comparison.md) measures 30 × 90 × 90 mm (width × height × depth). Allow 30 mm above and below.
- [ICR-3241W](https://icr.advantech.com/docs/manuals/6.6.2/icr-3200/parameters.html): 31.2 × 94 × 129 mm before connector and cable clearance.
- ICP input module: 76 × 121 × 42 mm.

## Compact Enclosure and Wiring

Favor a compact gasketed enclosure, shown with the cover open when illustrating
its interior. Make the best realistic estimate of spacing without printing actual
dimensions. Leave room for equipment-required cooling clearances, connectors,
wire access, cable bends and strain relief. A rendered fit is not dimensional
verification. Do not present conceptual electrical routing as a terminal diagram.

Use one compact equipment DIN row where practical. Omit the unnecessary general-
purpose intermediate terminal strip and any second rail solely supporting it.
Follow the [common drawing](monitor-schematic/README.md) for equipment placement and the detachable DAS interconnect.
Retain only genuinely necessary common/distribution and protective-earth connections.
Show the field cable entry gland and the separately provided earth entry as needed.
Avoid large unnecessary ducting; simple wire retainers can illustrate a compact
layout while keeping AC and low-voltage/communications routes appropriately separate.

No unselected display/buttons, UPS/battery, external surge protector, motor-current
sensors, pump-control equipment or unexplained protruding devices. The selected
power supply includes its own documented input surge suppression.

## Antennas and Cable Continuity

Identify the two Siretta cellular antennas on ANT and DIV and two Taoglas
Wi-Fi antennas on WiFi1 and WiFi2. Use [PARTS](../../PARTS.md) for actual
models and unresolved matching and fit. Leave GNSS unused. Distinguish SMA
and RP-SMA. Allow clearance for the clip, reset timer, plugs and antenna bodies.

When depicting remote antennas, show separate continuous coax paths through
sealed entries with gentle bends and strain relief. Directly mounted antennas
need clearance to turn and fold. No bracket, extension, gland or feedthrough
is established by a conceptual view. Verify coverage with the cover closed.

## Inspection, Versions and Status

Inspect each image for these details and correct errors rather than asserting the
prompt guarantees correctness. Describe images as concepts, not approved wiring
or verified enclosure fit. Never use an older generated error as the authority for
future work. Keep only the latest usable iteration of each illustration. Delete
superseded generated files after successful generation and inspection of their
replacement; preserve manufacturer references and unrelated illustrations.

## Project Image Storage

Store final monitor illustrations in [docs/images/](../images/), using a stable,
descriptive filename for each distinct subject. Use the [service port detail](../images/references/README.md)
to identify ETH0 and KiCad for wiring. Keep
manufacturer references separate; never leave the sole project copy in an
assistant's image cache.
