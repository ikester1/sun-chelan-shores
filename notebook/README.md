# The homeowner notebook

**[Open the complete notebook (PDF)](sun-chelan-notebook.pdf)**

Each household’s binder combines operating instructions with two technical
sections that can go out on a service call. The complete PDF is already
in binding order. You can also [print the Household tab alone](household.pdf).

**Review edition.** Assemble one proof before making the four household
copies. The [well shutoff](../septic/docs/status.md#reader-guides-and-fieldwork)
awaits installation and testing. The [plumbing guide](../TODO.md#documentation)
is still a draft.

## Print and assemble one copy

1. Save the complete PDF and open it. On a computer choose **Print**. On an
   iPad open the saved PDF and choose **Share → Print**.
2. Choose **US Letter** (8½ × 11 inches), **color**, **one page per sheet**
   and **single-sided**. Select **Fit to printable area** if available.
   The wide drawings already face the binding edge. Try a wiring diagram
   first to check that you can read the small labels.
3. Punch the left edge and file the pages in a one-inch three-ring binder.
   Use the three main tabs **Household**, **Plumbing** and **Electrical**.
   The seven numbered covers have staggered marks along the right edge.
   The index comes first, followed by **01 Annual responsibilities**.
4. Pencil in **Contacts** immediately after the calendar. The sand filter
   gate combination goes below the landowner and JROC entries. Print an
   extra [guest handout](../guides/guest-handout.pdf) to leave in the house.

![The blue pipe route from the turnaround to the sand beds and the purple route to the drainfield](../septic/docs/images/septic-system-overview.png)

## Find a sheet

The first page lists PDF page numbers. Its highlighted line opens **Annual
responsibilities**. Each numbered section has a matching bookmark. The index
also opens the calendar, contact sheet and update instructions directly. The guides keep their own
printed page numbers so they still work when removed from the binder.
Match the edition date and use the **PDF page number** in the print dialog.

| If you need to… | Open |
| --- | --- |
| Take over the shared systems and see what to bring to the Memorial Day meeting | **Annual responsibilities**, page 2 of the [Household tab](household.pdf) |
| Plan well service, septic inspection and water testing | **Annual service calendar**, page 3 of the [Household tab](household.pdf) |
| Replace the pencil-in directory for both systems | **Contacts**, page 4 of the [Household tab](household.pdf) |
| Find the well cross-section, service checks, lab choices, sample collection or contamination instructions | [Household tab](household.pdf) |
| Look up septic care, alarms or the annual septic inspection | [HOA Septic System Guide](../guides/hoa-system-operating-manual.pdf) |
| Leave instructions for visitors | [Guest handout](../guides/guest-handout.pdf) |
| Show someone where to go or look up a model | [Site Orientation and Field Guide](../guides/site-orientation-and-field-guide.pdf) |
| Trace pipes, tanks and valves | [Plumber & Hydraulic Service Guide](../guides/plumber_hydraulic_guide.pdf) |
| Trace a circuit at either station | [Electrical & Controller Reference Guide](../guides/electrical_controller_reference_guide.pdf) |

**For a service visit**, lend the two-page field guide and the matching
trade section. Include the completed Contacts sheet if the crew needs
phone numbers or access to the sand beds. The standalone septic guide
includes its own contact form. The notebook uses the combined directory
in its place.

The [two optional monitor guides](../guides/README.md#optional-septic-monitoring)
are available separately. Keep completed service records with the HOA.

## Make a replacement

For a lost sheet, print from the matching PDF above. For a new edition,
the person maintaining the notebook can use the following steps.

1. Edit the [inserts](inserts.md) for the cover text, index, calendar,
   blank directory, update instructions and freshwater pages.
   The [supply overview](../docs/introduction/freshwater.svg) and
   [well cross-section](../freshwater/well-section.svg) have separate editable drawings.
   Check the [freshwater dependencies](../freshwater/README.md#freshwater-guide-dependencies)
   against the sources before updating the field guide or household pages.
   For equipment details or operating instructions, follow the
   [guide editing instructions](../guides/README.md#update-the-site-orientation-and-field-guide).
2. With the [document tools](../septic/docs/development.md) installed,
   run these commands from the project folder.

   ```sh
   python3 tools/guides/build_guides.py
   python3 tools/guides/build_guides.py --check
   python3 -m unittest discover -s tools/guides
   ```

3. Open the two updated PDFs in this folder. The [assembly code](../tools/guides/build_notebook_proof.py)
   calculates the cover positions, tab ranges and index links. Check each
   printed section marker and the first page of its contents together.
   Check that the index opens **Annual responsibilities** and that the
   calendar, Contacts and update instructions follow in order. Verify that
   the gate field appears only once. Check that **Collecting and delivering
   samples** specifies the utility room sink’s cold tap for both samples
   and leaves the house number blank in both published PDFs.
   For a draft, use `--preview` on the first command and look
   in `septic/build/preview/notebook/` instead.
4. Check the printed index, model numbers and drawing labels. Replace the
   index and changed sections in all four binders. Carry forward each
   household’s handwritten entries separately. See [backups](../docs/maintenance.md#recover-the-whole-project).

[Project overview](../README.md) · [Freshwater](../freshwater/README.md) · [Septic](../septic/README.md)
