# Panel Model and Observation Review

November 16, 2026. Source analysis and software verification; **not hardware acceptance**.
The model includes the separate Lakeside alarm enclosure and applies provisional
Stop-priority to contradictory Warrick Lead/Stop inputs.

## Electrical Authority

The [Lakeside controller](lakeside-schematic/lakeside-controller.kicad_sch)
includes the alarm enclosure. It and the
[installed Sand Filter controller](sandfilter-schematic/sandfilter-controller.kicad_sch)
are the electrical references.

| Circuit | Lakeside | Sand Filter controller |
| --- | --- | --- |
| Float interface | Warrick 27A1E0 intrinsically safe; monitor must not touch its sensing side | Nominal 120 VAC NO float circuits |
| Lead latch | Starts at Lead; remains after Lead falls; resets below Stop | Stop-supplied holding circuit bypasses Lead only |
| Contradictory Lead UP / Stop DOWN | **Provisional Stop-priority**, pending bench test | Stop-priority follows the drawn series Stop supply |
| Common permission | Redundant Off permissive, downstream of the R1 passive bridge 6–8 | Redundant Off OR High Water; Stop then gates automatic paths |
| Primary timer | ON-first profile in the Lakeside schematic | ON-first profile in the Sand Filter schematic |
| Power interruption | De-energizes timer/latch and contactors | De-energizes primary, Lag-delay and one-shot timers and contactors |
| Additional request | Lag directly supplies S2 when the sensing return through Stop is available; independent of the primary timer | Stop-supplied Lag, only through primary timer OFF/NC path; 1,620 sec delay then 240 sec shot |
| Lag without Lead latch | Can run one pump immediately | Can trigger its delayed shot with the unpowered primary timer resting NC |
| Alternator | S1 falling edge changes the selected pump; S2 complementary output | Same; later S2 can select the pump used by the preceding S1 |
| AUTO / OFF / MAN | MAN bypasses normal demand but retains common low-water permission | MAN bypasses automatic float permission |
| Two contactors | S1 and S2 can overlap | Automatic S1/S2 do not normally overlap; MAN can energize both |
| Pump indication | Branch current above threshold, no proof of flow | Same |
| Audible alarm | Separate enclosure, with Silence and latched warning lamps | **No audible alarm** |

The Lakeside common alarm pickoff follows raw initiating relays. Individual High
and Low lamps latch separately until Reset after the initiating condition ends.
Silence holds while the common alarm bus is active, then rearms on its loss.
Power loss releases those relay holding circuits. The disconnected historical
Sand Filter lamp path must not represent current inter-monitor messages.

Manufacturer normal-operation references: [Gems differential relay configuration](https://www.gemssensors.com/knowledge/technical-documentation/warrick-series-27-part-number-configuration),
[Macromatic unequal ON/OFF functions](https://macromatic.com/support/knowledge-base-articles/time-delay-relay-functions-w-different-on-off-times-2/),
and [Littelfuse relay reference](https://www.littelfuse.com/assetdocs/protection-relays-catalog-overview?assetguid=60c1b049-3b57-4377-b3c6-6c46839923f3).
The documented normal differential sequence does not establish the contradictory
Warrick input priority; its approval is a modeling assumption, not manufacturer confirmation.

## What the Monitor Can Observe

Both panels provide actual S1/S2 requests, Lead-latch output, control power and
motor-current indications. Lakeside also supplies High Water, common alarm and
permissive. Sand Filter supplies High Water, Redundant Off, Stop supply, untimed
Lag and its permissive. See the current [requirements](../requirements/requirements.md) and
[input schema](../../core/panel_inputs.py).
No raw Lakeside Lead/Stop/Lag inputs are introduced.

Sequence checking has three outcomes: a supplied conflict, supplied agreement, or
unknown because power/upstream supply masks signals. Unknown cannot clear a
confirmed concern. A clear message describes observed panel agreement, not proof
that physical floats are repaired. Each conflict records the actual higher/lower
signal pair rather than always naming High Water and Lag.

A stuck float can agree with every observed output. Sand Filter Stop can
mask both Lead and Lag. Follow the [observation rules](../requirements/requirements.md#complete-observed-tree-and-circuit-display-boundary)
even when the simulator knows the actual level and every held contact.
The monitor visitor page omits the diagram. A replacement field wiring
test remains [pending](../../../TODO.md#fieldwork-and-hardware-acceptance).

## Long-Term Pump Advisory

The shared Stop-anchored watch uses only supplied controller observations. It arms
below Stop, then accumulates time with current detected on each motor circuit through a complete latched
pumping episode, including every timed interval. Full exclusive S1 calls are the
primary opportunities. Exclusive indication immediately before qualified Stop
release identifies the finisher; an ordinary timer rest does not.

The [maintenance requirement](../requirements/requirements.md#observable-conflicts-and-stop-anchored-maintenance)
sets the fixed thresholds and the shared minimum-week consistent-evidence rule.
An advisory identifies a pump that may not contribute effective discharge,
whether from a mechanical failure or a leak in its discharge piping. Long
combined runtime alone cannot distinguish high demand from deficient pumping.
Clearing requires new
evidence of useful contribution: two efficient drawdowns with the named pump
energized and insufficient partner operating time to reasonably account for the
water removed alone. This depends on estimated hydraulic characteristics and is
not measured flow or proof of a particular mechanical fault. Declared OFF
acknowledges the maintenance concern rather than proving repair.

The all-season model trials use installed storage, seasonal visits, unequal
healthy pumps and 90–100% effective discharge losses. A failed pump or a serious
leak in its pump-to-discharge piping can produce very little or no useful effluent
transfer under the site's head pressure; this is the field basis for the severe
loss simulations, not a guarantee that every leak behaves that way. Prioritize
realistic [seasonal summer load](virtual-physical-system.md), with other seasons
as cross-checks. The recorded 111 primary trials and four related winter
extensions remain regression inputs. The conservative rule detected 21 of 39
Lakeside and 23 of 39 Sand Filter faults during the primary fault windows, and
identified two additional real faults on a drawdown that completed after the
simulated repair. No healthy-station advisory, wrong-pump identification or
premature clearance occurred in the recorded trials. The short winter extensions
no longer establish enough evidence. Four independent 56-day fixed-occupancy
regressions include three nominal four-home cases and one with guest families
continuously present. All remained free of maintenance advisories, including
when the healthy lift station exceeded the long-drawdown threshold.
This intentionally trades detection speed and sensitivity for confidence,
consistent with the owner's report of successful one-pump summer operation. Low demand or
intermittent useful contribution can prevent qualification. Urgent sustained-demand
and high-water warnings retain their independent criteria. Independent field
validation remains necessary. No learned baseline or additional sensors are used.

The [outlet-blockage matrix](../development.md#pump-maintenance-regression)
extends this evaluation using the simulator's actual fractional-capacity hydraulic
solver and the stricter minimum-week observer. Each of 250 independent 84-day
cases uses seven healthy days, 49 days in the selected condition and 28 days
after restoring its starting capacity (seasonal summer or continuous four
homes, household seed 42). The primary 150 cases compare matched and opposite
±5% head offsets. Because the default Sand Filter pump curve is capped at 30
gpm even at both head extremes, the additional 100 stress cases also reduce the
initially weaker pump's flow capacity by 20% at each station. This is a
sensitivity assumption, not a manufacturer's tolerance.

| Additional flow-capacity loss | Lakeside correct advisories (20 cases) | Sand Filter correct advisories (20 cases) |
| --- | ---: | ---: |
| 10% | 0 | 0 |
| 30% | 0 | 0 |
| 50% | 4 | 0 |
| 70% | 11 | 2 |
| 90% | 20 | 20 |
| 100% | 18 | 20 |

The ten healthy controls (both stations) produced no maintenance advisory,
sustained Lag threshold crossing or High Water. All 95 maintenance advisories
identified the affected pump, with no premature clearance or new advisory
after restoration; all cleared within about 0.65–11 days of restoration. All 78 detected
90–100% losses qualified within 7.1–40.9 days. Lakeside crossed its first
continuous-Lag threshold in 8 of 20 50% cases and every 70–100% case. No Sand
Filter case crossed its 30-minute first-stage threshold. All ten continuous
four-home 100% Lakeside cases reached modeled High Water and tripped the
modeled well interlock; none overflowed. The two missed pump-specific advisories
were complete blockages of the initially stronger pump with the 20%-reduced
backup. A representative replay produced only two qualified drawdowns and one
long one during impairment; High Water occurred about 18.8 days after blockage
and the trip suppressed further household inflow. Urgent water-level and
persistent-demand observations remained available, but did not establish which
pump failed.

Sensitivity is not monotone: a seasonal replay with the initially weaker
Lakeside pump additionally restricted by 50% qualified at 47.7 days. The same
case at 70% reached eight consistent drawdowns but only one long drawdown
before an opposite finisher reset that streak. This is a limitation of
conservative attribution, not measured flow. These controller-pickoff
observations and threshold crossings are not verified message delivery or
physical acceptance. The tests do not justify a new warning threshold or
claim of detecting partial blockages. Retain the independent urgent-water
rules and verify actual installed hydraulic performance before using model
results as field evidence.

This advisory is nonrestricting and has no daily reminder. STATUS and opted-in
weekly updates retain it. Qualification records are fixed-size RAM; interruptions,
inspection and mode changes discard evidence. A persisted unresolved warning is
not cleared merely by reboot.

## Acceptance Holds

Do not claim 100% physical equivalence. Bench-check Warrick contradictory inputs,
real relay/timer tolerances and alternator startup selection after power loss.
Verify installed float elevations/differentials and relay settings, conductor
mapping, input voltage/loading/leakage, MAN/low-water behavior, lamp holding and
Silence/Reset with actual hardware. Hydraulic geometry/flow remains an approximate
gross-behavior model. Software regression tests establish the stated model rules,
not those unmeasured field facts.

## Display and Weekly-Summary Follow-Up

Check each observable pair independently. Partial agreement cannot clear
a conflict. In the simulator the physical tree still shows held contacts
without power. Lamps and alarms follow powered circuit outputs.

Weekly updates include outstanding service and health concerns from both
stations even when water use is unrestricted. Use existing warning and
recovery state to avoid falsely reporting normal operation.

## Controller Netlist and Model Checks

The Sand Filter drawing shows distinct P1/P2 coil inputs, Lead and Lag
requests, pre-Stop and post-Stop automatic supply, and control and motor
breaker outputs. Trace proposed pickoffs in the
[pickoff schedule](fieldwork/mountainside-monitor-wiring-worklist.md#pickoff-schedule).
The Lakeside drawing separates the screw-terminal stubs and shows their
shared feed on the supply side. The [KiCad portability checks](kicad-portability.md)
cover net membership and electrical-rule diagnostics. Field acceptance is in the
[hardware checklist](hardware-bring-up.md).

The current Sand Filter model binds proposed taps IN0–IN10 and control return IN.COM1
to native pin groups, including both transferred contacts in the timer path.
It cross-checks IN2 against U1, IN3 and IN8 against opposite sides of F4, IN4
against R3 and timer supply, IN5 against the Lag float and the timer's NC pole,
and IN9/IN10 against the two alternator inputs. IN6/IN7 observe the separate current switches. Manual starter auxiliary terminal 14 is open in the drawing.
A starter can interrupt its load while the contactor auxiliary indication
remains energized. In that case the affected motor-current input goes low. Normal Sand Filter pickoffs are compared directly with the
simulator across independent sequence expectations.

The Lakeside proposed signals trace to IR1/IR2/IR3 outputs, timer S1,
the two current switches, fused control power, the common horn feed, and
IR4 NC permission. No analysis result depends on an IS-side monitor tap.
Both models inhibit Lag when Stop opens the shared sensing return. The Warrick Series 27 single-level sensing requires an H/L-to-G path. Abnormal simultaneous float states remain subject to a qualified panel check.
Alternator cold-start selection and locked-selector Lag routing remain
conditional at both panels. The existing alarm latching verification and
float elevation/monitor commissioning checks remain applicable.

The [electrical instruction requirements](../requirements/electrical-instruction-and-failure-analysis.md)
link the executable trace, illustration and regression commands. These reviews
concern the native drawings and documented settings. Treat relay behavior under
undocumented internal failure mechanisms and site hydraulic outcomes as open.

The Lakeside R1 socket holds a passive jumper plug with bridges
1–3 and 6–8. The remaining pins have no internal connection. The analyzer
reads the bridge pairs from the native symbol fields and applies both links
as passive contacts. The simulator can model the module missing or either
bridge open. Loss of 6–8 leaves fused control power available and masks new
High Water and pumping demand. Held alarm lamps use
an independent holding supply. The 1–3 bridge has no downstream load shown.
