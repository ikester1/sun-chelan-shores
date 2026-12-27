# The homeowner notebook

**[Open the complete notebook (PDF)](sun-chelan-notebook.pdf)**

Each household’s binder combines operating instructions with two technical
sections that can go out on a service call. The complete PDF is already
in binding order. You can also [print the Household tab alone](household.pdf).

**Review edition.** Assemble one proof before making the four household
copies. The [well shutoff](../septic/docs/status.md#reader-guides-and-fieldwork)
awaits installation and testing. The HOA still needs to review the
[plumbing draft and printed proof](../TODO.md#documentation).

## Print and assemble one copy

1. Save the complete PDF and open it. On a computer choose **Print**. On an
   iPad open the saved PDF and choose **Share → Print**.
2. Choose **US Letter** (8½ × 11 inches), **color**, **one page per sheet**
   and **single-sided**. Select **Fit to printable area** if available.
   The wide drawings already face the binding edge. Try a wiring diagram
   first to check that you can read the small labels.
3. Use a one-inch three-ring binder and three dividers. Label the tabs
   **Household**, **Plumbing** and **Electrical**. The first sheet lists
   the PDF page ranges. Punch the left edge and file the sheets in order.
4. Leave the handoff and Contacts sheets blank during review. Print an extra
   [guest handout](../guides/guest-handout.pdf) to leave in the house.

![The blue pipe route from the turnaround to the sand beds and the purple route to the drainfield](../septic/docs/images/septic-system-overview.png)

## Find a sheet

The printed page numbers restart in each guide so a reference remains
useful when a section leaves the binder. To replace a sheet, match the
edition date on the first page, locate the sheet in the PDF and enter its
**PDF page number** in the print dialog.

| If you need to… | Open |
| --- | --- |
| Read the index, well overview or handoff | [Household tab](household.pdf) |
| Look up daily care, alarms or the annual inspection | [HOA Septic System Guide](../guides/hoa-system-operating-manual.pdf) |
| Leave instructions for visitors | [Guest handout](../guides/guest-handout.pdf) |
| Show someone where to go or look up a model | [Site Orientation and Field Guide](../guides/site-orientation-and-field-guide.pdf) |
| Trace pipes, tanks and valves | [Plumber & Hydraulic Service Guide](../guides/plumber_hydraulic_guide.pdf) |
| Trace a circuit at either station | [Electrical & Controller Reference Guide](../guides/electrical_controller_reference_guide.pdf) |

**For a service visit**, lend the two-page field guide and the matching
trade tab. Keep the handoff and Contacts sheets at home. Keep completed
forms and access information private.

The [two optional monitor guides](../guides/README.md#optional-septic-monitoring)
are available separately. Keep completed service records with the HOA.

## Make a replacement

For a lost sheet, print from the matching PDF above. For a new edition,
the person maintaining the notebook can use the following steps.

1. Edit the [inserts](inserts.md) for the index, well overview or handoff.
   The well drawing comes from the [freshwater illustration](../docs/introduction/freshwater.svg).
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
   calculates the tab ranges and checks the headings that locate the private
   sheets. If the household layout changes, review those checks and the printed
   index together. Its septic page numbers come from the printed guide headings.
   Keep the handoff and Contacts sheets at the end of the Household tab.
   For a draft, use `--preview` on the first command and look
   in `septic/build/preview/notebook/` instead.
4. Have a second owner check the printout. After approval, replace the index
   and the same changed sections in all four binders. Carry forward private
   entries separately. See the [maintainer handoff](../docs/maintenance.md)
   for backups.

[Project overview](../README.md) · [Freshwater](../freshwater/README.md) · [Septic](../septic/README.md)
