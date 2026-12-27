# Electrical Instruction and Failure Analysis

## Purpose and scope

Generate instructional figures and troubleshooting material for the installed
Lakeside and Sand Filter controllers. The Electrical & Controller Reference
Guide serves qualified technicians. The hydraulic and optional monitor guides
may point to it where the distinction between panel indication, pumping and flow
affects their readers. Keep household alarm response in the household guides.

The [hardware register](../../hardware/README.md) identifies installed drawing
authority and commissioning holds. The native controller schematics govern
wiring and geometry. Device behavior requires manufacturer, field or reviewed
engineering evidence. The [monitor requirements](requirements.md#signal-evidence-for-monitor-behavior)
govern observable signals. The common monitor schematic supplies proposed installation context and connected terminal identities. Controller behavior analysis uses the two electrical controller schematics.

## Requirements

1. Extract connectivity and geometry from native KiCad. Reconcile endpoint
   partitions against freshly exported KiCad netlists. Preserve native drawing
   editability. Model bindings resolve to native pin and component identities.
   An unresolved terminal, changed binding, or failed comparison blocks
   dependent guide generation.
2. Separate a deterministic, stateful electrical model from presentation.
   Model sources and returns, float contacts, relay coils and contacts, timers,
   latches, alternation, switches, interlocks and local alarms. Keep modeled
   state, observed signals and conditional mechanical or hydraulic outcomes
   distinct. Represent unsupported outcomes explicitly.
3. Evaluate normal and failed operation through standby, rising and falling
   float transitions, timed dosing and rest, pump selection and alternation,
   Lag, both-pump demand where applicable, alarms, manual operation and
   protective interlocks. Use pertinent initial states and power restoration.
4. Apply credible single-component failures by changing device behavior.
   Prioritize Lakeside IR3 and IR4 (Gems Warrick 27A1E0), which have failed in service. Include float, relay, contactor, timer,
   alternating relay and alarm faults. Treat past mechanisms as unknown unless
   established. Record first observable difference, persistence, dependence
   on prior state, remaining functions, effects on dosing and protection,
   misleading or latent signs, local and monitor indications, and diagnostic
   observations appropriate to the audience.
5. Generate the component explanations, illustrations and engineering reverse index from
   the same versioned structured results. Group overlapping symptoms and
   show observations that distinguish causes. Every factual statement and
   highlighted path must resolve to supporting evidence. Bind retained
   explanatory prose to reviewed result signatures and stop on invalidation.
6. Preserve recognizable placement, wiring and identifiers in vector figures.
   Distinguish energized conductors, modeled paths through loads and interrupted
   paths with line styles that survive grayscale printing. Show actual contact
   positions, energized coils and equipment states. Use full sheets for D1 and D2 and
   keep the native A1 and B1 exhibits intact. Retain focused crops for field
   troubleshooting where a specific measurement calls for one.
7. Regenerate through the guide build and use existing guide contracts,
   impact mapping, fingerprints and build workflow. Retain source,
   behavioral definitions, independent acceptance fixtures and reproducible
   structured results in Git. A full clean checkout with documented tools
   must be sufficient, without a running simulator, private KiCad settings,
   service credentials or access to an AI provider or earlier discussion.

## Engineering decisions and limitations

Reuse the KiCad parser and baseline checker and the timing settings read from
native annotations. Use simulator scenarios as comparison evidence and replay
only documented monitor pickoffs through the common monitor logic offline.
The local lamp or meter follows the contactor auxiliary. The monitor follows
the separate current switch. Rotation, delivery, accumulation and time to overflow require separate
evidence. A queued notification depends on commissioning, sampling, power,
settings, and link and carrier availability for real delivery.

The unmodified netlists preserve approved baseline evidence. Legacy symbols
include blank pin numbers and repeated references. For an independent
terminal-partition comparison, export a disposable copy with distinct
references and pin numbers and unchanged wire and pin geometry. Never write
that copy over the governing design.

Current engineering holds include IR3 contradictory Lead/Stop sensing, the
IR2 sensing return under abnormal Stop conditions, alternator startup and
locked-selector Lag behavior, actual float travel, timing tolerances, and
monitor field terminations. Follow the existing intrinsic-safety boundary.
Use the [panel fidelity review](../engineering/panel-fidelity-review.md),
[Lakeside field wiring](../engineering/lakeside-float-wiring.md) and
[hardware checklist](../engineering/hardware-bring-up.md) for evidence and
field checks.

## Acceptance and implementation status

- **Connectivity.** Compare both panels to native exports and exercise
  junctions, crossings, rotations, mirroring, no-connects and ambiguous
  identifiers. A changeset that breaks the correspondence must fail visibly.
- **Analysis.** Check independent expected states at normal and fault
  transition boundaries, including pump modes and protective behavior.
  Verify local and monitor alarm outcomes, masking and latency.
- **Presentation.** Check machine-readable claim and path provenance. Render
  affected pages and inspect full sheets and detail figures, identifiers, contrast, links
  and print size. Verify stale evidence blocks the build.
- **Reproduction and discoverability.** From either README or AGENTS.md,
  an unrelated engineer must be able to find the requirements, identify
  steering evidence and status, and locate commands to verify or rebuild.
  Rebuild in a clean checkout using [Development](../development.md), then
  follow the [guide checks](../../../guides/README.md).

Implementation status is tracked in [Current Status](../status.md).

## Lakeside verification

From the septic directory,
run the isolated connectivity check described in [Development](../development.md).
Check the Lakeside analysis with `python3 -m tools.electrical.lakeside_report --check`.

The report replays the
monitor locally with synthetic settings and temporary Linux RAM storage. It
requires no monitor or simulator process or network service. Run the report
without `--check` when intentionally reviewing new results. The tracked
[structured result](../engineering/service-drawings/lakeside-relay-analysis.json) includes the reference and
fault traces, proposed pickoff states, offline monitor transitions, modeled
wire sets and reverse index. Each failed trace starts with its specified fault
already present. A contact held closed independently is a modeled electrical
effect, and the file does not diagnose a historical failure mechanism.

Lakeside uses the two native bridge fields for the installed passive R1 plug.
The analysis represents alarm holding behavior at function level.

## Sand Filter verification and guide integration

The Sand Filter analyzer binds control and motor supplies, timer contact
interlocks and all proposed sensing points to native terminals. The
[structured results](../engineering/service-drawings/sandfilter-analysis.json)
contain selected float, relay, timer, alternator, starter and contactor faults.
The evidence records specify the initial state and distinguish the monitor
replay from a field notification.

```sh
python3 -m tools.electrical.sandfilter_report --check
python3 -m unittest tests.test_electrical_connectivity tests.test_electrical_lakeside tests.test_electrical_sandfilter tests.test_electrical_operation
```

After an intentional input change, regenerate and review both reports using
their commands without `--check`. The document build rejects outdated report
fingerprints and regenerates exhibits D1 and D2 from the current native vector
exports.

### Normal operation in D1 and D2

[Operating states](../../tools/electrical/operating.py) runs the existing panel
models in AUTO with healthy power and motor paths and Pump 1 initially leading.
The first four full sheets show fluid falling below Stop, rising past Stop,
reaching Lead, and falling below Lead during a dose pause. A separate rising
case keeps Stop, Lead and Lag closed and High Water open. Lakeside shows both
pumps running. Sand Filter shows the rest of the Lead dose, the Lag delay and
the timed Lag run. The alternator changes selection at Lead shutoff. In this
example Pump 1 therefore also receives the Lag request.

Each series ends with a High Water case. D1.6 shows both pumps on during the
dose, with IR1, R3 and AR2 active before horn silence. D2.8 branches from
the Lag delay, with both pumps off. R2 replaces R1 as the source of permission.
High Water leaves the timing sequence intact.

[The overlay](../../tools/electrical/sequence_pdf.py) checks native wire
geometry and uses the reports’ operation records to position contacts,
outline energized flags, actuated devices and powered timers in red, and shade submerged floats
light blue. The wet Lakeside Redundant Off opens, while its Sand Filter
counterpart closes. Thick solid red traces modeled live AC nets. Follow
R3 and R4 across both continuation arrows to the relay coil. Color each
energized lamp and horn symbol and its live lead red. Leave the neutral
return and inactive symbols in gray. Dashed red
identifies closed Lakeside sensing paths, including only the connected legs
of the shared Stop return. Neither indicates current through a load or safe
isolation. Align Lakeside fluid captions with the left border of the title
block. Keep Sand Filter captions inside the water. Check symbol alignment, contrast in grayscale and
bookmarks after a drawing change.

Keep symptom indexes and fault comparisons in the structured engineering
results. The guide ends with one timing and panel interpretation reference,
including return to service, shared with the Plumber Guide. The controller
drawings retain proposed pickoff symbols. Use the Monitor Installation &
Service Guide for monitor wiring and the station worksheets for schedules. Segment-level current-through-load tracing, exhaustive
failure coverage and field confirmation remain open.

## Field troubleshooting procedures

The Lakeside and Sand Filter field troubleshooting guides are for the
[maintaining plumber and occasional electrician](../../../docs/audience-profile.md#maintaining-plumber-and-other-trades).
Each guide covers one panel and includes the safety and service information
needed at that panel. Either reader may be new to industrial relay controls and
timed dosing. A
case starts with an observable symptom, establishes when it is abnormal and
leads to the next discriminating check and a post-repair functional test.
Identify the panel, installed parts, indicators, meter endpoints and settings
where the technician needs them.

Identify the work boundary at each step. Prefer closed-panel observations,
then isolated component testing and verified substitution when informative.
Distinguish removed, unpowered bench work from isolated socket or wiring work
and from exposed energized measurements by qualified personnel. Account for
separate feeds, backfeeding, stored energy, restart and the Lakeside
intrinsically safe circuits. Give the qualified person a numbered point to
resume with the site-specific probes, operating state, expected readings and
branches. Preserve protective interlocks.

Use manufacturer documentation and installed evidence for part identity,
indicator meaning, coil and contact tests, configuration and replacement.
Treat unverified suffixes and uncommissioned monitor channels as conditional.
Distinguish an LED, command, contact transfer, motor supply and hydraulic
delivery. When removal changes the electrical path, distinguish it from a
released or failed coil and identify any protection lost. A resistance or
continuity reading on an isolated part does not establish behavior under load.

Use matching reference designators in prose, on installed-equipment photos
and in KiCad-derived vector crops. Check both color and grayscale output.
The case ID printed on every procedure page locates the authoritative TOML and
Markdown directly. The existing deterministic circuit models own electrical
conclusions. Guide inputs record test conditions, expected observations,
selected equipment and artwork, and must fail validation if the native
connections or modeled expectations disagree.

Follow the [field guide editing and preview workflow](../guides/README.md#septic-controller-field-troubleshooting).
The guides build from local files and KiCad exports without a running monitor
or an AI service. Review both previews before approving the reader editions.
