# Sun Chelan Shores System Notebook

For reading and printing, use [Published Guides](../../../guides/README.md).
To revise an edition, work from a complete infrastructure checkout. The
septic source archive omits shared build inputs and editorial policies.
One build updates the affected guides and both notebook editions.

## Edit the Sources

- [HOA Septic System Guide](../sources/hoa-system-operating-manual.md)
- [Guest Handout](../sources/guest-handout.md)
- [Plumber & Hydraulic Service Guide](../sources/notebook/plumber.txt)
- [Electrical & Controller Reference Guide](../sources/notebook/electrical.txt)
- [Septic Monitor Guide](../sources/notebook/monitor.txt)
- [Monitor Installation & Service Guide](../sources/notebook/monitor_service.txt)
- [Software Maintainer Reference](../sources/software-maintainer-reference.md)

Edit the [shared tank reference](../engineering/tank-reference.json) for the
Sand Filter dimensions and float elevations used in the Plumber Guide and
hydraulic service sheets.

Save the editable source in place. Follow the
[guide build instructions](../../../guides/README.md#update-the-published-septic-guides)
and [reconciliation policy](../../../docs/authority.md#behavior-and-guide-reconciliation).

Prepared appendices sit beside the notebook sources. They retain cleaned scans and exhibit framing. The [engineering
references](../engineering/references/) include the reviewed evidence.
The HOA retains unredacted originals privately. For the complete household and trade notebook,
use the [notebook instructions](../../../notebook/README.md).

## Editing the trade guides

Some sentences also supply data to drawings or tests. Check these before
rewording a technical paragraph.

- **Plumbing.** The [hydraulic sheet generator](../../tools/build_service_set.py)
  finds the line beginning `There are no additional documented check valves`
  and copies the whole line to the flow sheet. Keep the pressure and volume
  estimates on that line. Compare the **Tanks, Pumps and Discharge Valves**
  section of the finished sheet with the guide, including the limits on
  those estimates.
- **Electrical and monitor installation.** The [terminal checks](../../tests/test_field_document_terminals.py)
  match exact quotations to connections on the drawings. From `septic/`,
  run `python3 -m unittest tests.test_field_document_terminals` after edits.
- **Controller analyses.** Both reports include the checksum of
  `electrical.txt`, so even a prose edit can make them stale. From
  `septic/`, run `python3 -m tools.electrical.lakeside_report` and
  `python3 -m tools.electrical.sandfilter_report` with `--output` pointing
  to a different temporary file for each. Compare each with its
  [reviewed report](../engineering/service-drawings/). For a wording change
  alone, only the source checksum should differ. Investigate any other
  difference before replacing either report and rebuilding the guides.

## Illustrated homeowner pages

Each main heading in the HOA guide starts a sheet after a page break.
Use `[[page:Septic inspection]]` with the exact heading in the guide or notebook
inserts. The build checks the resulting page against the PDF and uses those
headings as bookmarks. The separate septic guide keeps its own Contacts page
at the end. In the notebook, check that the combined Contacts sheet follows
the annual calendar and that the update instructions come next.

The [illustrations](../images/homeowner/README.md) use the project's own
pictures and editable diagrams. Use `[[ART:floats]]` or another name from the
[artwork list](../../tools/homeowner_figures.py). Keep the photo callouts aligned
when changing pictures. The guide build tracks its inputs and rebuilds the
household and complete notebook.

## Monitor illustrations and printed references

Start each body page with a unique top-level heading after a page break.
Use `[[page:Heading]]` for printed references. The builder checks the page
against the rendered heading and adds the common schematic last. Keep
`monitor_guide.pdf` as the filename for older menus and shortcuts.

Use `[[ART:LIGHTS]]` for the shared panel photo. Place other illustrations
between `[[VIEW:monitor/wifi.png]]` and `[[/VIEW]]` on separate lines.
Text between the markers prints beside the picture. With no text the
picture fills the column. Track image inputs in the [builder](../../../tools/guides/build_guides.py).
The [monitor artwork](../images/monitor/) includes editable SVGs and phone
views from an isolated simulator with fictional numbers. Capture **System
Status**, **Health** and **Cellular Test** before pairing. The preview shows
Bill’s Wednesday update. Recheck labels against the browser before reprinting.

## Change the Appearance

Fonts, sizes, colors, spacing and margins for the guide pages are in
[pdf-style.ini](pdf-style.ini). Edit it in any text editor and rebuild. It
does not control generated service drawings, float-record sheets, equipment
labels or appendix scans. Built-in pictures and table columns scale with the
text width. The
builders stop with a message naming the line if a setting is misspelled or invalid.
Changing it marks every guide as needing a new build.

## Generate PDFs

Use the [shared guide commands](../../../guides/README.md#update-the-published-septic-guides)
for ordinary updates. From `septic/`, `make system-docs` rebuilds the four
infrastructure guides without monitor code. It needs `requirements-docs.txt`,
DejaVu fonts and KiCad 10. Set `KICAD_CLI` for Windows KiCad on WSL.
Use `make docs` for all six septic guides and the internal reference,
`make preview-docs` for drafts and `make guide-check` for verification.

The Electrical Guide shows proposed controller taps. The Monitor Installation
& Service Guide includes the common schematic. The
[worksheets](../../../guides/README.md#monitor-installation-field-worksheets)
carry connection schedules. Use the [service set workflow](../engineering/service-drawings/README.md)
when the design or field evidence changes.

For a Monitor-only update, run `python3 ../tools/guides/build_guides.py --scope monitor`.
This checks retained service exhibits and schematic evidence before reusing a
KiCad export. A clean checkout needs KiCad for the initial export. If shared
evidence has changed, rebuild the affected set with `make docs`.

## Septic controller field troubleshooting

Each case has a permanent ID and two files under
[`docs/sources/field-troubleshooting/`](../sources/field-troubleshooting).
For example, [LK-R1-FEED.toml](../sources/field-troubleshooting/LK-R1-FEED.toml)
defines the circuit conditions and expected readings, while
[LK-R1-FEED.md](../sources/field-troubleshooting/LK-R1-FEED.md) explains
how to interpret them in the field. Cite the case ID and step number
when requesting a revision so another maintainer can find the exact test.

- Edit [guide.toml](../sources/field-troubleshooting/guide.toml) to reorder
  case IDs in each panel’s `cases` list or move them to `omit`. Keep
  existing IDs with their panel.
- Edit a case's TOML for float states, pump selection, timestamped events,
  comparison faults, expected results, equipment and measurement bindings,
  photo crop and markers, or native schematic crop and states. Enter the first
  event at second 0. Later events inherit untouched states. The initial pump
  is 1 or 2. A `lock` change of 0, 1 or 2 means alternate, Pump 1 or Pump 2.
  Trial faults use the existing station analysis effects. Empty text means
  healthy. The validator compares each `expect` with a modeled signal, coil,
  contact or native line endpoint. If the expected result changes, review
  both the cause and the printed procedure.
- Edit the paired Markdown for field instructions, readings, decision
  branches and repair verification. The electrical-tests marker starts the
  second page. Timer values in double braces come from the native drawing.
- Edit [equipment.toml](../sources/field-troubleshooting/equipment.toml)
  for supported part knowledge, manufacturer references and meter endpoints.
  For an individual component, set `reference` to use its schematic Value
  as the heading and keep the Reference beside it. A blank Value falls back
  to the Reference. Set `show_part = true` to include the drawing's MFR and
  MFN when they add information. Use an explicit `title` for a group of parts.
  Use a numbered terminal such as `R1:8`, a named terminal such as
  `IR4:#NC`, a net such as `terminal:net=IN8`, or add `|value`
  to disambiguate a repeated reference. A binding compares two endpoints
  for native continuity. Revise a specification only with its supporting evidence.

From the septic directory, use the document environment with
`requirements-docs.txt`. Use Python 3.11 or later for built-in TOML support,
or install `tomli` in the Python 3.10 document environment. Use the
[isolated KiCad export workflow](../development.md) to create
`build/electrical-connectivity/native` before previewing. Preview one case
with its photographs, schematic overlays, procedure and expected states, or
build both panel candidates with the same exports.

```sh
python -m tools.field_troubleshooting validate
python -m unittest tests.test_electrical_field_troubleshooting
python -m tools.field_troubleshooting preview LK-R1-FEED --native-dir build/electrical-connectivity/native
python -m tools.field_troubleshooting build --native-dir build/electrical-connectivity/native
python -m tools.field_troubleshooting check
```

Alternatively, pass `--kicad-cli` and `--stock-table` to preview or build
with fresh local KiCad exports. Add `--station lakeside` or
`--station sandfilter` to build or check just that panel. The station PDFs
and their source/PDF checksum receipts are under
`build/guides/field-troubleshooting/`. Review each panel's copy in color and
grayscale before publishing it. The Electrical, Plumber and
Monitor guides remain the published reference set while the two panel guides
are in print review.

## Source Inputs, Evidence and Generated Artifacts

| File or group | Classification | Handling |
| --- | --- | --- |
| docs/sources/notebook/electrical-appendices.pdf and plumber-appendices.pdf | Authoritative prepared build inputs | Retain. The Electrical source contains the four panel photo exhibits. The Plumber source contains cleaned evidence and scan selections. Rebuilding those prepared pages from raw scans has not been automated. |
| docs/images/septic-system-overview.png and other guide illustration inputs | Authoritative presentation inputs | Retain. The guide renderer uses the existing image. |
| docs/engineering/references/ field photos, original scans and archived drawings | Site evidence or externally supplied reference, according to the item’s provenance | Retain reviewed copies with their evidence records under the [source policy](../../../docs/authority.md#sources-for-sharing). |
| [Router service port detail](../images/references/README.md) | Original Sun Chelan Shores illustration | Keep the editable SVG and check the port labels against the manufacturer's documentation. |
| ../guides/*.pdf, ../notebook/*.pdf and ../tools/guides/manifest.json | Reader copies and fingerprints | Keep in Git with the edited sources. |
| build/preview/, build/guides/, build/schematics/, build/previews/, build/schematic-build.json | Reproducible outputs | Recreate with make docs. Keep out of Git. |
| dist/ packages, manifests and checksums | Reproducible delivery outputs | Recreate with make package. Review before distributing. |
| Retained historical engineering sources | Evidence for current facts or open discrepancies | Keep only uniquely useful source evidence; regenerate disposable exports and remove superseded instructions. |
| Raw browser captures and test logs | Transient output | Keep in local test storage only while needed; do not keep them in the project. |

Keep the [property reference views](../images/septic-system-overview-prompt.md)
as source inputs. Follow [documentation authority](../../../docs/authority.md)
for retention and [project principles](../../../docs/project-principles.md)
for generated outputs.
