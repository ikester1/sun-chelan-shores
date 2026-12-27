# Homeowner Simulator Introduction

## Purpose and Audience

Use the [Target Audience Profile](../../../docs/audience-profile.md#simulator-first-launch)
for audience background and the [style guide](../../../style_guide.md) for wording.
This document owns simulator onboarding behavior: the ordinary-launch Preview,
the full simulator and its first-visit or explicitly replayed equipment tour. Do not dilute trade guides, engineering schematics or
installed monitoring rules to simplify this scoped introduction.

## Homeowner Preview

The installed launcher opens `/welcome`, the homeowner Preview
([page](../../targets/simulator/web/welcome.html),
[scenario runner](../../targets/simulator/preview.py)). Opening it consumes the
one-time preference. `IntroductionSession` runs it in the same private workspace
as the tour (`mode: preview`), with fictional homeowners Bill and Morgan. Actions
are `preview` (optional `scenario`), episode- and moment-bound `preview_continue`,
and episode-bound `preview_stop` (freeze the scenario without changing its fault or recovery state).
The Preview workspace configures no partner and removes the simulated Sand Filter
monitor after history preparation, without changing the physical plant or the
saved installation. The separate equipment tour still demonstrates both monitors.

Discover uses the full uncropped property illustration and concise explanation of
the proposed monitor and ordinary texting. Identify the examples as Lift Station
coverage only. The initial view fits ordinary desktop and phone windows without
scrolling. Four pages lead through Discover, the pre-travel story, the Friday
problem story and the benefits screen, using Back and Next rather than scrolling.
On desktop, short **In this example** context sits left of the phone, with the
tank on the right; narrow displays stack in that reading order. Each moment has
one paragraph of context rather than a repeated explanation/action/actor template.

At the Friday pre-travel pause, enable the normal composer to send STATUS. The
lower-right **Send STATUS →** uses the same `preview_text` action with the current
episode and moment. Only STATUS is admitted during that pause, through the ordinary
incoming queue; a failed admission preserves the pause. A stale or duplicate
request cannot send another scripted text. Other playback moments keep the composer
disabled. On reply, explain that idle pumping faults can remain hidden and current
normal readings are not proof of trouble-free operation on arrival. No reply means
conditions unknown. Wednesday's automatic check-in and Morgan's unsolicited warnings
show the other two ways of receiving information without a separate lesson page.

After either story, leave the same phone available for optional texts, with one
Try STATUS suggestion. Show a submission error outside the conversation and retain
an unaccepted draft. A new story replaces the private example; moving to benefits
and back preserves its state, phone and conversation. Keep the tripped well breaker
off after the Friday story; arranging its restart remains a household action.

The lower-right action continues playback, sends the pre-travel STATUS or advances
after completion. A persistent **Exit tour** ends the temporary workspace and opens
the ordinary paused simulator without a phone handoff. No Skip story, stage badges,
replay action, house icons or general benefits shortcut. The final screen compares
the first Lift Station project with the future two-monitor opportunity. Show only
existing cellular estimates and the maintenance-free design goal. Explain panel
power-loss detection's dependence on monitor power and communications. Only benefits
offers exploration of the model's tanks, pumps, controls and approximate recovery
times; do not imply exact hydraulic predictions.

Each story uses the shared engine. **Before you head to the lake**: place validated
normal illustrative observations shortly before Wednesday 10 AM; the ordinary
weekly scheduler generates Bill's update. Cut to separately prepared normal Friday
observations, retaining the actual conversation. Observe an hour of normal operation,
then pause for the member to send STATUS from Bill’s phone through
the ordinary incoming queue. The scene cut does not claim the intervening days
were simulated. If the verified history is unavailable, advance through ordinary
simulation instead. **A problem develops Friday evening**: both Lift Station pumps
lose flow; show Morgan receiving the warnings. In the HOA chat the households agree that
Morgan, away from Chelan, will call the plumber. The monitor cannot arrange
service. Leave PLUMBER scheduling to the Administrator Reference. Distinguish
normal tank level from arranging well restoration. The plumber restores pumping after the
fresh water shutoff notice (or an ordinary high-water reminder if no shutoff is
observed), while households keep water use stopped; recovery follows
the panel's timed dosing to the all-clear (about four simulated hours). During the
long recovery interval, show one observed physical drawdown milestone without
inventing a text. Explain that the planned well shutoff awaits installation and
testing and is assumed in service here. Recovery never automatically restarts it.

Narrated moments come from the scheduled event, alarm-identifier transitions,
observed shutoff and scenario actions, never from parsing text. Pause indefinitely
at each new moment, keeping the explanation and simulated clock stable while the
viewer reads. Same-instant deliveries belong to that moment. Continue advances
only the current moment, rejects stale/double clicks, and selects Send STATUS at
Friday’s check. Use the existing 200,000× requested rate between moments; actual
speed is bounded by ordinary per-second acquisition and safe idle skipping. No
monitor rule or physical shortcut changes. Show progress during computation and
measure each actual Windows wait separately from the reader's pause.
**Explore our septic system →** starts the equipment tour (`start`) and opens
`/simulator?tour=1`, which skips its welcome and shows step 5 of 8; clear the flag
so reload does not repeat it. Ordinary navigation does not discard an active
Preview; the dashboard offers an explicit confirmed return instead.

The two stories focus on pre-travel reassurance and early warning, coordination
and recovery from a pump failure. Explore a busy weekend using ordinary simulator
occupancy controls instead of adding repetitive Preview playback. Future scenarios
require [approval and defined evidence/actions](../../../TODO.md#software-and-design--awaiting-approval).

## Current Sequence

Start **Equipment Tour** from Guides or the Preview’s exploration action.
A new Windows installation marks one introduction pending. Opening the
ordinary simulator first starts the tour automatically. Its welcome shows
the system illustration, static phone and introduction, then waits for
**Explore the equipment →**. Preview skips the welcome. Four highlights cover
a combined system refresher, the existing controller, proposed passive monitor
and ordinary texting with the simulated cellphone. Describe a working model
based on known equipment/layout; never claim exact hydraulic or geometric accuracy.
Highlight the actual displayed elements, including station-frame groups, with a
restrained outline/dim surround. Keep the card clear of the highlighted item.
Number the optional highlights 5–8, following the four Preview pages. **Next** advances on selection; **Back** returns to the preceding highlight or
welcome. **Exit tour** leaves the welcome, any equipment highlight or the final invitation. Do not alter browser window launch,
sizing, positioning or placement policy.

After the fourth highlight (step 8), center **Try the model** over
the simulator without a step number. Explain how to click equipment, change
switches, restore faults, change speed and exchange virtual texts. Offer
Start exploring and Exit tour. The clock runs at two-thirds speed (1200×).
No automatic fault or recovery demonstration follows.
**Start exploring →** carries the selected clock/speed into the ordinary sandbox
and opens a registered normal phone with an empty conversation. It sends no
automatic command. Show “Text HELP for assistance.” Ordinary phone windows keep
their existing history. If popups are blocked, use the inline phone. Do not
encourage opening a duplicate phone immediately. Later launches and explicit
skips retain ordinary paused startup.

On the ordinary phone Enter clears an accepted draft and Send keeps it.
Explain both actions in the tooltips. Show explicit simulator non-delivery in
the existing notice outside the messages. Silence alone is not a delivery result.

Phone simulation controls (identity, Messages/browser and Settings)
occupy a separate shaded rounded panel above the physical phone border. Message
composition, recipient selection and browser navigation remain inside. Preserve
the iPhone viewport proportions when fitting the combined view into an unchanged
browser window. Speed's label sits below its slider within the existing toolbar
height, separate from Config; measured speed retains a stable-width slot.

The one-time preference is consumed on entry or skip, including interrupted visits.
No instruction expires. **Exit tour** leaves without the phone handoff.
Return via Guides or ‹ Preview. Saved settings and subscribers survive.
Fresh Windows installations already persist one
fictional example subscriber named Bill. On completion in other hosts, seed an example only
if the ordinary subscriber list is empty; otherwise use an existing subscriber.
Never create an administrator or replace/rename existing subscriptions. Ordinary
later launches retain subscriptions and follow fresh-run statistics/history policy.
Temporary story state is discarded when leaving. Completing intentional replay performs the phone handoff; skipping it does not.

The ordinary simulator shows a small unlabeled, tooltip-equipped blue spill drop only
when a tank is at its top, placed outside the upper-left rim clear of float marks
and the right-side level handle. The existing physical model accounts for overflow.

Float reset is visible only while a float is held, stays a normal clickable button
during its request, and releases holds to follow actual modeled water level. Live
message-list tooltips describe showing/hiding newly arriving messages. Station and
panel tooltips use configured names. All these behaviors are simulator-only.
Control errors appear at the right of the affected station's title bar, limited to
one line with the full text available on hover. Routine visible breaker operation
does not generate a message. Error feedback must not move the equipment controls
or change either pane's height.

## Real History Without a Long First-Visit Wait

The shipped [history fixture](../../targets/simulator/introduction-history.json)
comes from an actual private 60-day, fixed-four-home physical/common-monitor run.
It is a reproducible simulator input, not live installation data or a reusable
volatile monitor image. The first verified run produced 382 observed starts per
Lakeside pump, with approximately 26.7 hours each; the Sand Filter recorded 174
starts and approximately 23.3 hours per pump. Capture normal, good readings only.

[The loader](../../targets/simulator/introduction_history.py) verifies a canonical
SHA-256, format, duration, occupancy, model-source fingerprint, physical settings,
station names and common checksummed meter snapshots before applying anything.
New isolated engines restore those durable meters through the common snapshot
reader. Physical cumulative meters and bounded virtual-phone inspection records
are restored separately in simulator code. Monitor alarms, observers, timers,
queues and other volatile state are never copied. The current tank level is staged
for a readable example, preserving history totals and the water balance accounting.
No subscriber permissions or saved site settings are
loaded into the user's ordinary session.

Generate or replace the fixture only on explicit request:

```sh
python3 tools/check_introduction.py --regenerate-history
```

This starts private paired servers, disables cached history only in that child,
runs the full 60 days through ordinary physical inputs, common monitors and queues,
and invokes [the capture tool](../../tools/capture_introduction_history.py).
The common counter writer produces the portable snapshots. Only the fictional
introduction phone may appear in captured messages. The capture command accepts
private loopback ports and rejects development ports 8088/8089. It retains no
workstation paths or credentials. Model/settings/name mismatches or damaged data
are rejected; the simulator can prepare fresh history in bounded slices while the
welcome shows progress and remains skippable. Windows packaging rejects a missing
or stale fixture so normal recipients receive the fast path. Regeneration can take
several minutes at full occupancy; it is not part of routine builds/tests.

Keep the source data, capture tool and verification evidence under version
control. Windows distribution fingerprints include this fixture. Neither
guide builds nor ordinary launches regenerate it.

## Architecture and Limits

[IntroductionSession](../../targets/simulator/introduction.py) owns one Pair at a
time. Stable HTTP proxies and a request-draining condition protect deliberate
workspace switches. Original paths/ports remain owned; all story files live in a
private temporary workspace. Short advance slices keep Skip and polling responsive
if fresh history must be prepared. A scheduler limit stops at the requested history
horizon; it does not skip active common observations or add native speed branches.
Snapshots remain lock-free to avoid a request-lease/transition deadlock.

All scenario messages come from shared code with normal thresholds and
formats. Simulated timing illustrates behavior. It cannot predict site
hydraulics or measure real hardware deadlines. Keep this work out of native code.

The focused presentation uses the ordinary virtual phone with its actual bounded
inbox. Only its initial scroll position and introductory controls differ. The
complete controls, ordinary phone apps and full diagram return on exit. Permanent
tooltips explain what controls do without referring to introductory steps.

## Maintenance and Checks

Keep the [invitation/quick-start](../sources/simulator/homeowner-invitation.md),
[Introduction](../../targets/simulator/web/introduction.js) and installer
orientation consistent with current labels. These materials concern the simulator;
do not add the development demonstration to the physical-system/trade guides.

Run `python3 -m unittest tests.test_introduction` for storage isolation, cache
validation, real-message transitions and one-time behavior. Run
`python3 tools/check_introduction.py` in the documented Playwright environment for
the cached welcome, four highlights, unlimited reading, handoff and responsive layout.
Run `tools/check_browser.py --preview-only` for user-paced Preview behavior and
real warnings/recovery; native Windows payload acceptance records each wait.
That ordinary browser check does not rerun the full history. Use the explicit
regeneration flag above only for an authorized history/model change. Windows
private-payload acceptance verifies common assets and storage portability.

## Ordinary Startup and Activity Menu

Both Windows and development hosts start paused with four occupied homes, capped
by the configured number built. Reset and introduction exit use the same policy.
Existing system configuration/subscribers are preserved. Internal mode identifiers
remain fixed/seasonal/inputs; visible choices are Choose Homes (collapsed to the
actual occupied count), Follow Calendar, Summer, Winter, Spring/Fall and Manual
Controls. Each expanded option explains its effect and relationship to the displayed
date/time. Activity pauses only household inflow; Clock pauses the whole model.
The toolbar starts with New Cellphone, separated from Guides/Reset;
Exit is rightmost and retains the same backend-stop/browser-close behavior.

All simulator input snapshots publish through the existing target-selected complete
report writer. Windows sharing violations retry for at most about one second,
then report persistent failure; other errors fail immediately. Linux/native storage
remains unchanged. The dedicated Windows sharing test uses real read handles that
deny delete-sharing and never touches live inputs.

## Visual Grouping and Ownership

Four outer cards separate the system overview, Lakeside equipment, Sand Filter
equipment and inter-monitor message display. The same rounded-border/shadow
language encloses physical subgroups. Stronger muted blue and teal distinguish
the two separate installations; corresponding equipment keeps matching icons and
structure. Introduction cards use a distinct plum/cream gradient. Splitters, their
saved proportions and Reset Layout are retired. Outer browser resizing adjusts
equal station cards and stacks them at narrow widths; spare height goes to messages.
The left outline of each live schematic tank fades from green through amber
at Stop to red at Redundant Off as the water falls. Stop ends the ordinary
dosing cycle, and the range just below it can be normal. Redundant Off is the
lower safeguard. As the water rises, green fades through amber at Lag to red
at High Water. Each transition spans that float's modeled falling and rising
switch heights. All five float ticks remain brown. The bands
appear on the live schematic in the simulator and during the tour. The welcome
site illustration is a surface view. The schematic reads the simulator's current
float heights and tank depth. Blue water and neutral outlines complete the view.
The colored border is decorative and stays fixed when a float is held.

Outer cards keep the existing equal six-pixel side margins. Do not permanently
reserve a blank scrollbar gutter at the right edge. Measure native scrollbar width
once and allow for it only in the inner graphics' width budget, keeping station
and overview scales stable as height-only resizing adds/removes scrolling. Width
changes still reflow and scale the embedded equipment, which fills each station
card. Alarm counts and breaker state changes keep the equipment at the same
scale and position. Short windows scroll. This is common simulator browser
presentation, with no installed-monitor work or persistence.

The leak handle retains an explicit visible hit target across introduction exit,
resizing and polling. The drop beneath it is separate from the draggable triangle.

Guides offers all seven published shared-system PDFs, grouped by homeowners and guests or service and installation, with brief descriptions and no PDF icons. The Equipment Tour action starts the existing tour. Simulator dialogs use a common gradient header, background, rounded border and button style while preserving their individual interactions. Each guide card opens the published PDF directly in a separate
browser tab (inline response; browser PDF preferences apply). Native-style guide
downloads retain attachment disposition. There is no separate Getting Started
button. Exit tour leaves any Preview or equipment-tour pane without a phone
handoff; Start exploring performs the handoff.
Phone Settings lists each registered phone once, without repeating the current
phone identity; an always-visible arbitrary-number field and Apply/Cancel retain
staged, non-subscribing selection. Existing names survive upgrades; fresh example
creation uses Bill.

A normal Windows uninstall deletes the fixed simulator-owned data directory after
stopping the backend. Replacement setup passes PRESERVESTATE=YES to its uninstaller
and preserves it. Reinstall after uninstall creates a fresh example subscriber
and offers the introduction. Unrelated application
data are outside that owned directory and remain untouched. Browser caches are
browser-managed, not installer-owned; obsolete splitter state is explicitly ignored
and removed by the UI.

## Direct Physical Pump Interaction

The In the tank grouping labels the actual physical Pump 1/Pump 2 graphics,
without individual button borders. Clicking the motor toggles failure/restoration;
clicking its outlet opens an anchored blockage menu (0%, 10%, 30%, 50%, 70%,
90%, 100%). Selection applies immediately, without pausing the clock. Partial
blockage marks the outlet orange with its percentage; complete blockage marks
the outlet red with an X. Motor failure retains the separate whole-pump mark.
Panel switches and the other pump remain independent. Edits serialize against
current control state. These percentages represent effective flow-capacity loss
at a given head, not obstructed pipe area; see the
[hydraulic model](virtual-physical-system.md#hydraulics-and-controls).
No monitor input or wire field is introduced.

Show button names as small, inert keycaps. Give them no click handler, focus
target, pointer cursor or active shadow. Retain the tour’s Text HELP guidance.
Explain the seasonal and weekend patterns in Follow Calendar and show how to
click houses in Choose Homes. Extend the system picture’s background through
its controls to the bottom of the main header.

Keep the [shared warning and recovery rules](../requirements/requirements.md#water-level-warnings-and-recovery)
in the monitor. The introduction explains early control problems without relay
names, the difference between a monitor fault and a septic fault, and why a
brief improvement may not clear a warning. It uses the same alarm identifiers,
[Lakeside handoff](../requirements/requirements.md#lakeside-homeowner-delivery-requirements)
and [send-time checks](../requirements/requirements.md#automatic-recovery-send-time-claims)
as the real target. The panel alarm on IN7 remains independent of permission.
See [automatic-control supply](../requirements/requirements.md#automatic-control-supply-evidence--november-13-2026)
for Sand Filter IN8 before Stop.

Identify the HOA-built monitor. Explain that a STATUS check can take 30 seconds
plus delivery time. A delayed answer may disappear if conditions change.
A monitoring-restored text cannot confirm repair of a septic problem.
Use the ordinary qualified recovery text and wait for the plumber’s advice
where required. Keep uncertainty about the lead pump out of any claim of
a confirmed failure.

Follow [Ready While Paused](../requirements/requirements.md#ready-while-paused)
on startup, Reset and installation. The story replaces the preliminary model
before selecting its illustrative date. Installation with a running clock
uses ordinary simulated time.

Workspace replacement excludes HTTP readers through story preparation as well as
the initial pair swap. Readers must not see partially reset story state or keep
its files open while initialization removes them. Reuse the existing request lease;
this avoids relying on Linux unlink semantics for Windows simulator sessions.

Phone readability (the single owner of simulator message type; phone.html has one
matching message-font rule): message bubbles use 16px DejaVu Sans Mono with 1.2 line spacing, timestamps 12px, and simulator
controls 15px. Settings and local web pages also use larger text. Phone-only
popup sizing uses available screen space without the former 66% ceiling and
accounts for the simulator controls above the fixed 393x852 handset. Phone-only
view has a two-pixel margin around the scaled handset. Preserve phone proportions and scrolling; do not add saved font settings.

## Brief Opening and Observable Recovery

After preparing the history, clear only the temporary phone's visible preparation
messages. Request one real brief weekly update through the common reporting and
sending path; do not send a detailed STATUS request or manufacture a reply.
Retain actual pump totals, history evidence and engine state. The opening phone
contains only the [weekly summary](../requirements/requirements.md#compact-homeowner-status-and-simulator-phone--approved) for the configured stations.

The physical Lead float can drop while the controller's demand remains latched.
The monitor therefore waits for Stop-supported recovery, including its five-minute
qualification. Explain the lower Stop float and possible pumping pauses in the
recovery card. Never use simulated physical Lead knowledge to shorten installed
recovery. Reminders after the High Water alarm ends should say it has ended, using
the style guide's [ended-condition wording](../../../style_guide.md#set-the-right-level-of-concern),
rather than assert that the water still exceeds its normal level.

Phone space: the number is centered in the app-control row, with subscription name
in its tooltip and This Phone Number dialog. The browser title is Cell Phone
Simulator. No date/time or Monitor Messages heading remains inside the screen;
individual message timestamps and station origins identify each message.

### Requested Reply Scrolling

After a phone command, follow its response even during the short post-click
reading cooldown. Keep selection/pointer interaction intact until released and
keep unsolicited warnings from moving an actively read conversation. The browser
keeps only a bounded, expiring follow request for each phone/station pair; no
monitor or protocol state is added. Use the API's immediate reply text or the
existing unicast reply category for a delayed response. Clear requests after a
reply, timeout, rejected delivery or new session.

### Phone Height Relative to the Simulator

New Cellphone and the tour handoff share an initial size based on the normal,
unscaled side-by-side simulator: from the top of the physical-system pane to the
bottom of the closed Messages Between Monitors disclosure. Station frames report
their unscaled content heights separately from their rendered heights. The parent
retains that reference before later viewport scaling/stacking and passes it in the
phone URL; the phone's measured initial resize uses the same value. Browser chrome
and the simulator phone-controls strip add to the matched physical-phone height.
Preserve proportions, fit width closely, cap for available screen space and leave
subsequent manual resizing alone. The controls-row phone number uses centered 24px
monospace type on the unscaled phone canvas; it scales with that canvas.

## Host and Phone Maintenance

The standalone simulator host and powered monitor child are separate. OFF is
SIGKILL of the owned child group while the host/browser stay open. ON restores
durable state. Use the monitor breaker or simulator CLI to emulate OFF. The paired
simulator uses its scheduler, with the [recovery semantics](stall-safeguards.md)
remaining common. Native operation has no simulator host. The standalone
simulator input file is its acquisition device; missing/bad files exercise
normal read failure handling. Simulated messages are local TEST_ONLY results,
not cellular receipts.

Drag **Move window** above the handset to move a script-created phone popup.
If the browser blocks movement, drag the browser title bar. Show controls
restores the full page. Windows
users can also press Alt+Space, M, then use arrow keys and Enter. The Windows
launcher retains normal browser framing instead of Chrome/Edge/Brave app mode.
Browser security restrictions control scripted window movement; the page cannot
force native title bars or move embedded Codex panels. Reference:
https://developer.mozilla.org/en-US/docs/Web/API/Window/moveTo

Use the [simulator entry](../../README.md#ubuntuwsl-simulator) for the normal
launch URLs and workspace; `/phone` offers simulated phones. Keep live simulator
settings out of tests and packages.
