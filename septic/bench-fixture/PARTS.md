# Fixture parts and sources

[Fixture overview](README.md) · [Board design and parts list](pcb/README.md)

## First fixture and second set

Use pages 2–3 of the [assembly and test guide](pcb/output/pdf/das-fixture-assembly-and-test.pdf) to stage parts and equipment.

| Item | Lakeside fixture | Additional needs for Sand Filter |
| --- | --- | --- |
| [K.9 bare board](#bare-board) | Inspect one board from the set on hand. | Reserve a second board that passes inspection. |
| [Board components](#digikey-parts) | One set on hand. Check 60 DigiKey parts and seven kit parts against the BOM. | One more set of 60 and another seven kit parts. |
| Power and booster | J1 adapter and [Omnixie booster](#booster) on hand. Check the separate J8 charger. | Another J1 adapter, booster and separate J8 charger. |
| Mechanical and wiring | Check harness, guards, insulated supports, cable restraints, enclosure and one [normally open SETUP button](enclosure/README.md#external-setup-button) with two insulated leads for fit. | A separate complete set. Check the first fit before duplicating it. |
| Bench instruments | Use a battery DVM with ≥10 MΩ input resistance on DC volts. Verify meter and accessory ratings before high voltage. | Reuse the instruments and temporary loads. |
| DAS and monitor | Check [monitor hardware](../PARTS.md#current-dax-monitor-hardware) separately. Verify the separate supply and RS-485 connection. | Confirm a [second DAS](../PARTS.md#sand-filter-monitor-hardware) and monitor set before planning concurrent trials. |

Check stock and the first assembly before duplicating it. The [monitor power supply hold](../PARTS.md#current-dax-monitor-hardware)
still applies to the second set. No controller or monitor parts belong
on the fixture shopping list.

### Temporary loads for one bench

- **Low voltage** • Set out the [loose resistors on page 3](pcb/assembly-and-test.md#3--what-to-bring-to-the-bench).
  Use the J1 adapter and DVM for the [overload check on page 9](pcb/assembly-and-test.md#9--check-overload-shutdown-with-the-dvm).
  Keep the three parallel 10 Ω resistors on a nonflammable surface behind
  a shield. On page 14, move one 10 kΩ resistor between harness wires.
- **Before connecting the DAS** • Borrow a guarded bank of twelve
  [rated dummy loads](pcb/assembly-and-test.md#16--test-the-outputs-on-dummy-loads).
  Verify the meter, leads, clips and guarded access on page 3 before
  energizing the booster.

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
with its supplied terminals. Keep it disconnected through page 14 of the
[assembly procedure](pcb/assembly-and-test.md). [Electrical review](pcb/README.md#electrical-review)
and qualification of the assembled fixture remain open.
