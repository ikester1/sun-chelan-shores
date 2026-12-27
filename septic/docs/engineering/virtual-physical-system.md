# Virtual Physical System

The interactive simulator models water volume and independent panel controls to
drive the ordinary monitor acquisition/rules/queues. It is a training and software
verification approximation, not an engineering design or field performance claim.
All model implementation and configuration are simulator-only.

## Everyday use

Home Occupancy offers Choose Homes, Follow Calendar, Summer, Winter, Spring/Fall
and Manual Controls. Internal mode identifiers remain fixed, seasonal and inputs. A pinned season changes visit probabilities, not the
calendar/weekday or physical conditions. Homes are directly clickable to temporarily
override occupancy in the current activity model, without a redundant count slider. Zero occupied homes
stops incoming sewage while stored water continues moving. Float controls preserve the activity mode; manual holds remain until released. Monitor OFF does not stop independent panel operations.

System Configuration has Homes, Lift Station, Interconnect Pipe and Sand Filter.
Homes combines family/guest and seasonal visit sliders; built homes range 1–10.
Each section has Default. Each station has a Pump Curve dialog with its own Default.
System Configuration Defaults resets the draft, including curves, without closing.
× validates and saves changes. Invalid drafts stay open with an explanation.
Cancel or Escape discards the main dialog’s draft, including curve edits.
Unchanged dismissal preserves the water session. Changed physical settings start a new
water session; Homes-group edits preserve physical state but never reset actual monitor meters, subscriptions or warning history.
Clock startup uses current real time at normal speed, paused, with four occupied
homes (or all configured homes when fewer than four).
Continuous tank/pipe graphics remain visible in every mode; tooltips show quantities. Presentation never drives modeled water. Phone messages follow the newest reply unless the user is interacting with the
handset. There are no separate Display or Latest controls.

Saved parameters are one simple JSON text file, virtual-system.json beside the
primary simulator subscriptions file (normally
~/.local/share/septic-monitor/virtual-system.json). Both paired HTTP hosts use the
same file. SEPTIC_VIRTUAL_SYSTEM can select a private file for isolated testing.
Missing file uses built-in defaults; malformed existing files are not silently
ignored. Parameters survive code updates/restarts. Virtual water/visits/panels are
RAM state; occupancy mode/count and clock controls are session-only RAM settings.
Never use these settings as installed monitor hardware configuration.

In `simulation_clock.update_control`, validate the entire control request before
changing a float, alarm or home. An invalid speed or occupancy setting in the
same request must leave the physical model and saved controls unchanged.
Keep validation and updates under the paired clock lock and then the control
file lock. This ordering does not guarantee rollback on a later I/O failure.

## Site facts and assumptions

The five installed Sand Filter floats are SJE Rhombus 1002193. These
normally open contacts close on rise. The model uses the existing
close-on-rise contact and hysteresis logic, with elevations estimated separately.

Original design basis: 15 bedrooms, five lots, 1,800 gal/day design peak; only four
homes are built. The system has three nominal 1,500-gallon septic tanks and
a nominal 1,500-gallon Lakeside dosing tank, **all connected to a common 4-inch
manifold**, with gravity transfer and no inter-tank pumps. See the governing
[Lakeside layout and hydraulic uncertainties](lakeside-tank-layout.md) for house
connections, tank numbering, evidence status and unknown connection elevations.

The current simulator still treats upstream tanks as operating at fixed gravity
outlet levels: incoming water displaces equal volume downstream. It does not
model the common manifold, upstream backwater or level-dependent shared storage.
This is an approximation, not a verified consequence of the as-built layout.
No artificial multi-day hydraulic delay is imposed for septic treatment residence
time. Solids and biological treatment are outside this model.

The four lakefront homes span about 345 feet. The four Lakeside tanks sit in a row
perpendicular to the lake under the asphalt turnaround between the two middle
homes, with the dosing tank closest to the lake. The common private driveway runs
behind and parallel to the homes; the controller is in the nearby wooden structure.
The interconnect follows that drive to the left end of home 1, climbs straight
to Lakeshore Road, follows its lake side for 217 feet, crosses, then follows the
uphill side for 1,625 feet before its final climb. Approximate terrain elevations are 1,122 feet at the private drive, 1,177 feet at Lakeshore
Road, 1,249 feet at the final turn uphill, 1,416 feet at the sand filter and
1,460 feet at the drainfield.

Lakeside has two confirmed Orenco PF303012 pumps and a 3-inch interconnect.
The model retains the existing 2,600-foot total estimate because the new
measurements cover only the road legs. Endpoint elevations imply 294 feet of
Lakeside static rise. Sand Filter has two confirmed Orenco PF20152 pumps. Its model uses the approximately
200-foot distance to the drainfield as the 2-inch pipe length estimate and
44 feet of static rise. Terrain elevations approximate hydraulic endpoints.
The Lift Station has one discharge check valve per pump and no additional
check valves along the interconnect. Each pump has a gate valve. A combined
discharge gate valve sits under a separate cover just beyond the pumps, and
another is on Lakeshore Road shortly beyond the private drive. A qualified
plumber can configure the generally downhill return path for full drain-down.
Using 294 feet of elevation rise and water-like effluent, full-line static
pressure is about 127 psi at the Lift Station. At 2,600 feet and 3.068 inches
inside diameter the full pipe holds about 1,000 US gallons. These are field
planning estimates. The simulator represents ordinary operation with intact
check valves and does not simulate manual gate valve operation. Assume
pressure-rated Schedule 40 PVC with inside diameters 3.068 and 2.067 inches.
A full pipe with air admitted leaks continuously down to the configured leak
point on the uniform rise. Pipe Leak Rate (inches/day) is vertical drop at idle.
Default 120 in/day drains about 34 gallons/day from the roughly 1,000-gallon line;
about 100 gallons after three days, stopping at its halfway level (~500 gallons).
Pumping refills the deficit before any downstream delivery. Loss during pumping
is also accounted for. Water conservation includes pipe contents and cumulative
leakage. Zero rate disables leakage. A zero-rise scenario disables this vertical
leak model. The downstream line remains checked/full. No arbitrary travel delay,
airlock/pressure transient, water-hammer or detailed pressurized-leak physics is modeled.

The [tank reference](tank-reference.json) owns the Sand Filter vendor and
dimensions, historical float marks, and the simulator-only tank and float
settings for both stations. The simulator derives gallons per inch from the
Sand Filter footprint. The Lakeside model borrows that geometry. See the
[Lakeside tank layout](lakeside-tank-layout.md) for what is known in the field.
Each configured float height is a modeled rising trip level. On drawdown, the
float stays active until the water drops by the switching distance in the shared
reference. Both modeled stations use the Lakeside float travel and tether by
owner decision. Dashboard markers show both levels. The
physical model drives the observed signals used by the warning and recovery
timers. The timers use the same rules as the installed monitors.

Tank and float values appear read-only in Simulator Settings. The backend reads
the reference on startup. Saved scenario settings can still change occupancy,
timing, pumps and pipes.

Tank volume follows gallons per inch and modeled depth. The nominal tank rating
does not set full-to-lid capacity. Initial levels start at the falling Stop point.
Water reaching the estimated inlet is marked in the physical snapshot.
Overflow at each modeled dosing tank starts at its tank-top elevation. Modeled
headroom from High Water or the inlet is the tank-top elevation minus that
threshold. The code counts water above the modeled capacity as overflow.
Actual site spill elevations and upstream backwater remain unverified.

Each home uses a grinder pump to deliver wastewater to a
septic tank. Because of site elevations, the tanks can spill near the lake
well before any household drain backs up. The modeled inlet and geometric
overflow markers do not establish the actual site spill elevation. Establish
the lowest spill point, alarm trip elevation and effective gallons per inch
before estimating the shared reserve to overflow.

## Households

Default family is two adults and two children (four people), with an equal-size
guest family on 50% of visits, and 60 gal/person/day. Family size and guest rate
are scenario assumptions, not demographic claims about affluent households.
EPA's 2002 manual describes typical residential wastewater in the 40–60
 gal/person/day range:
https://nepis.epa.gov/Exe/ZyPURL.cgi?Dockey=30004GXI.txt

Summer is June–August (50% weekday / 85% weekend visit probability per home/week).
The seasonal summer schedule represents the highest normally experienced site
flow; use it as the primary realistic load case for pump-maintenance evaluation,
with spring, fall and winter cross-checks. Continuous full occupancy of every
home is an exceptional stress case, not the normal design workload.
Shoulder months April–May and September–October use 15% / 50%; November–March
use 5% / 15%. These are adjustable visit probabilities, NOT measured HOA occupancy
or guarantees about annual occupied-day percentages. Weekend stays begin Friday
16:00 and end Sunday 18:00. Independently chosen weekday stays run Monday 16:00
to Thursday 18:00. Each visit has stable guests. Fixed Occupancy holds the number
of houses, with guest presence drawn per home/week. Per-house/day volume varies
85–115%; weighted twenty-minute hourly bursts favor morning/evening and suppress
overnight flow. Arrivals/departures cut off partial pulses. Outdoor water is not
sent to septic; empty homes add zero unless manually injecting a fault scenario.
The seed makes a scenario repeatable; no random toggling of households each hour.

Four continuously occupied homes average 1,440 gal/day across guest draws; all
four with guest families are nominally 1,920 gal/day. Never cap actual generation
at the 1,800 gal/day design figure. Actual random days and partial visits differ.

## Hydraulics and controls

Interpolate monotonically decreasing pump curves; solve the intersection with
static rise + configurable distribution/valve head (initially 20 ft each) +
Hazen–Williams pipe loss, C=150. The coefficient 4.52 gives psi with feet/inches/
US gpm; multiply by 2.31 for head feet. Two identical pumps share common-line
loss, which can reduce combined flow below twice the single-pump flow. The
solver caps each pump at the published curve endpoint. For a selected outlet
blockage percentage, multiply that pump's available flow at each head by its
remaining capacity (1 minus blockage/100) before solving the common-line head.
Actual delivered flow can differ from a proportional reduction at the original
operating point as the shared pipe loss changes. This is an effective-flow
degradation model, not an estimate of obstructed area, local pressure, heating or
motor damage. Normal independent head offsets (±5%) and smooth head variation
(±2%) remain in effect. At 100% blockage the motor may run, but contributes
zero flow; 0% restores its original curve. Legacy boolean outlet and No Flow
fixtures still represent complete blockage.

The curves are approximate digitizations of Orenco's 60 Hz single-phase data
sheet NTD-GOP-PMP-1, Rev. 1 (08/24). The PF3030 graph on page 4 applies to
PF303012. The PF2015 graph on page 3 is a family proxy for the installed
PF20152. The current specification lists PF201512, and exact equivalence to the
installed designation has not been verified. The Sand Filter system head at
30 gpm is below the plotted endpoint, which caps modeled single-pump flow.
The dashed portion of that curve is outside Orenco's optimal operating range.
Use measured drawdown or the exact installed curve to refine this estimate.

https://odl.orenco.com/documents/PF-Series60Hz1-PhaseEffluentPumps_TDS_Orenco_NTD-GOP-PMP-1.pdf

The default model estimates about 27 gpm with one Lakeside pump and 52 gpm
with both. The Sand Filter model caps flow at 30 gpm per pump. These are
simulation values. The head allowance does not include a measured Hydrotek
valve/distribution curve.

The Lakeside physical controller separately implements Stop/Lead latch,
270-second ON / 3330-second OFF lead timing, direct single-level lag, redundant
permission and falling-S1 alternation. The mountainside controller separately
implements (RO OR High) AND Stop permission, latched Lead, 540-second ON /
3060-second OFF lead timing, lag requiring continuous enable during OFF for
1620 seconds followed by a 240-second one-shot, and falling-S1 alternation.
These follow the installed schematic. Physical controller code never calls either monitor
observer or copies its expected-state result. Direct component menus expose running
with no flow, failing to start and stuck alternator selection. Panel switches
provide HAND/OFF/AUTO independently of motor faults. These affect physical
feedback/flow without changing the monitor's declared switch settings. A motor
failure alone does not force alternation to stick: the schematic alternator responds
to falling S1, independently of motor flow. An ineffective lead can be combined with manual selection A; no invisible sensing is invented.
Scheduled plumber visits, reader failures and monitor-off behavior retain
normal shared handling. Monitor power removal does not reset physical relays.

Documented Hydrotek 4404 directs successive incoming doses to four sandfilter
cells. Track each cell's retained water separately. The simulator holds incoming
water for approximately 30 minutes, then drains 90% of released water over 140 minutes
(exponential decay). Transit is minute-bucketed, adding up to 60 seconds to the stated
delay; at most the configured transit minutes plus two buckets are retained, each
with four cell volumes. Default transient storage is 560 gallons per cell; excess
becomes explicit filter overflow, retaining its event count, duration and volume.
The display combines overflow across cells, without naming a cell. All retained,
discharged, leaked and overflowed water remains included in conservation checks.
These are hydraulic storage estimates, not a detailed treatment process.

Sand Filter / Filter Behavior appears above Pump Tank in Config: Flow delay,
Drainage time: 90%, and Storage per cell are adjustable with the section Default
button. Existing saved exponential time constants convert to 90%-drainage times
without overwriting live files during a build. Four cells are fixed. Click the
schematic sequencing valve to hold its current outlet (red X); release it to resume
normal indexing on the next pumping start. No individual cell-disable setting.

Sizing assumptions: 1800 gpd design at 1 gpd/ft² suggests 1800 ft² total (450 ft²/cell).
The 560 gal estimate represents about 2 inches water equivalent over 450 ft², not a known
as-built pore volume. A 24 in C33 sand bed is a representative legacy construction
assumption. The 30 min transit and 140 min 90% drainage are deliberately coarse,
unmeasured estimates. They cannot establish the actual filter's overflow safety.

Sources: [Washington archived intermittent sand filter guidance](https://digitalarchives.wa.gov/do/538644496ec6398a9b6d89bff4cf8214.pdf)
(2007; loading/media construction reference, not proof of 1997 requirements), and
[Washington media research](https://doh.wa.gov/Portals/1/Documents/Pubs/337-104.pdf)
(2002; discusses legacy C33 media and finer-media retention/clogging).

Drainfield documentation
mentions two-zone then four-zone Hydrotek distribution; its exact topology is
unresolved. For now represent the receiving field by a head allowance and sink,
not an invented zone sequence or soil-failure diagnosis. Even a stuck zone can be
invisible to existing pickoffs; simulation must not imply extra field sensing.

## Execution and tests

One paired RAM model evolves both physical stations before input substitution.
Real simulator-reader acquisition/validation still runs; failures remain failures.
Lakeside RO remains excluded when absent in the acquired observable schema;
the physical web view can still display it. Cellular failure/corruption does not
modify the water path. Native packages contain no occupancy/hydraulic model.

Active integration evaluates at no more than one-second steps and stops at
household pulse boundaries. Stopped-pump integration can advance analytically through known inflow/drainage
intervals, stopping at predicted float, household and panel timer boundaries.
Pair scheduling stops at model deadlines as well as core deadlines;
quiet skipping never crosses an unmodeled float/pump change. Detailed active physics
reduces maximum interactive throughput versus scripted fixed pulses; high slider
speeds remain requested ceilings. No faster-than-tested throughput claim.

Normal tests cover deterministic visits/seasonality, quantity/guests/zero inflow,
pipe/head/parallel-pump effects, volume conservation, upstream failure/overflow,
tank hysteresis, independent panel timers, nonoverlapping mountain doses, batching
versus one-second equivalence, real reader failure, physical power independence,
configuration validation/storage, core observation and browser controls/layout.
Multi-year scenarios remain explicit opt-in. The legacy standalone/paired runners
use scripted inputs for counters, messages, restarts and communication faults.
[tools/calibrate_monitor.py](../../tools/calibrate_monitor.py) separately exercises this physical model and both
ordinary rule engines through one-second active observations. Its compressed quiet
intervals have known unchanged inputs. It suppresses report I/O only, not rules;
it cannot verify network delivery or restart behavior. For controlled trials,
conditions and evidence limits, see the [panel model review](panel-fidelity-review.md).
Use the [approved requirements](../requirements/requirements.md) for thresholds.

## Interactive water placement

Normal startup and the idle reset model two idle months. Tanks sit just below
Stop, cells are drained and the pipe holds its configured minimum (50% by
default). The pipe object starts full before initialization applies this state.
Empty clears the pipe as well as the tanks. Reset Water preserves monitor
meters and phones. Changing activity preserves water.

Drag the tank level to change water. A float click
[holds or releases a contact](#direct-component-inspection-and-failure-injection).
Use `set_level` in a test to place water just above or below a
configured float and recompute contacts. The separate `physical_float`
test input temporarily overrides one contact until its natural state
changes. Neither a hold nor this override moves the water.
Manual Controls adds no household inflow.
Sand Filter relay observations cannot give independent physical float
positions. A pump-only signal test does not set a level.

The drawing stays visible without an adjustable divider. Narrow windows
scale or reflow the display. Short windows scroll.
Unlabeled float ticks have hover details. Four cells show only the active receiving
cell color; retained water is still modeled internally. The drainfield is a destination
with flow indication and cumulative discharge, not a soil-absorption model.

## Observation display

Choose Homes keeps occupancy directly editable; Follow Calendar changes occupancy
with visits; Manual Controls supplies no household inflow. Inflow Paused retains occupants/settings.
Tank drawings show whole-number current gallons, and the cells show cumulative
received gallons, not soil/drainage estimates. Speed displays observed days per real
minute from already-reported evaluated clock progress, using a bounded six-second
browser window. Slider interaction shows the requested Up to ceiling instead. No
backend/native sampling or scheduling is changed by this presentation measurement.

## Efficient ordinary execution

Read-only setting snapshots are reused internally, with file identity/time metadata
invalidation; public callers still receive copies. Physical updates at an unchanged
instant are reused only while controls and water agree, with explicit edit/reset
invalidation. Readers and common alarm paths still run. Manual Sand Filter permission
without demand can use existing conservative idle skipping; active pumps and uncertain
Lakeside latches retain one-second evaluation. No general event-driven monitoring or
relaxed gap policy is introduced. Fast panes retain a small live warning summary.

## Direct component inspection and failure injection

The two station panes share physical float names: High Water, Lag, Lead, Stop,
Redundant Off. These are modeled contact positions, including the Sand Filter's
unobserved contacts. Actual monitor acquisition still exposes only the wired
profile pickoffs; GUI visibility never grants the monitor additional inputs.

Floats remain separate from motor feedback, Control Panel requests/controls/alarms,
and Monitor equipment/installation controls. Pump motor graphics and smaller request
graphics share one SVG. Requests do not claim observed running or hydraulic flow.
Control phase is Idle (no visible label), Dosing, Dose Pause, Lag, Lag Delay,
Lag Run, Both or Power OFF as the modeled circuit permits. Lake lag requests take
precedence over the Dose Pause caption while its rest countdown remains visible.
Fixed icon/text/countdown/count geometry prevents state-dependent movement.

Left-click a free float to hold its current position. Right-click or Shift-click
to flip and hold it. Click a held float to release it, or use the station’s
float reset to release all its holds. Until released, the contact stays fixed
as water moves, affecting relay logic and the signals the monitor can read.
A monitor reset leaves these plant faults in place.

Clicking a pump motor toggles failure; clicking its outlet opens the
[blockage menu](simulator-introduction.md#direct-physical-pump-interaction).
HAND/OFF/AUTO is an independent panel-switch setting. Failed suppresses motor
feedback and flow; 100% blockage retains running feedback but transports zero effluent. Neither setting
writes a warning directly. The A/B alternator selector holds a selected output; ALTERNATE permits normal alternation. Input Module's
No Response produces an ordinary acquisition error while physical activity continues;
it does not emulate the serial transaction's elapsed timeout. Restoring it recovers
current pickoffs without changing occupancy, clock, levels, selector or plant faults.

All failure controls operate during paused, running and fast/manual/automatic
simulation. Fixed geometry and a large overlaid red cross distinguish persistent
injected faults from ordinary OFF/stopped states. Both monitors have dedicated hardwired supply breakers. Monitor power
operates independently of pump controls. The Lakeside panel outage models
loss of incoming power upstream of CB5. The Sand Filter panel outage affects
only the controller. Neither scenario establishes the actual upstream utility topology.

Navy Lakeside and teal Sand Filter accents identify pane headings, sender arrows,
names and narrow message edges; neutral backgrounds avoid broad saturated regions.
Each link direction uses a fixed clickable strip, with an overlaid red cross and
BLOCKED caption when blocked. The underlying arrow and bold sender retain direction.
Corruption remains independent. Each direction serializes its full setting writes;
newer edits replace the queued intent and older polls cannot overwrite pending or
acknowledged choices. Counts and message history remain live independently.
These controls never modify the physical plant.

Faults/modes use the existing simulator RAM control record, bounded to two panels,
two motor modes/failures and five float faults per panel. Fresh backend starts clear
faults; installation/subscription/site settings remain durable. Fault machinery,
new controls and SVGs are excluded from the Advantech package. Both targets use
the shared diagnostics, reader validation, observation logic, queues and recovery paths.

## Compact simulator controls

Floats expose contact controls without scenario presets; Control Panel owns power, pump switches, matching smaller
request icons and alarm/totals. Automatic sequence is distinct from HAND commands.
ARP-style A / ALTERNATE / B selects the physical alternator; ALTERNATE's handle is
horizontal. Selection LEDs require panel power. Idle phase text/icon are blank.
Monitor title toggles installation; absent controls are replaced by Not Installed
without a redundant cross on its title, preserving geometry. Faults contains rare diagnostic
fixtures. **Software Stall (Watchdog)** injects one expired monitoring-loop
deadline into the shared inspector; it skips the normal five-minute wait without
changing the simulation clock or another fault. The menu shows remaining boot
time, then the last automatic recovery: full monitor power cycle (by default ten seconds unpowered and sixty seconds booting) or monitor-only restart (one simulated second). A persistent Panel Unreadable fault remains a fixture through the reset. Manual REBOOT and the annual exercise use the same full power-cycle phase. The power-off and boot countdowns round partial seconds up and reach zero at their respective deadlines. Run Clock to finish a paused boot.
Repeat after recovery to exercise the existing real-time reboot allowance; a
monitor-only restart preserves virtual cellular totals. Reset Simulation clears
the last result and the private reboot allowance. This is not a persistent
plant/input fault and cannot be injected into an absent or unconfigured monitor.
Click the cellular tower for complete local cellular loss/restoration,
independent of partner-only blocked/corrupt direction controls. Incoming messages
are dropped during outage; outgoing failures use common bounded retry/expiry logic.

Title-bar Defaults resets settings, run state, statistics, faults, power and
installation states. Subscriptions, administrator roles and pairing survive.
System Configuration Defaults affects only the open draft. Click houses to
change occupancy. See [ordinary startup](simulator-introduction.md#ordinary-startup-and-activity-menu)
for the clock and activity choices. Use short month names.

Sender coloring spans the entire link list summary; directional settings have muted
matching enclosures. Decoded fields use contextual names rather than JSON paths. All
of these controls, faults and graphics remain excluded from the native package.

The 72px faceplate fits among the panel controls. The plant model drives
motor and alarm indications even when monitor readings fail. Whole
cellular counters sit by each tower; partner attempt/receipt counts sit in the link
viewer. SVG text ignores pointer events so annotations cannot intercept leak dragging.
Tank outlines/fluid mapping are about 10% taller with narrower widths in the same
diagram viewport. Config, clock/time, elapsed and Home Occupancy share a compact flex row;
throughput units use hysteresis at the day boundary.

Each panel meter counts contactor pickups and energized time, even if the
motor fails to start. Monitor meters count current-switch edges and time.
No Start leaves the switch open. No Flow and blocked discharge retain
current. The physical tank model determines delivery. New runs and Reset
Water reset the physical RAM meters. Snapshots use
`core.intervals.format_interval` and retain raw seconds for tests.

Keep three equally spaced monitor control groups. Put Config before Speed,
date/time beside Clock and activity choices under Home Occupancy. Keep the
pipe volume/cycles label parallel to the left segment, separate from leakage.

## Simulator controls and model continuity

Leak position/rate edits preserve the existing model, volumes and every meter. Homes
edits preserve water; other geometry changes retain fresh-model behavior. Departures
add a fixed 50-gallon/two-hour laundry/dishwasher tail per home (unmeasured assumption),
with at most one expiry per home. Reoccupation/expiry ends it; Activity Off suppresses
it. No configuration UI is added. Float OFF-to-ON counts include initial activation
and are physical-model RAM, independent of monitor resets and input read failure.

Scale the 54px alternator, two-row hour/cycle displays, float counts and
graphics to the available space. Keep both station cards the same size.
Use the [blockage and motor markings](simulator-introduction.md#direct-physical-pump-interaction).
Selector OFF crosses the panel request in dark ink. Retain dosing symbols.
Keep gauges and text passive so they cannot intercept pointer actions.

The simulator-only browser helper permits deliberate editor keys and blocks stray
control activation. Keep phone composition keyboard-operated. Poll every 1000 ms
of real time, or 1500 ms above 3600×. Embedded controls
refresh immediately on fast-display changes; detached phones poll for external changes.
System Information is a decoded-message group; viewer types/request/response labels
are inferred only from validated schema/decoded fields. No installed code imports
these helpers or physical-model state.

Physical meters use h and a rising-edge Pump starts symbol on transparent
backgrounds with right-aligned monospaced values. Center the alternator
against the pump-control stacks. Selector,
graphic and meter centers share one vertical axis, with sequence/power in a compact fixed footer. Monitor groups use
22px baseline separation. Clock duration omits elapsed, and the link timeline fills
remaining browser height without changing history retention.

Monitor Selector and Faults labels sit above their controls. The single Faults menu
contains No Faults, Input Module Failure and diagnostic faults; No Faults restores
acquisition and clears diagnostic overrides without clearing independent physical
pump/float faults. Input acquisition still follows the normal shared reader/error
paths. Power switches occupy their group's upper-right heading, with monitor reset
immediately to the left; uninstalled monitors hide those controls as well.
Hours use whole-hour digits followed by two red fractional digits, without a decimal
point. The accessible label gives the decimal hours.
Activity lists modes and seasons together, separated by a rule. The diagram labels
Sand Filter below the cells, keeps Overflow to the left, and provides a sequencing
valve hover instruction to hold or release the current outlet.

The uphill pipe leaves the bottom of the drawn Lift Station tank. Its outline,
water, leak marker and captions follow the same route when the diagram resizes.

Tank-level dragging previews the liquid fill and adjacent handle locally until pointer release.
The handle sits just outside the tank wall; metered gallons remain the committed value. No physical state
or float input changes during the drag; cancellation discards the preview.
High Water has no snap zone. Other float snap positions remain available.

## Physical Panel Indications

Both simulated Control Panels group two compact blue pump-run indicators beside
their physical hour/start meters. Amber Lag and green Lead demand indications
appear below in that order, independent of pump identity. Lead reflects the
physical lead latch until Stop clears; it can remain on during a dose pause.
Lag reflects the enabled higher-water demand, including Sand Filter's lag delay,
one-shot and subsequent wait. Blue indications follow the contactor command.
A blue light can remain on without motor current or water delivery.
The Sand Filter has no installed lamps: its tooltips explicitly identify these
as simulator indications. No monitor inference drives these displays.

The phase and remaining interval occupy one line to the right of Lead with
reserved slots. Dosing, Dose pause, Lag delay and Lag pumping remain distinct;
Idle leaves the timing area blank. The display projection lives in
simulation_clock.panel_lamps; physical control algorithms and the verified
60-day introduction history are unchanged.

Both stations use 80-pixel counters with 10-pixel value fonts.
Blue indicators sit inward beside their meter, centered vertically, within the
96-pixel group width. Off run/demand indicators are unfilled rings; Lag and Lead
have an 18-pixel separation. The physical-system card contains Config, Speed,
Clock, date/time, elapsed time and Home Occupancy above the diagram. Its height
includes the controls without reducing the diagram. No splitter controls it.
Incoming virtual-phone bubbles use blue Lakeside and teal Sand Filter text,
retaining visible sender names. The selected destination controls outgoing
messages only.

## Lakeside Fresh Water Interlock

The simulator models the [planned Lakeside interlock](../../../docs/field-guides/well-pump-interlock.md#simulator-coverage).
The control panel groups CB4 and the well pump breaker below the septic controls.
A vertical rule separates the two sites. CB4 supplies the shunt-trip circuit
from the Lakeside panel and the well pump breaker is at the other turnaround.
Both switches are operable. The well breaker opens on trip voltage and an
attempt to close it under trip voltage leaves it OFF. Opening CB4 clears the
signal and leaves the well breaker in its current position.

The model starts with a fixed 130-gallon usable reserve, based on six full
WX-255 pressure tanks at the assumed 40/60 psi settings. While the well breaker
is off, modeled household wastewater uses the same volume of reserve. At zero
the homes stop adding wastewater, and existing wastewater keeps moving through
the septic system. The upper pane marks the homes when their water runs out.
Closing the well breaker restores the supply and the full reserve in the model.
The tour resets it as part of completing the plumber's repair after trip voltage
clears. The physical breaker position and remaining reserve are simulator views.
