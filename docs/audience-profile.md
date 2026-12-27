# Target Audience Profile

This is the single authoritative description of the people who use Sun Chelan Shores
Shared Infrastructure documentation, messages and software. It covers both systems
and the optional monitors. Use the [Writing Style Guide](../style_guide.md) for
communication rules. Technical requirements, access permissions, installed facts
and verification status belong in their engineering records, not these profiles.
Link here rather than copying a profile into another file. One person may occupy
several roles; a role or HOA office does not itself grant technical privileges.

## Homeowners and HOA Representatives

Sun Chelan Shores is a small HOA whose homeowners generally recognize one another, use a
group message list for HOA matters, and discuss common topics at an annual
in-person or video meeting. About half the members are officers. Assume educated,
capable adults with no engineering training or prior knowledge of the proposed
monitors. Some have only used municipal sewer systems or have never visited the
Sand Filter. They may have read a guide and forgotten it.

Homes are used by owners and guests and may occasionally accommodate unfamiliar
visitors. Owners can be a multi-hour drive away when a problem occurs. Their
priorities are dependable shared infrastructure, protecting family visits, avoiding
surprise repair costs and arranging timely professional service. They need to
recognize normal operation, understand a warning quickly, decide whether anyone
needs to act or visit, and coordinate without everybody or nobody contacting help.
General HOA finances, elections and unrelated administration are outside this project.

The printed notebook may be the only material an owner or HOA officer ever
sees. Someone who has never heard of GitHub may inherit the notebook with
the house and later lend a section to a visiting contractor. See the
[homeowner notebook requirement](project-principles.md#make-the-homeowner-notebook-self-contained).

An HOA representative may maintain the infrastructure documents without developing
monitor software or knowing electrical design. They need an obvious published-guide
index, ordinary editable sources and a straightforward build and review process.
Reading and editing ordinary documents must not depend on development tools.
Prospective home buyers may also receive the HOA manual; they need an accurate
account of normal reliability, shared responsibilities and maintenance.

## Guests and First-Time Visitors

Assume no knowledge of the system, private house-numbering conventions, HOA
arrangements or monitoring. A visitor may be staying with an owner or occupying
the home independently. They need to recognize an alarm's location, understand
what it means, know what to do and find a primary/backup contact immediately.
The shared handout also serves homeowners; it must not depend on guest-only
ownership or management assumptions. Do not assume a visitor receives monitor texts.

## Monitor Subscribers and Administrators

Most subscribers are homeowners, but the maintaining plumber may subscribe and
may have text-message administrator permission without being a homeowner.
Homeowner-facing messages must remain useful and respectful when a professional
is listening in. A subscriber is not necessarily an owner, officer, administrator
or person currently on site. Do not assume a message was read merely because it
was sent or a person subscribed.

Homeowners may use Lakeside monitoring alone for an extended period. They need
to understand which equipment is being watched and what they gain if monitoring
is extended to the Sand Filter. Their existing group is useful for coordination.
Readers normally interact through text messages and may discover the local Wi-Fi
pages only when on site.
They may switch between text and browser views while investigating one problem.
Some recipients can interpret technical clues; most need a clear practical meaning
first. Exact routing, access permissions and command availability remain technical
requirements, not assumptions established by this profile.

An administrator is a trusted person managing subscriber or monitor functions,
not necessarily an equipment specialist. They need concise explanations of the
purpose and consequences of restricted actions. Distinguish text-message
administrator permission from service access and cellular-modem credentials using
the current access specification; do not assume expertise from the title.

## Maintaining Plumber and Other Trades

An HOA member contracts directly with the visiting service crew. Expect experienced
tradespeople qualified for their assigned plumbing, septic, pump or electrical work.
They may be arriving for routine service or troubleshooting and may never have been
to Sun Chelan Shores, read a project guide or used the optional monitor.

On arrival, they need to know where to enter and stage, how to find the equipment
and controls for their task, and how work or a fault in one system can affect the
other. They may be looking up an exact panel label or equipment model on a phone
while standing at a control panel or looking for a buried junction box. Access
depends on the recorded site-access and property-owner notification arrangements.

For out of the ordinary more in-depth maintenance, the technician needs physical
orientation, tank sequence and layout, approximate pipe routes and
elevations, hydraulic limits, float settings, valves, filters,
serviceable components and relevant operating observations. The guide supplies our
system's particulars rather than teaching the trade or prescribing an exhaustive
sequence of work and recordkeeping.

A licensed electrician or appropriately qualified technician needs authoritative
circuit and wiring drawings. Understands conventional electrical documentation; does not
know our modified panels, local labels or custom monitor.

### Installer and Monitor Service Technician

Needs recognizable equipment and connection diagrams, exact control/terminal labels,
physical installation and local-access steps, setup/replacement/recovery procedures,
and the meaning and limits of a successful check. Probably a trusted
HOA technical helper with software-development experience. They may receive a
factory-new cellular router and have no experience with its firmware or our
monitor. They may use current vendor documentation or an LLM to help with generic
router configuration; they should not have to infer our installation's settings
or requirements. A visiting trade needs only enough Wi-Fi and interface guidance
to do the work; their time is important and they have no innate interest in the
monitor.

## Simulator First Launch

Use the homeowner background above. A recipient may have received a brief
“check it out” invitation without any previous HOA discussion of monitoring.
They know this concerns the shared septic system but may not know what the package
is or why to try it. Assume curiosity, skepticism and limited patience for an
unfamiliar passive screen; technical terms and unexplained controls are barriers.
They want to see what proposed monitoring would look like on their cellphone,
and how it could help when the system develops a problem.

Returning users may have forgotten the introduction. Trades and technically curious
owners still need full diagnostic access. This homeowner onboarding context must
not redefine the audiences for technical guides or installed monitoring behavior.
The [simulator reference](../septic/docs/engineering/simulator-introduction.md)
owns the actual first-launch sequence and controls.

## Developers and Future Maintainers

Expect a future LLM to help maintain the project. Assume the person checking
its work can read junior-level Python, use ordinary tools and follow a test.
They may be unfamiliar with the equipment, concurrency or the original
conversation. Give them enough context to work independently. They need current
requirements, architecture, interfaces, source ownership, design rationale necessary to change the system,
reproducible development/deployment procedures, verified status and explicit limits.
No access to private assistant state or the original workstation is assumed.
These readers differ from HOA representatives editing ordinary documents and from
trades maintaining physical equipment. Do not mix their software internals into
routine owner or plumber instructions.

## Freshwater Scope

The same homeowner, visitor, trade and maintainer distinctions apply to freshwater.
No freshwater-specific operating facts, monitor design or cross-system interfaces
are established here. Add audience-specific context only when evidence supports it.
