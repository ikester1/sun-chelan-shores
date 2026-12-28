# Lakeside Tank Layout and Hydraulic Uncertainties

## Confirmed Site Information

The site record below is dated November 15, 2026 and cites the May 20, 1999
as-built documents. A new survey and independent drawing inspection are still
pending.

- There are three nominal 1,500-gallon septic treatment tanks, numbered 1–3,
  and a nominal 1,500-gallon dosing tank, numbered 4.
- **All four tanks connect to a common 4-inch manifold.** Flow between tanks is
  by gravity; there are no inter-tank pumps. The two Lakeside effluent pumps are
  in Tank 4.
- All four tanks are in a row perpendicular to the lake, with Tank 4 closest to
  the lake. They are under the asphalt turnaround between the two middle homes.
  The tanks are described as level with each other. Tank-bottom, pipe-invert and
  liquid-surface elevations have not been surveyed.
- The four homes form a lakefront row behind a bulkhead. A common private asphalt
  driveway runs behind and parallel to them. The Lakeside control panel is nearby
  in the small wooden structure at the turnaround.
- For technical orientation only, number the homes 1–4 from left to right when
  looking from the lake. Homes 1 and 2 discharge to Tank 1, Home 3 to Tank 2,
  and Home 4 to Tank 3. Each home has a grinder pump in its foundation that
  ejects wastewater to the shared system.
- The ground falls slightly from Home 1 toward the tanks; the other homes are
  generally level with the tanks. These descriptions do not establish individual
  sewer-pipe gradients or invert elevations.
- The system was designed for five homes with a total
  peak design daily flow of 1,800 gal/day; only four homes are built. The retained
  original description also records five lots and 15 bedrooms. A daily design
  rating does not specify the largest instantaneous household discharge.

Do not use these house numbers as reader-facing directions: they are an
engineering reference convention, not labels familiar to homeowners or guests.
Use “the four homes in a row,” “the two middle homes,” and the turnaround as
appropriate in reader guides.

## Tank Procurement

See the [shared tank reference](tank-reference.json) for the Lakeside procurement
assumption.

## Unresolved Hydraulic Information

The manifold connection elevations are **unknown**. In particular, the following
have not been established:

- Connection inverts, crowns and any internal baffle/filter flow paths relative
  to Tank 4's actual float switching levels.
- Whether the upstream liquid surfaces participate in ordinary dose draw-down,
  only after Tank 4 backs up to its gravity inlet/manifold, or at other levels.
- The effective gallons per inch as a function of level, equalization time and
  flow restrictions. Equal installation levels and a common manifold do not prove
  instantaneous equal liquid levels throughout a pumping cycle.
- Actual Lakeside tank dimensions, installed float travel, gravity inlet level
  and the lowest spill elevation. The [shared tank reference](tank-reference.json)
  contains the provisional simulator inputs.

The combined nominal capacity is 6,000 gallons. Most operating volume is already
occupied, so this is **not** an emergency reserve or a basis for a household water
allowance. Additional connected storage, if available at high levels, cannot be
credited without knowing where communication and spilling begin.

The working estimate of about **100 gallons** between the first high-water
alarm and the gravity inlet applies only to the Lakeside dosing tank. It depends on
unverified alarm and inlet elevations and effective gallons per inch. The first
spill could occur sooner. No measured volume or safe interval for continued use
can be inferred from that estimate.

For scale when comparing short inflows, a five-minute shower can add about
10–13 gallons, a toilet flush 1–2 gallons (3½ or more for some older toilets),
an efficient dishwasher load about 3 gallons and a laundry load 14–20 gallons.
These are illustrative household volumes. They do not establish the timing or
volume of actual discharges from the four house pumps.

## Current Model and Documentation Conflicts

The retained [original system description](references/site/system-components.jpeg)
uses “a series of 3” septic tanks. Preserve that original evidence, but the
more specific common-manifold record governs the current layout.
Do not reinterpret the four tanks as a mandatory serial treatment path or as
four fully equalized vessels at every operating level.

The [physical-model reference](virtual-physical-system.md) distinguishes this site
information from the current simulator approximation: upstream tanks displace
household inflow downstream without an explicitly modeled common manifold,
upstream backwater or shared level-dependent storage.

The [HOA manual](../sources/hoa-system-operating-manual.md) and
[hydraulic guide source](../sources/notebook/plumber.txt) now describe the
common gravity connection. The HOA illustration is schematic, not a literal
count, scale or record of pipe elevations.

## Warning Analysis Status

The [water-level warning requirements](../requirements/requirements.md#water-level-warnings-and-recovery)
own the precautionary Lag advisories and Stop-supported recovery criteria. The
thresholds deliberately permit an occasional advisory followed by successful
recovery; neither the thresholds nor the modeled scenarios establish measured
field limits.

Nominal controller timing follows the saved [Lakeside schematic](lakeside-schematic/lakeside-controller.kicad_sch) and the generated Control Panel Timing Reference. No timer setting establishes a measured manifold elevation or hydraulic capacity.
