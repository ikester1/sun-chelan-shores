# DAS fixture appliance requirements

[Fixture overview](../README.md) · [Engineering assessment](feasibility.md) · [Open work](../TODO.md)

These decisions govern the lab appliance. They do not establish that firmware
exists or that the board is qualified. The [fixture guide](../pcb/output/pdf/das-fixture-assembly-and-test.pdf)
governs supervised hardware checks.

## Purpose and boundaries

Qualify two production monitors, Lakeside Lift and Sand Filter, in an
estimated three-month lab window. Little further use is expected. Favor
the simplest design that fits the Pico and leaves time to investigate and
retest both monitors. The window is a planning constraint, not a required
endurance test.

Run a realistic station for weeks without a laptop. Use an iPad for occasional
checks and to introduce faults. The fixture drives the real
DAS. The production monitor reads that DAS normally. The fixture never queries,
grades or modifies the monitor. Compare their records separately.

### Two independent fixtures

Every K.9 fixture runs the same software. Choose **Lakeside Lift Station**
or **Sand Filter** in the browser after qualification. Use two boards for simultaneous trials.
Each Pico drives only its own DAS and monitor. Changing roles requires confirmation in setup and starts fresh
with no prior history, saved experiment, faults or simulated station state.
Keep Wi-Fi settings. Offer a confirmed restart into setup from the upper-left
station icon even during a run. Explain in the dialog and Help that this
ends the experiment and turns inflow off. A 15-second hold of the
external SETUP button in standby must open the
password-free **Fixture-####** network even when the old router is gone.
Close setup after five minutes without an accepted action. Only USB installation may
select the physical output mode. Reuse common fixture sources.
Bring up Lakeside first. Either station must work alone or alongside the
other for weeks without changing packages or restarting its neighbor.

The fixtures have **no hydraulic coupling**. Lakeside models four homes.
Sand Filter generates its own plausible batches of upstream effluent for
that scale of use. Model transport, retention and drainage locally. Neither
fixture reads the other's pump activity, deliveries, water level, clock,
plans or faults. No fixture link or coordinating computer is required.
This independence lets the operator arrange overlapping emergencies and
recoveries even when their physical causes would seldom coincide.

Each fixture owns its controls, clock, plan and history. Identify the
station on the board, browser page and downloads. Make both pages usable
on the same lab Wi-Fi. A pause, fault, reboot or network loss on one
fixture must leave the other station's run intact. Pair only the monitors
through their ordinary text link. Assess combined advice offline using
both histories and the [Test Recorder](experiments.md#test-recorder).

### Implementation choices

Prefer MicroPython if practical. Reuse the desktop model, station graphics
and fault controls wherever practical. Choose routine implementation details
without a separate review. Flag any proposed loss of an agreed capability
before dropping it. Support the [graphical experiment planner](#graphical-experiment-planner).
Regression orchestration and arbitrary output patterns are outside the initial
appliance. Electrical commissioning patterns remain part of the separate
bench procedure.

## Preserve the monitor run

The monitor may need days of real observations to reach a test condition.
Favor changes that keep the monitor and DAS powered, communicating and
observing the same continuous station run. Routine fixture adjustments
must not require a reboot, a power cycle or a break in acquisition.

- Apply permitted changes of mode, inflow and faults in place. Preserve
  unrelated state and elapsed timers. Change the DAS signals only as the
  modeled circuits require. Never clear all channels between commands.
- Let the operator plan, inspect, reschedule, clear and cancel failures
  without restarting the station. Opening a file, viewing status, disconnecting,
  an incomplete submission or a rejected edit must leave the run untouched.
  Explain the effect of cancellation before applying it.
- Plan firmware updates and role changes between runs. Treat a Pico
  reboot or loss of output power as a possible interruption of the evidence
  under test. Check the actual observations before relying on elapsed time.

## Simulation and startup

- Leave GP0–GP11 untouched in the default package. Only an explicit USB
  installation of the [K.9 image](experiments.md#supervised-k9-image)
  may enable physical commands. Record the output mode at boot.
- Install once. Start a new Pico in [Bench Test](experiments.md#leave-the-pico-ready-for-assembly)
  with all commands off. Build one fixture at a time. With no saved Wi-Fi,
  offer only network setup on **fixture-build**. On private Wi-Fi use
  [fixture-build.local](http://fixture-build.local/) for either board.
  Require a station selection and confirmation before commissioning.
  Keep the network and remember the mode across resets and updates.
- Provide one station bookmark for operation and service on
  [fixture-liftstation.local](http://fixture-liftstation.local/) or
  [fixture-sandfilter.local](http://fixture-sandfilter.local/).
  Enter service from standby only after confirmation. Keep station operations
  and test controls separate. After a service restart or Wi-Fi loss hold all signals
  off until the operator continues testing or confirms a return to the
  saved station. Preserve Wi-Fi, history and the last plan. Use the
  external SETUP button for network recovery.
- Guide observation of PWR, IN0–IN11 individually, all twelve together and
  release after each. Include standby for a known station. Keep IN12–IN15
  dark. A command cannot prove delivery. Require explicit observations for
  progress. Stop on mismatch, timeout or lost Wi-Fi. Limit manual holds to
  30 seconds. Allow one confirmed sequential pass with dark intervals.
  Never resume a test signal after restart.
- Start station operation in **Standby**, including after watchdog resets.
  During setup keep all fitted commands low. Clear injected faults, retain network settings and keep
  committed diagnostic history. On K.9 initialize all output commands low, then
  present a healthy station at rest with no pump demand or motor current.
  Start without waiting for a Wi-Fi connection. On a controlled exit,
  attempt to clear every channel even if an individual write fails.
  A fixture reboot ends any experiment. Never resume a plan automatically.
- Hold the starting water level with zero inflow until the operator
  enables inflow or starts an experiment. Show Standby as **Inflow OFF** on the station view.
  Connecting to Wi-Fi, opening the browser or setting the clock must not
  start filling. Once started, operation continues without a browser or
  network. Never add wastewater for time spent in Standby.
- On the Pico, obtain **both the clock and the local time zone automatically
  from the internet** after joining lab Wi-Fi. Refresh them without a browser,
  including daylight saving changes. Display local time, zone and synchronization
  status. Keep the last usable zone. When no valid time is available, mark
  the clock unsynchronized, use a provisional 6 a.m. origin and disable new
  clock-time starts. Relative delays, pump calls and manual controls still work.
- Keep the station running during loss of network or time service. Maintain
  elapsed time independently. Clock corrections affect future household
  activity and new clock-time choices. Never jump the water level, replay
  missed inflow, move accepted deadlines or disturb event order. Record corrections.
  A standalone workstation run starts on a repeatable simulated calendar.
  Connecting to the development simulator triggers the [clock handoff](#clock-handoff).
- Use a four-home workload with realistic daily and day-to-day variation. Preserve
  modeled tank geometry, float hysteresis, hydraulic performance, controller
  timing, alternation and physical consequences of faults. Keep actual elapsed
  time for everything except the deliberate increase in incoming water.
- Offer three choices with or without an experiment. **Normal** follows
  ordinary four-home inflow by default. **Accelerated** fills faster only
  between healthy pump cycles. Acceleration alone must cause no monitor
  warning during healthy operation. Never suppress an output to avoid a warning.
- **Heavy usage** deliberately challenges station capacity with a steady
  10 gallons per minute at the modeled inlet, including during dosing,
  rests, faults and recovery. Identify it as a stress test that can trigger
  warnings. Apply the [well and reserve exception](#faults-and-recovery)
  only at Lakeside.
- **Inflow OFF** stops new incoming water even if the experiment calls for it.
  **Inflow ON** follows the current experiment, including any pause still
  in effect. Without an experiment it restores the selected station inflow.
  Changing the rate leaves the switch, clock and experiment schedule untouched.
  Ending a scheduled pause cannot override **Inflow OFF**.
- While the clock runs, continue the household schedule, pumping, control
  timing, failure timers and DAS observations even when inflow stops.
  Discard skipped water. At Sand Filter, stop new upstream deliveries during
  a pause. Water already in transit or retained in the cells continues to
  move. Account for it separately from new inflow. See the
  [independent volume check](sandfilter-reference-cases.md#s02--local-deliveries-and-drainage).
- On the workstation show **Running** in green or **Paused** in red on a
  separate clock toggle. Keep the speed slider continuous. Changing the
  speed or inflow while paused leaves time paused.
- Match the [simulator dashboard](../../targets/simulator/web/dashboard.html)
  speed readout. Show measured fixture time per real minute, such as
  **15 min / real min** or **1 hr 30 min / real min**. Show **Measuring
  speed…** while collecting samples and **Paused** when stopped. Omit the
  requested rate and multiplier.
- Show the station's local weekday and date above the time, for example
  **Wed, Dec 23, 2026** above **5:30:31 PM PST**. Derive both lines from
  the same station instant and time zone, including after a clock handoff.
  Under the clock, show **Elapsed** since fixture startup in completed
  seconds, minutes, hours, days or weeks. Keep experiment time separate.
- With **Accelerated** selected, use ordinary inflow during demand, timed
  rests, any injected fault, manual OFF, MAN, A or B settings and physical
  recovery. Resume faster filling once the selectors return to AUTO and
  ALTERNATE, the last fault clears and the station recovers.
- Separate controls for timed multipliers and filling to the next rising
  float with a timeout remain future work. Return to normal inflow on
  completion of those operations. No occupancy editor or direct level setting.

## Panel selectors

On both stations, allow direct moves between any two positions on either
pump switch (AUTO, OFF, MAN) and on the alternating relay (A, ALTERNATE, B).
Allow moves at any water level, during a call or rest, with station power
off and during an experiment. Apply the move on the next station reading.
Publish one settled DAS word with no intermediate position. Show the
confirmed handle positions separately from the energized circuits. Let the
station wiring determine whether a motor runs. Preserve water, timer phase
and unrelated faults, including failed alternation.

Treat a hand setting as a panel control. Leave it in place through **Clear all**
and experiment cancellation. An active experiment or **Fail now** setting
on that handle ends when the operator moves it. Retire its deadline, mark
the active step done at the actual time and keep later steps scheduled.
A scheduled position takes over when due, even if the handle already
matches or a move arrives on the same reading. Clearing, cancelling or
expiring that hold returns the handle to AUTO or ALTERNATE unless the
operator has already moved it. Keep the planned choices in the saved
plan and log operator moves in station history even without a DAS change.

## Faults and recovery

Allow simultaneous faults. Reject contradictory states of the same component,
such as a float held both wet and dry. A pump and its current switch can fail
independently. Let the physical and electrical models determine the combined
effects, including cases where one failure hides another.

Each fault remains active until cleared by default, with its own optional
elapsed duration. Clearing or expiring one fault leaves the others and their
timers intact. Allow clearing a named failure or explicitly clearing all
active failures. Preserve water, controller state and other consequences through natural recovery.

**Lakeside exception.** High Water can trip the simulated well breaker.
Keep the modeled water reserve and loss of household supply. Automatically
reset the simulated breaker when the trip signal clears so unattended cycling
can resume. Record both events. This is a fixture convenience only. It makes
no claim about automatic restoration in the field.

Model a commissioned Lakeside interlock on the workstation. Present the
K3 switched voltage on IN9 and allow loss of the separate CB4 supply.
Keep High Water, trip voltage and actual breaker position distinct.
Keep the [native acquisition hold](../../hardware/README.md) in force.
The Pico in the Lakeside role keeps IN9–IN11 low until the additional input is
verified and released. Sand Filter uses IN9 and IN10 and keeps IN11 low.

| Fault | Required behavior |
| --- | --- |
| Pump fails to start | Preserve the electrical request and model absent motor current and delivery. |
| Pump runs without delivery | Retain motor current while removing that pump's flow. |
| Float stuck wet or dry | Hold the contact independently of water level. Let the controller respond. |
| Alternator, timer or selector | Model failed alternation and timer malfunction. Allow holds in OFF or MAN on each pump and A or B on the relay. |
| Current switch or sensing relay | Model the failed indication independently of the underlying equipment. Respect its supply path. |
| Station power loss | Use the browser to remove simulated station power. Continue inflow and model restoration. Test a real monitor power interruption separately by hand. |

Every commanded combination must have an identifiable cause. Show actual
modeled conditions separately from the commanded indications. The board
cannot confirm what reached the DAS.

## Graphical experiment planner

Use the same browser interface on both targets. Opening the page should be
enough to see the station, start it, introduce a failure and find the history.
Provide visible controls with plain names, a working example and short help
on the page. Require no command syntax, program editor or external service
to operate the fixture.

- Keep the layout stable at a given window size. Clock and speed readings,
  inflow changes, pump cycles, warnings and changing failure lists must leave
  the station, float scale and controls in place. Keep **Fail now** and the
  experiment controls within reach as entries change. Allow the waterline,
  float arms and equipment indicators to follow the model. Preserve scroll
  position, keyboard focus and edits during automatic refreshes. An operator
  must be able to finish a tap on the same control where it began.
- The **Tank and pumps** title bar replaces the inflow badge and separate
  Inflow panel with one toggle labelled **Inflow OFF** in red or **Inflow ON**
  in green. Place the live inflow selector beside it. Keep the workstation
  clock toggle on the same bar. Both buttons show the current state.
  Show actual filling behavior below the selection. During a scheduled
  pause with inflow enabled, keep **Inflow ON** green and show **Paused by
  experiment** with the time remaining. Keep both buttons easy to tap on
  a landscape iPad. Keep simulated cellphone instructions and the simulator
  shortcut in **Help**.
- **Controls** shows the current water level, floats, pumps, power, active
  failures and the next scheduled action. For Lakeside, follow the simulator's
  station layout, artwork and pump and dose terms. Show a moving waterline
  in **Floats**. Draw one vertical line of uniform width without ticks or
  height labels. Center the arms between the modeled rising and falling
  heights. Match the simulator's green range through
  Lead, fading to amber through Stop and Lag and red through Redundant Off
  and High Water. Keep the scale and colors fixed during a fault. A held
  float must move independently of the water. Show motor operation **In the
  tank**. Show net flow directly below the water column in **Floats**.
  Use the change in stored volume over the last
  completed station second, expressed in gallons per minute. Include actual
  inflow, delivered pumping and overflow. For Sand Filter count drainage
  when it reaches the tank. Show only the direction arrow and the rate to
  one decimal place in gpm. Use ↓ for a net gain and ↑ for a net loss.
  Omit the arrow when the reading rounds to **0.0 gpm**. Keep this reading
  independent of browser refresh and clock speed. In **Control Panel**,
  drive the blue lights and meters from the
  contactors, including when a motor fails to start. Show **Lead** ON or
  OFF, time left in **Dosing** or **Dose pause** in simulation time, and the
  pump selected for the next dose. Explain why Lead stays ON after the
  Lead float drops and how the Stop float ends the cycle. Explain
  suspended acceleration and recovery. Offer **Fail now** and direct
  repair. Separate physical state and panel indications. Show the twelve
  commanded outputs in **History**. Keep monitor warnings and cellphone messages in
  the simulator. Never use them to control the plan.
- **Experiment** opens with an empty draft on a fresh station.
  Offer the [Lakeside trials](../experiments/README.md) on both Lakeside targets.
  Include the separate Sand Filter 14-day trial on both Sand Filter targets.
  Include them in the installed Pico image so no external files or network
  service are needed. Loading a trial opens an editable copy. Keep the
  station and the last accepted plan unchanged until the operator starts it.
  Reject plans for a different station. Never replace a running experiment
  by loading a plan.
  Place the experiment state and controls above the scrolling steps. Show
  **Not started** and a red **Start experiment** button for a draft with
  steps. When inflow is off, label it **Start experiment & inflow**.
  Show green **Experiment running** and elapsed experiment time
  once the fixture accepts the plan. Show red **Experiment paused** when
  the workstation clock stops during a run. Give separate instructions
  for an inlet switched off by hand and a pause scheduled by the plan.
  Allow removal of every draft row, including the last, without changing
  the station. **Add failure** offers
  Pump 1 failing to start on its next call for ten minutes as the first
  example. Start or save a plan with 1 to 32 steps on either target. Show the
  step count. Keep the add and start controls accessible as the list scrolls.
  Enforce the same limit on live additions and imported plans. Choose equipment,
  an applicable failure, a start and a duration. Allow whole seconds, minutes,
  hours, days or weeks for delays and durations from one second through
  thirteen weeks. A day is 24 elapsed hours. A week is seven such days.
  **Until cleared** keeps an equipment failure active without a deadline.
  **Clear now** ends only that failure. Keep other deadlines unchanged.
  **Pause inflow** uses one row with a start and duration, alone or alongside
  failures. Show the time until the pause ends. Allow the operator to end
  it early on **Experiment**. Reject overlapping scheduled pauses. A pause
  starts and ends on schedule even when the operator has inflow off.
  Each row runs once. Inflow pauses always have a duration.
- **History** shows recent events and offers a single download for review.
  Distinguish the requested actions, actual changes and observed messages.

| Start | Meaning |
| --- | --- |
| Now | Pause inflow before the next second of filling. Apply electrical failures on the next observation. |
| After | Count from the original experiment start, including after a live edit. Reject a delay that has passed. |
| At time | Use the next occurrence of that local simulation time. Show the countdown to the accepted deadline. |
| Next pump call | Wait for a new electrical request for the chosen pump, even if it is already running when armed. Apply the failure before publishing the observation for that call. |

Start on the existing station. Accept the entire plan and enable inflow at
its selected rate in one operation. Apply an immediate pause before the
first second of filling. Loading or rejecting a plan leaves inflow alone.
Preserve water level, pump selection, controller timing and unrelated faults.
The workstation may accelerate or
pause the station and connected simulator together. The physical fixture runs
in real time. Inflow choices change only the incoming water.

Default a new experiment to the current station choice. Allow a separate
**Experiment inflow** choice in the draft. Once started, the title bar
changes the running experiment's choice. Retain that choice in saved plans.
Restore the previous station choice when the plan ends or is cancelled,
including when the operator removes the last pending step.

While a plan is active, including when the workstation clock is paused,
require confirmation before a manual stop or a change of inflow rate.
Show the current and proposed rates. Reject stale confirmations. Dismissing
the prompt leaves the station and saved plan unchanged. Resuming inflow,
scheduled pauses and ordinary controls outside a run need no confirmation.
A confirmed stop lasts until the operator enables inflow or starts another
experiment. Neither a reconnection nor the end of a pause reopens the inlet.

Run the accepted schedule on the fixture with the browser closed. Show a
countdown until each start or clearance, or identify the pump call being
awaited. Reconnecting restores the live view. Allow pending failures to be
added, changed or removed, active ones to clear early and independent manual
controls to continue. Reject overlapping failure holds on the same component,
including an uncertain future call. A [panel move](#panel-selectors) does
not reserve equipment. Validate the complete change on the fixture before
applying it. Explain errors and reject stale edits without automatic retries.

Finish when the last step ends. Cancellation drops pending actions and
clears only the experiment's active failures and pauses. Keep unrelated manual holds,
station operation and recovery intact. Allow another plan on the same run.

Save and reopen the equipment and timing choices as a portable file.
A saved plan contains no operator commands or executable text. On the Pico,
retain the most recently accepted plan across restarts for inspection and
download only. A file alone cannot recreate previous physical conditions.
For reconstruction, preserve actual elapsed changes, starting conditions,
fixture revision and household inputs. Keep commanded transitions, electrical
readings and monitor history separate. See [transfer and replay](experiments.md)
for the present limits.

## Workstation connection

The browser-visible development simulator is the workstation fixture's only
monitor destination. Choose Lakeside, Sand Filter or both. Each selected
monitor reads its station's raw DAS commands through its own decoder.
Use the simulator's existing text link and cellphone. The workstation
fixture must operate independently with no embedded monitor, duplicate
messages, automatic assessment or monitor feedback. Reserve isolated
receivers for automated tests. Exclude the connection software and the
entire source bar from the Windows installer.

Make the active source and time control clear. Prevent competing hydraulic
edits while linked. Keep an unselected monitor on its local model. Preserve the
monitor session when switching. Pause the simulator on missing readings,
report the interruption and never substitute local signals silently. See the
[workstation procedure](experiments.md#watch-the-simulated-cellphone).

The development simulator has one clock for both monitors. Use that shared
pace on the workstation and label it on each page. Both station models
advance one second per poll. Reject a gap in either selected history before
delivering the pair. Keep independent station inflow, faults, revisions,
plans and exports. Reject plans for the other station. Neither hydraulic
model supplies the other. Physical fixtures retain independent clocks.

On the workstation, support the same fixture session on a landscape iPad
through the existing home Wi-Fi gateway at `/fixture/` and `/fixture/sandfilter/`. Keep both navigation
links on that gateway for Wi-Fi users. Retain the local browser and console.
Opening, refreshing or closing the page must leave the experiment running
as configured. Reject stale edits from either device. Keep the clock handoff
and raw DAS endpoints private to the workstation.

Support [testing the Pico appliance](experiments.md#real-time-appliance)
from the same iPad without a physical board. Run the packaged software
under Unix MicroPython with workstation substitutes for board services.
Identify the real-time trial clearly. Give it independent station state
and storage. Opening it must never switch the simulator's input source,
alter a running workstation experiment or drive physical outputs. Use the
same portable plans across both sessions.

### Clock handoff

When **Use fixture** succeeds, both workstation stations adopt the
simulator's current simulated date, time and time zone at the first linked
DAS reading. Leave the simulator clock, monitor history and subscriptions
intact. Record the fixture's elapsed second and both calendar readings with
their zones in fixture history. Preserve earlier timestamps.

Keep the fixture's water level, pump selection, dose timers, inflow, faults
and experiment in progress. An accepted **At time** start keeps its remaining
countdown. Use the adopted calendar for new or explicitly rescheduled starts.

The fixture keeps its run or pause setting and controls the pace thereafter.
Advance the simulator one second for each elapsed fixture second. Both views
must show the same local time for the same reading. Reopening a page or
catching up after a brief interruption must never set the clock again.

**Return to simulator** pauses the simulator. The fixture keeps its adopted
calendar and runs independently under its own controls. A fresh connection
adopts the simulator's then-current time again. This handoff applies only
to the workstation. The Pico obtains its own internet time and zone.

## Operation and records

- Set up Wi-Fi in [Bench Test](experiments.md#leave-the-pico-ready-for-assembly).
  After commissioning use [fixture setup](experiments.md#fixture-setup).
  Preserve credentials locally through routine
  package changes. Exclude them from Git, packages, browser responses and
  exports. Permit outbound time and zone lookups without sending station data.
  For station maintenance use **Fixture-####** for either role. Set up one box at
  a time. Open setup on first use when no network has been saved.
  Keep setup separate from station operation and hold fitted outputs low.
  A dropped connection must never start setup. No remote access service
  or browser login. Anyone with network access to the station can operate it.
- Serve the interface from the Pico. Use DHCP and station-specific local
  names if straightforward. Target landscape iPad Safari. The station view
  shows equipment, water, faults and controls. The engineering view shows
  controller state, timing, all twelve commands, fault duration and fixture
  health. Reading either view or downloading history must leave operation
  undisturbed. Losing Wi-Fi or closing Safari must leave the run intact.
- Keep as much compact rolling event history as practical in internal flash.
  Download a self-describing file for independent interpretation. Include
  station and run identity, startup, revision, clock references, significant
  physical changes, channel transitions, fault changes and reset reason when
  available.
  No fixed retention period, external storage or historical charting required.
- Collect automatic notices independently through the [Test Recorder](experiments.md#test-recorder).
  Compare receipts with fixture history offline. Keep the recorder separate
  from the fixture, production monitor and existing problem history.
- Use a hardware watchdog for stalled simulation. Follow ordinary startup
  after a reset. Wi-Fi loss alone must never cause a reset.

## Verification independence

**The fixture must simulate the physical station independently of the
production monitor's interpretation of that station. Shared implementation
must never serve as the sole evidence of its own correctness. Verification
must be capable of detecting incorrect shared assumptions, configuration
errors and implementation defects.**

- Derive electrical stimuli from the station drawings, component behavior
  and fixture wiring. Never use the monitor's channel assignments, decoding,
  diagnostics or warning thresholds to generate or adjust those stimuli.
  Compare the two mappings independently before accepting a package.
- Reuse desktop simulation and presentation code where practical. Identify
  which assumptions, data and routines each check shares with what it tests.
  Verify the shared parts against independent evidence. Agreement between
  two users of the same calculation establishes consistency only.
- Establish expected terminal states and transitions from reviewed drawings,
  component specifications and available measurements before comparing
  software results. Derive expected monitor responses separately from
  approved requirements. Preserve discrepancies and unverified assumptions.
  Demonstrate that checks detect representative deliberate errors.

## Engineering and acceptance

Derive drawn settings and connections from KiCad where practical. Check
shared component behavior and resulting signals against the schematic-derived
models. A relevant drawing change must regenerate the affected inputs or fail
verification pending reconciliation. Keep installed facts and simulation
estimates distinct.

Verify the [Lakeside](lakeside-reference-cases.md) and
[Sand Filter](sandfilter-reference-cases.md) cases independently. Check
electrical delivery at each DAS before testing the monitors together.
Assess each production monitor against those stimuli, including whether
healthy acceleration causes unintended warnings. Establish long-term
confidence through ordinary qualified lab use without a prescribed
endurance period. Neither software checks nor a successful run authorize unattended
hardware operation.
