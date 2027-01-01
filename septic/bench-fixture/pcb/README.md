# DAS fixture Rev K.9

[Assembly and test procedure](assembly-and-test.md) ·
[Printable bench copy](output/pdf/das-fixture-assembly-and-test.pdf) ·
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

**For design review. The high voltage can restart automatically.** J1 alone
can energize the booster, even with the Pico removed. For [powered booster tests](assembly-and-test.md#3--what-to-bring-to-the-bench),
set up a physical barrier around the whole test area to prevent accidental
contact. Include both boards, both ends of every high-voltage cable and
the load bank or DAS terminals. Leave the switch, meter and touch-safe
test connections outside. The printed case is for unpowered fit checks.
Use only on an isolated bench. Never connect to field wiring. Disconnect
all supplies, including USB, and verify discharge before access. An open
fuse, a quiet booster or a stopped test cannot prove discharge.
A detached booster can retain charge. Keep it covered and have a
qualified person discharge it. Never bridge its terminals.

[Assembled view](output/das-fixture-assembled.png) ·
[Component side](output/das-fixture-top.png) ·
[Solder side](output/das-fixture-bottom.png)

## Preliminary Cost

The [BOM](BOM.csv) lists 67 fitted parts, including all twelve
[Panasonic AQY284EH relays](https://www.digikey.com/en/products/detail/panasonic-industry/AQY284EH/646355).
Sum Extended USD for the Fit, Supply and Spare rows. The price includes
the J1 adapter. Set aside a separate [USB-A charger and cable for J8](../PARTS.md#j8-charger-and-cable)
or add their cost to the estimate.

| BOM status | Quantity | Estimated purchases |
| --- | ---: | ---: |
| Fit · through-hole parts | 60 | $50.68 |
| Stock · parts kits | 7 | $0.00 |
| Supply · dedicated 5 V, 2 A adapter | 1 | $5.70 |
| Spare · alternative 2.2 µF capacitor | 1 | $0.54 |
| **Total** | | **$56.92** |

For one fixture, upload the [purchase CSV](DigiKey-order-candidate.csv)
to [DigiKey myLists](https://www.digikey.com/en/mylists). Map Part Number
to the DigiKey part number, Quantity to the requested quantity and
Customer Reference to the board locations and spare label. Expect **21 lines
and 62 units** including the J1 adapter and one spare. Verify the part numbers,
quantities and packaging before checkout. Use the specified U10.

**Fit 1 µF at C11** (TDK FG28X5R1H105KRT00). Keep the 2.2 µF
[FG24X7R1H225KRT00](https://product.tdk.com/en/search/capacitor/ceramic/lead-mlcc/info?part_no=FG24X7R1H225KRT00)
off the board. It is a possible replacement for startup trials. Do not
parallel it with C11. A substitution changes all the [retry timings](#automatic-recovery).

Confirm the BOJACK 1N5819 and six ELEGOO resistors against the BOM.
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

The square pad identifies pin 1 on each wire connection. Read the power
legends on either face. Route both supply cords outward and keep the
printed ratings, polarity, channel names and warnings visible.

| Pads | Connection | Pin 1 | Pin 2 |
| --- | --- | --- | --- |
| J1 | Dedicated floating adapter, 5 V DC, 2 A | +5 V | RET |
| J8 | Isolated USB-A wall charger and cut cable, 5 V DC, at least 1 A | +5 V | DGND |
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
leads to 2.54 mm pitch. The square pad on the left is pin 1 (anode,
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

The [page 9 DVM check](assembly-and-test.md#9--check-overload-shutdown-with-the-dvm)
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
across the pair. Use the 10.16 mm axial footprint with 0.90 mm holes.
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

The [PCB](das-fixture.kicad_pcb) measures **150 × 110 mm** on two copper
layers. The 3.2 mm mounting holes are on 141.5 × 101.5 mm centers. Use
compact nylon M3 hardware and a vented insulating enclosure. Check the
actual head and washer diameters at H1 near the Pico supply. The board
has 267 plated component, test and wire holes, three routing vias and four
unplated mounting holes. Supply and return tracks are 1.0–1.5 mm wide.
Other tracks are at least 0.5 mm wide. Each output uses a 0.75 mm track
on the back, offset from the two ballast pads.

Visible silkscreen text is at least 1 mm high with strokes of at least
0.15 mm. The printed axial lead lines stop 0.20 mm from the pads.
Plot directly from the board. Q5 has 1.35 mm holes at 2.54 mm pitch.
Confirm finished sizes with the fabricator. Fit only the narrow sections
of the TO-220 leads into the board. Leave the shoulders above the holes.
Fit R49 and C2 before U11. With centered parts the estimated body
gaps at C2 are 1.85 mm to R49 and 1.96 mm to U11.

The twelve channels repeat on 8 mm centers. Each relay straddles a
5.96 × 1.90 mm routed slot. Confirm the fabricator can mill the twelve
internal slots and the 16.1 × 14.8 mm [Pico antenna](https://datasheets.raspberrypi.com/picow/pico-2-w-datasheet.pdf#page=12)
opening. Keep wires and mounting hardware clear of the antenna. The USB
port faces the left edge. Confirm cable access, fit of the actual parts,
lead forming, strain relief and air space around the
[2 W resistors](https://media.digikey.com/pdf/data%20sheets/yageo%20pdfs/FMP%20Series%20Spec.pdf#page=5).
The 3D views use representative packages, including a Pico WH model.

Print the [placement drawing](output/pdf/das-fixture-assembly.pdf) at
actual size with scaling disabled. Check the mounting centers with a
ruler. The outlines show where parts fit. Inspect both sides for exposed
leads, solder, clearance to the enclosure and possible paths around slots.

| Spacing checked in the drawing | Check minimum | Smallest measured gap |
| --- | ---: | ---: |
| Pico side to floating side, projected across layers | 5.00 mm | 5.870 mm |
| Floating side to mounting drill edges, projected | 5.00 mm | 5.132 mm |
| HV circuit to a different net on the same layer | 1.00 mm | 1.040 mm |
| Output tracks to ballast pads | 1.50 mm | 1.509 mm |
| Copper to centered 7 mm nylon hardware | 0.75 mm | 0.768 mm |

The [geometry check](check_clearance.py) bounds oval pads with rectangles.
The smallest HV gap is between relay pins 3 and 4. Check all twelve
pairs for stray strands and solder bridges. The slots separate the
relay inputs from the outputs. They do not increase air clearance.
These are drawing checks only. Check actual creepage,
insulation, hardware, cable exits and access protection before use.

## Isolated Supply

Use a separate regulated, isolated **5 V DC USB-A wall charger rated at
least 1 A** at J8. Keep the USB-A plug on a spare cable and cut off the
device end. Follow [page 13](assembly-and-test.md#13--fit-the-relays-and-pico)
to check polarity and voltage before soldering the leads.

The charger feeds the twelve infrared
emitters directly from ISO5 and the Pico through D2. The Pico's
[USB port](https://datasheets.raspberrypi.com/picow/pico-2-w-datasheet.pdf#page=18)
can power the controller with J8 off. VBUS stays on the Pico. Without J8
the relay emitters have no supply.

For the [station installation](assembly-and-test.md#21--confirm-readiness-for-a-monitor-test)
on a tested assembly, isolate the supplies and verify discharge. Leave
the booster leads and DAS harness in place. J5 gets power from J1 through
U11. J7 keeps the discharge resistors connected to the booster output.
Keep the barrier in place and use USB alone until installation finishes.
Unplug USB before restoring bench power.

Allow 500 mA for the Pico including Wi-Fi and 25 mA for other isolated
loads excluding the emitters. At 5.25 V and 1.5% low resistance, twelve
390 Ω branches draw at most 164 mA ignoring all forward drops. The
combined estimate is 689 mA. Check the voltage at J8 under load including
cable loss. Verify light-load voltage, inrush and USB handoff.

[Panasonic](https://media.digikey.com/pdf/Data%20Sheets/Panasonic%20Electric%20Works%20PDFs/AQY%2CW28xS_DS.pdf#page=8)
recommends 5–10 mA per emitter. At 5 V, assuming 1.16 V across the LED
and 0.65 V across the [ULN2003AN](https://www.ti.com/lit/ds/symlink/uln2003a.pdf#page=11),
each 390 Ω resistor sets about 8.2 mA. At 4.75 V and 1.5% high resistance,
the combined drop must stay below about 2.77 V to maintain 5 mA.
At 5.25 V and 1.5% low resistance, it must reach at least 1.41 V to
hold current to 10 mA. The driver curves give estimates at these currents.

## After Assembly

Start the [assembly and test procedure](assembly-and-test.md) **before soldering**.
Print the [bench guide](output/pdf/das-fixture-assembly-and-test.pdf).
Some resistance and orientation checks need empty footprints. Use the
[readiness check on page 21](assembly-and-test.md#21--confirm-readiness-for-a-monitor-test) for the complete fixture.
Keep the Omnixie and DAS disconnected through page 15.

- Pages 7–8 check both cutoff paths at 5 V. A forced flag checks the
  shutdown path only.
- Page 9 checks overload shutdown and recovery before fitting the Pico.
- Pages 10–12 install Bench Test on a new Pico, set up Wi-Fi and let you
  practice Run, STOP and Repeat before soldering. Assign the station on page 21.
- Page 14 checks each harness wire using TP1 through 1 kΩ to J7.1.
  With one relay closed, the 15 kΩ ballast and 10 kΩ test load form
  a divider. Allowing for the 64.6 kΩ shunt at J7 gives about 1.9 V
  across the test load at 5 V input.
- Page 15 checks relay LED current and the J8 supply under load.
- [Page 16](assembly-and-test.md#16--where-high-voltage-appears) shows the high-voltage areas on both faces and beyond the board.
- Pages 17–18 use one rated battery DVM for the booster and dummy loads.
  Check steady DC readings and discharge with the DAS disconnected.
  A displayed J7 voltage above 130 V stops the test. This does not bound
  transient peaks or measure inrush. Reserve specialized high-voltage
  instruments for troubleshooting.
- Page 19 connects the bench DAS. Trace each wire using the pad table
  on that page. Page 20 compares the twelve inputs with the monitor’s
  assigned signals. Verify healthy standby after
  installing the supervised K.9 build.

Stop at the first unexpected reading. Check the test connections and
correct the problem before continuing. Hardware qualification, fault survival and
unattended operation remain open.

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
mounting holes to calibrate each view. Print at 100% and measure the
100 mm scale before using the sheets to check a part's fit.

The [high-voltage illustration](high-voltage.svg) uses the K.9 component
view with USB on the left. Its stripes begin 63 mm below the top edge.
After layout changes, check the relay row, pad positions and the copper
on both layers against the nets in `energized()` in [the clearance
check](check_clearance.py). Include the harness ends and the separate
booster. Export the drawing again after edits with Inkscape.

```sh
inkscape high-voltage.svg --export-width=3192 --export-background=white --export-background-opacity=1 --export-filename=output/high-voltage.png
```

For the complete guide, run `python3 build_procedure.py` with PyMuPDF, ReportLab
(tested with 5.1.0) and the Ubuntu and Ubuntu Mono TrueType fonts under
`/usr/share/fonts/truetype/ubuntu`. The [print script](build_procedure.py)
uses the Markdown procedure, the component-side KiCad rendering above
and the [actual-size drawings](output/pdf/das-fixture-color.pdf).
Check the printed pages after editing.

The [design check](check_design.py) reconciles quantities, saved prices
and part fields with the schematic and checks the DigiKey file. To
regenerate the upload from a reviewed BOM, run
`python3 check_design.py ../../build/fixture.xml --write-order`.
The check also traces the twelve signal paths and supply domains and
calculates nominal trip and retry values. The [board check](check_clearance.py)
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
upload ZIP. Exclude job metadata. Verify the 150 × 110 mm outline, twelve
relay slots, Pico antenna opening, 270 plated holes including the vias
and four unplated mounting holes.
