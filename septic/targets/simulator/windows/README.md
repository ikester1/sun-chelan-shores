# Windows Simulator Setup

The Windows edition models both stations locally, using simulated inputs
and phones. It runs on Windows 10 or 11 x64 with a browser. Setup includes
the runtime and guides, so recipients can use it without WSL, Python, KiCad
or development tools. The Advantech Linux monitor retains its own hardware
interface and storage.

## For the Recipient

Open [Septic Simulator for Windows](https://github.com/ikester1/sun-chelan-shores/releases/tag/distribution-9).
Under **Assets**, download the file ending in `-setup.exe`. Double-click it
in **Downloads** and follow the prompts. The installer is unsigned.

After setup, choose **Sun Chelan Shores Septic Simulator** from Start or the
desktop. **Septic Monitor Preview** (`/welcome`) uses the monitor’s own
messages and lets you try STATUS. Use **Septic Simulator (full)** in
Start for the full simulation (`launch.py --page simulator`).

If your first visit goes directly to the simulator, it offers the tour.
Return with **‹ Preview** or open **Equipment Tour** in **Guides**.
Guides also opens seven PDFs offline. Start provides three PDF shortcuts
that work with the simulator stopped, **Stop Simulator** and uninstall.
The installation includes a plain-text copy of the invitation and quick start.

A new demonstration starts with two paired monitors and one fictional
subscriber. It sends no real texts and never imports developer subscribers.
Settings and subscriptions persist. If you remove all subscribers they
stay removed after restart.

Use **Reset** to restore starting conditions. Closing the browser tab leaves
the simulator running. Opening it again reconnects to the same instance.
Use **Exit** in the shared header to stop both monitors. This also closes
app-created phone windows where permitted. A manually opened tab may
display a message that you can close the window.

Program files are installed per user under `%LOCALAPPDATA%\Programs\Sun Chelan Shores
Septic Simulator`. Settings, simulated phone records and diagnostics reside under
`%LOCALAPPDATA%\SunChelan\SepticSimulator`. Setup asks once before replacing
a registered installation. Cancel leaves it untouched. Replace stops the
backend and passes a preservation flag to the old uninstaller. Your data
survives the upgrade. Explicit uninstall removes simulator-owned data.
Reinstalling then offers the introduction again. Browsers manage their own
caches. The UI removes obsolete splitter preferences. Temporary reports use
disposable local disk files. Setup adds no Windows service, firewall rule,
router access or real SMS account. It leaves PATH unchanged.

Normal launch opens a separate compact window in the configured Firefox, Edge or
Chrome browser, sized for the closed message pane while retaining the familiar
equipment sizes. The same helper serves the development Open Simulator link on
WSL. It only sizes a newly created simulator window; existing browser windows,
profiles and preferences are left alone. Unknown browsers use the ordinary default
launch. A saved browser favorite still opens normally and cannot be forced into
a particular window size. Opening the technical message list may require scrolling
or manually making the window taller.

In both ordinary tabs and the separate window, vertical resizing retains the
station graphics' scale and the top diagram's initial height. Width changes still
scale/reflow them; short windows scroll instead of making the equipment and text
smaller.

The backend listens only on loopback. It selects a free adjacent port pair
between 18088 and 18187, leaving development ports 8088/8089 alone. Windows build
artifacts and acceptance data never share the development simulator's files.

## Build the Installer

Use a complete infrastructure checkout: the legacy septic-only source archive
does not carry the shared guide build inputs.

From Windows PowerShell, run [build.ps1](build.ps1). It verifies the pinned
[external dependencies](dependencies.json), installs the compiler privately
under `%LOCALAPPDATA%\SunChelanBuild` if needed, and invokes
[build.py](build.py). The compiler installer must have a valid signature.
Nothing is added to the system PATH. The embedded Python runtime and timezone
wheel are copied into the application; pip and build tools are not shipped.

```powershell
.\septic\targets\simulator\windows\build.ps1
```

Outputs go to `septic/dist/windows/`; staging goes to `septic/build/windows/`.
These are local disposable outputs, not GitHub download links. Normal monitor
builds do not create a Windows installer. Existing WSL convenience launchers in
this directory remain separate and unchanged.

The installer bundles all seven approved shared-system guides from
[published guides](../../../../guides/README.md). It verifies PDF checksums
and source fingerprints. Stale guide inputs stop a normal build. An explicit
review build can retain approved PDFs while recording their changed inputs:

```powershell
.\septic\targets\simulator\windows\build.ps1 -ReviewGuides
```

That output is named `*-review-setup.exe`; its payload receipt lists potentially
stale guides. Run the [guide build](../../../../guides/README.md#update-the-published-septic-guides)
and review the updated PDFs before producing a normal distribution installer. The executable's SHA-256 file
is generated beside it. These first evaluation builds are unsigned; signing and
normal Windows reputation/installer interaction remain distribution checks.

## Verify Installation

Publish the installer and its matching `.sha256` file together under the
`distribution-<number>` tag. Use the **Windows release acceptance** GitHub Actions workflow on that tag to verify
the current published installer on a disposable hosted Windows VM. It verifies
its checksum, actual desktop and Start-menu launch paths, declined/approved
replacement, complete uninstall, and fresh reinstall. It never installs the
production package on the maintainer's workstation.

Use Windows Sandbox or a snapshot of a fresh consumer Windows 10/11 VM for the
remaining interactive setup and physical/reboot acceptance. Copy only the
installer into that environment; no project files or developer environment are
needed. A hosted Windows Server VM and an existing Windows 11 workstation are
complementary checks, not a clean consumer desktop or reboot test.

For automated acceptance on Windows, install the existing developer
[requirements](../../../requirements-dev.txt) in a test environment and use Edge:

```powershell
python septic\targets\simulator\windows\check_installation.py --payload PATH_TO_PAYLOAD --installer PATH_TO_SETUP --output PATH_TO_TEST_OUTPUT
```

[check_installation.py](check_installation.py) uses a temporary install directory
and private data under a separate acceptance AppId, Start-menu group and data
folder. Build it with `build.py --acceptance` and the normal pinned inputs; this
prevents tests from touching the real installation. It runs native
headless Edge, tests duplicate launches, clock/settings, virtual-phone STATUS,
bundled PDF checksums, absence of backup downloads, shutdown authorization, restart persistence
and replacement approval/rejection, desktop shortcut ownership, shared UI stop
and uninstall. It retains a concise result plus disposable logs/screenshots at
the requested output. Do not use real subscriber or deployment data for acceptance.

GUI setup/Start-menu interaction, clean-machine prerequisites, signing/reputation
and physical reboot behavior need explicit acceptance. Automated replacement
uses `/REPLACE=YES`; a silent run without that explicit flag declines replacement. Linux-specific hardware
prerequisite checks in the service pages are not proof of Windows or router
hardware acceptance. Recipient simulation does not require those checks to pass.

## Source Boundaries

[launch.py](launch.py), [runtime.py](runtime.py), [storage.py](storage.py) and
[setup.iss](setup.iss) contain Windows integration. The [introduction](../web/introduction.js), Guides and Stop interaction
are shared simulator assets, used unchanged on Linux and Windows.
The shared UI and simulator algorithms remain under the simulator target.
[core/storage.py](../../../core/storage.py) binds existing target-selected storage
functions once; there are no Windows branches there. Native packaging freezes
Advantech as the default and omits all simulator/Windows files. The Linux storage
implementation and its RAM, locking and durable-write checks remain unchanged.

The stall clock uses a bound standard `time.monotonic` reference. On Linux this
uses the same monotonic source as the previous explicit POSIX call, without
allowing replacement of the operational clock to affect recovery deadlines.

External references: [Python embeddable distribution](https://docs.python.org/3/using/windows.html#the-embeddable-package),
[Inno Setup per-user installation](https://jrsoftware.org/ishelp/topic_setup_privilegesrequired.htm),
[tzdata](https://pypi.org/project/tzdata/). Retain their bundled license notices.

## Windows Distribution Numbers

The recipient-facing version is the positive integer in
[distribution.json](../distribution.json), beginning with **Version 1**. It appears
beside the simulator title, on the introduction and in Windows installed apps.
Installer filenames use that number. Internal protocol/software revisions remain
separate in package metadata and monitor diagnostics.

Allocate numbers only through **Preparing a GitHub distribution** below. Local
builds retain the existing integer and never allocate one themselves.
Replacement compares the registered distribution integer, not legacy protocol
revision strings. An older installer warns in the ordinary Replace/Cancel prompt
but still permits replacement. Silent approval uses `/REPLACE=YES` as before.
Unnumbered earlier evaluation builds receive the ordinary replacement prompt.

## Existing Development Desktop Shortcut

An explicitly requested local development shortcut may launch `wsl.exe` directly
with `-d Ubuntu --cd <checkout>/septic -- ./start_simulator`. It starts only the
backend and retains the launcher's confirmation for existing backends. Keep the
shortcut pointed at the checkout rather than an extra local temporary helper.
Development builds leave desktop shortcuts alone. Use the saved simulator browser favorite
separately. The normal Windows installer remains a separate native application.

The same number is shown by the development simulator. Identity sources are
shared under the simulator target; no Windows-only identity copy is maintained.

## Preparing a GitHub distribution

For an ordinary push use [local verification](../../../docs/development.md#github-checks).
Guide edits reach the repository immediately and ship with the next installer.

For an authorized Windows release, fetch and compare `origin/main`, rebuild
affected guides and stage the intended changes. From `septic/` run
`python3 tools/prepare_distribution.py --base origin/main --windows-release`
in place of `make verify`. This forces fresh tests before numbering.
The command compares the runtime, setup inputs and seven bundled PDFs
with the last prepared distribution. Unchanged inputs keep their number.
Reuse a pending number on retry.

Build setup with that identity, verify the checksum and bundled guides,
and follow [installation acceptance](#verify-installation). Commit the resulting
`distribution.json` with the release changes. Publish the installer and checksum
from that revision and run the hosted acceptance check on its tag.

Protocol.target revisions are independent. For phone windows use **New Cellphone** in the
simulator. The old `/phone-launch` page points there. See the
[shared introduction](../../../docs/engineering/simulator-introduction.md)
for data isolation, tooltips, stories and checks.
