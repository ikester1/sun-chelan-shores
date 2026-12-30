# K.9 printable enclosure

**Unpowered fit trial only.** The booster can reach 230 V DC and restart
automatically. Follow [assembly sheet 01](../pcb/assembly-and-test.md)
to isolate all sources and verify zero before handling either board.
Keep the booster disconnected. A qualified person must check insulation,
barriers, terminal guards, restrained wiring, protected measurement access
and cooling before any powered use. See assembly sheet 09. Give the printed
ABS and vent baffles no credit as electrical protection.

The 170 × 130 × 57 mm shell holds the K.9 board below a removable booster
carrier on the right. Dimensions exclude feet, fasteners and cables.
The base has 0.8 mm walls, a 1 mm floor, reinforced cable entries and
baffled side vents. The ribbed 1 mm lid takes one screw in each corner.

![Proposed cable marks and section through a booster edge clamp](fit.svg)

## Print the two small parts first

Use the Ultimaker 2+ profile in Cura with your own ABS settings. The
estimate assumes a 0.4 mm nozzle and 2.85 mm filament. Print one STL at a
time, centered at 100% in millimetres. Use 0.20 mm layers including the
first, 0.40 mm lines, two walls, four top and bottom layers each, about
10% infill, a 6 mm outer brim and no supports. Use suitable ventilation
and control drafts to limit [ABS warping](https://help.prusa3d.com/article/abs_2058).
Inspect the wall paths in Cura before printing.

| Order | Part | Face on glass | Estimated ABS |
| --- | --- | --- | ---: |
| 1 | `gauge.stl` | Flat frame with the test post up | 4 g |
| 2 | `carrier.stl` | Flat underside with the two end stops up | 6 g |
| 3 | `base.stl` | Outside bottom | 75 g |
| 4 | `lid.stl` | Smooth outside with the ribs up | 27 g |

CuraEngine estimates 15.44 m of filament for the three installed parts,
about 108 g at 1.10 g/cm³ including brims. The optional gauge is extra.
The largest print with brim needs about 182 × 142 mm. These are slicing
estimates. Physical fit, ABS shrinkage, stiffness and heat performance
remain untested.

### Check the mounting pattern

1. Let the gauge cool flat. Check the four hole centers against the
   [150 × 110 mm board](../pcb/README.md#layout-review). The pitch is
   141.5 × 101.5 mm. Try four loose nylon M3 screws together. Stop if
   they bind or the board bows. Correct printer calibration or shrinkage
   before printing the base.
2. Try an M3 × 0.5 tap and nylon screw in the gauge post. The nominal
   pilot is 2.5 mm wide and 11 mm deep. Check that the tap starts straight
   and the screw seats without bottoming or splitting the post.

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

- **Board.** Use four nylon M3 × 12 screws from below, 6 mm nylon
  standoffs and compact nylon nuts above. Fit insulating feet tall enough
  to clear the screw heads. Keep the Pico USB port on the left and J8
  and J1 at the rear. Check the antenna opening and all twelve slots.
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
| Pico USB | Left | 29.8 mm from rear | 19 mm |
| SETUP button | Left | 29.8 mm from rear | 40 mm |
| J8 supply | Rear | 43.5 mm from left | 22 mm |
| J1 supply | Rear | 108 mm from left | 22 mm |
| 13-conductor DAS harness | Front | 63.5 mm from left | 25 mm |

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

Open [k9.scad](k9.scad) in OpenSCAD. Choose `gauge`, `carrier`, `base` or
`lid` for `part`, render with F6 and export the STL. The `open`, `closed`
and `exploded` views include simplified components for orientation. They
omit wiring and guards. The printable parts contain only the plastic.

For example, from this folder with OpenSCAD on the command path, export
to a separate build folder.

```sh
out=../../build/bench-fixture/k9-case/print
mkdir -p "$out"
for p in gauge carrier base lid
do
    openscad --export-format binstl -D "part=\"$p\"" -o "$out/$p.stl" k9.scad
done
```

The [KiCad board](../pcb/das-fixture.kicad_pcb) owns the hole and
connector positions. The model maps KiCad coordinates to the front left
of the base with `(x − 30, 155 − y)`. For example, H1 at (44.25, 39.25)
lands at (14.25, 115.75) on the base. Check H1 through H4 on the gauge
and base after edits. Adjust `usb_z`, `setup_z`, `power_z` and `das_z` to move the
marks vertically. If the sides flex too much, try `wall = 1.2`. Recheck
clearances, the drawing and the slice after any change.
