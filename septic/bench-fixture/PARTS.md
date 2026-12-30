# Fixture parts and sources

[Fixture overview](README.md) · [Board design and parts list](pcb/README.md)

## First fixture and second set

Use the [stock and equipment checklist](docs/first-fixture.md) or its
[print copy](pcb/output/pdf/first-fixture.pdf) to stage the first fixture.

| Item | Lakeside fixture | Additional needs for Sand Filter |
| --- | --- | --- |
| [K.9 bare board](#bare-board) | Inspect one board from the set on hand. | Reserve a second board that passes inspection. |
| [Board components](#digikey-parts) | One set on hand. Check 60 DigiKey parts and seven kit parts against the BOM. | One more set of 60 and another seven kit parts. |
| Power and booster | J1 adapter and [Omnixie booster](#booster) on hand. Check the separate J8 charger. | Another J1 adapter, booster and separate J8 charger. |
| Mechanical and wiring | Check harness, guards, insulated supports, cable restraints, enclosure and one [normally open SETUP button](enclosure/README.md#external-setup-button) with two insulated leads for fit. | A separate complete set. Check the first fit before duplicating it. |
| Bench instruments | Use the DVM for booster and DAS voltage checks after verifying battery operation and meter and accessory ratings. Use the OWON VDS1022I and original Joulescope only at low voltage with the booster absent. Confirm the Joulescope model. | Reuse the instruments and temporary loads. |
| DAS and monitor | Check [monitor hardware](../PARTS.md#current-dax-monitor-hardware) separately. Verify the separate supply and RS-485 connection. | Confirm a [second DAS](../PARTS.md#sand-filter-monitor-hardware) and monitor set before planning concurrent trials. |

The Lakeside Pico 2 W showed the expected [experiment LED patterns](docs/experiments.md#plan-a-trial)
during the disconnected six-minute exercise. The booster and DAS were absent.
This observation covers the onboard indicator only.

Check stock and the first assembly before duplicating it. The [monitor power supply hold](../PARTS.md#current-dax-monitor-hardware)
still applies to the second set. No controller or monitor parts belong
on the fixture shopping list.

### Temporary loads for one bench

For the [first supervised test](docs/first-fixture.md), check stock against
the [equipment list](docs/first-fixture.md#04--equipment-for-qualification).
These supplies are separate from the board components.

- **Meter and guards.** Verify the DVM, leads and clips against list 04.
  Include insulated clips, touch-safe test access with the guards closed
  and a known source for checking the meter. Borrow a suitable meter if
  the existing set cannot be verified.
- **Low-voltage checks.** One each of 220 Ω, 1 kΩ and 2.2 kΩ (¼ W or
  larger), one 10 kΩ linear potentiometer with insulated knob, a normally
  open insulated pushbutton, a 9 V battery and clip. Borrow the timed load
  for step 07 where practical.
- **Troubleshooting only.** Leave specialized high-voltage probes, isolated
  scopes and current probes off the standard parts list. Arrange them only to
  diagnose an unresolved problem. The decision sheet requires steady DC
  readings. It does not qualify transients or fault endurance.

| Qty | Purpose | Example if needed |
| --- | --- | --- |
| 1 | Step 07 light load | [Yageo PNP5WVJR-73-10R](https://www.digikey.com/en/products/detail/yageo/PNP5WVJR-73-10R/2168458), 10 Ω, 5 W. |
| 12 | Steps 08 and 10, one removable bank at the harness end | [Yageo FMP100JR-52-150K](https://www.digikey.com/en/products/detail/yageo/FMP100JR-52-150K/2058578), 150 kΩ, 1 W, [350 V working rating](https://datasheet.lcsc.com/datasheet/pdf/80402315d1a9cd9759eecba81cac5cfa.pdf?productCode=C3401086#page=3). The board’s 15 kΩ resistors stay in place. |
| 1 set | Step 07 overload, only if a suitable timed load cannot be borrowed | Floating one-shot switch and 3.3 Ω, 1% noninductive resistor rated for at least 15 W as mounted. For example, [Vishay LTO030F3R300FTE3](https://www.digikey.com/en/products/detail/vishay-sfernice/LTO030F3R300FTE3/10733278) needs a [suitable heat sink](https://www.vishay.com/docs/50049/lto30.pdf#page=2). It is rated only 2.25 W in free air at 25 °C. |

Check the pulse source on a loose isolated 5 V, ≥2 A supply before
[step 07](pcb/assembly-and-test.md#07--verify-u11-under-a-real-load).
The J1 adapter can serve before soldering if the load is already available.
The resistor alone cannot time a pulse or shut it off.

## DigiKey parts

Use the [DigiKey list](pcb/DigiKey-order-candidate.csv) for one fixture.
Its 21 lines cover 60 fitted parts, the dedicated 5 V J1 adapter and one spare
capacitor. The fitted parts include the headered Pico 2 WH (SC1634) and
twelve Panasonic AQY284EH relays. See the [upload instructions and seven
stock parts](pcb/README.md#preliminary-cost).

Check values and quantities against the [BOM](pcb/BOM.csv).
Fit **1 µF at C11** and keep the 2.2 µF spare off the board.

## Bare board

Use the [Rev K.9 fabrication files](pcb/README.md#fabrication-files) with
[JLCPCB](https://jlcpcb.com/). Check each board against the
[layout](pcb/README.md#layout-review) before assembly.

## Booster

Use one [Omnixie NCH6300HV](https://omnixie.com/products/nch6300hv-nixie-hv-power-module)
with its supplied terminals. Keep it disconnected through step 08 of the
[assembly procedure](pcb/assembly-and-test.md). [Electrical review](pcb/README.md#electrical-review)
and qualification of the assembled fixture remain open.
