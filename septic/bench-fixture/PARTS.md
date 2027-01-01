# Fixture parts and sources

[Fixture overview](README.md) · [Board design and parts list](pcb/README.md)

## First fixture and second set

The DigiKey order covers the booster’s J1 adapter. Supply the Pico’s USB
charger and intact data cable separately.

| Item | Lakeside fixture | Additional needs for Sand Filter |
| --- | --- | --- |
| [K.9 bare board](#bare-board) | Inspect one board from the set on hand. | Reserve a second board that passes inspection. |
| [Board components](#digikey-parts) | One set on hand. Check 59 DigiKey parts, six kit resistors and insulated wire against the BOM. | Another 59 parts, six kit resistors and insulated wire. |
| Booster power | J1 adapter and [Omnixie booster](#booster) on hand. | Another J1 adapter and booster. |
| [Pico charger and cable](#pico-charger-and-cable) | Isolated USB-A or USB-C wall charger (5 V DC, ≥1 A) and matching Micro-USB cable. | Another charger and cable for the second fixture. |
| Mechanical and wiring | Allow [10 m (33 ft) of wire for a 50 cm (20 in) DAS run](pcb/assembly-and-test.md#wiring-and-enclosure), insulated supports, cable restraints, the [printable case](enclosure/README.md) and one [normally open SETUP button](enclosure/README.md#external-setup-button) with two insulated leads for fit. | A separate complete set. Check the first fit before duplicating it. |
| Bench instruments | Use a battery DVM with ≥10 MΩ input resistance on DC volts. Verify meter and accessory ratings before high voltage. | Reuse the instruments and temporary loads. |
| DAS and monitor | Check [monitor hardware](../PARTS.md#current-dax-monitor-hardware) separately. Verify the separate supply and RS-485 connection. | Confirm a [second DAS](../PARTS.md#sand-filter-monitor-hardware) and monitor set before planning concurrent trials. |

Check stock and the first assembly before duplicating it. The [monitor power supply hold](../PARTS.md#current-dax-monitor-hardware)
still applies to the second set. No controller or monitor parts belong
on the fixture shopping list.

### Pico charger and cable

Use an isolated **USB-A or USB-C wall charger** with a regulated **5 V DC
output rated at least 1 A** and a matching Micro-USB cable. Give J1 its
own isolated adapter. Ports on the same charger can share a return.

For the [Windows installation](docs/experiments.md#windows-kit-for-assembly),
use a Micro-USB data cable that fits your computer. One cable can serve
both purposes if the connectors match.

For the existing K.9 boards set aside the extra 22 µF capacitor and
1N5819 diode from the original parts selection. Leave C5 and D2 empty
and fit C6. The wire allowance includes 5 cm (2 in) for the [power jumper](pcb/output/usb-power.png).
Bring two **NO INPUT** labels to cover the old J8 ratings.

Use **Parts for the first fixture** and **What to bring to the bench** in the [Septic Monitor Test Fixture Guide](pcb/output/pdf/das-fixture-assembly-and-test.pdf)
to gather the rest of the bench supplies.

### Temporary loads for one bench

- **5 V tests** • Gather the [loose resistors](pcb/assembly-and-test.md#what-to-bring-to-the-bench).
  Use the [overload setup](pcb/assembly-and-test.md#check-overload-shutdown-with-the-dvm).
- **Booster tests** • Prepare the [guarded test area](pcb/assembly-and-test.md#where-high-voltage-appears)
  and the twelve [dummy loads](pcb/assembly-and-test.md#test-the-outputs-on-dummy-loads).

## DigiKey parts

Use the [DigiKey list](pcb/DigiKey-order-candidate.csv) for one fixture.
Its 21 lines cover 59 fitted parts, the dedicated 5 V J1 adapter and one spare
capacitor. The fitted parts include the headered Pico 2 WH (SC1634) and
twelve Panasonic AQY284EH relays. See the [upload instructions and
stock list](pcb/README.md#preliminary-cost).

Check values and quantities against the [BOM](pcb/BOM.csv).
Fit **1 µF at C11** and keep the 2.2 µF spare off the board.

## Bare board

Use the [Rev K.9 fabrication files](pcb/README.md#fabrication-files) with
[JLCPCB](https://jlcpcb.com/). Check each board against the
[layout](pcb/README.md#layout-review) before assembly.

## Booster

Use one [Omnixie NCH6300HV](https://omnixie.com/products/nch6300hv-nixie-hv-power-module)
with its supplied terminals. Keep it disconnected through the
[relay current and USB power checks](pcb/assembly-and-test.md#check-relay-current-and-usb-power). [Electrical review](pcb/README.md#electrical-review)
and qualification of the assembled fixture remain open.
