# Septic Monitor Requirements

Current protocol and per-target executable revisions are defined in [core/software_version.py](../../core/software_version.py).
Protocol Version 1 is an unreleased format label, not hardware acceptance. The
hardware-demonstrated Version 1 release milestone still requires actual operation
on the monitor hardware; simulation/offline packages do not establish it.

## Purpose

Give the HOA timely awareness of Lakeside high water and other septic failures,
and visibility of the unattended mountainside sand-filter station. Consequential
failures can make homes unusable far from their owners' primary residences.
Observe existing controls without affecting them; the monitor never operates or
inhibits pumps. Monitor failure must not interfere electrically with the panel.

## Intended Operating Environment

Plan for one or two cellular monitors serving four households, a handful
of subscribers and occasional simultaneous use of the local web pages.
Expect infrequent changes to subscribers, administrators and station
settings. Configured capacity limits can exceed this everyday workload.

For planning, expect one or two significant septic incidents a year and
roughly one power outage a year or fewer. Cellular reception is generally
good. Both stations may use the same tower, so one outage could interrupt
texts from both. These estimates guide engineering decisions. Verify
actual equipment and carrier behavior during commissioning.

The monitors supplement the existing controls, alarms, household
coordination and professional service. They may run unattended for months
between incidents. Prioritize correct household instructions, timely
warnings, credible recovery reports and straightforward equipment
replacement. Favor automatic recovery from ordinary interruptions and
make persistent failures apparent through existing reports and checks
where communication remains possible.

Apply the [engineering tradeoffs](../../../docs/project-principles.md#match-engineering-effort-to-the-consequences)
when evaluating exceptional loads or simultaneous failures. The operating
estimates leave the specific requirements below in force.

## Signal Evidence for Monitor Behavior

Requirement adopted November 15, 2026: the installed monitor is the end
target. Base warning detection, message flows, household advice and recovery
claims on signals available through its documented actual panel pickoffs and
other verified monitor interfaces. Apply this requirement during proposal and
wording design, not only during implementation.

Distinguish directly sensed float positions, conditional or latched controller
outputs, motor-current indications, operator-recorded settings and inferred state.
Assume intact sensing wires for valid, consistent readings. State observed
conditions directly. If the same station reports missing control power along
with pumping permission, a pump request or pump current, report conflicting
power readings and keep the water restriction. Never combine signals from
different stations to infer a conflict. Treat missing readings as unknown.
A current indication does not establish motor health or hydraulic flow. A
recorded pump setting is not measured selector feedback. Claim dose-cycle phase
only to the extent supported by measured signals or explicitly qualified
inference; startup, observation gaps and unverified timing can leave it unknown.
Keep approved/proposed pickoffs distinct from commissioned, hardware-verified
inputs. If a required observation is unavailable, identify the sensing gap and
limit the conclusion or wording accordingly.

Simulation may exercise proposed behavior and hydraulic/timing bounds, but must
present the common monitor logic with only the signals available in the intended
installation. Exact simulated liquid depth, flow, failure cause, selector or
timer state must not supply hidden evidence to installed warning logic or
subscriber messages. Simulator inspection graphics may show physical model
state separately. Simulation results do not establish field sensing or hardware
acceptance.

### Panel input confirmation

At both stations require **two consecutive valid readings of the same value
per input**. Apply this to every initial value, assertion and release, including
High Water, panel power, motor current and any enabled shunt-trip input. Use
the ordinary one-second polls. Never request another read to confirm a change.
The second reading establishes the observation time. Start any applicable
[condition check](#panel-alarm-qualification) on that poll. Do not backdate
events or shorten a response, recovery or notification interval.

Keep the last confirmed value while a change is pending. One differing reading
cannot raise or clear an alarm, add a start or reset a recovery interval.
Defer [new water-use permission](#household-notification-timing) if the latest
reading contradicts the required clearance. A steady input can confirm while another changes. At startup keep
overall quality unknown until all required inputs have a baseline. Issue a
confirmed High Water warning even if another input has no baseline yet.

A failed or invalid acquisition, polling stall, restart or monitoring suspension
breaks continuity. Require fresh confirmation and keep unresolved warnings.
A missing optional input loses its evidence immediately and cannot establish
a release. Count no pump start across a gap. Keep raw readings available for
service checks. Short events can be missed, including a genuine brief run or
trip signal. This rule applies to monitor observations only. Physical controls,
fixture outputs and simulator panel indications keep their own timing.

### Panel alarm qualification

Evaluate each condition once per ordinary poll using confirmed inputs.
For a counted condition use the same count as for individual inputs.
The poll that first shows the complete condition counts as observation
one. Require the same condition on the next valid poll to raise a warning.
For a timed condition measure continuous elapsed time from observation
one without an additional count.

| Condition | Required evidence before raising |
| --- | --- |
| Lakeside common alarm active with High Water inactive | Two consecutive observations |
| Sand Filter control power present with Redundant Off dry | Two consecutive observations |
| Observable float conflict | Two consecutive observations of the same conflicting pair |
| Both switches recorded OFF with powered automatic permission and S1 or S2 demand | Two consecutive observations |
| Expected automatic supply missing | Five seconds |
| Motor currents inconsistent with permitted responses | Five seconds |
| One switch OFF and one AUTO, powered exclusive S1 request with neither motor drawing current | Five seconds |

With a sustained change first read at second 10, confirm the input at 11.
High Water, control power loss, an enabled shunt-trip indication and
meter changes use that input immediately. A counted combination can
qualify at 12 and a five-second check at 16. Apply the
[household notification wait](#household-notification-timing) from
qualification. The separate pump-switch warning uses its existing direct
delivery and reminder schedule. Recording a switch setting still takes
effect immediately.

An absent or unobservable condition breaks its pending run. A reading gap,
stall, monitoring suspension or restart discards pending evidence.
STATUS may report a check in progress. A request cannot advance the check.
Enter only qualified problems in alarm history and LOG. Preserve active
warnings across gaps. Clear the common alarm and low level on confirmed
absence. Require observable agreement to clear a float conflict.
Keep the existing pump and supply recovery evidence, Lag stages and longer
operating checks. No additional confirmation of recovery is required.

## Alternator and Pump-Switch Operating Assumption

Operating assumption adopted November 15, 2026, for both stations: the alternating
relay is correctly set to reflect the physical pump switches. When one pump is
OFF and the other is AUTO, the relay is locked to select the working pump for
normal lead doses (A for Pump 1, B for Pump 2). When both pumps are AUTO, normal
alternating operation is selected. Do not assume ordinary doses continue to be
assigned to a deliberately disabled pump or treat intentional unequal duty as
evidence of malfunction.

Use this assumption in capacity analysis, warning/recovery proposals and message
design. A pump setting recorded with the monitor remains operator-reported, not
measured switch or relay feedback. The assumption does not establish actual
motor operation, flow, timer phase or automatic transfer of additional Lag
requests to the remaining pump; those conclusions still require the documented
circuit behavior and available evidence. Do not invent automatic pumping when
both switches are OFF or normal timed operation when a switch is MAN.

This records intended operating conditions, not completed hardware verification.

## Controller Connection Boundaries

Installed wiring constraint, November 15, 2026: no monitor connection may touch or
load any intrinsically safe circuit in the Lakeside panel, including float leads,
float sensing terminals and associated IS conductors. All Lakeside pickoffs must
be on electrically appropriate non-IS controller circuits. This prohibits using
float-side connections to supply independent Lead/Stop observations; the current
software expectations and proposed drawings require reconciliation.

The confirmed Sand Filter controller circuit instead switches nominal 120 VAC
through its floats without that intrinsic-safety interface. Compatible protected
pickoffs are possible there, subject to field voltage/common/loading verification.
Its latched Lead and conditional Stop/Lag voltages still do not establish all
physical float positions independently. See the
[capability review](../engineering/panel-sensing-capability-review.md) for proposed
input changes and open questions.

## Measured Controller Requests

Use the required S1/S2 observations on both controllers and the
correct-alternator assumption. Lakeside IN0–IN9 are High Water, S2/Lag, IR3 held
demand, S1, two motor-current indications, fused L1 at R4:8, common alarm, permission
after IR4 NC and K3 switched shunt-trip voltage. No IS-side connection is allowed. Sand Filter uses IN0–IN10,
including S1 at IN9, S2 at IN10 and untimed Lag at IN5. The two Boolean
pump-running keys indicate current above threshold on the corresponding motor
branch, in order at Lakeside IN4/IN5 and Sand Filter IN6/IN7. Preserve the
separate contactor-driven panel lights and meters. A start for monitor totals
is a rising [confirmed current indication](#panel-input-confirmation). Time totals follow confirmed current.

Do not reconstruct timer phase or count completed cycles to accelerate Lag
deadlines. The separately approved fixed-size Stop-anchored maintenance watch
does not change those deadlines. Use a five-second response grace for measured requests versus
motor current under recorded switch settings. Current is not
proof of flow. Default normal settings are AUTO; a declared OFF is intentional.
See [water-level warnings and recovery](#water-level-warnings-and-recovery) for
the Lag stages and Stop-based recovery qualification.

One manually turned-off pump alone does not impose water-use restrictions.
Consistently say "Pump 2 is manually turned off." with the actual number. A
confirmed pumping warning, with no recorded OFF, may send administrators one
conditional PUMP-setting reminder per continuous episode. Lag alone does not
trigger it. The RAM-only suppression may repeat after reboot; it is not a
persistent acknowledgment or proof of handset receipt.

The observations and wiring references are approved design sources, not field
acceptance. Physical commissioning must verify that the installed wiring agrees with the software release.

## Simulator Phone Controls

Phone simulation has one row: Messages and browser icons left, Settings with a
phone icon right. No Latest/Clear/Display controls. Newly delivered texts follow
the latest message unless the physical phone is being manipulated; preserve active
scroll position and text selection. Resume following subsequent delivery after
interaction ends. Keep backend acquisition running. Use readable monospaced
messages sized as the [simulator reference](../engineering/simulator-introduction.md#direct-physical-pump-interaction)
specifies; retain phone/browser controls and diagnostics.

## Expected Installation and Subscriber Use Cases

See [the policy decision](../decisions/decisions.md#simpler-subscriber-recovery-policy--november-13-2026).

The installation serves four vacation homes. Audience background is in the
[Target Audience Profile](../../../docs/audience-profile.md). Either station may be
installed first and remain the only monitor for an unknown interval; do not impose
a short standalone timeout. Installing the second station includes pairing with the
already-serving station. Two independently maintained lists over a long period are
not an expected operating mode. Membership changes slowly; recovery from a complete
valid fingerprinted copy is acceptable without reconciling individual entries.

|ID|Expected situation|Required outcome|
|-|-|-|
|SUB-01|Lift Station installed first|It monitors and manages its local subscribers throughout the standalone interval. No warnings about a partner that has never been configured.|
|SUB-02|Sand Filter installed first|It monitors and manages its local subscribers throughout the standalone interval, however long that lasts.|
|SUB-03|Sand Filter added after Lift Station|Pair during installation. Preserve Lift Station's complete list on both; Lift Station continues managing changes.|
|SUB-04|Lift Station added after Sand Filter|Pair during installation. Preserve Sand Filter's complete list on both; Lift Station then takes over managing changes. Its initially empty list must not erase the existing list.|
|SUB-05|Unexpectedly both stations have populated valid lists at first pairing|Installer chooses one complete list in the web interface before replacement. Show names/numbers, weekly preferences and permissions. Never merge or guess from dates, size or station role. This is an exception, not the normal setup flow.|
|SUB-06|Neither station has subscribers when paired|Start with an empty shared list; do not invent or seed recipients. Subsequent subscription management occurs at Lift Station.|
|SUB-07|Established pair temporarily loses communication or participation is disabled|Retain Lift Station as sole editor. Sand Filter keeps its copy and directs changes to Lift Station; a communication outage does not mean unpaired.|
|SUB-08|Either station's subscriber file becomes corrupt|Recover a whole validated copy automatically from its established healthy partner, otherwise a validated local backup. Restore membership, weekly preferences and permissions together; no provisional/manual subscriber stage. Then resume ordinary Lift Station authority.|
|SUB-09|No complete valid subscriber copy is available|Continue local monitoring, explain the delivery limitation and require explicit repair. Do not guess recipients or silently seed defaults.|
|SUB-10|Saved pairing is corrupt or uncertain|Keep local monitoring; repair from a validated local copy or an authenticated mirror of the same finalized relationship. Without that evidence, require service confirmation. Uncertain pairing must not grant Sand Filter independent editing or revive an old partner.|

Handover preserves existing memberships, weekly preferences and permissions; owners
do not resubscribe when the second station is installed. After pairing, Lift Station
alone changes the shared list and synchronizes Sand Filter. Fingerprints establish
integrity, not recency. When two valid current lists differ during ordinary paired
operation, Lift Station remains authoritative. A validated Sand Filter copy may
repair corrupt Lift Station storage without becoming an ongoing second editor.

Successful automatic recovery is quiet: no warning or restored text for a repair
that finishes automatically. If an unrecoverable failure has already sent a warning,
one monitoring-restored notice closes that incident after fresh complete readings.
A known-good running copy can repair local disk corruption immediately. On cold
startup, allow the trusted active partner a bounded opportunity before using a
SHA-256-validated backup. No valid copy leaves status degraded; later trusted peer
replies may still heal it. Repair pairing only as specified in the storage recovery table.

Initial Setup starts at the incoming unit. A lab check verifies SMS, role and
protocol compatibility without pairing. Field enrollment requires the running
monitor's number and a one-time approval from one of its registered SMS
administrators. The Lift Station owns the paired list regardless of who starts
enrollment. Send connection confirmation with normal STATUS to the approving phone.

## Monitoring

* Give confirmed High Water the highest priority. Generate the warning on
the confirming poll. Establish actual cellular delivery and latency on hardware.
* Use the [water-level warning stages](#water-level-warnings-and-recovery) for
persistent Lag. Detect observable float disagreement, unexpected or missing pump
operation, long runs and repeated Lag demand.
* Interpret each panel's actual latches, alternation and timed dosing. Lakeside and
Sand Filter are separate profiles in one software architecture, using the
installed DAX and Sand Filter controller drawings as their baselines.
* Read panel signals through the shared read-only Modbus reader interface. Default
DAX uses ICP M-7058D-16 over RS-485. Preserve the accepted input mappings/pickoffs
in panel-monitor-interconnect.md and the [Lakeside pickoff schedule](../engineering/fieldwork/lakeside-monitor-wiring-worklist.md#pickoff-schedule) and [Sand Filter pickoff schedule](../engineering/fieldwork/mountainside-monitor-wiring-worklist.md#pickoff-schedule).
Panel input mapping and acquisition settings are fixed in each software release.
Wiring changes are delivered as a new release, never configured in the field or by shell.
The reader and running monitor use the same release-owned assignment. Physical
verification confirms the installed wiring matches that assignment. Both stations require IN.COM1, the common for IN0–IN11; it is not a sampled input. IN.COM2 is unused. The proposed sensing common does not imply a connection to the DC return or protective earth.
* Use one fixed-threshold current switch per pump. Each input indicates current
above the switch threshold. It cannot establish rotation, motor health or delivery.
Local panel lamps and meters still indicate contactor operation. No backup power or unpowered-outage SMS claim.
* Stale, missing and invalid readings must remain distinct from normal operation.
Use conservative startup/restart assumptions and known observation intervals.
Use the operational monotonic clock for local reading age, independently of
calendar-time corrections.
* Hardwire each monitor to its own dedicated 120 VAC supply breaker. Keep the existing Sand Filter receptacle separate. No local mode or power switch,
digital mode input, timed manual override or secondary alarm engine is required.
Loss of monitor power leaves pump controls independent. Restore operation from
saved configuration and the current local appointment after power returns.
* Keep latest abnormal condition and latest high-water onset/duration in RAM.
Only the [administrator review](#administrator-review-of-pump-warnings) may
close eligible pump concerns before automatic recovery.
* Approximate cycle/hour totals survive restart. No persistent individual-cycle
timestamps or unlimited pump-operation journal. Retain the totals-history origin.
Present lifetime starts, runtime and average per start together under Health.
* For each station, count Regular Pumping (timed S1) and Extra Pumping (Lag,
S2) separately for today, the current month and the current year in station
local time. Count a witnessed automatic request once when matching new motor
current is observed. Count simultaneous S1 and S2 with both responses once
each. Do not assign ambiguous single-motor feedback to two requests. With one
pump recorded OFF only its AUTO partner can answer S1. Exclude manual or
unknown assignments. At Sand Filter, untimed Lag alone adds no pumping.
* Total extra pumping time for the same three periods using elapsed time
between consecutive qualifying observations. Split duration at local midnight.
An occurrence belongs to the date its response began. Exclude gaps, downtime
and scheduled plumber visits. Resume from a fresh baseline without counting
an already active request as a start. No ratio alarm or change to continuous
Lag detection. Retain all nine totals in the existing snapshots. Old histories
start calendar accounting with the first confirmed reading after upgrade.
* Show when calendar counting began during a partial first year. Show elapsed
active pumping time or the last observation this session when known. Qualify
the duration as a minimum if the monitor missed the start. Omit
zero extra periods and hide the group without extra activity. Ongoing
pumping and observed duration remain visible across boundaries.

## Communications and Subscriptions

* Default to 100 recipients. Save names, numbers, update preferences and roles in
  simple text outside installed code. Accept US ten-digit numbers and optional
  formatting/+1; display US numbers conventionally. Aliases do not affect permissions.
* For enrollment, LIST, HELP and removal, see [subscriber commands](#subscriber-commands)
  and [administrative removal](#separate-administrative-removal--november-17-2026).
* Follow the [cellphone message style](../../../style_guide.md#cellphone-message-presentation)
and [reader conventions](../../../style_guide.md#edit-for-clarity-and-use). Use a
single interval formatter. STATUS DETAILS
groups each named station's septic readings and monitor/software diagnostics,
includes version, and presents the link once rather than appending a full STATUS.
* Do not broadcast ordinary pump starts or separate pump-total storage warnings.
  Keep storage concerns available in [monitor fault reporting](#monitor-fault-identification-and-administrator-reboot).
* Homeowner STATUS, welcome summaries and weekly check-ins use the latest
[confirmed local readings](#panel-input-confirmation) in memory. Answer a
standalone request immediately, even when current readings are unavailable.
Never wait for or initiate another local poll. Apply the local age limit
(`status_max_age_seconds`, five seconds by default). A pending change leaves
the last confirmed value in effect. A paired request still needs a new
partner report. Allow up to 30 monotonic seconds for it. Known High Water
bypasses the wait.
Healthy reassurance requires every configured participating monitor to have good,
non-suspended readings no older than five minutes, no operational warnings,
no pending local rule qualification and no other condition requiring restrictions. One correctly selected working
pump may remain in normal service while the other is OFF. Missing, stale,
disabled or failed observations cannot produce a healthy message. Keep source age
separate from link verification age. These are application response deadlines,
not guarantees of carrier transmission or handset delivery.
* STATUS gives current advice first. Include unresolved concerns, pump switch
exceptions, pending checks and at most one recent problem within a week. Summarize
healthy readings. Keep routine activity and diagnostics in STATUS DETAILS. Use existing RAM
records. Missing/stale/suspended readings remain explicitly uncertain. STATUS DETAILS
and local Health show the station's calendar activity, individual pump states
and monitor diagnostics. Include Tank and Controller for a station with active
or suspected septic trouble or unresolved high water. Always offer the signals
and cumulative per-pump totals in expandable Health details. Keep both reading
ages there. In summaries show septic age only above five seconds and diagnostic
age only above 45 seconds. Identify unavailable ages. During a plumber visit
explain suspension instead of aging the paused septic sample. Do not
introduce contact lists, contact names or HOA-chat instructions into notifications;
retain subscriber records solely for message delivery and existing permissions.
* Failed acquisition immediately makes quality unknown, but notify only after 30
continuous seconds. Brief failures send neither warning nor recovery. Existing
warnings remain unresolved. Recovery says monitoring works again only when all
configured monitors have available fresh observations; otherwise report partial
monitoring. Apply the [shared heading policy](../engineering/cellphone-message-presentation.md).
* Alarm reminders back off: urgent high water 15min/30min/hourly; others 1h/2h/4h,
subject to the quiet-hours/unchanged-reminder policy below.
Transmission retry is separate: bounded queue, one sender, timeouts/backoff and
expiry, without blocking input polling. Do not require homeowner acknowledgments.
* Preserve notification episodes/reminder progress across reboot in one bounded,
checksummed record. Save after a successful local batch or acknowledged
acceptance by Lift Station. Missing/corrupt state,
backward clocks, role mismatch and failed saves favor another warning. Coalesce
overdue reminders; never replay a backlog. High water covers related local pump
notices/clears while independent monitoring faults remain visible. A remaining
pump problem is folded into the qualified recovery notice, then resumes warning
reminders. Current readings and recovery qualification never restore as fresh.
* Corrupted subscriber files must not prevent local monitoring. Whole-list recovery
and subscription authority follow SUB-01 through SUB-10 above. Never overwrite a
valid backup with corrupt bytes or infer missing recipients. Protect saved lists
and pairing with bounded integrity records. Never automatically restore an old
endpoint or damaged stage. Recovery notices must not claim septic health or
complete monitoring without fresh evidence. Validate via existing I/O work; no new
worker or dependency.
* Supported native sending uses vendor pduSMS for long human messages. Dependency
failures must name what is missing and give specific installation instructions.
Submission is not delivery; partial vendor submission may duplicate on retry.
* Native receive uses Advantech's current six-word uppercase/spaces-equals hook.
No speculative seven-word/full-text bypass. Long simulated phone input is allowed
independently; do not invent incoming concatenation behavior.

## Two Stations and Protocol

* Either monitor can operate alone during shop work or the staged rollout in SUB-01–SUB-04.
No configured partner means no partner clutter/failure chatter. Pairing lifecycle
uses authenticated local web service access to start setup and remove a monitor. SMS pairing changes are not permitted except for approval of a specific pending enrollment. Removal stops and erases the selected monitor; the other unit continues independently. Distinguish remote erasure confirmation from an unreachable peer.
* Lakeside owns changes to the paired phone list; Sand Filter stores its durable
replica and uses the [notification handoff](#qualified-pump-concerns-and-notification-relay).
The source owns wording and recovery; restricted audiences remain restricted.
Pump OFF/AUTO announcements and administrator hints use the common relay.
* Two-hour link supervision runs during weeks of inactivity, normally initiated by Lakeside; Sand Filter initiates after an overdue primary. Confirmed scheduled-check failures send one direct subscriber warning from either
surviving monitor; verified communication recovery sends one follow-up. Manual
PING failures do not broadcast warnings. An outage message describes unavailable
monitoring and asks for a monitor check; recovery reports full or partial
monitoring, never septic-system health.
A bounded self-SMS probe runs once per outage and on public Wi-Fi request under
Cellular Test → Test Loopback; no new SMS command, thread or durable history.
Exact own-number/token matching and a five-minute deadline prevent reply loops.
Carrier self-messaging is a shop-acceptance hold. STATUS DETAILS and the
Cellular Test page show the latest self-text result.
STATUS DETAILS ends with one link statement and no link heading. A fresh
successful exchange needs no verification age. On timeout report no reply and
the last successful contact if known. Keep source-reading ages, incident history
and unavailable readings distinct from link health. Public PING checks round trips.
* Classify corrupt peer traffic separately from no reply/unsupported messages.
Maintain 30 daily RAM buckets, reporting today/7-day/30-day damage proportions
with sample sizes. Omit error-free summaries; retain unresolved failure evidence.
* Different released software versions must interoperate. At the first released
baseline freeze schema codes, capability advertisement and supported encoders/decoders;
unreleased development layouts may be replaced directly. Reject
unsupported required behavior without partial changes or false success.
* Minimize every inter-monitor overhead field and omit unnecessary descriptions.
Dense uppercase-safe encoding and schema-defined positions are acceptable.
Unknown optional positions/codes must be handled safely. Bound all state/memory.
* Every inter-monitor frame fits one GSM SMS/hook word. Core owns splitting,
assembly, integrity, deduplication and applicable acknowledgments/retries. Supported
pduSMS long output to phones does not replace inter-monitor application chunks.
* Keep one definitive protocol reference, with released evolution beginning at
the first explicitly declared release point; protocol Version 1 alone is not
a release. Current exact development layout and acceptance
limits: docs/engineering/inter-monitor-protocol.md.

## Architecture, Storage and Longevity

* Maintainable Python core with replaceable reader; one target/modem per installation.
Share behavior, not copied code. Isolate Advantech integration from simulator UI,
fault injection/activity generation/virtual clock. No simulator production branches
or dependencies merely for convenience. No C++ rewrite without a justified need.
* Retain the one-second standard acquisition cadence. Call the standard reader
  in the monitor process and exercise the same acquisition and health policy in
  simulation. Use bounded read transactions, shared progress deadlines and the
  vendor application watchdog where available. A handled read or cellular error
  is not a software stall. Preserve deliberate maintenance stop and bounded
  automatic software recovery. Arm the firmware timer at supervisor startup,
  keep it independent of the software quota and disarm only for intentional
  shutdown. Firmware enforcement remains subject to bench verification.
* Use target-selected operational clocks; native I/O/supervision stay real-time.
Simulator clock affects both monitors, phone and activity. Manual input remains
usable during link loss. Simulated daily activity follows simulated days.
* Discrete natural-unit speed stops and simulator-only quiet-time skipping support
interactive long runs. Show evaluated year/date/time and mark extreme speeds as
requested ceilings. Pause restores inspection; phone commands can process without
advancing simulated deadlines. Never add native scheduling branches for speed.
Multi-year execution, including command-line scenarios, requires explicit opt-in.
* Randomize independent work due at the same simulated instant in the paired
simulator and endurance tests. Record a replayable scheduling seed separately
from physical and communication fault inputs. Preserve station identities,
causal order, queue rules and deadlines. Keep scheduling out of the native target.
* No SQLite. Two fixed 1024-byte alternating CRC counter snapshots, changed-state
checkpoints about every 12 hours, including idle intervals, plus an eligible changed-state
  checkpoint on orderly stop. Accept unsaved-loss risk;
write failures must remain visible. Do not guarantee 25-year flash lifetime.
* RAM-only reports, bounded events/history, volatile queues/test state. Persistent
subscriptions, counters and pairing state survive intended update/reboot procedures;
verify actual firmware preservation, back up and never mix simulation/live data.
* Separate input polling, sending, communication progress, incoming processing,
checkpoint writing and diagnostic collection so slow operations do not block
important detection or application request deadlines. Keep one submission worker;
partner and request progress must not wait for it to finish a modem operation.
  A checkpoint-only stall degrades persistence without independently requesting a
  restart; essential-worker stall recovery remains unchanged. See [runtime ownership](../architecture.md#runtime-ownership-and-synchronization).
* Native install provides prerequisites, authenticated browser integration, start/
stop/restart supervision and isolated bundled tests. No automatic router-wide
control, modem-port takeover or unsafe public SMS authorization.

## Usability, Quality and Handoff

* Generic, concise and professional owner/admin/installer PDF guides; plain lay
language, restrained emphasis and useful physically identifiable instructions.
Editable guide sources stay under docs. The guide build updates reader PDFs and their checksums together. All delivery targets use the verified reader copies in the repository’s guides directory. Drafts stay under build. No one-page restriction. No ordinary JSON.
* Compact phone retains realistic proportions, visible identity/name and commands,
Messages/Wi-Fi/Settings on main display, long input and clear failure feedback.
Enter clears after acceptance; Send retains text. Keep browser/OS movement limits
honest. Station views focus on physical state; wire inspection is opt-in.
* Simulator wire inspection uses the bounded live ring only; no archive/download/import feature.
  Use one directional fault-control group and fixed-slot station traffic indicators.
* In the simulator, select a delay of 0–45 simulated seconds per SMS part.
  A single 0–100% slider (default 100%) sets the chance of delay and corruption.
  Draw separately for each. Corruption has its own toggle, initially OFF.
  Full startup clears blocking, delay, corruption and pending parts in both
  directions. A virtual monitor reboot preserves these test choices.
  Keep the bounded queue and scheduling in the simulator for standalone and
  paired hosts. Add no transport work, threads or packages to the installed core.
* Use focused unit tests for routine changes. Run browser tests for affected
  browser behavior and build acceptance. Check resizing, controls, long input,
  link contents and clocks with isolated data. On every GitHub push and pull
  request, check Ruff formatting and lint and reject regressions in complexity,
  purpose explanations and type coverage. Follow the
  [Python review rules](../development.md#review-a-python-change).
  Reserve local quality checks for requested extended runs. Explain narrow lint
  suppressions. Keep development and browser dependencies off the hardware.
* Multi-year tests run ONLY on explicit authorization for the current work.
* Every build reports source-sharing percentage/counts and separate script/UI counts.
Every implementation reports simulator effects on native/shared code, even none.
Proactively flag features threatening commonality or installed simplicity.
* Consolidated current requirements/design, maintenance rationale and useful septic
background must support a future developer or different LLM without chat access.
Retain pre-release rationale and evidence where they explain a current constraint, rejected alternative, or unresolved discrepancy. Omit routine chronology from current requirements. New features wait for explicit
implementation authorization; do not auto-open browser windows.

## Open Hardware Gates

Verify physical wiring/non-interference/polarity, installed timer behavior, breaker
power restoration, exact hook/encoding/pduSMS semantics, T-Mobile receipt/throughput,
startup/reboot/update recovery, storage preservation, SMS delivery and receipt with
all cellular IP traffic blocked and the Mobile
WAN connection check disabled, NTP-only data-session time synchronization,
RTC retention across power loss, and Pacific time zone/DST.
Check internal-temperature availability and margins. No hardware acceptance is
claimed. PARTS.md records procurement facts; hardware-bring-up.md records checks.

Before purchase, confirm the T-Mobile plan registers and delivers SMS when
the device sends no data (some IoT plans require a data session; LTE attach
normally creates one). A forced session is acceptable under the Network
Isolation decision.

## Virtual Site Model

Default four built vacation homes; allow other home counts/site parameters in
System Configuration. Main controls expose occupancy mode/count, not routine
engineering assumptions. Warm weekends dominate seasonal occupancy. Use four-person
families, guests on half of visits and adjustable 60 gal/person/day. Preserve
coherent visits and varied within-day water use. Water volumes/levels and independent
physical panel logic generate float/pump signals through normal acquisition.
Use configurable pump curves, transport dimensions/rise, tank area/float levels,
timers and sandfilter delay, with estimates labeled. No presumed interstation
flow ratio or independent downstream cycle generator. No native occupancy machinery.

Monitor presence is persistent and independent of the physical simulator. Both
panels operate with neither monitor installed. Installing at either panel
starts a fresh monitor and keeps the plant, peer and clock running or paused
as before. The simulated phone identifies the physical panel even before role selection.
Guided setup requires a matching station choice. Use the assigned station number
and suggest the installed peer’s number when available. The person installing the
monitor still chooses whether to join the other monitor and approves the text. The cellphone TO list shows only
installed monitors. Use the confirmed Remove Monitor button to physically
remove a simulated unit without resetting the plant. Reset Simulation uses the saved installation layout. A lone installed monitor starts in standalone mode. With both monitors installed, reset preserves their saved pairing.
A full simulation reset or backend restart starts both virtual panels with pump
switches in AUTO, the alternating relay in ALTERNATE and monitor breakers
on. Clear forced and held floats and derive fresh readings from the
starting water levels and panel wiring. Reset the simulated monitors’ reported
pump settings to AUTO for the fresh run. Rebooting a single monitor preserves
the rest of the running simulation. To remove one monitor from service, use **Remove Monitor** through Service Sign-In. Verify enrollment, removal and corruption recovery in the simulated handset.

## Current Pump Availability and Sustained Operation Policy

Administrators record each physical pump switch with PUMP 1/2 OFF or AUTO, or the
matching authenticated web control. Persist declarations, announce actual changes,
never control pumps or infer automatic duty transfer. Suppress imbalance/missing
pump claims due solely to OFF; retain High Water, unmet demand, unexpected OFF-pump
activity and remaining-pump long-run checks. Show OFF with station pump readings
in STATUS and STATUS DETAILS, separately from monitor resource diagnostics.
Reply privately to accepted PUMP texts with both switch settings and the red
ALTERNATING RELAY switch position. If both pumps are marked OFF, say automatic
pumping is unavailable. Use the configured origin name as the SMS heading.
With automatic power available, an exclusive S1 request that outlasts the
response grace with no motor current and one pump marked OFF indicates
a missed start of the available pump. Do not blame the alternator.
Name a pump only if every allowed assignment requires that pump. Otherwise
describe an unidentified missed start. Unexpected current needs separate wording. Warn all subscribers using the existing warning
backoff. When both pumps are marked OFF and automatic demand is observed, warn
that automatic pumping is unavailable. A measured response from the AUTO pump
on an exclusive S1 request clears the suspected mismatch. The monitor does
not measure the red switch position.
Ordinary Lag alone is not abnormal. Keep the existing extra-pumping deadlines.
Uncleared Lead demand for 24 hours warrants a water-use warning even with one
pump recorded OFF. Current alone cannot establish delivery.

### Repeated Starts by Only One Pump

With both pumps recorded AUTO, at least eight observed starts on one motor
over at least six hours without current on the other warrant one PUMP CHECK
advisory. Name both pumps and the observation interval. Ask for a check of
the switches and alternating relay. This alone imposes no water restriction
and has no periodic reminders. Retain the observation in STATUS, STATUS DETAILS
and LOG. High Water takes priority. Missed starts, power loss and sustained
demand still warn independently, including after an imbalance advisory.

Tell administrators which OFF and AUTO commands apply to the idle pump.
Name the affected station. Include its number when another station delivers
the hint. Give the relay position for that deliberate OFF arrangement without
claiming to sense it. Recording that pump OFF explains the unequal activity
and ends its advisory without a separate recovery text. With both pumps
recorded AUTO, automatic recovery requires the qualified response and falling
water described under [pump concerns](#qualified-pump-concerns-and-notification-relay).

### Frequent Pump Starts

At each station, use the observed motor-current starts counted for each pump.
Warn subscribers on the fourth start within ten minutes or the fiftieth within
24 hours, including the boundary. Count each motor separately, including
restarts during one request. Use elapsed time and the latest 50 starts per pump
in RAM. A baseline, a request or a change in float position alone adds nothing.
Gaps, plumber pauses and restarts discard incomplete counts.

Send one maintenance advisory per station episode, with the pump and threshold.
A second pump or threshold updates the evidence without another warning or
periodic reminder. High Water covers the cycling notice. Include any remaining
concern in recovery advice. Keep STATUS, STATUS DETAILS and LOG informative.
This advisory alone imposes no water restriction. Other warnings still apply.
For automatic recovery require an hour of observed operation per pump without another threshold
crossing, or 24 hours after the daily threshold applies. An interruption restarts
that quiet period. Retain submitted warnings across reboot. Report the end once
both pumps qualify, without claiming a repair.

## DAX Common Alarm and Inspection Simulation

Read common alarm ahead of horn silence at IN7 in addition to direct High Water.
Count observed alarm episodes and active time, saving with existing alternating
snapshots; a plumber visit never adds to actual totals. Unknown/missing alarm input
is not inactive. A [qualified common alarm](#panel-alarm-qualification)
without High Water requests a panel check without assuming its cause.
Simulator shows oval Alarm indicator plus count/duration only
after the first event; use the common duration formatter and stable-width layout.
Paused edits/presets must retain water and input state across refreshes; resume
continues physical operation. Regression tests must cover every edit entry path.

## Station Identity and Replacement

Ship one native package for both stations. Choose the connected panel once
at first setup through Service Sign-In. To repurpose the unit, take it out
of service and reinitialize it; never switch roles or retain alternate role profiles.
Keep the sticker's Wi-Fi identity independent of station identity. Monitoring never
operates the pumps. See [station identity](../engineering/configuration-backup.md#station-identity).

There are no downloadable monitor backups or restore operations. A replacement
Lift Station receives the whole retained subscriber list from Sand Filter through
normal enrollment; a replacement Sand Filter receives the Lift Station list.
If both valid lists unexpectedly differ, apply SUB-05 without merging. Retain
internal validated repair copies and alternating meter snapshots; no user archives.
See [internal storage and replacement](../engineering/configuration-backup.md).

### Startup and Runtime Storage Recovery

Every stored setting has a declared recovery source. No single corrupted or
missing file stops monitoring. Keep release-owned acquisition and panel
assignments out of field settings. Validate complete records before applying them.
Use existing atomic replacement and bounded storage; no new worker, journal or
event history. Repair automatically and quietly when a valid source remains.
An unresolved installation, delivery or relationship fault sends one plain notice
through the existing relay to known recipients (administrators for a site visit).
Close the announced incident under the existing fresh-monitoring recovery rules.

| Durable item | Validation and recovery order | When no valid source remains |
|---|---|---|
| Release mapping, acquisition, standard defaults | Installed matching release; not field settings | A defective release requires replacement software, not field remapping. |
| Configured warning limits | Validate numeric ranges and types; release defaults for missing/invalid limits | Use release defaults quietly. |
| Configuration, including station identity, site and role-based names, own number, local paths, panel timing and reset polarity | Bounded JSON, CRC and generation: running validated RAM, newest valid local copy (config.json and .bak), then separately checked local anchor and authenticated peer identity mirror. The anchor binds local paths, role, number, prior handover and expected identity fingerprint. Never accept a remote path or remote commissioning authorization. | Continue acquisition and local monitoring if the assigned role and prior enabled state are proven. Otherwise service-only degraded status, no guessed panel or enablement; arrange a site visit. Lost commissioning checks require actual verification if handover is uncertain. |
| Pump switch records (in configuration) | Both reported positions validated; RAM or second local configuration copy | Display Not recorded; request an administrator site check once. Never assume AUTO or claim actual switch operation. |
| Subscriber list and administrator flags | Whole-list syntax, bounds, SHA-256; RAM, current trusted peer, validated local .bak; retain SUB-01–10 | Degraded delivery; never guess recipients or silently seed a list. |
| Subscriber .established integrity marker | Validate known marker flags; reconstruct from independently verified lists and pairing records | Known installation evidence forbids initial seeding; require confirmed repair. |
| Pairing state and staged transactions | Bounded CRC/generation, valid state and endpoint; RAM, second local pairing copy, then authenticated current finalized key context and matching partner identity mirror | Keep local monitoring and authority restrictions; service confirmation required. Never restart an uncertain transaction or accept unsigned recovery. |
| Pairing keys (two files) and finalized routing context | CRC, exact current pairing ID, key and endpoints; surviving matching local key, repair other copy | No authenticated peer recovery; service confirmation and re-enrollment. Never exchange keys as recovery data. |
| Partner identity mirror | Bounded CRC/generation, current pair ID, complementary role/number, exact identity fingerprint, authenticated exchange; second local copy then next signed refresh | Cannot repair that peer until a new verified mirror exists. No impersonation or guessed names. Both recovering monitors may answer from retained mirrors. |
| Retirement and removal state | CRC/generation, valid phase/transaction and receipt; second copy | An unreadable retirement record remains out of service; uncertain remote removal never authorizes erasure; require service confirmation. No automatic activation of a retired monitor. |
| Enrollment readiness | CRC/generation and valid phone number; second copy | Repeat readiness check. |
| Bounded setup audit | CRC and bounded records; no operational authority | Discard unavailable audit entries; no change to monitoring or pairing. |
| Alternating pump/common-alarm totals and periodic schedule | Fixed size, CRC, sequence, valid counts/time/schedule; newest valid alternating snapshot | If existing snapshots are unreadable, zero totals, new history origin if clock valid, earlier totals unavailable. Surface in STATUS, weekly updates and diagnostics (no separate text). No snapshot files is normal initial history; software-start records are not evidence of prior saved totals. Successful fallback to a valid snapshot and expected unsaved activity loss are silent. Log only unreadable existing history with no valid snapshot or failed saves. |
| Notification episodes | Bounded CRC, local role and clock, valid alarm/timing/receipt data | Rebuild from actual observations; uncertainty favors new warnings, not stale restored readings. |
| Software-start count | CRC/generation, bounded nonnegative count; second local copy | Earlier restart count unavailable; do not guess. |
| Automatic reset quota | Bounded valid times and count, last annual exercise year, CRC/generation; second local copy. Count only software-initiated automatic resets. Firmware expiry is independent. | Defer automatic software reset when saved history or clock is untrustworthy. Supervision and firmware protection continue. No prior record at initial use means no recorded attempts. |

Transient locks, RAM status, queue and health reports are regenerated, never
installation recovery sources. Router firmware credentials, SIM and network
configuration remain independently maintained hardware/service information.
Simulator host topology, plant model and orientation data are separate from the
shared monitor files; validate their format and use deliberate host reset rather
than a guessed physical installation.

## Water-Level Warnings and Recovery

* Use continuous observed untimed Lag demand (Lakeside S2/IN1 and Sand Filter
  IN5/lag_output). At Lakeside advise limiting use at 10 minutes and checking the
  system at 20. At Sand Filter use 30 and 45 minutes. Send each stage once per
  episode. Lag clearing cancels further escalation. Lag alone neither proves a
  pump fault nor completes recovery.
* Send the High Water warning immediately on [confirmation](#panel-input-confirmation). Start the warning and each
  reminder with **STOP WATER USE** while that restriction applies. An
  actual spill requires stopping all use until fixed. Estimated space cannot
  justify ordinary use. Tell recipients to alert the other households and
  coordinate contacting the plumber. High Water takes priority over Lag notices.
* At both Lift Station and Sand Filter, keep **STOP WATER USE** after High
  Water until fresh, powered readings at the affected station show **both
  High Water and untimed Lag inactive for five continuous minutes**. Start
  when the last active signal clears. Restart the full interval if either
  returns or observation is interrupted. Apply this minimum to all household
  advice, including STATUS, reminders and power-restored texts. While
  either station requires **STOP WATER USE**, keep that instruction in
  both the heading and the advice. Report local problems without suggesting
  limited use. At either Lag stage and on local water-level recovery, name
  the other station if its High Water warning still requires STOP. A Lag
  advisory alone does not trigger this restriction.
* Before a Lag warning or reminder advises limiting use, request a
  partner update if the last report is missing or older than five minutes.
  Use the existing 30-second check. If the partner does not answer,
  report the local warning. Never wait for this check to issue STOP or
  treat silence as evidence that a known High Water warning has cleared.
* An open Lag warning can outlast the elevated reading. Describe a current
  rise only with fresh untimed Lag evidence at the station with that warning.
  If the warning still limits water use without that evidence, name the
  station and say the monitor will text when normal use can resume.
  No administrator action is required. On pump recovery, give the continuing
  water-use limit first. With fresh readings, an ongoing Lead request and
  a sustained pumping warning at the other station support saying it is
  taking longer than usual to pump the tank down. A qualified pump response
  recovery with normal local readings and no remaining local warnings or
  pending problems supports saying pumping looks normal there. Do not claim
  both motors work, diagnose a cause or announce a repair. If those checks
  fail, report the unresolved warning and the warning that cleared.
* Run this check alongside the existing Stop-supported all-clear check.
  If the all-clear qualifies before an intermediate text goes out, skip
  the intermediate text. Otherwise, after qualification and the existing
  [settling time](#household-notification-timing), send at most one
  falling-water update per episode. Allow essential use only and postpone
  showers, laundry and dishwashing. Cancel pending relief if the qualifying
  conditions fail.
  If High Water is confirmed again before the all-clear, immediately send another
  **STOP WATER USE** text. Keep the same episode and reminder schedule.
  A regular reminder due on that reading can carry the instruction once.
* The [Lakeside fresh water interlock](../../../docs/field-guides/well-pump-interlock.md#monitor-the-shunt-trip-voltage)
  uses a separate notice on observed shunt-trip voltage. Send it once per observed
  confirmed assertion, independently of the High Water alert. Rearm on a confirmed
  inactive reading. An inactive reading ends the trip command. Fresh water service
  restoration requires its own evidence. For homeowner messages and reminder
  cadence, assume the commissioned shunt-trip breaker works as intended. While
  fresh local readings confirm High Water and asserted trip voltage, use the
  four-hour quiet-hours/unchanged-reminder policy.
  Keep the alarm and STATUS water-use restriction active. If trip voltage becomes
  inactive, missing or unreliable while High Water remains urgent, resume urgent
  reminders immediately; do not wait for the slower deadline. Falling-water
  updates and qualified recovery retain their existing rules. Sand Filter warnings
  are independent. Never substitute simulator breaker-position truth or saved
  readings for the local acquired signal.
* Once the STOP restriction above no longer applies, and High Water and
  untimed Lag are both off during an unresolved water episode, fresh
  powered readings at both participating stations with no
  competing or pending problem allow gradual use advice in existing reminders
  and STATUS. Suggest spacing out showers and laundry and waiting for the
  all-clear. Lost observations, power, permission or renewed demand remove that
  advice. No separate gradual-use event, timer, saved flag or protocol field.
* After any sent warning stage, qualify the all-clear with five consecutive
  valid powered minutes of Stop-supported clearance at either station.
  At Sand Filter, both Stop supply (IN3) and the Lead latch (IN4) must be off.
  Require control power (IN2), automatic-control supply (IN8) and Redundant Off
  wet/OK throughout. The latch does not show the raw Lead float position.
  Missing readings, loss of power or supply, plumber visits and poll stalls restart
  qualification. Apply the [send-time requirements](#automatic-recovery-send-time-claims).
  Remaining restrictions, uncertain paired conditions and any continuing
  instructions from the plumber still apply.

## Local Access

Local Wi-Fi is planned as open. Protect configuration changes with the Cellular
Modem administrator credentials, called Service Password; SMS administrator flags
are independent. Keep credentials stable after commissioning, verify expiration
policy, and record them outside Git. No custom password change/transfer feature.
Public routes remain limited to names-only subscriber, System Status and Health views, guide downloads and bounded partner-link and self-text checks. Cellular Test groups Test Loopback and the configured partner’s two-way link check. Health has no test button. Show Text a Subscriber only when signed in. Require a current subscriber and explicit send on the protected endpoint. No arbitrary destination. Use the existing five-minute TEST reply and acknowledgment. Show partner-link controls only for a configured partner; an unavailable check does not remove an established relationship. Show this monitor’s configured cellular text number beside its station name, or state that it is not configured. For a configured partner, show its name and text number on a second row with the number directly below the local number. Keep that row during a link outage and omit it for a standalone monitor. Subscriber phone numbers require Service Sign-In.
Service pages are organized by visitor task. After sign-in, show a plain-language
status and tasks for plumber visits, maintenance, messaging owners, phones and administrators,
and setup or replacement. Maintainer-only tools stay out of routine flows;
collapse diagnostics, lifecycle, reset totals, internal tests and JSON diagnostics
under Service tools. Record pump-switch positions under Maintenance. Use one
navigation and one deliberate confirmation pattern for consequential actions.

A new monitor opens to **Connected via Wi-Fi** and **Set Up This Monitor**.
While setup is pending, offer **Continue Setup** after reconnection. Omit the
ordinary dashboard, missing-number warning and maintenance controls. A connection
failure must never be inferred from a successful setup response. Keep the
public response limited to setup state and all changes behind Service Sign-In.

Guide the installer one decision at a time on both targets. Ask for this
monitor’s text number only when unknown. Confirm the station once, retain it
across restart and immediately ask whether the other station already has a
monitor. Either station can be first.

* **First monitor** — collect the first administrator’s name and cellphone
  number and an optional site name. Subscribe that phone and grant administrator
  permission together. Do not replace an existing subscriber list.
* **Additional monitor** — use the existing monitor’s number to check the
  complementary station and start enrollment. Prepare the one-time approval
  text for a registered administrator to send. Never ask for the site or
  subscribers again. Report completion only after confirmed enrollment and
  matching subscriber lists. Keep failures and pending approvals actionable.
* Offer System Status when ready. Never infer safe operating conditions from
  setup completion. Preserve existing installations across upgrades.

After first-administrator creation or successful enrollment, monitoring starts
automatically subject to actual runtime prerequisites. Diagnose missing release
device paths, damaged identity or unavailable acquisition separately. No web
checklist, handover attestations or manual activation step. Keep actual timing
and verified reset polarity in protected settings. Disable timer output by default.
Keep physical commissioning evidence in hardware acceptance documentation.

Report local setup independently of enrollment and current communications.
A first monitor needs no partner. Pair the second during installation (SUB-01–04).
An established relationship remains enrolled after restart, temporary outage,
disabled participation or incomplete live list synchronization. Report pending
enrollment/removal, damaged relationship/authentication and an unavailable
relationship status distinctly; none establishes a new standalone installation.
Local completion is not proof of current monitoring availability.

See [local service access](../engineering/local-service-access.md).

Begin monitor setup and removal through protected local web service access.
Name the existing station whose administrator can approve adding the new monitor.
**Prepare Approval Text** must open a one-time MONITOR APPROVE draft addressed
to the existing station. Sending it requires a separate action by a registered
administrator. Show the destination and text for approval from another phone.
SMS PAIR requests are rejected, including from SMS Administrators; SMS help omits
them. Authenticated service operations retain the existing inter-monitor handshake,
progress messages and rollback behavior. PING is unchanged.

## One Durable Monitor Sticker

Use **one identical monitor-enclosure sticker**
at every monitor installation, regardless of HOA, site or station role. Printed
wording and all QR payloads must be identical everywhere. Do not generate station-specific joining codes or depend on
the user-editable site name, role, device serial/MAC, service password, software
revision or replacement unit. Minimize typed entry and preserve the sticker's
connection method over equipment and password changes. Connection and landing-page
resolution must work without Internet access, public DNS, a cloud service or an
external redirect. Prefer a fixed local IP endpoint; any local name resolution
must be provided entirely on site. Automatic portal presentation is optional and
must not be required for offline access. Replacement/recommissioning
must restore the network identity and endpoint required by the common label.

During shop tests with both stations in range, you can disable the other
station’s Wi-Fi to isolate the one under test. The landing page must clearly identify the
configured station role before protected changes are made. Installed radio overlap
and iPhone behavior remain commissioning checks; do not assume closest-AP selection.

Use **`Septic Monitor`** as the fixed Wi-Fi SSID at every installation,
independent of the HOA or editable site name. Apply the common configuration during
hardware commissioning; the universal artwork remains a commissioning proof.

Use open Wi-Fi and independent station LANs with the
same fixed local monitor address, with identical Join Wi-Fi and Open Monitor QR
codes on one label. Software/artwork are implemented; AP setup remains a physical
commissioning task.
A captive portal may reduce scanning steps if hardware testing supports it;
access must still work without automatic portal presentation. Service credentials
remain separate and are not printed or encoded. AP/network and modem settings have separate retention.

The fixed local
URL is `http://192.168.1.1:8080/`; joining and opening use separate QR codes.
See
[equipment-label status](../labels/README.md).

## Monitor Reading and Inspection Boundary

The public monitor pages provide System Status, Health and communication checks.
Keep actual pump-switch records in Maintenance. Omit input verification forms,
float tests and software inspection controls. Follow documented field acceptance.

## Simulator Launch and Shutdown Access

The simulator UI offers a whole-backend Exit action, distinct from
pausing its clock. The Preview, its equipment tour and guide access are shared
between simulator hosts. Only native Windows setup automatically creates a desktop launcher. Development
builds and launchers must not create or require a desktop shortcut. The installed
Windows shortcut opens an existing running instance successfully rather than
launching duplicate backends.
Preserve existing development launchers, keep host-specific integration in the
simulator target, and exclude these controls from the installed monitor product.
See [Windows simulator distribution status](../../targets/simulator/windows/README.md#verify-installation).

## Simulator Experience Commonality

Use the same simulator UI, orientation, guide access and interaction behavior on
development hosts and native Windows wherever practical. Keep those features in
shared simulator sources rather than Windows-only page wrappers. Confine platform
code to necessary OS storage/observations, process/browser integration, installation
and desktop/Start-menu shortcuts. Do not add Windows-only code or simulation state
to installed-monitor algorithms to achieve host consistency.

Exit shuts down the backend cleanly, closes simulator-created cellphone
windows where browser permissions allow, and attempts to close the main page.
If refused, stop polling and show “Simulator stopped. You may close this window.”
Never terminate a general browser process or disturb unrelated tabs/windows.
Do not promise closure of windows the browser will not allow scripts to close.

## Windows Replacement Installation

If a simulator installation exists, ask whether to replace it with the supplied
copy. After one approval, automatically stop it, run its existing uninstaller
without additional uninstall prompts, verify success and install the new copy.
Do nothing on cancellation. Preserve persistent simulation data and do not force
a reboot. Explain failures and stop; never silently erase settings or continue
past an unsuccessful uninstall. Keep the user flow simple rather than adding
separate same/newer/older-version choices. This is simulator installer behavior,
not monitor software behavior. Implementation and workstation acceptance are recorded in
[status](../status.md); clean-machine and manual acceptance remain separate.

## Windows Distribution Identity

Successive recipient Windows installers use an independent, increasing integer,
starting with 1. The simulator title, introduction and Windows installed-app
information show that number; installer filenames match. Protocol/monitor
revisions remain separate. Keep the integer in version-controlled source so
rebuilding the same distribution retains its identity. Advance it only when preparing an authorized GitHub push that changes delivered
simulator inputs or bundled HOA/Monitor PDFs; an ordinary local rebuild retains it.
Use prepare\_distribution.py against the fetched destination branch and include
its version-controlled identity in the same push. Retry with that prepared number.
Warn before replacing a higher installed integer with an older one, using the
same Replace/Cancel decision; do not forbid rollback. Earlier unnumbered evaluation
builds are not compared numerically with this scheme. This does not declare the
installed-monitor hardware-demonstrated Version 1 milestone achieved.

## Homeowner Simulator First Visit

The installed launcher and desktop shortcut open the homeowner **Septic Monitor
Preview** (`/welcome`). Use four clearly navigable screens in order: Discover,
Before you head to the lake, A problem develops Friday evening and Is it worth it?
Show the complete property illustration and concise proposal on Discover without
requiring scrolling at normal desktop and phone viewport sizes. On desktop place
short scenario context to the left of the phone and the tank to its right. State
that these examples monitor the Lift Station only; the Sand Filter remains
physically modeled but unmonitored. Explain its future coverage, estimated
cellular cost and maintenance-free design goal on the benefits screen. The Start
menu also offers **Septic Simulator (full)**. The ordinary simulator header links
back with **‹ Preview**.

Each scenario changes only simulator inputs in an isolated workspace prepared from
the validated history: occupancy, pump faults, a plumber's repair, and phone
commands sent through the ordinary incoming queue. Every phone text comes from
common monitor code; no warning is fabricated and no monitor threshold changes.
The clock pauses indefinitely at each narrated moment; Continue advances only on
the viewer’s selection. Each moment shows the actual conversation and a stable
**In this example** card with concise context. That narration is simulator-only,
never monitor wording. Use existing accelerated evaluation between moments, with
visible progress while waiting; Windows acceptance checks delivery waits separately
from reading time.

The first story shows Bill's scheduled Wednesday update and Friday pre-travel
check. At Friday's pause enable the normal composer so the member can send STATUS;
the lower-right **Send STATUS →** offers the same action. Admit only a STATUS
for the current episode and moment during that pause. Queue rejection leaves the
scene paused and retryable; duplicate or stale submissions cannot send another
scripted request. After the reply, explain in the scene that normal readings may
miss pumping faults while idle and cannot guarantee operation on arrival. An
unanswered request leaves conditions unknown.

The second story shows Morgan's warnings, an agreed plumber call while away and
a neighbor meeting the plumber. Distinguish earlier warnings from the horn and
repair from recovery. Use one physical drawdown pause during timed recovery,
without inventing a text. Identify the well shutoff as planned, pending installation
and testing, and assumed in service for this example. Keep the tripped well breaker
off at completion; normal tank level does not restart it or end every restriction.
After either story the same phone accepts optional commands, with STATUS as its
only suggested command. Keep submission errors outside the conversation and retain
an unaccepted draft. Changing stories replaces the private example; visiting the
benefits screen and returning preserves the completed story and conversation.

Use the single lower-right action to continue, send the Friday STATUS or advance
pages. Keep **Exit tour** visible during preparation and playback; it opens the
ordinary simulator without a phone handoff. Omit Skip story, stage badges, replay,
general benefits shortcut and duplicate exploration links. Explain that panel power
loss is detectable only while the monitor can observe and report. Sand Filter power
loss and monitor trouble remain separately authorized future scenarios. Show only
estimated cellular service cost, with no equipment cost or feedback action. See
[the Preview design](../engineering/simulator-introduction.md#homeowner-preview).

Only the benefits page offers **Explore our septic system →**. Explain that the
model uses our tanks, pumps, controls and approximate operation/recovery times.
The button starts the optional equipment tour at step 5 of 8, skipping its welcome.
Opening Preview consumes the one-time preference. A second dashboard tab can
request a confirmed return; navigation alone must preserve the Preview.

In the ordinary simulator, **Guides** also offers **Equipment Tour**. Group
PDFs by audience and open each directly in a separate browser tab.

### Equipment Tour

Four user-paced highlights cover a combined system refresher, existing controller,
proposed observing monitor and ordinary texting. The final unnumbered exploration
invitation encourages clicking equipment, moving switches, restoring faults,
changing Speed and sending/receiving virtual texts. **Start exploring →** opens
the ordinary sandbox and a subscribed phone. No automatic failure scene follows.
**Exit tour** remains available throughout. If a fresh installation opens the
ordinary simulator before Preview, show the tour welcome first. Saved configuration
and subscribers remain isolated from temporary tour state.

### User-Paced Introduction and Representative History

No instruction or choice expires. Wait for Explore the equipment → before the four
highlights when starting from the tour welcome. Reuse the validated actual
60-day/four-home history fixture rather than inventing totals or silently repeating
the long run. Preserve generator/settings/source provenance. Keep message scrolling
available. The exploration invitation runs at the existing two-thirds speed;
Start exploring retains that choice and opens a subscribed phone with an empty
conversation, without sending a command. Exit tour leaves without the handoff.
Ordinary later launches retain subscribers and do not replay the introduction.
Fresh recipients have fictional subscriber Bill; never rename existing members
or silently create an administrator. Explicit uninstall erases simulator-owned
state; replacement preserves it. See the
[current sequence and history contract](../engineering/simulator-introduction.md)
for isolation, fixture validation, reset/overflow behavior and interface labels.

### Physical-System Controls and Panel Demand

Group Config, Speed, Clock, date/time, elapsed time and Home Occupancy inside the
physical-system card above the diagram. Include the controls in card height
without shrinking the diagram. Retain responsive resizing and complete diagnostic
access. Show demand separately from actual motors: Lag then Lead, with phase and
remaining time on one stable line to the right. Both simulated panels use the
same visual arrangement. Sand Filter has no installed indicator lamps; its
matching indications must be described as simulator-only in tooltips.

## Automatic-Control Supply Evidence — November 13, 2026

Use IN8 on the existing ICP DAS M-7058D-16 at Sand Filter.
Implement the installed permission equation P = control power AND (Redundant Off OR
High Water). A missing measured P where expected uses the existing five-second
panel response grace. Normal low-water cutoff and whole-panel power loss do not
raise a new initial automatic-supply warning. Keep a known fault unresolved until
positive supply and control power have remained present for five uninterrupted minutes; lost supply cannot clear earlier demand-based warnings. Gaps, stalled polling, inspection and reboot restart this elapsed-time wait. Keep the existing five-second initial-failure grace. A repeat interruption before recovery remains the same warning episode.
High water covers related initial/control-clear texts; follow-up STATUS/reminders
include the service need. Healthy STATUS retains earlier water-use advice.
No new polling, thread, dependency, configuration option or controller output.

### Lakeside permission and independent alarm bus — November 30, 2026

Retain all planned pickoffs. With control power present (IN6), absent common
pumping permission (IN8) qualifies the existing automatic-supply warning after
five continuous seconds, even if the common alarm bus (IN7) is quiet. Use the
same five-minute positive-supply/control-power recovery and existing reminder
policy as Sand Filter. STATUS cannot claim normal conditions during qualification.
Keep raw IN7 and its meter independent; a concurrent IN7 alarm is covered by the
permission warning, but an independent bus alarm still warns. A remaining bus
alarm after permission recovery must not produce a normal-use all-clear. High
Water continues to take priority.

### Requested problem details (LOG) — November 30, 2026

LOG and LOGS are the complete, case-insensitive public history commands.
Retain 50 septic and 50 monitor incidents per station. Default to the newest
one from each category; show counts and numbered incidents. Optional S* or M*
selects septic or monitor. Select one record or two inclusive range endpoints, positive from newest, negative from oldest (-1 is oldest), or ALL. The start must exist; clamp an oversized second endpoint to the available list. Display available records newest first, and bound each source reply to 6144
UTF-8 bytes at complete incident boundaries; identify numbers still available
when the reply is limited. No new requester state; positions can shift.
LOG CLEAR is administrator-only, immediate, with each paired station
independently checking current administrator permission; clear histories only,
retain active signatures, alarms, reminder schedules and totals. Report an
unconfirmed peer clear honestly. Duplicate peer requests reuse acknowledgment.

Observe qualified existing warning episodes; group related water-level and
common-permission/bus warnings. Record a problem identifier, compact evidence
at first observation and the latest materially different evidence, their
timestamps, and confirmed ending. Ignore reminder count, elapsed-age
changes, ordinary timer rest and missing or suspended readings. A
recurrence after the warning ends starts a new record; evict the oldest when
that pool fills. An evicted unresolved episode does not reappear merely on a
poll. An ending is not proof of repair. Restart discards these RAM-only details;
STATUS CLEAR retains LOG records and marks an administrative ending separately
from observed recovery. It does not recreate evidence removed by LOG CLEAR.

Monitor episodes retain existing qualified failures: unavailable panel readings
(DAS, after the existing 30-second qualification), exhausted SMS submission
failures (distinguish timeout), submitted self-text without a verified return,
scheduled paired communication outages, and failures saving/recovering settings,
subscriber/pairing information or pump totals. Do not treat an individual retry,
queue cancellation, requested-report timeout or ordinary malformed message as
another episode. End a problem only on the corresponding positive evidence:
valid readings, successful submission (not verified delivery), returned self-test,
matched peer response, or restored/saved storage. A submitted self-text without
a return does not establish that reception alone is at fault. Do not expose
phone numbers, message contents, correlation tokens or raw failure exceptions.

Record software startup as a point event; include recent known recovery reason when available. Record real queue losses and incoming handler, outgoing preparation and unexpected diagnostic exceptions, and existing low resource findings or consecutive unverified clock readings. Do not invent a reboot cause or log normal retries. Render compact source-local start/end or ongoing times, meaningful changes, and a single component list per incident using plain indented text.
Derive station-specific component clues from the problem and saved evidence.
Include floats and relevant electrical, pump and discharge components where
supported; avoid asserting a particular failed component, independent masked
float position, actual motor speed or flow. Follow the
[panel sensing review](../engineering/panel-sensing-capability-review.md) for
evidence limitations and schematic references.

HELP and the recent-problem line in STATUS advertise LOG. Do not add a
reminder or unsolicited diagnostic report. Pairing reuses the
[STATUS DETAILS status/ack text bundle](../engineering/inter-monitor-protocol.md#requested-status-details-and-log),
existing 30-second request deadline and one progress notice. Append the
source-rendered peer page, or report it unavailable. Requests do not acquire new
panel readings or establish septic recovery. No new worker, polling, durable
record, message type, configuration or pickoff.

## Household Notification Timing

Lift Station and Sand Filter apply the same policy at the source, once,
before local delivery or handoff. Record qualified problems and expose
them to LOG and STATUS as they occur. Existing observation, diagnosis
and recovery requirements still apply. These waits measure elapsed
seconds from qualification, independent of calendar changes.

| Automatic household notice | Additional wait |
| --- | --- |
| Initial and renewed High Water stop instructions, observed well shutoff, qualified Lag stages | None |
| Pump, control power, automatic supply, panel, level-sensor and maintenance warnings | 30 seconds |
| Falling-water update, qualified water all-clear and other automatic septic recoveries, including return of power | 60 seconds |

Keep the existing deadlines for monitor faults, progress updates,
administrative actions, requested replies, scheduled summaries and reminders.
The wait is separate from acquisition, peer refresh, handoff, retries and
carrier delay. Do not restart it for an unchanged reading. Recheck the
complete current sample at the deadline and retain the
[submission checks](#automatic-recovery-send-time-claims).

For both stations, check the latest valid reading against the required
[water-level clearance](#water-level-warnings-and-recovery) when the interval
qualifies, when a recovery text comes due and before each submission. This
includes a handoff, forwarding to each household and retries. A single
contrary reading holds permission. Keep the original deadline and recheck
on the next ordinary poll. A return to the confirmed value permits the
still-valid update without another wait. A confirmed High Water return
supersedes the update and requires STOP immediately.

Apply this check to essentials-only advice and the all-clear. Lead demand
alone prevents full clearance but can coexist with essential use. Changes
in motor current alone do not delay either message. During recovery, STATUS
and reports to the other station must also withhold unverified permission.
Keep the confirmed inputs and recovery timers intact during the brief hold.

* A short station outage that ends before its warning goes out produces
  neither a warning nor a restoration. If the outage returns during the
  recovery wait, keep the original instruction in effect.
* Combine simultaneous related pump warnings and send a single recovery
  when pumping and water warnings end together. Keep a waiting water
  instruction when a separate service advisory arrives.
* Omit a separate sensor-agreement text while High Water still governs
  water use. Keep the diagnostic history. Renewed High Water always
  takes priority over pending relief.

## Household Warning and Recovery Messages

Follow the [cellphone message style](../../../style_guide.md#cellphone-message-presentation).
Healthy STATUS and weekly summaries use ordinary reassurance. Monitor faults
can prevent observations and alerts. Missing readings alone do not establish a
septic problem or a need for a plumber. Retain known restrictions and deadlines
that require a reply.

Use a single household recovery for pumping problems. Missing or unexpected
response, sustained abnormal pumping and long runs retain individual detection and
STATUS DETAILS detail. Long runs and response mismatches can give specific advice on raise.
At either station, distinguish a pump that answered a powered request and then
lost its running indication from one that failed to start. Use only responses
observed during the same uninterrupted S1/S2 request. Keep the response grace
and recovery evidence unchanged. Use the same water-use decision for STATUS,
the heading and the body of a pump warning or reminder. This includes
sustained demand and either motor running too long. When the level returns
to normal during the warning delay, a service-only text asks the household
to arrange a pump check. It neither imposes a new restriction nor lifts
an earlier one. Recheck this decision at submission, retry and relay.
Report the pumping problem ended only when the last reported condition in that
station's group ends. Check the claim again at submission and include any remaining
water-use advice. Supply-risk and extra-pumping warnings are separate.
Only describe pumping as normal after the required response and falling
water evidence, with compatible current readings. Describe restored
automatic operation, a quiet panel, agreeing sensors or water above the
low-level warning point separately. None alone proves a pump repair.

When a warning at one station ends, state any continuing water restriction
and identify the affected station. Distinguish an automatic level check
from a check the household needs to arrange. With no current partner
report, retain the restriction and give the direct STATUS destination and
number when available. Never substitute a missing report for a known STOP.

When consistent readings show loss of control power, name the affected
station in the message body. Say that Lift Station or Sand Filter has lost
power and its pumps will not run until power returns. Keep LIMIT WATER USE
unless STOP WATER USE applies. Do not identify a cause, direct a reset or
infer power loss from a reboot, missing readings or loss of permission alone.

After a reported outage, name the station when its power returns. Only say
the system appears to be operating normally and allow normal water use when
fresh readings at all participating stations support that conclusion.
Recheck at submission, including relay and retry. Keep STOP WATER USE during
an active High Water emergency. Restate a continuing limit when known.
Only say the monitor is checking that the water stays down with current
supporting readings. Explain missing readings and keep earlier restrictions
when the monitor cannot verify conditions. A healthy startup alone
does not announce an outage or a restoration.

Keep Lakeside IN7 and individual alarm count/duration. High water
covers the common panel alarm through recovery qualification. If it persists
afterward, report the remaining panel alarm in the recovery and resume reminders.
No new motor-breaker signals, reset tracking or hints.

### STATUS freshness at submission

Revalidate requested STATUS and weekly summaries before every carrier attempt.
Discard an obsolete summary or healthy advice that can no longer be confirmed.
Use the latest eligible local state. A failed partner check cannot authorize a
healthy reply from a cached partner report. A later fresh observation can supersede a
queued uncertainty reply. Use the existing request flow without a replacement
text, extra polling or a new peer request. The requester can try STATUS again.

## Automatic Recovery Send-Time Claims

Automatic recovery texts must revalidate their specific claim before each carrier
attempt/retry, with fresh source observations. Later alarm episodes supersede
earlier recoveries even after resolving again. Normal-use permission requires
fresh healthy participating stations. Monitoring restoration alone cannot
establish septic health. Keep a [pending clearance](#household-notification-timing)
within the original queue lifetime. Drop superseded or unverifiable texts
without replacement. Source delivery
keeps validation local without modifying warning routes or schedules. Previously
accepted carrier messages cannot be recalled. See the
[delivery decision](../decisions/decisions.md).

## Lakeside Homeowner Delivery Requirements

These current requirements supersede
older routing/batch-success choices for the paired homeowner experience. See the
[delivery decision](../decisions/decisions.md#lakeside-voice-and-simple-message-delivery--november-13-2026)
for rationale, expected usage and current-code differences.

* Use the [notification handoff](#qualified-pump-concerns-and-notification-relay)
for Sand Filter notices. Command replies stay with the requester.
* Sand Filter classifies each warning or reminder using the same decision
that supplies its heading. Lift Station preserves Sand Filter’s exact text.
Before each subscriber attempt, including a retry, withhold a pending
**LIMIT WATER USE** instruction if either station now requires **STOP WATER USE**.
Use the latest available observations. Send STOP without waiting for another
exchange. Keep unrelated notices eligible. Withholding an accepted text
does not request a replacement or trigger direct delivery.
* Summarize pending attention notices; recheck delayed warnings/reminders, remove
superseded claims and retain necessary incident advice. Uncertainty never proves
recovery. Minimize separate incident bookkeeping.
* Attempt all subscribers for a batch. Any API success makes the local batch successful. All-failed batches use bounded retries; no per-recipient
retries after a successful batch. Retry passes are not separate logical batches.
  If the warning ends during submission, let the committed call finish.
  One local success qualifies the whole subscriber list for the appropriate
  follow-up even if remaining warnings were cancelled. Keep the original
  recovery deadline. Recheck current conditions before sending.
* Count API-reported send failures without household delivery history or retained
failure details. Temporary retry state is allowed; cellular diagnosis belongs in
the modem interface.
* Lakeside reports each completed all-failed subscriber batch to Sand Filter when
possible. Sand Filter attempts one notice to subscribed administrators immediately,
limited to one logical administrator-notice batch per 24 hours. Keep latest-report
and last-notice timestamps; preserve the cooldown across ordinary reboots.
Suppressed reports do not restart it. A new report after expiry can notify;
expiry alone sends nothing. Bounded retries belong to the same notice. No recursive
failure notices. This limit does not restrict septic warnings.
* No ongoing texting-health latch, AOK reports, scheduled recovery probes, automatic
reminders or “working again” texts for this feature. Normal Lakeside messages
demonstrate resumed texting. This does not remove septic recovery advice or
unrelated monitor-recovery requirements. Reports/notices are best effort.
* Protocol changes are permitted and must be explained. Favor bounded state for
unattended service. Infrequent incidents/list changes inform simplicity, not
trigger policy. The earlier proposed Unable handback and AOK/probe schemes are
not adopted. Use the compact failed-batch report/minimal ACK; batch retries are
30/120/600 seconds and the failure count resets at software startup.

## Protocol Simplicity, SMS Budget and Release Numbering

Combine existing compact/framing/validation
rules with the [aggregate protocol guidance](../engineering/inter-monitor-protocol.md#aggregate-protocol-guidance).
Respect the documented receive-hook token/case/160-septet limits and verify actual
firmware handling. Link payloads need not be human readable. Optimize measured
SMS segments per transaction in both directions, including ACKs/retries, rather
than pursuing character savings at disproportionate code/resource cost. Keep
bounded shared-core logic; no deployment requires obsolete development formats.

Keep Protocol Version 1 during pre-release wire changes. Increment the version
only for a protocol change after an explicitly declared release. Preserve released
compatibility. Declaring a release alone leaves the number unchanged. See the
[protocol reference](../engineering/inter-monitor-protocol.md) for delivery rules.
Hardware acceptance, target revisions and Windows distribution numbers are separate.

### Ready While Paused

Fresh simulator startup and Reset must begin ordinary acquisition before
pausing. Let scheduled polls confirm the input baseline while paused. Each
poll must acquire fresh data. Repainting a screen or replaying a cached
fixture word at the same fixture instant supplies no new observation. STATUS must answer while the
clock remains stopped, without household inflow or added elapsed run time.

When a new monitor receives its station role while paused, qualify its readings without
advancing the shared clock, changing the plant or restarting its peer. With
healthy inputs and communications, the connection report and a subsequent
STATUS must confirm both stations in either installation order while paused.
Keep this preparation in the simulator. Preserve input failures and normal timing.
Browser verification must wait for station initialization or a restart to finish.

### Homeowner Tour and Phone Presentation

Follow the [equipment tour sequence](#equipment-tour). The Friday failure
story belongs in the Preview. Keep activity running after recovery until Next.
Keep simulation controls outside the phone border, preserve phone proportions
and put Speed beneath its slider without making the toolbar taller. Leave
window sizing and placement unchanged.

## Compact Homeowner Status and Simulator Phone

Start STATUS, subscriber summaries and weekly updates with the action level defined in the cellphone style guide. Preserve urgent restrictions and unknown readings. Name the affected station, manual OFF settings and active or pending concerns. For a healthy standalone STATUS, follow NORMAL with “Everything looks good.” Name the configured station in healthy standalone weekly and welcome summaries, for example “Everything looks good at Lift Station.” Use “Everything looks good at both stations.” only when both configured stations report healthy readings. Omit uninstalled equipment and redundant action instructions. Identify a configured station that cannot report current conditions. Keep routine pump detail in STATUS DETAILS. Include at most one recent ended warning from the last seven days in requested STATUS. Keep LOG separate.

Equivalent normal conditions at both panels map to one shared water condition.
Brief Lag demand is normal. When it is the only unusual observation, STATUS
retains the healthy summary and omits the elevated-water
line. Once the existing continuous-Lag deadline is reached, report the higher
water and applicable action. Keep strict warning-recovery evidence and deadlines.
Follow the [water-level wording and SMS heading conventions](../../../style_guide.md#cellphone-message-presentation). A partial STATUS reply names
unavailable stations, preserves known warnings, and does not present a failed peer
refresh's cached readings as current. Shared presentation must consolidate equivalent
logic and message entries rather than retain controller-specific synonyms.

The simulator number goes between the app icons and Settings, replacing its own
row. Keep the subscription name in the number tooltip and identity dialog. Remove
in-screen date/time and Monitor Messages headings; keep per-message origins and
timestamps. Message type follows the simulator reference (see above). Browser title:
Cell Phone Simulator. Identity dialog title: This Phone Number.

## Administrator Review of Pump Warnings

After investigating the problem, an administrator may text `STATUS CLEAR` to
either monitor for a system-wide review. Check administrator permission before
starting. Each monitor checks the original sender's permission and reviews its
own warnings once, without asking for confirmation. A standalone monitor
replies directly.

For a pair, send one private reply naming each station and its result. Keep
the local result if the partner denies permission or cannot be reached. If the
partner's result is missing after 30 seconds or the request cannot be sent,
identify the unconfirmed station and tell the administrator to retry later.
The partner may have acted even if the reply was lost. Do not roll back a
completed review or repeat it automatically. A new command reviews both
stations again using current evidence. See the
[paired request](../engineering/inter-monitor-protocol.md#system-wide-status-clear).

At each station, remove old STATUS
notices and an ended well reminder only after qualified recovery and a fresh
inactive trip reading with control power present. Preserve switch declarations, meters, LOG, monitoring,
visit settings and the timing of all remaining warnings. The service-page
history button and simulator meter reset have no warning dismissal authority.

Use the latest fresh, valid local sample under normal monitoring with control
power, automatic supply, known OFF/AUTO settings, at least one AUTO pump and
motor indications consistent with requests. Review every eligible warning.

| Warning | Evidence required for administrative closure |
| --- | --- |
| Missed start | The identified pump started on a valid powered request after the problem. If unidentified, require starts by both available pumps. A rest interval or a baseline after a gap is insufficient. With both pumps available, this review does not require assigning a water drop to each motor. |
| Unexpected operation or wrong pump | Observe the unexpected motor stop and any missing requested motor start correctly. |
| Repeated starts by just one pump | The request records review of the switches and relay. Begin a new streak without changing Lead or Lag timing. |
| Suspected ineffective discharge | Normal Stop-supported level, pumps stopped, no continuing pumping problem or pending fault. Restart the maintenance observation period. |
| Frequent starts | Ten observed minutes without another start on each flagged pump. Keep the rolling counts so the next qualifying start can warn again. |

Retain High Water, both Lag stages, repeated Lag, sustained Lead, long runs,
low level, power, automatic supply, common alarm, conflicting floats, active
or unknown well signals, switch settings and remaining-pump checks. Monitor,
communication, storage and unidentified faults require their own recovery.
Never shorten the five-minute water or supply checks. After a gap, settings
change or restart, reestablish evidence before using it.

Reply privately with the outcome and remaining warnings. Record administrative
closure in LOG without implying a repair. Withdraw obsolete notices and allow
the next qualifying event to warn immediately. After a reported response
warning ends through review, reassess household advice independently.

With one pump recorded OFF, a declaration alone cannot resolve a missed
start. Automatically close the warning when the available pump answers a
powered request, lowers the level on its own and normal level returns.
After a reported restriction send **NORMAL WATER USE** automatically when
the participating stations permit it. Identify the working pump and the
recorded OFF pump. Administrative closure likewise announces normal use
when justified, without claiming a repair. A maintenance advisory alone
never earns a change in water-use instructions. Apply the
[send-time checks](#automatic-recovery-send-time-claims) on both routes.

## Qualified Pump Concerns and Notification Relay

These are automatic criteria. See [administrator review](#administrator-review-of-pump-warnings)
for the limited manual exceptions. Current switches do not measure amperage, shaft rotation or flow. Missing
expected response retains one concern through scheduled pauses and healthy-partner
turns. Use positive supplied-request response and exclusive genuine falling-water
evidence to qualify a suspect path; unknown identity requires both available paths.
An actual float/latch fall can end current simultaneously. A timer edge,
restart or observation gap never supplies recovery evidence. Follow the
[measured response grace](#measured-controller-requests)
and [water-level warning and recovery rules](#water-level-warnings-and-recovery).
Normal water may permit normal use while a pump still needs checking; never claim
a repair from current returning alone.

After a missed-start warning has been submitted or accepted for relay, offer
subscribers one **PUMP UPDATE** for that open warning when each suspect pump
has responded to a valid powered request. If the pump was unidentified,
wait for both. Say which pump or pumps started, retain
the existing water restriction and explain that the monitor is checking for
a drop in the tank level. Send only while that advice still applies. Suppress
stale or conflicting updates, including on retries and at the relay. Never
infer a start from a timer, a pause, a switch setting or a restart. Keep the
warning, reminder schedule and full recovery criteria unchanged.

One explained administrator hint per
unresolved concern identifies the actual PUMP command destination. A declared OFF
path with detected current merits checking the switch/record, not a definite
alternator diagnosis. Preserve approved correctly-set alternator assumptions.

Source-rendered notifications use one bounded relay with source/family ordering,
restricted audience, priority and stale-notice cancellation. Lift Station normally
texts both stations’ notices. Sand Filter determines and composes its warnings,
reminders, recoveries, pump-setting announcements and administrator hints.
Lift Station acknowledges acceptance as soon as it queues the complete eligible
batch, ahead of subscriber sends. Sand Filter sends directly if it cannot request
the handoff, Lift declines, or acceptance is missing 60 seconds after the initial
request. Apply this same deadline to high water. A lost reply can cause a duplicate.
Acknowledged acceptance transfers responsibility, including local submission
retries, to Lift Station. It does not confirm delivery. Personal command replies
remain direct. A suggestion to text another station includes its configured
number when available, including outage notices, follow-ups and STATUS.
Never substitute a sample or local number. Pairing completion notices retain their approved direct administrator route; an
unavailable peer cannot be relied upon to relay its own outage. No relay loops or unbounded histories.

Detailed peer STATUS DETAILS is fetched on request and appended without parsing human text.
No cached detailed fallback. Routine exchange omits unused diagnostic/meter fields,
retains necessary operational evidence and unexpected counts, and preserves shared
reporting intervals.

## Observable Conflicts and Stop-Anchored Maintenance

Use the same conflict and maintenance observer at both panels, adapting only the
actual input boundary. Upstream power/supply masking is unknown, never proof of
float repair. Monitoring and reporting must not fabricate raw positions from latch outputs.
Maintain the separate Lakeside alarm enclosure's lamp latches and Reset/Silence
behavior in the physical simulator, independently of its common alarm pickoff.
The provisional Lakeside Stop-priority under contradictory Warrick inputs remains
provisional pending bench testing. See the [panel review](../engineering/panel-fidelity-review.md).

The nonurgent volatile maintenance watch favors confidence over early detection.
Require at least eight consecutive qualified Stop-ended drawdowns spanning at
least seven days, all finishing on the same pump. Each must include a full
exclusive S1 call for its partner and more than two nominal primary intervals
of finishing-pump runtime at Lakeside or one at Sand Filter. At least three of
those drawdowns must individually reach 12 nominal primary intervals of combined
current-indicated time at Lakeside or four at Sand Filter. An opposite finisher or
unqualified drawdown restarts the evidence; one exceptionally long drawdown
cannot compensate for shorter ones. Continuous four-home occupancy is a required
healthy stress regression alongside seasonal demand.
Automatic recovery requires two consecutive qualified shorter drawdowns (combined time
below 8.5 nominal primary intervals at Lakeside or 2.5 at Sand Filter) in which
the suspected pump ran and the other pump ran at most two nominal intervals at
Lakeside or one at Sand Filter. The thresholds are fixed; no learned baseline
or seasonal adjustment is needed. Sparse demand or occasional effective
contribution can delay or prevent this advisory.
This is an inspection advisory for ineffective discharge, not proof of flow,
motor failure or a specific pipe leak. No daily reminders or conservation advice
from this advisory alone. Preserve urgent existing Lag/High Water/contact-response
behavior. Interruptions reset qualification; a persisted concern cannot clear on reboot.

## Complete Observed Tree and Circuit Display Boundary

Keep the monitor visitor page free of the five-float diagram. For the
[monitor’s readings](#monitor-reading-and-inspection-boundary), use only
current controller inputs. Lead is independently unknown at both panels.
Lakeside Stop is unknown. Lakeside Lag requires permission and evidence of the Stop sensing return (an active Lag output or Lead latch). Sand Filter Stop
requires upstream permission and Lag requires Stop supply. All become unknown
without valid readings/control power. Do not infer a failed float merely from an
unknown or unchanged position. No new pickoffs are approved; retain the absolute
prohibition on Lakeside intrinsically safe connections.

Evaluate available consistency comparisons independently: High Water against
Redundant Off at both stations and supplied Stop at Sand Filter add coverage even
when Lag is masked. Apply [panel alarm qualification](#panel-alarm-qualification)
to each pair independently. Partial agreement cannot establish recovery.

The simulator's physical tree follows liquid and holds. Raw contacts feed circuit
logic; panel graphics derive solely from its outputs/relay/timer state. Never add
UI shortcuts from physical level or raw contacts to panel indications. Panel
meters/blue lights remain contactor-fed. The Lakeside Silence control is always
pressable; inactive or repeated presses do nothing, without pre-silencing a later
alarm. Keep its desktop tooltip and remove the disabled/slashed cursor behavior.

Custom monitor web pages use no hover tooltips, including service pages and shared
subscriber rows. Preserve necessary visible guidance and accessible descriptions;
unknown-float explanations are tap-accessible. Desktop simulator/handset tooltips
remain. The cellular modem's own vendor interface is outside this custom UI.

A weekly update cannot claim everything looks normal while either station retains
an unresolved maintenance/health concern. Preserve brief, shared notes alongside
water-use advice, using existing alarms and role-based station names. Preparing a
queued weekly message must reflect concerns added or cleared before submission.
No additional storage, timers, threads or protocol fields are needed.

### Reuse With Configured Installation Names

Configure `site_name` for the installation. Prefix human messages once when set. The controller role fixes Lift Station and Sand Filter. Use Septic System for paired reports, the menu and weekly headings defined in the style guide. Legacy labels are readable but no longer editable. Enrollment shares the site. Preserve role IDs and engineering names.

## Subscriber Commands

STATUS, LOG, HELP and LIST are available to valid unsubscribed phones. Commands with
monitor-only functions must not imply equipment control.

* Match complete commands case-insensitively. Allow ? for HELP, STAT for STATUS,
  D, DET, DETAIL, DETAILS, ALL or FULL after either status spelling for STATUS DETAILS,
  LOGS for LOG,
  SUBSCRIBERS for LIST and PLUMB for the visit inquiry. Accept SUB with a name,
  UNSUB or STOP for self-removal and UPDATE ON/OFF. Allow simple final punctuation
  on read-only menus, status, history and visit inquiries. Never guess an edit.
* Administrators may text TEXTS OFF or TEXTS ON directly to either monitor.
  Apply immediately without confirmation. Preserve the setting across restarts
  until changed or retired. OFF stops automatic texts including high water,
  forwarding, weekly and visit notices, and unknown-command replies. Continue
  monitoring, history, inter-monitor traffic and recognized commands. STATUS
  identifies disabled stations. The partner remains independent. Suppress pending
  automatic sends at commitment. An in-flight transmission may still arrive.
  ON evaluates continuing conditions with fresh evidence without replaying history.
* PLUMBER TODAY and PLUMBER TOMORROW use the Lake Chelan calendar. Resolve the
  date before saving and sharing it. Today's window ends at 8 PM. Omit both
  shortcuts from HELP.
* Ordinary LIST returns names only for everyone; preserve useful requester,
  weekly-preference and role indicators. ADMIN LIST and service records
  retain numbers needed for maintenance; no privacy redesign is requested.
* SUBSCRIBE needs no administrator approval and accepts one to four name words,
  joining them without spaces. Preserve a word
  beginning uppercase with subsequent lowercase characters; otherwise uppercase its
  first letter and lowercase the rest. Retain 40-character/80-byte combined limits,
  case-insensitive uniqueness and existing stored spelling until explicit rename.
  Modem uppercasing can remove the original spelling before application processing.
* Confirm simply "You are subscribed as <name>." A genuinely new subscriber gets
  one brief current-condition summary using weekly presentation, not detailed
  STATUS. Renames/repeated enrollment do not trigger it. Never invent healthy
  readings. Keep existing subscription preferences; new subscriptions start ON.
* First/no-administrator appointment is service-only. Before any path removes or
  revokes the last administrator, explain that another appointment requires a site
  visit and Service Sign-In, suggest a handoff, and require explicit confirmation.
  Expiration/cancellation changes nothing. Confirmations go to the initiator.
* Ignore whole-message OK, OKAY, GOT IT, THANKS and THANK YOU with case/whitespace
  and simple ending-punctuation tolerance. Send no reply and change no state;
  recognized commands and paired frames retain priority. Do not list STOP in HELP.
* Unsubscribed HELP describes only STATUS and SUBSCRIBE Pat. Preserve secondary
  station routing and recovery notices. Keep existing command permissions.
  Subscriber HELP includes STATUS DETAILS, LOG, PLUMBER, LIST and the
  applicable subscription changes in one reply. Omit HELP itself. Administrators
  also see the visit commands, ADMIN and SERVICE. SERVICE includes PUMPS, TEXTS OFF and TEXTS ON.
  STATUS DETAILS remains public. Keep individual command permissions and
  replica routing. PUMPS records only physically verified switch settings.
* Advertise HELP LOG and HELP STATUS in subscriber HELP. HELP followed by a
  command name returns its ordinary help line or examples in one private reply.
  The lookup never runs the command or contacts the other monitor. Honor public,
  subscriber and administrator visibility and direct subscription changes to the
  list owner. HELP LOG explains both categories, numbering from either end,
  inclusive ranges such as LOG 3 5, and ALL. Only administrators see LOG CLEAR.
* STATUS CLEAR follows the [system-wide administrator review](#administrator-review-of-pump-warnings).
* UPDATES ON schedules the Wednesday 10 AM check-in in the configured station
  timezone (Pacific default). OFF stops periodic updates. Warning delivery and
  on-demand STATUS are independent of this preference.

## Simulator Subscriber View and Compact Reference

* Start the simulator's message disclosure closed every launch, with filled ▼/▲
  action triangles aligned with its label and ongoing capture. Keep the existing
  equipment-pane sizes; do not fill unused browser height by enlarging them.
  Height-only resizing must not scale station contents, including in an ordinary
  browser tab. Scale/reflow for width changes; use vertical scrolling when needed.
  Retain the top diagram's initial height too, so unused window height can be
  removed down to the closed message bar without scaling its graphics.
  Fit outer station-card heights to measured contents, matching the taller station
  without reserving a blank footer. Include visible error messages; let the frames
  grow when necessary without using their allocated height to change graphics scale.
  The normal Windows launch opens a separate, vertically compact window in the
  selected default browser, with ordinary launch as a fallback. Apply the same
  Windows helper to the explicit WSL browser-launch link; never resize an existing
  general-browser window. Unknown browsers retain ordinary default-browser access.
  Keep the repeated station-message title out of the embedded list while retaining
  its standalone/document title, and separate the two corruption groups clearly.
  Within the existing physical-system pane, extend the lift tank downward and
  raise/extend the sand-filter tank upward into available diagram margins. Keep
  filter-cell positions unchanged and all controls/text clear. Use common drawing
  bounds for outlines, water, float ticks, level handles and pointer conversion;
  this is presentation only and must not change physical tank/float settings.
  Extend the lift drawing another 15% upward with its base fixed, limited by
  the visible drawing edge. Position homes in the upper quarter-to-third of
  the available diagram. Keep the compact Speed thumb clear of its label.
  Open ordinary new phones and the tour handoff at a common compact initial
  size matching the normal unscaled side-by-side simulator span from the top of
  its physical-system pane through the bottom of the closed message disclosure.
  Exclude the phone controls and browser chrome from the matched handset height;
  add them outside that span. Keep the reference stable after browser resizing,
  preserve iPhone proportions and reduce only for screen limits. Carry the reference
  into the phone so its initial measured resize cannot revert to a fixed scale.
  Fit browser content width closely around the phone. Enlarge its controls-row
  number to 24px on the unscaled phone canvas and center it in the space between icons. Distinguish content dimensions
  from outer browser dimensions; retain manual resizing and the unscaled move strip.
  Tour phone artwork contains only the handset/screen, not letterbox panels or
  simulator controls.
* Follow the [Writing Style Guide](../../../style_guide.md) for the separate monitor
  reader guides and the [guide workflow](../../../guides/README.md) for building
  and reviewing the PDFs.

## Household Coordination and Reminders

* Homeowners coordinate checks and service in their own group chat. No HANDLING
  invitation, assignment or timer adjustment. Recovery is automatic without RESUME.
  Follow continuing restrictions from homeowners or the plumber.
* After a powered Lift Station trip during high water, leave the well off during
  recovery. Conditional restart advice requires the qualified normal interval,
  reliable inactive trip and panel alarm inputs and no conflicting local or peer
  concerns. Notify other homes first and follow the breaker-box instructions.
  Active or uncertain evidence cannot authorize restart. Never infer breaker
  position, flow, successful repair or restoration from the signal ending.
  Keep the ended trip available to STATUS. Use it for the associated High
  Water recovery only. A later Lag recovery cannot renew that well instruction.
  If restart checks are incomplete, request a STATUS check without claiming
  that other warnings exist.
* Hold
  non-critical reminders 22:00–07:00 in the configured station timezone and coalesce
  overdue work without a morning backlog. Quiet hours add no delay to
  [initial warnings or recoveries](#household-notification-timing).
  Unknown or uninitialized wall time must not create quiet suppression.
* At most three successful unchanged logical reminders after the initial warning.
  Compare canonical advice before elapsed-time decoration. Meaningful changed
  advice starts a fresh count; a later episode is independent. Do not count carrier
  retries as additional reminders. Include elapsed time from the existing incident
  timestamp, frozen for the queued logical message so retries do not churn identities.
* Urgent high-water warnings/reminders bypass quiet hours and the cap. Missing readings do not establish that urgent water has fallen.
  The observed Lakeside fresh water shutoff is the reminder-only exception above.
  Non-urgent recovery-stage reminders may use the ordinary suppression policy;
  sensor thresholds and qualified all-clear are unchanged.
* Retain repetition progress in the bounded existing alert record through
  reboot, with explicit version-1 compatibility. Use one shared policy at both
  stations. No worker, dependency, persistent file, assignment/transfer/completion
  command or per-person history is required. Model carrier acceptance, not proof
  of handset receipt. One-off communication/inspection replies are not timed
  warnings and are not turned into a new acknowledgment workflow.

## Tour Handoff

The explicit tour handoff opens its registered phone with an empty conversation,
without sending HELP. Use “Text HELP for assistance.” Ordinary new/reopened phone
windows continue to show that number's retained messages.

## Separate Administrative Removal — November 17, 2026

REMOVE <name/number> is administrator-only and uses the existing expiring
confirmation and role recheck. Remove membership and administrator permission
atomically. Send identical notices to the requester and removed phone (once for
self-departure). Failed notice submission does not undo removal, and removal does
not block future enrollment. REMOVE cannot target its sender, whether identified by name or
number; reject at request and confirmation and direct the sender to UNSUBSCRIBE.
Bare REMOVE gives syntax guidance without changing membership or pending state.
UNSUBSCRIBE and STOP are self-only; reject arguments with REMOVE guidance, never
silently remove the sender. Preserve the last-administrator warning/confirmation
for self-departure. Paired Sand Filter redirects changes to the configured primary.
Only administrator HELP lists REMOVE. Service-authenticated web removal continues
to use its existing separate endpoint and safeguards; it is not SMS REMOVE.

## Monitor Fault Identification and Administrator Reboot

Use configured reporting and partner names for communication-loss notices. Preserve current scheduled checks and retry deadlines. After one outage notice, reuse the bounded self-text probe for one understandable follow-up; local loopback success is not proof of partner power or overall cellular health. Advise a direct STATUS request to the other monitor and, if needed, a nearby equipment check. Communication recovery restores communication only and retains missing-reading limitations. Panel-reading and saved-settings faults/recoveries must be distinguishable, with a separated technical clue and no unsupported septic reassurance.

Unresolved pump-total storage concerns remain in weekly updates, requested STATUS and service diagnostics; they do not produce separate initial/recovery subscriber alerts. Resource findings remain diagnostic.

SMS administrators may request a complete monitor REBOOT with a single-use, sender-bound, five-minute confirmation. Recheck permission at confirmation and queued acknowledgment submission; request shutdown only after acknowledgment submission, not merely queue acceptance. Add no manual reboot-specific persistent records, counters or completion message. A qualified timer interrupts the common 24 V monitor load for ten seconds, including the router with its built-in Wi-Fi and the DAS, while leaving the supply and septic controls energized. Until qualified, a native reboot affects only the router. The simulator exercises the same interaction without rebooting its host.

Use the commissioned timer for a responsive supervisor’s permitted software-stall recovery and after five continuous minutes of DAS acquisition failure; ordinary transient errors, selector errors and cellular failures are not reset triggers. The firmware application watchdog remains independent and can restart the router without software cooperation. A failed timer request is diagnosed, not immediately repeated.

Exercise the commissioned timer each year during the local 4–5 a.m. window on December 3 at Lakeside or December 10 at Sand Filter. Require fresh normal readings, no active warning, pump or pending demand, no known partner outage, no inspection or pairing operation and a qualified native clock. Skip outside the window. Withdraw planned requests when their qualifying observation changes. Recheck eligibility before authorizing and dispatching a reset. Share the existing one-per-hour/three-per-day automatic budget; record the attempted year before dispatch in the same checked recovery record and do not repeat in that year, even if the outcome is unknown. The date follows the station clock; the quota remains real time. Do not send a separate annual notice.

Generated simulator acquisition JSON is local runtime state, never authoritative default input. Preserve local files while removing them from version control; ensure standalone startup and packages work without them.

### Simulator Reboot Feedback

Keep the manual hold/release reset at 60 seconds of simulated boot time; a confirmed SMS or automatic hardware power cycle adds a visible ten-second unpowered phase before that boot. Pausing Clock pauses those waits. Reboot must be acted on by the ordinary paired
sampling loop, including while paused, rather than needing a direct test call.
Pulse the existing reset button amber with its rotating arrow during reboot, and
highlight it green for three real display seconds when startup completes. The
short completion highlight is browser feedback, not simulated equipment timing.
Use existing start identity to show completion even when fast-forward skips the
observable boot interval between browser polls. Preserve button dimensions, hold
and release behavior, reduced-motion accessibility and the current no-startup-text
policy. No reboot-complete SMS, new persistent records or installed-target logic.

The station's Monitor Faults menu offers **Software Stall (Watchdog)** for a
running, configured monitor. This one-shot simulator fixture expires its shared
main-loop deadline immediately, without changing plant faults or another monitor.
The same automatic recovery budget chooses the full monitor power cycle (default ten simulated seconds off plus sixty seconds to boot) or monitor-only restart (one simulated second). Show the remaining boot
time and last watchdog outcome in the existing compact control; do not introduce
a native injection path. The real-time reboot quota is not accelerated by Clock.

## STATUS Request Outcome and Prior Contact

A paired STATUS reply must distinguish a reply without current panel readings
from no reply to that request. Use the current exchange to establish whether
the partner replied. Check the age and quality of each station's observations
separately. Retain the available station's details, known restrictions, reported
pump settings and unresolved warnings. Identify unavailable information in each
station's section without a duplicate availability introduction. For an unanswered
request, show the known last successful contact and suggest STATUS directly to
the configured partner name. Never claim that link is currently working from old
contact evidence. Omit unknown contact times. Revalidate queued replies using
existing request/observation facts. Keep shared presentation in sms_text.py; add
no timer, persistent state, protocol field or revised outage/retry schedule.

## Slow Request Progress Notice

STATUS, paired STATUS DETAILS, LOG and STATUS CLEAR requests and SMS PING send one best-effort requester-only progress notice after about five seconds if still waiting. Reuse the existing request lifetime, queue and cancellation validator; final replies and warnings have priority. Do not change deadlines, add persistent state or introduce a separate request registry. Exclude brief subscription/weekly reports, web checks and TEST's existing waiting response. Multi-round PING gets one notice for the whole request. Use the target-selected clock.

## Text and Web Status Evidence

Requested text STATUS is the behavioral baseline. Public System Status and the
service overview shall use the same request freshness, partner outcome, advice and
shared rendering. Explicit web entry/refresh starts or coalesces a bounded request;
background display polling must not start partner exchanges. A saved report or an
older successful contact cannot establish that a new request succeeded. Known urgent
advice remains visible while checks are pending and before a service-page request.
Keep justified scope/detail differences for local Health, actual signals and
plumber visit pauses. Preserve text behavior and reuse the shared logic.

Monitor web guide links shall download PDF attachments, not open inline viewers. The simulator Guides dialog alone opens published PDFs in separate browser tabs; native-style monitor web links retain attachment disposition.
Return to Monitor shall navigate from protected service pages to the same station's
public portal without logging out. A quiet service-access probe must trust only
vendor-established identity and reject other origins; inability to verify access is
unknown, never authorization or proof of logout. Real firmware/browser acceptance
remains required. Simulator service sessions model navigation, not modem security.

## Subscriber List Presentation and Service Privacy

For SMS and public Wi-Fi, include administrators in the subscriber total
and list each person once, with administrators last. Follow the
[subscriber list format](../../../style_guide.md#subscriber-list), which
omits a displayed count. Keep ADMIN LIST and existing permissions separate.

The public header shows configured monitor numbers as specified under
[Local Access](#local-access). Public subscriber records and local Health omit
phone numbers. Viewing subscriber numbers requires Service Sign-In. Guide PDFs
remain public downloads. Preserve SMS command permissions and existing diagnostic text.
Web administrator changes use an in-page named confirmation and Cancel; the server
continues to validate membership and enforce explicit last-administrator acceptance.

## Scheduled Plumber Visits

* A subscriber may text PLUMBER to check the date and confirmation. An
administrator may send PLUMBER Nov 3 to either station to schedule or replace
one system-wide visit, or PLUMBER CANCEL to remove it or resume early. Provide
the same scheduling and cancellation through protected local service. Resolve
the month and day to the next applicable date including today before 8 PM.
* Store the appointment across restarts. Send changes promptly and reconcile
during authenticated operational check-ins. Do not report both monitors
confirmed without matching saved appointments. A disconnected station can act
only on its own saved information. Keep retrying through normal check-ins.
* Announce once per system to all subscribers regardless of weekly preferences
at 6 PM the preceding evening and 9 AM on the scheduled day, Lake Chelan time.
Announce late bookings promptly. Before 9 AM, keep the 9 AM notice due even
if the pause has begun. At or after 9 AM, send one notice. Describe the pause
for a visit already arranged with the plumber. Name the confirmed station on
partial changes. Only the requesting administrator gets a separate confirmation
when the other station catches up. Notify the list if an announced visit changes
or ends early. Do not issue a routine all-clear at the end.
* Suspend septic warnings, septic problem recording and pump totals from 5 AM
inclusive to 8 PM exclusive, Lake Chelan time. Do not count across a pause or
clear prior restrictions. Keep diagnostics, directed inquiries, communication
and physical panel operation available. STATUS must explain the suspension.
Keep explicit unresolved restrictions and independent station warnings ahead of
the pause. Distinguish retained warnings from current readings. Keep failed
request details and direct contact advice. An intentional pause alone is not
a monitor fault. Keep actionable warnings visible in the service overview.
On resumption, evaluate fresh inputs, report continuing hazards and require
the normal uninterrupted recovery interval before lifting restrictions.
