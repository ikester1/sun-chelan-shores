# Fixture parts and orders

[Fixture overview](README.md) · [Board design and parts list](pcb/README.md)

Shipment dates use Pacific time.

## First fixture and second set

Use the [stock and equipment checklist](docs/first-fixture.md) or its
[print copy](pcb/output/pdf/first-fixture.pdf) to stage the first fixture.
Keep delivery evidence here. Tick the printed lists after identifying
the actual parts and instruments.

| Item | Available or ordered for Lakeside | Additional needs for Sand Filter |
| --- | --- | --- |
| K.9 bare board | Five ordered, receipt unconfirmed | Reserve a second accepted board from that order. |
| Board components | All 60 purchased parts ordered, including one Pico and twelve relays. Verify the seven kit parts. | One more set of 60 and another seven kit parts. |
| Power and booster | One J1 adapter ordered. One Omnixie received. J8 charger assumed on hand. | Another J1 adapter, booster and separate J8 charger. |
| Mechanical and wiring | Harness, guards, insulated supports, cable restraints and enclosure unconfirmed | A separate complete set. Check the first fit before duplicating it. |
| Bench instruments | Use the owner's DVM for booster and DAS voltage checks after verifying battery operation and meter and accessory ratings. Use the OWON VDS1022I and original Joulescope only at low voltage with the booster absent. Confirm the Joulescope model. | Reuse the instruments and temporary loads. |
| DAS and monitor | [First DAS received, router reordered](../PARTS.md#current-dax-monitor-hardware). Verify the separate supply and RS-485 connection. | Confirm a [second DAS](../PARTS.md#sand-filter-monitor-hardware) and monitor set before planning concurrent trials. |

The second column records order coverage. Check stock and the first
assembly before duplicating it. The [monitor power supply hold](../PARTS.md#current-dax-monitor-hardware)
still applies to the second set. No controller or monitor parts belong
on the fixture shopping list.

### Temporary loads for one bench

For the [first supervised test](docs/first-fixture.md), check stock against
the [equipment list](docs/first-fixture.md#04--equipment-for-qualification).
The following supplies are outside the board order. Buy only what is missing.

- **Meter and guards.** Verify the DVM, leads and clips against list 04.
  Include insulated clips, touch-safe test access with the guards closed
  and a known source for checking the meter. Borrow a suitable meter if
  the existing set cannot be verified.
- **Low-voltage checks.** One each of 220 Ω, 1 kΩ and 2.2 kΩ (¼ W or
  larger), one 10 kΩ linear potentiometer with insulated knob, a normally
  open insulated pushbutton, a 9 V battery and clip. Borrow the timed load
  for step 07 where practical.
- **Troubleshooting only.** Leave specialized high-voltage probes, isolated
  scopes and current probes off the routine order. Arrange them only to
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

## DigiKey order

DigiKey confirmed two FedEx Ground shipments on December 22. The first
package appears to contain **all 62 fixture items**, including the
headered Pico 2 WH (SC1634), twelve AQY284EH relays and the 5 V adapter.
Receipt and package contents remain unconfirmed.

### Order acknowledgement

The December 21 acknowledgement covers 23 lines and 64 units.
Only the monitor's 24 V supply was on backorder.
All 21 fixture part numbers and quantities on lines 3–23 match the
[purchase CSV](pcb/DigiKey-order-candidate.csv) and the Fit, Spare
and Supply rows in the [BOM](pcb/BOM.csv). The extra two units beyond
the 60 fitted parts are the J1 adapter and the spare capacitor.

| Order lines | Units ordered | Available Dec 21 | Merchandise | Estimated tariff |
| --- | ---: | ---: | ---: | ---: |
| 1–2 · [Monitor supply and timer](../PARTS.md#digikey-monitor-order) | 2 | 1 | $144.28 | $1.34 |
| 3–23 · [Rev K.9 fixture parts and 5 V adapter](pcb/DigiKey-order-candidate.csv) | 62 | 62 | $58.88 | $8.71 |
| **Total** | **64** | **63** | **$203.16** | **$10.05** |

With $8.49 shipping and $23.39 sales tax, the acknowledgement total was
**$245.09**.

### Shipping notices

The notices give totals without an itemized packing list. The first
merchandise subtotal matches $58.88 in fixture parts plus the $99.73
monitor timer. The second matches the $44.55 supply.

| Inferred contents | Merchandise | Shipping | Sales tax | Tariff | Invoice total |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fixture parts and timer | $158.61 | $8.49 | $18.37 | $7.04 | $192.51 |
| Monitor supply | $44.55 | $8.49 | $5.74 | $1.34 | $60.12 |
| **Combined order** | **$203.16** | **$16.98** | **$24.11** | **$8.38** | **$252.63** |

The invoices total **$7.54 more** than the acknowledgement. DigiKey
listed shipping twice, sales tax rose $0.72 and tariffs fell $1.67.
The first PayPal authorization was $194.36. Check the settled amount
against the $192.51 invoice before closing the order.

On receipt, compare the packing slip and parts with the
[purchase CSV](pcb/DigiKey-order-candidate.csv), including the 2.2 µF
spare on line 22. Fit the **1 µF** part from line 21 at C11 and
keep the spare off the board. The [seven kit parts](pcb/README.md#preliminary-cost)
still come from the owner's stock.

## Bare board

The owner ordered the [Rev K.9 bare board](pcb/README.md#fabrication-files)
from JLCPCB on December 21, 2026. JLCPCB approved `DAS-Rev-K9-JLCPCB_Y2`
at order review and said it would prepare the production files. The PayPal
receipt shows **$54.98 USD** paid to JLCPCB without an itemized breakdown.

On December 23 (December 24 UTC), JLCPCB listed **five boards** of that
revision packed and awaiting UPS Worldwide Express Saver pickup. A tracking
number was issued. Carrier pickup and receipt remain unconfirmed.

## Booster

The owner confirmed receipt of one **Omnixie NCH6300HV** on December 18,
2026. The [preliminary fixture BOM](pcb/BOM.csv) lists it as
received. [Electrical review](pcb/README.md#electrical-review)
and qualification of the assembled fixture remain open.
