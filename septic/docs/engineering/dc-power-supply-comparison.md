# Monitor Power Supply Design Basis

Use one **Phoenix Contact 1399933** (UNO2-PS/1AC/24DC/60W/PT) per station,
set to 24 VDC, with the **Omron H3DT-N1 AC/DC24-240** reset timer. See
[PARTS](../../PARTS.md#current-dax-monitor-hardware) for procurement and the
[common KiCad schematic](monitor-schematic/common-monitor.kicad_sch) for connections.
Selection does not establish installation or acceptance.

## Selection and limits

The [manufacturer's specifications](https://www.phoenixcontact.com/en-us/products/power-supply-unit-uno2-ps-1ac-24dc-60w-pt-1399933)
give 24 VDC, 2.5 A and 60 W. The UL 1310 Class 2 output meets the
[ICR-3241W supply requirement](https://icr.advantech.com/docs/manuals/6.6.2/icr-3200/hardware.html).
Class II insulation is a separate property. PS1 has line and neutral inputs.
The router case, DC return, enclosure bonding and cable shield still require review.

The input varistor and IEC 61000-4-5 test results (2 kV differential,
4 kV common mode, Criterion A) meet the built-in suppression preference.
Check site surge exposure and upstream protection independently. No separate
surge protective device has been selected.

Allow 30 × 90 × 90 mm (width × height × depth) on a horizontal 35 mm DIN
rail and 30 mm clear above and below. The 150 mm vertical allowance excludes
extra space for wiring and service. Use a dry, noncondensing enclosure.
PS1 operates from −25 to +70 °C. The −40 °C startup type test does not
extend the continuous operating range. Above 55 °C derate by 2.5% of rated
power per degree. That leaves 52.5 W at 60 °C and 37.5 W at 70 °C.
The [timer](https://www.ia.omron.com/products/family/3486/specification.html)
limits the monitor enclosure to −20 to +60 °C without icing. Check spacing
at 55 °C and above. Assess the controller enclosure separately.

## Proposed 24 V Load

| Load | Planning power | Basis |
| --- | ---: | --- |
| ICR-3241W, including Wi-Fi | 11 W | Higher revision-specific maximum in the [ICR-3241 data sheet](https://icr.advantech.com/support/router-models/download/335/datasheet-a4-icr-3241-23072025-rev2.0-email.pdf). The [family manual](https://icr.advantech.com/docs/manuals/6.6.2/icr-3200/parameters.html) gives 5.8 W peak at 9 V. Verify the delivered version at 24 V. |
| M-7058D-16-G | 0.4 W | [Manufacturer's listed consumption](https://www.icpdas.com/en/product/M-7058D-16-G), digital outputs unused. |
| Omron H3DT-N1 | 0.3 W | [Maximum at 24 VDC](https://www.ia.omron.com/data_pdf/cat/h3dt_m090-e1_4_7_csm1050135.pdf), always energized. |

At 24 V the 11.7 W estimate is 0.49 A, about 20% of rated power. This leaves
40.8 W at 60 °C before cable loss and any additional interfaces. The router
requires a source capable of 1.2 A peak. Do not add that figure to its 11 W
as a second continuous load. K1 draws about 0.5 A inrush on initial 24 V
application. During a commanded reset PS1 and K1 stay energized. Only the
router and DAS restart together through the normally closed contact.

## AC protection and unattended recovery

Each station has a dedicated hardwired 120 VAC branch independent of the
pump controls. Phoenix recommends a **6–20 A** input breaker (B, C, D, K or
comparable). PS1 has an internal 4 A slow-blow device fuse. That fuse does
not specify the branch breaker. The owner retained the [Lakeside Eaton
FAZ-C4/1-NA-SP](https://www.eaton.com/us/en-us/skuPage.FAZ-C4%7B%7D1-NA-SP.html)
provisionally. **Keep the monitor connection on hold.** No higher breaker
rating is authorized. Sand Filter needs its own protection assessment.

The C4 magnetic trip range is 20–40 A. Phoenix gives 35 A typical inrush
at 25 °C and an integral below 0.7 A²s. Peak, duration and restart conditions
matter. The published values do not establish worst-case 120 VAC coordination
or selectivity. See [Eaton's pulse guidance](https://www.eaton.com/content/dam/eaton/products/lighting-and-controls/crouse-hinds/literature/led-luminaire-for-miniature-circuit-breaker-wp.pdf).

Phoenix lists 19 ms typical buffering at 120 VAC. Its published voltage-dip
tests at 230 VAC, 50 Hz achieved Criterion A. Neither result establishes
unattended recovery from sustained or repeated 120 VAC brownouts. K1 and
the watchdog cannot restore a tripped branch or a latched-off supply.
Record evidence against the [supply and breaker checks](hardware-bring-up.md#monitor-supply-and-breaker-qualification)
and [timer and restart checks](hardware-bring-up.md#monitor-power-cycle-and-firmware-reboot).
