# Engineering feasibility of the DAS appliance

[Fixture overview](../README.md) · [Approved requirements](appliance-requirements.md) · [Board and qualification](../pcb/README.md)

The Pico 2 W runs both station roles under MicroPython. On a USB-powered
Pico with outputs disconnected, the Lakeside [experiment LED](experiments.md#plan-a-trial)
showed the expected patterns. Switching roles through Wi-Fi setup worked
in both directions. These checks leave output timing at the DAS, sustained
operation under browser traffic and history retention to verify on each
assembled fixture.

The [two fixtures](appliance-requirements.md#two-independent-fixtures)
use the same software. Each needs a complete board, DAS and monitor.
All resource estimates below are per appliance. Sand Filter can generate
its upstream batches locally while Lakeside continues a separate run.
This avoids a second communications path that could interrupt a test or
hide a monitor link failure.

The [workstation](../README.md#workstation-session) and
[real-time appliance](experiments.md#real-time-appliance) run the same
station model for each site. The disconnected build supports software trials.
Use the [supervised K.9 image](experiments.md#supervised-k9-image) for assembly and operation. Apply the
[verification independence requirement](appliance-requirements.md#verification-independence)
to every shared dependency.

## What the board can represent

The [K.9 schematic](../pcb/das-fixture.kicad_sch) and
[channel map](../pcb/assembly-and-test.md#channel-map)
cover twelve outputs. Trace each signal from the
[Lakeside](../../docs/engineering/lakeside-schematic/lakeside-controller.kicad_sch)
or [Sand Filter](../../docs/engineering/sandfilter-schematic/sandfilter-controller.kicad_sch)
controller through its drawn pickoff to the numbered DAS terminal.
Independently trace each K.9 GPIO through its relay and connector to the
bench harness. Join the two paths by physical terminal. Review signal
meaning and polarity against the circuit and component evidence.

Only after deriving the fixture assignments, compare them with the released
[acquisition configuration](../../core/configuration.py) and
[channel definitions](../../core/setup_status.py). Fail qualification on an
unexplained mismatch, collision, missing path or polarity error. Never
copy the native map to make the comparison pass. For example, swapping
the monitor's two current inputs must leave the fixture outputs unchanged.

- **Lakeside** uses IN0–IN9 on the workstation. The
  [commissioned workstation case](lakeside-reference-cases.md#commissioned-workstation-input)
  senses K3 switched voltage independently of the High Water input.
  The [native offset](../../core/panel_inputs.py) remains unset. In this role
  the Pico keeps IN9–IN11 low pending field verification and release.
- **Sand Filter** uses IN0–IN10. Leave IN11 low. Use independent upstream
  batches with the model's transport and drainage behavior where relevant.
  Check volume balance and delivery delays independently before comparing
  desktop traces. Sending pump discharge directly into the receiving tank
  would bypass modeled delays.

Start low, validate the package, then issue each complete command pattern
together. Check transition skew at the real DAS. The fixture has no feedback
from the booster or relay outputs. A trip and automatic retry can change what
the monitor reads while the command log remains constant. A watchdog reboot
can also look like a station outage. Keep the
[supply limitations](../README.md#physical-board-limits) visible during diagnosis.

## Reuse and schematic reconciliation

### Workstation and Pico

The fixture follows the [monitor's division of responsibilities](../../docs/architecture.md#code-ownership)
in its own Python package. The [Lakeside model](../fixture/core/lakeside.py),
[Sand Filter model](../fixture/core/sandfilter.py) and shared [session](../fixture/core/session.py) know only physical parameters,
household inflow, elapsed time and operator controls. One loop owns all
station changes. There is no background writer. The session publishes
only elapsed seconds and settled command words to its target. Neither
monitor state nor delivery results feed back into the model.

| Responsibility | Workstation | Pico appliance |
| --- | --- | --- |
| Input preparation | [Host tools](../tools/fixture_inputs.py) check KiCad, solve pump rates and generate four-home intervals. | The [appliance builder](../tools/build_appliance.py) adds an index for each schedule, zone data, setup, web assets and startup to the [shared inputs](../tools/build_pico.py). |
| Time and control | [Adapter](../fixture/targets/workstation/adapter.py) handles real time, manual stepping and accelerated previews. | [Adapter](../fixture/targets/pico/adapter.py) services elapsed device ticks. A late service advances the model and marks missed output times as a gap. |
| Command delivery | The development simulator reads raw DAS commands from fixture history. The selected monitors produce simulated cellphone texts. | The [K.9 image](experiments.md#supervised-k9-image) selects Bench Test, station operation or service at startup. The [adapter](../fixture/targets/pico/adapter.py) updates changed pins individually. Tests supply simulated pins. |

The shared source and [development replay](experiments.md) let both
targets follow the same experiment. Keep the independent cases as the
authority for expected transitions. The twelve output writes still need
physical timing and skew checks. Software comparisons establish no
electrical delivery or hardware qualification.

### Workstation cellphone connection

The development launcher enables a [local input source](../simulator_link/fixture_input.py).
The simulator reads the address recorded by the checkout's fixture launcher
and requests a bounded history over loopback. Only the ordered raw DAS
commands and elapsed seconds drive the selected simulator monitors.
The receiver uses release mappings plus the workstation K3 assignment.
Legacy Lakeside packets lack that measurement. Reject a format change
during a connection.
Mode, depth, failure count and motor activity are display information only.
The fixture has no monitor of its own. The Windows installer omits this
connection and the associated controls.

The paired scheduler processes every second, including short failures between
reads. It yields between batches for phone requests. Simulated time stops
on an incomplete sequence. The scheduler remains available to service
incoming texts. Source changes exclude concurrent plant edits and keep
the existing engines. A response from a detached source cannot advance a
new connection. The [input checks](../tests/test_fixture_input.py)
use hand-selected words. The [browser check](../tools/check_connection.py)
exercises the [operator workflow](experiments.md#watch-the-simulated-cellphone)
on temporary ports. Only automated tests attach an [isolated receiver](../tests/bench_monitor.py).
Its decoder is shared with the simulator, so agreement between them cannot
verify the electrical mapping.

### Workstation clock design

The two workstation stations share the development simulator's time base.
One owner loop settles both words before serving the next request. Each
station has its own household stream, tank, panel, plan and history.
Each selected stream must pass the clock and sequence checks before
the simulator accepts either set of changes. Only operator changes to
time or pace affect the other station's clock controls.

The [clock handoff](appliance-requirements.md#clock-handoff) uses one
loopback request after checking that the fixture is available. The fixture
validates its run and calendar revision and returns the first linked
observation with the new calendar. Subsequent reads carry the current
station inputs and compact event sequence, independent of plan size.

At connection, pair the fixture run and elapsed second of the first reading
with the simulator's UTC instant and named time zone. Add subsequent elapsed
seconds to that instant. Use the zone to display local time and schedule
new **At time** starts. Leave elapsed timers in the station model. The
simulator continues to process each reading in order, even when it falls
behind the requested speed. Show any delay while it catches up.

The simulator owns its clock and input selection. The fixture's station
loop owns the calendar change. Check the run and selection before accepting
the handoff. A failed connection or late reply from an earlier selection
must leave both clocks alone. No monitor decisions enter the fixture.

Verify with a paused fixture and ten minutes left on an accepted start.
Connect to a simulator showing 2 p.m. on another date. Both clocks should
hold at 2 p.m. until resumed. A new 2:05 p.m. action should run after five
simulated minutes and the original action at 2:10 p.m. Check phone history
before and after connection. Repeat across a date or daylight saving change,
at accelerated speed and after a brief link loss. Check that recovery
processes every elapsed second once and preserves prior timestamps.

### Desktop simulator reuse

| Existing source | Proposed use |
| --- | --- |
| [TankPanel and PhysicalSystem](../../targets/simulator/physical_system.py) | Reuse physical behavior where independently verified. Replace dependencies on the monitor's input schema, including the power-off path. Keep contactor, current, flow and sensed indication distinct. |
| [Households and pump curves](../../targets/simulator/virtual_system.py) | Retain four-home pulse weights, daily variation and single and parallel pump behavior. Stream the packed schedule one interval at a time. Compare water balance and flow with independent evidence. |
| [Tank settings](../../targets/simulator/tank_reference.py) and [evidence](../../docs/engineering/tank-reference.json) | Generate parameters at build time. Both models use estimated dimensions and switching heights. They do not establish installed setpoints. |
| [Station graphics and controls](../../targets/simulator/web/simulator.html) and [tank drawing](../../targets/simulator/web/dashboard.html) | Reuse the station artwork with fixture readings and a waterline in Floats. Measure fixture pace independently of the speed setting. |

Keep desktop files, the full calendar library and paired simulation
on the host. The [appliance calendar](../fixture/targets/pico/calendar.py)
resolves local start times from the packaged rules. Check volume balance, threshold crossings, current
edges, doses and channel sequences against both independent cases and
the resulting household schedule.

### How a drawing change reaches a package

1. On the development host, read the saved controller drawings through the
   [electrical models](../../tools/electrical/). Derive fixture timing and
   pickoff data from the drawings. Check timer units, operating mode and
   expected edges independently before comparing with the
   [timing generator](../../tools/generate_controller_timing.py) used by the
   monitor and desktop simulator. Keep KiCad and the solver off the appliance.
2. Bind the package to its source drawings, component models, mapping,
   settings and build inputs. Extend the [evidence approach](../../tools/electrical/evidence.py)
   to cover the fixture drawing and package. Fail a build on stale data or
   unreviewed electrical changes, even if existing scenarios still pass.
   A changed connection requires review of affected paths and missing cases.
3. Extend the [desktop parity checks](../../tests/test_simulator_kicad_parity.py)
   to the actual fixture implementation and final output masks. Replay both
   starting pumps, normal cycles, timing boundaries, loss and restoration
   of power, and each fault and repair. Check the board against the same
   traces. Carry the drawing and package identifiers into exported history.

The existing parity checks cover reviewed scenarios only. Lakeside pump
selection after power loss remains unverified. The
[Lakeside electrical model](../../tools/electrical/lakeside.py) also flags
contradictory float conditions. Document provisional responses wherever
fault injection reaches them. Specify the failed timer contact and sensing
relay path before implementing their controls. Desktop signal overrides can
release on the next natural edge, which is too early for a held fixture fault.
Apply an instrumentation failure after the physical calculation and honor
its supply dependencies.

Keep faults and expiry times with the components they affect. Use the same
operations for **Fail now** and planned failures. Apply a [panel move](appliance-requirements.md#panel-selectors)
through `Station.select` on the same observation loop. When the move
removes a hold, `Planner.step` sees it end before checking new pump calls.
Check that a conflicting float
hold cannot replace the original hold or change its expiry. Exercise both
repair orders in [L13](lakeside-reference-cases.md#l13--a-failed-pump-and-a-false-current-indication).
Repeat with one timed repair and one manual repair. Verify that the first
repair leaves acceleration suspended, even if the DAS word looks healthy.
Check that **Clear all** leaves no pending expirations.

Use the [selector checks](../tests/test_selectors.py) to follow a move from
the command through the controller to the raw DAS word. Compare the
[Lakeside flow check](../tests/test_lakeside.py) and [Sand Filter drainage
check](../tests/test_sandfilter.py) with the flow reading below the water column.
Use the model's one-second volume change even when several seconds pass
between browser readings.

Schedule Pump 1 without flow for four hours, beginning after one minute.
Set Pump 2 to fail to start after two hours for one hour. Verify both
failures at hour two, Pump 2 clearing at hour three and Pump 1 clearing at
four hours and one minute.
Check fault state separately from actual pump demand and tank recovery.

### Independent reference cases

Use the [Lakeside](lakeside-reference-cases.md) and
[Sand Filter](sandfilter-reference-cases.md) cases as fixed expectations.
Check the
drawing fingerprints and terminal paths before accepting the fixture build.
A drawing change must flag affected cases for review without rewriting
their expected results.

- Trace a complete dose and rest from each starting pump, including the
  alternator edge, Stop release and power interruption. Check elapsed times
  directly from the drawn settings. Compare the resulting terminal sequence
  separately with the schematic solver, desktop model and Pico commands.
- Check the Lakeside R1 bridge paths independently. The
  [desktop adapter](../../targets/simulator/lakeside_r1.py) and
  [electrical solver](../../tools/electrical/lakeside.py) both use
  [the same plug model](../../core/lakeside_r1.py). Their agreement cannot
  establish which contacts actually close.
- Contrast a failed start, a running pump with blocked discharge and a
  failed current switch. Check water change by hand from inflow, elapsed
  time, tank dimensions and pump evidence. Seek measured data where the
  model rests on estimates. The DAS alone cannot establish flow.
- On the bench, compare the expected terminal with the measured voltage,
  raw DAS bit and monitor indication separately. Use available field
  observations to challenge the drawing itself. Keep unknowns open.

Challenge the checks with isolated test copies. Swap pump channels, invert
a sensing input, alter a timer duration, move the alternator edge and omit
a current transition, one change at a time. Require the relevant check to
pass before the change and fail for the intended reason afterward. Include
a defect in a shared calculation so the independent case catches it even
when both simulators agree. Leave production sources, drawings and approved
expected results untouched.

## Exercise pacing

**A stopped pump is insufficient evidence that filling can accelerate.**
In the Lakeside model, Lead rises at 44 in (111.8 cm) and Stop releases
at 35 in (88.9 cm).
At 35 gallons per inch that is about 315 gallons. At the
[estimated 27 gallons per minute](../../docs/engineering/virtual-physical-system.md),
one [270-second dose](../../core/controller_timing.py) removes about 122 gallons.
Even with no further inflow, the nominal drawdown takes three doses separated
by two 3,330-second rests. It lasts roughly two hours and three minutes
before allowing for household inflow. Even instantaneous refill would give
only about 12 such drawdowns per day at this nominal flow. Expect fewer
when households add water during pumping and rest.
Immediately refilling during those rests could create Lag or sustained demand.

**Heavy usage** deliberately tests that condition. Lakeside takes in
10 gallons per minute while the household schedule advances in the
background. This test rate represents a sustained load and has no field
calibration. The station retains its dose timing, pump curves, well trip
and reserve. From 35 in (88.9 cm) with no discharge, reaching High Water
at 53 in (134.6 cm) requires 630 gallons, or 63 minutes at this rate.

Apply the following protections to **Accelerated** filling.

- Shorten only healthy idle filling. Advance water through the intervening
  float boundaries in order. Stop adding extra inflow at Lead or any earlier
  demand, abnormal condition or fault. Keep ordinary household inflow during
  demand, including all timer rests. Never shorten timer phases.
- **Accelerated** must still progress in a quiet hour. Use a bounded added flow
  during eligible idle time, since multiplying zero gives zero. Limit a fill
  step at the next physical boundary. Keep fast fill and manual multipliers
  subject to the same protection. Reject or end acceleration when ineligible.
- After repair, let the controller draw down naturally. Honor the
  [fixture well-breaker decision](appliance-requirements.md#faults-and-recovery)
  even though the native trip channel is unassigned. Resume accelerated
  filling only after normal supply, cleared demand and stable recovery.
- Test acceleration with paired normal and accelerated traces using the same
  household inputs, including peak periods. Added water can leave too little
  room for the next natural surge. Use the upcoming schedule to bound extra
  volume or skip that opportunity. Select the fastest physically credible
  profile with hydraulic margin. Qualify Sand Filter independently.

### Independent replay checks

Save the physical traces unchanged for replay. Keep monitor thresholds out of
pacing and compare the observed responses with the
[approved monitor requirements](../../docs/requirements/requirements.md).
Investigate unexpected warnings before changing a profile. A quiet monitor
alone cannot establish realism or prove that an alarm works.

The [production watches](../../core/pumping_watch.py) count each pump's fourth
current start in ten minutes or fiftieth in 24 hours, inclusive. The default
watch also checks continuous demand and repeated operation of one pump.
The [engine](../../core/monitoring_engine.py) uses a separate frequent-Lag check
when that watch is disabled. Replay through the actual release configuration
on the host, including long runs, timer tolerances, maintenance indications,
day boundaries and rolling windows. Check injections separately from healthy
runs. Do not embed a monitor evaluator in the fixture. The fixture cannot
know a real monitor's prior history or guarantee silence under unrelated
faults or different settings.

## Pico capacity and timing

The [Pico 2 W data sheet](https://datasheets.raspberrypi.com/picow/pico-2-w-datasheet.pdf)
lists 520 kB SRAM, 4 MB flash and 2.4 GHz Wi-Fi. Use the
[board-specific MicroPython image](https://micropython.org/download/RPI_PICO2_W/).
The [v1.29.0 board definition](https://github.com/micropython/micropython/blob/v1.29.0/ports/rp2/boards/RPI_PICO2_W/mpconfigboard.cmake)
defaults to 2,560 KiB of flash storage. The first bare Pico reported
that capacity. See the [package comparison](#single-load-comparison)
for measured space and the limits of the trial.

| Planning allowance | KiB | Basis |
| --- | ---: | --- |
| Station application and generated data | 384 | Initial ceiling to measure with compiled modules |
| Web assets | 192 | The [fixture page](../fixture/web/) and shared station graphics are streamed from flash |
| Event history | Variable | Up to 64 segments of 32 KiB, subject to available space |
| Free space | 384 | Reclaim an old segment near this threshold to leave room for settings and updates |

These are planning allowances. The journal batches about 1 KiB, the server reads
assets in 2 KiB chunks and the recent view holds 20 events. Full plans,
snapshots and individual records can require larger allocations. Measure heap
after imports and Wi-Fi startup, during downloads and after repeated
reconnections. Check the largest allocation and collection pauses as well
as free bytes. Consider precompressing static assets only if needed.

One loop owns the model, schedules one-second observations and checks the
deadline before each bounded network pass. The Unix trial uses the same
loop. Test against the [default one-second acquisition period](../../core/defaults.json).
Schedule exact transitions from elapsed time. Check worst-case command delay
and missed edges against the reference and actual polling at different
phases. A mean loop rate cannot demonstrate this. Use integer elapsed time
with [wrap-safe tick differences](https://docs.micropython.org/en/latest/library/time.html#time.ticks_diff).
Keep clock adjustments separate. Feed the [watchdog](https://docs.micropython.org/en/latest/library/machine.WDT.html)
only after simulation progress. Never wait for Wi-Fi, a browser or a slow
download in the timing path.

### Single load comparison

The same bare Pico 2 W ran the K.9 station package from `41821ac` and
the combined package (revision prefix `b8a2d69f90ae`). Both used
MicroPython 1.29.0, onboard flash, Wi-Fi and K.9 commands.
The files grew from 445,549 to 481,908 bytes. Web assets account for
19,989 of the 36,359 extra bytes. The station starts without importing
the test controls. See [startup](../fixture/setup/boot.py).

| Station | Minimum free heap, earlier → combined | History bytes, both | Largest delay, earlier → combined |
| --- | ---: | ---: | ---: |
| Lift Station | 292.8 → 289.6 KiB | 14,597 | 56 → 51 ms |
| Sand Filter | 286.8 → 285.3 KiB | 14,465 | 27 → 70 ms |

For each run, start with an empty journal and an idle station. Use
**Accelerated** inflow and 32 one-second faults at seconds 1 through 32,
alternating power off and pump 1 failure to start. Two local clients
poll live readings with a 750 ms wait. Each downloads four pairs of
[history and experiment exports](experiments.md#browser-traffic-during-a-trial)
in 768-byte pages during the run. Check the boot ID, all 32 activation
times and the final history against the requested plan.

All four runs kept their boot IDs. Each produced 212 records and all
activation times matched. No reading was missed and no export reported
damage or a storage error. A separate Windows update kept Sand Filter,
Wi-Fi and earlier history. These are short trials. The heap figures are
[one-second samples](experiments.md#real-time-appliance).
They cannot capture every allocation or establish a worst-case delay.

**Log storage** • With the journal empty, the Pico reported 1,960 KiB free
before the earlier run and 1,900 KiB free before the combined run. This includes filesystem overhead. After retiring and removing
the earlier trial data the board reported 1,944 KiB free, so the full
60 KiB difference cannot be attributed to the package alone.

With the station stopped, a separate test used the actual
[journal](../fixture/targets/pico/storage.py) to append 64-byte event
records in 1 KiB batches. The first segment retirement came after
**44 full segments (1,408 KiB)** with the earlier load and **42
(1,344 KiB)** with the combined load. Reopening and checking the remaining
records after retirement found no damaged records or storage errors.
That leaves about ten times the bytes in the busiest
[two-week example](#history-and-power-interruption). Segment packing,
frequent restarts and filesystem overhead vary. This test did not
measure flash endurance, real-time delays during rotation or a guaranteed
retention period.

### History and power interruption

Budget about 134 KiB for the busiest two-week example before filesystem
overhead. The [workstation rehearsal](experiments.md#rehearse-history-retention)
uses one boot and an hourly clock sample. Under Unix MicroPython the
normal and fault workloads use approximately 95 and 134 KiB at Lakeside,
and 89 and 106 KiB at Sand Filter. This is three to five segments of the
64 allowed. More activity, repeated boots or less free space can shorten
retention. Compare the [bare Pico results](#single-load-comparison) with actual growth on each fixture.

The [journal](../fixture/targets/pico/storage.py) rotates numbered segments,
checks each line with a short digest and flushes partial batches every
30 seconds. Startup checks the previous tail and opens a fresh segment.
An export freezes the current segment range and last length, skips damaged
records and counts gaps. Sudden loss may discard buffered events. The
[RP2 flash driver](https://github.com/micropython/micropython/blob/v1.29.0/ports/rp2/rp2_flash.c)
uses critical sections during erase and program. Measure delays during
rotation and storage reclamation before trusting this design.

Records are variable-length JSON. Measure event rates, write amplification
and usable space. No retention or flash lifetime is established. Check
[history and restart](experiments.md#history-and-restart) during rotation
and power interruption. A write failure must leave simulation running.

### Local operation

Install over USB with a device-local configuration separate from the
application. Check that updates preserve the selected role, history and
credentials. A full erase requires setup again. Physical access can expose
stored credentials. Use station mode on a 2.4 GHz lab network. Try
[hostname support](https://docs.micropython.org/en/latest/library/network.html#network.hostname)
before connecting. Verify local name resolution on the iPad or use its
DHCP-assigned address from the router.

Keep reads side-effect free and accept only explicit validated commands. Check the host and
[origin of browser commands](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)
against the appliance's own address. Reject cross-site requests and never expose a file browser, remote
shell or update endpoint. Any reachable LAN client can still operate this
login-free interface. Test Safari sleep, wake, stale controls, reconnects
and simultaneous history downloads. Display stale data clearly and never
replay a fault command on reconnect.

### Internet clock and time zone

The board's [clock service](../fixture/targets/pico/internet.py) requests
UTC from [Cloudflare NTP](https://developers.cloudflare.com/time-services/ntp/)
and the named zone from [IP-API](https://ip-api.com/docs/api:json) using the
public network address. The free zone endpoint is HTTP and for noncommercial
use. Neither query authenticates the returned time or location. Neither
sends fixture data. IP location can reflect the provider's network exit.
Check the displayed zone. A USB override skips the zone query. The board
caches a recognized zone separately from Wi-Fi settings. An hourly refresh
uses bounded IPv4 lookups and retries after a minute on failure.
The trial supplies UTC and the local zone from the workstation instead.

Use bounded retries outside output servicing. Test cold boot without DNS,
loss of internet with Wi-Fi still connected, erroneous responses, offset
changes, a repeated or skipped hour and resynchronization during a timed failure.
Resolve an accepted local start once to an elapsed deadline. On correction,
record both time references. Verify that no deadline, dose or recovery moves.
The host packages IANA transitions for 2025 through 2037 and a daily seek
index into the 112-day household schedule. Rebuild after local rule changes.
Clock corrections and offset changes select future household activity by
local time. The starting calendar stays provisional until a usable sample.
Periodic synchronization corrects the application clock, while elapsed
timers use monotonic ticks.

### Graphical experiments

The [shared page](../fixture/web/index.html) presents the
[planner](appliance-requirements.md#graphical-experiment-planner) without
a scripting language. The workstation [server](../fixture/targets/workstation/http_server.py)
binds to loopback. Request threads pass complete edits through a bounded
queue. The station loop alone admits changes, checks the run revision and
serializes snapshots. Both targets use the same
[32-step planner](../fixture/core/planner.py) and [station view](../fixture/core/view.py).
The [appliance server](../fixture/targets/pico/server.py) admits up to four
clients with bounded reads and writes. It has no speed or simulator input
endpoint. The station loop accepts one manual electrical change per observation.
The request revision protects pending edits from obsolete forms. Measure
response time and heap costs on the board before enabling physical outputs.

The workstation serves the simulator's [station artwork](../../targets/simulator/web/station-parts.js)
directly. Share the float and pump drawings, relay face, names and meter
formatting. The appliance package includes just that static file from the simulator.
Each model supplies its own level, float contacts, relay states, pump
behavior and counters. A shared display cannot independently verify the
station's DAS outputs. Use the [reference cases](lakeside-reference-cases.md)
for that check.

Test the suggested next-call failure. Verify that the first commanded word
already reflects missing current. Change another pending row during a hold,
reject stale submissions from a second tab and cancel with an independent
manual fault active. Verify the original monitor run, time and water level
continue. Close the browser during a short failure. Check its start and
clearance in the history after reconnecting. Verify repeated experiments,
invalid files, conflicting holds, all 32 steps and downloads during activity.
On the Pico, interrupt a plan write and confirm that a valid prior copy
survives for inspection. Reboot into healthy Standby with no active plan.

## Bench test sequence

**One K.9 load • Bare Pico 2 W.** The extracted Windows installer
upgraded the earlier Bench Test and kept the Wi-Fi settings. Build & Test
rejoined at the build address with all signals off. Each station was
commissioned separately with bare pins. Both reached standby, entered
service at their own addresses and paused with commands off. Test requests
exercised IN0–IN11 individually, release after each, all twelve and standby.
A USB reset during a Sand Filter IN11 command returned to paused service
with all commands off. Confirmed return restored standby (`0x140` at
Lakeside and `0x106` at Sand Filter). GPIO readback also matched every
guided pattern and release in all three modes. No DAS, wiring, case
or meter was connected.

**Earlier standalone Bench Test • USB alone.** After a full flash erase and a verified empty
MicroPython filesystem, Bench Test started with no station or saved
network. The iPad joined **fixture-build**, set up private Wi-Fi without
a station choice and opened [Bench Test](http://fixture-build.local/)
with all commands off. A USB check found the saved Wi-Fi file and no
station settings or schedules. GP0–GP11 read low. After a reset the Pico
rejoined Wi-Fi at the same name. Two live readings showed a new boot,
an advancing timer and zero commands. No relay command was sent.

**Earlier disconnected trial on the same Pico.** The Lakeside fixture rejoined
Wi-Fi after restart with a synchronized clock, the standby command
`0x140`, inflow off and no active experiment. The earlier history and saved
plan were intact. With Bench Test installed, the iPad showed **All commands
off**. Harness IN3 showed K4 and R62. Next and Back selected Other 11
and Solo while all commands stayed off. No relay was commanded.
Pin voltages, relay operation and the second Pico still need physical checks.

For the next phase, protect the [qualification window](appliance-requirements.md#purpose-and-boundaries)
by measuring Pico limits early. Keep plan editing and graphics
in the browser. Load only the selected station on the Pico. Review the
[Lakeside cases](lakeside-reference-cases.md) against the build drawings.
Use a separate board for Sand Filter so a long Lakeside experiment can
continue through Sand Filter preparation and bring-up.

1. **Test feasibility on a Pico with no energized fixture outputs.** Combine
   representative Lakeside computation, Wi-Fi traffic, logging, garbage
   collection and watchdog operation. Stress slow clients, flash rotation,
   clock wrap and power interruption. Measure timing and memory headroom.
   Try [frozen bytecode](https://docs.micropython.org/en/latest/reference/constrained.html)
   if RAM is tight. If timing still fails, assess a compiled timing component
   before considering full C/C++ firmware or requesting feature reductions.
2. **Qualify Lakeside behavior.** Apply the [independent reference cases](#independent-reference-cases)
   and deliberate errors, then compare desktop and schematic traces. Replay
   the fixed output through production logic offline. Verify the iPad
   controls and recovery from every fault.
3. **Qualify physical delivery under supervision.** Follow the
   [fixture guide](../pcb/output/pdf/das-fixture-assembly-and-test.pdf), including dummy
   loads, all channels, the Lakeside drill, independent supplies and USB
   handoff. Compare logged commands with real DAS readings and monitor
   observations using one Modbus master. Keep electrical acceptance separate
   from ordinary long-term observation. The existing procedure still requires
   supervision.
4. **Qualify Sand Filter separately.** Compare the Sand Filter role with the
   [Sand Filter cases](sandfilter-reference-cases.md). Repeat the electrical
   checks on the second board. Verify timing, mapping, delivery and fault
   recovery against its own DAS readings.
5. **Exercise the paired monitors.** Keep both fixtures independent.
   Start with healthy operation. Overlap warnings, restore one station
   while the other remains in trouble and check the monitor handoff and
   fallback. Compare both histories and the recorded household texts.
   Reserve time to repeat affected cases after fixes.
