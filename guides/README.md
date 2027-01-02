# Published Guides

**[Open the complete homeowner notebook (PDF)](../notebook/sun-chelan-notebook.pdf)**
to print the Household, Plumbing and Electrical tabs in one job. A separate
[Household PDF](../notebook/household.pdf) opens with the index and **Annual
responsibilities**, including the calendar, shared contact sheet and update
instructions. The freshwater and septic sections, guest handout and two-page
field guide follow.

Use the individual guides below for a specific service call or a replacement
section. The [assembly instructions](../notebook/README.md) cover printing, section
covers and which sheets to lend on a service call.

## Shared Freshwater and Septic Systems

| Audience | Guide |
| --- | --- |
| Homeowners | [Freshwater in the Household tab](../notebook/household.pdf) covers our well, service checks, lab tests and contamination response. |
| Visiting service crews | [Site Orientation and Field Guide](site-orientation-and-field-guide.pdf) |

The [well interlock plan](../docs/field-guides/well-pump-interlock.md) includes
a printable worksheet for the proposed breaker trip and low-level alarm change.
Installation and testing are pending. Do not rely on automatic shutoff.

## Septic Wastewater System

| Audience | Guide |
| --- | --- |
| Homeowners and HOA representatives | [HOA Septic System Guide](hoa-system-operating-manual.pdf) |
| Guests and homeowners | [Guest Handout](guest-handout.pdf) |
| Plumbers and hydraulic service contractors | [Plumber & Hydraulic Service Guide](plumber_hydraulic_guide.pdf) |
| Electricians and control panel technicians | [Electrical & Controller Reference Guide](electrical_controller_reference_guide.pdf) |

## Optional Septic Monitoring

Add a **Septic Monitoring** tab after Electrical when the HOA wants it.
The Household, Plumbing and Electrical sections stand on their own.
Start with the Lift Station. Keep the Sand Filter instructions for a later installation.

| Audience | Guide |
| --- | --- |
| Households and the HOA | [Septic Monitor Guide](monitor_guide.pdf) · [Simulator for Windows](https://github.com/ikester1/sun-chelan-shores/releases/tag/distribution-9) |
| Monitor installers and service technicians | [Monitor Installation & Service Guide](monitor_service_guide.pdf) · [Router software for bench testing only](https://github.com/ikester1/sun-chelan-shores/releases/tag/monitor-1.13-bench) |
| Bench testers and builders | [Septic Monitor Test Fixture Guide](../septic/bench-fixture/pcb/output/pdf/das-fixture-assembly-and-test.pdf) · [Fixture kit for Windows](https://github.com/ikester1/sun-chelan-shores/releases/tag/fixture-k9-1) |

Print the guides in table order, starting each on a fresh sheet. Keep their own
page numbers. Use Letter paper and long-edge duplex for the reading pages.
Print **Service records** separately for private use and the wide **Common
Monitor Schematic** on landscape paper, folded to fit. Insert the relevant
worksheets after the schematic. Print the fixture guide at actual size for
its board drawings. It can stay at the bench.

### Monitor Installation Field Worksheets

Print the [Lakeside worksheet](../docs/field-guides/lakeside-monitor-installation-worksheet.pdf)
or [Sand Filter worksheet](../docs/field-guides/sandfilter-monitor-installation-worksheet.pdf)
for the supply checks and controller pickoffs. Record actual terminations and
measurements under the approved field procedure. Keep completed records with the HOA.

### Equipment Labels

One identical sticker serves every monitor installation. Review the
[universal Wi-Fi commissioning proof](../labels/septic-monitor-wifi-proof.pdf)
and [preview](../labels/septic-monitor-wifi-proof.png). It uses the fixed
**Septic Monitor** network and a direct offline address. Actual equipment and
iPhone validation are required before final printing. Editable source and
commissioning instructions are in [equipment labels](../septic/docs/labels/README.md).

## Update the Site Orientation and Field Guide

For a change in equipment, update [equipment.ini](../freshwater/equipment.ini).
For changes to the route, access instructions or layout, edit the
[Writer source](../docs/field-guides/site-orientation-and-field-guide.odt).
Preserve its two named fields. The build fills them from the equipment record
in a temporary copy and uses LibreOffice to export the PDF.

From the repository root, run `python3 tools/guides/build_guides.py --scope shared`.
Use `--writer-cli` or set `SOFFICE` if LibreOffice is outside your PATH. From WSL,
you can use `"/mnt/c/Program Files/LibreOffice/program/soffice.exe"`.
Review the equipment table and changed pages against the field records.

## Update the Published Septic Guides

Save your changes to the [editable sources](../septic/docs/guides/README.md).
If you’re working with the assistant, saying “I updated a guide” starts the
[review and build](../docs/authority.md#behavior-and-guide-reconciliation).
Ask for a preview if you want a draft.

For a manual update, use the [document environment](../septic/docs/development.md)
from the repository root. Set `KICAD_CLI` when KiCad is outside your PATH.
The first command updates changed guides and assembles the notebook in the same
build. The second checks all seven guides and both notebook PDFs without
writing files.

```sh
python3 tools/guides/build_guides.py
python3 tools/guides/build_guides.py --check
```

The [manifest](../tools/guides/manifest.json) records the source fingerprints
and the exact PDF checksums. A change to the HOA, guest, field, plumbing or
electrical guide also refreshes both PDFs in [notebook](../notebook/README.md).
Changing just the inserts or either well illustration uses the existing guides.
See [notebook maintenance](../notebook/README.md#make-a-replacement) for the
sources, pagination checks and tests.

Review the changed pages, drawings and links. Commit the sources, affected
PDFs and manifest together. [Push verification](../septic/docs/development.md#github-checks)
checks the printed references. Updated PDFs ship with the next software
release. Existing installer downloads keep their original copies.

### Build options

| Option | Result |
| --- | --- |
| No option | Rebuild changed, missing or mismatched guides and notebook PDFs. |
| `--preview` | Write drafts under `septic/build/preview/`. Without a scope, also assemble both notebook previews. Published copies and package inputs stay unchanged. |
| `--scope hoa` or `--scope guest` | Render just the HOA manual or guest handout. |
| `--scope monitor` | Render both Monitor guides using verified schematic evidence. |
| `--scope service` | Render the two trade and two Monitor guides. |
| `--scope system` | Render the HOA, guest and two trade guides using infrastructure-only checks. |
| `--scope septic` | Render all six septic guides and the internal Software Maintainer Reference. |
| `--scope maintainer` | Rebuild the internal reference alone. |
| `--scope shared` | Render the shared site guide with LibreOffice. |

Combine `--preview` with a scope to see a particular draft, even if its inputs
are unchanged. Run the regular build when ready. A scoped build that updates
a notebook section also checks the other contributing guides. If more than
one section needs updating, run the default build. For stale drawing evidence, use `make docs` in `septic/`.

The simulator and Windows setup bundle all seven reader PDFs. The native monitor
bundles the HOA, guest and two Monitor PDFs from the same directory. The native
and development simulator archives also carry the internal reference from
`septic/build/guides/`. That document stays outside the reader index.
