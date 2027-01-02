# Development

Start in the [septic directory](../) with the smallest test that exercises
the decision you’re changing. For example, run
`python3 -m unittest tests.test_monitor_setup` for initial setup. The
[maintainer walkthrough](../../docs/maintenance.md) follows a retry from
a failed acknowledgment to the check for duplicate delivery.

**Workstation.** Use Ubuntu or WSL, Python 3.10 or newer, GNU Make and
KiCad 10 CLI. Create a virtual environment for the pinned packages in
`requirements-dev.txt` and `requirements-docs.txt`. The guide renderer
uses the standard Ubuntu installation of DejaVu fonts.

**Compatibility and browser checks.** Install Python 3.9 for
[router compatibility](#router-python-compatibility). Browser acceptance
uses Playwright Chromium and its system libraries. On supported Linux
systems run `python -m playwright install --with-deps chromium`.
Assembling the Python Router App requires neither a cross-compiler nor an SDK.
The [deployment guide](deployment.md) covers firmware prerequisites.

| Task | Command |
| --- | --- |
| Verify changes since the last fetch of `origin/main` | `make verify` |
| Extended Python checks without running tests | `make quality` |
| Check router imports and bundled tests at the minimum Python version | `python3.9 -ESB -m tools.check_router` |
| Quality and bounded local suite | `make test` |
| Browser behavior or build acceptance | `python3 tools/check_browser.py` |
| Suite plus browser checks | `make browser-test` |
| Verify current guides | `make guide-check` |
| Rebuild infrastructure guides or all septic guides | `make system-docs` or `make docs` |
| Build packages | `make package` |
| Verify the three packages from `septic/` | `sha256sum -c dist/SHA256SUMS` |
| Verify just the router upload from `septic/` | `sha256sum -c dist/advantech-SHA256SUMS` |

In a Git checkout
`make test` and `make browser-test` run the same checks as `make quality` before
the bounded suite, which includes package tests and excludes multi-day and
multi-year simulations. The latter command also runs browser checks. A standalone source archive
has no comparison commit, so its extended suite runs only formatting and lint
before the tests.
Use the pinned Ruff version and standard formatting at 100 columns. Run
`python3 -m ruff format path/to/file.py` from septic to format a changed file.
The width is a formatting preference. Ruff can leave long strings intact.

### Review a Python change

Run `make quality` in septic to compare working files with HEAD, including new
files Git does not ignore. Use `make quality BASE=HEAD~3` to review three commits
plus local edits. On a clean checkout, choose the commit before your changes.

The [GitHub workflow](../../.github/workflows/python-style.yml) runs the same
command on pushes to main and on pull requests. It compares the whole push with the
previous tip or the proposed merge with the pull request base.
The first commit establishes the comparison point. Before it exists, the
default local check reports that it runs only formatting and lint. Each
subsequent comparison protects improvements already in its base.
GitHub reports failures on a push after the commits have arrived.

Ruff checks formatting and lint across the repository, including stubs and the
two simulator launchers. It also checks [router annotations](#router-python-compatibility).
For each changed Python file, check the following.

- Give each new function or method a brief explanation of its purpose. Use a
  docstring or a comment at the same indentation immediately above the first
  decorator or definition. Keep useful explanations.
- A higher Ruff C901 score means more decision paths. The limit is 10. An older
  function above 10 may keep its score or improve. Reducing 25 to 18 makes 18
  its next limit. A fix in another function cannot offset an increase.
- The check matches functions by file, enclosing names and definition order
  among repeated names. A move or rename counts as new code.

For a score above 15, explain why the decisions belong together and which tests
cover them. Use 60 lines per function and 600 per file as review prompts. Keep
the order of lock acquisition and writes visible.

### Incremental type checking

In `core/` and `targets/`, include parameter and return types on new public
functions and methods, including `__init__` and `__call__`. For example, write
`def retry_delay(attempt: int) -> float:`. Use `-> None` for no result. Skip
the receiver (`self` or `cls`). Type new parameters on existing public functions
and keep types once added. A bare `Any` leaves a gap. Private and nested helpers
do not need complete signatures.

`make quality` runs mypy on both revisions of those directories and
[the adapter checks](../tools/check_interfaces.py) for clocks, SMS, readers,
storage, diagnostics and reset requests. It skips the Windows
build and installer-test scripts, which need separate development dependencies.
An older error is allowed only on the same statement in the same file with the
same diagnostic. Moving a line is fine. After a fix reaches the comparison base,
the error cannot return. A base with zero errors permits no new ones.
Fix the cause of a new error instead of suppressing it.

Mypy 1.18.2 can return exit code 1 for an informational note alone in JSON
mode. [The checker](../tools/review_types.py) reads the diagnostics to tell
notes from errors. A failed run with no output or unreadable output fails the
check.

Mypy checks typed bodies and module-level code. It cannot prove behavior or
fully check untyped code. For a quick check of
[the interface contracts](../core/interfaces.pyi) alone, run
`python3 -m mypy --cache-dir=/dev/null --python-version 3.10 --follow-imports=silent tools/check_interfaces.py`.
For the Windows-only startup dialog, check the Windows branch from Linux with
`python3 -m mypy --config-file= --cache-dir=/dev/null --no-site-packages --follow-imports=silent --platform win32 --python-version 3.10 targets/simulator/windows/launch.py`.
Run the affected behavior tests too.

Use `make clean` separately, only to remove **all of build/ and dist/**.

Set `PYTHON`, `DOC_PYTHON`, and `KICAD_CLI` when using separate virtual
environments or Windows KiCad from WSL. [Reader PDFs](../../guides/README.md),
[notebook PDFs](../../notebook/README.md) and their
[manifest](../../tools/guides/manifest.json) are tracked at repository level.
The local `build/` and `dist/` directories hold disposable work and packages.
Build guides before tests that exercise package or guide delivery. Use
[./start_simulator](../start_simulator) and [./stop_simulator](../stop_simulator) for interactive runs.
Stop and replace target only the interactive `start_simulator --backend` child.
The caller owns private `--paired-configs` and `--config` processes. Multi-year
scenarios require a separate explicit invocation.

### Replaying simulated work

The paired simulator and endurance runs print `SEPTIC_SCHEDULE_SEED` at startup.
Windows records it in `simulator.log`. The long-run tools also include
`schedule_seed` in `summary.json`. The workload seed (`--seed`) independently
selects pump activity. Direct unit fixtures and browser checks default to
scheduling seed 42. Each endurance scenario draws a fresh seed unless you
supply one. For example, from the septic directory run

```sh
SEPTIC_SCHEDULE_SEED=123 python3 -m unittest tests.test_long_run_simulation.LongRunSimulationTests.test_paired_directional_faults_and_restart_recovery
```

Use the recorded value and the same scenario, inputs and Python version to
replay the ordering. The seed cannot recreate manual actions, external I/O,
pump variations or randomly injected link faults. Keep those inputs fixed
when comparing schedules. Multi-year runs still require explicit permission.
See [runtime ownership](architecture.md#runtime-ownership-and-synchronization)
for the limits of this test.

### Router Python Compatibility

Shared and native monitor code must load on Python 3.9. Python evaluates
annotations when it imports a module unless the module postpones evaluation.
For example, `str | None` can prevent startup on 3.9 even when every workstation
test passes. Keep Ruff `FA102` enabled for the router sources and bundled tests.
Use `from __future__ import annotations` for newer annotation syntax.

Before pushing changes to `core/`, the Advantech target, its bundled tests or
the code that prepares the router tree, run the [local router check](../tools/check_router.py).
`make verify` runs it automatically. It uses `python3.9` on PATH.
To use a different installation, set `PYTHON39` to the executable's absolute path.
The standard library is sufficient. Keep development packages in the newer environment.

The check selects only the Advantech adapter in a temporary directory, imports
every core and adapter module, checks required standard modules and runs
`tests.test_router_units`. A missing or wrong interpreter or any failed check
stops preparation. Keep the [GitHub router job](../../.github/workflows/router-python.yml)
independent so it also checks a clean checkout.

### GitHub Checks

Before pushing, fetch `origin/main` and compare it with local `main`. Rebuild
and review [affected guides](../../guides/README.md#update-the-published-septic-guides),
stage the intended changes and run `make verify` from `septic/`. Stop on a
failure. A direct `git push` bypasses these checks.

The [selection code](../tools/push_checks.py) combines the checks for all
outgoing paths, including earlier local commits, deletions and both sides of
renames. Every run checks local Markdown links and headings, guide contracts,
source fingerprints and PDF checksums.

| Change | Additional local checks |
| --- | --- |
| Published guides, binder or guide builders | Printed references and relevant guide tests. The separate fixture guide is compared with a fresh rendering. |
| Software Maintainer Reference | Check its local PDF. Rebuild with `python3 ../tools/guides/build_guides.py --scope maintainer`. |
| Verification scripts | Selection, release numbering and quality tests |
| Python | Formatting, lint, complexity, purpose and types |
| Controller drawings | [Native KiCad verification](engineering/kicad-portability.md#repeatable-checks) and electrical tests |
| Fixture board or firmware | Board, netlist and clearance checks for hardware. Fixture tests for software. Set `KICAD_PYTHON` if needed for `pcbnew`. |
| Monitor or simulator software | Bounded suite including package tests. Shared and router inputs add [Python 3.9](#router-python-compatibility). Browser changes add isolated browser tests. |

Use `make verify` during development too. A staged tree lets the next run
reuse successful tests with matching files, base commit, command and Python
environment. `make test` and `make quality` always run when requested and
can supply the same checks. Unstaged edits or untracked files disable reuse.
The latest results live locally in `build/verification/`. To repeat selected
tests use `python3 tools/prepare_distribution.py --fresh`.

After pushing, compare the remote revision with local `main`. Let the
[GitHub checks](https://github.com/ikester1/sun-chelan-shores/actions) run
in the background. Check the revision’s results on return and flag failures.
GitHub Actions notifications can alert you directly.

For a software release, run fresh verification with
`python3 tools/prepare_distribution.py --full` and test the actual package
and affected interfaces. For Windows use [release preparation](../targets/simulator/windows/README.md#preparing-a-github-distribution)
instead. Ordinary pushes leave distribution numbers and release assets alone.
Keep endurance tests separate. Multi-year simulations need explicit permission.

On pushes to main and pull requests, GitHub checks Python quality, local links
and the verification rules. Other checks depend on the changed paths.
Distribution tags trigger none of these jobs.

- [Python compatibility and behavior](../../.github/workflows/router-python.yml)
  checks router imports and units on Python 3.9 in a router-only tree. Python
  3.12 checks target interfaces, router startup, counter recovery, pump warnings
  and simulator input creation. For a suspected environment difference or a requested full
  hosted check, select **Run workflow** on the revision to investigate. This
  replaces the focused 3.12 tests with the bounded suite except package tests,
  which need local build evidence.
- [Guides and controller analyses](../../.github/workflows/guides.yml) checks
  reviewed traces, CAD sources, guide inputs and PDF checksums. It builds both
  disconnected bench fixtures so a drawing change triggers a check against
  the independent reference cases.

[KiCad portability](engineering/kicad-portability.md#version-changes) runs
only on request. It repeats the local check on a clean Windows machine.

Before publishing a monitor, simulator or fixture release, check the
[printed guides](../../guides/README.md#optional-septic-monitoring) against the
release name, filenames and supported tests. After publication, follow the
printed steps without signing in and verify the downloads.

After publishing an authorized Windows release and checksum, the release
maintainer runs [Windows release acceptance](../targets/simulator/windows/README.md#verify-installation)
on the matching revision and checks the result.

### Line Endings Across Ubuntu, WSL and Windows

The repository [.gitattributes](../../.gitattributes) makes every checkout
byte-identical regardless of `core.autocrlf`: text is LF, while KiCad sources and
Windows `.url`/`.cmd` files keep their committed bytes. Guide and package receipts
normalize CRLF in text sources, including files left in older Windows checkouts.
The checks compare generated PDFs and native KiCad inputs byte for byte.
A clone created before this rule may still hold converted files; with no local
edits, refresh it once from the repository root with
`git rm --cached -r -q . && git reset --hard`. Add a `-text` rule for any new file
type whose exact bytes are fingerprinted or must keep Windows line endings.

## Workspace Reconstruction and Packages

Clone the full infrastructure repository, then read the [root README](../../README.md)
and [working instructions](../../AGENTS.md). The complete clone contains shared
policies, guide build tools, approved PDFs, and editable inputs; ignored build
and distribution outputs can be recreated.

The source archive contains only the septic subtree. It is not a complete
infrastructure checkout: shared audience/style documents, guide build tools and
approved PDFs live at repository level. Use a complete Git clone for guide builds,
publication, Windows installers and full-project verification. The source archive
retains application/target code, guide sources, engineering evidence, KiCad
designs, tests and packaging scripts. Back up site state separately; see
[deployment](deployment.md#installation-data-backup-and-restore). Extract the
septic-only archive into a disposable directory to check its monitor sources and
package contents separately; do not claim it can rebuild every deliverable.
Run the normal tests and browser acceptance. Check the guide revisions
and archive contents, verify dist/SHA256SUMS, and extract the Advantech archive
to run `python3 -m unittest tests.test_router_units` inside septic_monitor.
Confirm the source archive retains the authoritative inputs and the native
archive excludes simulator code. Run make clean in a disposable workspace to
confirm it preserves sources and local state. Report the results; record only what remains pending in status.

The optional Windows simulator launchers use the default WSL distribution and
locate the project relative to their own folder. Keep the launchers in
[targets/simulator/windows/](../targets/simulator/windows). For a checkout inside the WSL filesystem, run
[./start_simulator](../start_simulator) from the `septic` directory and open the browser from Windows.

Build individual target archives from the septic directory:

```sh
python3 tools/package.py --target simulator OUTPUT
python3 tools/package.py --target advantech OUTPUT
python3 tools/package.py --target source OUTPUT
```

Follow the [code-sharing reporting rules](../AGENTS.md#common-code-and-target-product).
Report the shared/native percentage from shipped nonblank, non-comment Python
lines, counts and exclusions; report shell/CGI/lifecycle code separately. Exclude
tests, docs, generated/vendor files and simulator-only code. Inspect actual
packages rather than treating sharing as behavioral equivalence. Report simulation
effects on native runtime, dependencies, configuration, storage and footprint.
Offline protocol tests use loopback TCP and pseudo-terminal serial devices; the
extracted native unit suite does not establish firmware, electrical or carrier
acceptance.

## Native Windows Simulator

The [Windows setup workflow](../targets/simulator/windows/README.md) builds a
standalone evaluation installer. It bundles its own interpreter,
clean simulation settings and published guides, and uses separate per-user data
and loopback ports. It does not require WSL or alter native monitor deployment.
Legacy WSL launchers above remain supported. Windows installer builds and
acceptance are separate from ordinary Linux simulator tests and packages.

## Pump-Maintenance Regression

From the septic directory, run the bounded production-observer hydraulic trials:

```sh
python3 tools/check_pump_maintenance.py --output /tmp/pump-maintenance-results.json
python3 tools/check_pump_maintenance.py --fixed-occupancy --output /tmp/pump-fixed-drawdowns.json
python3 -m unittest tests.test_panel_observation_and_maintenance
```

These exercise realistic seasonal demand, unequal normal delivery, pump failure
and severe discharge loss, and recovery using existing pickoffs only. The unit
module also replays the all-season drawdown fixture and four fault-free 56-day
fixed-occupancy fixtures. The second command reproduces the fixed-occupancy
inputs from December 2, 2026, with household seed 42, three healthy pump seeds,
and a case with guests continuously present. Use the
[panel review](engineering/panel-fidelity-review.md) for interpretation and
limitations; no result is physical acceptance. Avoid adaptive algorithms and
added pickoffs. Seasonal occupancy remains the primary design workload;
continuous full occupancy is a required healthy stress case.

For the opt-in intermediate outlet blockage evaluation (T2), run:

```sh
python3 tools/check_outlet_blockage.py --workers 6 --output /tmp/outlet-blockage-results.json
```

This runs 150 independent 84-day hydraulic cases: seven healthy days, 49 days
with the selected blockage, and 28 days after restoring the outlet. Controls
cover zero blockage; the nonzero menu levels apply separately to each pump at
both stations. Compare nominal matched head offsets and the two opposite
±5% offset extremes, retaining the normal ±2% head fluctuations. Use seasonal
summer visits and continuous four-home occupancy. The unchanged production
maintenance observer receives only controller pickoff transitions. Lag and High
Water durations and continuous Lag threshold crossings are physical/pickoff
evidence, not verified SMS delivery or all-clear timing. A high-water well trip
can suppress household inflow until a legitimate reset after repair. Trial
outcomes are exploratory, not acceptance gates mandating detection at every loss
percentage. Keep results disposable; document conclusions and open decisions
in their existing engineering reference and TODO.

At the default Sand Filter head, the published flow-curve endpoint caps both
±5% head-offset extremes at the same flow. To test a meaningful starting flow
disparity there and at Lakeside, run the additional 100 cases:

```sh
python3 tools/check_outlet_blockage.py --capacity-mismatch --workers 6 --output /tmp/outlet-mismatch-results.json
```

This stress case reduces each station's initially weaker pump to 80% flow
capacity, retaining the opposite head offsets. Apply the selected further
blockage multiplicatively to either pump and restore the original healthy
disparity afterward. This extends the earlier 20% unequal-pump test assumption;
it is not a manufacturer tolerance.

## KiCad Maintenance

Use [KiCad Drawings and Portability](engineering/kicad-portability.md) for the
project entry points, local libraries, verifier and version change procedure.
Keep electrical-source and netlist baselines intact unless an engineering
change has been reviewed.

## Generated Trade References

Use the [guide build](../../guides/README.md#update-the-published-septic-guides)
for changed guides. `make docs` rebuilds the full septic set. `make system-docs`
selects the four infrastructure guides and `make trade-docs` selects the trade
and Monitor guides. Each updates the reader PDFs and manifest in one operation.
See the [service drawing sources and output map](engineering/service-drawings/README.md).

Use `make service-diagrams` for standalone sheets. Use `make preview-docs` for
drafts or `make watch-docs` for repeated previews as you edit. These commands
need no running monitor or simulator. Follow the
[guide reconciliation policy](../../docs/authority.md#behavior-and-guide-reconciliation)
and inspect changed pages before distribution.

## Common Simulator Navigation

On Linux and Windows, **New Cellphone** opens a phone. **Guides** offers
PDFs and the equipment tour. Report an unavailable PDF without substituting
another. The [Preview](engineering/simulator-introduction.md#homeowner-preview)
at `/welcome` also leads into the tour. Confirm **Exit** to stop both monitors.
The simulator closes its popups where allowed. A stopped page remains if
the browser keeps a tab open.

From `septic/`, use `./start_simulator --non-interactive`. Follow the
[start/restart policy](../AGENTS.md#simulator-startstop-requests) for
`./start_simulator --non-interactive --replace` and verifying both hosts.
Development launchers do not create shortcuts or authorize deployment.
See the [Windows host](../targets/simulator/windows/README.md) for setup.

On Windows, guide contract and freshness checks execute isolated message fixtures
using IANA time zones. Install the pinned Windows `tzdata` entry in
[development requirements](../requirements-dev.txt); Linux uses its system time-zone
database. The Windows simulator installer already bundles the same data. No
monitor runtime dependency or timezone behavior is changed by this check.

## Native Package Metadata and Guide Freshness

Single-target deliveries generate core/build_target.py with the installed target
and freeze the native VERSION and PROTOCOL_VERSION in its version module.
The selector source is shipped unchanged; simulator revisions stay out of the native bundle.
Source execution uses the simulator revision; verify matching native `etc/version`
and optional wire-version round trips. Release allocation follows the
[versioning rules](../AGENTS.md#software-revisions-and-distribution). If runtime code imports another version symbol, update the freezer
and verify the extracted native package, not just the source checkout.

Executable guide examples depend on the shared message formatters and advice
rules. The schematic receipt tracks the source and exhibit evidence. The guide
manifest verifies reader PDFs against their inputs and exact file checksums.
Both archive builders and Windows setup use those verified PDF bytes. Run
`make guide-check` to diagnose a stale reader and `make docs` to refresh
the septic guides and local evidence.

For all ordinary unit tests while explicitly excluding the multi-day/endurance
module and opt-in multi-year scenarios, run
`python3 run_tests.py --skip-lint --skip-long-running`. Browser and tour acceptance
remain separate; use `--browser` for the former. Coverage may use the same runner:
`python3 -m coverage run --source=core,targets/advantech run_tests.py --skip-lint --skip-long-running`.
This is software evidence, not actual router/hardware acceptance.

## Native-Code Unit Coverage

Install requirements-dev.txt in a development virtual environment; coverage is
not a target dependency. From the septic directory, run:

```sh
mkdir -p build/coverage
export SEPTIC_SOURCE_ROOT="$PWD"
export COVERAGE_RCFILE="$PWD/tools/native-coverage.ini"
python3 -m coverage erase
python3 -m coverage run -m unittest discover -s tests -t .
python3 -m coverage combine
python3 tools/report_native_coverage.py dist/septic_monitor.v3.tgz --config tools/native-coverage.ini
```

Build the current package first. The report checks package/source agreement and
includes only shipped core and native Python modules, including zero-hit modules.
Subprocess data are combined and extracted package paths mapped to current sources.
The generated native VERSION constant is verified in packaging tests, not counted
as monitor logic. Scripts, HTML/JS/CSS, third-party firmware and actual hardware
acceptance are separate from this Python line/branch measurement. Browser checks
exercise the web UI; they are not claimed as unit-test coverage. Raw outputs and
HTML reports are disposable under build/coverage.
