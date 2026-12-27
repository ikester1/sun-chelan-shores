# Documentation Authority

- Use executable code and tests to establish behavior for a named software revision.
- Use approved requirements to establish intended behavior and the decisions record for rationale.
- Use the hardware configuration register and its evidence for installed wiring. Mark proposed and unverified work explicitly.
- Use editable guide sources for reader instructions. Built PDFs are generated outputs.
- Use the saved KiCad 10 schematics for parts, connections and drawn settings;
  follow [Schematic Authority](#schematic-authority).
- Keep each specification in one authoritative source. Link to it from other
  references. Generate values into a printed guide when a technician needs
  them at the point of use.
- Record conflicting claims in project status or the hardware register with links to both records. Resolve only with evidence or explicit approval.
- Keep material rationale in the decisions record and unfinished work in [TODO](../TODO.md). System status records the present state and limits; hardware procedures/results remain in the checklist/register. Do not keep session logs, historical handoffs or pre-release changelogs.
- Follow [Verification and Records](#verification-and-records): hardware and installation checks live in each system's checklist; software development needs no verification records.

## Schematic Authority

The saved KiCad 10 schematics are authoritative for the parts they show
(manufacturer, part number and drawn value or rating), for how those parts
connect (which pins, terminals and nets join) and for the settings they record.
The [septic drawing manifest](../septic/docs/engineering/kicad-portability.json)
lists the current septic drawings.

No other part of the project may assume different parts or connections. Code,
configuration, simulator models and tools that depend on a drawn part or
connection obtain it from KiCad or are checked against it, so a disagreement
fails a check. Field wiring documents, such as worksheets, worklists, wiring
sheets and terminal tables that someone wires or tests from, meet the same
standard for every drawn terminal, pin and connection they state. Other
documents may repeat a part number or connection where the reader needs it
there. Prefer a link or a generated table, and correct any copy that disagrees.
Generated drawings, analyses and PDFs derive from KiCad in one direction.

The drawing does not specify behavior. Part behavior comes from manufacturer
specifications or from field or reviewed engineering evidence. Descriptive names
such as “high water float” carry their ordinary meaning and need no definition
in the drawing.

Field records hold what a drawing cannot establish, such as physical labels,
conductor routing and dated test results. Keep planned circuits in their
proposal records until the design is drawn in KiCad. When field evidence
disagrees with a drawing, record the conflict as the list above requires.
Resolve it by correcting the drawing or the installation, not by recording a
competing version elsewhere.

## Finding Published Material

Use the root README to direct HOA members to [Published Guides](../guides/README.md).
Group approved reader and field materials by system and audience there. List
print-ready stickers under **Equipment Labels** for the relevant system and
link to them from any guide that describes their use.

Keep editable artwork and print or generation instructions in the system area.
For septic labels, use [septic/docs/labels/](../septic/docs/labels) for those sources and
[labels/](../labels) for approved print-ready PDFs. Use the corresponding
freshwater paths when the first freshwater label is needed. Track the editable
sources and approved PDFs in Git. Keep draft exports with local build output.

## Sources for sharing

The reviewed photographs may show the houses, access route and equipment.
Keep house numbers, street addresses, owner identities, contact details,
precise coordinates and access codes out of the source files and exports.
Use blank forms in the notebook. The HOA keeps completed forms, unredacted
records and original location files private.

Keep the original `sun-chelan-infrastructure` repository intact and private.
Use it to consult historical evidence. Make changes in `sun-chelan-shores`.
If a correction needs material from the original, review the specific text,
image or drawing and its metadata before copying it into this project.

The owner confirmed HOA ownership of the commissioned historical engineering
documents and permission to use the Orenco drawings and documents. Preserve
the [source credits and notices](../NOTICE.md). For any new material, check
the right to share it and inspect the actual files, including metadata,
embedded images and thumbnails. Review changes before committing. A later
deletion leaves earlier revisions in Git history.

Changing repository visibility requires separate owner approval.

## Household Notebook

The [complete notebook](../notebook/sun-chelan-notebook.pdf) and its
[Household section](../notebook/household.pdf) are standard reader copies.
Keep both in version control and link the complete PDF directly from the main
README. The [editable inserts](../notebook/inserts.md) own the index, well
introduction and handoff. Keep model numbers in the freshwater equipment
record and operating instructions in their guides.

The normal [guide build](../tools/guides/build_guides.py) runs the
[notebook assembly](../tools/guides/build_notebook_proof.py) when the inputs
change. Verify the five contributing guides, inserts, artwork, assembly code
and both output checksums together. Keep the notebook separate from the seven
guides used by software packages. A current build does not establish field
acceptance or approval to issue household copies.

## Navigable References

Follow [guide/navigation conventions](../style_guide.md#reproduce-the-guide-set)
for link presentation. Document navigation must remain read-only.

## Audience and Editorial Ownership

[Audience Profile](audience-profile.md) owns reader background and needs;
[Writing Style Guide](../style_guide.md) owns voice, terminology and presentation,
including audience-specific conventions. Other current documents link to these
owners rather than restating them. Engineering requirements still own behavior,
permissions and facts; interface references retain exact labels, metrics, schemas,
visual behavior and implementation contracts. Record a genuinely new exception
with the appropriate owner rather than creating another local profile or style.
PDF typography, colors and margins are owned by
[septic/docs/guides/pdf-style.ini](../septic/docs/guides/pdf-style.ini).
[check_style_ownership.py](../septic/tools/check_style_ownership.py), run by the guide
checks and unit tests, rejects any current file repeating eight or more consecutive
words of either owner, and any PDF builder with typed-in style values. History records are exempt. It cannot detect reworded copies.
Remove explicitly obsolete material after checking dependencies and carrying forward
any still-required facts. Do not create an archive merely to retain superseded instructions.

## Behavior and Guide Reconciliation

When the owner reports saving a guide, review and rebuild affected editions
locally unless the request is for a draft or review only. Identify changed
sources and preserve the owner’s wording. If an approved guide anticipates a
future installation, record the distinction in system status or the hardware
register.

For edits to code, requirements or verified hardware, use the
[septic impact map](../septic/docs/documentation-impact.json) to find sources,
guide sections and regression tests. The map indexes the owners of each fact.
Add a freshwater map when that system has actual guide dependencies.

Compare affected sections with approved requirements, code and tests, and
verified installation facts. Report sections changed or reviewed unchanged,
discrepancies, practical effects and deferred work. Record remaining limits in
system status. Matching checksums establish file freshness only.

From `septic/`, run `python3 tools/check_guide_contracts.py --changed-from <revision>`
to list affected sections, including untracked inputs. Use `make guide-check` to
check contracts, the seven guides and both notebook PDFs without rebuilding.
The unit suite checks known contradictions and generated examples. Guide
builders and archive packaging reject failed contracts. Examples use common
formatters and isolated handlers without real SMS or hardware. The four
infrastructure-only builds use static checks (`--system-only`). Monitor and
maintainer builds use the full checks.

For guide updates and substantial distributions, review facts, terminology,
clarity and section order separately from freshness and rendered pages.
Preserve direct emergency actions, trade terms and compact tables. Rebuild
only affected outputs during routine work. Implementation still requires
authorization.

The [guide build](../guides/README.md#update-the-published-septic-guides)
updates the PDFs in `guides/` and `notebook/` and their manifest together. There is no
separate publication step. Verify the source fingerprints and file checksums,
inspect the changed pages and links, and report the results. For a draft, use
`--preview` to keep the reader copies, manifest and package inputs untouched.
A commit, push or Windows release requires separate authorization.

## Self-Contained Current Field Documents

As installed details are confirmed and incorporated, current guides replace the
superseded material; readers must not need the old notebooks to use them.
Remove superseded appendix copies and references from the current reading path.
Remove obsolete copies and update their references; do not keep them merely to
document earlier versions. Preserve evidence only where it still supports current
facts, unresolved questions or significant verification. Keep explicit uncertainty
for details not yet verified. State installed facts directly. Record field-test results with their date and
scope. Identify independent measurements and open verification when they matter.
Apply this policy to both systems.

## Verification and Records

The owner is the sole developer and does not want records of software
development steps. Do not create dated verification records, test-result
archives, review reports, session logs or pre-release changelogs for software,
build, packaging or documentation work; the short handoff page stays a pointer list.
Report check results to the owner in the reply. When a change alters what is
current or pending, update the system status in a sentence or two; tests and
checks remain the evidence and can be rerun.

Keep every check that needs real equipment, the carrier or the site in that
system's hardware and installation checklist:
[septic](../septic/docs/engineering/hardware-bring-up.md); create a freshwater
checklist when the first such check exists. Each item says what to check and what
passing looks like. When a hardware or field result is reported, record it there
or in the hardware register. Distinguish recorded field results, independent
measurements and formal acceptance. Field facts that
current designs depend on belong in the engineering records that use them.
