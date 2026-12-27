# Cellphone Message Presentation

## Audience

Use the [Target Audience Profile](../../../docs/audience-profile.md) and
[message style](../../../style_guide.md#cellphone-message-presentation).
This reference owns formatter architecture, evidence and delivery contracts;
it does not maintain another reader profile or writing guide.

## Installation Identity

Follow the [station heading convention](../../../style_guide.md#station-headings-in-sms). The shared queue formats human-facing text and formats prepared wording using the same renderer. A relay carries the rendered message in the existing event field. Protocol frames and loopback tokens bypass SMS presentation.

Configure the optional prefix with `site_name`. Local and paired names follow
the panel roles, including on older installations with saved custom names. Use
Lift Station and Sand Filter in station messages. Keep internal IDs, routing and
the simulator's property-specific model independent of the display text.

## Ownership and Intent

[core/sms_text.py](../../core/sms_text.py) is the authoritative owner of human-facing
cellphone wording and report assembly. Find a message here first. Group additions
with their existing family: warnings/recovery, status reports, service information,
HELP, subscriptions/administration, communication tests or pairing notices.

The purpose is to avoid scattered phrases and inconsistent descriptions of the
same condition. This is ordinary Python, not an internationalization system.
Use descriptive functions for variable replies and named constants for complete
fixed statements. Reuse complete statements when their meanings match; do not
assemble English from word fragments or create opaque numbered message keys.

Operational modules determine authorization, observations, outcomes, deadlines,
freshness, recipient selection and delivery. Pass those facts to the formatter.
Formatters must not operate a service object, invoke a callback, acquire hardware,
save state or change monitoring policy. State-aware presentation is appropriate;
authorization and warning qualification remain with their existing owners.

### How a household text reaches a phone

1. The [monitoring engine](../../core/monitoring_engine.py) detects a change.
   [Household notifications](../../core/household_notifications.py) decides
   when to offer a warning or recovery. High Water goes first.
2. [Household advice](../../core/homeowner_status.py) evaluates the readings
   and outstanding warnings at both participating stations. It returns a
   decision. For example, when a long run ends before a warning goes out,
   the tank can be back to normal while a pump still needs checking.
3. [Cellphone wording](../../core/sms_text.py) describes the change and
   the household action. In this example the heading is **SERVICE NEEDED**
   and the text asks the household to arrange a pump check.
4. The outgoing queue rechecks the decision before each submission or retry.
   A new High Water emergency blocks the old service message. The
   [station link](inter-monitor-protocol.md#notification-delivery) lets
   Lift Station check and forward Sand Filter's text unchanged. The
   [paired delivery tests](../../tests/test_paired_water_warnings.py)
   exercise this case.

Preserve intentionally different detail levels: short warnings and weekly updates,
compact requested STATUS, and detailed STATUS DETAILS. Identical meaning should have one
wording owner, but different purposes do not require identical messages.

## Consistency Between Stations

Use the same homeowner and administrator message flows and verbiage for equivalent
conditions at Lakeside and Sand Filter whenever accurate. Changing a flow or phrase
for one station includes reviewing and updating its counterpart, affected guide
examples and relevant tests without requiring another owner request. Apply this
to initial warnings, reminders, administrator explanations, escalation and recovery.

Prefer shared formatters, complete statements and common notification policy;
supply station names, observed facts and approved timing parameters as data. Do
not copy messages into separate station modules or let delivery routing produce a
weaker subscriber experience at one station. Keep detection and authorization in
their existing owners; do not move them into text formatting merely to share copy.

Normalize equivalent controller observations to one shared condition and one
message entry; do not merely gather duplicate station-specific keys into this file.
[core/homeowner_status.py](../../core/homeowner_status.py) interprets STATUS facts;
[core/sms_text.py](../../core/sms_text.py) renders those conditions. Ordinary water
in the operating range is not proof of strict alarm recovery. Failed/missing peer
refreshes identify unavailable current readings even when cached facts are recent.
Keep cached unresolved warnings for advice; never turn uncertainty into an all-clear.
Exercise both stations against the same conditions/text in
[STATUS tests](../../tests/test_status_presentation.py), with real paired timeout
checks in [relay tests](../../tests/test_notification_relay.py).

Consistency does not mean claiming identical observations. Preserve approved
station-specific sensing and deadlines, distinguish untimed Lag from a delayed
additional-pumping request, and retain necessary direct-delivery exceptions.
An alarm at one station must not imply a condition at the other. If shared behavior
or wording cannot be achieved accurately or without unreasonable complexity,
explain the constraint and proposed exception to the owner before adopting a
silent difference. This standing rule does not authorize behavioral changes beyond the accepted requirements.

## STATUS DETAILS

Group each station's condition, Regular Pumping, Extra Pumping (Lag), individual
pumps and monitor diagnostics together. End with one link statement without a heading. A successful
reply needs no verification age. A timeout identifies the missing station and
last successful contact when known. Keep fault history separate.
Local Health shares this summary and shows both station numbers in the header
when paired. Keep a single source for ages, intervals and pump wording.
Show the septic age above five seconds and diagnostic age above 45 seconds.
Report missing ages explicitly. A scheduled visit explains suspended septic
readings. Both ages remain in expandable Health details.

Show extra pumping only with observed activity. Duration belongs to measured
extra pumping, even if the underlying Lag demand lasted longer. Keep cumulative
starts, runtime and averages in Storage and Pump Totals. Include Tank and
Controller in STATUS DETAILS for current or suspected trouble at that station and
keep the expandable section available on Health at all times.
Repetition and diagnostic vocabulary follow the
[style guide](../../../style_guide.md#cellphone-message-presentation).

Use current-state labels: Scheduled pumping signal ON/OFF, Additional pumping
signal ON/OFF, and Pumping cycle ACTIVE/IDLE.
Pumping cycle is retained controller demand, not the physical Lead float position.
A signal is a controller output, not proof that a motor runs or wastewater flows.

Use float names and UP/DOWN only where the available observation supports actual
float position. Lakeside Lag/S2 is one reading; do not repeat it. Sand Filter's
untimed Lag and delayed additional-pumping signal are separate and must remain so.
A normal between-interval explanation requires fresh valid powered/permitted
observations, retained demand, no scheduled request and no Lag/additional request.
Missing or old peer detail remains explicitly unavailable or age-qualified.

## Exceptions and Boundaries

Machine-to-machine SMS frames, parser keywords, internal condition identifiers,
logs and web-only controls retain their existing owners. Raw vendor/OS diagnostic
output is evidence, not independently authored cellphone prose. Human diagnostic
findings embedded in STATUS DETAILS are rendered here, shared with the web view.
User-composed service-message bodies remain user content; their fixed wrapper is
owned here. Pairing's web-only setup prompts remain in pairing code, but texted
progress and administrator notices use the cellphone owner.

Existing import aliases preserve callers of `recovery_reason`, `integrity_lines`
and `SEND_FAILURE_NOTICE`; their wording is defined only in the presentation owner.

## Editing and Verification

1. Locate the existing family and equivalent statement before adding new wording.
2. Edit the complete statement/formatter. Preserve actual station names and
   display-formatted phone numbers; keep sensitive installation data out of fixtures.
3. Run the relevant message/behavior tests and
   `python3 tools/check_message_ownership.py` from the septic directory.
4. Run `python3 tools/preview_messages.py > build/cellphone-message-preview.md`
   to review representative production output without sending messages. Use
   `--contains "STATUS DETAILS"` or another heading to focus the preview. The preview is
   disposable, generated from fictional states and isolated command handlers.
   `make message-preview` prepares the same local file.
5. Reconcile affected guide examples through the documentation impact map.
   Guide examples execute production formatters. Rebuild the affected guides
   and review the changed pages in [guides/](../../../guides/README.md).

The ownership check covers delivery boundaries and known reply producers and is
part of the unit suite. It is not whole-program taint analysis: when adding a new
reply producer or delivery API, extend its coverage. Review variable-origin text
and equivalent meanings; automated checks cannot reliably detect semantic duplicates.


## Notification Delivery Ownership

The source qualifies and renders a notification once; relays deliver its literal
text with the original audience and station identification. Never reconstruct or
reinterpret alarms in the wire codec or at the receiving relay. Supersede only an
explicitly matching notice family: unrelated announcements must remain independent.
Keep command confirmations personal. Do not maintain a second detailed STATUS DETAILS
formatter/cache for the peer; append its requested local report. Preserve necessary
operational snapshots and conservative advice independently of that rendered text.
Ask the owner before an exception or consolidation reduces delivery reliability,
worsens homeowner understanding or introduces additional complexity.


### Compact HELP and Coordination

`help_reply` is the single presentation owner for the role-specific HELP and
administrator menus. It checks topic visibility and station redirects before
`_topic_help` renders examples such as `LOG 3 5`. Use named arguments for
membership and administrator flags. Authorization remains in command dispatch/subscriptions;
STATUS DETAILS and PING remain public even when omitted from a menu. UPDATES
controls the existing preference; no legacy STATUS ON/OFF parsing is retained.
LOG provides a timestamped history of observed problems, not a current-status
request. `core/problem_details.py` retains compact evidence in separate bounded
septic and monitor pools; `sms_text.py` owns evidence descriptions, station-specific
component clues and plain indented report wording. Display one of each kind by default, with counts and optional inclusive signed ranges, preserving source-rendered station sections.
Name components as checks, not diagnoses; where the evidence does not identify
a particular failed float, relay or pump, preserve that uncertainty. Technical
identifiers appear in these details and service diagnostics, not ordinary
homeowner warnings. Households coordinate outside the monitor.

Use the shared Septic Monitor heading for HELP and LIST. Keep each description on one short indented line in `help_reply`. Show the administrator TEXTS commands under SERVICE. Preserve the OFF notice in STATUS. Show available subscription commands in HELP alongside STATUS DETAILS. Keep ADMIN, SERVICE and PUMPS for administrator topics. Omit HELP from the menus. Keep the [STATUS CLEAR result](../requirements/requirements.md#administrator-review-of-pump-warnings) local and private. Send any change in household advice separately. Use the site prefix once and the fixed role heading on warnings. A paired summary uses Septic System.

REMOVE is the restricted SMS spelling for removing another subscriber. HELP and
malformed/self-target guidance stay in sms_text.py. Subscriptions owns target
resolution, confirmation and last-admin checks; REMOVE/UNSUBSCRIBE share the
existing atomic removal and notice implementation, not duplicate membership code.

Named communication notices identify the reporting and unreachable stations using
existing settings. Panel-reading failure, saved-settings failure and link failure
have separate recovery claims; none implies septic recovery. Use the shared style guide for diagnostic-clue placement. Keep counter-storage concerns in the shared information paths
without introducing a separate homeowner alert. REBOOT confirmation and replies
are owned here with other administrator wording; operational authorization and
lifecycle remain outside the formatter.

For requested STATUS, use the existing request-refresh facts to distinguish no
reply from a responding monitor with unavailable panel readings. Do not append
an older diagnostic link summary as a current result. A verified timestamp is
historical contact evidence, displayed separately from the request outcome.
Keep this in the existing status renderer for both roles; station sections own
availability wording, while urgent advice remains above them. Queue preparation
must continue to update or discard stale bodies through existing freshness rules.


## Consistent Advice and Readable Reports

Follow [message presentation](../../../style_guide.md#cellphone-message-presentation)
and [concern/advice wording](../../../style_guide.md#set-the-right-level-of-concern).
Operational owners select one common condition/advice entry for equivalent facts;
remove obsolete strings and per-station overrides when consolidating. The report
helper must not parse protocol frames or infer HELP structure. Observability,
freshness and recovery remain technical contracts above, not editorial choices.

## Shared Web Assessment

The public portal and service overview reuse the requested STATUS lifecycle,
per-source freshness and common advice in `core/homeowner_status.py`. Keep text
behavior as the baseline; ask the owner before changing text behavior or adding
duplicate logic to preserve it. Appropriate diagnostic/detail differences remain,
but web banners must not make independent water-use decisions. A saved report file
or earlier successful exchange cannot answer a new request. Background display
polls never initiate inter-station exchanges. See
[local service access](local-service-access.md) and
[the parity tests](../../tests/test_web_status_parity.py).


## LIST Rows

The shared `subscriber_list` renderer follows the
[Subscriber List convention](../../../style_guide.md#subscriber-list).
Membership, preferences, disclosure rules, contextual identity and command
permissions remain with their existing operational owners. Presentation changes
must not silently change those behaviors. Review tests and guide examples through
the existing ownership and reconciliation checks.

The public web Subscriber List displays the same Python-rendered report as SMS
LIST, without a requester identity. It does not add a `(you)` suffix or the
text-only prompt for an unsubscribed requester. Service pages and the simulator's
phone picker retain their number-bearing selection rows behind their respective
access boundaries; those controls are not public LIST reports.
