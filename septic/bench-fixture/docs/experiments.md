# Fixture experiment transfer and replay

[Fixture overview](../README.md) · [Shared core and adapters](feasibility.md#workstation-and-pico) · [Planner requirements](appliance-requirements.md#graphical-experiment-planner)

## Plan a trial

Start the [workstation fixture](../README.md#workstation-session) and open
[Lakeside](http://localhost:8090/) or [Sand Filter](http://localhost:8090/sandfilter/).
The two stations share a workstation clock, but each has its own inflow.
Starting a plan enables inflow for that station. To run without a plan,
tap **Inflow OFF**. Tap **Running** to pause the shared clock and **Paused**
to resume. See [paired trials](../experiments/README.md#sand-filter-and-paired-trials)
when coordinating both stations.

Set inflow on **Station** beside the switch. The same choices work on the
Pico trial. You can change them at any time without resetting the tank.

| Setting | When to use it |
| --- | --- |
| **Normal** | Watch the four homes follow their daily schedule. |
| **Accelerated** | Reach the next pump cycle sooner. Ordinary household use resumes during dosing, timed rests, failures, recovery or a manual OFF, MAN, A or B setting. |
| **Heavy usage** | Test sustained demand at 10 gallons per minute, even during failures. Expect possible warnings. At Lakeside, High Water still trips the simulated well and limits inflow to the remaining reserve. |

At Lakeside, from a fresh 35-inch tank, **Accelerated** reaches the first healthy pump
call in 5 minutes 15 seconds. With both pumps failed from the start,
**Heavy usage** reaches Lead in 31 minutes 30 seconds, Lag in 52 minutes
30 seconds and High Water in 63 minutes. These times assume continuous
inflow and an uninterrupted clock.

For a quiet interval, choose **Experiment** and **Pause inflow**. For example,
choose **After** two hours and a duration of 30 minutes. All four homes stop
adding water during that half hour. Pumps and timers continue. The fixture
skips that water permanently. **Inflow ON** respects the remaining pause.
**Inflow OFF** keeps water off until you enable it or start a new plan. Choose **End pause**
on the experiment to finish a pause early. A pause can be the only step.

Choose **Experiment** and **Add failure**. Try the suggested Pump 1
failure on its next call, or choose different equipment and a duration.
Use **×** to remove any draft row, including the last one.
Add up to 32 steps. Scroll the list to review them. For example, choose Pump 2,
**Runs without flow**, **After** two hours, for ten minutes. Each delay
counts from the start of the experiment. Rows may overlap on different equipment.

Choose seconds, minutes, hours, days or weeks for the delay and duration,
up to 13 weeks each. A day always lasts 24 fixture hours. For an open-ended
failure, choose **Until cleared** from the **Duration** list. Tap **Clear now**
on the active row to end just that failure. Other equipment can still fail
or recover on schedule. Clear an open-ended failure before planning another
on the same equipment. Inflow pauses always have an end time.

**Experiment inflow** starts with the station setting. Choose a different
one for this plan if needed. Tap **Start experiment & inflow** if the switch
is off or **Start experiment** if it is on. A pause set for **Now** takes
effect before the first second of filling.

During a run, the title bar asks you to confirm a stop or rate change.
Choose **Keep inflow ON** or keep the current rate to leave the run alone.
Tap **Inflow OFF** to resume immediately, subject to any scheduled pause.
The previous station rate returns when the experiment ends.
A step waiting for a pump call may wait indefinitely with
inflow off. Change the workstation speed at any time. Reconnect
to watch countdowns, edit or remove a pending failure or clear one early.
Removing the last pending failure leaves the station running.
**Cancel experiment** ends only the failures and inflow pauses it owns. The station continues
running after cancellation or completion. Use **Edit & repeat** for another trial.

For a prepared trial, choose **Experiment → Built-in plans**. The selected Pico
role and its matching workstation page include the same
[station trials](../experiments/README.md). Save a draft you want to keep before loading a
different plan. You can edit a copy without changing the built-in plan.

During a run, **Station** keeps the current step in a fixed window.
Two recent steps appear above it and up to three upcoming steps below.
Scroll inside the highlight for overlapping failures. Between steps, the
countdown shows when the next timed step starts. A step waiting for a
pump call has no scheduled start time. The time left above the bar covers the whole experiment. It shows the
largest whole unit from days down to seconds. For the exact countdown,
see **History** on the Pico. The upper bar shows elapsed time
against the planned duration, or steps finished when the end is unknown.
Use **Experiment** in the top navigation to see or edit the full plan.

On the Pico, the onboard LED flashes once per second during an experiment
and twice per second while a simulated fault is active. A scheduled inflow
pause by itself keeps the single flash. Outside an experiment the LED is
off. The pattern does not report Wi-Fi or confirm physical outputs.

Look above the steps on **Experiment** to check what is happening.

| What you see | What to do |
| --- | --- |
| Red **Not started** | Tap the red start button above the steps. This starts the plan and enables inflow. |
| Green **Experiment running** | Check elapsed time and the countdowns. You can close the page. If you want household inflow and see **Inflow OFF**, tap it to turn it on. A scheduled pause ends on its own. |
| Red **Experiment paused** | Tap **Paused** in the workstation clock controls to resume the same run. |
| **Experiment completed** or **Experiment cancelled** | Choose **Edit & repeat** to review the steps or load another plan. |

**Save plan** downloads the current choices. **Open file** loads them for
review without starting anything. The file preserves delays, durations,
**Until cleared** choices and the experiment inflow setting. Older files
keep their faster filling choice. Files that predate the choice use
**Accelerated**.
Keep each plan with its station. The workstation models K3 voltage on
Lakeside IN9. **Well trip supply (CB4)** is a workstation-only fault.
The Lakeside role on the Pico rejects a plan containing that fault.
Sand Filter uses its own plan format.

The file omits water level, previous operation, clock speed, manual faults,
panel moves and monitor state. Choose **History** and **Download history** to
preserve up to 8,192 recent workstation events per station, including raw words and actual fault
transitions. The page shows the latest 512 matching events. Download each
station separately. Monitor messages stay in the simulator. Stopping the workstation fixture discards its temporary state.
The download carries `generating_inputs`, a snapshot taken when its history
starts. It records the station parameters, household seed and settings, initial
calendar and controls, and SHA-256 hashes under project-relative source and
drawing names. `fixture_sha256` hashes that complete snapshot. Current calendar
fields and recorded clock changes stay separate. A changed pump curve or
household generator therefore has a different identity even if its first DAS
word agrees. No monitor state, credentials or local absolute paths enter it.
An explicitly supplied external interval stream is marked uncaptured; its
contents cannot be established by this fingerprint.

A history download is a diagnostic record. Only a complete development
capture from boot can be used for the [replay check](#replay-a-capture).

## Move the panel switches

On **Station**, choose **AUTO**, **OFF** or **MAN** for either pump.
Tap **A**, **ALTERNATE** or **B** on the relay. You can go straight from
OFF to MAN or from A to B. Wait for the next station reading to confirm
each move. The handle can move without the motor starting. For example,
with simulated power off, the fixture keeps the setting when power returns.
**Clear all** leaves hand settings alone. A stuck alternator still needs repair.

The line below the water column shows net flow over the last station second.
For example, 10 gpm arriving while a pump delivers 27 gpm gives **↑ 17.0 gpm**.
With the same inflow and a pump running without delivery, expect
**↓ 10.0 gpm**. At a full tank, spill can keep net flow at zero.
Sand Filter can keep draining into its tank with **Inflow OFF**.

To check an override on either station, start a separate trial with two
steps for Pump 1. Set its switch to OFF **Now** for one minute and OFF
again **After** two minutes for one minute. During the first hold, choose
MAN. The first step ends on the next reading. Check that MAN
survives the original one-minute deadline. The second step still selects
OFF at two minutes and releases to AUTO at three. Repeat with the relay
using A for the holds, B for the hand setting and ALTERNATE for release.
Check **History → Station** for the moves and **Experiment** for step
status. Keep the [14-day comparisons](../experiments/README.md#start-a-trial)
free of manual changes.

## Test Recorder

Use **Google Voice with Gmail forwarding** to collect automatic texts from
the physical Lift Station and Sand Filter monitors. The recorder is an
ordinary lab subscriber. Each [independent fixture](appliance-requirements.md#two-independent-fixtures)
records its own outputs. Neither fixture nor monitor needs access to Gmail
or a new message log. The production monitor's `LOG` continues to report
problems.

### Set up and verify the recorder

1. In [Google Voice](https://voice.google.com/), open **Settings → Messages**
   and enable [Forward messages to email](https://support.google.com/voice/answer/165221?co=GENIE.Platform%3DDesktop&hl=en).
   Keep the number available throughout qualification. Check for
   [inactivity notices](https://support.google.com/voice/answer/159519?hl=en).
2. Use only phone numbers you control for the test. On the monitor that
   manages the list, open **Service Sign-In → Manage phones and administrators → Manage
   Subscriptions**. Enter the Voice number and **Test Recorder**, then
   choose **Add or Rename Number**. Keep **UPDATES ON** and leave
   administrator permission off for the recorder. Use the iPhone for
   interactive commands.
3. The lab Gmail filter applies the **Septic Monitor** label and skips
   the inbox. Verify that a new text from each monitor appears under
   that label before a long run. Compare the
   expected sender, wording and line breaks in Voice and Gmail for a
   warning, a repeat and a recovery. Include a long text. Check the clocks
   on both monitors and both fixtures against the same time reference.
   Note time zones, clock offsets and forwarding delay. A monitor can
   relay another station's warning. Preserve the sender and station heading.

The iPhone forwarding check preserved duplicate texts and a 451-character
multiline message. Verify delivery and timing separately for each monitor
modem.

### Compare a run

Download **History → Download history** during or after the run. In Gmail,
search `label:septic-monitor from:txt.voice.google.com`. Check the monitor
numbers and the same time interval, allowing for late arrivals. Count
individual messages within each conversation by their distinct message IDs,
even when the text is identical. The HTML body preserves line breaks without
the extra wrapping in plain text. Exclude Google’s footer.

For a paired trial, keep both original histories. Match each event by
station, run and clock time, allowing for clock offsets. Elapsed zero can
differ by days. Compare [Lakeside](../experiments/README.md#judge-the-evidence)
and [Sand Filter](sandfilter-reference-cases.md#paired-monitor-checks)
observations before judging the combined water advice. Record missing
observations as gaps.

Gmail timestamps show when emails were forwarded. They give only an
approximate time for each text. If a text appears to be missing, search
`in:anywhere from:txt.voice.google.com` to catch messages the filter missed.
Check Voice and the other test phone before attributing a missing or late
text to the monitor. A copy establishes receipt at that number only.
Replies to commands sent from the iPhone stay on the iPhone.

### Twilio fallback

If Voice reception or Gmail forwarding proves unreliable, use a dedicated
Twilio number [configured to receive without replying](https://help.twilio.com/articles/223181648-Is-there-a-way-to-block-incoming-SMS-on-my-Twilio-phone-number-).
Replace the recorder subscription and repeat the delivery checks.
[Export Message Logs as CSV](https://help.twilio.com/articles/223183588-Exporting-SMS-and-Call-Logs)
for the same interval. Verify the sender, body and timestamp fields.

### After testing

For either provider, keep phone numbers, credentials and message records
out of Git. Remove the recorder subscription before commissioning or
releasing the number.

## Check normal operation

For a separate two-week trial, leave the planner empty. Use **Normal** with
**Inflow ON**, both switches in AUTO, the relay in ALTERNATE and no failures.
Use a connected lab monitor and a test subscriber with **UPDATES ON**.
Record the starting pump totals and check that no warning is already open.

- Compare each pump’s observed starts with the fixture history. Check both
  pumps take turns and the water level falls during ordinary doses. A silent
  phone alone cannot tell you whether either pump ran.
- Request **STATUS** while a pump runs, during a dose pause and while idle.
  Expect a normal reply each time. Check the
  [Wednesday update](../../docs/requirements/requirements.md#subscriber-commands)
  each week. Investigate any unexpected warning, all-clear or duplicate text.
- Compare changes in each pump’s totals at the end. Allow for sampling at
  the start and end of each run when comparing observed run times. Save
  history along the way so you can account for both quiet and busy days.

## Real-time appliance

The [Pico trial](../README.md#real-time-pico-trial) runs the appliance's
`main.py` in Unix MicroPython. The [runtime](../fixture/targets/pico/runtime.py)
uses the workstation clock and zone, a loopback socket and a folder for
flash. It shares the Pico timing loop, station model, planner, operator
controls, HTTP server, clock corrections, history and startup behavior.
It uses a 360 KiB interpreter heap as a development constraint. The trial
cannot establish the board's available memory, radio behavior, flash
delays, watchdog operation or electrical timing.

| Page on the home gateway | Runs | Clock and destination |
| --- | --- | --- |
| `/fixture/` | Lakeside on port 8090 | Shared adjustable pace. Supplies the Lift Station monitor when selected. |
| `/fixture/sandfilter/` | Sand Filter on port 8090 | Same clock. Supplies the Sand Filter monitor when selected. |
| `/pico/` | Lakeside MicroPython trial on port 8092 | Independent real time. Outputs disconnected. |
| `/pico/sandfilter/` | Sand Filter MicroPython trial on port 8093 | Independent real time. Outputs disconnected. |

Both real-time trials and both workstation stations can run together. Closing Safari, opening another page
or losing Wi-Fi leaves the station running. Changing inflow leaves the
clock running in real time. The trial has no clock slider or
simulator connection. A manual electrical change takes effect at the next
one-second reading. Wait for **Applying change…** to clear before entering
another. A stale edit requires a new choice.

On the physical Pico, **Station** shows the share of the last five seconds
spent in the fixture loop outside its sleep calls. This estimates workload
on one core and excludes background work during sleep. The fixture starts
no second core. Minimum free RAM is the lowest sampled MicroPython heap
space since boot. The Pico samples before its once-per-second garbage
collection. A low sample can include temporary browser data. The minimum
cannot rise until restart, even when that memory has been reclaimed.
The board also requests collection after 64 KiB of allocations to limit
temporary buildup between readings. Free flash is available filesystem
space, sampled every 30 seconds. Check **History** for missed readings and the largest delay.

### History and restart

On the Pico and the real-time trial, **History** shows the experiment start
on the station clock. Elapsed and remaining time use station seconds.
Overlapping steps finish at the last scheduled clearance. If a step waits
for a pump call or manual clearance, the finish time stays unknown until
the trigger or clearance occurs. After completion or cancellation,
**Duration** shows actual elapsed time.

Check the station in the **History** heading before downloading. The filename
begins with `lakeside-` or `sandfilter-`. If a file has been renamed, read
`station` inside the JSON and check that `format` begins with the same name.
Workstation histories carry these fields inside `metadata`. Older files may
have only the format. If the station does not match, set the file aside.
An old tab cannot save a log from a different role. Reload after a switch.

Choose the download before starting a new experiment or resetting the Pico.

- **Download current experiment** saves just the records from the most
  recent experiment started since boot, including edits and manual actions
  during that interval. A running experiment ends the snapshot at download
  time. A finished one stops at completion or cancellation. The state in
  the header describes the station at download time. Check
  `start_retained` before relying on a long run. A false value means the
  first segment has rotated out. Use **Save plan** for a reusable plan.
- **Download history** also covers earlier boots. Downloaded JSON is a
  different size from the log on the Pico. **Log size** counts journal
  bytes including integrity checks and the pending batch. **Records**
  counts all intact records, including controls and commands. The Pico
  counts older files gradually after boot. **Oldest event** shows the first
  retained event, using browser time when a clock sample is available in
  its segment. Otherwise use the segment name and seconds since that boot.

**Recent events** shows up to 20 events from this boot. **Download history**
includes retained events from earlier boots, the current state, the channel
masks and a key to the record fields. Each new `boot` includes the output
mode. Older boots may lack that field. A `word` is the command requested by
the fixture. Compare it independently with DAS readings and monitor evidence.
Check `gap`, `storage_error` and `damaged_records_or_segments` before
interpreting a run. A first segment later than `events-000000001` means older
segments have been retired. The last buffered events can be lost on sudden
power loss. Download before an important run ages out.

The trials keep separate files under `septic/.local/pico/appliance/`
and `septic/.local/pico-sandfilter/appliance/`.
A fresh start keeps committed history and the last accepted plan. It
starts the tank at rest with inflow off. **Last plan** opens the choices
without starting them. Check the local clock before reusing an **At time**
row. An imported plan cannot recover water level, household history or
monitor state. Use the development capture below for exact command replay.

### Rehearse history retention

From `septic/` with [Unix MicroPython](../README.md#real-time-pico-trial)
available, run the [history check](../tools/check_history.py).

```sh
python3 -B bench-fixture/tools/check_history.py
```

Each station runs twice in temporary storage, first as a normal workload
and separately with its unchanged [14-day plan](../experiments/README.md).
The [test driver](../tests/pico_history.py) supplies one second at a time
and an hourly clock sample. It samples twelve simulated pins after every
second and streams the same export used by **Download history**.

The workstation checks the download against those observations and derives
the expected failures, repairs, pauses and step changes from the submitted
plan. Missing history, skipped readings or a storage error fail the check.
The reported sizes help [plan storage](feasibility.md#history-and-power-interruption).
This check runs without Wi-Fi, hardware or a monitor. It cannot establish
electrical delivery, real-time performance or the correctness of the panel model.

### Browser traffic during a trial

The Pico page reads the station and experiment when it opens. It normally
requests live readings 750 ms after the last reply. A new boot or a changed
experiment definition triggers a fresh station read. Reload an older browser
tab after installing firmware.

Station controls request compact readings with the same fields as a live
poll. The page keeps the last reported float and switch positions until the
Pico reports a change. For a pending electrical change the Pico tells the
page when to read again, just after the next one-second observation. Only a
reply can change the displayed position. Inflow changes use the readings
returned with the command. The Pico requests continuous Wi-Fi reception
where supported to reduce delays on the powered bench.

The browser asks for large replies in pieces of at most 768 bytes. Each
request for the next piece lets the fixture know that the previous one
arrived. A history download uses one snapshot even if an experiment advances
while the browser reads it. If a transfer is interrupted, request a new
download. An unused continuation expires after about 15 seconds.

For a regression check, use the [browser test](../tools/check_setup.py) to
verify that an edit in another tab refreshes the plan. On a disconnected
Pico, run a 32-step plan with two viewers and download both histories during
the run. Check the run ID, missed readings and recorded step times. Direct
tools that repeatedly fetch the full `/api/state` or use the original
streaming export bypass the browser's limits. Use `/api/live` for polling
and request `X-Fixture-Page: 1` for bounded replies. Follow each
`X-Fixture-Next` token with a GET to `/api/next/<token>` using the same
header. Join the bytes before decoding the JSON.

### USB setup for a disconnected board

Start with the [Pico instructions on page 10](../pcb/assembly-and-test.md#10--prepare-the-pico-at-the-computer)
and a dedicated, unsoldered Pico 2 WH on USB alone. An
installation or inspection by USB can interrupt the station. Use the
browser to inspect a live experiment.

Run the following from `septic/`. The [setup script](../tools/setup_usb.sh)
uses Python 3 with venv, curl and sha256sum. Run it once on a new workstation
or to restore the local kit. It downloads [mpremote](https://docs.micropython.org/en/v1.29.0/reference/mpremote.html)
and the [Pico 2 W ARM firmware](https://micropython.org/download/RPI_PICO2_W/),
both version 1.29.0. Keep the kit in the ignored `bench-fixture/.venv/`.
On x64 WSL it runs the USB command with a private copy of
[Windows Python](https://docs.python.org/3.12/using/windows.html#the-embeddable-package)
so Windows keeps the COM port during installation. No USB forwarding
or change to the monitor development environment is needed.

```sh
bench-fixture/tools/setup_usb.sh
```

In each new shell, select the kit and list ports before plugging in the Pico.

```sh
export PATH="$PWD/bench-fixture/.venv/usb:$PATH"
mpremote devs
```

For a new Pico, hold **BOOTSEL** while connecting a Micro USB data cable.
Release the button and copy `RPI_PICO2_W-20260824-v1.29.0.uf2` from
`bench-fixture/.venv/` to its USB drive. From WSL, open that folder
with `explorer.exe "$(wslpath -w bench-fixture/.venv)"`. Wait for the Pico
to restart. Repeat `mpremote devs` and identify the new port. Substitute it
for **COM5** everywhere below. On native Linux use the device
name shown, for example `/dev/ttyACM0`. If unsure, stop and confirm the
port with only the intended Pico attached. Never use automatic selection.

Build once for both stations. Install on one disconnected Pico at a time.

```sh
python3 -B bench-fixture/tools/build_appliance.py
python3 -B bench-fixture/tools/install_pico.py COM5
```

The builder writes `build/bench-fixture/fixture.zip`. A new fixture starts
with Lakeside selected. Use [fixture setup](#fixture-setup) to choose
the station and enter the lab Wi-Fi credentials. Routine updates preserve
the station, network settings, history and saved plan.

To enter credentials privately over USB, add `--configure` to the install
command. Enter the Wi-Fi name and password at the prompts. Leave the zone
blank for automatic detection or enter an IANA name such as
`America/Los_Angeles`. The installer transfers a temporary settings file
and keeps credentials off the command line.

The installer checks both stations, output mode, package digest and current
drawings before copying. It sets aside the old `main.py` before the
transfer and activates the replacement last. If interrupted, repeat the
installation before using the board. The old boot file alone cannot
restore the previous software.

With Wi-Fi configured, the Pico retries after 30 seconds without an address.
After 60 seconds it disconnects and switches the radio off. It enables the
radio on the next station second and tries again. The tank, timers and
history continue during recovery. A successful connection resets the retry
count. Check the address again if the browser stays offline.

Use the board's DHCP address in Safari, or try `http://lakeside.local/`
or `http://sandfilter.local/` where available. Look for **Pico 2 W**, the local zone and **Outputs
disconnected**. If time is unavailable the provisional clock starts at
6 a.m. Use **After**, **Now** or **Next pump call** until synchronized.
Confirm time, local address, restart behavior and history before the
[physical checks](feasibility.md#bench-test-sequence).
This package leaves GP0–GP11 untouched.

### Fixture setup

Use a phone or tablet to change the station or join a new network, even
if the old router is gone. No computer, app or USB connection is needed.
One box runs either station. Use two boxes for simultaneous trials.

The four digits in **Fixture-####** come from the Pico hardware ID and stay
the same for both stations. Match the name shown at restart. Write the digits
on the box for setup without the old network. The digits can repeat across
boxes. The network has no password. Set up one box at a time
in a private location. Anyone nearby could join, change the station, erase
records or read the household password in transit. The Pico stores household
credentials in readable form in `wifi.json`. Keep that file out of Git.
Fit the [external SETUP button and label](../enclosure/README.md#external-setup-button)
before handing over a configured box.

**Before setup**, download any experiment records you want to keep. Follow [assembly page 1](../pcb/assembly-and-test.md#1--fixture-assembly-and-test).
Keep the booster, J1 and DAS disconnected. Use the isolated J8 logic
supply on an assembled fixture or USB alone on the disconnected Pico.

1. With no saved network, setup opens automatically. On a connected Pico,
   tap the **mountain icon** at the upper left. Confirm **Restart in setup**
   or **Stop and restart** during a run. This ends the experiment and turns
   inflow off.
   Restarting resets the simulated tank and faults. It keeps the saved
   network, role, history and last plan. If the old router is gone, hold
   the external **SETUP** button for 15 seconds in standby and release.
   Losing Wi-Fi alone never opens setup.
2. The Pico leaves the home network to start setup. If the browser loses
   the reply, look for **Fixture-####** before trying another restart.
   Join **Fixture-####** without a password and stay connected without internet.
   If the page does not open, browse to [the setup page](http://192.168.4.1/).
   After five minutes without an accepted action the network closes. The box
   restarts with saved settings or waits quietly if it has none. Hold
   **SETUP** again to retry.
3. Check the displayed role. To change it, open **Switch to** the other
   station, acknowledge the deletion and choose **Erase and switch**.
   This removes all local history and the saved experiment, even if you
   later switch back. It keeps network settings. A reset
   during deletion finishes the cleanup before either station can run.
   Check the DAS assignment and wiring for the new role. The [built-in
   plans](../experiments/README.md) follow the selected station. Both have
   a 14-day trial, with different steps. A saved plan from the other role
   cannot be loaded as a substitute.
4. To keep your network, tap **Restart with saved Wi-Fi**. No password
   entry is needed. To change networks, select a 2.4 GHz network or type
   its name. Enter your existing Wi-Fi password (8–63 bytes) under
   **Wi-Fi Password**. Tap **Restart with other Wi-Fi**. Stay on **Fixture-####**.
   The page shows connection progress while the Pico waits for a router
   address. A failed check returns to the form with the reason and leaves
   saved settings unchanged. On success, note the address before restart.
5. Rejoin household Wi-Fi. Open [Lakeside](http://lakeside.local/) or
   [Sand Filter](http://sandfilter.local/) or find the address on the router.
   Verify the role, standby, clock and output mode. The web page cannot
   enable K.9 outputs. A supervised K.9 image drives standby signals on restart.

**Handoff.** In setup, expand **Forget Wi-Fi**, acknowledge and confirm.
Wait for confirmation, then power off. This removes saved Wi-Fi and time-zone
settings. It retains the role and records. A role change is a
separate action. Downloaded files on other devices are unaffected.
These actions remove files from normal use and do not securely wipe flash.

### Leave the Pico ready for assembly

**Before fitting the Pico**, finish the disconnected checks, save any
history you need and verify the private Wi-Fi connection. Use USB alone
on the bare board. From the septic directory, substitute the verified
USB port for COM5.

```sh
python3 -B bench-fixture/tools/build_appliance.py --bench-test
python3 -B bench-fixture/tools/install_pico.py COM5 --bench-test
```

This builds and installs `build/bench-fixture/fixture-bench.zip`. The
installer displays the local address. Use a private lab network with one
operator. Anyone who can reach the Pico can run or stop the relays.

Open the displayed address in Safari on the same network. If the local
name does not resolve, use the Pico's current IP from the router. Confirm
**Bench Test** and **All commands off**, then unplug USB. This mode
uses the saved network and has no station, captive setup or experiment
running. Restore the disconnected package over USB to change networks.

Use [the iPad reference on page 12](../pcb/assembly-and-test.md#12--operate-bench-test-on-the-ipad)
for controls. Only **Run**, **Repeat**, **Add IN0** and **Remove IN0**
issue active commands. Each hold expires locally after 30 seconds.
**STOP** clears relay commands. It cannot turn off J1. A browser disconnect
may leave a command active until expiry. A detected loss of Pico Wi-Fi
clears commands before reconnecting. A reboot starts with all pins low.
Never depend on a software timer for electrical isolation.

On the workstation run `python3 -B bench-fixture/tools/check_bench.py`
to check touch controls and expiry on Unix MicroPython with simulated
pins. Verify the actual fixture separately.

### Supervised K.9 image

**Standby drives pins.** Even with inflow off, a healthy station presents
signals to the DAS. Use the disconnected image above for the first Pico
checks. Complete the [assembly and test procedure](../pcb/assembly-and-test.md)
with Bench Test, including all-off and single-channel checks, before
enabling automatic station commands.

Between runs, follow [page 1](../pcb/assembly-and-test.md#1--fixture-assembly-and-test)
to isolate the assembly and verify discharge. Keep the soldered Pico in
place. Leave all other supplies, booster and DAS disconnected for the USB
installation. Select `--k9-outputs` on **both** commands.
Substitute the actual USB port. Confirm the selected role before reconnecting the DAS.

```sh
python3 -B bench-fixture/tools/build_appliance.py --k9-outputs
python3 -B bench-fixture/tools/install_pico.py COM5 --k9-outputs
```

The builder writes `build/bench-fixture/fixture-k9.zip`. The browser
shows **K.9 outputs enabled**. Every boot initializes GP0–GP11 low.
They stay low during setup. When the station starts, it issues the
healthy standby command without waiting for a browser or network.
Expect `0x140` at Lakeside and `0x106` at Sand Filter. Verify delivery at
the DAS independently. A controlled exit attempts to clear all commands.
Follow the [supply and shutdown procedure](../pcb/README.md#supply-and-shutdown)
for physical isolation. The software cannot turn off the booster.

No browser control changes the output mode. To go back to disconnected
operation, reinstall the default package over USB without `--k9-outputs`.

## Workstation Wi-Fi access

Keep the laptop awake and start the workstation fixture with its default
port. On the home Wi-Fi, open the simulator's usual address on port 8088
and replace `/welcome` with `/fixture/`. Bookmark that page. If an older
simulator tab still opens `localhost`, reload the simulator tab once.
Opening the fixture leaves the current input source and clock unchanged.
Select the station or both and choose **Use fixture** in the simulator.

The [gateway](../tools/wifi_gateway.py) shares the page, station readings,
history and controls with devices on the configured network. Anyone on
that network can operate the fixture without a login. Keep ports 8090, 8092
and 8093 on loopback. The gateway adds no Wi-Fi listener and needs no router change.

For maintenance, the Windows launcher and its home network settings stay
outside the repository. The existing launcher in
`%LOCALAPPDATA%\SunChelanSimulatorAccess` selects the Wi-Fi profile,
starts the simulator if needed and releases the listeners on disconnect.
Its private `gateway.py` supplies the approved hostname and IPv4 network
to `wifi_gateway.serve(address, hostname, network)`. After changing
`tools/wifi_gateway.py`, run the [private Wi-Fi check](../tools/check_wifi.py)
and [appliance check](../tools/check_pico.py),
copy the verified module beside the launcher and restart only the gateway.
The check covers the gateway's rewrite of the development dashboard link.

## Watch the simulated cellphone

1. Start the fixture and the development simulator on the same workstation.
   Choose **Open simulator** on **Station** to open the [Septic System Simulator](http://localhost:8088/simulator).
   The Windows installation has no fixture connection.
   Use the full simulator outside Preview and the equipment tour.
2. Choose **Lakeside only**, **Sand Filter only** or **Both stations**, then
   **Use fixture**. Each selected monitor must be installed, configured
   and powered. The green bar identifies who supplies the inputs.
   Check the source and DAS reading in each gray station pane. Open
   the fixture links to change equipment or plan a failure.
3. In the simulator choose **New Cellphone** and select a phone subscribed
   to the Lift Station. If needed, send `SUBSCRIBE` followed by your name
   to the Lift Station from the simulated phone. Try `STATUS` to check the
   conversation. Only simulated messages are used.
4. Start an experiment in the fixture. You can close either browser tab.
   Check the phone for the monitor's messages. The fixture shows only
   the station and its history. It receives no results from the monitor.
5. Choose **Return to simulator** to resume local inputs with time paused.
   The fixture keeps running. Switching preserves both simulator monitors
   and subscriptions. A difference between the two input sources can itself
   cause an observed transition. A simulator restart returns to local control.

The connection starts with the current DAS command. Earlier events are not
replayed. An unselected station continues on its local simulator model.
Each time you choose **Use fixture**, the workstation adopts the simulator's
date, time and time zone for both stations and sets the pace thereafter.
The simulator shows how far it is behind if readings are still being
processed. Refreshing a page leaves the clocks alone. **Return to simulator**
leaves the adopted calendar on the fixture.

The [clock handoff](appliance-requirements.md#clock-handoff) preserves
monitor history and remaining countdowns. If a failure is due in ten
minutes and the clock changes to 2 p.m., it still starts at 2:10 p.m.
A new **At time** choice uses the next occurrence on the adopted clock.
**History** records both times when the fixture clock changes.

On connection loss the simulator clock stops. The fixture keeps running.
The simulator can catch up if the same fixture run still has a record of
every intervening event. A restart or missing history requires an explicit
return to simulator control and a fresh connection. Record that gap before
interpreting the run.

## Use a saved plan on the disconnected target

For development only, give the [builder](../tools/build_pico.py) the downloaded
file. Run from `septic/` and substitute its actual path.

```sh
python3 -B bench-fixture/tools/build_pico.py --scenario ~/Downloads/lakeside-plan.json --preview 1000
```

The Lakeside preview and disconnected target start the plan on a fresh four-home
station with seed 1 at 6 a.m. These explicit offline trials enable inflow.
With **Accelerated** selected, the suggested ten-minute Pump 1 failure
starts at second 315 and clears at second 915. An experiment started on
a running workstation may reach a different first call. The disconnected
development package uses a fixed clock origin. Use the
[real-time appliance](#real-time-appliance) for browser upload and clock
synchronization. For timing comparisons across daylight saving changes, use
relative delays or pump calls.

## Preview and package

For a fixed regression check, use the [development input](../tests/examples/pump1.json)
from the repository root. It deliberately interrupts an already running pump.

```sh
cd septic
python3 -B bench-fixture/tools/build_pico.py \
  --scenario bench-fixture/tests/examples/pump1.json --preview 381
```

The preview processes all 381 seconds without waiting for wall time.
Check for a Pump 1 start at second 315, loss of current at 361 and
return of current at 376. Preview checks the station's output only.

The [builder](../tools/build_pico.py) writes both models and schedules
to `build/bench-fixture/fixture-replay.zip`. Use `--role sandfilter` for
a Sand Filter scenario, preview or replay. Lakeside is the default.
Only the selected role receives the scenario. Leaving out `--scenario`
prepares both stations in standby.
The preview length only controls how much the workstation runs. It does
not stop the station or cancel remaining actions.

The fixed test input records boot-relative controls in the same form used
for development replay. The graphical planner uses the portable choices
described above. Keep experimental files outside Git.

## Disconnected MicroPython target

The ZIP contains the shared fixture core, Pico adapter, reviewed integer
settings, selected controls and 16 weeks of household intervals. The
schedule repeats after 112 days. Both the preview and the Pico stream the
same file. The ordinary interactive workstation instead generates future
intervals on demand. The time origin is 6 a.m. Pacific on January 5, 2026.

The replay ZIP omits an automatic boot file, monitor or
desktop simulator. The [real-time appliance](#real-time-appliance)
starts automatically after installation.
Use an empty working directory for the extracted files. For a Unix
MicroPython check, these commands start a real-time run and write one
JSON record per line. Run them from `septic/` with the interpreter on
the command path.

```sh
session=$(mktemp -d)
python3 -m zipfile -e build/bench-fixture/fixture-replay.zip "$session"
(
  cd "$session" || exit 1
  micropython -c '
import json
from fixture.targets.pico.adapter import open_fixture
open_fixture(lambda row: print(json.dumps(row))).run()
' > capture.jsonl
)
```

For Sand Filter pass `name="sandfilter"`
as the second argument to `open_fixture`. Interrupt with Ctrl+C when finished. The adapter closes the capture on
exit. A `KeyboardInterrupt` message is expected. For a device trial,
use only a disconnected development board. The same extracted module layout and explicit call
apply there. The default entry point never opens GPIO. No package
installation, physical operation or unattended use is qualified by this
check. Follow the [board procedure](../pcb/assembly-and-test.md) separately.

## Replay a capture

From the same shell in `septic/`, replay the recorded controls in a
fresh workstation simulation.

```sh
python3 -B bench-fixture/tools/build_pico.py --replay "$session/capture.jsonl"
```

Keep the tested checkout and scenario together. The capture identifies
the fixture sources, drawings, parameters, seed and schedule. It records
the controls that took effect and changes in the command word. Replay
requires a matching fixture, a start and end record, the expected record
count and no reported timing gap. A difference in command timing or bits
fails the comparison.

Compare the resulting command words with the actual DAS readings
and monitor history separately. The capture contains no voltage readings,
sampling jitter, prior monitor state, message delivery or physical feedback.
Replaying the same commands cannot reconstruct those missing observations.
