# Panel Sensing and Warning Capability

The saved controller schematics govern the panel circuit. The proposed input
schedules identify the points intended for monitor wiring. The
[monitor requirements](../requirements/requirements.md) govern how observations
affect warnings and recovery.

## Authority and Limits

- no monitor connection may touch or load the intrinsically
  safe side of **any** Lakeside controller circuit. This includes float leads,
  sensing terminals and associated intrinsically safe conductors. All connections
  must be on suitable non-intrinsically-safe controller circuits. Do not solve the
  Lead/Stop sensing hold by tapping an intrinsically safe circuit.
- Operating assumption: alternating relays are correctly set for
  the physical pump switches. A deliberately disabled pump does not continue to
  receive normal lead doses; the working AUTO pump is selected. This is not a
  measured selector position or proof of pumping.
- The installed Sand Filter controller drawing switches nominal 120 VAC through
  its floats, without the Lakeside intrinsic-safety interfaces. That difference
  permits compatible voltage observations, but does not unmask latched or
  supply-dependent signals.
- The monitor installations and proposed pickoffs remain uncommissioned. Software
  tests, schematic analysis and equipment identification are not field input
  acceptance. Verify source voltage, OFF leakage, common, loading, protection and
  terminations before connecting any new input.
- Only actual available inputs may support installed decisions and message
  claims. Exact simulated liquid depth, flow, timer phase and failure cause are
  unavailable to the installed monitor.

## Source Drawings and Implementation

| Source | Use and evidence status |
| --- | --- |
| [Lakeside controller and proposed pickoffs](lakeside-schematic/lakeside-controller.kicad_sch) | Current controller reference. Shows the IR3 Lead/Stop latch, Macromatic timer, ARP routing, and proposed non-IS monitor pickoffs. Independent raw Lead and Stop taps remain prohibited. |
| [Sand Filter controller](sandfilter-schematic/sandfilter-controller.kicad_sch) | Definitive installed controller |
| [Sand Filter pickoffs](fieldwork/mountainside-monitor-wiring-worklist.md#pickoff-schedule) | IN0–IN10 and IN.COM1 traced on the controller; field verification pending |
| [Native configuration](../../targets/advantech/config.json), [input schema](../../core/panel_inputs.py), [input schedule](../../core/setup_status.py) | Current software expectations, not proof the mapped field signals can be supplied |
| [Lakeside observer](../../core/panel_logic.py), [Sand Filter observer](../../core/sand_filter_logic.py) | Implemented signal interpretation and timing uncertainty |
| [Water qualification and watches](../../core/pumping_watch.py), [engine](../../core/monitoring_engine.py) | Current recovery, advisory and pumping checks |

Manufacturer references: [ARP relay](https://www.littelfuse.com/assetdocs/arp-datasheet?assetguid=c4804f32-80ae-46a7-8981-a82ca7a8f053),
[Macromatic repeat-cycle timer](https://macromatic-industrial-controls.dcatalog.com/v/Time-Delay-Relay-Catalog/?page=34),
[ICP DAS AC input module](https://www.icpdas.com/~icpdasco/en/product/M-7058D-16-G),
[Sand Filter float specifications](https://www.sjerhombus.com/wp-content/uploads/2023/04/9500120I-SFM.pdf).
The float rating supports electrical compatibility analysis; the as-wired circuit,
not the rating alone, establishes its intended operating voltage.

## Observation Limits and Open Checks

- Lakeside uses measured timed Lead (S1), untimed Lag (S2), IR3 latched Lead
  demand, control power and pumping permission. The latch does not expose
  independent Lead and Stop float positions. Interpret a cleared latch with
  supply evidence and the recovery qualification in the requirements.
- Sand Filter has separate untimed Lag and timed S2 observations. The S2
  one-shot can expire while Lag still calls. IN8 supplies the Stop path and
  IN3 is on the load side of Stop. Neither a missing supply nor an expired
  timed output establishes falling water.
- At either panel, compare current-switch feedback with qualified motor and hydraulic
  observations before diagnosing a motor failure or loss of delivery. Current
  nominal timer values come from the controller drawings and the
  [generated timing reference](service-drawings/README.md).
- One healthy-pump dose clearing Lag is a hydraulic hypothesis. Use the
  [tank layout and unresolved storage bounds](lakeside-tank-layout.md) and
  measured delivery before relying on it.
- The [hardware checklist](hardware-bring-up.md) governs input loading,
  protection, wire identity, breaker restoration, real SMS delivery and
  commissioning.

## Recorded Problem Clues

The LOG service details associate components with **observed discrepancies**,
not diagnosed failed parts. The existing alarm qualification and clearing rules
are unchanged. Use the separate [input schedules](#source-drawings-and-implementation)
for channel meanings and the native drawings for exact component identities
and connections. The [shared diagnostic renderer](../../core/sms_text.py) owns
the small station-specific component-name dictionaries; its saved observations,
not the current panel state or simulator faults, select the clues when LOG is
requested. Lakeside's drawn float references are not unique: use their equipment
names, not an invented F-number. Sand Filter uses F1–F5.

| Qualified observation | Useful checks supported by that evidence |
| --- | --- |
| Lakeside permission absent with IN6 present | Check actual level, Redundant Off float, IR4 and R1 bypass supply. IN7 independently reports whether the common alarm bus is active; a quiet bus cannot rule out an abnormal RO state or alarm-path fault. The R1 6–8 path may remove IR1/IR4 supply and suppress new High Water evidence; a valid active IR1 High Water output instead points away from an open R1 alone and toward the RO/IR4 path or a sensing discrepancy. IN8 describes permission, not an independent RO float position. |
| Lakeside common alarm with permission available | Check actual level, RO float/IR4 and R4 alarm path; R3, the old R2 feed and common alarm wiring are also candidates. IN7 cannot identify the energized branch, latched lamp, horn state or a failed relay. The old R2 feed is not field-confirmed inactive. |
| Sand Filter expected permission absent | IN2 must be present. An active High Water input (F1) should energize R2 and bypass R1, so check R2 and that supply path first. With High Water inactive and Redundant Off active (F5), check R2's low-level feed and R1. A genuinely low F5 signal without High Water is normal cutoff, not a separate missing-permission failure. |
| High Water warning; qualified extra pumping/Lag | Check actual level, incoming load, both pumps and discharge path; if high, also the named High Water float (IR1 at Lakeside, F1 at Sand Filter). Persistent Lag points to the Lag/Stop sensing path (IR2/IR3 at Lakeside, F2/F4 and TR1/TR2 timing at Sand Filter). The observations do not distinguish heavy usage, impaired discharge, pump failure or erroneous sensing. Optional K3 trip voltage is recorded as voltage only, never verified breaker position. |
| Control-power input absent | Check the sensed controller supply (Lakeside IN6 and 5 A fuse; Sand Filter IN2 and U1 Relays Breaker) and sensing connections. An absent voltage reading does not establish which part lost power. A dead monitor cannot originate an outage message. |
| Unexpected or missing pump current | Compare the **observed** S1/S2 requests with possible motor-current combinations and recorded switch modes. Name one pump's selector and Contactor1/2 path only when the required or unexpected output is identifiable; otherwise include both paths. The alternating relay is a candidate where supplied, but its actual position is not measured. Include the motor protection, motor and corresponding current switch. Current cannot establish rotation or delivery. |
| Contradictory float-related signals | When observable, compare High Water with permission/Redundant Off, High Water with Lag, Lag with the Lead latch, and (Sand Filter) High Water with Stop-chain supply. Check actual level and only the implicated sensing paths: Lakeside IR1/IR2/IR3/IR4 with the appropriate named floats (R1 alone cannot account for an active High Water output with no permission); Sand Filter F1/F2/F3/F4/F5 and the applicable R1/R2 permission and R3 latch paths. Inactive gated outputs are unknown, not confirmed dry floats. Independent raw Lakeside Lead/Stop remain unavailable. |
| Sustained Lead or repeated one-pump response | With long held Lead, check actual level/load, drawdown/discharge, Lead/Stop float and latch paths, and associated timing (repeat-cycle timer and, for observed Sand Filter Lag, TR1/TR2). Repeated response from just one pump under both recorded AUTO modes instead narrows checks to the other pump's selector, contactor, motor supply, current switch and alternating relay. Neither observation identifies a failed motor. |
| Excessive indicated runtime | Identify the indicated pump, observed elapsed time and request states at detection. Check the relevant pump selector, contactor, alternator and request timing path. The elapsed lower bound is an indicated run, not measured shaft rotation or hydraulic runtime. |
| Qualified maintenance concern (see [current observation criteria](../requirements/requirements.md#observable-conflicts-and-stop-anchored-maintenance)) | A substantial partner contribution following primary calls to the named pump indicates inefficient drawdown, not which part failed. Check that pump, its motor protection/control path (Lakeside CB1/CB2 and control box; Sand Filter U2/U3 and MS1/MS2), contactor, discharge path and Lead/Stop sensing. |
| Sand Filter Redundant Off low-level signal | With control power, check actual level and F5; R1 is the associated low-level protection. High Water may intentionally override low-level automatic cutoff through R2. Do not assume a defective float simply from a low-level signal. |

A float stuck in a plausible position, a motor drawing current without turning, a restriction in piping, an unobserved selector
mis-setting, or an error in the incoming input signal can share the same
observations as other conditions. The current switches replace the contactor taps without adding channels. Do not interpret these
clues as evidence authorizing a live electrical check or a change to the panel,
a trip command or the float circuit. Follow the existing equipment service and
commissioning procedures.

## Pump response and diagnostic limits

Compare measured requests with the two branch-current inputs after the response
grace. If both pumps are AUTO and one is called but neither draws current, the
selected pump is unknown. When both are called and only one draws current,
the missing path is identifiable. With one pump recorded OFF and a sole S1 call,
the other is expected under the correct-alternator assumption. Current without
a request is a distinct symptom. Check manual selection, the control circuit
and sensing before drawing conclusions. A tripped motor protector and an open
sensor path can look identical. On site the contactor-fed lights and meters
can help separate the possibilities.

## Lakeside Pickoff Reduction — Owner Decision and Analysis

**Retain all ten inputs and IN.COM1.** Follow the
[approved worklist](fieldwork/lakeside-monitor-wiring-worklist.md#pickoff-schedule)
and [requirements](../requirements/requirements.md#measured-controller-requests--approved-implementation).
IN7 detects alarms that permission alone can miss. The approved
[permission warning](../requirements/requirements.md#lakeside-permission-and-independent-alarm-bus--november-30-2026)
covers the converse fault. K3 sensing on IN9 still needs field checks.

The earlier comparison used auxiliary contacts for pump response. The selected
[CS1 and CS2 switches](panel-monitor-interconnect.md#pump-current-interface)
sense motor current. Keep these separate from the contactor-fed panel meters.

### Cost and benefit by pickoff

Costs below describe wiring risks and lost information. The
[panel photos](references/lakeside-panel/README.md) show the DAX equipment
and separate meter/alarm enclosure. Confirm access and terminal capacity on
site. An electrically equivalent point still needs field approval.

| Retained input | What would be lost | Installation constraint |
| --- | --- | --- |
| IN0 High Water | Immediate stop-use warning, duration, falling-water update, reminders and qualified recovery. Neither the common alarm nor IN9 establishes High Water. | Preserve the alarm/interlock path at a qualified non-IS node. |
| IN1 S2 / untimed Lag | Early warning (10 and 20 minutes), STATUS elevation, two-request ambiguity, float conflicts, long-demand and recovery evidence. Pump operation cannot establish Lag. | Protect the relay, alternator and door-indicator circuit. |
| IN2 IR3 held demand | Distinguishes timer rest from completed drawdown. Supports the 24-hour concern, Stop-based maintenance, falling-water evidence and recovery. | Protect latch and timer supply. Never tap raw Lead or Stop. |
| IN3 timed S1 | Five-second mismatch detection, alternator and recorded switch checks, timed response and primary-dose maintenance. | Access is limited at the timer and alternator. |
| IN4 and IN5 | Separate Pump 1 and Pump 2 response, last run, starts, runtime, missing, unexpected or sustained current, alternating repeats, maintenance and recovery. Without both, the unmeasured alternator position leaves a blind spot. | Qualify each current switch. Current alone cannot establish rotation or flow. |
| IN6 fused control power | A powered monitor can distinguish loss of control power from idle. IN8 alone cannot qualify supply, float state or recovery. | Preserve the control feed. |
| IN7 common alarm | Low-level and independent bus faults, count and duration, STATUS and STATUS DETAILS, and a residual alarm after High Water. | Sense before silence. DT1 is a drawing identifier only. Actual routing determines the space needed. |
| IN8 pumping permission | Distinguishes powered inhibition from idle. Supports Lag, float sequence, expected response and Stop-based recovery even with a silent alarm. | Protect IR4 NC and the common feed. Its NO and NC paths can fail independently. |
| IN9 K3 switched voltage | Separate shutoff text and slower High Water reminders when qualified. The initial High Water alert and urgent fallback remain independent. Voltage cannot confirm breaker position, water flow or restoration. | Verify K3/CB4 protection and terminal capacity before use. |
| IN.COM1 | Common reference for wet AC sensing. It is separate from the ten signals. | Verify the protected non-IS common. Never substitute DC return or protective earth. |

The [input schema](../../core/panel_inputs.py), [input mapping](../../core/setup_status.py),
[panel observer](../../core/panel_logic.py), [pumping watches](../../core/pumping_watch.py),
[monitoring engine](../../core/monitoring_engine.py), [homeowner status](../../core/homeowner_status.py)
and [reminder policy](../../core/alarm_reminders.py) support these conclusions.
The current code requires every IN0–IN8 logical signal as a Boolean. Directly
omitting any one invalidates the whole sample; an unwired wet input falsely
reported as Off could be accepted as a normal reading. A reduced channel set
requires a deliberate release mapping/schema and eliminated-feature handling,
not disconnection or constant replacement. IN9 is the exception: absence of
trip voltage evidence is handled without assuming the trip succeeded.

### Why IN7 is the strongest elimination candidate, and what is genuinely lost

High Water and a low-level cutoff normally explain the common alarm if
the old remote source is inactive. The abandoned Sand Filter cable does
not establish that Lakeside R2 is inactive. Verify it on site. IN7 observes
the live bus before silence. The latched red lamps and horn can differ.
Neither R4’s NC and NO paths nor the two IR4 contacts guarantee complementary
readings. See the [panel alarm decision](../decisions/decisions.md#consolidated-wording-and-panel-alarm--november-13-2026).

Illustrative comparison of the tracked, KiCad-bound
[Lakeside relay analysis](service-drawings/lakeside-relay-analysis.json):
across 10 scenario/selected-lead cases, 924 labeled snapshots (66 healthy
circuit snapshots, including demand, intentional low-level cutoff and power-loss
states) yielded 25 distinct IN0–IN8 patterns. The expression `IN0 or (IN6 and
not IN8)` matched IN7 on all 66 healthy circuit snapshots, but differed on 248
fault snapshots: 60 with a live alarm while power/permission were present and
High Water absent, and 188 with powered but missing permission and a quiet
alarm bus. These are deterministic modeled comparison cases, **not field failure
frequencies**. The 60 alarm-only cases came from independent IR4 contact faults;
the 188 silent permission cases included IR4 independent contacts and R1 bypass
plug faults. In the four modeled IR4 NC-held-closed, low-level cases, permission
remained on while the independent low-level alarm was active; in two manual
scenes a pump contactor remained active. Losing IN7 would remove that warning,
including a potential loss of low-water protection. The monitor cannot prove
dry running, and these are possible electrical faults rather than measured site
incidents. The study did not exhaust R2, arbitrary alarm relay failures,
motor or hydraulic faults, or K3. Never substitute the expression for IN7.

An earlier offline replay with valid idle inputs, control power on and both
IN7 and IN8 off produced “Septic readings look normal.” Water condition
was unavailable. IN7 on gave a panel warning, missing power gave a power
warning, and S1 without contactor response produced a mismatch after the
grace interval. Timer rest did not. No actual texts were sent. The observer
computed `auto_supply_failed` but only Sand Filter evaluated the
`automatic_supply_failure` alarm. Both stations now evaluate it.

The rejected proposal would have represented missing IN7 as unknown using
the [existing signal masks](inter-monitor-protocol.md). Permission alone
cannot identify a low tank, faulty relay, NO contact state, live alarm or
residual alarm. Historical counts cannot replace live measurements. The
warning keeps High Water priority and existing restrictions through
qualified recovery.

### Alternatives and risk reduction

- Dropping IN7 would save one branch (nine signals plus common with IN9),
  without changing the module or cable. That saving did not justify losing
  independent alarm evidence.
- Also dropping IN3 leaves eight signals plus common with IN9, seven without
  it. Water warnings, last-run checks, prolonged demand, long runs and general
  single-pump trends could remain. Timer rest and an unanswered request would
  look alike. A failed start could go undetected until Lag or High Water.
  Neither the timer setting nor the contactors can supply the missing S1.
- Removing IN7 and IN8 together loses both permission and low-alarm evidence.
  Losing IN6 confuses outages with standby. Losing IN2 weakens recovery even
  more than losing IN3. A water-only system cannot check individual responses.
- Review equivalent terminals, door indicators, the separate alarm enclosure
  and approved distribution points to reduce wiring disturbance. Retain
  independent protection. Never assume a socket accepts two wires or connect
  to the intrinsically safe side.

Use the [commissioning checklist](hardware-bring-up.md) for R2, IR4, R1,
non-IS terminations and K3 protection. A future reduction would need explicit
owner acceptance of lost capabilities and release checks on matching normal,
demand, failed-response, outage, independent-alarm, low-cutoff and recovery
traces. Check old and new peers, IDs, STATUS, reporting, restrictions,
documentation and setup together. This review approves no wiring or live work.
