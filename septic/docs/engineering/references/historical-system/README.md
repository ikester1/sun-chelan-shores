# Historical service records

These records come from HistoricalDocs.zip and the HOA’s original site
photographs. The HOA keeps the originals privately. The copies here
retain the full pages with personal and contact details obscured.

- [Plumber service diagrams](plumber-service-diagrams.pdf) collects the five
  service sheets. The [filter scan](LiftStationFilters.jpg) includes the
  installation date. The [trench detail](DrainField.jpg) shows the sizing notes.
- [Sand Filter fax](SandFilterTimerAndFloatSettings.pdf) contains the cover
  and the recommendation. The [prepared exhibits](../../../sources/notebook/plumber-appendices.pdf)
  preserve both. The reader guide includes the recommendation alone.
- The [original float sketch](../site/sandfilter-float-notes.jpeg) shows
  the handwritten notes in context.

The [Lakeside controller schematic](../../lakeside-schematic/lakeside-controller.kicad_sch)
governs current alarm wiring and component IDs.

## Float identification

| Float | Lakeside 2003 wire IDs | Sand Filter 2004 wire IDs |
| --- | --- | --- |
| High Water | 51 / 52 | 1 / 2 |
| Lag | 53 / 56 (shared return) | 3 / 4 (branch to 6) |
| Lead | 54 / 56 | 5 / 6 |
| Pumps Off | 56 / 55 | 7 / 6 |
| Redundant Off | 57 / 58 | 9 / 2 |

These are conductor IDs, distinct from the float numbering and the
Lakeside control-side circuit labels 1–5. The parent Lakeside sheet
records the float wire IDs without changing its nets. Sand Filter
numbers are cross-referenced to the installed controller drawing.

## Conflicts and limits

1. The June 2023 disconnect left the former remote supply unused. The
   current Lakeside sheet shows the always-on substitute for R1.
2. The current Lakeside sheet shows IR1 to R3 (4) and IR4 to R4 (5) without
   series R1 contacts in either local alarm path.
3. The current Lakeside sheet shows the common horn branch. The SR holding
   contact uses 9–5. The Horn Silence switch uses terminals 9–14.
4. The Sand Filter float scan is a 2004 service record. Its low-level
   relay destination is written HL1, and its generic float artwork is
   insufficient to establish switch polarity. The installed controller drawing and installed normally open switches govern.
5. The drainfield trench scan prints 1,800 divided by .04 alongside
   4,500 square feet. These values do not reconcile arithmetically.
   Retain the drawing as historical and confirm the approved design
   before using the rate for work.
6. The 1996 Orenco fax recommends an Off setting near the original pump's
   29-inch minimum liquid level. This is historical advice, distinct
   from the later 38-inch Off field note and current pump requirements.
   The fax cover refers to four pages. The supplied document has two.
7. The filter sheet records 4-inch Orenco Biotube effluent filter
   installation on June 20, 2001. The scan does not establish the
   installed cartridge length or number of filters.

These scans do not establish the Lakeside elevations between alarm and spill.
The [shared tank reference](../../tank-reference.json) provides the provisional
simulator elevations.
