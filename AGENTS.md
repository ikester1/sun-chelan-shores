# Shared Infrastructure Maintenance

## Start Here

The [maintainer walkthrough](docs/maintenance.md) gives a fresh assistant
and a junior Python developer a place to start. The [homeowner notebook](notebook/README.md) is the
main deliverable for households. [Optional monitoring](monitoring/README.md)
has its own software, hardware and acceptance requirements.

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

Choose coverage using [Make Verification Repeatable](docs/project-principles.md#make-verification-repeatable).
Run focused checks and rebuild affected outputs. Follow the [local and GitHub checks](septic/docs/development.md#github-checks)
when preparing an authorized push. Outside push preparation, full suites and
isolated full rebuilds need substantial changes or an explicit request. Do not repeat passing
checks without a reason. Assess reasoning effort before work; recommend Extra High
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

## Guide Impact Communication

Apply [Behavior and Guide Reconciliation](docs/authority.md#behavior-and-guide-reconciliation)
when the owner reports a guide edit or approves work affecting guides.
“I updated a guide Markdown” starts that workflow. Build affected guides and
checksums locally unless asked for a draft or review only. There is no
separate publish step. Report changed and reviewed-unchanged guides, freshness,
visual inspection, discrepancies and deferred work separately. Commits,
pushes and Windows releases need separate authorization.

## Documentation Reconciliation

Each fact has one authoritative owner; link rather than copy. TODO owns the active
backlog; system status records only the present state and limits. Hardware checks
and dated field results stay in the system checklist/register. Keep the handoff a
short entry point. Do not create software test archives, session logs, pre-release
changelogs or archives of obsolete instructions. Preserve evidence with a current
engineering purpose; remove superseded text after extracting needed facts.

## Durable Decisions

Once the owner agrees to a phase's scope, implement it unless they request investigation only.
Start each phase by stating its name, objective, planned work and expected outcome.
Keep separate approval for commits, pushes and releases. New lasting preferences need owner approval. Flag a proposed new
rule and ask whether to preserve it; once approved, update its existing authority.
Maintain approved rules, TODO/status and hardware checks as part of normal work.
Keep project files sufficient for a future maintainer without chat history.
Search Reddit when useful; use primary evidence and controlled tests for specifications.

## Commit Messages

Explain the concrete change and purpose concisely; add a body for material limits.
