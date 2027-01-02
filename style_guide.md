# Sun Chelan Shores Writing Style Guide

This is the single owner of writing and presentation conventions for Sun Chelan Shores
Shared Infrastructure: guides, messages, web text, simulator explanations and field
materials. Read the [Target Audience Profile](docs/audience-profile.md) for who the
readers are and what they need. Do not repeat profiles here or create local style
guides. Technical references own behavior, exact interface contracts and engineering
facts; they may specify implementation details without re-stating these rules.
Use [Documentation Authority](docs/authority.md) to resolve conflicting evidence.
If necessary information is missing, identify the gap and its practical effect;
keep approved assumptions explicit instead of inventing a measured baseline.

## Write for the Reader

State established facts directly. Leave out who requested, chose or confirmed
them. When the source matters, identify the drawing, observation, estimate
or test and its limits. Omit reminders a conscientious reader already knows.
Give a reason for a check when its purpose would otherwise be unclear.

- **HOA manual:** Use “we,” “us” and “our” for shared responsibilities. Name who
  acts when responsibilities differ. Suggest reading and keeping the manual handy;
  reserve firm directives for actions that matter. Keep it usable without a monitor.
- **Shared guest handout:** Use a calm professional property-manager voice and
  “you.” Make the noise, its meaning, the action and contact details easy to find.
  Avoid “renter,” “rental” and related labels. Wording must also work for homeowners.
- **Septic Monitor Guide and messages:** Introduce optional monitoring, station roles,
  cellphone numbers and cellular service from scratch before commands. Explain
  “subscriber” before using it. Respect all recipients without assuming ownership,
  HOA office, technical expertise or permission from their role.
- **Monitor Installation & Service Guide:** Provide a concise, ordered path from
  a new router through a commissioned monitor, including project-specific
  prerequisites, configuration, package installation, station setup and verification.
  State the purpose of non-obvious settings and how to recognize success or failure.
  Refer to current vendor instructions for generic firmware operations rather than
  reproducing their manuals. Keep inspection, troubleshooting, replacement and
  recovery procedures easy to find; keep development internals in their own references.
- **Trade references:** Use familiar industry terminology, exact component names,
  labeled drawings, units and compact tables. Be concise and scannable; preserve
  technical detail. Describe our installation rather than telling a screened
  professional how to do the job or what records to make. Detailed installation,
  commissioning and recovery procedures remain appropriate when their task needs them.
- **Site Orientation and Field Guide (two pages maximum):** Open with a brief site
  snapshot and access and staging details. Include only contacts needed for
  access. Put the site image early and show how the Lakeside lift station relates
  to the uphill sand filter. Organize the walk-through by physical location and use
  recognizable landmarks, short bold lead-ins, and [WATER], [SEPTIC] and [INTERLOCK]
  tags. Put shared-service interlocks in a prominent callout. For each, state what
  triggers it, what loses service, exactly where and how to reset it, and what
  must clear first. Use a compact equipment table and brief notes on site-specific
  quirks. Keep basic trade theory, circuit diagrams, pin-by-pin wiring and
  engineering calculations out of this guide. Mark missing locations or access
  details with a labeled placeholder. Check the PDF on a phone and at print size.
- **Developer references:** Be precise about interfaces, dependencies, source
  ownership, revisions and verification limits. Keep software internals/JSON out of
  ordinary homeowner and plumber instructions; explicit diagnostic/developer views
  may show them. Do not dilute trade or developer material to simplify onboarding.

## Introduce Terms and Instructions in Context

Start with what the reader recognizes, sees, hears or wants to do. Explain what a
component does and why it matters before relying on its specialist name. Locate a
control before citing its actual label. Introduce floats naturally as tank-level
switches, and explain pumping cycles before detailed timing. Define unfamiliar
terms where first needed in an independently usable document or section; do not
mechanically repeat definitions or headings after page breaks. Prefer “pumping
cycle” in lay explanations; use “timed dose” and other trade terms where useful.

Use “station” consistently for a pumping installation, not the sand filter beds or
the entire system. Use “plumber,” not “provider.” Do not use “pump” awkwardly as both
noun and verb in one phrase. Use everyday durations in homeowner instructions and
precise timings in technical references. Explain unfamiliar check/shutoff valves by
what they do without unnecessary circuit or hydraulic detail. Identify JROC before
first use. Actual names, geography, equipment and control labels come from the
current system records; do not invent physical identifiers or rely on private
house numbering in reader instructions.

Introduce commands by purpose, destination, permission where relevant and effect.
Distinguish literal commands from example names/numbers. HELP and usage examples
use concrete examples and plain choices, not angle-bracket manual-page syntax.
Explain supplied numbers and examples; do not imply “Pat” is a literal command.
Avoid unnecessary confirmation walkthroughs when the interface explains them.
Command names must not imply pump control.

## Edit for Clarity and Use

Write for educated adults who may be encountering this installation for the
first time. Explain a design choice through its practical effects. For example,
the elevation difference explains the need for a second lift, while distributing
wear and retaining service during repairs explain the two pumps. A heading that
asks why should have an answer supported by the records. Where only the
operation is known, describe how it works. Keep emergency actions short and
easy to find.

Write natural active prose with connected ideas. Cut repeated words, choppy
fragments, generic filler, self-evident disclaimers and unnecessary caveats. Prefer
“send text messages” in narrative; use “text” as a verb when natural, especially a
short command instruction. Keep terminology consistent across guides, controls and
messages. Plain language is not a judgment about the reader's education; avoid
patronizing explanations or sacrificing useful technical accuracy.

Aim for practical understanding in three seconds for a warning or ordinary control.
Short onboarding explanations can take longer when readers have adequate time to
observe. Say what matters, whether action is needed and what action is useful.
Lead homeowner messages with the practical effect, not the electrical equipment
state; retain actual equipment labels when someone needs to locate and operate a switch.
Put secondary technical clues after a blank line at the bottom of a monitor-health
message, below elapsed time, including combined reminders. Do not let background detail obscure urgent action.
Monitor-health notices name the unavailable function and never claim the septic
equipment is unaffected by an unknown communication failure.

Keep printed guides self-contained. Put common and frequent responsibilities before
infrequent tasks and group related instructions. Keep the Septic Monitor Guide separate
from the Installation & Service Guide. Start the Septic Monitor Guide with the usefulness
and limits of Lakeside monitoring on its own. Show how an owner can check from
home before a visit or guest arrival. Then cover contacts, subscribing, routine
requests, responding to problems and local Wi-Fi. Make clear that a healthy Lakeside
report does not establish conditions at an unmonitored Sand Filter. Introduce the
optional Sand Filter monitor and the added benefits of paired operation in a
separate section after explaining the first installation. Show the equipment,
what the signals mean and how to check a repair. Distinguish existing equipment
from proposed additions. The optional section can refer to the wider binder.
Keep the core guides usable without any references to optional guides.
Save the monitor numbers as separate contacts when both are in service; do not
put the monitors in a group conversation. Keep a brief text-administrator reference
in the Septic Monitor Guide. Put protected access and commissioning in the service guide.

Both monitor guides should be concise and task-focused, not message catalogs.
Use a few examples to demonstrate valuable capabilities or explain an otherwise
unclear message, especially when interpretation affects a decision. Do not explain
self-evident texts, confirmations or internal timing and recovery rules unless
they matter to the reader's task. Encourage ordinary use and convenient coordination
without making subscribers study the monitoring system. Keep optional monitor material
together and mention it elsewhere only when materially useful. Keep essential
owner/guest instructions independent of installer/developer guides.

Describe annual service as what owners arrange, expect and discuss with a plumber,
not a technician's exhaustive checklist. Screening questions ask about past
experience, including relevant access conditions. Use action-oriented wording.
Keep casual homeowner observations brief and practical rather than turning them
into technical inspections or lists of hypothetical hazards.
The current operating guides and engineering records determine the service scope;
do not invent inspection criteria, liability policies or annual pumping mandates.

## Set the Right Level of Concern

Begin with normal operation: the system usually works well. Explain its physical
extent, shared responsibilities, annual maintenance and prompt problem resolution
without making ordinary ownership sound precarious. Faults matter because of
shared dependence and nearby homes/the lake. Describe the monitor as an early
warning aid, never as proof that pumps work, a repair occurred or the system is safe.

For urgent advice put the action first, using the accepted requirements and observed
signals. Keep “Limit water use,” stopping all water use, and cautious resumption
distinct; do not vary equivalent advice between warnings, reminders and STATUS.
Use “all homes” or “other households” in warnings rather than a fixed home count.
Actual counts remain in technical records and recognizable site descriptions where
useful. Explain quantities through familiar showers, flushing, dishes and laundry;
round approximate measurements appropriately, avoid needless “roughly,” and never
turn uncertain capacity comparisons into guaranteed individual allowances.

Equivalent conservation advice uses “Limit water use.” Describe an ended condition
with “has ended” or the actual restored observation, not “has cleared.” Use “These
problems may still need attention:” when recovery is not established. Reserve
“all-clear” for qualified final recovery and “clear” for deliberate history erasure.
Do not infer an unseen raw float position, motor operation or repair from a panel
signal. Sensing and recovery criteria remain in the technical requirements.

## Reproduce the Guide Set

For generated septic guides, set PDF typography, colors, spacing and margins in
[the PDF appearance settings](septic/docs/guides/pdf-style.ini).
The Site Orientation and Field Guide uses native Writer styles in its editable
source to retain the approved layout when exported.
Build reader editions using the [guide instructions](guides/README.md) and retain editable sources.
Apply page limits only where specified for the particular guide. Keep readable type
and useful whitespace without
unnecessary bottom gaps, split tables, clipped content, duplicate section headings
or an isolated line stranded after a page break. Use properly capitalized headings,
concise bullets and restrained bold emphasis. Tables should aid comparison or
provide a familiar contact/service reference, not fragment connected explanations.

Use actual equipment photographs, realistic references or simple accurate
illustrations where they help. Put the common route illustration early where the
system's distributed layout matters. Captions must look distinct from body text
and align with the image's margins; follow the existing italic/right-aligned caption
style. Floats and lists illustrating a float tree run from top to bottom. Never
invent wiring, physical placements, measured dimensions or sensed behavior for a
cleaner picture. Use conventional trade diagrams and current engineering sources.

Contacts use consistent table layouts, practical cell widths and separate name/phone
fields, with Date rather than Updated. Use Primary Contact and Backup Contact for
the shared handout. Provide the approved write-in spaces instead of fabricating
names, numbers, passwords or contact order. Keep current and retired service entries
clear; do not turn issued guides into transient status registers or maintenance logs.
Contact placement and row counts follow the particular guide's approved structure.
Keep the ordinary manual opening useful to a prospective buyer without creating a
separate realtor section, sales handout or unsupported condition/lifespan claim.
Do not identify the project owner personally or use that real name in examples;
use fictional examples and actual service-contact names only where needed.

Current guides replace superseded field documents as confirmed facts are incorporated.
Describe the installed arrangement and the work the reader needs to do. Keep
revision history out of current field instructions. Record test results where
they inform verification.
Do not require old notebooks or append their obsolete sheets. If a still-needed
historical datum is cited, incorporate its supporting record or faithful reproduction
and identify the relevant appendix entry; never refer readers to an absent scan.
Distinguish field-test results, independent measurements and open verification. Supporting evidence should not overwhelm the concise trade
reference. Remove explicitly obsolete copies and references once their needed information
is incorporated. Do not create historical archives solely to preserve superseded
material; retain evidence only while it has a current engineering purpose.

Use section names for cross-references. Never type manual page numbers; use numeric
references only when the builder resolves section anchors automatically. Use relative
Markdown hyperlinks for repository paths where useful; link published materials and
identify ignored build outputs as local-only. Commands/configuration literals stay
inert code. Reading or following document navigation must not mutate project state.
After a build inspect affected layout, appendix targets and embedded drawing revisions;
checksums establish freshness, not factual correctness or hardware acceptance.

## Cellphone Message Presentation

Keep message wording and complete report assembly in the existing shared owner,
not duplicated in operational or station-specific modules. Equivalent observations
must select the same condition/advice entry, not merely two similarly worded keys.
Reuse common evidence and presentation across text and web whenever the information
is equivalent; retain justified detail, identity and interaction differences.
No internationalization framework or phrase dictionary is required. The
[message-presentation reference](septic/docs/engineering/cellphone-message-presentation.md)
owns the implementation boundaries, freshness, delivery and testing contracts.

Preserve distinct purposes: brief warnings and subscribed weekly updates, compact
requested STATUS and its longer STATUS DETAILS report. Weekly updates explain the routine information
the reader requested; they do not suggest a problem by their existence. Include
complete, useful production-generated interaction examples in the section where the
message is discussed, rather than an isolated examples collection. Use realistic
established activity and the fully installed expected configuration. Explain
inspection/test messages and monitor-only concerns distinctly from septic faults.
Clipped diagnostic excerpts may omit demonstrated repetition when clearly identified.

In guides, display complete replies in shaded, reduced but readable monospaced
blocks; visibly distinguish user-sent commands from prose and replies. Apply the
agreed message typography to examples even inside lists. Project-owned simulator
and web displays use readable message fonts; exact screen sizes and pixel metrics
remain interface specifications. Actual SMS uses the receiving phone's native font
and Unicode icons; do not introduce platform detectors or pretend SMS controls fonts.

Keep report headings unindented, indent continuation lines two spaces, and separate
sections with a blank line. Do not repeat a station name, report heading, signal or
healthy link age unnecessarily. LIST peer rows are not report continuations. Label pump
totals Starts, Runtime and Average per start, using the configured station timezone
for human dates and an explicitly labeled UTC fallback if needed. Explain current
signals in ordinary terms; use float names only when supported, and avoid S1/S2,
pin numbers or unexplained “latched/dose” in homeowner diagnostics, including STATUS DETAILS. Do not imply a
currently asserted signal is a past event or an instruction to manually empty a tank.

Start homeowner summaries with NORMAL, SERVICE NEEDED, LIMIT WATER USE,
STOP WATER USE or MONITOR PROBLEM. Keep healthy summaries brief. Name the septic
tank when its level needs attention. During brief extra pumping omit elevated-level
advice until the [warning criteria](septic/docs/requirements/requirements.md#monitoring)
are met. Put “INSPECTION TEST” before the
simulated warning.

### Tone in SMS

Explain the observation and what needs attention. Let neighbors coordinate help.
Frame options as choices. Keep urgent water and well restrictions explicit and
courteous. Preserve uncertainty about the cause and name a pump only when
the evidence identifies it. Give the configured destination number with a
suggestion to text another station.

### Station Headings in SMS

Start each human-facing SMS with one heading. Prefix it with the optional site name. Use Septic Monitor for HELP and LIST and Weekly Update for check-ins. Use the
fixed role name of the station the message describes, including when another
monitor delivers it. For a reply or progress update, use the responding station
unless it reports on both stations. Use “Septic System” for paired STATUS and
STATUS DETAILS headings. Keep section labels where
they attach readings to the right station. Use station names in the body only
where they clarify which equipment, link endpoint or command destination is meant.
Put urgent advice and inspection or service labels immediately below the heading.

Render the heading once in the shared SMS formatter, including for text refreshed
before sending. Relays deliver the finished message with the source heading.
Machine-only inter-monitor frames and self-test tokens bypass the formatter.

Keep each HELP explanation within 24 characters after two spaces of indentation.
Put the command on its own line.

### Subscriber List

Start a populated list with “🕒 Weekly updates” and a blank line. Omit the
count. Use “No subscribers.” for an empty list. List each person once. Put subscribers first, then a blank line and
“Administrators” above any administrators. Omit empty groups. Use a clock or
a blank Unicode slot before each name. Preserve “(you)” and duplicate-name
guidance. PDF examples may substitute the clock symbol. Public/private
number visibility and contextual identity are governed by the access/interface
specification, not by a new audience assumption.

## Simulator and Mobile Explanations

Introduce what the picture represents and what its parts do before controls or
unexplained flow/timing terms. Connect it to recognizable homes, explain pumps
moving wastewater from this tank uphill for treatment, and describe floats as the
water-level triggers. Present monitoring as a proposal, not installed equipment
or a prior HOA consensus. Offer an engaging, obvious next action without homework,
time pressure or intimidating blocks of text. Preserve diagnostic capability.

Permanent tooltips must remain useful after the introduction is forgotten. Keep
hover help on desktop simulator elements; custom monitor pages are for touchscreen
use, with visible labels and brief tap-accessible explanations rather than tooltips.
Unknown readings must look different from UP/DOWN without implying a failed float.
Show browser/simulator control references as small, inert button-style labels,
subordinate to real controls; avoid repeated “button” or unnecessary “Press.” Make
clear that the simulated cellphone represents ordinary texting/browser interactions.
Do not add simulator concepts to installed-system or trade instructions.

### Septic Monitor Audience and Shared Context

The [Target Audience Profile](docs/audience-profile.md) is the only audience source.
This heading preserves older links; it contains no separate profile.
