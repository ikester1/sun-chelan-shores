# DAS fixture Rev K.9

[Septic Monitor Test Fixture Guide](output/pdf/das-fixture-assembly-and-test.pdf) ·
[Guide source](assembly-and-test.md) ·
[Single-sheet schematic PDF](output/pdf/das-fixture.pdf) ·
[Assembly drawing at 1:1](output/pdf/das-fixture-assembly.pdf) ·
[Color views at 1:1](output/pdf/das-fixture-color.pdf) ·
[Full BOM](BOM.csv) ·
[DigiKey upload](DigiKey-order-candidate.csv)

Open the [KiCad 10 project](das-fixture.kicad_pro) to edit the
[schematic](das-fixture.kicad_sch) and [two-layer PCB](das-fixture.kicad_pcb).
The A1 sheet shows all twelve channels on the left, power across the top
and the protection circuit on the right. The channel key is below the
relays. Check the native Lakeside IN9 assignment before using that profile.

**High voltage can restart automatically.** J1 alone can energize the
booster, even with the Pico removed. Use the [guarded bench and discharge
procedure](assembly-and-test.md#where-high-voltage-appears) before
powered booster tests. Keep the fixture separate from field wiring.
The [printed case](../enclosure/README.md) is for unpowered fit checks.
A detached booster can retain charge. Keep it covered until discharge
is verified.

[Assembled view](output/das-fixture-assembled.png) ·
[Component side](output/das-fixture-top.png) ·
[Solder side](output/das-fixture-bottom.png)

**K.9 assembly change** • Power the Pico and relay inputs through Micro-USB.
[See the rework instructions](assembly-and-test.md#fit-the-relays-and-pico).
Leave J8 free of external wiring. J1 still powers the booster alone.

## Preliminary Cost

The [BOM](BOM.csv) lists 66 fitted items, including all twelve
[Panasonic AQY284EH relays](https://www.digikey.com/en/products/detail/panasonic-industry/AQY284EH/646355).
Sum Extended USD for the Fit, Supply and Spare rows. The price includes
the J1 adapter. Set aside a separate [Pico charger and cable](../PARTS.md#pico-charger-and-cable)
or add their cost to the estimate.

| BOM status | Quantity | Estimated purchases |
| --- | ---: | ---: |
| Fit · through-hole parts | 59 | $50.41 |
| Stock · six resistors and wire | 7 | $0.00 |
| Supply · dedicated 5 V, 2 A adapter | 1 | $5.70 |
| Spare · alternative 2.2 µF capacitor | 1 | $0.54 |
| **Total** | | **$56.65** |

For one fixture, upload the [purchase CSV](DigiKey-order-candidate.csv)
to [DigiKey myLists](https://www.digikey.com/en/mylists). Map Part Number
to the DigiKey part number, Quantity to the requested quantity and
Customer Reference to the board locations and spare label. Expect **21 lines
and 61 units** including the J1 adapter and one spare. Verify the part numbers,
quantities and packaging before checkout. Use the specified U10.

**Fit 1 µF at C11** (TDK FG28X5R1H105KRT00). Keep the 2.2 µF
[FG24X7R1H225KRT00](https://product.tdk.com/en/search/capacitor/ceramic/lead-mlcc/info?part_no=FG24X7R1H225KRT00)
off the board. It is a possible replacement for startup trials. Do not
parallel it with C11. A substitution changes all the [retry timings](#automatic-recovery).

Check six ELEGOO resistors and insulated wire for the jumper against the BOM.
Both R14 and R17 use 470 kΩ from the kit. Fit the DigiKey 620 Ω at R10.
Check markings, quantity, tolerance and power rating. Buy the specified
divider and discharge parts even where a kit value matches. The 15 pad
references identify solder or test points already on the PCB.

Listed Stock and prices are snapshots. They include indexed listings
and DigiKey stock counts for the relays and R51/R52.
Check quantities, prices and delivery dates in the cart before ordering.
The estimate also excludes the
[Omnixie booster](../PARTS.md#booster), PCB, wiring,
enclosure, insulation, mounting, DAS, monitor, freight, tariffs and tax.

## Electrical Review

### Supply and shutdown

Use the dedicated [Phihong adapter](https://www.phihong.com/wp-content/uploads/PYA10A050200.pdf)
at J1. Verify its low-voltage polarity and floating output. Restrain the
cable independently of the solder pads. F1 backs up the input wiring.
[Q5, Vishay SUP70101EL-GE3](https://www.vishay.com/docs/77632/sup70101el.pdf) provides
reverse-polarity protection. With the marking facing you and leads down,
the pins are gate, drain and source. The tab is on the fused input.
The maximum on-resistance at −4.5 V gate drive is 15 mΩ at 25 °C.
There is no input overvoltage protection.
Keep adjustable and higher-voltage supplies away from both inputs.

### Board markings

The square pad identifies pin 1 on each wire connection. Cover the old J8
supply rating on **both faces** with **NO INPUT**. Leave the J8 pads,
polarity, J1 rating, channel names and warnings visible.

| Pads | Connection | Pin 1 | Pin 2 |
| --- | --- | --- | --- |
| J1 | Dedicated floating adapter, 5 V DC, 2 A | +5 V | RET |
| J8 | Test here only. Wire pad 1 to Pico pin 40. Never attach a supply. | ISO5 | DGND |
| J5 | Booster input, two wires | Switched VIN | RET |
| J7 | Booster output, set to 125 V DC | HV positive | RET |

Link **SHDN to VIN at the [Omnixie NCH6300HV](https://docs.omnixie.com/assets/products/nch6300hv/nch6300hv_datasheet_en_v1.0-final.pdf#page=2)**
using an insulated connection. Both receive switched power from J5 pin 1.
Keep them off P5, the unswitched rail. J4 COM and J6 RET both connect
to the floating return. Keep RET separate from DGND and USB ground.

### U10 orientation

Fit the specified [TI LM385BZ-1.2/NOPB](https://www.ti.com/lit/ds/symlink/lm385-1.2-n.pdf#page=1).
With J8 and J1 along the top edge and the components facing you, point
the **flat face toward J8 and J1** and the curve toward J7. Form the
leads to a 2.54 mm (0.100 in) pitch. The square pad on the left is pin 1 (anode,
RET), the center is pin 2 (cathode, REF) and the right is pin 3 (unused).

Figure 1 shows the device from below. The generic LP package outline in
the same document numbers the outer leads differently. The board follows
the device diagram, also shown in the
[National Semiconductor drawing](https://media.digikey.com/pdf/Data%20Sheets/National%20Semiconductor%20PDFs/LM185-1.2.pdf#page=1).
[Check REF](#after-assembly) before connecting the booster.

### Automatic recovery

U11 is the only electronic power cutoff. R15 pulls EN high when both
[LM393P](https://www.ti.com/lit/ds/symlink/lm393.pdf#page=8) outputs
release it. The board has no fault latch, separate startup sequencer,
independent SHDN switch or feedback to the Pico.

| Condition | Response |
| --- | --- |
| Cold start with C11 discharged | U8B holds EN low while C11 charges through R14. U8B releases EN after about 191 ms. |
| Fault flag goes low as EN rises | U11 limits current directly. Its low flag drains C11 through R10. If the flag stays low, U8B pulls EN low after about 0.745 ms. |
| Fault flag goes low with C11 fully charged | The same discharge takes about 1.51 ms to pull EN low. |
| Flag clears as EN falls | R17 sets a higher restart threshold. C11 recharges and U8B releases EN after about 146 ms. A persistent overload can cause repeated attempts. |
| Voltage exceeds the trip point | U8A pulls EN low directly. It releases EN when the sensed voltage falls. The 146 ms pause does not apply to this path. |

R16 and R17 set nominal TIMER thresholds near 0.448 V falling and 1.468 V
rising. The estimates assume 5 V at P5, a 1.235 V reference, 0.13 V at
a low comparator output, 25 nA input bias, nominal components and an
ideal flag switch. A new attempt starts with much less charge than a
long run. The next sustained flag can therefore shut it off sooner.
Brief flags can accumulate. A partly charged C11 can shorten startup
after a power interruption. Leakage, temperature, effective capacitance,
inrush and the supply ramp affect the result. There is no separate
undervoltage trip. Check for repeated starts and failure to reach normal
operation on the bench.

The times above apply to the fitted 1 µF capacitor. They describe EN
transitions and exclude the power switch delay and booster voltage ramp.
If startup fails, check loaded VIN and the fault flag before considering
the spare. With R10 and R17 as drawn, substituting 2.2 µF would multiply
all four nominal times by 2.2, including the full-charge fault delay.
Repeat the overload and recovery checks after any substitution.

### Protection limits

The [MIC2545A-1YN](https://ww1.microchip.com/downloads/aemDocuments/documents/OTH/ProductDocuments/DataSheets/mic2545a.pdf#page=4)
has active-high enable. R50 sets a nominal 230 / 243 = 0.947 A current
limit. The tabulated 184–276 V factors and 1% resistor give about
0.750–1.147 A at 5 V input and 1–4 V output. Load ramp, foldback, thermal
shutdown and inrush affect behavior. Test startup with the actual module.
A current-limited fault may leave the [1 A fuse](https://www.littelfuse.com/assetdocs/fuse-251-datasheet?assetguid=F47A0BB7-8EDE-4679-9646-7114C3787688)
intact.

The [overload DVM check](assembly-and-test.md#check-overload-shutdown-with-the-dvm)
compares the voltage drop across U11 (TP1 minus TP3) under two loads.
After startup it should be near zero with 220 Ω and near 5 V with
three 10 Ω resistors in parallel. The normal startup delay can also
give a brief 5 V reading. Check recovery separately at TP3 relative to TP2.

During repeated attempts TP6 spends most of the time charging from
about 0.45 V to 1.47 V. The [timer model](#automatic-recovery) gives
about 1 V averaged over that interval with a 10 MΩ meter. Meter sampling
affects the reading. This supports a functional check only. It cannot
resolve individual retries, trip current or delays. A failed switch can
put 2.5 W into each 10 Ω resistor at 5 V. The ¼ W marking alone cannot
establish [pulse survival](https://www.vishay.com/docs/28810/pulseloadhandling.pdf#page=1).

For fault qualification, use a rated floating load with independent
cutoff at J5 and capture TP1, TP3, FLAG_N and EN with the booster absent.
Verify a 3.3 Ω, 20 ms step after startup. Check for a steady input,
a current plateau after C3 discharges, shutdown before the step ends
and recovery. Only after clean short captures, use a 0.4 s step with
the rated load to check repeated cutoff and recovery on release.
Keep the loose test resistors out of this test.

Set J7 to **125 V DC**. U8A compares the divided output to the
[LM385BZ-1.2 reference](https://www.ti.com/lit/ds/symlink/lm385-1.2-n.pdf#page=1).
The nominal trip is 1.235 × (1 + 200 / 1.82) = 136.95 V. Allow for
resistor and reference variation, comparator error, ripple, response time
and overshoot. R51 and R52 provide a 95 kΩ discharge path while connected.
Each [Yageo MF0207](https://yageogroup.com/content/datasheet/asset/file/YAGEO-MF0_DATASHEET#page=3)
is 47.5 kΩ, 1%, 0.6 W at 70 °C. Each dissipates about 82 mW at 125 V
across the pair. Use the 10.16 mm (0.400 in) axial footprint with
0.90 mm (0.035 in) holes.
A disconnected module may retain charge.

An excessive trimmer setting can cause rapid switching around the trip
point. The comparator does not impose a hard ceiling on peak voltage.
Remove power and investigate any cycling before continuing a test.

### Load and fault limits

With all twelve nominal [150 kΩ inputs](https://www.icpdas.com/en/product/M-7058D-16-G)
on, each 15 kΩ ballast and [28 Ω typical contact](https://media.digikey.com/pdf/Data%20Sheets/Panasonic%20Electric%20Works%20PDFs/AQY%2CW28xS_DS.pdf#page=7)
leaves about 113.6 V at the DAS. At 125 V the total load including the
divider and discharge path is about 1.38 W. At 5 V and assumed 80%
efficiency the booster would draw about 345 mA. A heavier case using
130 V, 120 kΩ inputs, 14.25 kΩ ballasts, 4.5 V input and 60% efficiency
gives 656 mA. This estimates load only. The actual voltage trip may
already intervene.

A single downstream short can persist below the trip current. At 125 V
a [15 kΩ ballast](https://www.digikey.com/en/products/detail/yageo/FMP200JR-52-15K/2058654)
would carry 8.3 mA and dissipate 1.04 W. At 143 V across 14.25 kΩ it
would dissipate 1.44 W. Check the 30-second target, grouped faults and
adjacent heating with rated dummy loads. The upstream HV wiring has no
ballast. Switching off VIN leaves stored energy. Omnixie prohibits overload.
Never short the module. Fixture and DAS survival remain unverified.

## Layout Review

The [two-layer PCB](das-fixture.kicad_pcb) has 267 plated component, test
and wire holes, three routing vias and four unplated mounting holes.
Use the metric values for fabrication and clearance checks. Inch values
are rounded.

| Feature | Millimeters | Inches |
| --- | ---: | ---: |
| Board outline | 150 × 110 | 5.91 × 4.33 |
| Mounting hole diameter | 3.2 | 0.126 |
| Mounting centers | 141.5 × 101.5 | 5.571 × 3.996 |
| Supply and return track width | 1.0–1.5 | 0.039–0.059 |
| Minimum width of other tracks | 0.5 | 0.020 |
| Output track width on the back | 0.75 | 0.030 |
| Minimum silkscreen text height | 1 | 0.039 |
| Minimum silkscreen stroke width | 0.15 | 0.006 |
| Gap from printed axial lead lines to pads | 0.20 | 0.008 |
| Q5 hole diameter | 1.35 | 0.053 |
| Q5 lead pitch | 2.54 | 0.100 |
| Estimated body gap from C2 to R49 | 1.85 | 0.073 |
| Estimated body gap from C2 to U11 | 1.96 | 0.077 |
| Channel spacing, center to center | 8 | 0.315 |
| Routed slot under each relay | 5.96 × 1.90 | 0.235 × 0.075 |
| Pico antenna opening | 16.1 × 14.8 | 0.634 × 0.583 |

Plot directly from the board. Confirm finished sizes with the fabricator,
including the twelve routed slots and the [Pico antenna](https://datasheets.raspberrypi.com/picow/pico-2-w-datasheet.pdf#page=12)
opening. Each output track runs offset from the two ballast pads.
Fit only the narrow sections of the TO-220 leads into the board. Leave
the shoulders above the holes. Fit R49 and C2 before U11. The gap
estimates assume centered parts.

Use compact nylon M3 hardware and a vented insulating enclosure. Check the
jumper clearance at H1 with the actual standoff, screw and washer. Keep
wires and mounting hardware clear of the antenna. The USB port faces the
left edge. Confirm cable access, fit of the actual parts, lead forming,
strain relief and air space around the
[2 W resistors](https://media.digikey.com/pdf/data%20sheets/yageo%20pdfs/FMP%20Series%20Spec.pdf#page=5).
The 3D views use representative packages, including a Pico WH model.

Print the [placement drawing](output/pdf/das-fixture-assembly.pdf) at
actual size with scaling disabled. Check the mounting centers with a
ruler. The outlines show where parts fit. Inspect both sides for exposed
leads, solder, clearance to the enclosure and possible paths around slots.

| Spacing checked in the drawing | Check minimum | Smallest measured gap |
| --- | ---: | ---: |
| Pico side to floating side, projected across layers | 5.00 mm (0.19685 in) | 5.870 mm (0.23110 in) |
| Floating side to mounting drill edges, projected | 5.00 mm (0.19685 in) | 5.132 mm (0.20205 in) |
| HV circuit to a different net on the same layer | 1.00 mm (0.03937 in) | 1.040 mm (0.04094 in) |
| Output tracks to ballast pads | 1.50 mm (0.05906 in) | 1.509 mm (0.05941 in) |
| Copper to centered 7 mm (0.276 in) nylon hardware | 0.75 mm (0.02953 in) | 0.768 mm (0.03024 in) |

The [geometry check](check_clearance.py) bounds oval pads with rectangles.
The smallest HV gap is between relay pins 3 and 4. Check all twelve
pairs for stray strands and solder bridges. The slots separate the
relay inputs from the outputs. They do not increase air clearance.
These are drawing checks only. Check actual creepage,
insulation, hardware, cable exits and access protection before use.

## Isolated Supply

The [Pico charger](../PARTS.md#pico-charger-and-cable) can have a USB-A
or USB-C port. Use a regulated, isolated 5 V DC supply rated at least 1 A.
A standard [USB-C to Micro-B cable](https://www.usb.org/sites/default/files/USB%20Type-C%20Spec%20R2.0%20-%20August%202019.pdf#page=84)
provides the required USB-C termination. [USB Power Delivery](https://www.ti.com/lit/ml/slyp738a/slyp738a.pdf#page=10)
starts at 5 V. The Pico requests no higher voltage. Restrain the cable at
the enclosure. Use a separate floating adapter for J1 so the two returns
stay isolated.

For existing K.9 boards, [Fit the relays and Pico](assembly-and-test.md#fit-the-relays-and-pico)
shows the [permanent power jumper](output/usb-power.png). Omit fixture D2
and C5. Keep C6 (100 nF). Wire U2.40 (VBUS) to square J8.1 (ISO5).
The [Pico 2 W power circuit](https://datasheets.raspberrypi.com/picow/pico-2-w-datasheet.pdf#page=15)
feeds VSYS through its own D1. The jumper takes USB power for the relay inputs
upstream of D1. J8 is now a measurement point. Connecting a supply
there would drive the USB port directly.

The schematic and BOM call this wire **W1**. The PCB has no added track.
C5 and D2 retain their pads and are marked do not populate (DNP).
The [original placement drawing](output/pdf/das-fixture-assembly.pdf)
and bare board still show the old legends. The KiCad renders omit the
hand wire and labels. The [assembled color sheet](output/pdf/das-fixture-color.pdf)
shows the NO INPUT label. Follow the illustration for the wire.

Allow 500 mA for the Pico including Wi-Fi and 25 mA for other isolated
loads excluding the emitters. At 5.25 V and 1.5% low resistance, twelve
390 Ω branches draw at most 164 mA ignoring all forward drops. The
689 mA total is a design allowance. The [Micro-USB connector drawing](https://files.edac.net/edac/content/1/690-005-298-486.pdf)
specifies 1 A maximum. Check current and plug temperature with the actual
cable. Verify 4.75–5.25 V across J8 with all commands off and all twelve on.
C6 adds nominally 0.5 µC at 5 V. Measure startup current and voltage
during Wi-Fi activity. Capacitance alone cannot establish peak current
or [USB inrush compliance](https://compliance.usb.org/index.asp?Format=Standard&UpdateFile=Electrical).

For [USB software updates](../docs/experiments.md#supervised-k9-image),
isolate all sources and verify discharge. Keep the guards, booster wiring
and harness in place. J7 keeps the discharge resistors across the booster.
Leave J1 and the DAS supply unplugged. Swap the charger for a computer
data port verified to supply the load. A [standard USB 2.0 port](https://compliance.usb.org/index.asp?UpdateFile=Policies)
allows at most 500 mA after configuration. Leave the jumper in place. Computer
USB also powers the relay inputs and a reset can apply the station
standby pattern. Disconnect the computer before restoring bench power.

[Panasonic](https://media.digikey.com/pdf/Data%20Sheets/Panasonic%20Electric%20Works%20PDFs/AQY%2CW28xS_DS.pdf#page=8)
recommends 5–10 mA per emitter. At 5 V, assuming 1.16 V across the LED
and 0.65 V across the [ULN2003AN](https://www.ti.com/lit/ds/symlink/uln2003a.pdf#page=11),
each 390 Ω resistor sets about 8.2 mA. At 4.75 V and 1.5% high resistance,
the combined drop must stay below about 2.77 V to maintain 5 mA.
At 5.25 V and 1.5% low resistance, it must reach at least 1.41 V to
hold current to 10 mA. The driver curves give estimates at these currents.

## After Assembly

Start with the [assembly checklist](assembly-and-test.md#fixture-assembly-and-test)
in the [fixture guide](output/pdf/das-fixture-assembly-and-test.pdf)
before soldering. Some resistance and orientation checks need empty footprints.

Three limits matter when interpreting the measurements.

- The 5 V tests check the cutoff paths. A forced flag checks the
  shutdown path only. The overload test checks shutdown and recovery.
- The relay test feeds TP1 through 1 kΩ to J7.1. With one relay closed,
  the 15 kΩ ballast and 10 kΩ test load form a divider. Allowing
  for the 64.6 kΩ shunt at J7 gives about 1.9 V across the load.
- The booster and dummy load tests check steady DC voltage and discharge. Stop above
  130 V at J7. The meter cannot bound transient peaks or inrush.
  Hardware qualification, fault survival and unattended use remain open.

## Reproduce the Review

Run from this directory with KiCad 10 and Python 3.9 or newer. Use
KiCad’s Python environment for the clearance check.

```sh
mkdir -p ../../build output/pdf
kicad-cli sch erc --exit-code-violations -o ../../build/fixture-erc.rpt das-fixture.kicad_sch
kicad-cli sch export netlist --format kicadxml -o ../../build/fixture.xml das-fixture.kicad_sch
python3 check_design.py ../../build/fixture.xml
kicad-cli sch export pdf -o output/pdf/das-fixture.pdf das-fixture.kicad_sch
kicad-cli pcb drc --schematic-parity --exit-code-violations -o ../../build/fixture-drc.rpt das-fixture.kicad_pcb
python3 check_clearance.py
kicad-cli pcb export pdf --mode-single --layers F.Silkscreen,F.Mask,Edge.Cuts --black-and-white -o output/pdf/das-fixture-assembly.pdf das-fixture.kicad_pcb
kicad-cli pcb render --width 3100 --height 2020 --zoom 1.26 --output output/das-fixture-top.png das-fixture.kicad_pcb
kicad-cli pcb render --side bottom --width 2450 --height 1610 --zoom 1.26 --output output/das-fixture-bottom.png das-fixture.kicad_pcb
kicad-cli pcb render --width 2550 --height 1660 --rotate 16,0,0 --quality high --zoom 1.20 --output output/das-fixture-assembled.png das-fixture.kicad_pcb
```

To reproduce the two [actual-size color sheets](output/pdf/das-fixture-color.pdf),
use the top view above and render a second view with the component models
omitted from a temporary board copy. Run these commands from the same
directory with the guide build environment and the Ubuntu fonts below.

```sh
sed -E '/^ *\(model /d' das-fixture.kicad_pcb > ../../build/bare.kicad_pcb
kicad-cli pcb render --width 3100 --height 2020 --zoom 1.26 --output ../../build/bare.png ../../build/bare.kicad_pcb
python3 build_color.py ../../build/bare.png
```

The [color sheet script](build_color.py) uses the outline and the four
mounting holes to calibrate each view. Print at 100%. Verify either the
100 mm or 4 in ruler before checking fit.

The [jumper illustration](usb-power.svg) uses both KiCad renders above.
Check both crops against the pads before printing. The solder side has
USB at the right. Export from this directory after rendering both faces.

```sh
inkscape usb-power.svg --export-width=3192 --export-background=white --export-background-opacity=1 --export-filename=output/usb-power.png
```

The [high-voltage illustration](high-voltage.svg) uses the K.9 component
view with USB on the left. Its stripes begin 63 mm (2.48 in) below the top edge.
After layout changes, check the relay row, pad positions and the copper
on both layers against the nets in `energized()` in [the clearance
check](check_clearance.py). Include the harness ends and the separate
booster. Export the drawing again after edits with Inkscape.

```sh
inkscape high-voltage.svg --export-width=3192 --export-background=white --export-background-opacity=1 --export-filename=output/high-voltage.png
```

### Rebuild the fixture guide

For a read-only check, `python3 -B build_procedure.py --check` compares
a fresh rendering with the printed PDF. Push verification runs this check
when the guide changes.

The [fixture on the cover](fixture-exterior.svg) follows the
[case opening locations](../enclosure/README.md#locate-the-openings).
The adapter, button and cables are illustrative. Check these locations
after a model change. The [signal path](fixture-path.svg) uses the
same names as the operating pages. The [open case](fixture-overview.svg)
uses the unpowered fit model. Check its callouts after rendering.

```sh
inkscape fixture-exterior.svg --export-width=2400 --export-background=white --export-background-opacity=1 --export-filename=output/fixture-exterior.png
openscad -D 'part="open"' --imgsize=1500,1000 --projection=o --viewall --autocenter --camera=85,65,25,48,0,-18,510 --colorscheme=Tomorrow -o output/fixture-case.png ../enclosure/k9.scad
inkscape fixture-overview.svg --export-width=2400 --export-background=white --export-background-opacity=1 --export-filename=output/fixture-overview.png
inkscape fixture-path.svg --export-width=2400 --export-background=white --export-background-opacity=1 --export-filename=output/fixture-path.png
```

After a browser change, refresh the DAS patterns and Lift Station controls
from `septic/` with the [browser test dependencies](../README.md#what-the-workstation-checks).
These checks use temporary storage and simulated or disconnected outputs.

```sh
python3 -B bench-fixture/tools/check_bench.py --illustration
python3 -B bench-fixture/tools/check_pico.py --illustration
```

From the PCB directory, combine the three captured views of the
[simulation controls](fixture-controls.svg).

```sh
inkscape fixture-controls.svg --export-width=2400 --export-background=white --export-background-opacity=1 --export-filename=output/fixture-controls.png
```

From `septic/bench-fixture/pcb/`, run `python3 -B build_procedure.py` with
PyMuPDF, ReportLab and Ubuntu Regular, Medium, Italic and Mono fonts in
`/usr/share/fonts/truetype/ubuntu`. The [print script](build_procedure.py)
takes the [guide source](assembly-and-test.md), illustrations and
[actual-size drawings](output/pdf/das-fixture-color.pdf). Each `##` heading
starts a page. Link to headings so the builder can print the page numbers.
Check the contents, duplex punch margins and both printed rulers.

### Check the drawings and order

The [design check](check_design.py) reconciles quantities, saved prices
and part fields with the schematic and checks the DigiKey file. To
regenerate the upload from a reviewed BOM, run
`python3 check_design.py ../../build/fixture.xml --write-order`.
The check expects C5 and D2 empty, C6 fitted and W1 linking U2.40 to
J8.1 without a PCB footprint. It traces the twelve signal paths and
supply domains and calculates nominal trip and retry values. The [board check](check_clearance.py)
checks U10 pad order and the flat mark, Q5 drill size and the gaps above.
These checks cannot establish physical insulation, dynamic
timing or safe operation of the assembled fixture.

## Fabrication Files

Plot directly from this project with KiCad 10. The board and the five
axial footprints include the silkscreen clearance. Use a clean output
directory and the same absolute coordinate origin for all layers.

```sh
mkdir -p ../../build/fixture-plots
kicad-cli pcb export gerbers --layers F.Cu,B.Cu,F.Mask,B.Mask,F.Silkscreen,B.Silkscreen,Edge.Cuts --no-x2 --no-netlist --subtract-soldermask --precision 6 -o ../../build/fixture-plots das-fixture.kicad_pcb
kicad-cli pcb export drill --format excellon --excellon-units mm --excellon-zeros-format decimal --drill-origin absolute --excellon-separate-th -o ../../build/fixture-plots das-fixture.kicad_pcb
```

Include the seven Gerber files and both drill files at the root of the
upload ZIP. Exclude job metadata. Verify the 150 × 110 mm (5.91 × 4.33 in)
outline, twelve relay slots, Pico antenna opening, 270 plated holes including the vias
and four unplated mounting holes.
