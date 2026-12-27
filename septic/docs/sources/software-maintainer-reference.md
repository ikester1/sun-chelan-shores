# Software Maintainer Reference

To investigate a report, trace one observation from the station through the shared rules to the message a homeowner receives. To change the behavior, first read the infrastructure README and septic/AGENTS.md. Requirements and decisions identify approved behavior. SESSION_HANDOFF.md points to the technical references and the repository’s TODO.md tracks unfinished work. Use the HOA and Monitor guides to see what readers have been told.

## Scope and Verification Status

Each device observes one control panel. The Lakeside DAX and Sand Filter schematics explain why the same input number can represent different signals at the two stations. The monitor interprets those signals without starting, stopping or inhibiting a pump.

The Advantech ICR-3241W runs the v3 Router App `septic_monitor.v3.tgz` with full Python 3 and pduSMS. Monitoring requires a release configured with a bench-verified RS-485 device. A successful build and a protocol number establish neither hardware acceptance nor a demonstrated Version 1 release.

## Where Code Belongs

| Area | Responsibility |
| --- | --- |
| core/ | Monitoring rules, subscriptions, protocol, text queues, persistence, diagnostics and deadline contracts |
| targets/advantech/ | Router App integration, vendor commands and native lifecycle/supervision |
| targets/simulator/ | Virtual clock, independent physical models, paired scheduler, transport fixtures and browser simulation |
| tests/ and tools/ | Development verification, packaging, document generation and requested scenarios |
| docs/engineering/ | Design contracts, hardware acceptance items, protocol and physical-model assumptions |
| ../guides/ and docs/sources/ | Reader PDFs and editable sources. Drafts stay in build/preview/guides/. |

Each package contains the shared core and one target. Keep shared decisions in core, where both targets exercise them. The common runtime session connects observation and communication. Target bindings supply release configuration. Keep simulator modules, virtual state, physics and browser-test dependencies out of the native package.

The paired simulator runs differently from native threads. For concurrent changes, trace the lock, transaction, acquisition owner and lifecycle in docs/architecture.md. Exercise the corresponding native threaded tests.

<!-- pagebreak -->
## Native Input Path

The input reader polls the ICP DAS M-7058D-16 over RS-485 Modbus without writing to it. Compare the delivered module and wiring with the release assignments, panel-monitor-interconnect.md and the station schedules.

The one-second loop calls the reader directly. Each station translates its assigned inputs into common observations. Offline diagnostics need the installation lease and must use those same assignments. Changing them requires a new release and field verification. A local breaker supplies the monitor.

A scheduled plumber visit pauses septic notifications and pump accounting while diagnostic reads continue. The physical controls and alarms remain active. Resume with fresh readings and honor existing restrictions. See Scheduled Plumber Visits in docs/requirements/requirements.md for PLUMBER queries, PLUMBER Nov 3, PLUMBER CANCEL, notices and the 5 AM to 8 PM America/Los_Angeles pause.

The signed-in Plumber Visit page uses the text command path. Each station keeps the date and revision in two checked copies beside its phone records. Status and acknowledgment frames reconcile changes. A revision with an empty date cancels. Lift Station announces for the pair. Late bookings prompt notice. The 9 AM boundary selects the final announcement stage independently of pause start. Only the requesting administrator gets delayed confirmation.

For each native RTU read the adapter claims the SDK port lock in RAM before opening the device. The shared reader also locks the descriptor. A conflict gives an unknown observation. Check the competing service, port name and RS-485 turnaround on the router. Never remove another owner’s lock.

## Following a warning through the system

Start with the input map for the affected station. Follow the measured request and motor-current evidence through the observer, then inspect the notice submitted to the sender. A relay acknowledgment confirms queue acceptance. To verify delivery, compare the result with the message received on the phone.

<!-- pagebreak -->
# Text Messages & Pairing

## Transport Boundaries

Use vendor pduSMS for outgoing texts and /var/scripts/sms for reception. Keep one receiver. The working model is six uppercase words split at spaces or equals signs. The hook forwards every supplied argument. Verify the firmware limit and reception from unlisted phones with router control restricted. Installed SMS, stop and status commands use the fixed RAM directory during settings writes. A private configuration must identify its own runtime. If settings are busy, CGI returns HTTP 503 and start checks fail for retry.

Core parses messages and manages queues and retries. Sand Filter prepares the warning, audience, priority, family and order. Lift Station acknowledges queue acceptance before it texts subscribers. Sand Filter keeps a direct route available for 60 seconds in case of rejection or a missing acknowledgment. The protocol reference defines supersession and failure handling.

The receiving station uses the original warning. Subscriber notices update the compact snapshot used for water-use advice. Detailed diagnostics require a request, and a command reply goes only to its requester. Vendor acceptance alone cannot confirm receipt. Pass subprocess arguments as arrays and keep message text out of shell expansion.

Core handles compact encoding, splitting, reassembly, validation, revisions and unknown fields. Read the protocol contract in docs/engineering/inter-monitor-protocol.md before changing the wire format. It is unreleased. After release, preserve each schema’s meaning.

Recheck advice and freshness immediately before submitting a STATUS, weekly or welcome reply. A welcome needs a current subscription. Check weekly enrollment for each recipient on every attempt so one opt-out leaves the others eligible.

Retirement waits for executing commands and service edits to subscriptions or administrator permissions before erasing state. Ordinary commands queued for the old installation cannot modify its replacement.

## Subscription Authority

Store subscriptions separately from the application. SUBSCRIBE combines up to four words into a unique alias. Authorization uses the sender’s number. The limit is 100 subscribers. Enable weekly updates for new subscribers and preserve existing preferences.

Use Service Sign-In to appoint the first administrator or replace the last one. Removing the last administrator or revoking that role requires advance warning and expiring confirmation, including for STOP. Administrators can confirm REMOVE for another name or number. Notify both phones after saving the removal.

Start guided setup on the fresh incoming unit with Service Sign-In. A registered administrator of the running station texts MONITOR APPROVE with the single-use code. Preserve the serving list. For the exceptional installer choice between two full lists, see SUB-05 and docs/engineering/pairing-lifecycle.md. Either station can serve alone. In a pair, only Lift Station edits, even during an outage or disabled participation.

Lakeside starts the two-hour checks. Sand Filter takes over if overdue. Startup and changes add exchanges. Separate link age from reading age. For a confirmed scheduled outage, the surviving monitor sends one direct warning and one communication-restored notice on recovery. A failed manual PING does not broadcast. Without fresh readings from both stations, report partial monitoring.

## User-Facing Contracts

Trace a text request first through `core/sms_commands.py` for permissions, then through `core/sms_text.py` for the reply. HELP and ? tailor the examples to the sender. Before subscription, HELP offers STATUS and SUBSCRIBE Pat. Subscribers see STATUS DETAILS, LIST, subscription commands and help topics. HELP LOG explains inclusive ranges, categories and negative indices. Topics are local and read-only.

Menu visibility does not grant access. Public requests include SUBSCRIBE, UNSUBSCRIBE, STATUS, LOG, UPDATES, LIST, STATUS DETAILS and PING. Use UPDATES ON/OFF for Wednesday 10 AM in the configured zone (Pacific by default). New subscriptions start ON. Administrator HELP points to ADMIN and SERVICE, then PUMPS and TEXTS OFF/ON. Administrators manage permissions, pump records, text checks and past warnings. The local .texts-off marker lasts until cleared or retired. STATUS names disabled stations. Pairing changes require service sign-in. SMS administrator permission does not grant installation access. A registered administrator can approve a pending request from the running station.

STATUS allows 30 seconds plus delivery time. Requests received while a check is pending share that check. A later request starts another. Distinguish silence from a reply that lacks readings. Use verified last-contact time, name unavailable stations in their sections and omit verification age after a successful reply. Never present an old reading or an earlier “working” summary as current.

`core/homeowner_status.py` assesses freshness and advice. Queued replies recheck current evidence before each attempt. Preserve urgent warnings and request confirmation. During plumber visits retain restrictions and report each station’s outcome without claiming fresh readings. Normal range alone cannot prove recovery. Keep link diagnostics and restart details in STATUS DETAILS.

Name the station in healthy standalone weekly and welcome summaries. Pump starts and counter-storage issues produce no separate alert. Keep unresolved storage concerns in weekly updates, STATUS, Health and STATUS DETAILS. Preserve station-local timestamps, two-space continuation lines and explicit HELP rows in the renderer. Never parse formatted messages or indent the entire wire payload.

## Slow Request Progress

`core/request_progress.py` serves STATUS, paired STATUS DETAILS/LOG and SMS PING, including multi-round PING. One start instant in each existing owner record permits one low-priority requester notice after five seconds. STATUS/STATUS DETAILS/LOG say to retry if no result arrives within 30 seconds; PING uses a ten-minute delivery fallback without changing its existing check deadlines. Owner identity cancels an unsent notice after completion or replacement. Native time is real; simulator time follows Clock. Deadlines and retries stay unchanged. Weekly/welcome summaries, background checks and web PING are excluded; TEST already explains its wait. No dedicated notice worker, persistent state or extra registry is added. Submitted texts cannot be recalled and may arrive after the result.

<!-- pagebreak -->

# Storage, Clocks & Stall Recovery

## Durable and Volatile State

Preserve configuration, subscriptions, pairing and meters across updates. Configuration, local identity anchor, pairing, key context and current peer mirror retain checksummed copies. The requirements storage recovery inventory owns validation and failure behavior. No downloadable backup or new worker.

Save totals to alternating checksummed files every twelve hours and at orderly stop, including a manual REBOOT. A power loss can discard unsaved activity. Preserve the origin of the totals when available. If both files fail, start at zero with a new origin and mark earlier totals unavailable. Avoid per-cycle writes. Last-seen times stay in RAM.

The engine lock protects the activity snapshot. Its copy joins the two alternating counter files under the store lock. Version 6 adds three calendar rows with regular count, extra count and extra milliseconds. Read older versions without inventing historical activity.

alert-episodes.json is bounded to 16 KiB. The checkpoint worker persists routine dirty transitions after batch success or confirmed handoff; special failure notices preserve their durable-before-notice ordering outside the engine lock. Missing/corrupt state, changed roles and backward clocks favor re-alerting. Interrupted saves can duplicate texts; submission is not receipt.

Corrupt subscribers recover validated whole RAM, trusted-peer or SHA-256 backups with permissions/preferences. Cold recovery gives the peer 30 seconds before minute diagnostic fallback. Success stays quiet; no copy stays degraded without defaults. Close announced failures after fresh complete monitoring. Repair damaged pairing from a validated local copy or an authenticated current finalized relationship with a matching peer mirror. Without that evidence, require service confirmation; never revive old endpoints/stages or grant Sand Filter independent editing. A peer never authorizes commissioning. Missing switch records remain unknown until a visit records actual positions. Replacement uses enrollment and the surviving monitor’s retained list.

## Time Sources

Choose the clock according to the failure being timed. Reading age, courtesy notices and their STATUS, STATUS DETAILS and PING deadlines follow the target’s operational clock. The native target uses real time and the simulator can advance its own clock. Calendar corrections do not change elapsed reading age. Subprocess limits and stall supervision always use real monotonic time. Communication progress continues while the single SMS sender waits.

Fresh STATUS requires five-minute readings including transit; urgent warnings bypass the wait. High-water recovery requires five minutes of Stop-supported recovery at both stations, with High Water off and sensing supply confirmed. Time High Water and untimed Lag clearance together for five continuous powered minutes before easing STOP. Run that check alongside full recovery. Omit the intermediate text if full recovery qualifies first.

Supply recovery requires five minutes of restored control power and permission, with five-second initial grace: Lakeside IN6 at R4:8 and IN8 at IR4 NC; Sand Filter IN2 and IN8 ahead of Stop. Gaps, stalls, plumber visits and reboot restart waits. Normal-use permission requires fresh healthy local/peer readings.

Sand Filter prepares each notice and requests Lift Station delivery, including recoveries and pump-setting announcements. Administrator-only notices retain their audience on both routes. High water covers pump/panel notices through recovery; a persistent panel alarm joins one follow-up, then reminders. Reboots preserve schedules. Failed reads mark unknown immediately and notify after 30 seconds. Monitor faults do not affect septic controls.

Hardware must verify SMS-only clock acquisition, timezone/DST, holdover/synchronization and temperature support/margins.

## Stalls and Recovery

Nine fixed slots watch the main loop, reader, sender, receiver, diagnostics, communication progress, counter checkpoint worker and the two local request listeners. A checkpoint-only stall is a degraded-persistence finding, not a separate reboot trigger. Continuous workers renew their deadlines; request slots clear on completion. The lock-free inspector requires CPython with GIL.

The inspector checks every five seconds. Allow three minutes for startup and five minutes for progress. Limit a Modbus transaction to three seconds, an explicit external reader to fifteen, a send to ninety and each diagnostic command to fifteen. Reject nonpositive or nonfinite send limits. If a process cannot be reaped within two seconds, suspend new commands until supervision completes cleanup.

A stall exits 86 with a RAM recovery request. The supervisor uses the Advantech xbus application watchdog where available, feeding it only on advancing application and inspector progress. Only automatic software resets use the checked recovery.json quota of one per hour and three per rolling day. The watchdog stays armed across faults until deliberate shutdown. Firmware resets can exceed this quota. A five-minute continuous DAS acquisition failure requests the qualified timer; ordinary cellular and short read failures are not reset triggers. Recheck fresh, uninterrupted reset requests before reservation and dispatch. The staggered annual exercise shares the automatic budget and saves the attempted year before dispatch. Firmware watchdog, timer, kernel, storage and supply recovery remain unqualified; see stall-safeguards.md.

# Simulation & Verification

## Architecture and Reset

One backend process hosts both simulated stations, each with its own runtime and private state. They share the native acquisition entry point, rules, protocol, queues, real-time deadline inspector and automatic-reboot quota. Keep physical panels, water and transport fixtures outside monitor state.

A full virtual power cycle discards volatile state. By default the selected monitor spends ten virtual seconds without power and sixty booting. A quota-deferred reboot restarts only the program. Its peer and the physical model continue running in either case. A shared process cannot terminate an arbitrary blocked thread, so supervision also needs real-process tests.

Ordinary startup uses Choose Homes with four occupied homes, capped by the configured count, and the clock paused. The Preview opens on ordinary launches; the separate equipment tour is for a first visit or explicit replay. The full-simulator entry remains available. New runs reset notification episodes, all simulated statistics and saved meters while preserving phones, pairing and settings. Both monitors have dedicated hardwired supplies. The Lakeside panel outage models loss of the feed upstream of CB5. The Sand Filter panel outage leaves the separate monitor circuit live. Panel blue lamps and hour/start meters follow contactor voltage, including when a motor fails. Separate physical pump graphics and hydraulic flow follow actual modeled motor operation.

The Preview uses a private Lift Station example. Members can send STATUS at the pre-travel pause and try other texts after either story. The optional tour highlights live equipment and the virtual phone before inviting the reader to explore. See docs/engineering/simulator-introduction.md.

Only the authenticated service header reads protected subscriber records for the missing-administrator reminder. Never expose that flag on visitor pages. Use existing controls to grant permission.

The simulator controls time and display refresh. During paused setup it qualifies the new monitor’s readings without advancing the clock. It shuffles polls, texts and deadline checks due together. Replay with the same inputs and logged SEPTIC_SCHEDULE_SEED (docs/development.md). Modeled hydraulics require field checks of flow and dimensions.

The tank’s three-unit border follows the modeled float heights. It changes from red through amber to green near Redundant Off and Stop, then through amber to red near Lag and High Water. Ticks are brown and water is blue. The border is decorative and cannot affect panel logic.

## Verification Workflow

For a retry, reproduce a corrupted acknowledgment in tests/test_station_link.py. Check for a single delivery. Isolate test data and ports from live subscriptions and ports 8088/8089.

Run `make quality` in septic for formatting, lint, complexity, purpose comments and types. Before an authorized push, distribution preparation runs `make test` for quality and the bounded suite. For shared or native edits add Python 3.9 import and bundled checks. Browser edits and build acceptance need Chromium and requirements-dev.txt. GitHub checks quality on main pushes and pull requests, compatibility on relevant changes and the portable suite on request. See docs/development.md.

Cover malformed/corrupt protocol data, timeout/retry paths, mixed capabilities, permissions and persistence recovery. Browser tests also cover independently changing window dimensions, phone aspect and whitespace, menu dismissal, dialog movement, pause/state injection and stable controls. Automated browser checks do not establish Windows outer-window movement.

Multi-year and extended T1–T10 scenarios require a fresh explicit request; they are not routine build work. See docs/engineering/on-request-testing.md for the selectable menu. Do not profile simulator performance unless requested.

## Packages and Revisions

Build with `tools/package.py`. Inspect the native archive and run the bundled tests without simulator modules. Check its root name, ownership and permissions against the v3 SDK. The installer seeds empty storage only. Firmware calls defaults before start. Both calls must preserve external site records. Use `etc/run` for packaged Pacific and UTC rules, `etc/check` for prerequisites and `etc/tests` for isolated checks.

In revision X.Y, X identifies the protocol. Keep X at 1 until explicit release, then advance it only for protocol changes. Protocol 1 implies neither release nor hardware acceptance. Each target has its own Y. Advance it for executable changes, including simulator HTML/CSS. Never reset it or advance it for comments, documentation or rebuilds alone. Check schema compatibility separately. STATUS DETAILS, the web interface and package metadata show both numbers.

# Maintaining the Project

## Start, Stop and Hand Off

From the septic directory, run `./start_simulator` or `./stop_simulator`. Closing a browser leaves the backend running. Follow septic/AGENTS.md for the launch link, replacement approval and restarts. Leave browser windows closed unless asked to open them.

Read SESSION_HANDOFF.md for the order of references. Check the root TODO.md and the scope of approval before coding. Document the purpose of each function and explain any lint exceptions.

## Subscriber Message Delivery

Check queue capacity before evicting unrelated work. The final sender reviews recovery advice for each household and retry. Sand Filter sends its finished warning with the action used for the heading. If STOP applies, Lift Station drops any pending LIMIT instructions before sending to the next recipient. Never parse or rewrite the warning. See the notification delivery section of docs/engineering/inter-monitor-protocol.md for the evidence that travels with it.

Retry all-failed subscriber batches after 30/120/600 seconds; any success completes after trying everyone. Keep an API failure count since startup. Lakeside reports exhausted batches; Sand Filter notifies subscribed administrators at most once per 24 hours. Persist latest-report/last-notice times in the alert record. No AOK, probes, reminders or texting-recovery texts; diagnose cellular trouble in the modem interface. Queues, transfers and observations stay bounded in RAM; simulator archives are not native state.

## Documentation Set

| Reader | Issued reference |
| --- | --- |
| Homeowner | HOA Septic System Guide and the separate Monitor User Guide for optional monitoring |
| SMS administrator | Administrator Reference in the Monitor User Guide |
| Alarm instructions | Guest Handout |
| Installer / annual service person | Monitor Installation & Service Guide |
| Software developer | Software Maintainer Reference |

Edit the sources under docs/sources. From the septic directory, run `python3 ../tools/guides/build_guides.py` to rebuild affected PDFs, notebook copies and checksums. Use `--preview` for drafts. Inspect the rendered pages and run `make guide-check`. The packages take their reader PDFs from ../guides/. Keep schematic evidence in the engineering references and software internals out of household instructions.

<!-- pagebreak -->

## Engineering and Editorial References

- inter-monitor-protocol.md: wire fields, validation, multipart handling and compatibility
- virtual-physical-system.md: hydraulic assumptions, configurable values and physical model
- stall-safeguards.md: real deadline and supervision behavior
- panel-monitor-interconnect.md: electrical pickoffs and cable planning
- hardware-bring-up.md: outstanding actual-device acceptance
- Repository-root `docs/audience-profile.md`: reader background and needs
- Repository-root `style_guide.md`: writing and presentation conventions

## Extra-Pumping Advisory Lifecycle

The common engine observes continuous Lag demand at both stations. Lakeside sends
one ease-up advisory at 10 minutes and one check-system notice at 20; Sand Filter
uses 30 and 45 minutes to allow its delayed extra dose. No dose count accelerates the deadlines. Clearing Lag stops escalation. Lag alone cannot prove pump failure.

Both stations use `core/household_notifications.py` under the engine lock. Hold ordinary pump, panel and sensor warnings 30 seconds after diagnosis and automatic septic recoveries 60 seconds after qualification. Recheck current observations and use the existing local or relay path. Record changes immediately. Pending decisions are volatile. One local submission permits follow-up for the group, even when the warning ends before the next send. Check the exceptions in Household Notification Timing in `docs/requirements/requirements.md`.

High Water takes priority immediately. Allow one settled falling-water update per episode. Only the observing station can qualify relief. Lift rechecks the shared advice against both stations before forwarding it. If High Water returns while the controls have power, send STOP WATER USE immediately through the existing warning queue. Preserve the incident start and reminder schedule. Require five valid minutes of powered, Stop-supported clearance before ending the episode. Supply/read failures reset timing. Check both stations and continuing restrictions before advising normal use. Use the STATUS decision for both the warning heading and the advice. During a household STOP, keep local observations without suggesting limited use. At either Lag stage and on local recovery, name the station whose High Water warning still requires STOP. Before advising limited use for Lag, refresh a missing or stale partner report. Allow up to 30 seconds. Never delay STOP.

High Water episode evidence records the falling update as `[0,1]` and a renewed warning as `[1,1]`. Both prevent a second falling update. After reboot, a fresh High Water reading following `[0,1]` requires an immediate warning. Save the change on submission or accepted relay.

The compact protocol carries `lag_check` and phase `high_fell`. Lakeside’s continuous-run limit is 60 minutes to allow for the tested shared storage bound. The Lead-demand watch is separate.

## Measured Controller Requests and Recovery

The observer combines measured S1/S2 requests with outstanding demand and supply. Missing required readings invalidate the sample. The observer assumes a correctly set alternator and never reconstructs timer phase. At Lakeside, IR3 reports latched demand. Do not infer raw Lead or Stop or load an intrinsically safe circuit. Verify the fixed Sand Filter IN0–IN10 map on site.

A pump marked OFF alone imposes no water restriction. One RAM flag limits administrator setting hints per pumping-warning episode. A restart can repeat the hint. Lag alone never triggers it.

## Reassurance Between Lag and Stop

STATUS and High Water reminders share the gradual-use decision in `core/homeowner_status.py` and the wording in `core/sms_text.py`. Use Lakeside S2 and Sand Filter untimed IN5. Require fresh, powered observations at both participating stations with no other pending problem. Renewed demand, missing readings, lost power or another fault withdraws reassurance. Pass a complete snapshot with ages to reminders. Lag clearing sends no extra text and cannot replace the final all-clear.

A Lag warning stays open until Stop confirms recovery. If the restriction remains but the station no longer reports Lag, name the station with the open warning. Only fresh Lag evidence there supports saying the level is still high. When a pump warning ends, give the continuing water limit first. Describe slow pumping at the other station only with fresh sustained demand there. Recheck both stations before delivery.

## Compact Status and Phone Identity

Keep STATUS brief. Include station names, uncertainty, manual OFF records and at most one recent problem. Omit routine restart caveats, healthy ages and repeated run times. STATUS DETAILS and Health share activity data. Expand Health for Tank and Controller, both ages and cumulative per-pump readings. Show unavailable ages and flag ages above five seconds for septic readings or 45 seconds for diagnostics. Weekly advice stays separate.

The simulator uses one app row. Cell Phone Simulator shows the number between app icons and Settings. This Phone Number and its tooltip identify the subscription. Each message carries origin and time. Keep the reading position and selection during pointer use, scrolling or typing while new texts arrive. See docs/engineering/simulator-introduction.md for fonts and dimensions.

## Cellphone Wording Ownership

When a sentence needs revision, follow the decision to its original module and the wording to `core/sms_text.py`. Edit the complete shared sentence there. Keep decisions and delivery with their existing owners. See docs/engineering/cellphone-message-presentation.md. Run `python3 tools/preview_messages.py` for fictional examples and `python3 tools/check_message_ownership.py` for ownership checks. Review meaning separately.

`core/pumping_activity.py` counts automatic S1 and S2 requests with new matching current. At Lift Station both can count together with both motors. Leave ambiguous overlap unassigned. Sand Filter Lag alone does not count. Sum only continuously observed extra pumping time, splitting at local midnight. Use the first matching response date for the count. Reset day, month and year independently. A backward date suspends attribution until the stored date returns. Gaps and visits break continuity. Untimed Lag still owns warnings.

STATUS DETAILS separates current controller signals from physical float positions and
actual pump indications. An ACTIVE pumping cycle can include a normal pause;
Scheduled pumping signal ON means the request is on now. Lakeside Lag/S2 is one
row. Sand Filter retains separate untimed Lag and timed additional-pumping rows.
Do not infer a physical Lead position or precise remaining interval from these.

## Pump Response and Requested Diagnostics

The running inputs are isolated motor-current switches. A true sample establishes
threshold current only. It cannot establish rotation, delivery or contactor position.
The simulator exposes contactor commands separately from actual motor operation and delivered flow.
One RAM-only response/water mask retains a pump concern across timer pauses. Positive
response requires a supplied measured request; exclusive falling-water evidence requires
valid adjacent observations of the same current indication and an actual High Water, untimed Lag
or held-demand fall. A timed S1/S2 edge alone cannot qualify water-level recovery.
An unidentified missing response requires evidence from both available pump paths.
Gaps discard qualification, not the concern. Explicit OFF settings acknowledge an
unavailable path without claiming it repaired. Normal water may be reported while
a residual pump-service concern remains; normal pauses never generate repair notices.

Under the engine lock, the panel snapshot retains two response bits for the
current powered S1/S2 request. A changed request, loss of supply or observation
gap resets this evidence. It distinguishes a lost running indication from a
missed start in household texts. It never qualifies recovery. Use the same
household decision for a pump warning's heading and body, including after
a long run ends during the delay. Recheck the decision at each submission.
The relay verifies service-only advice against both stations. When one
condition ends, `clearance_advice` and `recovery_advice` distinguish the
remaining restriction, a household service call and a missing report.

For a missed start, a RAM flag on the concern permits one PUMP UPDATE after
the original warning has a submission or relay receipt. Every suspect pump
must have responded to a valid request. The engine lock protects admission
and the final check for each recipient. A gap discards the responses.
Restoring an open warning does not rearm the update. It has no separate
storage record and does not count as a reminder or recovery.

STATUS DETAILS uses the existing bounded status/ack transport and internal `sysinfo` selector. End the detailed report with the link result. Preserve source ages and show the last successful contact on timeout.
LOG reuses that selector, pending report requests, progress and source-rendered
text reply. `core/problem_details.py` retains up to 50 septic and 50 monitor
episodes per station in RAM. Each stores a problem identifier, first and latest
materially differing evidence, and timestamps including confirmed ending; active
signatures prevent an evicted unresolved episode from reappearing on every poll.
The SMS renderer derives schematic clues and plain report text from saved
evidence. Monitor records reuse qualified DAS acquisition, exhausted submission,
self-text, scheduled link-outage and storage events; no raw exceptions or
recipient data are saved. Render one of each by default with counts, optional category and one signed index, two inclusive range endpoints (clamp second to the available pool), or ALL. Administrator CLEAR retains active tracking; acknowledge each station independently. Startup and actual terminal software/queue/resource problems are recorded, not routine retries.
See `docs/engineering/inter-monitor-protocol.md`, Requested STATUS DETAILS and LOG.
Lakeside IN8 uses the same qualified automatic-supply rule as Sand Filter, with
independent IN7 alarm observations preserved and concurrent warnings covered.
Only the requester fetches the peer; responders render a local-only report. Keep the 30-second deadline; return local details and the named unavailable partner on timeout. Requests
and deadlines live in RAM and incoming processing never waits. No detailed peer cache
is kept. Routine snapshots retain current water, power and motor-current evidence, last observed
activity, quality/age, current/recent warnings, OFF flags and unexpected-message counts.
Detailed counters and monitor diagnostics are rendered locally only when requested.

## Panel Observation and Maintenance Watch

The shared observer compares controller inputs. The simulator’s actual float positions are unavailable to it. The three possible results are conflict, agreement with the sensing circuit powered, and unknown because power or supply conditions mask the reading. Unknown evidence cannot resolve an active concern. These rules still apply after retirement of the live-input page.

`PumpingWatch` separates a repeated one-motor streak from uncleared Lead demand. Under the engine lock, `evaluate_pumping` raises a nonrestricting advisory keyed by the idle pump. It uses the existing episode receipts and a separate queue key so that a water warning can still reach subscribers. An OFF declaration explains unequal starts. Automatic recovery otherwise requires a qualified drop on the idle motor’s path. Earlier submitted imbalance records identify the running motor and are converted on load. Sand Filter prepares the destination number for relay delivery and omits it on direct fallback.

Under the engine lock, `CyclingWatch` observes the same off-to-on edges as the start meters. Two bounded queues hold only monotonic timestamps in RAM. A submitted warning retains a code for each pump in the existing episode record. Changes to these codes update the evidence without resending the notice. Gaps, visits and restarts require fresh observations for recovery. See Frequent Pump Starts in `docs/requirements/requirements.md`.

`StopAnchoredWatch` in `core/pumping_watch.py` accumulates the time each motor draws current across one supplied Lead-latch rise to qualified Stop release. The maintenance requirement favors confidence over early detection: at least eight consecutive qualified same-finisher drawdowns spanning a week, including at least three individually long drawdowns. An opposite finisher or unqualified episode resets suspicion. Automatic recovery requires two efficient drawdowns with credible contribution by the named pump, inferred from the partner's limited operating time. Gaps and mode changes discard qualification, restart begins evidence over, and OFF acknowledges maintenance rather than proving repair. Only a bounded suspicion streak and fixed recovery counts are retained in RAM. Advisory keys remain excluded from water-use restriction and repeated reminders.

Simulator-only SMS-part delay uses a bounded 1,000-part RAM queue and the simulated clock. Each direction has Delay (0–45 simulator seconds), a Corrupt toggle and one % Messages slider (0–100%, default 100%). Delay and corruption make separate random selections for each SMS part. Blocking overrides delivery. A full simulator startup restores both directions unblocked, corruption OFF and delay zero, and discards delayed parts; rebooting one monitor preserves these test faults. Accepted parts can arrive out of order; late cancellation cannot retract them. The existing simulator service loop/HTTP thread pumps deliveries; installed transport and sender scheduling are unchanged. Pair reset/close discard in-flight parts.

## Full Float Tree and Weekly Service Notes

Use `core/panel_inputs.py` to interpret float signals. Preserve unknown positions in the ordered readings. Neither panel exposes raw Lead, and Lakeside does not expose raw Stop. Lakeside Lag requires permission and a Stop sensing return. At Sand Filter, Stop needs upstream permission and Lag needs Stop supply. Keep the five-float diagram off visitor pages and live wiring tests off service pages. Simulator tooltips belong in the phone-row context option, outside the monitor pages.

Check independently available pairs even if another supply is missing. High Water against Redundant Off at both panels, and High Water against supplied Stop at Sand Filter, add coverage without pickoffs. Partial agreement cannot clear an unresolved conflict. No new grace period, stored history or timer is needed.

The common status renderer retains nonrestricting maintenance and counter-storage concerns in brief weekly updates. Water-use advice remains separate. Reuse the outstanding-condition wording for requested STATUS and weekly notes, with configured station names. Preparing a queued reply rereads current alarms; no new flags, polling or recovery rules are added.

The simulator's float tree shows actual physical contacts and manual holds. Its control-panel view uses circuit outputs, relay/timer state and contactor-fed meters, never a second computation from raw floats or water level. The installed observer receives designated pickoffs only. Silence is always pressable: inactive presses do nothing and cannot pre-silence a future alarm.

## Installation Names and Controller Roles

Guided setup saves the station and text number before asking about an existing monitor. The first installation creates a subscribed administrator. A new partner inherits the operating station’s site and subscribers. A restart preserves pending enrollment. On completion, monitoring begins if the runtime prerequisites are met. Keep physical acceptance evidence separately. Set reset polarity only after qualifying the installed timer.

Set only `site_name` for the location. A blank site omits the prefix. Configuration derives the local and remote display names from the controller roles, including when loading legacy settings. Paired reports use Septic System. The source adds the site and heading once before relay.

Keep the internal `lakeside`/`sand_filter` identifiers stable. They identify controller and primary/secondary behavior, not property names. Do not repair site-specific prose through name substitutions; assemble variable identities in the shared formatter. The Sun Chelan Shores simulator, example configuration, site model and notebook attribution remain intentionally site-specific. Matching controllers at another installation still requires verification of wiring, timing and warning assumptions.

## Subscriber Presentation and Welcome

LIST starts with the weekly marker legend and lists each subscriber once. Group administrators last. Omit numbers from public views. Keep number-based authorization and private records. Name normalization is in
`core/subscriptions.py`; command syntax and courtesy-reply classification are in
`core/sms_commands.py`; all cellphone wording remains in `core/sms_text.py`. Preserve legacy name
spelling during decode and compare names case-insensitively. A successful genuinely
new enrollment queues a direct brief summary using the weekly formatter and the
existing 30-second fresh-reading request. It is not a broadcast or a new schedule;
renames/repeats do not create one. A removed subscription cancels its pending welcome.
Weekly scheduling uses the configured station timezone, Wednesday 10 AM; simulator
quiet-time deadlines and offline analysis tools use the same hour.

## Network and Clock Commissioning Boundary

The intended external IP policy is deny-by-default except NTP to configured
servers; configure it in router firmware, not core. Allow NTP reply traffic and
resolve IPv4/IPv6 and DNS requirements explicitly. Firmware remote management and
WAN ping-restart checks must be disabled without disabling SMS PING. No application
code proves firewall configuration or physical Wi-Fi proximity. Python consumes OS
wall time and monotonic time; firmware owns NTP/cellular/RTC synchronization.
Hardware clock verification and the 72-hour runtime qualification remain open.
CGI already forwards to the monitor via a Unix socket, but each CGI invocation still
starts Python. Measure before introducing another web runtime or language.

## Reminder Suppression and Recovery

Households use their own channels to coordinate a response. A text cannot assign responsibility or change reminder timing. Validate legacy HANDLING data and ignore it.

STATUS and weekly replies lead with the action. Keep routine pump telemetry in STATUS DETAILS and problem evidence in LOG. STATUS CLEAR removes past notices and reviews eligible pump warnings locally. Preserve unresolved High Water and well signals, recovery timing and LOG. The web history control and meter reset cannot dismiss warnings.

The command gate and subscription permission check precede the engine lock. Engine.clear_status checks the latest powered sample, retires eligible episodes and marks LOG records before releasing that lock. PumpConcern keeps start and stop evidence separate from falling water. A reviewed idle-pump streak resets independently of Lead timing. A reviewed cycling episode needs ten minutes without starts on each affected motor and keeps its rolling counts. Discharge review requires normal level and no remaining pump trouble.

With one pump OFF, automatic relief requires a valid response and falling level on the available pump, then normal level. Recheck the named pump and household advice at submission, including at the relay. See tests/test_status_clear.py for the command, competing warnings, restart and delivery boundaries.

The engine records a powered Lakeside trip in the High Water condition in RAM. Keep an ended trip available to STATUS. Exclude it from later Lag recoveries when preparing and rechecking the message. Active or uncertain trip signals still apply. Conditional restart advice requires a known ended signal and a qualified High Water recovery. Recheck trip voltage, panel alarm, water level, other warnings and peer freshness before submission. The monitor never operates the breaker or infers that the well has restarted. Lakeside IN9 awaits field verification and native release configuration.

Non-critical reminders wait 22:00–07:00 in the configured zone. Initial warnings, recoveries and meaningful new warnings are not held. After three unchanged
successful reminders, suppress that body until its advice changes or a new episode
starts. Compute the signature before elapsed time. Time changes do
not reset it. Keep elapsed time fixed in a queued reminder so a retry can reuse the
encoded message. Recheck the current advice before sending. Urgent
high water (including uncertain readings) bypasses quiet hours and the cap.
A freshly observed falling high-water transition can use the non-urgent policy;
normal-use recovery still requires the existing five-minute qualification.
Lakeside High Water with freshly observed local trip voltage uses the same interval of four hours,
quiet hours and unchanged-body cap. When the evidence changes,
recalculate the deadline. A lost trip reading restores urgent reminders
immediately, even if the four hours have not elapsed. Never restore the shutoff
assumption from saved readings or share the suppression with Sand Filter.

## Named Monitor Faults and Manual Reboot

Scheduled partner checks run every two hours with three reply deadlines. A direct warning names both configured stations. One bounded self-text probe produces a single follow-up per outage. A returned token confirms only the local submission and receive-hook path. A failed send or missing return is inconclusive.

Keep the probe result in its own RAM reference so public tests cannot overwrite it. Notify the same audience directly on recovery without a duplicate relay. Queue validators cancel obsolete outage and probe messages and update recovery wording to reflect any readings still missing.

Panel-input failure, settings recovery and partner communication have separate wording and recovery claims in `core/sms_text.py`. Counter persistence is diagnostic and visible in information replies, without a separate homeowner alert. No observer, controller input, warning deadline or protocol schema changes are needed.

`core/manual_reboot.py` retains one five-minute RAM confirmation. REBOOT and confirmation require current SMS administrator permission. A single-use acknowledgment uses the existing sender and retry policy; expiry or revoked permission cancels a waiting acknowledgment. Only successful submission authorizes an orderly monitor shutdown followed by the target adapter’s full monitor reset. This is separate from bounded automatic recovery: manual reboot adds no durable reason, statistics or completion message. Failed submission never reboots. Simulator hosts restart only their corresponding monitor runtime and retain durable settings and checkpointed totals; they never reboot the computer. The native adapter pulses the qualified router output or invokes the bounded firmware `reboot` utility when unqualified. Physical reset acceptance remains open.

Simulator acquisition JSON files are mutable, ignored local state. Missing files are generated from `targets/simulator/simulate.py::default_record`, using the physical panel model and its default settings. Existing files, including intentional faults, are preserved. Both source/simulator archives explicitly generate clean inputs even when local files are missing. Paired startup continues to derive inputs from its configured model.

The proposed Omron timer switches DC power to the DAS and router (including built-in Wi-Fi) while the supply remains on. The independent firmware watchdog still restarts just the router. The input module’s documented watchdog/reset-status facilities are not proof of a CPU-reset command; see the hardware checklist.

## Shared Text and Web Status

For a text, a public portal request or a service overview, start in `core/homeowner_status.py`. One assessment selects observations, request outcomes by source and water-use advice. Then `core/sms_text.py` renders the report and headline. Preserve the text behavior as the baseline. Ask the owner before changing that behavior or duplicating logic to preserve it.

Opening the web page, selecting System Status or choosing Refresh starts one bounded request or joins the one in progress. Background polls rerender current observations without another partner exchange. One RAM web slot shares the existing request registry and transfer; it never becomes an SMS recipient or weekly broadcast. The same 30-second deadline, urgent override and missing-partner policy apply. Service Overview no longer reads a saved status file. Its warning banner uses the assessment headline. Health shows local diagnostics. A STATUS DETAILS text can request both monitors.

Record the wiring checks in the hardware acceptance record. Local setup tracks identity and enrollment independently of transient link verification or list synchronization. The separate relationship display uses the running pairing owner; offline state reports relationship status unavailable, and required prerequisite failures are taken from the existing preflight report. Pending or damaged relationships require service attention. Public partner checks appear only for configured partners. A scheduled visit pauses septic monitoring while live diagnostics remain available.

Guide downloads use an allowlist of PDF routes and attachment disposition. Source checkouts prefer approved published PDFs. Installed packages use the copies they ship. The public listener exposes no settings or credentials through these routes. The public header shows the local text number or its unconfigured state, then the configured partner’s name and number. Public subscriber rows and local Health omit numbers at the source. Cellular Test groups public partner and loopback checks. Subscriber numbers and Text a Subscriber require Service Sign-In. The server limits tests to current subscribers. No downloadable monitor backup or restore operation remains.

Native Service Sign-In remains vendor authentication plus the configured `REMOTE_USER` allowlist and CSRF checks. A read-only, exact-origin protected CGI probe reports only whether service identity is accepted; no monitor password store is added. Browser TLS/auth/CORS restrictions can prevent quiet verification. Treat that outcome as unknown and check access when entering a protected page. Return to Monitor navigates to the same router's public portal without logging out. The vendor's own pages are not rewritten.

The simulator uses station-port cookies and at most 16 RAM sessions, invalidated by monitor engine replacement/reboot and expiring after 30 real minutes. Explicit practice sign-in uses no actual credentials. Its protected browser endpoint is separate from local desktop instrumentation APIs. This is a navigation/session model, not evidence of the modem's authentication scheme, timeout, certificate behavior or iPhone session retention. Verify these during hardware acceptance.

## Subscriber Presentation and Float Record Sources

The public web Subscriber List and SMS LIST share `sms_text.subscriber_list`. A browser cannot identify a texting phone, so the web report omits requester identity. Keep membership, name checks and preferences in subscriptions. Avoid a second formatter for the browser. Private number management and the simulator phone picker retain their selection controls. The web dialog for granting and revoking roles includes Cancel. The server enforces role checks and the last-administrator warning.

The web link check shares one active `web` probe across browser requests. Repeated requests leave its queued transfer untouched; completion permits an immediate new check. There is no additional cooldown. This does not change SMS PING replacement behavior, protocol retries or scheduled checks.

The one-page trade sheets distinguish physical routing from connected terminals. `tools/build_float_records.py` reads wire markings, connections and parts from KiCad. See docs/engineering/service-drawings/float-records/records.json for presentation and docs/engineering/lakeside-float-wiring.md for the ten leads and internal jumpers. Verify field markings separately. Build receipts check sources, drawings and parts. Keep each sheet usable without older notebooks. The clock in PDF examples uses docs/images/symbols/updates.svg.
