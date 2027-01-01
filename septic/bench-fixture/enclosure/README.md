# K.9 printable enclosure

The [Septic Monitor Test Fixture Guide](../pcb/output/pdf/das-fixture-assembly-and-test.pdf)
shows the exterior on the cover and the open case in **Assembly reference and case fit**.

**Unpowered fit trial only.** Unplug all sources and verify zero using
[the isolation steps](../pcb/assembly-and-test.md#fixture-assembly-and-test).
Keep the booster disconnected. The printed ABS and vent baffles have
no verified electrical protection rating. For [powered booster checks](../pcb/assembly-and-test.md#where-high-voltage-appears)
set up the bench barrier and insulating guards.
Check clearance, cable restraints, cooling and access for measurements.

The shell holds the K.9 board below a removable booster carrier on the
right. It has four integral board standoffs, reinforced cable entries
and baffled side vents. The ribbed lid takes one screw in each corner.

Use the metric values for printing and fit checks. Inch equivalents are
rounded. Keep the specified M3 threads.

| Feature | Millimeters | Inches |
| --- | ---: | ---: |
| Case without fasteners or cables | 170 × 130 × 59 | 6.69 × 5.12 × 2.32 |
| Walls | 0.8 | 0.031 |
| Solid floor and lid, each | 1 | 0.039 |
| Board standoff height | 8 | 0.315 |
| Upright corner radius | 5.2 | 0.205 |
| Outside bevel at base bottom and lid top | 0.6 | 0.024 |
| Vent width through the wall | 2 | 0.079 |
| Vent bevel at outside edge | 0.3 | 0.012 |

The mating faces stay flat. Each vent has rounded ends.

![Proposed cable marks and section through a booster edge clamp](fit.svg)

## Try the screw and gauge first

Open each STL in Cura separately, centered at 100% in millimeters.
Keep the long side of the gauge and base along the same printer axis as
the last gauge with integral standoffs. Use the same Ultimaker 2+ ABS settings.
The estimate uses these settings with two walls, four top and four
bottom layers, about 10% infill and no supports.

| Printer setting | Millimeters | Inches |
| --- | ---: | ---: |
| Nozzle diameter | 0.4 | 0.016 |
| Filament diameter | 2.85 | 0.112 |
| Layer height including the first | 0.20 | 0.008 |
| Line width | 0.40 | 0.016 |
| Outer brim | 6 | 0.236 |

Use suitable ventilation and control drafts to limit [ABS warping](https://help.prusa3d.com/article/abs_2058).
Inspect the wall paths in Cura before printing.

| Order | Part | Face on glass | Estimated ABS |
| --- | --- | --- | ---: |
| 1 | `screw-test.stl` | Flat pad and separate test ring, post up | 0.9 g |
| 2 | `gauge.stl` | Frame flat with four short standoffs and one taller test post up | 5.6 g |
| 3 | `carrier.stl` | Flat underside with the two end stops up | 6 g |
| 4 | `base.stl` | Outside bottom, standoffs up | 79 g |
| 5 | `lid.stl` | Smooth outside with the ribs up | 27 g |

CuraEngine estimates 15.91 m (52.2 ft) of filament for the three installed parts,
about 112 g at 1.10 g/cm³ including brims. The two trials are extra.
The largest print with brim needs about 181 × 141 mm (7.13 × 5.55 in). These are slicing
estimates. Verify fit, ABS shrinkage, stiffness and heat performance on
the actual parts.

### Try the screw off the board

Rest the 1.6 mm (0.063 in) test ring on the post to simulate the PCB.
The test pad and base use the same 6.4 mm (0.252 in) diameter standoff.
Measure the pan-head screw from under its head.

| Depth check | Millimeters | Inches |
| --- | ---: | ---: |
| Screw length and blind hole depth, each | 8 | 0.315 |
| Thread penetration with ring fitted | 6.4 | 0.252 |
| Tip clearance above the floor | 1.6 | 0.063 |
| Distance from tip to outside | 2.6 | 0.102 |

**Do not use 12 mm (0.472 in) screws on these posts.**

![Screw depth and clearance above the closed floor](standoff.svg)

For a self-tapping trial use a [3 × 8 mm (0.118 × 0.315 in) thread-forming screw for
plastics](https://psmfasteners.com/product/thread-forming-pt-screws-for-plastics-3-0-x-8-pan-phillips-steel-zinc-plated-wn1412ka30x8z/).
The 2.4 mm (0.094 in) pilot is a starting point from the
[ABS design table](https://www.stanleyengineeredfastening.com/-/media/Web/SEF/Resources/Docs/STANLEY-Engineered-Fastening/Threaded_Fasteners_for_Plastics.pdf#page=14).
Check the cooled hole against the screw maker's dimensions. Hand drive
through the ring only until snug. Reject splitting, whitening, spinning
or a bulge underneath. Keep metal test screws off the fixture.

For the board, use **nylon M3 × 8** pan heads (0.315 in long). Prepare a fresh test
post for M3 × 0.5 (0.0197 in pitch) first. Use a 2.5 mm (0.098 in) tap drill with a depth stop and
a bottoming tap. Keep the tool tip within the 8 mm (0.315 in) pilot. Verify the
ring seats without the screw bottoming. A nylon machine screw needs
matching threads. Never reuse a coarse plastic screw thread for M3.

### Check the mounting pattern

1. Let the gauge cool flat. Set the bare [K.9 board](../pcb/README.md#layout-review)
   on the four short standoffs. Inspect all four pilot centers through
   the board holes. Remove the board before preparing the threads.
   Start all four nylon screws loosely from above before tightening any.
   Stop if the board rocks, bows or binds. Never pull the frame into
   alignment with the screws. Check the base again after printing it.
2. For this board, aim for **141.51 × 101.52 mm (5.5713 × 3.9969 in)** between centers after cooling.
   Check both long and both short spans. Measure across the outside of
   two cylindrical standoffs and then between their inside faces, above
   the flared feet. Average the two readings to get the center distance.
3. Use the tall post on the side tab to try the lid and carrier screws.
   Its 2.5 mm (0.098 in) pilot is 11 mm (0.433 in) deep. Check that the M3 × 0.5 tap starts
   straight and the screw seats without bottoming or splitting the post.

#### Ultimaker 2+ fit trial

The [KiCad drawing](../pcb/README.md#layout-review) specifies 141.50 ×
101.50 mm (5.5709 × 3.9961 in). The trial uses the measured board and the gauge with the
same blind standoffs as the base.

| Center spacing | Long, mm | Short, mm | Long, in | Short, in |
| --- | ---: | ---: | ---: | ---: |
| Measured board | 141.51 | 101.52 | 5.5713 | 3.9969 |
| Previous gauge STL | 141.76 | 101.98 | 5.5811 | 4.0150 |
| Measured print of that gauge | 141.00 | 101.24 | 5.5512 | 3.9858 |
| Revised gauge and base STLs | 142.27 | 102.26 | 5.6012 | 4.0260 |

For each axis, multiply the previous STL spacing by the measured board
spacing and divide by the measured gauge spacing. Round to 0.01 mm (0.0004 in) and
split the change equally between opposite standoffs. This keeps the
board centered without resizing the case or the pilot holes.

The revised gauge (Fit 3) fit the measured board on the Ultimaker 2+.
**Print the matching base at 100%** with the same orientation and settings.
Check all four holes again after the base cools. Its solid floor may
shrink differently from the open frame.

### Fit the booster to the carrier

The [Omnixie drawing, page 4](https://docs.omnixie.com/assets/products/nch6300hv/nch6300hv_datasheet_en_v1.0-final.pdf#page=4)
shows a 45 × 30 mm (1.77 × 1.18 in) board without mounting holes. Use the two end stops
on the left and the short mounting tab on the right. The three-position
terminal faces the rear end of the layout and the two-position terminal
sits nearer the front. Keep the trimmer on the left. Leave room for the
leads to exit toward the right.

1. Use four **nylon** M3 × 14 screws (0.551 in long) from below. On each screw fit a
   5 mm (0.197 in) standoff and a washer with a 9 mm (0.354 in) outside
   diameter and 0.8 mm (0.031 in) thickness. Rest the
   board edges on the washers. Do not drill the module.
2. Add a collar beside the board, a second identical washer above the
   edge and a nylon nut. Use collars and standoffs up to 6 mm (0.236 in) in outside
   diameter. Match the collar height to the measured board thickness.
   The drawing assumes 1.6 mm (0.063 in). The nut should bear on the collar.
3. Check each washer against the actual parts, conductors and solder on
   both faces. Only 1.1 mm (0.043 in) of each washer overlaps the centered board.
   Stop if anything touches a component, the pins touch the carrier,
   or the board can escape or flex. Adjust the clamp locations in the
   model and repeat the small print if needed.

## Fit the case

- **Board.** Rest the board directly on the four printed standoffs.
  Fit the four nylon screws from above as tested. No separate spacers,
  nuts or screw heads underneath are needed. Keep the Pico USB port on the
  left and J8 and J1 at the rear. Check that the [jumper wire](../pcb/output/usb-power.png)
  clears the rear left standoff. The preview assumes 1.4 mm (0.055 in) outside
  diameter. Keep the wire free of pressure. Check the antenna opening and all
  twelve slots. The printed supports are for this unpowered fit trial.
  [Booster installation](../pcb/assembly-and-test.md#connect-and-set-the-omnixie) still specifies nylon
  supports for powered testing. The booster keeps its separate standoffs.
- **Carrier.** Tap the three short posts and four corner posts as tested.
  Fit the carrier to the short posts with three nylon M3 × 8 screws (0.315 in long). The
  underside is 19.4 mm (0.764 in) above the main board's top surface before screw
  heads. Check Q5, C1, leads and test access. Remove the carrier for
  access to the board underneath.
- **Lid.** Use four nylon M3 × 8 screws (0.315 in long) and flat washers outside. Put the
  broadest space between ribs over the booster. Allow for flex and
  warping. The module drawing leaves only 5 mm (0.197 in) nominally above its body.
  If the guards or wires do not fit, increase the case height before use.

### Locate the openings

The exterior dimples are 0.6 mm (0.024 in) deep in 2 mm (0.079 in) pads.
Measure from the
outside edges with the front toward you. Heights start at the underside
of the base, excluding feet. The [fit drawing](fit.svg) shows the centers.

| Lead | Wall | Center along wall | Height |
| --- | --- | --- | ---: |
| Pico USB | Left | 29.8 mm (1.17 in) from rear | 21 mm (0.83 in) |
| SETUP button | Left | 29.8 mm (1.17 in) from rear | 42 mm (1.65 in) |
| J1 supply | Rear | 108 mm (4.25 in) from left | 24 mm (0.94 in) |
| 13-conductor DAS harness | Front | 63.5 mm (2.50 in) from left | 27 mm (1.06 in) |

For [wire quantities](../pcb/assembly-and-test.md#wiring-and-enclosure),
measure from the front exit along the actual route to the DAS terminals.
The allowance includes 15 cm (6 in) inside per conductor for the spread of the
pads, the rise to the opening and strain relief. Check the bends and lid
clearance with the actual harness before trimming.

Use only J1 at the rear. Leave any earlier J8 dimple undrilled. If the old
opening is already cut, close it with an insulating blank. Power the Pico
and relay inputs through Micro-USB on the left. Restrain the cable so the
socket carries no pull. Try the plug, header height and cable bends first.
The USB plug body must reach through the wall to the recessed socket.
Keep wiring off the antenna and away from hot parts and isolation slots.
Remove all electronics before drilling. Back the thin wall, size each
opening for its fitting, deburr and remove chips. Fit edge protection and
strain relief. Check the lid closes freely with all guards in place.

### External SETUP button

Use the mountain icon on **Controls** for [fixture setup](../docs/experiments.md#fixture-setup)
or [Test Fixture](../pcb/assembly-and-test.md#check-the-numbered-lights).
Reserve the button for Wi-Fi recovery when the page is unreachable.
In standby, hold it for 15 seconds and release to open setup.

Fit an insulated, normally open momentary pushbutton above USB. The upper
mark is blind. Check nut, body, wire, lid and plug clearance with the
actual switch before cutting. Mark the button **SETUP**. Print the
[lid label](setup.svg) at actual size. Fill in the four digits shown after
**Fixture-** during setup and attach the label. Fit and wiring still need
a physical check.

With all power and external connections removed, wire the dry contact
between U2 pin 27 (GP21, unused on the K.9 PCB) and U2 pin 28 (DGND)
at the through-hole header. The firmware enables the pull-up.
Use no external voltage. Keep the short, restrained pair on the logic
side away from the antenna, isolation slots and high-voltage wiring.
Verify the switch is open at rest and closed only while pressed before
connecting it. Follow the disconnected checks before powered trials.

## Change or rebuild the model

Open [k9.scad](k9.scad) in OpenSCAD. Choose `screw-test`, `gauge`, `carrier`, `base` or
`lid` for `part`, render with F6 and export the STL. The `open`, `closed`
and `exploded` views include simplified components for orientation. They
omit wiring and guards. The printable parts contain only the plastic.

To reproduce the measured trial from this folder, export all parts with
the same `pitch_trim` setting. For a nominal set on a different printer,
omit the `pitch_trim` option. Only the base and gauge use this adjustment.

```sh
out=../../build/bench-fixture/k9-case/bevel
mkdir -p "$out"
for p in screw-test gauge carrier base lid
do
    openscad --export-format binstl -D "part=\"$p\"" \
        -D 'pitch_trim=[0.77,0.76]' -o "$out/$p.stl" k9.scad
done
```

The [KiCad board](../pcb/das-fixture.kicad_pcb) owns the hole and
connector positions. The model uses `(x − 30, 155 − y)` in millimeters
to measure from the front left of the base. Check H1 through H4 on the
gauge and base after edits.

| H1 center | Millimeters (x, y) | Inches (x, y) |
| --- | ---: | ---: |
| KiCad | 44.25, 39.25 | 1.7421, 1.5453 |
| Base before compensation | 14.25, 115.75 | 0.5610, 4.5571 |
| Trial seat | 13.865, 116.13 | 0.5459, 4.5720 |

Adjust `usb_z`, `setup_z`, `power_z` and `das_z` to move the
marks vertically. If the sides flex too much, try `wall = 1.2` (1.2 mm or 0.047 in). Recheck
clearances, the drawing and the slice after any change.
