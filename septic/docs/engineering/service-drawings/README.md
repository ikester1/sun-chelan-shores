# Service Drawing Sources and Conventions

## Authority and Scope

Edit electrical design only in the [native KiCad drawings](../kicad-portability.md).
Generated drawings, service data and receipts are disposable derivatives.
The service set covers nominal panel timing, hydraulic
flow and float records, and proposed monitor terminal connections and interface holds.
The Lakeside controller schematic also governs the separate alarm enclosure.

## Identification in KiCad

- **Reference:** use a unique component designation that agrees with the installed
  marking where known. Do not silently assign installed identities to `?`, blank
  or repeated references. Preserve historical designations until reviewed.
- **Pin number:** copy the device or terminal marking literally. A pin name,
  symbol location or relay function is not a substitute for a terminal number.
  A blank or duplicated pin number prevents a resolved endpoint claim.
- **Value:** retain the existing component value/model; generators never rewrite it.
- **Net labels:** electrical continuity only. A net can contain multiple wires,
  branches and jumpers. Net names, including numeric names, are not automatically
  physical wire numbers. Repeated colors do not imply continuity.
- **Cable/connector identities:** use actual KiCad symbols and numbered pins/cores
  when these are established. Show mating halves and verified conductor assignments
  in the design. A pictorial line cannot define a verified cable termination.

Physical wire numbers, colors, gauges, cable cores, voltages and protective-earth
arrangements must have authoritative evidence and an unambiguous association to
the relevant conductor or connection. Do not assign a single wire number or gauge
to a branched net and expand it into a fabricated wire schedule. The float-sheet generator uses the saved contact symbols and native net graph,
including the wire-marking text immediately beside the float branches. Lakeside
numbers are associated with the uniquely nearest vertical connected conductor
within the drawing's marking offset. Sand Filter numbers and colors are read
beside the individual float pin; an unmarked common return uses the marked
branch on the same native net. Ambiguous or missing markings stop generation.
Unrelated free text elsewhere in the controller is not a wire schedule.

## Generate and Review

Use the existing documentation Python environment, GNU Make and KiCad 10.0.6.
From [septic/](../../..):

```sh
make service-diagrams DOC_PYTHON=/path/to/document-python
make docs DOC_PYTHON=/path/to/document-python KICAD_CLI=/path/to/kicad-cli
python3 tools/build_service_set.py --check
```

| Generated sheet | Guide destination |
| --- | --- |
| Nominal timing and panel indication reference | Electrical S1; Plumber S2 |
| Native common monitor schematic and equipment arrangement | Monitor Installation & Service Guide A1 |
| [Lakeside pickoff schedule](../fieldwork/lakeside-monitor-wiring-worklist.md#pickoff-schedule) | [Lakeside worksheet](../../../../docs/field-guides/lakeside-monitor-installation-worksheet.pdf) |
| Hydraulic flow, dimensions and float records | Plumber S1 |
| [Sand Filter pickoff schedule](../fieldwork/mountainside-monitor-wiring-worklist.md#pickoff-schedule) | [Sand Filter worksheet](../../../../docs/field-guides/sandfilter-monitor-installation-worksheet.pdf) |

The sheets are under `build/service-drawings/`. Integrated reader editions are
in [guides/](../../../../guides/README.md). `service-data.json` retains source-derived hydraulic and panel timing
records. `set-receipt.json` records declared input/output hashes and tool
versions. `--check` and packaging reject
stale, modified or incomplete service outputs. No electrical baseline is accepted
automatically. A guide build updates reader PDFs and checksums together.
Review the updated exhibits and verify the guide checksums.

Review both pages of each station worksheet after rebuilding. Check KiCad
terminal identities, wire identifications, supply assumptions and writing space.
Copy the reviewed `*-monitor-installation-worksheet.pdf` files from
`build/service-drawings/` to `../docs/field-guides/` from the septic directory.
Keep the completed forms outside Git.

### Automatic Rebuilding While Editing

```sh
make watch-docs DOC_PYTHON=/path/to/document-python KICAD_CLI=/path/to/kicad-cli
```

This optional foreground watcher uses the documented Linux/WSL toolchain. It
polls source fingerprints every 1.5 seconds, waits for edits to settle, and runs
one `make preview-docs` build at a time. A kernel-managed lock prevents duplicate watchers.
Stop it with Ctrl+C. Failed or interrupted builds leave no new verified watch
receipt. Save corrections to retry. The watcher writes drafts to
`build/preview/guides/` and leaves reader PDFs, package evidence, KiCad sources
and Git untouched. `tools/watch_docs.py --once` refreshes stale previews once
and exits. Use a full infrastructure checkout for the shared build tools.

## Source Selection and Limits

- The common monitor native schematic combines proposed terminal relationships with a readable equipment arrangement; it is exported directly.
  The service generator checks exact terminal partitions and distinct
  sensing common, DC return, chassis, shield and candidate serial reference.
  Check the full design against the drawings and the enabled subset against the native release.
  Neither graph validation nor publication resolves installation holds.
- Route geometry and tank/valve facts come from named tables in `plumber.txt`.
  The Sand Filter tank dimensions and float elevations come from the
  [shared tank reference](../tank-reference.json). Conductor markings, contact
  type, part number and electrical connection come from the saved controller
  schematics. The float presentation record selects and orders drawn floats; it
  contains no independent electrical connection table. Other table headings and
  formats are checked; missing data are not replaced with defaults.
  Supporting scans remain in the guide appendices. Marker spacing is schematic;
  conflicting or unmeasured float elevations remain explicitly unverified.
- Nominal Lead timing is read from native controller annotations. Unreadable
  settings stop generation; contradictory percentage/duration annotations are
  flagged. `tools/generate_controller_timing.py` generates nominal runtime
  defaults from those settings. `--check` and packaging reject stale generated
  defaults. Installation settings and simulation experiments retain explicit
  overrides. Device names are not used to infer operating behavior.
- Source changes flag the three service-bearing guides conservatively because
  they share the generator and resource closure. No runtime code depends on these
  tools, diagrams, receipts or the watcher.

## Approved Lakeside Identifiers

AL2 identifies the High Level lamp and AL3 the Redundant Off/Low Level lamp.
DT1 is a drawing-only identifier for an unnumbered screw terminal. The source
field `Service.Identity = drawing-only` marks that convention.

## Float Wiring Sheets

Generate the combined pictorial and conductor sheets with the
[float record builder](../../../tools/build_float_records.py). It reads
terminal connections and wire markings from the saved KiCad drawings and
checks the Lakeside float part numbers. Compare the printed markings with
the [Lakeside field record](../lakeside-float-wiring.md) and
[Sand Filter evidence](../references/historical-system/README.md).
Verify the Sand Filter terminal designations against the
[installed schematic](../sandfilter-schematic/sandfilter-controller.kicad_sch)
and the panel before using the wire markings for service.

Show junctions, crossings, contact types and part identification. Float
spacing is schematic. Conductor tags identify the marked leads and do not
specify terminal-strip layout, float elevations or cable lengths. The Plumber
and Electrical Guides include the generated sheets.
