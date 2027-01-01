# DAS bench fixture

[Parts and sources](PARTS.md) · [Assembly and test guide (PDF)](pcb/output/pdf/das-fixture-assembly-and-test.pdf) ·
[Test Recorder](docs/experiments.md#test-recorder) · [Open work](TODO.md)

A bench fixture supplies a physical monitor with the signals it would
normally receive from a septic station. The [lab plan](docs/appliance-requirements.md#two-independent-fixtures)
uses two independent K.9 fixtures, one per monitor. Each simulates its own
water supply, controller and faults. Only the monitors communicate with
each other.

One Pico package runs either [Lakeside](docs/lakeside-reference-cases.md)
or [Sand Filter](docs/sandfilter-reference-cases.md). Choose the station when
installing its software after the assembly tests. A later [station change](docs/experiments.md#fixture-setup)
clears local history and saved experiments. Each station
has its own built-in plans and a matching workstation model.

The default build leaves the command pins untouched. Only the
[supervised K.9 build](docs/experiments.md#supervised-k9-image) drives
them during station operation. For assembly use the USB-installed
[Bench Test mode](docs/experiments.md#leave-the-pico-ready-for-assembly).
Start with a new Pico. Join **fixture-build** on a phone, tablet or Wi-Fi
computer to give the Pico your private Wi-Fi settings. On that private network, open
[http://fixture-build.local/](http://fixture-build.local/). Bench Test
starts with all twelve commands off and needs no station.
See the [first Pico checks](docs/feasibility.md#bench-test-sequence)
for the iPad result and the limits of the USB-only check.

To try either station without hardware,
[start the Pico trial](#real-time-pico-trial). For accelerated experiments
and the simulated cellphone, [run the workstation session](#workstation-session).
For saved plans and disconnected Pico checks, see [experiment transfer and replay](docs/experiments.md).
Choose **Experiment → Built-in plans → Load 14-day trial** on either station.
Lakeside also offers a shorter High Water test. Review the steps before starting.
See [monitor trials](experiments/README.md) and the
[short iPad checklist](experiments/README.md#short-ipad-checklist) for what to check.
For a physical build, start with [parts and bench supplies](#physical-fixture).

| Directory | Contents |
| --- | --- |
| [fixture/core](fixture/core/) | Station physics, controller, faults and timed controls shared by both targets |
| [fixture/web](fixture/web/) | Shared station display, graphical experiment planner and history |
| [fixture/targets](fixture/targets/) | [Workstation](fixture/targets/workstation/adapter.py) and [Pico](fixture/targets/pico/adapter.py) adapters |
| [simulator_link](simulator_link/) | Optional input adapter and controls for the development simulator |
| [tools](tools/) | Launcher, schematic checks and Pico package preparation |
| [experiments](experiments/README.md) | Ready-to-load station plans and independent review criteria |
| [tests](tests/) | Independent cases, adapter checks and [example inputs](tests/examples/) |
| [docs](docs/) | Fixture requirements, engineering assessment and experiment instructions |
| [pcb](pcb/) | K.9 design, fabrication files and supervised checks |
| [enclosure](enclosure/README.md) | Printable K.9 case, booster carrier and unpowered fit checks |

## What each test can establish

Choose the check that observes the behavior in question. Follow
[Verification independence](docs/appliance-requirements.md#verification-independence)
when comparing expected and actual results.

| Environment | Evidence from a successful check |
| --- | --- |
| Ordinary simulator | What a household or administrator can see and do with simulated equipment and phones |
| Accelerated paired simulator | Decisions, deadlines and message ordering under a shared virtual clock |
| [Workstation fixture](#workstation-session) | How the monitor interprets raw DAS words generated independently of its decisions |
| [Recorded input replay](tools/check_paired.py) | How successive monitor versions respond to the same sequence of inputs |
| [Threaded service tests](../docs/architecture.md#runtime-ownership-and-synchronization) | How real workers interact during the specific delays, failures and shutdowns exercised |
| [Physical Pico fixture](#physical-fixture) | How the router reads the actual DAS when the commanded electrical changes are verified at the inputs |
| [Installed station](../docs/engineering/hardware-bring-up.md) | Performance with the site's actual equipment, wiring, power and cellular service under the conditions checked |

A simulator can show that a warning was prepared. Use the separate
[Test Recorder](docs/experiments.md#test-recorder) to check which texts
arrive during physical trials. An accelerated run cannot establish native
thread timing or electrical delivery.

## Physical fixture

Before ordering, check the [fixture parts list](PARTS.md). The DigiKey
order includes the booster’s J1 adapter. Set aside a separate
[USB-A wall charger and spare cable for J8](PARTS.md#j8-charger-and-cable).

Use the [assembly and test guide](pcb/output/pdf/das-fixture-assembly-and-test.pdf)
before soldering. Print at 100% on Letter paper. Use long-edge binding for
duplex. Use the progress table on the first page to resume. Pages 10–12
take a new Pico from the first USB connection through a practice run with a
[workstation assistant](docs/experiments.md#assembly-assistant). After
unplugging USB, start assembly on page 13. The builder operates the controls
and takes the readings. Start the
[router and serial checks](../docs/engineering/hardware-bring-up.md#icr-3241w-bench-sequence)
with the booster disconnected. The native release needs the verified port.

Review the [Rev K.9 design](pcb/README.md), [single-sheet PDF](pcb/output/pdf/das-fixture.pdf),
[assembly PDF](pcb/output/pdf/das-fixture-assembly.pdf) and [full BOM](pcb/BOM.csv).
Compare the [DigiKey components](PARTS.md#digikey-parts), [stock parts](pcb/README.md#preliminary-cost)
and [bare board](PARTS.md#bare-board) with the [schematic](pcb/das-fixture.kicad_sch).
Check [U10 orientation](pcb/README.md#u10-orientation) before fitting the reference.

Check both shutdown paths and [recovery after overload](pcb/assembly-and-test.md#9--check-overload-shutdown-with-the-dvm)
before connecting the Omnixie. Verify all twelve outputs on dummy loads before connecting the DAS.

The fixture is intended to exercise the real ICP DAS M-7058D-16-G and
Advantech monitor over long simulated septic cycles without leaving a
laptop attached. The DAS keeps its own bench supply and the monitor reads
it over RS-485. Use only on an isolated bench. Keep the hazardous DC circuit
and the DAS terminals enclosed. Never connect the fixture to either station.

## Software Development

Read the [approved appliance requirements](docs/appliance-requirements.md) and
[engineering feasibility assessment](docs/feasibility.md) before planning firmware.
Use the [independent Lakeside reference cases](docs/lakeside-reference-cases.md)
for expected terminal states, timing and fault comparisons.
Both targets run the same source for each station. The appliance also has its own
browser server, calendar and rolling history. Workstation trials always
run disconnected. The separate development ZIP still supports fixed replay
checks. Board operation and electrical delivery await verification.

### Real-time Pico trial

From `septic/`, start either or both. On the iPad, replace **/welcome**
in the usual simulator address with the path below.

| Station | Start | Laptop | iPad path |
| --- | --- | --- | --- |
| Lakeside | `./start_fixture --pico` | [Lakeside](http://localhost:8092/) | `/pico/` |
| Sand Filter | `./start_fixture --pico sandfilter` | [Sand Filter](http://localhost:8093/) | `/pico/sandfilter/` |

Look for the station name, **Pico trial · Real time** and **Outputs disconnected**.
Each clock runs while the computer stays awake.

1. On **Station**, choose **Accelerated** beside **Inflow OFF**. Tap
   **Inflow OFF** to start filling. At Lakeside the first healthy pump call
   takes about five minutes. At Sand Filter, watch **Filter** as batches
   travel for 30 minutes and then drain into the tank.
2. Tap **Experiment** and **Add failure**. Try **Now** for 30 seconds.
   Choose **Start experiment**. Return to **Station** to watch the countdown.
3. Close the tab. Reopen it after the failure clears and choose **History**.
   Check both events, the commanded DAS word and any late or missed readings.

Each trial has its own tank, time and history. Neither feeds the simulator.
Use **Save plan** and **Open file** to transfer steps between a trial and
the same station's workstation fixture. Through the home gateway, **Help**
links the two pages. Starting the trial again leaves it running.
Use `./stop_fixture --pico` for Lakeside or `./stop_fixture --pico sandfilter`
for Sand Filter. The other trial keeps running. A fresh start has inflow off, no failures and no active
experiment. **Experiment → Last plan** loads a copy for review.

Use Linux or WSL with Python 3.10 or later, tmux, IANA time-zone data and
the Unix `micropython` interpreter. On Ubuntu with these packages available,
install them with `sudo apt install tmux tzdata micropython`. The launcher
also recognizes an extracted Ubuntu x86-64 runtime under
`septic/.local/pico/runtime/usr`. See [appliance operation and USB setup](docs/experiments.md#real-time-appliance).

### Workstation session

Use Python 3.10 or later and `tmux` under Linux or WSL. On Ubuntu the
package is available with `sudo apt install tmux`. From the repository
root, start both stations in the same directory as the simulator commands.

```sh
cd septic
./start_fixture --non-interactive
```

Open [Lakeside](http://localhost:8090/) or [Sand Filter](http://localhost:8090/sandfilter/).
The other station's name opens its page in a new tab. Both start with
**Inflow OFF** and one running workstation clock. Speed and pause affect
both stations. Inflow, failures, plans and history are separate.
Starting either plan resumes the clock. Stopping the workstation fixture
discards both runs. The console controls Lakeside and the shared clock.

To test the monitors together, configure both in the development simulator.
Choose **Both stations** and **Use fixture** before starting the
[paired trial](experiments/README.md#sand-filter-and-paired-trials).
A separate station can also supply just its own monitor.

**From an iPad on the same home Wi-Fi**, use the workstation's existing
simulator address and replace `/welcome` with `/fixture/` or `/fixture/sandfilter/`. You can also
choose **Open fixture** in the connected simulator. In the fixture, choose
**Help** and **Open simulator** to go back. Both devices control the same
run. If the other device changed a setting while you were editing, reopen
the form to review the latest state. Closing either tab leaves the run alone.
See [workstation Wi-Fi access](docs/experiments.md#workstation-wi-fi-access).

Both title bar buttons show their current state. Tap either to change it.

- Tap green **Running** to freeze the fixture and linked simulator. Tap
  red **Paused** to resume. Slide right to go faster. The readout shows
  how much fixture time passes per real minute. The simulator may take
  longer to process readings.
- **Elapsed** under the clock counts fixture time since startup. The
  experiment has its own timer. Connecting to the simulator can change
  the calendar without changing either timer.
- Tap red **Inflow OFF** to enable the selected inflow. Tap green
  **Inflow ON** to stop incoming water. Pumps and timers keep working while
  the clock runs. During an experiment you must confirm a manual stop
  or rate change. You can turn inflow back on with one tap.
- Choose inflow next to the switch, even without an experiment. **Normal**
  follows the four homes. **Accelerated** shortens the wait between healthy
  pump cycles. **Heavy usage** supplies 10 gallons per minute even during
  failures and dose pauses. It can trigger warnings. All three respect
  scheduled pauses. The simulated well limits supply only at Lakeside.
- To stop incoming water for a set time, choose **Experiment**, then
  **Pause inflow**. Set a start and duration and choose **Start experiment**.
  The countdown shows how long the pause lasts. **Inflow ON** stays green
  during a scheduled pause. **Inflow OFF** keeps water off after it ends.
- For a first trial, open **Experiment**. Choose
  **Add failure** and keep the suggested Pump 1 failure. Set **Experiment
  inflow** to **Accelerated** and press **Start experiment & inflow**.
  If inflow is already on, press **Start experiment**. The previous station rate
  returns when the experiment ends.
  A plan can contain up to 32 steps. At **1 hr / real min**, a ten-minute
  hold lasts ten real seconds. Check **History** for the failure and DAS
  changes. See the simulator cellphone for the monitor's response.
- The **Duration** list includes days and weeks. Choose **Until cleared**
  to keep a failure active. Tap **Clear now** on its row to end it.
- **Save plan** keeps the choices for another trial. **Download history**
  preserves evidence of what happened. Closing the tab leaves the station
  running. Reopening it shows the current experiment.

On **Station**, follow the waterline in **Floats**. Green on the float tree
shows the usual range. Amber and red mark the approach to the upper and
lower limits. Each float switches off below the level where it switched on.
Between those points it keeps its previous position. Tap a float or pump to try a
failure. Tap again to clear it. A held float can disagree with the
water level. In **Control Panel**, the blue lights and meters show which
pump the panel called for. Check **In the tank** to see whether it started.
The net flow below the water column shows how fast the tank filled (↓) or
emptied (↑) over the last station second, in gallons per minute.
The arrow disappears when the rate rounds to **0.0 gpm**.

Move either pump switch directly between **AUTO**, **OFF** and **MAN**.
Tap **A**, **ALTERNATE** or **B** on the relay. You can do this during
an experiment, even with station power off. A move ends any active setting
on that handle. [Later steps still run](docs/experiments.md#move-the-panel-switches).

**Lead** stays **ON** until the Stop float drops. That explains why a pump
can restart below the Lead float. The timer counts down **Dosing** or
**Dose pause** in station time. Stop can end the cycle early. **Next dose**
shows which pump the alternator will request next. Choose **History**
and select **DAS** to see the output changes.

To watch the existing paired monitor respond, [connect the simulated
cellphone](docs/experiments.md#watch-the-simulated-cellphone) **before**
starting the experiment. The source bar in the simulator identifies who
supplies each station's readings. The fixture adopts simulator time once
at connection and controls the pace thereafter. Find **Open simulator** in
the fixture's **Help**.

The fixture server listens on the workstation's loopback address. The
home Wi-Fi gateway uses the default port 8090. Use `--port 8091` for a
different local-only port on a new session. Only the workstation has a
pause button and acceleration. The connected simulator processes one
observation per station second at every speed. Changing speed while paused
selects the next pace. A manual fault change while paused takes one observation.
Starting a plan resumes a paused clock. **Fail now** applies a manual fault.

**Optional terminal.** Use `./start_fixture` to start with the console or
rejoin the same run. Type `detach` to leave the session running while the
workstation stays awake. The console operates Lakeside. Clock commands apply to both stations.

For repeatable development checks, type `manual` to stop automatic polling.
Type `realtime` to resume in place. Time spent paused adds no water or
elapsed seconds. Detaching and reconnecting preserve the chosen clock mode.
The workstation shortcut `advance` advances station time once and
retains the mode. Only the workstation offers these clock controls.

To end the run, enter `quit` at the fixture prompt or use the following
command from a shell in `septic/`. Both discard the temporary state of both stations.
If connected, the simulator pauses until you return to local control.

```sh
./stop_fixture
```

| Shell command in `septic/` | Effect |
| --- | --- |
| `./start_fixture --non-interactive` | Start in the background. If a run exists, leave it untouched and return `APPROVAL_REQUIRED` with exit code 2. |
| `./start_fixture --replace` | Check that a fresh fixture can initialize, then end the old run and start over. Add `--non-interactive` to stay detached. |
| `./start_fixture --seed 57` | Start a new run with a busier repeatable household schedule. The default seed is 1. |
| `./start_fixture --demo` | Run a separate short demonstration and exit. Any open run stays intact. |

The [launcher](tools/launcher.py) keeps one private terminal session per checkout.
The simulator, other terminal sessions and direct invocations of the
[workstation adapter](fixture/targets/workstation/adapter.py) stay independent.

#### Short demonstration

```sh
./start_fixture --demo
```

The demo uses manual time and starts at 35 inches in Standby. Accelerated fills to Lead in
315 seconds of simulated time. Pump 1 draws current and the DAS word
becomes `0x15C`. At 361 seconds the demo interrupts the motor circuit for
15 seconds. The word changes to `0x14C` while the request stays active.
At 376 seconds Pump 1 starts again and the word returns to `0x15C`.
The terminal demo runs separately from the browser simulator.

#### Try two faults together

In a fresh `./start_fixture` session, connect the simulator and try a failure
hidden by a second fault. Expose it without restarting the monitor.

```text
manual
exercise
advance 6m
fail cs1 closed
fail pump1 no_start
advance 1m
status
restore cs1
advance 5s
status
restore pump1
advance 3h
status
quit
```

At the first `status`, both motors are stopped (`00`). The DAS word still
indicates Pump 1 is running because the current switch is stuck closed.
Compare the water pumped and DAS word with what the simulator's monitor
reports on the cellphone after each repair. The fixture never uses the monitor's answer to change
the station.

| Command | Effect |
| --- | --- |
| `normal`, `exercise` or `heavy` | Enable Normal, Accelerated or Heavy usage in place. To change rate during a run, add `confirm`, for example `heavy confirm`. |
| `manual` or `realtime` | Pause or resume automatic polling without changing the inflow mode or resetting the run. |
| `advance 20m` | Run both clocks forward one second per poll. Use whole seconds, minutes, hours, days or weeks with `s`, `m`, `h`, `d` or `w`. |
| `faults` | Show available components and fault names. |
| `select switch1 man` | Set `switch1` or `switch2` to `auto`, `off` or `man`. |
| `select alternator b` | Set the relay to `a`, `alternate` or `b`. |
| `fail power off 30s` | Interrupt station power for 30 seconds. A connected monitor continues sampling. Omit the duration to hold a fault until repair. |
| `restore pump1` or `restore all` | Clear one or all faults. Keep the water level, other timers and observation history. |
| `status` or `help` | Inspect the session or list commands without changing either clock. |
| `detach` | Return to the shell and keep the run open. Reconnect with `./start_fixture`. |
| `quit` | End the session and discard its temporary station history. |

Each accepted selector or fault command takes effect on the next one-second poll.
In manual time the command advances that single poll. Rejected commands
leave the station and polling schedule intact.
The clock starts at 6 a.m. Pacific on January 5, 2026. Accelerated raises
idle filling to one gallon per second, stopping at each rising threshold.
It uses ordinary inflow during demand, timed rests, faults, recovery and
manual OFF, MAN, A or B settings.
Heavy usage continues at its fixed rate until paused or the well reserve
runs out. The console commands are for development only.

### What the workstation checks

[Fixture preparation](tools/fixture_inputs.py) checks both saved drawing
fingerprints against the [reviewed sources](docs/lakeside-reference-cases.md#evidence-and-scope).
It reads the timer annotation, locates controller pickoffs by terminal and
checks all twelve K.9 output paths through their connectors. A drawing
change stops startup pending review. Reconcile changed connections, logic
and independent cases before updating the fingerprints.

The [Lakeside](fixture/core/lakeside.py) and [Sand Filter](fixture/core/sandfilter.py) models resolve contacts, motor current, flow
and sensing separately. The [shared session](fixture/core/session.py) settles
all changes at each second before delivering one twelve-bit command word.
The workstation publishes current inputs and a compact sequence of changes.
The development simulator decodes each raw word with its own acquisition map.
The link carries only DAS words, their sequence numbers, run and format identifiers
and clock information. Each switch starts a fresh confirmation sequence.
Operator actions, water levels, failures and pump models stay in the fixture.
The only return message is the calendar handoff. The fixture rejects extra fields.
At Lakeside the workstation adds [K3 voltage on IN9](docs/lakeside-reference-cases.md#commissioned-workstation-input).
The Pico in the Lakeside role uses the current nine-input release. At Sand Filter,
IN9 and IN10 are the primary and Lag requests. IN11 stays low on both. The fixture runs no monitor and has no access to the simulator's
warnings, settings or texts. A [test receiver](tests/bench_monitor.py)
exercises the decoder and monitor only in isolated automated tests.
Use [Input confirmation](experiments/README.md#input-confirmation) for
High Water pulses and [Alarm confirmation](experiments/README.md#alarm-confirmation)
to compare a brief overlap with a sustained Sand Filter low level.
Use [Recovery at the text deadline](experiments/README.md#recovery-at-the-text-deadline)
to bring High Water back just as either station would send an all-clear.

Run the focused checks from the repository root.

```sh
cd septic
python3 -B -m unittest discover -s bench-fixture -v
```

- [Reference tests](tests/test_lakeside.py) check L01–L13 against hand-entered
  words and water balances. The controlled L01 calculation uses 27 gpm.
  Actual runs use the desktop household schedule, tank estimates and pump
  curves. These shared estimates still need field evidence.
- [Sand Filter checks](tests/test_sandfilter.py) cover S01–S13, including
  independent filter loading, timer interruption, masked failures and
  the difference between motor current and contactor operation.
  [Preparation](tools/sandfilter_inputs.py) checks the Sand Filter sources.
- [Selector tests](tests/test_selectors.py) check direct changes under load,
  unpowered moves, step timing, cancellation, replay and the monitor's
  response to brief and sustained motor current.
- [Planner tests](tests/test_planner.py) exercise admission, ownership, timing,
  disconnected transfer and the first missing-current observation. With
  Playwright and Chromium installed, run `python3 -B bench-fixture/tools/check_browser.py`
  in `septic/` for a separate private browser session.
- [Target tests](tests/test_targets.py) check all 512 nine-input Lakeside
  words on simulated pins and through the production decoder. They compare
  the packaged schedule with the desktop generator and test clock wrap,
  missed deadlines, replay and package isolation.
- [Appliance tests](tests/test_appliance.py) cover civil time, schedule
  alignment, admission, missed readings, interrupted storage and USB setup
  with substitutes for hardware. They check Sand Filter's 2,048 possible
  input words on simulated pins and the S04 Lag sequence through the appliance.
  With Unix MicroPython, Playwright and
  Chromium installed, run `python3 -B bench-fixture/tools/check_pico.py`
  from `septic/` to exercise both roles of the same package through a private
  Wi-Fi gateway with disposable files and a landscape touch browser.
  Restarting one must leave the other running.
- [Fixture setup checks](tests/test_setup.py) cover setup admission,
  failed joins, handoff and recovery during a role change. Run
  `python3 -B bench-fixture/tools/check_setup.py` from `septic/` with
  the same browser and Unix MicroPython dependencies to exercise the forms
  and both built-in plans on disposable storage.
- [K.9 tests](tests/test_k9.py) run the fixture startup code with simulated
  pins. They check the initial commands, operation without Wi-Fi, pump and
  timer transitions, shutdown and interrupted USB updates.
- [Rehearse two weeks of history](docs/experiments.md#rehearse-history-retention)
  under Unix MicroPython. Check both normal operation and the original
  14-day plans against independent observations of the simulated pins.
- [Workstation tests](tests/test_workstation.py) compare selected transitions with
  the drawing solver and desktop model. They also check each decoded bit,
  monitor warnings, recovery, meters and session isolation. Paired replays
  fix the DAS words and peer outage times before launching the monitors.
  They check household texts for a missed start, power loss during High Water
  and the Sand Filter fallback after a lost relay. In L01 the
  modeled pumps run for 430 and 270 seconds. The monitor credits intervals
  with current at both ends. At one-second polling that gives 428 and
  269 seconds over two starts and one start respectively.
- After supply loss the fixture and desktop restart with Pump 1. The
  drawing solver retains its selection. [L11](docs/lakeside-reference-cases.md#l11--loss-of-station-power)
  permits either first pump pending field evidence. Contradictory float
  inputs and Lag with a locked selector remain provisional.
- [Simulator link tests](tests/test_fixture_input.py) check source switching,
  clock synchronization and isolation from live runs.

For the optional live connection, run `python3 -B bench-fixture/tools/check_connection.py`
with the same browser dependencies. This uses private ports and a simulated
subscriber. It checks the real simulator cellphone, switching, stale controls,
browser closure and a lost fixture connection.

Run `python3 -B bench-fixture/tools/check_wifi.py` with the same dependencies
to check tablet navigation, live changes, stale edits, history downloads and
access restrictions using a private gateway and temporary stations.

Workstation history includes a frozen `generating_inputs` recipe and its
`fixture_sha256`: physical parameters, household seed and settings, initial
calendar and controls, plus named source and drawing hashes. Later operation and
calendar handoff do not rewrite that starting recipe. The
[provenance checks](tests/test_provenance.py) distinguish changed pump rates,
geometry, timing, household inputs and source evidence. See
[history downloads](docs/experiments.md#plan-a-trial) for their limits.

The independent fixture session requires no device, live service, subscriber
list or paired simulator.
It exercises a decoded reply at each simulated second. RS-485 transport,
electrical delivery, sampling jitter, SMS delivery, Pico resources and
unattended operation still need separate checks.

### Physical board limits

The Pico drives commands on GP0–GP11 and reads the [SETUP button](enclosure/README.md#external-setup-button) on GP21. Start with all commands low. The
booster can start whenever the dedicated 5 V adapter powers J1, even
if the Pico is absent or halted. Its local protection can trip and
[restart automatically](pcb/README.md#automatic-recovery) while the Pico
keeps running. The Pico receives no indication of a trip or a low rail.

Show commanded channels separately from observations at the DAS. Compare
the monitor readings with the requested pattern during qualification.
The charger at J8 or the Pico USB port can keep commands active while
J1 is off. The relays need J8 power. Clear commands before cycling
either supply. See the [supply and shutdown notes](pcb/README.md#supply-and-shutdown).

See the remaining board and monitor checks in
[TODO](TODO.md).
