# Current Design Decisions

Use [software_version.py](../../core/software_version.py) for current revisions.
Protocol Version 1 remains unreleased pending hardware demonstration.

## Presentation and Audience Ownership

Use the shared [audience](../../../docs/audience-profile.md) and
[style](../../../style_guide.md) owners. One [SMS renderer](../../core/sms_text.py)
and shared status evidence prevent divergent advice without moving authorization,
diagnosis or delivery into presentation. Exact behavior is in
[requirements](../requirements/requirements.md) and the
[presentation contract](../engineering/cellphone-message-presentation.md).

## Monitor Pickoff Identification — November 28, 2026

Use the acquisition terminal identifier directly on the controller drawing and
both ends of the proposed sensing wire. A release fixes its channel assignments,
so a separate pickoff numbering system adds a translation step without a service
benefit. See the [monitor schematic convention](../engineering/monitor-schematic/README.md).
This is a drawing and identification change, not a different circuit or input
assignment.

Maintain a single authoritative native common monitor schematic, directly exported to the applicable guides. Show continuous electrically connected paths, device enclosure boundaries and functional colors rather than a separate pictorial source or disconnected matching labels. See the [drawing convention](../engineering/monitor-schematic/README.md).

## Scope of Household Notifications

Keep the existing [notification design](../engineering/household-notification-assessment.md).
Each station keeps the observations and timing needed to qualify a warning
or recovery. Derive household advice when preparing a text and recheck it
before sending. A separate household state machine would duplicate history
and still could not tell which texts a subscriber received.

Prioritize normal operation, individual failures, power interruptions and
recovery. One failed pump can cause a missed start, extended pumping and
High Water. Keep evaluating all observations. For unrelated failures that
overlap, prefer a clear, conservative instruction over special wording for
every combination. Preserve [STOP priority and recovery evidence](../requirements/requirements.md#water-level-warnings-and-recovery)
and [checks before sending](../requirements/requirements.md#automatic-recovery-send-time-claims).

## Confirming Panel Conditions

Two independently settled signals can briefly disagree when one changes
before the other. Check the complete [panel condition](../requirements/requirements.md#panel-alarm-qualification)
on successive confirmed polls before recording a problem or issuing the
both-OFF warning. This also protects LOG when a brief conflict ends
before a household text is due. High Water has its own input and needs
no corroborating signal.

Keep elapsed response time for a pump or supply fault. A request can
precede a current indication. Once a missed response qualifies, seeing
current alone cannot resolve the concern. The allowance is a design
choice pending field measurements.

## Timing Household Notices

A brief control interruption can end before anyone needs to act.
[Settle the decision](../requirements/requirements.md#household-notification-timing)
at the observing station so its complete readings determine the text and
the partner adds no second wait. Keep the incident visible immediately.
A message queue cannot reliably do this work after wording and recipients
have been selected. Urgent High Water instructions retain priority.

Use [one scheduler for household changes](../engineering/household-notification-assessment.md).
A single successful local submission warrants a subscriber recovery even
when the other submissions were canceled. A household may receive a
restoration without the warning. This tradeoff avoids a receipt ledger
and gives a household that did receive the warning a follow-up.

## Homeowner Notification Decisions — November 13, 2026

Warn promptly but base reassurance on fresh observed evidence. Keep requested
STATUS, detailed STATUS DETAILS and brief weekly updates distinct so useful information
does not create unnecessary alert fatigue. Do not turn monitoring into an
acknowledgment or responsibility workflow.

The [household message requirements](../requirements/requirements.md#household-warning-and-recovery-messages)
own actions, freshness and recovery timing; [homeowner_status.py](../../core/homeowner_status.py)
owns the assessment. Keep bounded requests and existing workers/state. Version
allocation follows the separate executable/distribution rules.

## Recent Problem Details — November 30, 2026

Keep household warnings brief, but retain actionable evidence for a plumber even
after intermittent problems end. Keep the current pickoffs and the
Lakeside permission warning. LOG uses existing alarm and monitor-failure
evidence and the existing peer diagnostic request/reply; no new monitoring or
persistence. Store compact episode identifiers and observed evidence instead
of rendered text. Reconstruct component labels from a small station-specific
dictionary, not a duplicate parts list or electrical model.

Retain separate septic and monitor pools of 50 episodes each. A common elastic
pool could retain more of one kind but recurrent texting or acquisition failures
could displace the septic observations needed for repair. Given the small RAM
cost, two fixed bounds provide predictable retention without a reservation,
priority or eviction policy shared between categories. Render one of each by default; allow category, signed inclusive range and ALL requests. Administrator CLEAR preserves active signatures. The
[requirements](../requirements/requirements.md#requested-problem-details-log--november-30-2026)
own the episode, evidence and paging rules.

## Scope and Ownership

Observe existing controls; never operate or inhibit pumps. DAX Lakeside and the
installed Sand Filter controller are the baselines.
Select one ACSN100-AE-F per motor circuit in place of the four proposed
contactor auxiliary taps. Preserve both S1/S2 request inputs, other pickoffs,
native offsets, and the separate panel indicators. Current exposes losses
downstream of an energized contactor while keeping one feedback bit per pump.
A missed start alone cannot distinguish selector, starter, motor, supply or
sensing faults. Accept this diagnostic tradeoff without guessing alternator
position. See [qualification](../engineering/hardware-bring-up.md#pump-current-switches).
Each monitor has a separate supply breaker. The design excludes a UPS, LCD,
local menus and the proposed mode switch or a software substitute.

Lift Station owns the paired subscriber list. Sand Filter keeps a durable copy.
[Normal delivery](#agreed-delivery-behavior) avoids sending each notice twice.
A surviving station reports a confirmed link outage and its recovery directly.
Those messages establish communication status only. Homeowners need not acknowledge warnings.

## Shared Architecture

Use one shared monitoring/administration/protocol/storage implementation so simulation
exercises delivered logic. A package contains one target; native software does not
carry simulator UI, physics, virtual clocks or inspection files. The paired simulator
substitutes clocks and transport at its boundaries, not alarm policy.
See [Architecture](../architecture.md) for current module ownership and
[the physical-system contract](../engineering/virtual-physical-system.md) for modeled behavior.

Vary the order of independent simulator work because a fixed station or
receiver always going first can hide timing dependencies. A recorded seed
lets tests exercise both orders with one algorithm and no dashboard controls.
Use real threaded tests for lock contention and blocked I/O.

## Storage and Time

Prefer bounded text and two alternating fixed snapshots over a database or
per-cycle journal. This constrains storage and write traffic while accepting loss
of unsaved activity on power interruption. The [storage requirements](../requirements/requirements.md#architecture-storage-and-longevity)
own the checkpoint policy and [architecture](../architecture.md#configuration-and-persistent-state)
owns record formats. An unpowered monitor cannot report its outage.

Use local time zone if possible.  Otherwise assume America/Los\_Angeles, including DST.
Time comes from NTP over the restricted cellular data session (see Network
Isolation), falling back to cellular network time if the firmware supports
it, then to the battery-backed RTC. If no source can be verified on hardware,
add an untrustworthy-clock warning to STATUS before relying on calendar
schedules. Internal temperature availability and actual update/storage
preservation require hardware evidence.
No flash-lifetime or automatic time-zone-discovery guarantee.

## Implementation Language — November 17, 2026

Remain on Python for both the simulator and the ICR-3241W target. The workload
is low-rate I/O (Modbus polling, pduSMS submission, occasional local CGI) on a
Linux router with an official Python 3 Router App. A C++ rewrite would discard
the shared simulator/native core and its tests, and it would fix none of the
open usability findings. Reconsider only for a measured hardware result:
(1) no supported Python runtime for the installed firmware; (2) sustained
monitor RSS growth over a 72-hour bench run that remains after a leak fix; or
(3) local CGI response still above a few seconds after the CGI is changed to
forward requests to the running monitor instead of starting a new interpreter.
Even then, replace only the failing component (input reader or CGI front end),
not the monitoring, alarm or message logic.

## Network Isolation — November 17, 2026

SMS is the intended external application channel; cellular IP permits configured
NTP and replies only. Local Ethernet serves the enclosure AP. Firmware routing,
IPv4/IPv6 firewalling and actual exposure require commissioning; application
host/source checks do not establish physical proximity.

The local LAN visitor page lists the connected monitor’s text number first,
then its configured partner’s number so either station can be reached directly.
Subscriber numbers and protected changes require Service Sign-In through vendor HTTPS. SMS administrator
permissions do not grant that access. Follow [Deployment](../deployment.md) and
the [network acceptance checklist](../engineering/hardware-bring-up.md#network-and-runtime-acceptance--pending).

## Messages and Protocol

Use vendor long-text submission and the documented single receive-hook model;
another inbox owner would race the firmware. Submission never establishes receipt.
Core owns bounded compact framing/reassembly and retries, shared by both targets.

The [protocol reference](../engineering/inter-monitor-protocol.md) owns exact layouts,
budgets and compatibility. Frame checksums detect damage; new pairings additionally
authenticate logical payloads with pair-key HMAC-SHA256. Keyed consequential exchanges
reject unsigned fallback; existing unkeyed links retain their documented envelope.
Released schema meanings freeze at the explicit release boundary. Current development
formats are unreleased; protocol number 1 alone does not declare acceptance.

## Quiet Link Health

The [message formatter](../../core/sms_text.py) owns link-condition labels.
Track link verification age separately from the source-reading age. Keep the most recent resolved problem in RAM, report it
for up to 30 days and send no extra recovery messages. An unresolved failure never
ages into health merely because statistics expired.

Thirty local-calendar RAM buckets count integrity-classified peer frames. Today,
7-day and 30-day windows include today. Report damaged and received counts and
the error rate while errors remain. Follow the [message style](../../../style_guide.md#cellphone-message-presentation)
for report layout. Zero received means no observations. Compact frames classify
each attempt, including repeats. Unsupported/semantic-invalid messages
are distinct from checksum corruption. STATUS DETAILS retains its separate invalid counts.

Optional numeric integrity summaries accompany peer diagnostics only when errors
exist; old receivers ignore that trailing field, new receivers tolerate its absence.
Cached peer information retains its source age. No new native raw-message archive
or Download Link Diagnostics feature is included.

Report regular doses and extra pumping separately. A single combined count
hides rising reliance on extra pumping and merges simultaneous responses.
The measured requests distinguish their purpose. Motor current supports the
response. Neither signal measures flow. More extra pumping can warrant review
without proving a specific fault. Water warnings continue to use untimed Lag.
Keep [calendar totals](../requirements/requirements.md#monitoring) bounded
and reserve the detailed per-motor meters for local Health.

Pump totals use one shared formatter, labeled as the
[style guide](../../../style_guide.md#cellphone-message-presentation) specifies.
Calculate averages from unrounded seconds; omit the average with zero starts.
UPDATES ON/OFF confirmations convey that warnings remain enabled.

## Simulator Inspection and History

Keep inspection bounded and simulator-only so debugging cannot become native
operational state or an unbounded journal. Wire viewers reuse the core codec and
identify unverified/incomplete transfers. Browser Clear affects its own view only.
Preserve actual test evidence independently of display state.
See [simulator inspection](../engineering/simulator-introduction.md) and
[virtual physics](../engineering/virtual-physical-system.md) for current controls.

## Simulator Time and Phones

Advance only evaluated model time; requested speed is a ceiling. Idle skipping
stops at existing deadlines and active observations run common rules. Real I/O and
supervision remain on real clocks. A paused simulation can accept phone requests
without advancing simulated deadlines. No speed optimization justifies native cost.

Phone composition, identity, popup and sizing contracts belong to the
[simulator reference](../engineering/simulator-introduction.md). Keep them shared
between development and Windows, with OS integration only at the host boundary.

## Verification

Use [Development](../development.md) for test commands and
[on-request testing](../engineering/on-request-testing.md) for extended checks.
Keep developer and browser dependencies off the installed target. Cover failure
and compatibility cases, including mixed schemas, corruption, and recovery.

Use [Documentation Authority](../../../docs/authority.md) for guide reconciliation
and builds. The project should be maintainable from its files by a future
human or LLM. Hardware bring-up remains required before Version 1 or unattended use.

## Simulator Layout

The paired dashboard shows both stations and a text-message pane named for the
configured stations, with Live, Collapse All and Clear controls. Each Monitor
section provides independent local Wi-Fi availability and connection practice. A float left-click holds its current
position and a right-click flips and holds it. Clicking a held float releases it.
These controls are simulator-only. Ordinary startup selects Choose Homes with
four occupied homes, capped by the configured count, and the clock paused.

## Occupancy and Physical Simulation

The default site has four built homes, five design lots and 1,800 gal/day design
peak. Manual Inputs, Fixed Occupancy and Seasonal Occupancy replace cycle-count
activity. Household visits favor warm weekends with four-person families, 50%
guest-family probability and 60 gal/person/day. Keep common controls compact;
System Configuration holds infrequent parameters. Save validated text settings
outside installation; water/physical relays are session RAM only.

Independent simulator hardware logic derives levels, floats, timer outputs and
pump feedback from conserved gallons and configurable pump/pipe characteristics.
Do not use monitor observer predictions as the physical controller. Full checked
transport lines displace water during pumping; sandfilter storage delays drainage.
Manual edits end the generated physical session; zero homes does not. Monitor
power and inter-monitor link failure do not stop physical hydraulics. Preserve
normal acquisition failures and unobservable inputs. See virtual-physical-system.md
for explicit source facts, defaults and remaining uncertainty. All physical
machinery stays outside native packages.

## Interactive PING and Clock

PING attempts wait 30 seconds, at most three per round trip. Repeat replaces
that requester’s unfinished check, cancelling tagged unsent frames. Other checks
continue. Valid old acknowledgments with no pending match are ignored without
health/error/anomaly changes. Corruption remains subject to integrity validation.
Use the [slow-request progress policy](../requirements/requirements.md#slow-request-progress-notice)
for SMS PING. Native automatic supervision timing is independent.
Clock has a fixed label and green/red running/paused color, accessible state,
nearby date/time with no prefix. Simulated elapsed time is fixed-slot/right-aligned
beside title-bar buttons and uses the common interval formatter.

## Sustained Operation and Declared Pump Switches

Use one bounded RAM observer, configurable fixed limits and existing warning/retry
machinery. No learning model or hydraulic code runs on the native target. Site
simulation can guide provisional limits; real drawdown/float verification remains
necessary. Default new observer replaces isolated two-minute lag and hourly edge
complaints. The legacy lag policy remains explicitly selectable for existing users
by disabling pumping\_watch. OFF declarations persist through the existing config
file; runtime changes reset only observation expectations, not actual totals/history.

## Common Alarm Persistence

Current [counter snapshots](../../core/counter_snapshots.py) use alternating
1,024-byte records. Older supported records retain their available totals, origin
and schedule and upgrade on the existing cadence. Earlier alarm totals are unavailable. Count a startup
active indication once with duration starting at observation; do not invent earlier
elapsed time. Common AL1 feed is distinct from horn silence and latched lamps.
Keep physical HAND/OFF/AUTO simulation separate from monitor declarations. Paused
physical edits are one transaction under the paired model lock, and polling must
not rewrite paused edits from its model display cache.

## Reliability Before Maximum Simulation Speed

Retain one understandable native one-second monitoring path. Use bounded simulator
reuse and safe idle recognition to remove wasted work. Defer event-driven active
monitoring because its deadline/interval semantics would increase shared-code risk.
No additional installed runtime resources or simulation branches are justified by
these simulator optimizations. Cached settings are private/read-only to internal
consumers; public calls keep copy ownership and external edits remain detectable.

## In-Process Acquisition and Firmware Watchdog — November 28, 2026

Keep the one-second cadence: the installation is mains powered and no measured
resource constraint justifies less observation. Call the built-in reader directly
in the common monitor process and paired simulator; keep the independent diagnostic
entry point, bounded Modbus I/O and release-owned input assignment. Preserve the common health assessment
and reboot budget; use the documented Advantech application watchdog as independent
enforcement when supported, retaining process supervision as fallback until actual
firmware recovery is qualified. Reset actions stay at the target boundary, not in
monitoring rules. Only automatic software commands consume the durable quota.
Keep the firmware timer armed across faults, even if this permits repeated
firmware resets. Only deliberate supervisor shutdown disarms it. An ordinary
read/cellular error does not constitute a stall. Simulator recovery exercises the shared
budget without rebooting the host. See [progress and recovery](../engineering/stall-safeguards.md).

## Complete Monitor Power Cycle — November 28, 2026

Use one Omron H3DT-N1 timer per station, with a ten-second signal-off interval. Keep the 24 V supply on, switch the router (including Wi-Fi) and DAS together, and use the router’s spare output for a one-second pulse. A falling-edge trigger completes before the router loses power; the timer restores power independently. A normally closed contact keeps monitoring powered in the idle state. The design remains proposed until [bench qualification](../engineering/hardware-bring-up.md#monitor-power-cycle-and-firmware-reboot).

An acknowledged administrator REBOOT and a responsive supervisor’s authorized stall recovery use the timer when qualified. A persistent DAS acquisition failure gets a bounded recovery attempt after five minutes. The independent firmware watchdog remains a router-only fallback for a hung supervisor/OS; ordinary cellular failures do not trigger the timer. Use the same automatic quota, and do not pulse again if the command fails.

Exercise the relay once yearly, staggered on December 3 (Lakeside) and December 10 (Sand Filter), during 4–5 a.m. station-local time. The exercise requires normal, healthy inputs, no pump activity or demand, no active warning or known peer failure, a qualified clock and available automatic budget. Do not catch up outside the window. Retain the year of the attempt in the existing recovery record; it is not proof of hardware operation. The simulator exercises the same decisions using its operational clock and real-time quota. No new SMS or persistent test archive.

## Message Intervals and Simulator Startup

Periodic STATUS uses one reporting baseline for all recipients: local/partner cumulative
meters and origins plus partner identity. Baseline replacement follows queue admission;
missed or incomplete checkpoint state remains approximate under the existing
12-hour policy. The baseline uses the same fixed-size snapshot records and adds
no periodic flash writes. Requested STATUS remains cumulative.
Counter resets/partner changes fall back to explicitly labeled cumulative figures.
Startup is recorded locally. Ordinary starts and restarts do not broadcast a
subscriber startup or completion text.

Power/reset controls remain usable at every speed/activity setting. One existing Reset arrow is
amber/rotating for all boot paths; boot duration uses virtual time. Only measured speed
is displayed. All simulator geometry/control behavior remains excluded from native.

Pairing separates local setup authority from text approval. See
[Guided Installation](#guided-installation-and-commissioning) and the
[pairing lifecycle](../engineering/pairing-lifecycle.md) for the approval
window and the older web handshake.

## Reboot-Resilient Notification Episodes — November 13, 2026

Favor delivery when uncertain. Preserve active notification episodes and reminder
progress across reboots in one bounded checksummed record. Freshness still
requires current observations.
Persist episode transitions through the existing workers. The [notification relay requirements](../requirements/requirements.md#qualified-pump-concerns-and-notification-relay)
govern delivery and acknowledgment. No handset receipt is inferred.
Missing/corrupt state, backward clocks, changed roles
and failed saves favor another warning; storage hardware still needs qualification.

High water takes priority over related local pump notices and clears. Cancel local
pending pump notices, retaining diagnostics and independent monitoring/power warnings.
An earlier delivered pump warning may be followed immediately by urgent high water.
After five freshly observed normal minutes, send one recovery. If a pump warning
remains, that recovery says the pumping problem still needs a plumber and keeps the
water-use restriction (current wording in [core/sms_text.py](../../core/sms_text.py)). Resume normal
pump-warning reminders after that combined notice. A genuinely new high-water episode
still alerts immediately. No acknowledgment, new worker/dependency or changed
high-water/recovery threshold.

## Corrupted Subscribers and Pairing — November 13, 2026

Local monitoring must survive damaged storage. Check subscriber rows with
SHA-256 and pairing with CRC. Migrate valid legacy data once. Never copy corrupt
bytes over a good backup or reactivate an old endpoint or damaged stage.
Startup history distinguishes missing legacy files from a new installation,
which can initialize its explicitly configured first-boot settings.

Keep one incident through reboot for either or both faults. Show the local
delivery limit if no recipients are known. Avoid a healthy STATUS while
degraded. After a warning, send one [recovery notice](../../../style_guide.md#cellphone-message-presentation)
only when all faults clear, readings are fresh and a new exchange confirms
any configured peer. A valid older backup may still include a former subscriber.
The [whole-list policy](#simpler-subscriber-recovery-policy--november-13-2026)
accepts this risk to preserve delivery.

## Simpler Subscriber Recovery Policy — November 13, 2026

Either station may serve alone for an indefinite period. When the other joins,
preserve the serving list so nobody must resubscribe. One editor avoids
competing changes during an outage. See [SUB-01 through SUB-10](../requirements/requirements.md#expected-installation-and-subscriber-use-cases)
for both installation orders, empty lists and damaged records.

* Initial Setup starts on the incoming unit. It must be fresh. The exceptional
  two-list review in SUB-05 belongs to the older protected web flow, where the
  installer chooses one complete list. That flow accepts a progress phone,
  blocks edits during the transaction and rejects missing fields before replacement.
* For SUB-08, a complete validated copy restores membership, weekly preferences
  and administrator permissions together. A fingerprint establishes integrity
  but cannot establish recency. Never guess or merge entries. A valid Sand Filter
  copy can repair Lift Station without making Sand Filter a second editor.
* A running monitor can repair from trusted memory immediately. At cold startup
  the existing diagnostic worker allows the active peer 30 seconds before local
  backup fallback, normally at its next minute check. Quiet automatic repair
  needs no extra worker, setting or stored stage. Uncertain pairing still needs
  trusted evidence or service confirmation under SUB-10.

## Sand Filter Automatic-Control Supply Evidence

Sand Filter IN8 observes wire 7 Pink before Stop using the existing
ICP DAS M-7058D-16. This is evidence of automatic-control supply, distinct from
IN3 after Stop and from a timed pump command. It supports control-fault detection
and prevents false recovery or healthy STATUS when supply is lost. Intentional
low-water cutoff alone does not establish a supply fault. Use
[Measured Controller Requests](../requirements/requirements.md#measured-controller-requests)
for current high-water recovery criteria.

## Stable Supply Recovery — November 13, 2026

A Sand Filter supply warning ends only after five continuous minutes of positive
IN8 and control power. The initial failure grace is five seconds. Further
interruptions, missing readings, stalled polling, inspection and reboot restart
qualification. Use elapsed time and reuse the bounded pending-rule store. The
stable wait lets short supply restorations remain part of one incident.

Normal-use permission requires fresh healthy local and participating-peer
observations and no remaining restriction. Follow the
[concern and advice wording](../../../style_guide.md#set-the-right-level-of-concern).
The paired handoff carries the source-rendered text so the receiving monitor
cannot independently turn partial evidence into an all-clear.

## Plain Homeowner Messages — November 13, 2026

Use the [message style](../../../style_guide.md#cellphone-message-presentation)
and the [concern and advice wording](../../../style_guide.md#set-the-right-level-of-concern).
[The shared formatter](../../core/sms_text.py) owns the actual wording. A monitor
fault can prevent observations or alerts. It cannot stop a pump or lift an active
water-use restriction.

[Water-level warnings and recovery](../requirements/requirements.md#water-level-warnings-and-recovery)
governs recovery qualification. If overall conditions remain unknown, retain
the monitoring limitation and offer a status retry without asserting another septic fault.

## Consolidated Wording and Panel Alarm — November 13, 2026

Homeowners need to know when the pumping problem has ended. Clearing one pump
warning while another is still reported would give premature reassurance. See
[household warning and recovery messages](../requirements/requirements.md#household-warning-and-recovery-messages)
for the delivery rule. Lakeside IN7 reads the live AL1 bus (R2/R3/R4)
ahead of horn silence, independent of the latched lamps. This provides otherwise
missing low-level coverage.

Evaluate high-water coverage before notifying on the panel input. Retain the raw
panel alarm and its meter while high water covers notifications. Extend the existing
covered-warning mechanism rather than add a timer or persistent field. A lasting
panel alarm is explicit in one post-high-water follow-up, which replaces a separate
all-clear plus panel warning. Its normal reminders then resume. Short relay tails
and faults ending during the recovery wait generate no extra panel texts.

No new motor-breaker sensing, reset acknowledgment, hardware or configuration.
Physical AL1 and float interface acceptance remain open.

## Queued STATUS Revalidation — November 13, 2026

A queued healthy reply can become misleading after a newer warning. Use a RAM-only
callback on requested STATUS and weekly-check-in records. Check before each attempt/retry,
under its source engine’s existing state lock, with no queue-engine lock held across the callback. Release locks before transport as before. Drop
superseded or unverifiable reassurance with no replacement; validation exceptions
fail closed without stopping the sender. Automatic notices have
[separate checks](#automatic-recovery-delivery-validation).
Keep fresh-request readiness; callbacks retain only small scalar markers and text,
not the original peer snapshot. Remove callbacks on completion/discard. No new
module, service, worker, persistent file, config setting, poll or peer exchange.
A missing delayed reply is acceptable because the requester can ask again.

## Automatic Recovery Delivery Validation

Check each automatic recovery before every carrier attempt/retry. Require fresh
local observations and the same resolved alarm episode; reproduce its specific
claim from current state. Normal-water-use permission additionally requires
fresh healthy participating stations. Monitoring restored requires monitoring
availability, even if a septic warning remains. Drop false/unverifiable claims
without replacement, new polling or changed warning/reminder conditions.

Recoveries follow the same Lift Station handoff as warnings. Both routes retain
current-evidence validation and the intended subscriber or administrator audience.
Source episode tokens prevent a later resolved episode reviving an older queued
recovery. Carrier-accepted SMS cannot be recalled; validation is a send-time
observation, not an atomic guarantee against a subsequent physical change.

## Lakeside Voice and Simple Message Delivery — November 13, 2026

### Audience, Use and Complexity Budget

Use the [audience profile](../../../docs/audience-profile.md) for reader context.
Notification routing remains an engineering requirement, not a consequence of
audience assumptions. Favor bounded logic for years unattended. Expected septic incidents are roughly once every
couple of months; subscriber changes roughly once every six months. These are
planning assumptions, not schedules, limits or reasons to ignore repeat faults.
Retain the separately recorded first-install/unpaired subscriber use cases.

### Agreed Delivery Behavior

1. Everyday requests go to Lakeside, which maintains the paired subscriber list.
Sand Filter asks Lift Station to deliver its finished notices. Queue acceptance
avoids waiting for individual modem calls. One 60-second deadline covers warnings,
reminders and recoveries, including high water. A refusal or missing reply leaves
Sand Filter responsible for direct delivery. A lost reply can duplicate a notice.
One administrator switch per station lets a person stop repeated messages without
an automatic cutoff during a real incident. Keep monitoring and STATUS available.
The setting survives restart so a reboot cannot restart a flood.
Pairing completion notices retain their direct administrator route.
2. Combine pending notices into a useful summary; recheck delayed warnings/reminders
with fresh information, remove superseded claims and retain important incident
advice, including current staged water-use advice after high water. Minimize separate
incident bookkeeping. Missing readings, silence and communication failure cannot
establish recovery; uncertainty favors useful warning delivery.
3. Attempt every subscriber in a message batch. At least one local API success makes
the local batch successful. Finish attempting the list;
do not stop at the first success. No individual-recipient retries after a
successful batch. All-failed batches retry after 30/120/600 seconds. Retry passes
of the same logical message remain one batch for failure reporting. API success
does not prove handset receipt.
4. Keep an aggregate count of API-reported send failures since software startup
without household delivery history or retained failure details. Temporary
queue/retry state is allowed.
Diagnose repeating cellular faults through the modem's own web interface.
5. Prefer existing request/reply mechanisms and bounded state for protocol changes.
The [protocol reference](../engineering/inter-monitor-protocol.md) defines the
compact failed-batch report and acknowledgment.

### Failed-Batch Administrator Notices — Adopted

Lakeside reports each completed subscriber batch with zero successful API sends
(after that batch's bounded retries) to Sand Filter when possible. Sand Filter
attempts an administrator-only notice immediately, subject to one shared **24-hour
cooldown** for this notice category. Recipients are subscribed administrators from
its replicated list; no contact directory or individual delivery ledger is added.
Use the [shared formatter](../../core/sms_text.py) for the failure notice. An
all-failed batch establishes submission failure, not a modem diagnosis.

Keep the latest valid failure-report receipt time and the last administrator-notice
batch attempt time. Suppressed reports may update the former but must not restart
the cooldown. Ordinary reboots must not reset the last-notice limit. One logical
administrator notice can use existing bounded sending retries; repeated reports do
not create new notices inside the window. After 24 hours, a **new failure report**
can trigger a notice; expiry alone sends nothing. The limit applies to this
administrator notice category, not septic warnings or all administrator messages.
A failed administrator-notice send does not generate another failure notification.

No texting-health latch, AOK report, scheduled recovery self-test, fault reminder
or “it's working again” message is required for this feature. Normal Lakeside
messages make resumed texting apparent. Existing manual self-tests, septic
recovery advice and unrelated monitoring warnings and recoveries remain separate.
Older alert records can omit the cooldown field. Corrupt records or backward
clocks favor notifying the administrators over suppressing the warning.

Reporting is best effort: the same cellular failure may prevent Lakeside's report
or Sand Filter's notice. Do not add delivery machinery to promise otherwise.

### STATUS and Service Information

* STATUS uses the latest confirmed local state immediately. Waiting for one
more poll cannot guarantee that a change has settled. A paired monitor
still requests a current report because routine partner exchanges are much
less frequent than local polls. Apply the [reading age and response limits](../requirements/requirements.md#monitoring).
See [Slow Request Progress Notice](../requirements/requirements.md#slow-request-progress-notice)
for the one interim notice on slow requests.
* Keep existing repeat handling: the same phone's STATUS while its check is pending
shares that check without resetting the wait. After its reply is queued or sent,
another STATUS can start a new check and receive another reply. No new throttling
or duplicate-history mechanism.
* STATUS DETAILS uses source-age labels and [fetches detailed peer diagnostics on request](../requirements/requirements.md#qualified-pump-concerns-and-notification-relay).
PING and fresh STATUS use on-demand link exchanges. Weekly check-ins use the
fresh-check path.

## Protocol Simplicity and Version 1 Before Release — November 13, 2026

Respect the SMS receive-hook constraints and minimize segments across complete
transactions, including replies, acknowledgments and retries. Reuse compact
framing and bounded validation. The [protocol reference](../engineering/inter-monitor-protocol.md#aggregate-protocol-guidance)
owns wire details.

Keep protocol Version 1 through pre-release changes. Increment it only for a wire
change after an explicitly declared release. Native and simulator executable
revisions and the Windows distribution identity are tracked independently.

## Extra-Pumping Advisories and Normal-Level Recovery — November 15, 2026

An occasional precautionary advisory during a successfully managed surge is an
accepted tradeoff for warning before High Water. Lakeside uses
10/20 minutes of continuous Lag demand and Sand Filter 30/45. The first asks
households to ease up; the second asks someone to check the system. Neither
asserts pump failure. Each stage occurs once. High Water escalates immediately.
A High Water contact can briefly read dry while the tank remains full and
Lag still calls for extra pumping. A short message delay alone can still
leave households with conflicting instructions. The
[water-use rule](../requirements/requirements.md#water-level-warnings-and-recovery)
therefore requires sustained agreement of both signals before easing STOP.
Checking them alongside normal recovery avoids delaying the all-clear or
sending intermediate advice that is already obsolete. One all-clear
after the qualified five-minute controller-signal recovery closes
a sent advisory or High Water episode. Power/data gaps cannot establish recovery.
Other restrictions and uncertain paired conditions block normal-use permission.
Independent instructions from a plumber still apply. Reuse current-state queues, bounded
peer refresh and saved alarm episodes; no flow estimator or extra worker.

The current layout record shows a common manifold with unknown connection
elevations. Actual effective storage and field float travel are unverified. The
simulator hydraulic approximation remains explicit. Lakeside’s default long-run
limit is 60 minutes because working-pump shared-area cases
can take nearly 43 minutes; the separate broad Lead-demand watch is unchanged.

## Panel Review and Maintenance Evidence — November 16, 2026

Use Stop-anchored maintenance rules, shared message rendering and per-part
simulator delay, with a separate Lakeside alarm enclosure model and compact
Reset/Silence controls. Lakeside contradictory Lead UP/Stop DOWN retains
provisional Stop-priority with an explicit bench hold; normal manufacturer
operation alone does not resolve that input combination. Wiring and component
values remain unchanged. Current rationale, sensing limits and acceptance holds
are in the [panel review](../engineering/panel-fidelity-review.md).

**December 1, 2026:** Favor confidence over early detection for the nonurgent
pump-maintenance advisory. The system has operated on one pump for a summer
season; false advisories are more objectionable than delayed identification.
Fault-free continuous four-home simulations demonstrated that sustained normal
demand can exceed the former two-drawdown runtime criteria and finish twice on
either pump. Require sustained consistent attribution and independently long
drawdowns, as specified in the [maintenance requirement](../requirements/requirements.md#observable-conflicts-and-stop-anchored-maintenance).
Keep urgent water-level and measured contact-response warnings independent.

## Frequent Pump Starts

Use [per-pump current observations](../requirements/requirements.md#frequent-pump-starts)
at both stations. A short burst can end well before the daily threshold. A rolling
day also catches starts split across a reset time. The same bounded history covers
both. These are inspection thresholds, not manufacturer limits. Float movement
can occur without a motor start, and polling can miss brief transitions.
The existing longer single-pump check still covers repeated starts spread over
hours. Three inferred Lead assignments would rely on role information the
monitor does not observe.

## Enrollment, Departure and Guide Access — November 17, 2026

Appointment requires service access when there is no SMS administrator, including
at initial installation. Knowledge of a monitor number must not permit
self-grant. Existing administrators may grant remotely. Removing the last one by
any route requires an advance warning and explicit confirmation: recovery can mean
a multi-hour site trip, so STOP does not bypass the safeguard. Reuse the existing
five-minute RAM confirmation rather than adding persistent enrollment state.

Names-only LIST is a presentation decision, not a secrecy requirement. Subscriber
names may use up to four joined capitalized words; preserve deliberate mixed case
when input retains it. New-member weekly defaults and the one-time brief welcome
summary reuse current state and presentation. Existing preferences are not migrated.
Courtesy replies are ignored by a bounded exact matcher, never fuzzy interpretation.

Use the [audience profile](../../../docs/audience-profile.md#monitor-subscribers-and-administrators)
and [guide style](../../../style_guide.md#edit-for-clarity-and-use) for the Monitor
Guide. The simulator starts with protocol detail collapsed to reduce the display
space and technical detail required at first launch.

## Household Messaging and Recovery

Use the household group chat for coordination. This supersedes optional HANDLING, invitations and named assignments. Preserve reminder caps, quiet hours and emergency exceptions. Use short action-first replies, role-specific menus and one configurable site name. Fixed station labels identify the source even on a relay. See the [current requirements](../requirements/requirements.md#household-coordination-and-reminders).

Use one system-wide administrator command, STATUS CLEAR, for past notices and
[reviewed pump warnings](../requirements/requirements.md#administrator-review-of-pump-warnings).
Either station can receive the request because a household sees both stations
in one STATUS report. Keep each station's review independent. A missing reply
leaves that result unconfirmed and the administrator can retry later.
An administrator may have investigated a problem before the next drawdown.
The monitor still decides water-use advice from current observations. A
single working pump can earn automatic relief even while the other is OFF.

## Fresh Water Shutoff Reminder Policy — November 30, 2026

Describe the observed trip command. Keep the four-hour non-urgent reminder cadence while high water and trip voltage are both fresh. Loss of that evidence restores urgent reminders. Qualified recovery can permit a conditional manual reset without claiming that water service has returned. See the
[water-level requirements](../requirements/requirements.md#water-level-warnings-and-recovery).

## Homeowner Preview and Message Wording — November 30, 2026

Start with the familiar property. The [Preview](../engineering/simulator-introduction.md#homeowner-preview)
uses shared monitor code in a private workspace so homeowners can try actual
commands with simulated messages. Show Lift Station first and Sand Filter as
a future addition. Preserve [actual switch labels](../../../style_guide.md#edit-for-clarity-and-use).

## Pre-Travel Reassurance and Weekly Check-In — November 30, 2026

Wednesday at 10 AM station-local gives households time to arrange service
before weekend arrivals. Friday STATUS gives a fresh check before travel.
See [weekly scheduling](../requirements/requirements.md#communications-and-subscriptions)
for preferences, missed deadlines and duplicate prevention.

## Sequential Homeowner Preview — November 30, 2026

The [Preview pages](../requirements/requirements.md#homeowner-simulator-first-visit)
put homeowner use before the optional equipment tour. Members can send STATUS
in the pre-travel scene and continue texting after either story.

## Reader-Paced Preview and Short Equipment Tour — November 30, 2026

Homeowners control reading time. Measure Windows preparation delays separately.
The optional equipment highlights introduce the equipment without repeating the
Friday failure. [Guides also offers the tour](../engineering/simulator-introduction.md#current-sequence).

## Single-Action Preview and Guide Viewing

One lower-right action leads through the Preview. The tour continues at
steps 5–8 and ends with an unnumbered invitation. Simulator guides open in
separate tabs so exploration stays open. Native monitors download the PDFs.

## Guided Installation and Commissioning

An installer signs in on the incoming unit. A registered administrator
of the running station approves that request by text. The incoming unit
takes the existing list before a new administrator can be added. This works
in either installation order. Setup leads directly to status. Monitoring
starts when runtime prerequisites allow. See [local access](../requirements/requirements.md#local-access)
and the [hardware checks](../engineering/hardware-bring-up.md).

## Scheduled Plumber Visits

Use one dated visit instead of requiring a plumber to remember a switch.
Either monitor accepts administrator changes. Persist them locally and carry
them in regular authenticated check-ins. Report a missing confirmation. Limit
automatic announcements to one sender for the system. Include subscribers who
turned off weekly reports. Use 6 PM the preceding evening and 9 AM on the day
of the visit. Pause septic warnings and accounting from 5 AM to 8 PM local
time. Keep access, diagnostics and existing restrictions. Check current
conditions again at resumption. This removes the second alarm engine, its
isolated history and delivery paths. Check actual operation at the equipment during the visit.

The protected service page schedules visits and records actual pump settings.
Subscriber communication tests require sign-in and list membership. Leave
partner and local loopback checks available on Cellular Test.
