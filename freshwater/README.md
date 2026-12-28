# Freshwater Supply System

**[Open the Household section](../notebook/household.pdf)** and choose **Freshwater**
for the well cross-section, service checks, lab tests and **If water may be unsafe**.
**Annual responsibilities** starts on page 2, followed by the **Annual service
calendar** on page 3 and **Contacts** on page 4.
Use the [system records](records.md) for the Group B approval, well tag, drilling
log, pump test, sanitary protection history and source references.

Our HOA operates one well serving all five lots at Sun Chelan Shores. Four have homes. The fifth
uses well water for lawn irrigation in summer. Six pressure tanks
provide a reserve so the pump can remain off during short draws. As the
pressure falls, a switch starts the well pump. It runs until the tanks
reach the upper pressure setting.

![One well supplies six pressure tanks serving four homes and summer irrigation on the fifth lot](../docs/introduction/freshwater.svg)

The [Site Orientation and Field Guide](../guides/site-orientation-and-field-guide.pdf)
is a two-page introduction for visiting service crews. It covers access to both
systems and lists the well dimensions, pump, tanks and pressure switch.

## Looking up a part

The field guide lists the pump, pressure tanks and switch under
**Equipment and Panel Quick Reference**. For a replacement quote, use the
model listed there and confirm it against the installed unit. The
[equipment record](equipment.ini) identifies the source and date of the
information. The recorded water depth is a historical observation and can
differ from the current level.

## How the two systems are connected

Most indoor water eventually enters the [shared septic system](../septic/README.md).
If the Lakeside pump tank fills faster than the pumps can empty it, reducing
the water supply limits further inflow. The
[planned well shutoff](../docs/field-guides/well-pump-interlock.md) would
trip the well pump breaker at high water. Even then, the pressure tanks
could supply water for a time. Installation and testing are pending.

For a loss of tap water, follow **If Tap Water Stops Unexpectedly** in the
[HOA Septic System Guide](../guides/hoa-system-operating-manual.pdf).
The [optional monitors](../septic/README.md#optional-septic-monitors) would
report conditions by text independently of the shutoff.

[Homeowner notebook](../notebook/README.md) · [Project overview](../README.md) · [All seven guides](../guides/README.md)

## Maintaining the records

Keep completed service records, lab reports and personal details private. Use the
[field checks](records.md#current-equipment-and-field-checks) to confirm equipment.
Record the source, date and any conflicts before revising published descriptions.
Current operating pressures still need field verification.
The [system record](records.md#how-we-identified-the-system) explains why the
connection counts differ and which questions remain open.

### Freshwater guide dependencies

| If this changes | Review these pages and checks |
| --- | --- |
| [Equipment](equipment.ini) or field identification | **Equipment and Panel Quick Reference** in the field guide, **Our shared well** and **Well service** in the [inserts](../notebook/inserts.md#our-shared-well). |
| Construction evidence or [section drawing](well-section.svg) | [Drilling record](records.md#construction-and-original-test), **Inside our well**, field guide depth labels and drawing scale. The SVG uses 10 drawing units per foot below the ground line at y = 80. |
| District conditions, manufacturer guidance or state rules | [Service and drinking water references](records.md#service-and-drinking-water-references), **Annual service calendar**, **Well service**, **Testing our drinking water**, **Collecting and delivering samples**, **If water may be unsafe** and the [shared contact sheet](../notebook/inserts.md#contacts). |

Follow the [notebook replacement checks](../notebook/README.md#make-a-replacement).
The [assembly tests](../tools/guides/test_notebook_proof.py) check the printed
references, freshwater bookmarks and contact sheet in both editions.

The [well pump interlock and RO alarm plan](../docs/field-guides/well-pump-interlock.md)
includes the field worksheet and the steps for updating the drawings.

## Equipment Details

Edit [equipment.ini](equipment.ini) in a plain-text editor such as Notepad.
Fill in the values after the equals signs. Enter horsepower and flow as numbers,
voltage as a number in volts or with its unit, and phase as `1` or `3`. Use the
`[well]` section for the inside diameter, finished depth (`well_depth`),
separate site observation (`reported_depth`), dated water level and drop-pipe size.
Include the units with each measurement. The tank count is a
whole number, and the models line can list different models if needed. Leave
unknown values blank. Use the optional source and date lines to identify the
evidence.

To trace a depth into print, follow `well_depth` through `field_values` in the
[field filler](../tools/guides/freshwater_equipment.py). It labels the log value
**Finished depth** and prints **Reported depth** only when the site record has
a value. After the build, `test_freshwater` in the
[notebook tests](../tools/guides/test_notebook_proof.py) checks that both
readings retain their labels on the field sheet in the Household tab.

The [shared guide rebuild](../guides/README.md#update-the-site-orientation-and-field-guide)
fills the equipment table from this file. Review the equipment table in the rebuilt PDF. Use
`--preview` to check a draft without replacing the reader copy.

Follow the [documentation authority policy](../docs/authority.md),
[audience profile](../docs/audience-profile.md) and
[writing style guide](../style_guide.md). Keep credentials and private runtime
data in restricted storage.

Follow [Verification and Records](../docs/authority.md#verification-and-records).
Use the [active backlog](../TODO.md#freshwater-records) for unfinished records.
