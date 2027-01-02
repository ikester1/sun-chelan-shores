# Architecture

One shared Python implementation observes one controller per station. Stations may
operate independently or exchange information by SMS. Neither the engine nor its
adapters operate or inhibit pumps. Approved behavior is in
[requirements](requirements/requirements.md); installed/proposed wiring is in the
[hardware register](../hardware/README.md).

## Code Ownership

| Responsibility | Owner |
| --- | --- |
| Common runtime assembly and observation sequence | [runtime_session.py](../core/runtime_session.py) |
| Service polling, acquisition deadlines and worker lifecycle | [monitor_service.py](../core/monitor_service.py) |
| Read-only acquisition and validation | [panel_input_reader.py](../core/panel_input_reader.py), [modbus.py](../core/modbus.py), [panel_inputs.py](../core/panel_inputs.py) |
| Controller interpretations | [panel_logic.py](../core/panel_logic.py), [sand_filter_logic.py](../core/sand_filter_logic.py) |
| Observation/rule coordination, meters and notices | [monitoring_engine.py](../core/monitoring_engine.py), [pumping_watch.py](../core/pumping_watch.py), [alert_episodes.py](../core/alert_episodes.py) |
| Human SMS wording, report assembly and interval formatting | [sms_text.py](../core/sms_text.py), [intervals.py](../core/intervals.py) |
| Shared current-status assessment | [homeowner_status.py](../core/homeowner_status.py) |
| SMS commands, bounded queues and diagnostic collection | [sms_commands.py](../core/sms_commands.py), [sms_queues.py](../core/sms_queues.py), [system_information.py](../core/system_information.py) |
| Paired status, subscription replication and relays | [station_link.py](../core/station_link.py), [inter_monitor_protocol.py](../core/inter_monitor_protocol.py) |
| Protected enrollment/removal and pair authentication | [monitor_setup.py](../core/monitor_setup.py), [pairing.py](../core/pairing.py) |
| Service actions, local pages and lifecycle | [service_requests.py](../core/service_requests.py), [administration.py](../core/administration.py), [web/administration.html](../core/web/administration.html), [service_control.py](../core/service_control.py) |
| Prerequisite checks and isolated unit-test launch | [diagnostics.py](../core/diagnostics.py) |
| Adapter validation/selection | [target_protocol.py](../core/target_protocol.py), [target_selection.py](../core/target_selection.py) |
| Advantech ICR-3241W commands, SMS hook and CGI | [native adapter](../targets/advantech/adapter.py), [native target](../targets/advantech/README.md) |
| Virtual physics/clocks, host integration and browser views | [simulator adapter](../targets/simulator/adapter.py), [simulator](engineering/virtual-physical-system.md), [Windows host](../targets/simulator/windows/README.md) |

Core asks declared capabilities/hooks rather than importing simulator mechanisms.
Release bindings and prerequisites live in each target’s bindings.py; structural port contracts are in [interfaces.pyi](../core/interfaces.pyi). A package includes shared runtime core and one target. Code-sharing counts describe source
ownership, not proof of hardware equivalence.

## Runtime Ownership and Synchronization

The native service uses independent acquisition, SMS, communications, diagnostics
and storage workers. The paired simulator invokes the same runtime session and
domain decisions under the pair clock lock. The [simulator scheduler](../targets/simulator/scheduler.py)
uses a seed, elapsed virtual time and round number to shuffle work at the same
instant. Each poll round can interleave the two observations, one incoming
message per station, communication deadlines and one send per station.
Subsequent rounds process replies and newly eligible work before time advances.
The core still owns incoming FIFO order, outgoing priority and retry deadlines.
A send already in progress runs to completion.

The scheduler queries operation owners before skipping unchanged physical time.
Repeated pauses and skipped idle polls cannot shift the order at a later instant.
The endurance harnesses use the same ordering function for their own tasks.
See [replaying simulated work](development.md#replaying-simulated-work).
The standalone simulator child and isolated threaded tests exercise the real
service. Virtual scheduling cannot establish native thread safety or I/O latency.
The standalone host, direct service, paired simulator and workstation fixture share the
[bounded HTTP server](../targets/simulator/http_server.py): at most sixteen
handlers, five seconds of socket inactivity and thirty seconds per accepted
connection. The existing serving loop interrupts expired connections, including
trickled requests, and shutdown interrupts partial reads. Application work retains
its admission slot until its handler exits; closing a socket does not cancel an
executing command. [Focused socket tests](../tests/test_simulator_http.py) exercise
these boundaries on private ports.

The router's [local Wi-Fi listener](../targets/advantech/local_wifi.py) serves one
visitor at a time. Requests have a two-second idle limit and ten seconds to
complete the headers. Shutdown interrupts the active connection. A
[threaded process test](../tests/test_threading_stop.py) stops the service
while a visitor has sent only part of a request.

The [process contract](../core/service_lifecycle.py) defines monitor exits,
health markers and restart backoff. A stalled exit requests a budget check.
An incomplete shutdown alone never requests a modem reboot. A paired station
uses its virtual clock to schedule planned checks. All supervisors recheck
eligibility around the same [durable reservation](../core/service_control.py).
The [adapter checks](../tools/check_interfaces.py) verify readers, clocks,
storage, SMS transports, device observations and reset calls against the
[shared interfaces](../core/interfaces.pyi) during development.

The standalone host takes its installation lock before resetting link faults or
creating inputs. It checks the child heartbeat independently of administrative
requests. A failed request lets the cached view age without masking or causing
a child stall. Power changes take the power lock first. After waiting for the
child to exit, the host clears cached readings and events under the state lock.

Native acquisition and the standalone diagnostic share one RTU call. The
[Advantech adapter](../targets/advantech/README.md#serial-port-and-firmware-commands)
holds a RAM port claim from before open through close, in addition to the
reader's device lock. A competing claim produces an unknown DAS observation
through the existing failure path. The installation lease still governs
offline access. The simulator claims no physical device.

- Under the engine lock, `Engine._interrupt_observers` discards evidence that
  requires continuous readings. A plumber visit, failed reading and late poll
  share this reset. Keep timing, active alarms and partial activity handling in
  their individual paths. A missing reading cannot establish recovery.
- The reader publishes the raw sample, its result and last-good time together
  under the engine lock. Service hardware reads capture that sample once.
  Evaluated status can differ during setup or a plumber visit.
- The engine lock owns short state transitions, including event identifiers and
  bounded history. Never hold it across blocking disk, modem, or process I/O.
  Capture facts under the lock, release it for I/O, and recheck current state
  before completing a transition. Queue state has its own condition; engine
  state precedes queue state when both are needed. Never call a blocking
  operation or acquire a higher-level configuration/pairing lock under the engine lock.
  One engine owns observation, pause and recovery. Recovery text is prepared before queue
  commitment. The sender rechecks the source claim and its freshness under the
  state lock before committing the attempt. After a handoff, Lift Station
  repeats the [claim check](engineering/inter-monitor-protocol.md#notification-delivery)
  at every household attempt. STATUS, weekly and welcome messages
  repeat the advice and eligibility check there. Rendering and transport stay
  outside this final check.
- The incoming worker stamps ordinary commands with the current in-memory
  installation identity before enqueueing. Retirement and reactivation replace
  that identity. Retirement waits for an executing command before erasure.
  Acquire the service or pairing lock when required, then the command lock,
  then the engine lock for short state changes. Never wait for a command or
  perform a durable write under the engine lock. Queue closure remains independent
  of the installation lookup. Service subscription and administrator changes
  share the same command lock and installation check. Browser visit edits
  use that gate and the visit writer without acquiring the control lock.
  PUMP takes the control lock before the gate. Self-tests and protocol frames keep their own
  validation and maintenance paths.
- Guided setup uses the same service and pairing locks, then the installation
  command lock. First registration commits one subscriber with administrator
  permission under the subscription transaction before clearing pending setup
  in configuration. A failed final write can retry the same person without
  duplicating the subscription. An existing list cannot be replaced by this path.
  Pairing clears the flag when installing the incoming site. The visitor page
  reads only the setup indication. No new worker or periodic write is needed.
- Configuration transactions serialize complete read–modify–validate–commit
  sequences across threads and processes, outside the engine lock. The existing
  record locks protect individual copies; the transaction also protects the
  separate anchor. Publish only live-editable settings to the current engine.
  Acquisition and restart-required settings stay fixed until restart.
  Installed hook, status and STOP routing use the release-owned RAM binding.
  Custom service commands must establish a consistent private binding. Web
  authentication and start checks refuse a busy settings transaction. Active
  supervision also uses nonblocking settings reads when considering a reset.
- Partner activation retires previous operational queue records and pending
  correlations as one engine-lock transition. Preserve the management exchange
  and independent local notifications. An already committed transport call
  cannot be recalled. Generation identity is volatile, not a wire field.
- Reports capture a sequence and state together. A separate report lock
  prevents older captures overwriting newer successful publications. Event
  history and publication sequences are RAM-only.
- Direct offline acquisition requires the same installation lease as the
  monitor. A delayed IPC response does not establish that ownership is free.
  Close incoming SMS admission and finish accepted commands during the shutdown
  budget. Retain resource ownership until workers quiesce or the process ends.
  See [Progress and Recovery](engineering/stall-safeguards.md).
- The simulator binds each browser operation to a single runtime. An admitted
  old-runtime operation cannot silently follow a replacement; a power cut is
  still abrupt, and no replacement starts until admitted work has finished.
- Operational SMS diagnostics come from the queue, not the virtual handset
  transcript. Counts describe this software session and successful submission,
  not delivery to a phone.

When changing an owner, verify its synchronization and failure behavior with
controlled interleavings as well as the deterministic domain tests. Do not add a
worker, a persistent journal, or native simulation state to solve a presentation
problem.

## Observations and Time

Both panel profiles require measured S1/S2 plus controller demand/supply evidence.
The observer does not reconstruct timer epochs or synthesize independent Lakeside
Lead/Stop states. The two pump-running bits reflect motor current above the switch threshold.
They cannot establish rotation, contactor position or flow.
The observer follows the documented timed duplex control design; a different
controller design requires review.
One acquisition per poll supplies validated readings. During a plumber visit
keep the diagnostic and communications paths running. Suspend normal septic
observation and break continuity across the gap. Preserve existing restrictions.
No substituted readings, private test history or additional engine are needed.

See [panel sensing](engineering/panel-sensing-capability-review.md),
[input semantics](engineering/panel-sequence.md) and [panel review](engineering/panel-fidelity-review.md).

Common engine/watches own water recovery, response qualification and warning
episodes. Gaps cannot contribute unseen recovery time; normal water and unresolved
pump-service concerns remain distinct. The physical simulator controls independent
panels/tanks and supplies only designated pickoffs to the monitor. Simulator clocks
never replace real I/O/supervision deadlines. See [clocks.py](../core/clocks.py) and
the [simulation contract](engineering/simulator-introduction.md).

Local input age uses the operational monotonic time of the last successful
observation, not its calendar timestamp. Wall time remains available for event
dates and conservative peer transit checks.

### Trace One Reading

Start at [RuntimeSession.observe](../core/runtime_session.py).
[Control.process_reading](../core/administration.py) records the reader result
for diagnostics and checks whether monitoring may proceed. Follow
[Engine.step](../core/monitoring_engine.py) for the alarm and meter decisions.

1. Check the visit schedule under the engine lock. During a visit, report
   inspection status and skip the reading. Otherwise, validate the inputs
   outside the lock. Recheck for retirement when taking the lock again.
2. Under the same lock, `_accept_reading` gives each valid poll to
   [InputConfirmation](../core/panel_inputs.py). `CONFIRMATION_READINGS`
   owns the count for both stations and both stages. Keep the current candidate, bounded
   count and last confirmed value per channel in RAM only. A failed read,
   stall or suspension discards the evidence. Give no credit for missing time.
3. Follow `_evaluate_sample` in order. High Water takes priority. Use
   [PumpSignals](../core/panel_logic.py) to compare the two motor currents
   with the previous complete poll. An initial reading can show a running
   pump without an observed start. The meters, calendar and pump response
   check use the same edges. Each consumer decides what the evidence earns.
   Keep the previous inputs until all checks have finished.
4. [ConditionFilters.observe](../core/panel_inputs.py) advances each
   [panel combination](requirements/requirements.md#panel-alarm-qualification)
   once per confirmed poll. A timed check keeps its first observation time.
   A counted check keeps bounded counts per match, so a different float
   pair cannot complete a pending conflict. A match can be present before it
   qualifies. Only the polling thread advances these checks.
   - `pending_rules` holds panel checks. STATUS copies their names. Changing
     a pump setting discards these checks, including automatic supply recovery.
   - `water_levels` times relief below Lag and full clearance separately.
     Both extra pumping stages use one elapsed Lag interval. Follow
     `lag_input` in [panel_inputs.py](../core/panel_inputs.py) for the
     station mapping. Sand Filter can still have Lag demand during an S2
     delay. Confirmed water evidence survives a switch edit. An observation
     gap clears both groups. Established alarms keep their own recovery rules.
5. `_schedule_reports` handles reminders and scheduled updates even after a
   failed read. The decision block releases the lock before `homeowner.poll`
   checks pending status requests. The report writer copies the result
   under the lock and releases it before writing the file.

For example, follow Lakeside IN0 from `Control.acquisition` to
`_check_water_and_panel_alarm`. The service view shows the first high reading.
The [raw poll tests](../tests/test_input_confirmation.py) check that the next
high reading raises STOP even if the motor input changed in between. The
[fixture test](../bench-fixture/tests/test_workstation.py) drives real decoder
words. Policy tests using [SettledEngine](../tests/observations.py) describe
already stable signals at the decision time. Neither target uses that test helper.

For a combination, trace Sand Filter IN2 and IN1 into `evaluate_panel`.
Control power with a dry Redundant Off input starts the low-level check.
The next such observation raises the alarm. See `test_sand_filter_alarm_confirmation`
in the fixture test for a brief overlap and a sustained fault. The raw
poll tests also run STATUS during a blocked report write.

For a pump handover during one continuous S1 call, follow
`test_current_handover_is_one_start_and_one_stop` in the raw poll tests.
On the confirming poll, `_observe_pumps` ends one run and counts the
other motor's start. [PumpingActivity](../core/pumping_activity.py) still
counts one call. [PumpConcern](../core/pumping_watch.py) credits a start
toward recovery only when that response fits the powered request.
`PumpingWatch` tracks its own alternation streak because switch edits reset
that watch and resetting the meters leaves it running. See
`test_meter_reset_preserves_alternation_history` and
`test_switch_change_restarts_only_panel_checks` for the separate boundaries.

The [monitor tests](../tests/test_monitor.py) exercise the cutoff for late
polls and pause validation and reporting on a worker thread. The
[recovery tests](../tests/test_normal_level_recovery.py) show how water and
pump checks share one normal-level decision.

### Plumber Visit Lifecycle

[Visits](../core/visits.py) uses America/Los_Angeles civil times for one scheduled
visit. Each station observes its own clock, including at boot. Deadlines also
bound accelerated simulation. Save a revision, date (empty for cancellation)
and local announcement stage in redundant copies beside the subscriber store.
The writer serializes commands and worker changes outside the engine lock.
Operational status exchanges stage newer revisions. The communications worker
persists them before echo and periodically reconciles any mismatch. Only matching
versions establish confirmation. A pending reply reports uncertainty after ten
seconds and can follow up on confirmation. Lift Station announces for a pair.

Both stations pause septic processing from 5 AM to 8 PM. A cancellation can
end the pause early. Fresh samples establish actual conditions and restart
recovery qualification. Power is controlled by each monitor's supply breaker.
Physical acceptance is documented [separately](engineering/hardware-bring-up.md).


### Warning History

For [STATUS CLEAR](requirements/requirements.md#administrator-review-of-pump-warnings),
follow `Engine.clear_status` to [StationLink.request_status_clear](../core/station_link.py).
The receiving monitor saves its own result with the pending report. Its partner
handles [the request](engineering/inter-monitor-protocol.md#system-wide-status-clear)
in `_receive_status_clear` and caches its reply for duplicates. A timeout returns
the saved result without repeating the review. See [paired review tests](../tests/test_status_clear.py).

On each monitor the installation command lock and subscriber transaction
protect the administrator check. Under the engine lock, `Engine.review_status`
checks one fresh local sample, retires reviewed episodes,
invalidates old submission receipts and marks the existing LOG entries.
The normal persistence worker saves episode changes. Water-use permission
uses the same source and relay checks as automatic recovery. History-only
web and meter operations never enter the review path.

The [notification design](engineering/household-notification-assessment.md)
separates what the readings justify, when a change is due and whether the
warning went out. The observing engine measures continuous clearance of
High Water and Lag alongside full recovery. Only the observer can supply
that evidence to its partner. [Homeowner status](../core/homeowner_status.py)
checks the combined advice when preparing a text and again before submission.

Follow IN0 returning on the poll when a recovery text is due.
`Engine.clearance_pending` compares the latest poll with the confirmed
clearance under the engine lock. The confirmed inputs still own both
five-minute intervals. The report copy withholds relief or marks the
all-clear pending. The household deadline stays due. If the sender already
prepared the text, its final guard can raise `DeferSubmission` under the same
lock. [Outgoing](../core/sms_queues.py) keeps that recipient in the existing
queue without an attempt or a new expiry. A confirmed return supersedes
the recovery. See [PendingWaterReturn and PendingRelay](../tests/test_high_water_return.py)
for the thread and relay checks and the [fixture trials](../bench-fixture/experiments/README.md#recovery-at-the-text-deadline)
for both input maps.

[HouseholdNotifications](../core/household_notifications.py) holds alarm names
and elapsed-time deadlines under the engine lock. It runs once per poll after
diagnosis. The source decides what is still relevant before rendering a
message for the existing local queue or partner handoff. Under the engine
lock the sender records the first successful local submission on the batch.
If a warning ends during a modem call, the recovery waits for its result.
Any success permits one subscriber follow-up. The final batch callback or
acknowledged handoff still establishes the checkpoint receipt. Queue
admission alone cannot establish a reported power failure.
Pending decisions live only in memory and add no worker or persistent file.
See [notification timing](requirements/requirements.md#household-notification-timing)
and the [delivery checks](../tests/test_household_notifications.py).

High-water stop instructions are immediate. Retain latest high-water timestamp and observed
duration in bounded RAM until a new event, restart or STATUS CLEAR; a startup-active
event is first observed and its duration is a lower bound. Gaps freeze measurement;
report only the longest known continuous segment as a lower bound with interruption
noted. A condition-ended message describes only that warning. See the
[warning requirements](requirements/requirements.md#water-level-warnings-and-recovery)
and [monitor tests](../tests/test_monitor.py).

## Messaging and Participation

Native pduSMS receives whole human messages; its successful result means submitted,
not delivered. The native firmware hook owns inbound SMS. Simulation and guide
fixtures apply the shared [six-word transformation](../core/sms_receive.py).
Core owns queueing, parsing, inter-monitor fragmentation, validation and recovery.
The incoming queue holds at most 100 requests. The [outgoing queue](../core/sms_queues.py)
defaults to 1,000 recipients including the active send, with 100 reserved for high
water; one entry per recipient shares message text. Priority is high water, other
warnings, replies, service messages, routine status, then tests. One outgoing
worker submits complete messages; a vendor invocation may span carrier segments.
Whole-message retry has 30/120/600-second backoff and two-hour expiry, not
vendor-internal resumption. Failure diagnostics remain visible without blocking
polling. See [native SMS integration](engineering/advantech-sms-integration.md)
for the submission and receive boundary, including permissions.

Check that the full batch can fit before evicting unrelated work. Superseded
notices remain invalid even if the replacement cannot fit. A weekly opt-out
removes only that recipient from the remaining sends and retries. Other
broadcasts keep the audience selected at admission, including administrator
notices. A queued notice confers no command privileges.

A saved-settings restoration belongs to a single repair. A later fault
invalidates both the text and its pending receipt. For the separate well
shutoff notice, a lost reading before any successful submission permits
another attempt when the asserted signal is valid again. Partial success
covers the assertion. Only a valid inactive reading rearms the signal.
Ordinary transport failures retain the bounded retry schedule.

A separately supervised communication-progress worker advances partner and request deadlines without waiting for modem I/O. The
existing checkpoint worker also flushes routine dirty notification records; the
receive worker retains the durable-before-notice ordering of failure reports.
The paired simulator calls the same progress routine from its virtual scheduler.

Lift Station owns the paired subscription list; independent monitors manage their
local lists. Sand Filter holds direct delivery in the bounded event transfer until
Lift Station accepts, refuses or misses the 60-second deadline. The engine lock
serializes fallback, acceptance and queue admission. TEXTS OFF uses the human
command gate to write a station-local marker beside the subscription file before
publishing under the engine lock. A generation check prevents old automatic sends
surviving an OFF/ON cycle. Source evidence, audience, ordering and queue validators
stay with their operational owners; received relays are never relayed again.
Commands reply to their requester. Each source alone qualifies recovery.
For command syntax and authorization see the [subscriber requirements](requirements/requirements.md#subscriber-commands)
and editable [Septic Monitor Guide](sources/notebook/monitor.txt). Whole-message courtesy
replies do not alter warnings or confirmations, and STOP is an undocumented bare
self-UNSUBSCRIBE alias. Administrator permission/removal requests use an expiring
five-minute confirmation with current identity and role rechecks. Last-administrator
loss requires the existing site-visit warning and confirmation. Durable removal
does not depend on the removed phone receiving its notice.

The [protocol reference](engineering/inter-monitor-protocol.md) owns framing,
HMAC authentication for new keyed pairings, bounds and legacy-unkeyed behavior.
[Pairing lifecycle](engineering/pairing-lifecycle.md) owns enrollment/removal,
replication and recovery. After a confirmed partner change, pending old-partner
operational transfers and their unsent frames are dropped, PING runs finish as interrupted, and a fresh check is scheduled.

### Trace a Partner Message

Start at `Engine.receive_sms` in [the engine](../core/monitoring_engine.py).
[StationLink.receive](../core/station_link.py) returns true when it consumes a
protocol message. That includes an incomplete or rejected packet. Only false
lets the engine try a human command.

1. `_read_frame` checks one part. Under the engine lock, `_collect_part` groups
   parts by sender and transfer ID. It removes the complete transfer and records
   the current pairing generation, a counter that changes when a pairing ends.
2. The [codec](../core/inter_monitor_protocol.py) decodes the message and calls
   the setup verifier outside the engine lock. Setup and
   [pairing](engineering/pairing-lifecycle.md#trace-a-pairing-transaction)
   handle their own messages before ordinary partner traffic is allowed.
3. `_dispatch_partner` checks the sender and generation through
   `_admit_partner_request`. For a retry, look in `completed`. A saved reply is
   sent again without repeating the action. A value of `None` means a notice
   is still being handled, so the duplicate needs no action.
4. For a list, `_install_replica` holds the pairing lock while writing. For
   `LOG CLEAR`, `_receive_exchange` checks permission before taking the engine
   lock. For `STATUS CLEAR`, follow the [warning review](#warning-history).
   These paths recheck the relationship under the engine lock before
   replying. `_handle_ack` matches replies to pending requests.
5. For a notice, `_receive_event` checks the order and `_queue_relay` supplies
   a check that runs at each send attempt. A delivery failure report takes a
   separate path. The engine lock is released for storage and the source is
   checked again before acknowledgment.

#### Follow a Lost Acknowledgment

Run `test_corrupt_ack_then_retry_recovers_without_duplicate_notification`
in the [station link tests](../tests/test_station_link.py). Follow the original
request ID across both stations.

1. Station B sends a notice. Station A queues the household text and saves its
   acknowledgment in `completed` under the request ID. The test damages the
   acknowledgment on its way back, so B still has the request in `pending`.
2. At the retry deadline, B's `poll` cancels any queued copy and sends the same
   request ID again. A's `_admit_partner_request` finds the saved reply and
   sends it again without queuing another household text.
3. The acknowledgment has its own transfer ID. B's `_handle_ack` uses the
   `reply` field to find and remove the original request. The test checks that
   B has no pending requests and A sent just one household notice.

Each station protects its own `pending` and `completed` with its engine lock.
The [outgoing queue](../core/sms_queues.py) protects queued texts with a
separate condition. `send_one` releases both before calling the transport.
The `paused_delivery` tests stop the receive worker at specific points to
check [lock ownership](#runtime-ownership-and-synchronization).

### Two-Way Communication Checks

Browser Check Text Messages and administrator SMS `TEST <name or number>` share a
bounded RAM state machine and outgoing queue. Both interfaces require an existing subscriber.
The browser also requires a service session. There is no initial queued SMS to the requester.
Successful prompt submission sends the requester “Test message sent to …” and
starts a five-minute reply wait; retries do not start it prematurely. The target
replies TEST and receives “TEST reply received. Two-way message test complete.”
The requester receives the result too, without duplicate acknowledgment for a
self-test. Final send failure or timeout is reported; timeout does not identify
which direction failed, and submission does not establish receipt.

At most 100 retained results/active checks, one active check per phone. Test
state resets on restart and runs below warnings through existing workers. A fast
reply while submission returns is retained and acknowledged when its outcome is
processed. Reply handling holds the communication-test lock, then the engine
lock across the outcome check and reply lookup. The sender publishes completion
under that same engine lock after modem I/O. No polling thread waits for a reply. Browser results include
SMS-started checks. See [communication tests](../tests/test_communication_tests.py).

## Configuration and Persistent State

Runtime configuration is JSON: [defaults](../core/defaults.json) merge with selected
target/site configuration through [configuration.py](../core/configuration.py).
Nominal panel timing is generated in [controller_timing.py](../core/controller_timing.py);
target templates contain only genuine deployment/profile overrides.
The built-in reader is called directly, with the active acquisition settings,
by the monitor service and the paired simulator. No interpreter or JSON pipe is
created per standard sample. A standalone JSON reader diagnostic remains available; explicit alternate reader
commands retain their bounded process interface. The [SMS command module](../core/sms_commands.py)
also offers an offline reply diagnostic, which sends no SMS.
The same release assignment applies until monitoring restarts.
The Linux supervisor holds its lease through child and descendant cleanup.
A parent-death signal binds the child to its launcher. The runtime lease
independently blocks replacement or a successful stop while still owned.
Only the supervisor refreshes the firmware timer. An explicit STOP can retry
a failed disarm once both leases are free. See
[progress and recovery](engineering/stall-safeguards.md) for the shared application, annual exercise, timed monitor reset and independent Advantech watchdog boundary.
Build-tool variables and supported commands belong to [Development](development.md).
Native CGI receives authentication/request environment from the vendor server;
these variables are not a separate installation-settings store.

| State | Format and boundary |
| --- | --- |
| Subscriptions, names, preferences and permissions | Bounded text list and integrity/recovery metadata managed by [subscriptions.py](../core/subscriptions.py) |
| Pairing/enrollment keys and relationship state | Bounded durable files managed by [pairing](../core/pairing.py) and [monitor setup](../core/monitor_setup.py) |
| Per-pump meters, panel alarm and [calendar pumping activity](../core/pumping_activity.py) | Two fixed, checksummed text [snapshots](../core/counter_snapshots.py), saving on the 12-hour deadline, even when idle; unchanged orderly-stop saves are skipped |
| Notification/reminder episodes | Existing bounded versioned [episode record](../core/alert_episodes.py); recovered readings never count as fresh |
| Station identity and settings | Installation JSON managed by [configuration](../core/configuration.py); acquisition assignment comes from the release |
| Reports, queues, recent problems and diagnostic/inspection rings | Bounded volatile state; no SQL database or persistent per-cycle/message journal |

The engine lock protects request attribution, period rollovers and live
activity. Copy the calendar with the other meters, then write under the counter
store lock outside the engine lock. A reset replaces the live calendar and
invalidates older copies awaiting admission. Version 6 stores a local date,
counting origin, coverage flag and three rows of regular starts, extra starts
and extra milliseconds. Read versions 1 through 5 without inferring historical
calendar counts. Keep per-request state and last observation times in RAM.
The same orderly save covers a confirmed administrator reboot.

Committed broadcast recipients are cached in RAM to avoid blocking on subscriber
storage. Management updates the snapshot only after durable save. External manual
edits require restart or explicit reload; prefer the running browser/SMS interfaces.
SMS administrator permission is `admin=on` in `subscriptions.txt`; old lines default
to no administrator permission. Do not keep a separate administrator list that
can outlive membership. Save changed configuration with durable text replacement.

Native installation data normally lives under `/var/data/septic-monitor`, apart
from `/opt/septic_monitor`. Volatile native reports require RAM storage. Unsaved
meter activity and queued messages may be lost on power failure.
[storage.py](../core/storage.py) selects native Linux or simulator-host primitives;
common formats/recovery remain shared. Windows uses private host data, locks and
flushed atomic replacements without weakening native filesystem checks.
See [Deployment](deployment.md) for paths, replacement and rollback holds.

## Stable Service Access

The fixed open SSID/local URL in [local_access.py](../core/local_access.py) owns
the universal sticker identity. It is independent of configured station/site names.
The built-in ICR-3241W Wi-Fi bridge and visitor listener need physical commissioning. Public
local access permits System Status, Health, names-only subscribers, guide downloads and bounded link tests.
Phone numbers, settings and pairing require Service
Sign-In through vendor HTTPS, its configured identities and CSRF checks.
SMS administrator flags do not grant installation access. The common administration
page provides actual status, settings, maintenance, scheduled visits, text tests
and service messages. Service requests report the actual local queue decision or
a pending handoff to Lift Station. Only a handset check establishes receipt.
The [setup status](../core/setup_status.py)
uses installation and runtime state, separately displaying the saved
relationship from its running owner. Offline service status uses the prerequisite
report and does not infer a standalone relationship from missing live state. Simulation serves it at
`/admin`; the native adapter uses the vendor server. Native CGI and hook IPC uses
private 0600 Unix sockets; standalone simulator children use the private IPC
bridge, while the paired simulator invokes administration in-process. Native
threading needs independent tests. CGI starts Python on each invocation.

SIM/account credentials and router firmware/network configuration are separate from monitor settings.
Simulation renders the common service pages but its practice session is not native
authentication. Intended cellular isolation, TLS behavior and actual exposure need
the [hardware checklist](engineering/hardware-bring-up.md).

### Trace a Service Command

Start with the action name sent by the [service page](../core/web/administration.html).
For example, follow `save_settings` to see when a new site name takes effect.

1. On the router, [service_requests.post](../core/service_requests.py) checks
   the request token and size. It handles service start, stop and restart
   itself. For a settings change, it asks the live monitor first. Follow the
   offline path only if the monitor is absent and the caller can take its lease.
2. On the live monitor, [Control.handle](../core/administration.py) separates
   visitor requests from service requests. The service overview (`state`)
   supplies a token. Other service actions must present it. Subscriber,
   administrator and plumber edits also check that the installation has not
   changed while waiting for the command lock.
3. `Control._dispatch` checks whether the action is allowed in the current
   service state. Find its exact name in `Control._ACTIONS` to locate the
   handler. The table selects code after the permission checks.
4. `_save_settings` takes the control lock and opens a configuration
   transaction. [configuration.save](../core/configuration.py) writes the
   validated settings before updating the live name under the engine lock.
   The handler reloads the saved copy for later repairs and releases both
   outer locks before publishing status.

The [administrator tests](../tests/test_administrator_permissions.py) pause
and fail a write to check what other threads can see. The
[visit tests](../tests/test_visit_concurrency.py) show why plumber edits use
the visit writer without taking the control lock.

### Trace a Simulator GET Request

Check the HTTP method in the browser's Network tab first. For example,
`GET /api/status` reads the latest snapshot. `POST /api/status` asks the
monitor for a fresh visitor status check.

Start at [`Handler.do_GET`](../targets/simulator/web_server.py). It separates
the path from the query string and checks guide requests, visitor and service
access, and requests that need a simulation file. For the remaining paths,
look in `_GET_ROUTES`, then [web_content.py](../targets/simulator/web_content.py)
for public pages and files. Finally, `_monitor_report` handles status, history
and downloads of event data. Unknown paths return 404.

To investigate an unexpected pump display, follow `/api/simulation` through
`_get_simulation` to `_simulation_snapshot`. When a monitor is off or absent,
`_display_record` can still show signals from the running physical simulation.
Loss of station power masks all inputs. The [simulator tests](../tests/test_simulator.py)
check that neither case changes the saved input file.

### Trace a Simulator POST Request

Start with the URL in the browser's Network tab. Find its path in
[`Handler._POST_ROUTES`](../targets/simulator/web_server.py). Each entry
gives the maximum request size in bytes and the method that handles it.
`do_POST` checks simulation mode, the local host and origin, then reads a
size-limited JSON object before calling that method.

For example, saving the virtual site sends `/api/virtual-system`.
`_post_virtual_system` holds the pair clock lock while it saves the settings
and reduces occupancy if the site now has fewer homes. A failed save skips
the occupancy change. The method releases the lock before replying.
The [simulator tests](../tests/test_simulator.py) pause the second step
to check the file and the lock.

For monitor settings, follow `/api/service` to `_post_admin`. It checks the
[practice session](../targets/simulator/service_access.py) for this station
and monitor. Configuring a new monitor renews the session for the replacement.
The desktop `/api/admin` path rejects `configure_new_monitor` and actions
starting with `monitor_`, even with a valid service cookie.

## Consistent Text and Web Evidence

Text STATUS, public web status and service Overview use
[HomeownerStatus](../core/homeowner_status.py). Under the engine lock,
`request` and `request_web` use the latest confirmed local snapshot.
Only a partner check can keep a request pending. `_peer_ready` checks for
a new partner report. `status_advice` checks both stations' reading ages,
availability and warnings. The sender checks the advice again before
each attempt. STATUS DETAILS requests diagnostics from the partner.

Trace a standalone request between two High Water polls in the
[input tests](../tests/test_input_confirmation.py). The request cannot advance
the filter. The [paired test](../tests/test_homeowner_experience.py) completes
the exchange without another local poll. The [delivery tests](../tests/test_status_delivery.py)
check that a new warning can cancel a queued healthy reply.

Static forms refresh on entry/request; visible live views poll existing results
without forcing a Modbus transaction. Hidden simulator apps suspend polling.
Unavailable signals remain unknown, not Off. Guides are PDF downloads.
Exact display/ownership contracts are in [cellphone presentation](engineering/cellphone-message-presentation.md)
and [local service access](engineering/local-service-access.md).

The optional `site_name` identifies the property. The controller roles determine
`system_name` and `partner.name`, including on load of older settings.
Internal station roles retain their routing/storage meanings; changing
a label does not change authorization. [software_version.py](../core/software_version.py)
and the separate simulator distribution record own version identity.
