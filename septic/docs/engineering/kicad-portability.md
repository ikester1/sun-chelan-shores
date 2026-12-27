# KiCad Drawings and Portability

Use the KiCad version approved in the [drawing manifest](kicad-portability.json)
with its standard symbol libraries. An older major version may be unable to
read the controller files.
Open the `.kicad_pro` beside the drawing you want to edit. All required custom
symbols are in [libraries/Septic.kicad_sym](libraries/Septic.kicad_sym); the local `sym-lib-table` files
use `${KIPRJMOD}` paths. No private library folder, PCB footprints, 3D models,
SPICE models, monitor installation or Python environment is needed for editing.

## Choose the Drawing

| Location | Use |
| --- | --- |
| lakeside-schematic/lakeside-controller.kicad_sch | Current controller and alarm enclosure wiring, direct-lead floats, and proposed monitor pickoffs, revision 1H |
| sandfilter-schematic/sandfilter-controller.kicad_sch | Installed Sand Filter controller and alarm/permissive relays |
| monitor-schematic/common-monitor.kicad_sch | Single proposed native monitor electrical schematic and equipment arrangement (HOLD); no commissioning claim |

The machine-readable [drawing manifest](kicad-portability.json) identifies every
entry point, role, dependency and approved baseline. It describes the KiCad
sources; it is not an alternative schematic. The guide builder reads the
canonical engineering files directly. There are no separately editable notebook
copies of the Lakeside drawings.

## Symbols and Electrical Intent

The schematics embed the symbol definitions they use. The manifest identifies
the reusable library symbols and their cached variants. Verify pin numbers,
units, placements and wire geometry when changing symbols.

**Do not run a bulk Update Symbols from Library to silence warnings.** Some
retained standard and custom symbols intentionally differ from reusable library
versions. Compare changes before applying an update. Existing duplicate/blank
pin numbers, repeated references, label conventions and disconnected detail
endpoints produce ERC diagnostics. Use the manifest and the field checklist
to distinguish drawing checks from installation acceptance.

The checker compares exact electrical-source signatures, component values and
exported net endpoint groups against the approved baseline. Generated net
names and winning aliases can vary with the legacy duplicate pins; exact native
label content and wire geometry are protected separately. It also compares
ERC issue counts by type and severity. KiCad can choose different representative
pin UUIDs for the same legacy duplicate-pin or shared-net issue; counts avoid
false failures, while source and netlist signatures protect connectivity.
Known library-cache mismatches are reported separately. Missing libraries fail.
No blanket ERC exclusions or automatic reannotation are used. The monitor electrical design has no ERC errors; its 15 one-pin labels cover the AC source, protective earth and controller sensing boundaries and are intentionally open at the site boundary. The power-cycle relay uses separate source and switched load nets; the DO0 trigger and return path remain on hold.

An intentional engineering change needs review of those differences and an
explicit manifest-baseline update with its verification record. CI never updates
or accepts a baseline automatically. Project preferences and library baselines
are ordinary version-controlled inputs; local `.kicad_prl`, lock and autosave
files remain ignored.

## Common Monitor Schematic Publication

Edit [monitor-schematic/common-monitor.kicad_pro](monitor-schematic/common-monitor.kicad_pro) in KiCad. The one native sheet contains component terminals, continuous color-coded wire paths, junctions and enclosure outlines. The M12 socket and plug are shown mated; the candidate reference stops at the plug, and the shield remains separate. Colors identify drawing circuit functions, not field conductor colors. The guide builders export the native sheet directly to PDF. The terminal schedule is generated from the same graph, and a test checks that removing the identifying labels does not change any device-terminal partition. This is proposed design evidence, not installation acceptance.

## Repeatable Checks

From the septic directory, source-only checks use Python's standard library:

```sh
python3 tools/check_kicad.py
python3 -m unittest tests.test_kicad_portability
```

[Push preparation](../development.md#github-checks) runs the full verifier
automatically for relevant changes. To investigate a drawing locally, run
`python3 -m tools.electrical.verify` from septic. It uses `KICAD_CLI` if set,
then searches PATH and the standard Windows installation under WSL.
Set `KICAD_STOCK_TABLE` if the official `share/kicad/template/sym-lib-table`
is outside the installation directory.

The checker copies declared native inputs to a temporary tree, uses a fresh
`KICAD_CONFIG_HOME`, initializes only official stock libraries, exports all declared
entry points, and checks their netlists and ERC results. It never changes global
workstation configuration. It also compares the extracted
terminal connections with fresh KiCad netlists from disposable copies of both
controllers and the proposed monitor. Reports and PDFs go to
`build/electrical-connectivity/`.

For a clean-room check, copy only tracked/current-review inputs to an empty
checkout and run the commands above. Also open each project in the actual KiCad
GUI, inspect symbols and hierarchy, place a recovered symbol, and save/reopen
only a disposable copy. CLI success alone does not establish full GUI editability.
After an approved drawing change, rebuild the affected guides and packages,
review the rendered exhibits and verify the reader PDFs. See
[Development](../development.md) and [Published Guides](../../../guides/README.md).

## Version Changes

Guide exports and native push checks stop if the installed CLI reports a
different version from the drawing manifest. Push preparation also compares
the approved version with the fetched destination and prints a reminder when
it changes. No background process monitors the installation.

For a version change, recommend a clean Windows check to the owner. The
[KiCad portability workflow](../../../.github/workflows/kicad.yml) installs
its own pinned release. Before testing a new release, obtain approval and
align the manifest, workflow installer URL, SHA-256, installation paths and
version-specific checks. An old pin can only verify the old release. Review
electrical differences separately.

Once the intended revision is on GitHub, select **Actions → KiCad portability
→ Run workflow** on request. The job verifies the installer checksum and
runs the same electrical checks in a fresh checkout. Review the job and
its drawing and report artifacts. This check is also useful for suspected
library dependencies or a handoff.

The automatic [guides and controller analyses workflow](../../../.github/workflows/guides.yml)
runs the source/closure and CAD regression tests, the controller analysis
checks and the guide freshness check whenever one of their inputs
changes; none of these needs KiCad. Neither workflow publishes guides or
deploys hardware. The manual `verify_failure_summary` dispatch of the guides
workflow exercises a deliberate stale-guide input on a disposable checkout and
checks the resulting failure report; normal runs do not modify guide inputs.

## Generated Service References

[Service drawing conventions](service-drawings/README.md) describe the generated
guide sheets. The native schematics govern the electrical design.
