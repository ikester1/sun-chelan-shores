# Fixture parts and sources

[Fixture overview](README.md) · [Board design and parts list](pcb/README.md)

## First fixture and second set

Before ordering, check for a spare USB-A wall charger and a cable you can cut.
The DigiKey order covers the booster’s J1 adapter. You supply the charger
and cable for J8 separately.

| Item | Lakeside fixture | Additional needs for Sand Filter |
| --- | --- | --- |
| [K.9 bare board](#bare-board) | Inspect one board from the set on hand. | Reserve a second board that passes inspection. |
| [Board components](#digikey-parts) | One set on hand. Check 60 DigiKey parts and seven kit parts against the BOM. | One more set of 60 and another seven kit parts. |
| Booster power | J1 adapter and [Omnixie booster](#booster) on hand. | Another J1 adapter and booster. |
| [J8 charger and cable](#j8-charger-and-cable) | Set aside one isolated USB-A wall charger (5 V DC, at least 1 A) and one spare USB-A cable. | Another charger and cable for the second fixture. |
| Mechanical and wiring | Check harness, insulated supports, cable restraints, enclosure and one [normally open SETUP button](enclosure/README.md#external-setup-button) with two insulated leads for fit. | A separate complete set. Check the first fit before duplicating it. |
| Bench instruments | Use a battery DVM with ≥10 MΩ input resistance on DC volts. Verify meter and accessory ratings before high voltage. | Reuse the instruments and temporary loads. |
| DAS and monitor | Check [monitor hardware](../PARTS.md#current-dax-monitor-hardware) separately. Verify the separate supply and RS-485 connection. | Confirm a [second DAS](../PARTS.md#sand-filter-monitor-hardware) and monitor set before planning concurrent trials. |

Check stock and the first assembly before duplicating it. The [monitor power supply hold](../PARTS.md#current-dax-monitor-hardware)
still applies to the second set. No controller or monitor parts belong
on the fixture shopping list.

### J8 charger and cable

An old phone charger works if it has a rectangular USB-A socket and an
isolated, regulated **5 V DC output rated at least 1 A**. J8 powers the Pico
and relay LEDs independently of the booster. Use a separate charger for J8
even if you have a multiport adapter.

Choose a short USB-A cable that can carry at least 1 A. The plug on the
device end can be any type. On page 13 you’ll cut it off, keep the USB-A
plug and solder the power wires to J8. Have heat-shrink tubing and a cable
restraint ready.

Keep an **intact USB-A to Micro USB data cable** for installing software
and checking the Pico’s USB input. You can reuse this cable for both builds.
Use pages 2–3 of the [assembly and test guide](pcb/output/pdf/das-fixture-assembly-and-test.pdf)
to gather the rest of the bench supplies.

### Temporary loads for one bench

- **Low voltage** • Set out the [loose resistors on page 3](pcb/assembly-and-test.md#3--what-to-bring-to-the-bench).
  Use the J1 adapter and DVM for the [overload check on page 9](pcb/assembly-and-test.md#9--check-overload-shutdown-with-the-dvm).
  Keep the three parallel 10 Ω resistors on a nonflammable surface behind
  a shield. On page 14, move one 10 kΩ resistor between harness wires.
- **Before powering the booster** • Arrange the [barrier around the test area](pcb/assembly-and-test.md#3--what-to-bring-to-the-bench).
  Keep the switch, meter and touch-safe test connections outside it.
- **Before connecting the DAS** • Borrow a bank of twelve
  [rated dummy loads](pcb/assembly-and-test.md#18--test-the-outputs-on-dummy-loads).
  Put the bank inside the barrier.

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
with its supplied terminals. Keep it disconnected through page 15 of the
[assembly procedure](pcb/assembly-and-test.md). [Electrical review](pcb/README.md#electrical-review)
and qualification of the assembled fixture remain open.
