# Lakeside independent reference cases

[Fixture requirements](appliance-requirements.md#verification-independence) · [Design assessment](feasibility.md) · [Bench procedure](../pcb/assembly-and-test.md)

These are hand-derived expectations for the Lakeside fixture. Use them to
challenge the desktop model, schematic solver, Pico and monitor separately.
No result here establishes a field measurement or a successful bench test.
Use only the [supervised procedure](../pcb/assembly-and-test.md#connect-the-bench-das-last)
for physical testing. These tables are simulation inputs and expected readings.
They do not authorize forcing outputs or connecting to a station.

## Evidence and scope

The saved [Lakeside DAX-2 drawing, revision 1H](../../docs/engineering/lakeside-schematic/lakeside-controller.kicad_sch)
defines the pickoffs. The [K.9 fixture drawing](../pcb/das-fixture.kicad_sch)
defines the separate output paths. Keep these source fingerprints with the
cases. On a change, review the affected paths and cases before accepting a
new reference. Never regenerate expected answers from a candidate package.

| Drawing | SHA-256 of saved source |
| --- | --- |
| Lakeside 1H | `2a5b4f6c0855f1e9e6f49c36f38c6b6280735c9d6c9a0b667b700a7763432a84` |
| Fixture K.9 | `799173b34c51f683f575aa2b6a69ad427b34f0302137f8bb1ebc9ba6e9cfc49f` |

Repeated references and blank pin numbers make the original Lakeside
netlist ambiguous. For connectivity checks use the project's
[temporary copy with distinct pin identities](../../tools/electrical/verify.py)
alongside the original drawing. The check establishes connectivity only.

Trace the non-IS outputs using the [pickoff schedule](../../docs/engineering/fieldwork/lakeside-monitor-wiring-worklist.md#pickoff-schedule)
and [panel sequence](../../docs/engineering/panel-sequence.md). Use the
[float record](../../docs/engineering/lakeside-float-wiring.md) only to interpret
the drawing. Never connect to intrinsic-safety circuits. The following are
the independent reasons for the expected transitions.

- **Permission and alarm.** Fused L1 is upstream of R1. Its 6–8 bridge
  supplies the IR4 common. A wet Redundant Off float opens its sensing
  contact, leaving IR4 NC available. At low level IR4 transfers to the R4
  alarm path. IR1 independently drives R3 on High Water. Both alarm paths
  reach the common bus before horn silence. Latched local lamps are separate.
- **Demand and time.** IR3 uses [Warrick differential drain action](https://www.gemssensors.com/knowledge/technical-documentation/warrick-series-27-part-number-configuration).
  Its NO output supplies timer pins 2 and 3. Pin 1 feeds S1.
  The [Macromatic TR-651 family](https://macromatic.com/support/knowledge-base-articles/time-delay-relay-functions-w-different-on-off-times/)
  starts ON. The drawing specifies 4.5 minutes ON in a 60-minute period.
  That gives 270 seconds ON, then 3,330 seconds OFF while demand holds.
- **Selection.** IR2 feeds S2 directly. In ALTERNATE, the
  [Littelfuse ARP duplex relay](https://www.littelfuse.com/assetdocs/protection-relays-and-controls-catalogs?assetguid=7b8ba417-8d64-4771-8254-4782f1329426#page=175)
  changes selection when S1 opens under continuous supply. Both requests
  energize both outputs. S2 alone uses the complementary path per the
  [reviewed panel model](../../docs/engineering/panel-fidelity-review.md).
  A selects Pump 1 for S1 and B selects Pump 2.
- **Observation.** CS1 and CS2 switch fused L1 to separate inputs when
  branch current exceeds the [current switch setpoint](https://cdn.automationdirect.com/static/manuals/acuampinserts/acsn100_installation.pdf).
  The contactor lamps, motor current and delivered water can disagree.

### Reading the tables

A three-digit hexadecimal word gives the low twelve DAS inputs. Bit 0 is
IN0. One means asserted. All omitted inputs are low. Read the numbered
terminals independently of the monitor's decoded labels.

| IN | Assertion | Bit value | IN | Assertion | Bit value |
| --- | --- | --- | --- | --- | --- |
| 0 | IR1 High Water | 001 | 1 | IR2 Lag / S2 | 002 |
| 2 | IR3 held demand | 004 | 3 | Timer output S1 | 008 |
| 4 | CS1 current | 010 | 5 | CS2 current | 020 |
| 6 | Fused control L1 | 040 | 7 | Common alarm bus | 080 |
| 8 | IR4 NC permission | 100 | 9–11 | Held low in the nine-input profile | — |

The tables below use the nine-input words for the Lakeside role on the Pico
and the current native decoder. A zero on unused IN9 says nothing about
the well. Apply the commissioned case below on the workstation.

For example, an A dose has IN2, IN3, IN4, IN6 and IN8 high. Adding
004 + 008 + 010 + 040 + 100 in hexadecimal gives **15C**. Independently
trace GP4 through U3 channel 5, K5 and J3.2 to IN4. GP5 goes through
U3 channel 6, K6 and J3.3 to IN5. Check every path with the
[channel map](../pcb/assembly-and-test.md#channel-map).
K3 on the fixture is a different component from K3 on the station drawing.

### Commissioned workstation input

Trace K3 terminal 5 to WELL_SHUNT_TRIP and IN9. On K.9 this is GP9,
U4 channel 4, K10 and J2.2. With control power and the R1 feed present,
High Water energizes K3. When CB4 supplies the closed contact, add **200**
hexadecimal to the nine-input word. This is the trip command. There is
no measurement of breaker position or water service. IN10 and IN11 stay low.

| Controlled workstation case | Expected words in order |
| --- | --- |
| L04 during a dose, High Water rises, horn silenced, High Water drops | 17E → 3FF → 3FF → 17E |
| Same High Water, CB4 opens and returns | 3FF → 1FF → 3FF |
| L11 outage and restoration with all floats wet | 3FF → 000 → 3FF |
| L12 High Water alone in standby, then clear | 140 → 3C1 → 140 |

Check the separate fresh water notice on each observed assertion. With
High Water and trip voltage continuously confirmed, check the four-hour
unchanged reminder. Open CB4 while High Water remains. The STOP restriction
must remain in force and the urgent reminder rule must resume. See the
[monitor requirements](../../docs/requirements/requirements.md#water-level-warnings-and-recovery).
Test unmeasured voltage separately from a measured inactive signal.
The [automatic reset](appliance-requirements.md#faults-and-recovery) is a
fixture convention.

## Test conditions

Start each case independently with healthy supplies, installed R1, both
selectors AUTO, alternator in ALTERNATE, no active alarm and a known first
selection A unless specified. Standby has Redundant Off wet and the four
higher floats dry. A **call** closes Stop, then Lead. Leave Stop wet until
explicitly released. Change only the stated condition. A new row within a
sequence retains prior state. Branches and table alternatives start fresh.

Use controlled contact histories to test logic without depending on the
hydraulic solver. The short contact intervals in these development cases
do not predict water travel times or require new operator controls.
Run the fixed-flow calculation separately. Times are elapsed
seconds. At a stated edge the new logical state applies. Check just before
and after it. At hardware level compare settled states and record actual
transition times, including sampling delay. A missed short state is
unobserved. Do not use monitor alarm grace as a relay timing tolerance.

## L01 · Normal drawdown from either starting pump

Use this independent arithmetic check with no inflow, constant discharge
of 27 US gallons per minute while running and 35 gallons per inch.
These are controlled examples based on [model estimates](../../docs/engineering/virtual-physical-system.md#hydraulics-and-controls)
and [tank assumptions](../../docs/engineering/tank-reference.json). The normal
variable-flow model need not reproduce these exact times.

Lead closes at 44 in (111.8 cm). Stop releases at 38 − 3 = 35 in (88.9 cm). Removing
9 × 35 = 315 gallons takes 700 seconds of pumping at 0.45 gallons per
second. Two full doses remove 243 gallons. The remaining 72 gallons take
160 seconds. Two rests add 6,660 seconds to the elapsed drawdown.

| Elapsed time | Event or interval | A first | B first |
| --- | --- | --- | --- |
| Before 0 | Standby, then Stop closes alone | 140 | 140 |
| 0 | Lead closes, first dose | 15C | 16C |
| About 233.3 to just before 270 | Lead opens at 41 in (104.1 cm). Stop holds IR3 | 15C | 16C |
| 270 to just before 3,600 | S1 opens. Demand survives the rest | 144 | 144 |
| 3,600 to just before 3,870 | Second dose on opposite motor | 16C | 15C |
| 3,870 to just before 7,200 | Second rest | 144 | 144 |
| 7,200 to just before 7,360 | Third dose on original motor | 15C | 16C |
| 7,360 | Stop releases during ON. Timer loses power immediately | 140 | 140 |
| Next call | Fresh ON interval on the opposite motor | 16C | 15C |

For A first expect two Pump 1 starts and 430 seconds of current, one
Pump 2 start and 270 seconds. Reverse the totals for B first. The two rest
intervals must contribute no motor time or exercise refill. These totals
assume exact capture of the edges.

## L02 · Stop during rest and demand returning

Start an A call. At 270 expect 144. Open Lead at 300, then Stop at 330.
Expect 144 then 140. Close Stop at 400 and expect 140. Close Lead at 410
and expect **16C immediately**, then 144 at 680 with Stop still wet.
A rest must neither survive loss of timer power nor advance selection twice.

## L03 · Untimed Lag across a timer edge

| Seconds | Contact event | A first | B first |
| --- | --- | --- | --- |
| 0 | Call | 15C | 16C |
| 240 | Lag closes during dose | 17E | 17E |
| 270 | S1 opens while Lag remains wet | 156 | 166 |
| 300 | Lag opens | 144 | 144 |
| 360 | Lag closes again during rest | 156 | 166 |
| 420 | Lag opens | 144 | 144 |
| 3,600 | Next S1 with no Lag | 16C | 15C |

At 270, A first becomes B selected, so S2 alone still drives Pump 1.
Opening S2 must release the current without advancing selection. For a
separate prolonged Lag case, start during rest and keep Lag wet for 1,210
seconds with no High Water. Hold the corresponding S2-only word throughout.

## L04 · High Water and falling water

During an A dose with Lag wet, expect **17E**. Raise High Water and
expect **1FF**. IN0 and IN7 rise together after relay settling. Silence
the horn in the model and expect **1FF** again. Drop High Water before
the dose ends and expect **17E**, even if the local lamp stays latched.
Drop Lag, then Lead, then Stop. Expect **15C → 15C → 140**.

With the planned interlock modeled and its feed healthy, log the simulated
trip and automatic breaker reset on loss of the trip command. In a separate
held-High run, start with the [modeled 130-gallon reserve](../../docs/engineering/virtual-physical-system.md#lakeside-fresh-water-interlock).
A cumulative household request of 150 gallons can supply only 130 before
reset. Do not add the unmet 20 as a burst. Exercise remains suspended
through abnormal conditions. No switch position is observed by the DAS.

## L05 · Low level, manual operation and permission

From standby select Pump 1 MAN. Expect **150** with no S1 or S2.
Let the level drop below Redundant Off. The NC-on-rise float closes,
IR4 transfers and Pump 1 loses permission. Expect **0C0** with only
IN6 and IN7 high. With MAN retained, rising water restores **150**
when Redundant Off becomes wet. Return to AUTO for **140**.
Repeat with Pump 2 and substitute **160** for 150.

As a separate single fault, hold the Redundant Off contact in its low-level
state at a physically wet standby level. Expect **0C0** until repair,
then **140**. A common alarm does not identify the failed component.

## L06 · R1 and IR4 failures that look alike

Start each trial in standby. Consider an open contact at the named point
only. These are circuit reasoning cases even if a particular part has no
browser control.

| Condition | Standby | After a call | Reason |
| --- | --- | --- | --- |
| Only R1 bridge 1–3 open | 140 | 15C | The drawing shows no outgoing load on socket 3. The 6–8 feed remains intact. |
| R1 bridge 6–8 open or plug absent | 040 | 040 | Fused L1 survives. The IR1 and IR4 commons lose their feed. |
| IR4 NC path alone open | 040 | 040 | Permission disappears without transfer to the low alarm. IR1 still has supply. |

In each of the last two trials, progress to Lag and then High Water
without changing the fault. Lag cannot restore the lost supply. At High
Water the open bridge still gives **040**, while open IR4 NC gives
**0C1** through IR1 and R3. This difference requires an intact alarm path.
Repeat the repair separately in standby. Restoring the missing path returns
**140** without creating a request. Do not infer pump selection after an
interrupted alternator supply.

## L07 · Demand path failures

- **IR3 NO fails open.** Establish an A call with the fault present.
  Expect **140** despite wet Stop and Lead. With Stop still wet, close Lag
  for **162** from S2 and Pump 2 alone. Release Lag for **140**.
  Restore IR3 NO while Lead and Stop remain wet for **15C**.
- **Timer fails to close 3–1.** Start an A call with the output held open.
  Expect **144** immediately, including at 60 seconds. Restore the contact
  at 60 with the timing mechanism still in ON. Expect **15C** until the
  original 270-second boundary, then **144**. A single 144 snapshot could
  equally describe a healthy rest.
- **Timer contact stuck closed.** With Lag dry, maintain a call past
  270 seconds. Expect **15C** at 271. Open Lead, then Stop. Loss of the
  contact feed clears S1 and the motor, giving **140** despite the weld.

## L08 · Three different causes of poor pumping

Start each trial at Lead with Pump 1 selected. Use L01's controlled flow,
no inflow and a 60-second observation interval. Keep the selector AUTO and
contactor energized. In the failed-start case assume an open motor circuit
downstream of the contactor. Model a blocked pump that still draws current.

| Trial | Word during call | Actual simulated current | Gallons removed in 60 s |
| --- | --- | --- | ---: |
| Healthy | 15C | Pump 1 | 27 |
| Motor fails to start | 14C | None | 0 |
| No delivery | 15C | Pump 1 | 0 |
| CS1 output stuck open | 14C | Pump 1 | 27 |

With Pump 2 selected, substitute CS2, Pump 2 and **16C** for 15C.
The missing-current word stays **14C**. A healthy pump and a blocked
pump can give identical electrical evidence. A missed start and a failed
current switch can also look identical. Check volume independently.

Repair each fault at 60 seconds while S1 remains active. Both 14C cases
regain the selected current indication. Restoring delivery alone adds no
current edge. At 120 seconds the failed-start and blocked cases have
removed 27 gallons each. The healthy and failed-switch cases have removed
54 each. Never reset the tank on repair.

## L09 · False current and feedback loss

In standby, a stuck-closed CS1 output gives **150** with zero flow and
a dark contactor lamp. Compare L05, where the same word represents
actual MAN operation. Repair gives **140**. Repeat for CS2 with **160**.
In a separate trial retain the stuck contact and remove simulated station
power. The lost L1 feed must also clear the false current indication.
Expect **000**, then the same false indication after power returns.
A stuck raw DAS bit would be a different fault.

## L10 · Selector OFF and failed alternation

- During an A dose with both switches AUTO and no Lag, tap B, A, then B.
  Expect **15C → 16C → 15C → 16C** on consecutive readings. Move Pump 2
  from AUTO to OFF to MAN for **14C → 16C**. With Pump 2 still in MAN,
  move Pump 1 to MAN and directly to OFF for **17C → 16C**. The original
  timer keeps counting. Check the [direct moves](../tests/test_selectors.py)
  and [manual override trial](experiments.md#move-the-panel-switches) separately.
- Start with Pump 1 deliberately OFF, Pump 2 AUTO and the selector locked
  B under the [approved operating assumption](../../docs/requirements/requirements.md#alternator-and-pump-switch-operating-assumption).
  With no Lag, two successive complete timed calls give **16C → 144 →
  16C**. Reverse the setup for **15C → 144 → 15C**. These are initial
  equipment settings. No second injected fault is needed.
- With both AUTO, fail the alternator so it stays on A. Keep demand through
  the first rest. At 0, 270 and 3,600 seconds expect **15C → 144 → 15C**.
  Compare L01. A repeated motor alone cannot distinguish a lock from a
  failure. Restore alternation while S1 is active. The next falling S1
  should advance selection for the following dose.

## L11 · Loss of station power

Keep the fixture, DAS and monitor powered. During an A dose at 60 seconds
remove simulated station power. Expect **15C → 000**. Restore after
30 seconds. Use separate trials with the following contact histories.

| Conditions on restoration | Settled result |
| --- | --- |
| Stop and Lead still wet, Lag dry | **15C or 16C** immediately. The new dose ends 270 seconds after restoration if demand persists. |
| Lead had already opened before the outage, Stop still wet, no new Lead closure | **140**. The unpowered latch forgot the old call. |
| Water reached High Water during a longer interruption, all lower floats wet | **1FF** after restoration. Both pumps are requested. |

For the second trial interrupt 240 seconds into L01's first dose, about
seven seconds after Lead opens.
For the last trial extend the outage as necessary. Continue ordinary inflow
during loss. For example, 2 gallons per minute for 30 seconds adds one
gallon with no discharge. No simulated power event resets fixture history,
elapsed fault time or Wi-Fi. A manual outage of the real monitor is outside
this sequence.

## L12 · Held float and automatic recovery

At standby hold Lead dry. Raise through Stop and Lead for **140**.
At Lag expect **162** with initial A selection. Lower below Lag while
still above Lead for **140**. Let the hold expire or clear it manually.
With Lead now wet, expect **15C**. Repeat with a held-wet Lag contact
while Stop is wet, Lead dry and IR3 reset. Expect **162** even when
the water is below Lag. Repair gives **140**. Neither a natural crossing
nor browser disconnection may clear an active hold.

For a stuck-wet High Water contact in standby expect **1C1** with no
automatic motor demand. Clearing it returns **140**. Record the simulated
well trip and reset. Compare this with the coherent high-water sequence
in L04. Do not use contradictory Lead wet with Stop dry, or Lag sensing
through an open Stop return, to establish definitive device behavior.

## L13 · A failed pump and a false current indication

Use L08's A call and fixed discharge. Start with an open Pump 1 motor
circuit and CS1 stuck closed. Fused L1 still feeds CS1. The monitor sees
**15C** even though the motor draws no current and the tank loses no water.
Keep S1 active for both repairs. Start each trial with both faults present.

| Repair at 60 seconds | Word after first repair | Gallons removed by 120 seconds | Repair at 120 seconds | Final word |
| --- | --- | ---: | --- | --- |
| CS1 | 14C | 0 | Pump 1 | 15C |
| Pump 1 | 15C | 27 | CS1 | 15C |

The first order exposes the failed start. The second restores pumping
without a current indication edge. As a separate trial restore both at
60 seconds. Expect 27 gallons removed by 120 seconds with **15C** throughout.
At 90 seconds the fixture should still list the CS1 fault in the Pump
1-first trial and no faults in the simultaneous repair trial.

## Separate monitor expectations

Compare the following outcomes only after fixing the terminal traces.
Use a healthy standalone monitor with fresh continuous observations and
matching recorded AUTO settings unless otherwise stated. Count time from
the [confirming poll](../../docs/requirements/requirements.md#panel-input-confirmation).
With one poll each second and the first changed reading at second 10,
confirmation occurs at 11. Count IN7 then. An independent bus alarm,
the same float conflict or a powered demand with both switches recorded
OFF must recur at 12 to qualify. A missing response or missing permission
qualifies at 16 if it continues. See [panel qualification](../../docs/requirements/requirements.md#panel-alarm-qualification).
Keep the raw command times above unchanged.
These checks concern detection and
eligibility, independent of actual message transport.

| Cases | Expected interpretation from approved requirements |
| --- | --- |
| L01–L02 | No missed start during an ordinary rest. Count observed motor-current edges and elapsed current time. Never report a raw Stop or Lead contact from IN2 alone. |
| L03 | Brief Lag alone needs no escalation. In the prolonged branch check just before and at 600 and 1,200 seconds for the two Lag stages. Clearing Lag cancels further escalation. |
| L04, L12 | Confirmed High Water requires immediate action even with no Lag. IN7 adds no duplicate High Water warning. Hold STOP while IN1 stays on after IN0 drops. With both off, check the [minimum interval](../../docs/requirements/requirements.md#water-level-warnings-and-recovery) at 299 and 300 seconds, separately from message settling and full recovery. Without qualified IN9, infer no shunt-trip voltage. |
| L05–L06 | With IN6 present and IN8 absent check at 4 and 5 seconds. The supply warning qualifies at 5 even for quiet IN7. After restoration check at 299 and 300 seconds of continuous good supply. High Water keeps priority. |
| L07–L09 | Missing or unexpected current persisting beyond the five-second response grace warrants a discrepancy. With both AUTO and no independent identity evidence, avoid naming a failed pump. Running current alone cannot prove discharge. Timer rest or a returning current bit alone cannot establish repair. |
| L10 | Match OFF declarations for intentional lock trials. No missing-start warning solely from that OFF setting. Two repeated A starts alone do not meet the repeated-single-pump warning criterion. |
| L11 | Confirmed all-low readings indicate absent control power. A missing sample establishes no terminal state. Neither can qualify water recovery. |
| L13 | Only the CS1-first trial exposes a missed response after grace. An unchanged current indication supplies no evidence of another start or of restored flow. |

Use the [measured request rules](../../docs/requirements/requirements.md#measured-controller-requests),
[water-level stages and recovery](../../docs/requirements/requirements.md#water-level-warnings-and-recovery),
[permission and common alarm rules](../../docs/requirements/requirements.md#lakeside-permission-and-independent-alarm-bus--november-30-2026)
and [pump concern rules](../../docs/requirements/requirements.md#qualified-pump-concerns-and-notification-relay).
For L04, keep powered, healthy standby after Stop release. Check that
299 seconds cannot qualify the all-clear and that 300 uninterrupted
seconds can qualify it if all other conditions permit. Repeat with a
reading gap before qualification. Count a fresh five minutes afterward.
Measure the [additional household notification wait](../../docs/requirements/requirements.md#household-notification-timing)
separately. A correct deadline alone does not establish that the advice
was justified by the physical tank level.
Repeat with [High Water returning at the text deadline](../experiments/README.md#recovery-at-the-text-deadline).
Use **144** for held demand and **140** for full clearance in the decoder check.

## How the checks should fail

Use isolated copies for these sensitivity checks. Establish a passing
[workstation baseline](../README.md#what-the-workstation-checks) first. Keep
the reference cases unchanged and require the indicated difference before
crediting a check.

| Single deliberate change | First discriminating evidence |
| --- | --- |
| Swap IN4 and IN5 in monitor decoding only | L01 A still produces raw 15C. A decoded Pump 2 start is wrong. |
| Invert permission in the fixture | L01 standby loses bit 100 before any pump request. |
| Treat 60 minutes as OFF time | L01 still shows 144 at 3,600 instead of the second dose. |
| Release IR3 with Lead | L01 loses demand near 233 seconds, before the first rest. |
| Advance selection on S1 closing instead of opening | L03 gives the wrong S2-only motor after 270 seconds even if the first dose matches. |
| Make both models require the spare R1 bridge | L06 loses permission on the 1–3-only fault despite an intact 6–8 feed. |
| Substitute contactor state for current | L08 shows 15C instead of 14C for Pump 1 failing to start. |
| Count water removal twice in a shared routine | L08 healthy drawdown exceeds 27 gallons in one minute even if both models agree. |

Preserve separate observations of the commanded word, physical output,
raw DAS bit and decoded monitor response during supervised qualification.
A discrepancy at one boundary cannot be resolved by changing both sides
to agree. The [open engineering questions](../../docs/requirements/electrical-instruction-and-failure-analysis.md#engineering-decisions-and-limitations)
include contradictory sensing, alternator startup, locked-selector Lag,
actual float travel, component delays and field terminations. Keep these
outside unconditional pass criteria until independently resolved.
