# K.9 printable enclosure

**Unpowered fit trial only.** The booster can reach 230 V DC and restart
automatically. Follow [assembly page 1](../pcb/assembly-and-test.md)
to isolate all sources and verify zero before handling either board.
Keep the booster disconnected. A qualified person must check insulation,
barriers, terminal guards, restrained wiring, protected measurement access
and cooling before any powered use. Terminal guards are insulating covers
that prevent contact with exposed terminals. The [high-voltage bench setup](../pcb/assembly-and-test.md#3--what-to-bring-to-the-bench)
uses a barrier around the test area. Give the printed ABS and vent baffles
no credit as electrical protection.

The 170 × 130 × 59 mm shell holds the K.9 board below a removable booster
carrier on the right. Dimensions exclude fasteners and cables.
The base has 0.8 mm walls, a continuous 1 mm floor, four integral 8 mm board
standoffs, reinforced cable entries and baffled side vents. The ribbed
1 mm lid takes one screw in each corner.

The upright corners have a 5.2 mm radius. A 0.6 mm bevel runs around the
outside bottom of the base and the top of the lid. The mating faces stay
flat. Each vent has rounded ends and a 0.3 mm bevel at the outside edge.
The slot stays 2 mm wide through the rest of the wall.

![Proposed cable marks and section through a booster edge clamp](fit.svg)

## Try the screw and gauge first

Open each STL in Cura separately, centered at 100% in millimetres.
Keep the long side of the gauge and base along the same printer axis as
the last gauge with integral standoffs. Use the same Ultimaker 2+ ABS settings.
The estimate assumes a 0.4 mm nozzle and 2.85 mm filament.
Use 0.20 mm layers including the first, 0.40 mm lines, two walls,
four top and bottom layers each, about
10% infill, a 6 mm outer brim and no supports. Use suitable ventilation
and control drafts to limit [ABS warping](https://help.prusa3d.com/article/abs_2058).
Inspect the wall paths in Cura before printing.

| Order | Part | Face on glass | Estimated ABS |
| --- | --- | --- | ---: |
| 1 | `screw-test.stl` | Flat pad and separate test ring, post up | 0.9 g |
| 2 | `gauge.stl` | Frame flat with four short standoffs and one taller test post up | 5.6 g |
| 3 | `carrier.stl` | Flat underside with the two end stops up | 6 g |
| 4 | `base.stl` | Outside bottom, standoffs up | 79 g |
| 5 | `lid.stl` | Smooth outside with the ribs up | 27 g |

CuraEngine estimates 15.91 m of filament for the three installed parts,
about 112 g at 1.10 g/cm³ including brims. The two trials are extra.
The largest print with brim needs about 181 × 141 mm. These are slicing
estimates. Verify fit, ABS shrinkage, stiffness and heat performance on
the actual parts.

### Try the screw off the board

The test pad has the same 6.4 mm diameter standoff as the base.
Rest the separate 1.6 mm ring on it to simulate the PCB. With an 8 mm
pan-head screw measured under the head, the tip enters 6.4 mm into an
8 mm deep blind hole. That leaves 1.6 mm to the floor and 2.6 mm to the
outside. **Do not use 12 mm screws on these posts.**

![Screw depth and clearance above the closed floor](standoff.svg)

For a self-tapping trial use a [3 × 8 mm thread-forming screw for
plastics](https://psmfasteners.com/product/thread-forming-pt-screws-for-plastics-3-0-x-8-pan-phillips-steel-zinc-plated-wn1412ka30x8z/).
The 2.4 mm pilot is a starting point from the
[ABS design table](https://www.stanleyengineeredfastening.com/-/media/Web/SEF/Resources/Docs/STANLEY-Engineered-Fastening/Threaded_Fasteners_for_Plastics.pdf#page=14).
Check the cooled hole against the screw maker's dimensions. Hand drive
through the ring only until snug. Reject splitting, whitening, spinning
or a bulge underneath. Keep metal test screws off the fixture.

For the board, use **nylon M3 × 8** pan heads. Prepare a fresh test
post for M3 × 0.5 first. Use a 2.5 mm tap drill with a depth stop and
a bottoming tap. Keep the tool tip within the 8 mm pilot. Verify the
ring seats without the screw bottoming. A nylon machine screw needs
matching threads. Never reuse a coarse plastic screw thread for M3.

### Check the mounting pattern

1. Let the gauge cool flat. Set the bare [K.9 board](../pcb/README.md#layout-review)
   on the four short standoffs. Inspect all four pilot centers through
   the board holes. Remove the board before preparing the threads.
   Start all four nylon screws loosely from above before tightening any.
   Stop if the board rocks, bows or binds. Never pull the frame into
   alignment with the screws. Check the base again after printing it.
2. For this board, aim for **141.51 × 101.52 mm** between centers after cooling.
   Check both long and both short spans. Measure across the outside of
   two cylindrical standoffs and then between their inside faces, above
   the flared feet. Average the two readings to get the center distance.
3. Use the tall post on the side tab to try the lid and carrier screws.
   Its 2.5 mm pilot is 11 mm deep. Check that the M3 × 0.5 tap starts
   straight and the screw seats without bottoming or splitting the post.

#### Ultimaker 2+ fit trial

The [KiCad drawing](../pcb/README.md#layout-review) specifies 141.50 ×
101.50 mm. The trial uses the measured board and the gauge with the
same blind standoffs as the base.

| Center spacing in mm | Long | Short |
| --- | ---: | ---: |
| Measured board | 141.51 | 101.52 |
| Previous gauge STL | 141.76 | 101.98 |
| Measured print of that gauge | 141.00 | 101.24 |
| Revised gauge and base STLs | 142.27 | 102.26 |

For each axis, multiply the previous STL spacing by the measured board
spacing and divide by the measured gauge spacing. Round to 0.01 mm and
split the change equally between opposite standoffs. This keeps the
board centered without resizing the case or the pilot holes.

The revised gauge (Fit 3) fit the measured board on the Ultimaker 2+.
**Print the matching base at 100%** with the same orientation and settings.
Check all four holes again after the base cools. Its solid floor may
shrink differently from the open frame.

### Fit the booster to the carrier

The [Omnixie drawing, page 4](https://docs.omnixie.com/assets/products/nch6300hv/nch6300hv_datasheet_en_v1.0-final.pdf#page=4)
shows a 45 × 30 mm board without mounting holes. Use the two end stops
on the left and the short mounting tab on the right. The three-position
terminal faces the rear end of the layout and the two-position terminal
sits nearer the front. Keep the trimmer on the left. Leave room for the
leads to exit toward the right.

1. Use four **nylon** M3 × 14 screws from below. On each screw fit a
   5 mm standoff and a 9 mm outside diameter × 0.8 mm washer. Rest the
   board edges on the washers. Do not drill the module.
2. Add a collar beside the board, a second identical washer above the
   edge and a nylon nut. Use collars and standoffs up to 6 mm in outside
   diameter. Match the collar height to the measured board thickness.
   The drawing assumes 1.6 mm. The nut should bear on the collar.
3. Check each washer against the actual parts, conductors and solder on
   both faces. Only 1.1 mm of each washer overlaps the centered board.
   Stop if anything touches a component, the pins touch the carrier,
   or the board can escape or flex. Adjust the clamp locations in the
   model and repeat the small print if needed.

## Fit the case

- **Board.** Rest the board directly on the four printed standoffs.
  Fit the four nylon screws from above as tested. No separate spacers,
  nuts or screw heads underneath are needed. Keep the Pico USB port on the
  left and J8 and J1 at the rear. Check the antenna opening and all
  twelve slots. The printed supports are for this unpowered fit trial.
  [Assembly page 17](../pcb/assembly-and-test.md#17--connect-and-set-the-omnixie) still specifies nylon
  supports for powered testing. The booster keeps its separate standoffs.
- **Carrier.** Tap the three short posts and four corner posts as tested.
  Fit the carrier to the short posts with three nylon M3 × 8 screws. The
  underside is 19.4 mm above the main board's top surface before screw
  heads. Check Q5, C1, leads and test access. Remove the carrier for
  access to the board underneath.
- **Lid.** Use four nylon M3 × 8 screws and flat washers outside. Put the
  broadest space between ribs over the booster. Allow for flex and
  warping. The module drawing leaves only 5 mm nominally above its body.
  If the guards or wires do not fit, increase the case height before use.

### Locate the openings

The exterior dimples are 0.6 mm deep in 2 mm pads. Measure from the
outside edges with the front toward you. Heights start at the underside
of the base, excluding feet. The [fit drawing](fit.svg) shows the centers.

| Lead | Wall | Center along wall | Height |
| --- | --- | --- | ---: |
| Pico USB | Left | 29.8 mm from rear | 21 mm |
| SETUP button | Left | 29.8 mm from rear | 42 mm |
| J8 supply | Rear | 43.5 mm from left | 24 mm |
| J1 supply | Rear | 108 mm from left | 24 mm |
| 13-conductor DAS harness | Front | 63.5 mm from left | 27 mm |

Try the actual plug, header height, cable bends and restraints first.
The USB plug body must reach through the wall to the recessed socket.
Keep wiring off the antenna and away from hot parts and isolation slots.
Remove all electronics before drilling. Back the thin wall, size each
opening for its fitting, deburr and remove chips. Fit edge protection and
strain relief. Check the lid closes freely with all guards in place.

### External SETUP button

For [fixture setup](../docs/experiments.md#fixture-setup),
fit an insulated, normally open momentary pushbutton above USB. The upper
mark is blind. Check nut, body, wire, lid and plug clearance with the
actual switch before cutting. Mark the button **SETUP**. Fit the
[lid label](setup.svg) at actual size. Neither fit nor wiring has been
tested on a physical unit.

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
connector positions. The model maps KiCad coordinates to the front left
of the base with `(x − 30, 155 − y)`. For example, H1 at (44.25, 39.25)
lands at (14.25, 115.75) before compensation. Its trial seat is at
(13.865, 116.13). Check H1 through H4 on the gauge and base after edits.
Adjust `usb_z`, `setup_z`, `power_z` and `das_z` to move the
marks vertically. If the sides flex too much, try `wall = 1.2`. Recheck
clearances, the drawing and the slice after any change.
