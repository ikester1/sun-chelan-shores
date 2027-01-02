# Project Principles

One maintainer looks after the project for our four households. Keep the
records and tools useful to the next person who takes on that job.
Require a record, date or second review only when it serves a specific
maintenance, safety or recovery need.

## Match Engineering Effort to the Consequences

Design for dependable operation over many years with one volunteer
maintainer. Favor failures people can recognize and recover from, and
repairs the next maintainer can understand.

For each proposed change, consider how often the problem is likely to
occur here, who it affects, how long it could go unnoticed, whether it
clears on its own and what recovery costs. Weigh the benefit against the
work of implementing, testing, explaining and maintaining the solution.

Give priority to misleading advice, prolonged loss of monitoring, loss of
important records and avoidable trips to the site. An occasional duplicate
text or brief delay may be acceptable if people still receive the right
instructions in time. Prefer a small fix for a demonstrated problem.
Keep effective, inexpensive safeguards. When a decision depends on field
measurements, identify what to measure before adding complexity.

Preserve electrical safety, drinking water protection, privacy, regulatory
obligations and approved operating requirements. Propose any change to a
requirement explicitly. A review finding becomes backlog work only when
the maintainer agrees to pursue it.

## Maintain with an LLM; Keep the Project Independent

Expect LLM assistance with investigation, implementation, coordinated
documentation and verification. Keep the steps understandable to a junior
Python developer. Choose familiar Python, descriptive names and a direct
path from input to decision to output. When a lock, retry or device limit
makes a step less obvious, explain the reason where the decision is made.
Show how to exercise it in a focused test. Preserve the safety properties
when simplifying code.

Use the [maintainer walkthrough](maintenance.md) to try a change from a
fresh start. The assistant is a maintainer's tool, not
the authority on requirements, installed equipment or acceptance. Use editable
text, Python, KiCad, conventional command-line tools and documented formats;
keep supported entry points callable by hand.

Assume each conversation starts fresh. Keep approved constraints, sources,
provenance, rationale, reproducible checks, known limits and open work in
the project. Document how to obtain external tools. Keep secrets and private
live data outside Git.

A future maintainer must be able to check a decision without the original
assistant, conversation, account, cache or vendor service.

## Give Each Record a Clear Job

Keep approved requirements, implemented behavior, design decisions, and verified
hardware evidence distinguishable. A requirement says what should happen. Code
and tests show what a revision does under the conditions tested. Field records
establish what is installed. When those records disagree, describe the conflict
and its consequences before changing either. An offline result cannot qualify
a physical installation. See [Documentation Authority](authority.md) and the
[Hardware Configuration Register](../septic/hardware/README.md).

## Preserve Sources and the Reasons Behind Them

Keep editable guides, schematics, requirements, fixtures and procedures in
version control. Retain a scan, drawing or rejected option when it explains
a current constraint, resolves uncertainty or prevents a likely mistake.
Record its date, revision or source where known. Link to the evidence from
current instructions. Remove obsolete copies once useful facts are preserved.

Treat prepared appendices and cleaned scans as build inputs when they cannot
be reproduced. Keep disposable exports, packages, previews and raw logs in
build/, dist/ or local test storage. See [Documentation Authority](authority.md)
for tracked reader copies.

## Make Verification Repeatable

Add a test when it protects a distinct requirement, failure mode or regression.
Extend existing coverage when practical. Verify behavior at the lowest level
that establishes the requirement. Repeat the check at another level only when
that level introduces a distinct risk.

Use [local verification](../septic/docs/development.md#github-checks) for the
outgoing changes. Check links for documentation, printed pages for guides,
and drawings against their electrical evidence. Run the broad suite for
monitor or simulator behavior. Reuse passing checks on unchanged inputs.
Save delivery builds and installer acceptance for releases. Use GitHub for
independent quality checks, compatibility and clean installations. Keep the
[full portable suite available on request](../septic/docs/development.md#github-checks).

Document the commands and dependencies needed to build guides, test the shared
logic, package both targets, and deploy or recover the native monitor. Verify
from an isolated source tree and check the contents of the actual delivery.
Every checkout must yield identical source bytes on Linux, WSL or Windows, so that
fingerprints and checks agree in either environment; the repository line-ending
attributes enforce this.
Regenerate embedded schematic views from their KiCad sources. Keep checks rerunnable
rather than archiving their results. Exercise hardware-specific behavior on the real equipment before
relying on it in service. See [Development](../septic/docs/development.md) and
[Deployment](../septic/docs/deployment.md).

## Write for the Person Doing the Work

Use one [audience profile](audience-profile.md) and one
[writing style guide](../style_guide.md), with links instead of local copies.
This keeps reader assumptions and communication rules consistent across systems
and tools while allowing the technical references to retain their necessary detail.
Editable templates reproduce the approved document formats. Optional monitors must
not become prerequisites for understanding or maintaining the infrastructure.

## Make the Homeowner Notebook Self-Contained

Give each household a short, loose-leaf notebook covering both shared systems.
An owner taking over HOA responsibilities should be able to use that copy alone
to understand the equipment, arrange routine care, respond to problems and
give visiting plumbers and electricians the information they need. Assume no
internet access, installed monitor, familiarity with GitHub or help from the
original maintainer.

Explain where to find the GitHub project and editable originals, how to obtain access
or recover a complete copy, and how to revise, check and replace sections in
every household's notebook. Keep these instructions separate from ordinary
operation and service.

## Keep the Installed System Understandable

The septic monitor observes a working septic system. It has no authority to operate
the pumps. Share monitoring rules, message handling, and recovery behavior
between the simulator and the installed target so tests exercise the logic that
will run in the field. Put simulation controls and acceleration at the simulator
boundary. Prefer a small, clear implementation a maintainer can diagnose
without a trip to the site. Adopt new dependencies or abstractions when they
solve a concrete problem and their failure modes can be explained and tested.
Reuse existing tools before adding a build system or framework.
