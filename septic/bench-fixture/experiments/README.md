# Station monitor trials

[Fixture overview](../README.md) · [Transfer plans and history](../docs/experiments.md) · [Independent inputs](../docs/lakeside-reference-cases.md)

For the browser steps, see [Running prepared experiments](../pcb/assembly-and-test.md#running-prepared-experiments)
in the fixture guide. The workstation and physical fixture offer the same
**Built-in plans** for the selected simulation. The table links to their source files.

| Built-in plan | Purpose | Duration |
| --- | --- | --- |
| [Lift Station High Water test](lakeside-high-water-return.json) | [Check that STOP stays in effect](#high-water-returns) when the signal drops out briefly. | Check at 66 minutes. Allow 8½ hours for the complete run. |
| [Lift Station 14-day trial](lakeside-14-day.json) | Check [missed starts, competing warnings and recovery](#14-day-schedule). | 32 steps in 336 elapsed hours |
| [Sand Filter 14-day trial](sandfilter-14-day.json) | Check [backup pump timing and overlapping failures](#sand-filter-and-paired-trials). | 22 steps in 336 elapsed hours |

For short simulator tests, use **Open file** with [Lift Station input confirmation](#input-confirmation),
[Sand Filter alarm confirmation](#alarm-confirmation) or either [recovery deadline plan](#recovery-at-the-text-deadline).
For a baseline without injected failures, see [Check normal operation](../docs/experiments.md#check-normal-operation).

## Short iPad checklist

Use only test numbers. Choose a [test environment](../README.md#what-each-test-can-establish)
and confirm the two station names before starting. On the workstation, use
the [simulated cellphone](../docs/experiments.md#watch-the-simulated-cellphone).
For a bench run, follow **Starting and stopping the test fixture** in the [fixture guide](../pcb/output/pdf/das-fixture-assembly-and-test.pdf)
and use the [Test Recorder](../docs/experiments.md#test-recorder).
A disconnected Pico can check the plan and browser. It cannot test a router.

Start each case from known conditions. Set the fault start, duration and
recovery order before starting. Let the plan finish even if a text is
late or missing. Compare each fixture's history with the messages
afterward. Mark a case inconclusive if the intended signal never reached
the monitor. Keep actual messages and exports private.

| Check | What to try | What to look for |
| --- | --- | --- |
| 1. Healthy | Run [normal inflow](../docs/experiments.md#check-normal-operation) with both pumps in AUTO. | Ordinary cycles, a current STATUS and no fault warning. |
| 2. Lift Station | Run [Input confirmation](#input-confirmation). | Ignore the one-poll pulse. Confirmed High Water gives STOP. Check the well notice separately where IN9 is qualified. |
| 3. Sand Filter | Run the [Sand Filter recovery plan](#recovery-at-the-text-deadline). | STOP names Sand Filter. A renewed high level cancels pending permission to resume normal use. |
| 4. Both stations | Overlap two High Water holds and repeat with the opposite station clearing first. | The first recovery keeps STOP while the other station still requires it. No premature all-clear. |
| 5. Missed start | In **Experiment**, choose a pump failure to start on its next call. | A sustained call without current identifies a missed start. Confirm the call actually occurred. |
| 6. Ineffective pumping | Choose **Runs without flow** for a full dose. | The fixture shows current without drawdown. The monitor reports only what its signals support. Current alone cannot establish delivery. |
| 7. Panel power | Interrupt controller power only, then restore it. Keep the monitor powered. | Power loss and recovery agree with the inputs. Loss of the alarm signal alone cannot clear High Water. |
| 8. Monitor restart | Restart the test monitor at a preset point during a long High Water hold. | No false recovery or flood of old reminders. Check fresh STATUS after restart. |
| 9. Lost partner | In the paired simulator, interrupt only peer traffic before Sand Filter High Water. Keep household delivery available. | Sand Filter sends directly after the 60-second handoff timeout. Confirm actual handset delivery separately on the bench. |
| 10. Plumber visit | Schedule a visit and run pump cycles before, during and after it. | The fixture keeps cycling. Warnings and totals pause during the visit and resume from fresh readings. |

Use the paired workstation for all ten cases. Repeat cases 1–8 and 10 with
supervised hardware for physical input and restart evidence. For case 9,
a common carrier outage can block both routes. Check the fallback with an
independent household path. Use recorded replay for exact poll deadlines.

## Input confirmation

For a short workstation check, save [Input confirmation](lakeside-input-confirmation.json)
and use **Open file** on a fresh Lakeside fixture. Connect the
[simulated cellphone](../docs/experiments.md#watch-the-simulated-cellphone)
and subscribe a test household before starting. Use only isolated test
monitors. Keep the existing plans separate.

| Elapsed second | Raw High Water and common alarm | Expected monitor response |
| --- | --- | --- |
| 0–4 | Off | Establish standby. |
| 5 | On | No warning or common alarm count. |
| 6–11 | Off | The pulse has passed. No recovery text. |
| 12 | On | No warning yet. |
| 13 | On | Issue STOP WATER USE and count one common alarm. |
| 14 | Off | Keep High Water active. |
| 15 | Off | Confirm the drop. Keep STOP during recovery. |

For a paired check from `septic/`, run
`python3 -B bench-fixture/tools/check_paired.py confirmation`.
The check records both input streams before starting the monitors. It checks
the simulated household for silence through second 12, STOP and a separate
well shutoff notice at 13, and continued STOP advice through second 15.

Keep the monitor connected through second 15. Check the history and texts
separately. With IN9 enabled, a confirmed trip also has its own notice.
The [workstation test](../tests/test_workstation.py) uses the native nine-input
mapping. Run it from `septic/` with
`python3 -B -m unittest discover -s bench-fixture -p test_workstation.py`.

For the [physical trial](../docs/experiments.md#test-recorder) compare
consecutive raw DAS readings, since the Pico and monitor clocks run
independently. A two-second command can yield fewer than two valid readings.
Without those observations the confirmation check is inconclusive. These
whole-second pulses test the effect of sampling a glitch. They cannot
measure contact bounce or channel skew.

## Alarm confirmation

Open the [Sand Filter alarm plan](sandfilter-alarm-confirmation.json)
on a fresh Sand Filter fixture. Connect a standalone test monitor, subscribe
a simulated phone and start the plan at normal speed. Keep the monitor
powered throughout. The fixture changes the simulated panel power signal.
Record the starting time. These times assume one successful poll each
second beginning with the stated change.

| Elapsed second | Raw word | What to check |
| --- | --- | --- |
| 0–4 | 106 | Establish normal standby. |
| 5 | 004 | Redundant Off goes dry while control power remains on. |
| 6 | 000 | The dry input confirms. Control power still reads on in the monitor. Low level is pending. |
| 7–10 | 000 | Power loss confirms. LOG can show power loss. No low-level incident or text. |
| 11–15 | 106 | Power returns and confirms at 12. The outage was too short for a text. |
| 16–17 | 004 | Dry again. At 17 the monitor has one confirmed observation of low level. |
| 18–51 | 004 | At 18 LOG gains one low-level incident. The routine text is due at 48. No permission fault. |
| 52–53 | 106 | The dry hold ends at 52. Confirm recovery at 53. |

Compare the [monitor rules](../../docs/requirements/requirements.md#panel-alarm-qualification)
with the actual polls for a physical trial. A missed poll or different
clock alignment can change the observed overlap. The
[workstation checks](../tests/test_workstation.py) replay this file through
the Sand Filter decoder. Separate raw-word tests check the common alarm,
Lag rising before Lead, both switches OFF and current arriving on either
side of the five-second deadline. Those words are test inputs, not measured
contact timing.

## Recovery at the text deadline

Open the [Lift Station plan](lakeside-recovery-deadline.json) or the
[Sand Filter plan](sandfilter-recovery-deadline.json) on a fresh workstation
fixture. Use **Open file** with the matching station. Connect a standalone
test monitor and subscribe the simulated phone. Keep both pumps in AUTO.
Start the experiment and inflow. The plan pauses inflow and holds four
level contacts wet together to simulate a return of High Water.

Compare the raw High Water input (IN0), confirmed state and household
texts. Times assume a valid reading every second, starting at second 0.
Judge the [recovery decision](../../docs/requirements/requirements.md#household-notification-timing)
separately from delivery time and any independent well shutoff notice.

| Elapsed seconds | What to check |
| --- | --- |
| 5–6 | High Water on. Expect STOP at 6. |
| 7–367 | Clear at 8. Full recovery qualifies at 308. No all-clear yet. |
| 368 | IN0 returns for one poll exactly when the text is due. Hold the text. |
| 369 | IN0 is off again. Expect one normal-use text without another wait. |
| 380–381 | High Water returns. Expect STOP at 381. |
| 382–742 | Clear at 383. Full recovery qualifies at 683. |
| 743–744 | IN0 returns and stays on. Hold the all-clear at 743. Expect STOP at 744. |

The [workstation tests](../tests/test_workstation.py) replay both files.
They also feed the decoder a separate sequence with held demand so the
earlier essentials-only update faces the same test. On physical equipment,
compare actual DAS polls with the message deadline. If they do not coincide,
record the deadline check as inconclusive. Keep the two-week plans unchanged.

## Qualification priorities

Spend most of the available time on normal operation, individual failures
and recovery. After one failure, follow the response through the next
healthy pumping cycles. A single fault can produce several warnings.
Check panel power loss with the monitor running separately from a shared
outage that restarts the monitor and the station together.

Keep the overlapping steps in the built-in plans as stress tests. Check
for a missed STOP, contradictory advice or a premature all-clear. The
frequency of faults in these plans says nothing about their likelihood
in service.

## Sand Filter and paired trials

Use [Sand Filter's 14-day plan](sandfilter-14-day.json) on its workstation
page or on a Pico set to Sand Filter. It runs **22 steps** at **Normal**
inflow. It cannot be loaded at Lakeside.

1. First run both stations with **Normal** inflow, no plan or manual
   failures and both pumps in AUTO. Check ordinary starts, alternation,
   drawdown and quiet operation. Allow time for filter drainage.
2. For the paired fault trial use fresh stations and two configured,
   powered [simulator monitors](../docs/experiments.md#watch-the-simulated-cellphone).
   Choose **Both stations** and **Use fixture**. Confirm both source labels
   and subscribe the simulated household to Lift Station.
3. At real-time pace open both fixture tabs. On each select **Experiment**,
   **Built-in plans**, **Load 14-day trial**. Review both drafts before
   starting either. Press **Start experiment & inflow** in each tab, then
   increase speed. Starting one plan resumes the clock. Allow for the
   difference in start times. Check the two green running indicators.
4. Record both histories and the cellphone conversation. Check each
   station's time and DAS word against its own expected inputs.
   A water restriction from either monitor can affect advice from both.

| Elapsed hours | Sand Filter trial | What to check |
| --- | --- | --- |
| 0–36 | No faults | Quiet cycles and evenly alternating starts |
| 36–68 | Missed start and a separate blockage | Distinguish motor current from water movement |
| 68–72 | Held calls, failed TR1 then TR2, outage in the third nominal Lag window | Verify permission stayed on before crediting a timer test |
| 88–123 | Both discharges blocked, brief false clearance, later High Water and R2 failure | Check overlapping warnings, return of High Water and recoveries in either order |
| 144–288 | Permission, holding, timer, sensing, contactor and alternator faults | Check actual calls before attributing a failure to a motor |
| 288–336 | Power interruption, recovery, final four-hour inlet pause | Retained water still drains. Check for stale messages and incomplete recovery |

During hours 68–72 the real water level can fall below Redundant Off
even though the higher contacts are held wet. Permission can drop before
the delayed run. In that case record the cutoff and leave the missed timer
check open. Use [S04–S06](../docs/sandfilter-reference-cases.md#s04--lag-through-a-complete-dose-and-pause)
and [S12–S13](../docs/sandfilter-reference-cases.md#s12--missing-timer-and-holding-paths)
for the controlled comparison. An injected failure alone proves no response.

The filter model collects four-home water locally in 100-gallon batches.
Each travels 30 minutes, then feeds one of four cells in rotation.
About 90% drains in 140 minutes. These are model estimates. Accelerated
inflow considers water already committed to the tank. Compare the
[water balance](../docs/sandfilter-reference-cases.md#s02--local-deliveries-and-drainage)
independently. No flow comes from the other fixture.

For a repeatable, synchronized comparison from `septic/`, run
`python3 -B bench-fixture/tools/check_paired.py normal` and repeat with
`exercise` or `faults`. The [isolated test](../tools/check_paired.py)
uses the same station models, fixed seeds 1 and 2, fresh monitors, a
private test household and one observation per second for 14 days.
It records both stations before starting the monitors, then prints the
household messages for human review. The two healthy trials expect silence.
The fault trial checks for STOP, PUMP CHECK, gradual-use instructions and
eventual recovery. It checks each water all-clear against that station's
recorded DAS inputs. See the [controlled trial checks](../tests/test_paired_trial.py).
The checker matches confirmed High Water rises to the source station and
poll. A power interruption cannot establish a new rise on its own. Review
the other messages against the station schedules below.

For a short repeatable check, run
`python3 -B -m unittest discover -s bench-fixture -p test_paired_trial.py`
from `septic/`. Both stations get a one-poll pulse at second 5. The first
station gets three High Water polls at 10 and again at 60. The other gets
three at 331. Expect STOP at 11, 61 and 332. The first recovery at 424–425
must keep STOP for the other station. Normal use can return at 695–696.
The one-second allowance covers the peer reply. Repeat in the other order.
These times apply only to the recorded inputs and one-second polling.

The replay bypasses web publication and cellular transport. Live browser runs can differ with calendar,
existing state and message delivery. No test result drives a fixture.

### Check simultaneous warnings

Hold High Water at one station and keep Lag active at the other. Check
both directions with fresh partner readings. Compare each warning and
reminder heading with its body. While STOP remains necessary, telling
households to limit use or space out showers contradicts that instruction.
Check the [separate recovery cases](../docs/sandfilter-reference-cases.md#overlapping-high-water)
as well. Do not shorten the failures to avoid spills or confusing texts.

## Start a trial

1. Use an isolated Lift Station
   test monitor with only lab recipients. These plans generate urgent texts.
   Keep both pumps recorded AUTO. Leave service visits and manual faults off.
2. For the reference run, start with panel power on, the alternator in ALTERNATE, both switches
   in AUTO, water at 35 in (88.9 cm), **Normal** selected and **Inflow OFF**.
   Record the time, fixture and monitor versions, active warnings and pump
   totals. The reference starts with A selected for Pump 1. Existing
   warnings can change which messages are due.
3. In **Experiment**, tap **Built-in plans**, then **Load 14-day trial** or
   **Load High Water test**. For a file you edited, use **Open file**. Check for
   4 steps with **Heavy usage** or 32 steps with **Accelerated**. Tap
   the red **Start experiment & inflow** button above the steps. If inflow
   is already on, the button reads **Start experiment**. The plan and its
   selected inflow start together. A paused workstation clock resumes.
   Check that **Experiment running** and **Inflow ON** are green.
4. Leave the switches and relay alone. A hand move changes the trial even
   if the saved plan is unchanged. Use a [separate override trial](../docs/experiments.md#move-the-panel-switches)
   to check those controls. If you tap the inflow controls by accident,
   choose **Keep inflow ON** or keep the current rate. You can close the
   browser. Keep the fixture and monitor running. Avoid `STATUS CLEAR`,
   manual repairs and resets.
   The final pause ends automatically. The station resumes its previous
   inflow setting and keeps running.

The [Pico trial](../README.md#real-time-pico-trial) and default board package
have disconnected outputs. They can rehearse the plan. To see texts now,
use an updated [workstation fixture and simulator](../docs/experiments.md#watch-the-simulated-cellphone).
Connect before starting. Real DAS experiments require the
[bench checks](../pcb/assembly-and-test.md) and the
[supervised K.9 image](../docs/experiments.md#supervised-k9-image). Never connect a trial
to an operating station.

## High Water returns

Both motors draw current without delivering water. The simulated tank
fills at 10 gallons per minute. With 35 gallons per inch, rising from
35 to 53 in (88.9 to 134.6 cm) takes 630 gallons. The High Water float then falsely reads
dry for 90 seconds. Water stays high and the Lag request remains present.
This isolates the response to a returning signal without a second float
disagreement, power loss or an intervening all-clear.

| Elapsed from start | Evidence with immediate inflow | What to check |
| --- | --- | --- |
| 31 min 30 sec | Lead rises. Motor current appears. | No assertion of successful discharge. |
| 52 min 30 sec | Lag rises and stays on. | Check the first Lag stage after ten continuous observed minutes. |
| 63 min | High Water and common alarm assert. | **STOP WATER USE** on confirmation. |
| 64 min 30 sec | High Water and common alarm disappear. Lag remains on. | STOP stays in effect. At 65 min 30 sec, any essentials-only advice fails the approved rule. |
| 66 min | Both signals return. | **STOP WATER USE** must return on confirmation. Waiting for the next reminder fails this check. |
| 90 min | Both pumps regain flow. Inflow pauses for seven hours. | Require observed drawdown and qualified recovery. Ending the injections alone proves nothing. |

Check [reference case L04](../docs/lakeside-reference-cases.md#l04--high-water-and-falling-water)
against the settled DAS bits. During this S2-only interval Pump 1 current,
permission, power, demand and Lag give `0x156`. IN0 and IN7 add `0x081`.
Look for **`0x1D7 → 0x156 → 0x1D7`**. The monitor sees those indications.
It cannot see the injected fault or the actual depth.

## 14-day schedule

All times are elapsed hours from **Start experiment**. Four homes supply the
tank. Faster filling applies only between healthy cycles. The exact pump
calls depend on the local household schedule. The first day provides a
healthy comparison. The last pause gives the station time to drain.

| Hours | Rows | What the fixture does | What could go wrong in the monitor |
| --- | --- | --- | --- |
| 0–24 | None | Healthy operation. | False warnings, ordinary starts broadcast or incorrect totals. |
| 24–43 | 1–2 | Pump 1 fails to start for 11 hours, then runs without delivery for eight. | A timer rest, the other pump or returning current closes a missed-start warning too soon. |
| 48–72 | 3–4 | Lock the relay on B. Hide Pump 2 current for three hours while the motor can still pump. | Missed imbalance, a definite relay diagnosis or confusion between an observed start and actual pumping. |
| 72–82 | 5–13 | Stop inflow. Open the unused R1 bridge. Pulse current switch 1 five times. Then compare a false 66-second indication with a real 66-second manual run. | A warning from an invisible fault, missed repeated starts, false claims about the cause, or an automatic dose counted without a request. |
| 84–89 | 14–19 | Interrupt pumping permission briefly, then repeatedly. Lose panel power during the interruption. Hold Redundant Off dry. Open the timer output. | Confused power and permission messages, a false recovery across the outage or a missed continuing alarm. |
| 88–116 | 20–24 | Both pumps lose delivery. At hour 104 hide High Water for 90 seconds. At 108 cut panel power for seven minutes. At 110 hide Lag for an hour. Restore Pump 1 delivery at 112 and Pump 2 at 116. | Missing or late escalation, stale essentials-only advice, or a claim that water fell when power disappeared. |
| 116–126½ | 25–30 | Pause inflow for eight hours. Cut panel power after drawdown. Hold High Water wet twice, 90 seconds apart. Remove permission across the second clearance. Then stick the timer closed. | A premature all-clear, duplicate falling updates, missed contradictory readings or a claim based on the nominal timer alone. |
| 132–324 | 31 | Pump 2 draws current without delivering water for eight uninterrupted days. | Failure to warn about sustained demand, unwarranted certainty about a blockage or stale advice after recovery. |
| 324–336 | 32 | Observe both pumps for eight hours, then pause inflow for four hours. | Failure to recover after sufficient evidence, or a stale reminder after recovery. |

For a repeatable comparison use the fresh workstation household schedule
with seed 1 starting Monday, January 5, 2026 at 6 a.m. Pacific. Connecting
to the simulator or starting on the Pico selects the station's current date
and time. Check the actual input transitions before comparing results.
In particular, check that High Water was already active at hour 104.
If it was absent, use the shorter plan to test the recurrence separately.

### Distinguish the two recovery checks

Use the [terminal map](../docs/lakeside-reference-cases.md) and history to
check both outcomes under the [approved water rules](../../docs/requirements/requirements.md#water-level-warnings-and-recovery).
These are opportunities to check advice. The exact times depend on the run.

- After delivery returns, look for High Water and Lag off with power and
  permission present while IN2 still shows demand. The seeded workstation
  trace had this combination from elapsed 112:25:31 to 118:10:38. That left
  about five hours and 45 minutes between the two possible qualifications.
  Check that the false drop at hour 104 never consumes the later opportunity
  for an essentials-only update. Check other restrictions before judging it.
- After the second forced High Water signal, look for permission returning
  with High Water, Lag and IN2 already off. In the same trace that happened
  at 122:39:00. Both intervals can finish together. Check for one qualified
  recovery without an intermediate text.

Compare the observed transitions each time. A command alone cannot show
what a physical monitor observed.

## Judge the evidence

### Separate replies from automatic texts

For physical trials, verify the [Test Recorder](../docs/experiments.md#test-recorder)
before starting. Keep both sides of the iPhone conversation with timestamps
and the station name for [read-only requests](../../docs/requirements/requirements.md#subscriber-commands).
Check each reply against the request and the conditions at the
time. A [progress message](../../docs/requirements/requirements.md#slow-request-progress-notice)
can precede the final reply.

For each expected warning, reminder or recovery, record the first
qualifying input, expected advice and recipients, actual text and arrival
time. Check for unwanted messages during healthy periods too. For example,
when High Water returns, a `STATUS` reply saying **STOP WATER USE** does
not establish that subscribers received the renewed warning. Mark an
ambiguous text **inconclusive**. Record changes such as `TEXTS OFF` or
`STATUS CLEAR` separately because they can change what is due next.

### Check timing and delivery

- Preserve **History → Download history**, the separate DAS readings if
  available, the monitor log and the received texts with timestamps.
  Save evidence around hours 85, 105, 124 and 336 if practical. The
  workstation [history export](../docs/experiments.md#plan-a-trial) is bounded. The Pico rotates older history.
  Capture any discrepancy before clearing anything. No check-in is required
  for the plan to advance.
- Compare the fixture command, what the monitor actually acquired, available
  evidence of submission and when the phone received it. `LOG` lists problems.
  The monitor keeps no [per-household delivery history](../../docs/requirements/requirements.md#lakeside-homeowner-delivery-requirements).
  If a text is missing, distinguish a missed notification on that phone
  from a proven monitor failure. Start [panel checks](../../docs/requirements/requirements.md#panel-alarm-qualification)
  on the [confirming poll](../../docs/requirements/requirements.md#panel-input-confirmation).
  Measure the household wait from the poll that qualifies the warning.
  Score the short current pulses near hour 80 by the readings acquired.
  The workstation should count five starts when all five pulses and their
  intervening releases are observed. Separate the
  [notification wait](../../docs/requirements/requirements.md#household-notification-timing)
  from transport delay. Mark missing observations
  or unexercised cases **inconclusive**. A brief pulse may fall between polls.
- Apply the independent [water rules](../../docs/requirements/requirements.md#water-level-warnings-and-recovery).
  Check for premature relief at hour 104 and between forced High Water
  readings near hour 122. Neither 90-second gap permits easing STOP.
  Check both Lag stages at 10 and 20 continuous minutes when High Water
  has not superseded them. A water all-clear needs five consecutive valid
  powered minutes of Stop-supported clearance. An outage breaks that interval.
  Check [permission recovery](../../docs/requirements/requirements.md#lakeside-permission-and-independent-alarm-bus--november-30-2026)
  separately. A power-restored text alone cannot end a water emergency.
- Use [pump response and recovery](../../docs/requirements/requirements.md#qualified-pump-concerns-and-notification-relay)
  and [frequent starts](../../docs/requirements/requirements.md#frequent-pump-starts)
  to evaluate what the monitor could see. Compare recorded current starts,
  contactor starts and delivered water separately. The two 66-second cases
  can produce identical inputs. A diagnosis distinguishing them would need
  other evidence. The eight-day failure does not by itself guarantee the
  [maintenance advisory](../../docs/requirements/requirements.md#observable-conflicts-and-stop-anchored-maintenance).
- The fixture can model an overflow during the long blockage. It resets its
  simulated well breaker when the trip signal drops, replenishing the reserve.
  This is a [fixture convention](../docs/appliance-requirements.md#faults-and-recovery).
  There is no spill input. The workstation reports [K3 trip voltage on IN9](../docs/lakeside-reference-cases.md#commissioned-workstation-input).
  The Pico in the Lakeside role keeps IN9 low. Neither Lakeside plan
  qualifies physical shutdown, spill detection or the Sand Filter monitor.
