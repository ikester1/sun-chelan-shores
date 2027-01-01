# Project Working Instructions

## Start Here and Authorization

Follow [root instructions](../AGENTS.md), then [status](docs/status.md),
[active backlog](../TODO.md), [requirements](docs/requirements/requirements.md),
[decisions](docs/decisions/decisions.md), [hardware register](hardware/README.md)
and [PARTS](PARTS.md). Use [Development](docs/development.md) for commands.
For controller/troubleshooting exhibits follow
[Electrical instruction and failure analysis](docs/requirements/electrical-instruction-and-failure-analysis.md).

Stay within the requested scope and update affected packages.
Never infer deployment, hardware acceptance or a release from an implementation
approval or protocol number. Never shut down the computer without a request.

## Engineering Judgment and Review

Apply the [project tradeoffs](../docs/project-principles.md#match-engineering-effort-to-the-consequences)
to the [intended operating environment](docs/requirements/requirements.md#intended-operating-environment).
Distinguish reproduced defects, plausible operational risks, unverified
hardware assumptions and theoretical edge cases. Explain the consequence
for these households and the cost of adding code, state, synchronization,
dependencies or maintenance.

Separate fixes worth making now from decisions awaiting measurements and
risks worth accepting. Recommend leaving behavior alone when the benefit
is small. Say what evidence would change that recommendation. Keep risks
the HOA has accepted distinct from proposals still under review.
Preserve working behavior and test coverage when simplifying software.

## System and Hardware Boundaries

The monitor observes existing controls; it never operates or inhibits pumps.
No Lakeside intrinsic-safety circuit may be tapped or loaded. Follow the
[signal-evidence requirements](docs/requirements/requirements.md#signal-evidence-for-monitor-behavior)
and [panel sensing reference](docs/engineering/panel-sensing-capability-review.md).
Use measured controller requests/demand/supply; simulator depth, motor state and
timer phase are not native observations. Pump inputs indicate motor current, never rotation or flow. Local lamps and panel meters remain contactor-fed.
Keep TEST substitutions separate from actual acquisition, totals and problem history.
Use the approved correct-alternator operating assumption; do not invent feedback.

For bench fixture work, follow the [fixture instructions](bench-fixture/AGENTS.md).

Use the approved per-pump current switches. No UPS, LCD/menu or replacement controller is part of this design.
The current cable, selector, station pickoffs and ordering states are owned by PARTS,
the hardware register and the linked KiCad sources. Preserve selected/ordered/
shipped/received distinctions; unknown remains unconfirmed. Prefer DigiKey, then
Newark unless a concrete cost/availability reason supports another standard supplier.
Use [image conventions](docs/engineering/monitor-image-conventions.md) for illustrations.
Actual clock, temperature, carrier, wiring and power-loss gates remain in the
[hardware checklist](docs/engineering/hardware-bring-up.md).

## Common Code and Target Product

Put shared rules, parsing, protocol assembly, recovery and storage formats in core/;
put OS/device integration in targets/<target>/. Ship one adapter, never copied core.
Keep simulator clocks, physics, UI and bounded inspection outside native packages.
Before a shared refactor, explain its independent benefit, complexity/risk, native
resource impact and checks. Flag designs that harm sharing or burden native operation.
Give each function or method a concise purpose comment or docstring. Follow
[the Python review rules](docs/development.md#review-a-python-change) and
[type new public interfaces](docs/development.md#incremental-type-checking).
Follow [runtime ownership and synchronization](docs/architecture.md#runtime-ownership-and-synchronization). For changes to shared state, identify its lock owner, persistence/admission boundary and controlled concurrency regression before coding; verify each independently. Do not use the paired simulator as evidence of native thread safety.

Use the existing [cellphone presentation owners](docs/engineering/cellphone-message-presentation.md)
and [shared text/web assessment](docs/architecture.md#consistent-text-and-web-evidence).
Preserve the text baseline; ask before changing behavior or adding a duplicate path.
Keep diagnosis/authorization/routing with their current owners, and preserve justified
station differences. Use existing installation names, role IDs and bounded state.
No new message-history store, receipt ledger, worker or abstraction without a need.

Read the [protocol reference](docs/engineering/inter-monitor-protocol.md) before wire
changes. Core owns framing/reassembly; pduSMS owns long human-text submission and the
native hook owns reception. No competing inbox consumer, public router-control
allowlist or shell-expanded message text. Use the single six-word receive model.
Optimize complete transaction segment counts, including replies/retries, not merely
character counts. Preserve source-rendered notices, Lift acceptance and timed Sand Filter fallback,
restricted audiences and existing queue supersession; never relay a relay.

Flag any cost the simulator adds to the native monitor. For a code size
comparison, use [code_sharing.py](tools/code_sharing.py) on shipped core and
adapter code. Count scripts and HTML separately.

## Verification and Documentation

Follow [verification scope](../AGENTS.md#verification-scope) and the
[build requirements](docs/requirements/requirements.md#architecture-storage-and-longevity).
Use focused checks for routine edits. Follow the [verification split](docs/development.md#github-checks)
for bounded suites, hosted checks and release acceptance.
Enforce [router Python compatibility](docs/development.md#router-python-compatibility)
with Ruff FA102 and the required local Python 3.9 check before pushing shared
or native changes. Retain the independent GitHub checks.
Run browser tests for affected browser behavior and build acceptance on private
ports and data, never live 8088/8089 or runtime files. Keep RUF100 and explain
narrow suppressions. Native package acceptance
inspects the delivered files and runs bundled units without simulator imports.
Use existing compatibility/malformed/recovery tests, not only newest/newest exchanges.

Never run multi-year scenarios or `--include-multi-year` without fresh explicit
permission. [T1–T10](docs/engineering/on-request-testing.md) are optional, not routine
build checks; show the menu on request. Do not profile performance unless asked.
Browser checks do not prove Windows outer-window movement; retain manual acceptance.

Keep sources, evidence and reproducible inputs. Use
[Documentation Authority](../docs/authority.md), the impact map and focused guide
checks. Follow the [guide build instructions](../guides/README.md#update-the-published-septic-guides).
Package the verified reader PDFs from `../guides/` on every target. Keep previews
out of deliveries. Report results in chat, not dated software verification files. Audience and
writing rules belong only to their shared owners. Native monitor guide links download PDFs; the simulator Guides dialog opens PDFs in separate browser tabs, without a custom viewer.
Preserve tested terminal quotations and source paths when condensing references.
For a KiCad upgrade, reported version mismatch or change to the approved
version, recommend a
[manual GitHub portability check](docs/engineering/kicad-portability.md#version-changes).
Confirm the workflow tests the intended version. Never change the approved
version or electrical baselines automatically.

Wiring changes require coordinated KiCad/source/output updates and editable drawing
links; do not maintain an independent wiring specification in prose or renderers.

## Simulator Start/Stop Requests

Use only `./start_simulator --non-interactive` for ordinary start requests. If it
prints APPROVAL_REQUIRED, ask its question and use `--replace` only after approval.
After verified executable implementation or a build affecting simulator back-end
inputs, restart automatically with `./start_simulator --non-interactive --replace`
and verify both stations. This standing permission covers development only.
Use `./stop_simulator` for stop requests; do not kill browser windows.

Fresh runs reset simulated totals, events, water, clock and test link faults while
preserving subscriptions, pairing and site settings. Native durable meters retain
their own policy. Virtual monitor reboot preserves simulator link faults.
Give only the clickable Septic System Simulator link after implementation/builds;
give cellphone links only if requested. Do not open UI automatically. When opening
is requested, use the system default external browser, not the Codex browser.
Use **New Cellphone** for a compact popup. The /phone-launch page directs
users to that button. Do not add window-sizing hacks.

Exact startup, Preview/tour, phone picker, panel display and clock behavior belong
to the [simulator contract](docs/engineering/simulator-introduction.md) and
[physical model](docs/engineering/virtual-physical-system.md). Preserve common
development/Windows behavior; keep OS-only integration at the host boundary.

## Software Revisions and Distribution

For protocol.target X.Y, follow the [protocol numbering rule](docs/requirements/requirements.md#protocol-simplicity-sms-budget-and-release-numbering)
for X. Advance Y independently for affected executable targets, including
simulator HTML/CSS. Documentation, comments, formatting and rebuilds do not
advance Y. Never reset Y.
Builds freeze the selected target's metadata. Released wire schemas retain their meaning; unreleased development formats may be replaced without preserving obsolete codecs. Monitor archives are not supported; acquisition settings are release data.

Build/verify Windows setup once when finished work affects delivered simulator
inputs or bundled HOA/Monitor PDFs. Preserve runtime data on upgrade; explicit
uninstall removes only simulator-owned data. Keep required installer-created
shortcuts separate from development shortcuts. After a replacement installer
passes, remove identified obsolete setup/checksum artifacts from known output
locations, preserving the current installer, designated copies and unrelated files.

Distribution numbering changes only for an authorized qualifying GitHub push.
For every authorized push, fetch and compare the destination, stage intended
new files and rebuild affected inputs. In the development environment run `python3 tools/prepare_distribution.py --base origin/main`
from septic before packaging/commit. Do not allocate during ordinary edits/builds;
retry a failed push with the prepared number. Follow the
[Windows distribution workflow](targets/simulator/windows/README.md).
