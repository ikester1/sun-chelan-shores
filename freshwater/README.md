# Freshwater Supply System

A single well supplies all four homes at Sun Chelan Shores. Six pressure tanks
provide a reserve so the pump can remain off during short draws. As the
pressure falls, a switch starts the well pump. It runs until the tanks
reach the upper pressure setting.

![One well supplies six pressure tanks serving four homes](../docs/introduction/freshwater.svg)

The [Site Orientation and Field Guide](../guides/site-orientation-and-field-guide.pdf)
is a two-page introduction for visiting service crews. It covers access to both
systems and lists the well dimensions, pump, tanks and pressure switch.

## Looking up a part

Page 2 of the field guide lists the pump, pressure tanks and switch under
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

For a loss of tap water, follow page 3 of the
[HOA Septic System Guide](../guides/hoa-system-operating-manual.pdf).
The [optional monitors](../septic/README.md#optional-septic-monitors) would
report conditions by text independently of the shutoff.

[Homeowner notebook](../notebook/README.md) · [Project overview](../README.md) · [All seven guides](../guides/README.md)

## Maintaining the records

Add verified descriptions, drawings, procedures and service records as they
become available. Record the source, date and any unresolved discrepancies.
The [well pump interlock and RO alarm plan](../docs/field-guides/well-pump-interlock.md)
includes the field worksheet and the steps for updating the drawings.

## Equipment Details

Edit [equipment.ini](equipment.ini) in a plain-text editor such as Notepad.
Fill in the values after the equals signs. Enter horsepower and flow as numbers,
voltage as a number in volts or with its unit, and phase as `1` or `3`. Use the
`[well]` section for the inside diameter, total depth, recorded water depth and
drop-pipe size. Include the units with each measurement. The tank count is a
whole number, and the models line can list different models if needed. Leave
unknown values blank. Use the optional source and date lines to identify the
evidence.

The [shared guide rebuild](../guides/README.md#update-the-site-orientation-and-field-guide)
fills the equipment table from this file. Review the equipment table in the rebuilt PDF. Use
`--preview` to check a draft without replacing the reader copy.

Follow the [documentation authority policy](../docs/authority.md),
[audience profile](../docs/audience-profile.md) and
[writing style guide](../style_guide.md). Keep credentials and private runtime
data in restricted storage.

Follow [Verification and Records](../docs/authority.md#verification-and-records).
Use the [active backlog](../TODO.md#freshwater-records) for unfinished records.
Create a freshwater hardware checklist when checks beyond the shared interlock
plan need their own procedures; keep current freshwater status here.
