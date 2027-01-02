# Shared Infrastructure Maintenance

## Match the Work to This Project

Assume one technically capable volunteer does the work, often with an LLM.
Start with the simplest solution for the way we actually work. Before adding
roles, tools, steps or exceptions, name the likely problem here and why the
extra work is worthwhile. Keep essential safety checks. Write instructions
in work order and explain each precaution where it matters.

## Start Here

The [maintainer walkthrough](docs/maintenance.md) gives a fresh assistant
and a junior Python developer a place to start. The [homeowner notebook](notebook/README.md) is the
main deliverable for households. [Optional monitoring](monitoring/README.md)
has its own software, hardware and field checks.

Use [README](README.md) for navigation and [TODO](TODO.md) for unfinished work.
Follow [Project Principles](docs/project-principles.md),
[Documentation Authority](docs/authority.md), [Audience Profile](docs/audience-profile.md)
and [Writing Style Guide](style_guide.md). Septic work also follows
[septic/AGENTS.md](septic/AGENTS.md); freshwater starts at [freshwater/README.md](freshwater/README.md).
For controller exhibits use [Electrical instruction and failure analysis](septic/docs/requirements/electrical-instruction-and-failure-analysis.md).

Keep approved requirements, software behavior, installed facts and proposals distinct.
Use code/tests for software behavior, the hardware register and field evidence for
installation facts, and KiCad for drawn parts/connections. Preserve supporting
sources, fixtures and unresolved discrepancies. Keep credentials and live site data out of Git.
This is the public `sun-chelan-shores` project. Treat every tracked file and
commit as publicly readable. Check new scans, thumbnails, exported documents
and metadata for private details. Follow the [source policy](docs/authority.md#sources-for-sharing)
when consulting the private records. Never import a predecessor's Git history.

## Working Checkout and Git

Work on `main`; use no routine branches, worktrees or stashes. The Windows desktop
copy is for independent checks/build validation, not project edits.
Investigate unexpected changes or divergence before altering history or discarding
work. Use the canonical checkout for commits/pushes and compare local/remote main
before pushing. Report actual access errors; do not assume access is unavailable.
Remove redundant stashes only after their work is committed.

## Verification Scope

Run focused checks and rebuild affected outputs. For an authorized push,
fetch and compare `origin/main`, stage the intended changes and run
`make -C septic verify`. Use this same check during development to reuse
passing tests. The [verification rules](septic/docs/development.md#github-checks)
select tests from the whole outgoing change. Reserve distribution numbers,
delivery builds and installer acceptance for releases or explicit build requests.

Confirm the pushed revision and report promptly. Let GitHub checks finish
in the background unless asked to wait. Report any failures you see and
check outstanding results when returning to the project.
Assess reasoning effort before work. Recommend Extra High
and ask for the setting change when complex engineering or independent safety
verification warrants it, not for routine edits.

For Python changes follow the [review rules](septic/docs/development.md#review-a-python-change).
Protect improvements in complexity, purpose explanations and type coverage.
Write Python a junior developer can follow. Show the maintainer how to
trace a representative input, the decision and the test that checks it.
Use `make -C septic quality` for a requested extended check. GitHub runs the
same checks on pushes to main and pull requests. Fix new violations at their source.

## Documentation Navigation

Keep links read-only and check affected targets after moving content. Use
[Published Guides](guides/README.md) for reader PDFs and build commands. Keep
editable sources, reader copies and temporary previews distinct. Keep the
[complete notebook](notebook/sun-chelan-notebook.pdf) linked from the main README.
For notebook changes follow [replacement checks](notebook/README.md#make-a-replacement),
including the printed index and private pages. Follow the style guide's navigation conventions.

## Guide Updates

Follow [Behavior and Guide Reconciliation](docs/authority.md#behavior-and-guide-reconciliation)
when a guide edit is reported or work affects guides. Rebuild affected guides
and checksums locally unless asked for a draft or review only.

## Documentation Reconciliation

Each fact has one authoritative owner; link rather than copy. TODO owns the active
backlog; system status records only the present state and limits. Hardware checks
and useful field results stay in the system checklist or register. Do not create software test archives, session logs, pre-release
changelogs or archives of obsolete instructions. Preserve evidence with a current
engineering purpose; remove superseded text after extracting needed facts.

## Durable Decisions

Complete the requested work, including its checks and documentation.
Respect requests for review or investigation only.
Ask before adopting a new standing rule and put it in the existing guidance once agreed.
Report what changed, what you checked and any remaining problems.
Keep project files sufficient for a future maintainer without chat history.
Search Reddit when useful; use primary evidence and controlled tests for specifications.

## Commit Messages

Explain the concrete change and purpose concisely; add a body for material limits.
