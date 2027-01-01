# Inter-Monitor Protocol

## Authority and Release Status

Current approved implementation: protocol 1, unreleased. This replaces obsolete
development layouts directly; both monitors must run matching current builds.
No released schema is being changed. Protocol 1 alone is not a declared release
or hardware acceptance. Freeze the wire contract at the first declared release;
thereafter preserve released schema meanings and compatible evolution. Per-target
executable revisions advance independently.

## Transport and Bounds

Core owns framing, validation, reassembly, retries and deduplication. Adapters only
submit SMS and deliver firmware-hook input. Every frame is a single uppercase-safe
word of at most 160 GSM characters, respecting the Advantech six-word receive hook.
The 56-symbol alphabet excludes spaces, equals signs, case distinctions and escapes.
The 12-character header contains a message-kind code, four-character transfer ID,
two-character part index/count and two-character order-sensitive checksum. Payload
is positional JSON, zlib compressed and base-56 encoded with a binary sentinel.
Checksums detect damage; they do not authenticate a sender. For new pairings, a separate
binary envelope carries a 16-byte HMAC-SHA256 tag over the complete logical
payload, both phone numbers, transfer ID and schema. Verify it after bounded
reassembly and before dispatch. Readiness and the enrollment invitation remain
available before a key exists; consequential exchanges on a keyed link never
fall back to unsigned frames. Removal requests and receipts use separate
per-request keys derived from the pair key. The legacy binary envelope remains
readable for existing unkeyed links.

Maximum 192 parts and 32,768 uncompressed bytes per transfer; decompression, JSON
and schema validation precede dispatch. At most four incomplete incoming transfers
expire after ten minutes; eight outgoing transfers and 64 completed identities
are retained. Retries reuse the transfer identity. Never mutate contents under an
existing multipart identity. No per-household receipt ledger is maintained.

Only the configured paired number may use operational requests, notification
relay or replica recovery. Pairing candidates may use pairing transactions only.
Sender-number checks are routing authorization, not cryptographic authentication.
No remote shell commands, arbitrary relay recipients or general RPC framework.

## Current Operations

- Status/ack: operational snapshots and matched replies; an explicit protocol
  revision replaces capability advertisements. Unknown revisions are rejected.
- Status/ack with STATUS DETAILS or LOG operation: local-only report request/reply. The caller
  appends the returned report to its own report. Responders never fetch again.
- Status/ack with [STATUS CLEAR](#system-wide-status-clear) requests one
  independent review at the other station. The initiating station combines both results.
- Event/ack: source-rendered notification relay, with audience, urgency, family,
  boot/sequence order. Subscriber notices include the current compact operational
  snapshot so the receiver cannot base water-use advice on older normal readings.
  Administrator-only notices need no snapshot. No diagnostic bundle or alarm-wording
  reconstruction is attached. An obsolete source claim is cancelled or renewed
  under a new transfer identity.
- List: full validated replica with current and previous fingerprints, preserving
  authoritative Lakeside ownership and conflict detection.
- Existing staged pairing and replica-recovery transactions remain: list choice,
  confirmation, activation, replacement, detach and resume are safety operations,
  not obsolete transport.
- Identity recovery: a compact positional monitor-setup exchange synchronizes,
  acknowledges, requests or returns a five-field identity and 64-bit fingerprint
  under the current finalized key. A recovery reply must match the open request
  and expected local fingerprint when available. No keys, files, pump switch
  records, commissioning authorization or local paths are transferred. A cold
  peer can answer using its independently stored mirror. A healthy responder
  includes its own identity only when the requester also lost its peer mirror.
  Short retries keep the
  same logical transaction; after three attempts, wait at least the ordinary
  two-hour partner-check interval.

Every operation carries the explicit wire revision, including lists and pairing.
Unknown revisions are rejected before dispatch. The local message-code registry remains necessary for decoding. It is not sent as
a capability bitmap. The separate send-failure opcode has been removed; its report
uses the administrator relay with a delivery-failure purpose.

## Operational Information

Snapshots retain quality, inspection/participation state, reading age/source time,
motor-current indications and last observed activity/uncertainty, declared OFF and unknown pump-switch
flags, current warnings, one recent problem, qualified high-water state, pending
problems, unexpected-message count and known/active bits for current installed
controller signals. Unknown is distinct from OFF.

Warning codes 18 and 19 identify repeated starts with Pump 1 or Pump 2 idle,
respectively. Both are maintenance advisories. Code 11 retains the independent
sustained-demand warning. The source sends the observed duration in the initial
notice and keeps the detail for LOG. Routine snapshots need only the code.

Removed: routine monitor health bundles, uptime/storage/RAM/modem counters and
findings; peer lifetime pump starts/runtime/current-duration and totals origin;
unused aggregate alarm/recovery evidence and obsolete raw float fields. Local
meters and diagnostics remain intact. Shared unexpected-message interval counts
remain available; existing saved baselines are still accepted.

Software restart/session order is explicit, no longer borrowed from a diagnostic
bundle. Freshness and diagnostic-only participation remain separate: PING while
pairing is disabled must not enable normal monitoring. S1/S2 are measured controller
signals, not motor or flow confirmation.

## Notification Delivery

Sand Filter owns diagnosis, audience, reminders, recovery and the finished text.
It asks Lift Station to deliver warnings, including high water, reminders,
recoveries, pump OFF/AUTO announcements and administrator hints. Preserve the
audience. Apply [household settling](../requirements/requirements.md#household-notification-timing)
once at the source. Lift Station adds no settling delay. The water family
keeps High Water and Lag instructions separate from pump service advisories.
Use one 60-second monotonic deadline from the first request, including
any refreshed wording. A failed request, refusal or timeout releases direct
delivery at Sand Filter. A lost acknowledgment can duplicate a notice. A late
reply cannot restart a completed transfer. Weekly updates remain single-owner
and command confirmations go to the requester.

Event frames end with a claim field. Use matching builds on both monitors.
A missing claim is rejected. Older senders can omit the protection for a
LIMIT instruction even though the frame layout is unchanged.

- Zero marks an ordinary notice, including urgent STOP. Existing checks
  for audience, relationship and order still apply.
- `limit` marks a subscriber warning or reminder that advises limited
  water use. Sand Filter uses the same decision for its heading and this
  field. Lift Station checks the current household advice under the engine
  lock before each recipient and retry. If STOP applies, discard the pending
  text. Otherwise send Sand Filter’s words unchanged. This check requires
  no new request. Silence alone cannot clear a known STOP.
- A recovery, service-only pump warning or permission to ease STOP carries
  a three-item list with the kind, expected result and episode number.
  The checks below apply.

- `water` and `status` carry the source advice code and the last observed Lift
  alarm count. Lift evaluates the same decision from the source perspective.
  For a water recovery, `stop` keeps the other station's High Water restriction.
  A missing report (`peer`), continuing level warning (`peer_tank`),
  direct status check (`peer_status`) and visits for a pump, power,
  well, monitor or other service problem have distinct results. None
  can replace a known STOP. Recheck the decision from current readings.
  A service-only pump warning or reminder carries `status` with `service`.
  Withhold the text if either station now requires a water restriction.
  For ordinary recoveries both monitors evaluate `clearance_advice`.
  Examples include an open tank warning (`lag_pending`), a current rise
  (`lag` or `lag_check`) and pump trouble at the partner (`peer_pump`).
  The `slow_drawdown` result requires normal readings at the source and
  continuing Lead demand with a sustained pumping warning at the partner.
  Only the source knows which local warning ended and can describe that
  change. For example, sensor agreement alone cannot authorize a text
  saying households can use water normally. `unconfirmed` withholds
  permission when current conditions cannot support it.
  Pump releases reuse `status` with `resume1`, `resume2` or `resume_both`
  to bind normal use to the available pump settings. After a control power
  outage the `power_` results distinguish normal use, STOP, blocked automatic
  pumping, a level check, a tank warning, another limit, missing readings
  and retention of earlier restrictions. Recheck the powered readings,
  water conditions and advice on both monitors. A withheld claim
  cannot be submitted. Earlier implementations cannot match the new advice
  codes and will withhold those releases. The frame layout is unchanged.
- The `status` claim `relief` covers a falling-water update or a High Water
  notice that would ease STOP. The source reports an optional true flag
  after the five existing High Water observation fields. Only that source
  can verify continuous clearance. A missing flag, stale report or renewed
  demand cannot authorize relief. Lift checks the claim again before each
  submission. An urgent STOP carries no dependency on partner confirmation.
- `monitor` carries a full-restoration boolean and the Lift input-fault count.
  Monitoring can be restored while water use is still restricted.
- `settings` carries true and the source storage transition number.
- `ended` carries no advice (null). Only the source incident is relevant.

After `texts_off`, compact status has optional counts for all alarm starts,
input-fault starts and storage transitions since startup. Omitted counts mean
zero. For each recipient and retry, check the relationship, source boot and
order, incident count, reading age and claimed result under the engine lock.
An intervening alarm can invalidate old advice even after it clears. A remote
change is observable only when reported. Drop unsupported recoveries without
extra polling. Keep the original source wording and the existing fallback.

The `pump_update` family uses the ordinary zero claim. It leaves the
original warning and any recovery in their own queue family. Only Sand
Filter can qualify its pump responses. Lift Station requires that exact
source report to remain current and rechecks the water-use advice against
both stations before each submission. A newer report retires the update.

The optional boolean `texts_off` in compact status reports the source's
local setting. Omit when enabled. OFF suppresses automatic handoffs at the source
and declines incoming delivery requests. Status, list and acknowledgment traffic
continue. STATUS and PING retain their independent request deadlines.

Supersession requires an explicit shared family; unrelated announcements remain
independent and use transfer deduplication only. The relay replaces pending messages
in the same source/family when newer order is
received and rejects old/duplicate transfers. Source validators cancel obsolete
claims before submission. No send already in progress or SMS already submitted
can be recalled. A lost replacement cannot retract a previously submitted notice.

Lift Station acknowledges before sending to subscribers. Result 0 means it has
admitted the complete batch and taken responsibility for delivery. Result 1
consumes a superseded notice. Result 3 declines a handoff when texting is off,
the audience is empty or the queue cannot admit the batch. Cache the decision
for duplicate transfers. Acceptance does not prove submission or receipt. An
interruption after acceptance can still lose the notice.

Attempt all selected recipients individually. Any successful modem API submission
completes the local batch. Only all-failed batches retry after 30, 120 and 600
seconds. Exhausted Lakeside batches generate an administrator
relay report to Sand Filter, limited there to one notice per rolling 24 hours.
Its result 2 means report received, not successful administrator delivery. Existing
latest-report/last-notice timestamps retain reboot continuity. Receiving a relay
never relays it again, preventing loops. No separate texting-restored notice.

A monitor unable to reach its partner sends its own outage notice directly; an
unreachable partner cannot be relied on to relay that warning. Cellular outages
can defeat both routes. Physical hardware SMS commissioning is still required.

## Requested STATUS DETAILS and LOG

Requests are bounded, correlated and asynchronous. A fresh local report is rendered
on receipt by the responding station. On completion, the requester renders its own
current section, appends the peer section verbatim and adds one link summary.
The public command STATUS DETAILS retains the internal `sysinfo` operation.
The appended `pump_cycling` warning code carries a service advisory in compact
status. Source-rendered reports carry the pump and threshold without adding
timestamps or motor history to routine exchanges.
The matched report verifies the communications round trip without replacing the
operational snapshot or claiming septic recovery. A timeout returns local information
and an unavailable peer indication. No old
detailed diagnostic cache is substituted. Rendered peer text is never parsed back
into state or treated as current operational evidence; its reading-age text applies
when the source rendered it.

LOG uses the same status/ack fields; operation `problem:a:1` requests
the newest incident per category. Category a/s/m and one or two comma-separated signed endpoints or all select an inclusive range of source records. The first endpoint must exist; clamp the second endpoint to the available pool. Reply with complete records and
counts, bounded to 6144 UTF-8 bytes per peer section. No interval or recursive
request. Operation `problem:clear` carries the authorized requester number
in the existing text field; each station independently verifies administrator
permission, clears retained history only and returns an acknowledgment.
Existing completed-transfer deduplication prevents repeat clearing.

Require the matching operation in the acknowledgment. A missing, ordinary,
unsupported-operation or mismatched reply, including from a peer that does not
support the requested page, yields local details and an unavailable peer
section, or times out. One report per requester is in flight; another report
receives the existing busy response. The 30-second deadline and progress notice
are shared with STATUS DETAILS. A diagnostic timeout does not announce a communication
outage or create a trouble episode. No protocol field, ordinal, background
exchange or history replication is added.

### System-wide STATUS CLEAR

Either monitor can initiate `status:clear`. The status request carries the
administrator's normalized number in `text`. The responder verifies that number
against its own list. It returns its review or permission denial in the matching
acknowledgment's `text`. It never forwards this request or erases LOG history.
Reuse the completed transfer's reply for duplicates.

The initiator keeps the original local result and names both stations in one
private reply. Use the same 30-second report deadline and progress notice as LOG.
A disabled partner, unavailable transfer slot, pairing change, mismatched
operation or missing reply leaves the partner result unconfirmed. An older build
may ignore this operation. Advise a manual retry. Never treat a report as evidence
of water-level recovery. See [administrator review](../requirements/requirements.md#administrator-review-of-pump-warnings).

## Aggregate Protocol Guidance

Optimize complete transactions, including replies, acknowledgments and retries.
Shorter encoded text is not a benefit if segment count stays unchanged while code
becomes more complex. Keep shared framing in core and adapters narrow. Preserve
bounded safety checks and actual hardware-hook constraints. Prefer removing an
unnecessary exchange to adding another compression or compatibility framework.

## Verification

Exercise native-hook uppercase/word limits, complete transaction segment counts,
reordered/missing/corrupt parts, malformed payloads before mutation, reply correlation,
replica conflicts, both subscriber routes, restricted audiences, stale-notice
replacement, exhausted delivery and diagnostic timeout. Simulator success does not
establish modem API behavior, sender authenticity or hardware commissioning.


## Household status compatibility

The retired HANDLING kind (Z) is not reused. Existing operation codes keep their meanings. Legacy subscriber-name metadata does not assign responsibility. The optional trailing `well_signal` status field carries active, ended or unknown evidence from the source. Absence supplies no evidence for restart. A relay preserves the source-rendered site, station and advice. Upgrade both monitors together.

## Plumber Appointment Reconciliation

Operational status and acknowledgment exchanges can include a trailing visit
record containing an integer revision and a canonical ISO calendar date.
An empty date with a positive revision removes the appointment, including
after expiry. Omission conveys no confirmation. Keep this separate from
readiness checks and membership transfer. Save before echoing the new value.
Start a status exchange after an edit. Regular check-ins reconcile missed
updates. Prefer the greater revision, then cancellation on a tie, then the
later date. A schedule match confirms persistence, not technician presence.

The PLUMBER status mode reports suspended observations. Local civil time
determines the pause at each site. A station cut off from the other cannot
suppress an unknown appointment or learn a cancellation until communication
resumes. An older peer without appointment support cannot confirm it.
