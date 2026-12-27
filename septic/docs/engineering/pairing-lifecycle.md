# Pairing Lifecycle and Diagnostic Presentation

Use [Service Sign-In](local-service-access.md) to add or remove a monitor.
The [hardware checklist](hardware-bring-up.md) covers delivery, wiring,
firmware authorization, clock and temperature checks.

## One Monitor or a Pair

Panel profile remains independent of participation. A lakeside or sand-filter
profile operates locally without any configured sibling, including subscription
management. Merely selecting the profile does not require another installation.
### Add a monitor

The technician uses Service Sign-In on the incoming monitor, selects its panel role
and enters the running monitor’s phone number. A read-only readiness check can use
the same discovery path in the lab. The running monitor accepts a single-use
`MONITOR APPROVE <code>` text from one of its registered administrators.
The initial probe has 90 seconds. The approval window is 10 minutes
(see [monitor_setup.py](../../core/monitor_setup.py)). A `PAIR` text cannot
start, confirm or remove a pairing.
No subscriber data is shared before approval. A new pair uses a new random HMAC
key. Lift Station still owns the paired list when Sand Filter starts enrollment.
Lift Station sends the approving phone a connection confirmation followed by STATUS.

### Remove a monitor

After Service Sign-In on either monitor, select which unit to take out of service.
The survivor clears operational trust immediately. The selected unit durably
mutes itself, erases installation data, and sends a scoped authenticated
acknowledgment after erasure. An unreachable or unauthenticated reply leaves
remote removal unconfirmed. Cut monitor power locally if a malfunctioning
unit continues sending. The pump control panel remains in service.

Keep two checked copies of the current key. Repair one bad copy quietly.
When both copies or another critical installation record cannot be recovered,
notify administrators that the affected unit needs to be reinitialized and
added again. A submitted warning stays recorded across restarts while the same
storage incident is active. Use Remove Monitor, local erasure if unconfirmed, and Initial Setup.
Never load an old pairing key when reinstalling. Retain a bounded removal audit
without retaining subscriber data or a usable pairing key.

The human command, phone number and the checksummed SMS envelope establish the
agreed installation authority. The secret is sent over SMS during approved
enrollment. HMAC proves possession of that key on later exchanges. It does not
hide the text or protect against an observer who obtained the key at enrollment.
Existing legacy links require re-enrollment for authenticated remote erasure.

[monitor_setup.py](../../core/monitor_setup.py) handles enrollment and removal.
[pairing.py](../../core/pairing.py) manages transitions. [station_link.py](../../core/station_link.py)
handles framing, exchanges, retries, handoff and public PING. The existing
workers share a queue. Diagnostic writes never drive state changes.

The durable subscriptions.txt.pairing.json text file sits beside subscriptions,
outside installed code. Back it up with the phone list and .established marker.
It contains current/previous identity, a staged candidate list and any pending
activation intent. Whole-file durable replacement preserves a complete generation.
Pending human confirmation is RAM-only; prepared activation can resume after a
restart. No periodic flash writes are introduced by ordinary exchanges or diagnostic counters.
An unreadable pairing record leaves acquisition and local warnings running.
Report the fault and follow [validated repair and service confirmation](../requirements/requirements.md#expected-installation-and-subscriber-use-cases).
Only the older web command path uses `PAIR REMOVE`.
Management write failures are reported to the initiator and in STATUS DETAILS; they do
not stop input sampling or the shared SMS sender. Storage retries are bounded in
rate, and the management operation expires if storage remains unavailable.

One pending operation per monitor is serialized with a lock. A conflicting remote
operation is refused; neither can commit a competing change. Waiting stages have
deadlines and bounded retries. List staging is validated/durable before activation.
The initiating monitor retains its prior pairing until the candidate confirms
activation. Lost final replies trigger abort/rollback attempts and release the
management slot rather than blocking administration indefinitely. A candidate
keeps a bounded rollback record for that transaction. Requests/final replies are
idempotent across restart; old transaction messages cannot reconfigure a newer pair.

There is no atomic commit across two devices separated by an unreliable SMS path.
A power/network failure can prevent an abort or removal from reaching its peer.
Completion/failure messages must distinguish local state from a peer acknowledgment;
never infer remote removal solely from sending a message. In the legacy web
workflow, replacement keeps the previous identity and tries to detach the
former sibling. An unconfirmed detach
is explicitly reported. A reachable new candidate may briefly be active before
the primary receives final acknowledgment. It cannot inject operational readings
into the primary until that primary commits the relationship.

The older `pair_command` service path is restricted to relationships without
a key ID and units still in service. It uses a 30-minute ADD window and
expiring DISABLE/REMOVE confirmation. Only the initiator receives progress.
Successful changes notify the cooperating administrator and identify the
requester, result and reversal for the other administrators. Failure sends
no completion notice to the list. A local change with an unreachable peer
requires explicit follow-up at that peer. Lift Station coordinates ENABLE
even when Sand Filter requests it, so an old copy cannot take over.

### Trace a Pairing Transaction

Start at [station message reception](../architecture.md#trace-a-partner-message).
For a `pair_*` message, [Pairing.receive](../../core/pairing.py) holds the
pairing lock and handles storage errors. Follow `_receive` for offers, aborts,
resume requests, preparation and detach. These can arrive without a pending
operation. Guided offers go to `MonitorSetup.accept_offer`.

For later messages, follow `_receive_progress`. The transaction ID (`tx`)
identifies the whole pairing attempt. A repeated `pair_finish` or
`pair_apply_change` matching the saved `completed_tx` gets another reply
even after restart. Otherwise, the transaction and sender must match the
current operation. During replacement, `target` names the new sibling, but
`endpoint` switches to the old one for its detach acknowledgment.

| Local role in this operation | Where to follow the message |
| --- | --- |
| Initiator | `_advance_initiator` handles replies. For `ADD`, `_receive_confirmation` waits for a choice if both subscriber lists have entries. `_finish_initiator` switches partners after confirmation. |
| Responder | `_advance_responder` handles requests. `_stage_candidate_list` saves the chosen list before replying. `_finish_candidate` keeps the previous relationship for rollback. |

To trace a lost acknowledgment, start with `test_restart_after_staging` in
[the pairing tests](../../tests/test_pairing.py). The candidate restarts with
its saved list while the initiator still has a pending request. Follow the
retry through `poll` and back to `_receive_progress`. The staging write test
checks that polling can take the engine lock during storage.

## Service Settings Versus Communication

An enabled relationship performs ordinary exchanges, warnings and automatic
recovery. An intentionally disabled one does not send routine exchanges, list
updates or repeated link-failure notices. PING remains usable; its diagnostic
exchange does not publish shop readings as real remote septic status or enable
pairing. The first verified response while deliberately disabled produces one
administrator notice; ordinary traffic thereafter is quiet. Out-of-service and
removed states are displayed distinctly from enabled-but-unreachable conditions.

See [notification handoff](inter-monitor-protocol.md#notification-delivery)
for direct delivery during an outage. On the bench, physical switches feed
the real input module and monitoring logic. Use cooperating phones. For a
legacy pair, disable participation at both ends before bench work and follow
up on an unreachable peer. For current installations, use
[Remove a monitor](#remove-a-monitor). Verify actual wiring separately.
Initial Setup can reset both meter generations and past problems with
confirmation, preserving subscriptions, settings and active warnings.

## STATUS, STATUS DETAILS and PING

STATUS names each reported station with information age; disabled peers show no
operational readings, removed/unconfigured peers are omitted. STATUS DETAILS uses matching
monitor sections with name/age, phone, uptime, storage/RAM available, device-wide
SMS totals if supported, nonzero unrecognized counts and software version. The
report preserves source reading ages. One line states whether the partner replied.
A missing reply includes the last successful contact when known. Link diagnostics
identify the sender of invalid messages observed by the other monitor. Unavailable sibling data is never inferred to be zero.

Unrecognized SMS and invalid configured-peer packets/transfers are separate RAM
counters with latest-occurrence age; no buckets, persistent history or expiry.
They reset on monitor program restart. These count only traffic reaching this
software. Well-formed duplicates and ordinary response timeouts are not malformed
messages. Diagnostic I/O failures are not counted as malformed incoming traffic.
Whole-device sent/received counts include other router users only where a verified
native source exists; otherwise show unavailable. No checks-passed line, routine
metrics-age line or healthy-list-sync announcement is added. Stale diagnostic
findings and actual synchronization problems remain visible.

PING or PING 1–5 performs sequential application round trips, refreshes status and
diagnostics internally, and emits a single communications-only completion/timeout.
It remains public and works while disabled, without changing that setting. A
pairing change can interrupt a PING; the request receives an explicit result.
SMS segmentation means each exchange may cost several carrier messages; measure
actual traffic before selecting the final plan. High-water delivery remains
higher priority than diagnostics/management traffic in the shared queue.

## Simulator Views and Acceptance

The paired simulator runs monitor logic in process. Each station keeps its
own state and monitor breaker. Simulator routing stays independent of pairing
so an unconfigured unit can receive discovery. Native transport uses the
supplied number. The phone combines both message histories through same-origin
endpoints. Choosing a destination preserves the draft and phone identity.
Both senders are labeled. Enter and Send restore input focus. A station
outage leaves messages retained at the other station intact.

`/exchange` displays recent transfer/acknowledgment/retry/timeout
and management events from both bounded RAM logs. Encoded packets remain behind
an explicit deep-troubleshooting link. Viewing, pausing or dropping old entries
cannot change monitoring decisions. Simulator-only pages/endpoints stay out of
native packages. Browser acceptance uses private endpoints and phone/counter files;
normal tests never route to the live simulator. No multi-year run is included.
