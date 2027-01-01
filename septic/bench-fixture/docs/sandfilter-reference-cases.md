# Sand Filter independent reference cases

[Fixture requirements](appliance-requirements.md#verification-independence) · [Lakeside cases](lakeside-reference-cases.md) · [Bench procedure](../pcb/assembly-and-test.md)

Use these hand-derived expectations to check a Sand Filter fixture, the
desktop simulator and the monitor separately. Start with the numbered DAS
inputs. Compare the monitor's interpretation only after fixing the input
history. These cases describe a lab model. They establish no field results
and authorize no switching or wiring on an installed panel.

## Evidence and scope

| Saved source | SHA-256 |
| --- | --- |
| [Mountainside Sand Filter controller, December 18, 2026](../../docs/engineering/sandfilter-schematic/sandfilter-controller.kicad_sch) | `6a72aa3369e91c4368cbb665fbfb72709ace5fd3bbb9a36cd5e6bacbd8aaff14` |
| [Fixture K.9](../pcb/das-fixture.kicad_sch) | `799173b34c51f683f575aa2b6a69ad427b34f0302137f8bb1ebc9ba6e9cfc49f` |

A changed source requires a fresh trace before accepting a package.
Reconcile affected terminals, components, settings and cases before
updating either fingerprint. Preserve discrepancies. Never regenerate
expected words from monitor mappings, a solver or a simulated panel.
The [connectivity check](../../tools/electrical/verify.py) uses a disposable
copy to distinguish legacy pins. Connectivity alone cannot prove timing
or device behavior.

### Read the terminals

Each three-digit hexadecimal word represents IN0 through IN11. A set
bit means the corresponding indication is present. IN.COM1 is the
controller drawing's control neutral reference. It contributes no bit.
Trace the [controller pickoffs](../../docs/engineering/fieldwork/mountainside-monitor-wiring-worklist.md#pickoff-schedule)
and the [board channels](../pcb/assembly-and-test.md#channel-map)
separately. The right column names the **fixture** relays and connectors.

| IN | Bit | Drawn controller node and meaning | K.9 output |
| --- | --- | --- | --- |
| 0 | 001 | F1.1 and R2.2, High Water | K1 → J4.2 |
| 1 | 002 | F5.2 and R2.1, Redundant Off wet | K2 → J4.3 |
| 2 | 004 | U1.2, control L1 | K3 → J4.4 |
| 3 | 008 | F4.1, Stop supply after F4 | K4 → J3.1 |
| 4 | 010 | F3.2, R3.7/8 and primary timer pin 2, held Lead demand | K5 → J3.2 |
| 5 | 020 | F2.2 and primary timer pin 8, untimed Lag | K6 → J3.3 |
| 6 | 040 | CS1.B, Pump 1 current | K7 → J3.4 |
| 7 | 080 | CS2.B, Pump 2 current | K8 → J2.1 |
| 8 | 100 | R1.8, R2.8 and F4.2, automatic permission before Stop | K9 → J2.2 |
| 9 | 200 | Primary timer pin 3 to alternator pin 1, S1 | K10 → J2.3 |
| 10 | 400 | TR2.18 to alternator pin 2, S2 | K11 → J2.4 |
| 11 | 800 | Unused, always low in this package | K12 → J6.1 |

GP0–5 drive U3 channels 1–6 and GP6–11 drive U4 channels 1–6.
For example, GP10 goes through U4 channel 5 and K11 to J2.4.
In a normal first dose on Pump 1 add bits 002 + 004 + 008 + 010 +
040 + 100 + 200 to obtain **35E**. Untimed Lag contributes no S2 bit.

### Why the outputs change

- All five float contacts close on rise. With control power, F5 normally
  supplies R1 through the resting R2 contact. F1 energizes R2, which
  supplies permission itself. Hence IN8 follows **F5 OR F1**. IN1 still
  reports F5. F4 gates both demand paths downstream of IN8.
- F3 starts R3. Its holding contact bypasses F3 alone. R3 powers the
  primary timer and supplies the switched S1 path. Opening F4 removes
  the hold. F2 draws independently from the same Stop supply.
- The primary TR-6512U annotation gives 15% of 60 minutes. With the
  [reviewed ON-first action](../../docs/engineering/panel-fidelity-review.md#electrical-authority),
  S1 runs for 540 seconds, then rests for 3,060. The other pole passes
  F2 through pins 8–5 only in the resting position. TR1's drawn on-delay
  is about 27 minutes (1,620 seconds). TR1.18 then powers TR2, whose
  one-shot lasts about four minutes (240 seconds). Removing its supply
  ends the shot. Continued power alone cannot start another.
- In ALTERNATE, A routes S1 to Pump 1 and B routes S1 to Pump 2.
  Opening S1 changes selection. S2 uses the complementary output, so
  the Lag shot can run the **same motor** as the preceding Lead dose.
  The two automatic requests normally exclude one another.
- MAN takes control power ahead of the automatic permission chain.
  Separate the contactor and hour meter from current at the motor branch
  downstream of MS1 or MS2. CS1 and CS2 use control L1 for their outputs.
  Only the hydraulic model can establish how much water was delivered.

### Starting conditions

Start each case afresh, powered with both motor branches available, both
switches AUTO, ALTERNATE, A selected unless specified, and no previous
demand. Standby has only F5 wet. A **call** closes F4 then F3. Each row
retains earlier changes within its sequence. Keep unspecified contacts
fixed. For contact tests impose the stated transitions independently of
the water model. Use seconds from the first event, with the new state at
the indicated second. Check both sides of each edge. Timings are nominal.
Record actual settled states and sample times on hardware. Flag missed
edges as unobserved.

## S01 · Normal drawdown from either starting pump

Use a controlled example with 35 US gallons per inch, constant 30 gallons
per minute from one running pump and no incoming water. The
[tank levels](../../docs/engineering/tank-reference.json) and
[pump rate](../../docs/engineering/virtual-physical-system.md#hydraulics-and-controls)
are model assumptions. A variable-flow run can take different times.

From Lead at 44 in (111.8 cm) to Stop release at 38 − 3 = 35 in (88.9 cm), remove
315 gallons. The first dose removes 270 gallons. Removing the remaining
45 takes 90 seconds after the rest.

| Elapsed seconds | Condition | A first | B first |
| --- | --- | --- | --- |
| Before call | Standby, then Stop closes | 106 → 10E | 106 → 10E |
| 0 | Lead closes | 35E | 39E |
| 210 | Lead opens at 41 in (104.1 cm), Stop holds | 35E | 39E |
| 540 | Dose pause, demand still present | 11E | 11E |
| 3,600 | Next dose on the opposite motor | 39E | 35E |
| 3,690 | Stop opens during the dose | 106 | 106 |
| Next call | New full dose available | 35E | 39E |

Expect two starts, one on each pump. With exact edge timing the first
motor runs 540 seconds and the other 90. The pause contributes no runtime.

## S02 · Local deliveries and drainage

Run only the Sand Filter model. Use the [estimated filter behavior](../../docs/engineering/virtual-physical-system.md#hydraulics-and-controls)
with an initially full transport line, zero leakage, empty cells and the
tank at 35 in (88.9 cm). Admit one 100-gallon batch to an empty cell at a known
minute boundary. Pause new inflow immediately. Hold the batch for 30
minutes, allowing up to one extra minute for bucket alignment. No water
reaches the pump tank during transit. At 140 minutes **after release**
expect about 90 gallons in the tank above its starting volume and 10
still retained. At 35 gallons per inch the tank is near 37.57 in (95.43 cm),
below rising Stop. Expect **106** throughout. Use the actual release
boundary when comparing a discrete model.

Separately start with a 40-gallon pipe deficit and zero leakage. Of the
same 100 gallons, 40 refill the pipe and 60 reach the cell. After the
same drainage interval expect about 54 in the tank and 6 retained.
Include all three quantities in the balance. Repeat with Lakeside pumping,
failed and absent. The same local batch history gives the same results.
No second fixture is needed to produce either batch.

## S03 · Stop opens during a pause

Start an A call. At 540 expect **11E**. Open Lead at 600, still **11E**.
Open Stop at 620 for **106**. Close Stop alone at 700 for **10E**.
Close Lead at 710 for **39E** immediately. With Stop still wet the new
pause begins at 1,250. Dropping demand during a pause neither preserves
the old timer nor advances the alternator a second time.

## S04 · Lag through a complete dose and pause

| Seconds | Event | A first | B first |
| --- | --- | --- | --- |
| 0 | Call | 35E | 39E |
| 300 | Lag closes during dosing | 37E | 3BE |
| 540 | S1 opens, TR1 starts | 13E | 13E |
| 2,159 | Last second of delay | 13E | 13E |
| 2,160 | TR2 starts S2 | 57E | 5BE |
| 2,400 | Shot ends, Lag stays wet | 13E | 13E |
| 3,600 | S1 resumes on the other motor | 3BE | 37E |
| 4,140 | Second TR1 delay starts | 13E | 13E |
| 5,760 | Second S2 shot | 5BE | 57E |
| 6,000 | Shot ends | 13E | 13E |

Lag stays asserted from second 300. Its first 240 seconds contribute
nothing to TR1 while S1 is on. The two shots total 480 seconds. The next
Lead dose resets the Lag path even if F2 never opens.

## S05 · Interrupted Lag and a short remaining pause

Start an A call with Lag dry. Apply each branch separately.

| Branch | Contact history and expected word |
| --- | --- |
| Delay interrupted | Close F2 at 600 for 13E. Open at 1,200 for 11E. Reclose at 1,250 for 13E. No shot at 2,220. Expect 57E at 2,870. |
| Shot interrupted | Close F2 at 600. Expect 57E at 2,220. Open F2 at 2,250 for 11E immediately. No residual 210 seconds of current. |
| Late shot | Close F2 at 1,900 for 13E. Expect 57E at 3,520. At 3,600 expect 3BE. The returning S1 ends S2 after only 80 seconds. |
| Too late | Close F2 at 2,000 for 13E. No S2 before or during the next dose. Expect 3BE at 3,600 and 13E at 4,140. A fresh delay gives 5BE at 5,760. |

## S06 · Lag with no Lead latch

Hold F3 open. Close F4 and F2 together. Expect **12E**, then **5AE**
at 1,620 with A selected, or **56E** with B selected. The primary
timer has no power and its resting contact still supplies TR1. At
1,860 return to **12E**. Keep F2 closed through 4,000. There is no
second shot without a reset. Open F4 for **106** even with F2 held wet.
Closing F4 again starts a fresh delay. No S1 edge occurred.

## S07 · High Water, false clearance and recovery

Start with S04 through second 540. Hold Lead, Stop and Lag wet.
Close F1 at 600. Expect **13F** throughout the existing delay. Open
F1 at 660 for **13E** and close it again at 750 for **13F**.
IN5 stays high through the 90-second gap. TR1 keeps its original
deadline. Expect **57F** at 2,160 and **13F** at 2,400 for A first.
B first gives **5BF** during the shot. High Water alone adds no S1 or S2.

Open F1 at 2,500, F2 at 2,600 and F3 at 2,650. Expect **13E → 11E
→ 11E**. Open F4 at 3,100 for **106**. Hold there through 3,461.
In a separate branch open F1, F2, F3 and F4 together at 2,600 for
**106**. This makes both clearance checks start together.

## S08 · Low level and the High Water bypass

Start in standby with F4 open. These are controlled contact combinations,
including contradictory readings.

| Condition | Word | What distinguishes the paths |
| --- | --- | --- |
| F5 wet, F1 dry | 106 | R1 supplies permission |
| Open F5 | 004 | Control power remains. Permission drops |
| Close F1 with F5 open | 105 | R2 restores permission. F5 still reads low |
| Close F4 | 10D | Stop now passes that permission |
| Open F4 and restore F5, keeping F1 closed | 107 | IN1 is visible even when R2 supplies permission |
| Open F1 | 106 | R1 supplies permission again |

For separate open-contact trials start with F5 wet and F4 open.

- R1 feed contact 6–8 open gives **006**. Closing F1 gives **107**
  through R2. Reopening F1 gives **006** until repair.
- R2 feed contact 6–8 open alone gives **106** before F1 closes.
  With F1 closed the R2 transfer removes the R1 coil feed but cannot
  supply F4. Expect **007**. Repair under High Water gives **107**.
- An open F4 with F3 and F2 held closed gives **106**, even though both
  higher contacts are wet. Repair F4 with known A selection for **37E**.

## S09 · MAN, OFF and alternation

- During an A dose with both switches AUTO and no Lag, tap B, A, then B.
  Expect **35E → 39E → 35E → 39E** on consecutive readings. Move Pump 2
  from AUTO to OFF to MAN for **31E → 39E**. With Pump 2 still in MAN,
  move Pump 1 to MAN and directly to OFF for **3DE → 39E**. Keep the
  original timer phase. Check the [direct moves](../tests/test_selectors.py)
  and [manual override trial](experiments.md#move-the-panel-switches) separately.
- From standby put Pump 1 in MAN for **146**. Open F5 for **044**.
  The automatic feed is gone but MAN still runs. With F5 open, expect
  **084** for Pump 2 alone or **0C4** for both in MAN. Return both to
  AUTO for **004**. Use only simulated contacts for these low-water trials.
- With Pump 1 OFF, Pump 2 AUTO and selection locked B, hold a call
  without Lag. Expect **39E → 11E → 39E** at 0, 540 and 3,600.
  Reverse the setup and lock A for **35E → 11E → 35E**.
- Repeat the A sequence with both AUTO and a failed alternator stuck
  on A. The words match the intentional lock. Restore ALTERNATE during
  the second dose. The following falling S1 advances to B. Expect
  **39E** at 7,200. Do not assume locked-selector S2 routing.

## S10 · Current, contactor and discharge

Start an A call, hold the contacts, use S01's constant flow and no inflow.
Each row starts independently. A contactor auxiliary can run the meter
while the branch downstream of it carries no current.

| Condition | Word | Contactor 1 | Actual motor current | Gallons removed in 60 s |
| --- | --- | --- | --- | ---: |
| Healthy | 35E | On | Yes | 30 |
| MS1 load path open | 31E | On | No | 0 |
| Contactor coil fails open | 31E | Off | No | 0 |
| Pump runs against complete blockage | 35E | On | Yes | 0 |
| CS1 output fails open | 31E | On | Yes | 30 |

Repeat for B using the second branch, **39E** in place of 35E and
the same **31E** for absent current indication. Repair at second 60.
By 120 expect 60 gallons removed for healthy or failed sensing and
30 for the other trials. Restoring flow behind a running motor adds no
current edge. If the motor stays failed for the whole dose, S1 still
opens at 540 and advances the alternator.

## S11 · One failure hides another

Keep the motor path open downstream of Contactor 1 and CS1 falsely
closed. An A call gives **35E** and zero flow. Keep S1 active.

| First repair at 60 seconds | Word after repair | Gallons removed by 120 | Second repair at 120 | Final word |
| --- | --- | ---: | --- | --- |
| CS1 | 31E | 0 | Motor path | 35E |
| Motor path | 35E | 30 | CS1 | 35E |

In standby, CS1 stuck closed produces **146** with no motor current
or drawdown. Repeat with CS2 alone for **186**. Both switch inputs
connect directly to U1.2. Loss of control L1 takes either word to
**000**. A forced bit downstream of the sensing circuit is a different
fault.

Compare the [electrical model](../../tools/electrical/sandfilter.py)
separately with the drawn expectations. A return to **106** with control
power present and the failed switch still closed would hide the fault.
Check both channels through loss and restoration of control power.

## S12 · Missing timer and holding paths

- **R3 hold contact open.** An A call starts at **35E**. Open F3 at
  second 210 while F4 stays closed. Expect **10E** instead of S01's
  continuing dose. Repairing the hold alone cannot energize a released
  R3. Closing F3 again starts the opposite pump for **39E**.
- **Primary S1 contact fails open.** Keep the timing mechanism healthy.
  With F3 and F4 closed and F2 dry expect **11E** from second zero.
  Restore the contact at 60 for **35E** until 540. A lone **11E**
  cannot distinguish failure from a healthy pause.
- **TR1 or TR2 fails to close.** Use S04. At 2,160 expect **13E**
  through the missed shot. IN5 remains on, IN10 stays off. The next
  primary dose still gives **3BE** at 3,600 for A first. The two
  failed timer contacts cannot be distinguished at these pickoffs.

## S13 · Loss of control power

Keep the fixture, DAS and monitor running. Remove modeled control power
for 30 seconds during each separate trial. All outputs go to **000**.
Advance local inflow and timers for injected faults. For a controlled
two gallons per minute already draining into the tank, add one gallon
during the outage. Hold the specified float contacts for each trial.

| At restoration | Settled outcome |
| --- | --- |
| F5, Stop and Lead wet, Lag dry | **35E** or **39E**. A fresh 540-second interval starts |
| Lead was already open and Stop still wet | **10E**. The former R3 hold was lost |
| F5, Stop and Lag wet, Lead held dry, interruption during S2 | **12E**. A fresh 1,620-second delay precedes **56E** or **5AE** |
| All five wet | **37F** or **3BF**. Only S1 is requested initially |

Avoid assuming a particular cold-start selection. Contrast the MS1
failure in S10 with control loss. A missing DAS observation supplies
no word at all. A physical monitor reboot is a separate experiment.

## Separate monitor expectations

Start with fresh, continuous observations, matching pump settings and
no competing restrictions. Measure from the [confirming poll](../../docs/requirements/requirements.md#panel-input-confirmation).
These deadlines assume a poll each second beginning with the new value
at the stated terminal transition. Preserve the original input times.
Judge changes in advice separately from modem and carrier delay. A
healthy result in one case does not clear the history of another run.

| Cases | Check against the approved monitor rules |
| --- | --- |
| S01–S03 | Quiet healthy cycles. With a witnessed idle baseline count two regular starts in S01. Count no missed start during the rest or any start from a bare Stop closure. |
| S04–S06 | Time Lag from IN5, count extra pumping only with witnessed S2 and corresponding current. In S04 check the first Lag stage at 2,101 and the second at 3,001, including the second before each. The first precedes the shot and the second follows it. Test loss of IN5 and an observation gap separately. Neither credits missing time. |
| S07 | Issue STOP at 601 and again at 751. No permission during the brief drop. At 2,900 even STATUS must retain STOP. At 2,901 the minimum for relief is met. If still eligible at 2,961, send the essential-use update. Full recovery qualifies at 3,401 and the automatic text is due at 3,461. In the simultaneous branch send only the final recovery at 2,961. |
| S07–S08 | For full clearance require powered IN2, wet IN1 and positive IN8 with IN0, IN5, IN3 and IN4 off. A gap at second 299 restarts the five minutes. Neither a lost feed nor a released shot establishes drawdown. |
| S08 | **004** is ordinary low cutoff for the permission check. It also qualifies a low-level alarm on the second confirmed observation. Compare the [short alarm plan](../experiments/README.md#alarm-confirmation). With **006** check just before and at five seconds of missing expected permission. Require 300 continuous seconds of good power and permission to clear. High Water takes priority even with missing permission. |
| S09–S12 | Match intentional OFF declarations. Apply the five-second response grace to an observed request with missing current. With no reliable identity evidence avoid naming a failed motor. Current returning by itself cannot establish hydraulic repair. An absent S2 differs from S2 present with no current. |
| S13 | With continued acquisition, separate loss of station power from loss of communications. No healthy all-clear based on zeros. Repeat with an acquisition gap instead of a powered sample and require new evidence after recovery. |

Use the [measured request](../../docs/requirements/requirements.md#measured-controller-requests),
[water](../../docs/requirements/requirements.md#water-level-warnings-and-recovery),
[permission](../../docs/requirements/requirements.md#automatic-control-supply-evidence--november-13-2026),
[pump](../../docs/requirements/requirements.md#qualified-pump-concerns-and-notification-relay)
and [settling](../../docs/requirements/requirements.md#household-notification-timing)
requirements. An ordinary qualified pump warning waits 30 seconds.
Automatic septic recovery waits 60 seconds after qualification.
Repeat S07 with [High Water returning at the text deadline](../experiments/README.md#recovery-at-the-text-deadline).
Use **11E** for held demand and **106** for full clearance in the decoder check.

## Paired monitor checks

Keep the two station histories separate. Use the
[Test Recorder](experiments.md#test-recorder) to compare the sender,
station heading and household action with the observed inputs.

1. Run healthy cycles independently, including an idle station while its
   neighbor pumps. Neither monitor should warn merely because the two
   histories have no hydraulic correspondence.
2. Exercise [overlapping High Water](#overlapping-high-water) in both
   orders. A local recovery must never relax a known partner STOP.
   Check both requested STATUS replies and automatic household texts.
3. Repeat the Sand Filter warning with Lift Station healthy. Check normal
   relay, refusal and missing acceptance separately. Apply the
   [handoff rule](../../docs/requirements/requirements.md#qualified-pump-concerns-and-notification-relay).
   Test direct fallback at 60 seconds from an unanswered request. A lost
   acknowledgment can produce a duplicate. Neither fixture participates.
4. Change a plan or interrupt one fixture's Wi-Fi. Check elapsed time,
   inflow and history on both boards. The unchanged fixture must keep
   its own schedule. Treat a reboot as a break in evidence on that
   fixture only. Responses to the resulting inputs can still affect
   both monitors' advice.

### Overlapping High Water

Start with healthy paired monitors and a subscribed test household.
Poll both stations each second. Use S07 with separate float releases
and the [Lakeside words](lakeside-reference-cases.md#l04--high-water-and-falling-water)
without a shunt-trip indication. These are controlled observations.
Choose the same time origin for comparison only. Neither fixture
takes a signal from the other.

| Station clearing first | Lakeside inputs by elapsed second | Sand Filter inputs | Recovery text due |
| --- | --- | --- | ---: |
| Sand Filter | Standby 140. At 2,780 apply 15C, at 2,790 apply 17E, at 2,800 apply 1FF. At 3,050 S1 opens. Hold 1D7 with High Water and Lag still on. | S07 through 3,465 | 3,461 |
| Lift Station | Standby 140. At 410 apply 15C, at 420 apply 17E, at 430 apply 1FF. At 475 return to 17E, at 480 to 15C and at 490 to 140. | S07 through 865, including renewed High Water at 750 | 851 |

Two seconds before each deadline, complete a normal monitor link check
from Lift Station. Verify both monitors have fresh local and partner
readings. Capture the automatic texts. Request STATUS from Lift Station
one second after the deadline and Sand Filter the next second.
Require **STOP WATER USE** on both replies. Reject any automatic text
that weakens STOP, including **LIMIT WATER USE**. Acknowledging a local
drop does not authorize relaxing the household instruction.

For the control, repeat each row with the station that would still be high
held in healthy standby from the beginning. Expect a normal-use recovery
and normal STATUS when both stations are clear. Also check missing partner
observations separately. A missing reading and a confirmed emergency
require separate judgments.

Check the station heading and body separately. The heading identifies
the station where the level dropped. The body should name the station
whose High Water warning still requires STOP. Check the actual delivered
message even when the [STATUS decision](../../core/homeowner_status.py)
is correct.

## How the checks should fail

In isolated copies change one assumption at a time. Keep the expected
words fixed. The following differences must be visible.

| Deliberate error | First distinguishing evidence |
| --- | --- |
| Exchange current channels in the decoder | S01 still presents 35E. Decoding Pump 2 is wrong. |
| Treat IN5 as S2 | S04 adds a request at second 300, before TR1 even has power. |
| Start TR1 as soon as Lag rises | S04 runs at 1,920 instead of 2,160. |
| Set TR1 to 1,619 seconds in both models | Both give 57E for A first at 2,159. S04 requires 13E until 2,160. |
| Alternate on S1 closing | S04 can give 5BE instead of 57E for A first. |
| Let the one-shot ignore loss of supply | S05 still has S2 after 3,600 in the late-shot branch. |
| Tie IN8 to IN3 | S01 loses permission in standby. |
| Copy contactor state into the current input | S10 hides the open motor path. |
| Send all pumped volume straight into the tank | S02 admits water before release or loses the pipe deficit. |

For physical qualification compare command, electrical output, raw DAS
and decoded reading separately under the [supervised procedure](../pcb/assembly-and-test.md#connect-the-bench-das-last).
Keep [field holds](../../docs/engineering/hardware-bring-up.md#open-drawing-and-equipment-checks)
open, including the AB A18 versus Schneider DPE18 contactor discrepancy.
The drawing note about starter operation and the open auxiliary pin 14
require separate checks of coil, meter and motor response. The
[reviewed model](../../docs/engineering/panel-fidelity-review.md#controller-netlist-and-model-checks)
permits a live auxiliary with the motor branch interrupted. Verify actual
float travel, timing tolerances, cold-start selection, locked Lag routing
and field terminations before treating estimates as acceptance limits.
