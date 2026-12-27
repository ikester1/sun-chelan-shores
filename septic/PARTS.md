# Hardware and Procurement Record

Procurement updated December 24, 2026. The October 28 reconciliation
uses “reported” for owner handoff information without independent confirmation.
Prices and availability are dated. See the [supply design basis](docs/engineering/dc-power-supply-comparison.md)
and [hardware register](hardware/README.md) for design limits and installed facts.

## Hardware List Convention

Whenever the hardware list is requested, show an order status for each item.
Selection/proposal, reported order, shipment and receipt are distinct. Use
“order status unconfirmed” when evidence is missing, rather than assuming an item
has or has not been ordered. This is the owner's standing presentation preference.

See the [monitor schematic review set and BOM](docs/engineering/monitor-schematic/README.md) for the current connector and site power design.

## Selected DAX-to-Monitor Cable — October 31, 2026

The owner selected **Alpha Wire 74001 GR002**, 10-foot package, DigiKey
**A74001G-10-ND**, for the layout with the ICP DAS input module
inside the DAX panel and RS-485 plus 24 VDC power between boxes. Selection only;
order, shipment and receipt are unconfirmed. Last researched price: $9.68 before
shipping/tax/tariff; one 10-foot package listed, discontinued at DigiKey after
remaining stock. The cable family remains available in larger packages.

Published specifications: four 22 AWG stranded tinned-copper conductors,
foil/braid shielding, polyurethane jacket, nominal OD 0.256 inch (6.50 mm),
UL AWM Style 20549, 300 V RMS / 80°C. Industrial Ethernet/PROFINET construction,
nominal 100-ohm impedance; this is a short-run engineering substitution for
120-ohm RS-485 cable, not a manufacturer RS-485 qualification. Maximum route
reported by the owner: five feet; allow length for internal routing and termination.

Interconnect functions: DATA+, DATA−, +24 VDC and DC return, plus shield.
The mains feed is separate. Confirm its source and route before installation. Final mounting, routing/separation, protection,
terminal acceptance, quad-conductor signal allocation and hardware verification
remain open. The candidate pin-5 serial reference requires another insulated core. No cable order is confirmed.

Sources: [Alpha Wire specifications](https://www.alphawire.com/products/cable/alpha-essentials/ethernet-cable/74001),
[DigiKey 10-foot package](https://www.digikey.com/en/products/detail/alpha-wire/74001-GR002/7777119).
Supplier preference: DigiKey first, then Newark; use others when pricing or
availability is substantially better, as directed by the owner.

## Monitor sense wire procurement and panel protection

- Recommended wire supplier: [IEWC 1015/18T16-10S](https://www.iewc.com/product/1015-slsh-18t16-10s),
  100 ft estimated $46.90 on November 25, 2026 (20 ft minimum, nonreturnable).
  The [catalog listing](https://www.iewc.com/brands/Approved-Manufacturer/catalog/wire-and-cable/hook-up-and-lead-wire/mtw/ul-1015)
  calls it red/black with stock, but the product page calls it red; confirm the
  tracer with the supplier before ordering. The explicit alternate is
  [ASAP Wire UL1015-18-XXSS-0500](https://www.asapwire.com/productdetails.php?ProductCode=UL1015-18-XXSS-0500),
  red base/black stripe, 500 ft $100 estimated, custom made to order in about one
  week. Neither is an order confirmation. AutomationDirect does not list the
  required stripe in its standard MTW selection.
- One Sand Filter 2 A replacement control breaker, to be sourced locally;
  exact manufacturer/part number and order status unconfirmed. See the
  [control-breaker assessment](docs/engineering/mountainside-control-breaker-assessment.md)
  for the separate-box compatibility hold. No change to the pump breakers.

## Current DAX Monitor Hardware

The Lakeside DAX-2 and its ICP DAS input module and interconnect govern this
parts list. See the Sand Filter channel schedule for the second station.

The [DigiKey order](#digikey-monitor-order) includes the
[first monitor's PS1 and K1](DigiKey-monitor-power.csv) for bench qualification.
The Lakeside breaker is already on hand. Hold the second set until the
[power](docs/engineering/hardware-bring-up.md#monitor-supply-and-breaker-qualification)
and [restart checks](docs/engineering/hardware-bring-up.md#monitor-power-cycle-and-firmware-reboot) pass.

Each station uses an Advantech ICR-3241W with built-in Wi-Fi. The requested
hardware is Rev. 2.0. [Verify the delivered unit](docs/engineering/hardware-bring-up.md#router-and-antennas)
before selecting firmware or accepting it for T-Mobile service.

Mouser shipped the router and two Wi-Fi antennas on December 21, 2026.
The owner reports that the shipment was returned because the delivery
address was wrong. Credit for the original order remains unconfirmed.

Mouser confirmed **one replacement order** on December 24 with the corrected
address and the same quantities and prices. Each order listed $728.47 in
merchandise, $14.79 shipping, $78.41 estimated tax and $0 estimated tariff,
for an estimated **$821.67**. Mouser estimated shipment on December 24.
Replacement shipment, receipt and router hardware revision remain unconfirmed.

| Hardware and association | Qty. | Order status | Remaining work |
| --- | --- | --- | --- |
| **Advantech ICR-3241W** cellular router, [Mouser 923-ICR-3241W](https://www.mouser.com/en/ProductDetail/Advantech/ICR-3241W?qs=BJlw7L4Cy7%2FaxL8Tcw2Qhw%3D%3D) | 1 | Original returned. Reordered December 24, 2026 for $714.67. Shipment and receipt unconfirmed. | Confirm the revision on the box and verify T-Mobile US support for that revision. The [standard package](https://icr.advantech.com/docs/manuals/6.6.2/icr-3200/overview.html) includes the DIN clip and both terminal blocks. |
| ↳ Siretta DELTA47/SMAM/36 cellular antennas | 2 | Ordered Oct. 26. Both arrived. | [Check suitability for ANT and DIV](docs/engineering/hardware-bring-up.md#router-and-antennas) before field use. |
| ↳ **Taoglas GW.40.2153** RP-SMA male Wi-Fi antennas for WiFi1 and WiFi2, [Mouser 960-GW.40.2153](https://www.mouser.com/en/ProductDetail/Taoglas/GW.40.2153?qs=amGC7iS6iy896M8AJvXjpg%3D%3D) | 2 | Originals returned. Reordered December 24, 2026 at $6.90 each. Shipment and receipt unconfirmed. | Check mounting clearance and coverage with the enclosure closed. |
| ↳ T-Mobile Mini-SIM (2FF) and service | 1 | Carrier selected. SIM order and activation unconfirmed. | Verify coverage, automated two-way SMS and self-texting with cellular IP restricted to NTP. Check data-session requirements and [pricing](#cellular-plan-estimate--november-22-2026). |
| **ICP DAS M-7058D-16-G CR** input module inside DAX-2 | 1 | Ordered from ICP and received. The Oct. 26 procurement entry lists SKU 5553 and $357.28 with shipping. | Verify model, RTU mapping and field inputs. |
| ↳ Winford DINP03-4040A mounting plate and short DIN rail for ICP DAS | 1 set proposed | Order status unconfirmed. | Trial-fit with terminal and cover clearance. |
| ↳ [Monitor sense wire specification](docs/engineering/panel-monitor-interconnect.md#proposed-identification-and-wire-convention-both-panels) | 100 ft, shared across both stations | Recommended IEWC **1015/18T16-10S**; order unconfirmed. | Catalog lists red/black, product page says red; confirm tracer and MTW/equivalent marking before ordering nonreturnable cut length. Verify protected pickoffs and terminal fit. |
| **[AcuAMP ACSN100-AE-F](https://www.automationdirect.com/pn/ACSN100-AE-F)** fixed-core AC current switch | 4 total, 2 per station | 2 received. Order status unconfirmed for the other 2. | CS1 and CS2, one per pump. See [order and qualification details](#pump-current-switches). |
| ↳ Lakeside sensing interface between the DAX pickoffs and ICP DAS | TBD | Design on hold. Order status unconfirmed. | Verify isolation, loading and input common before connection. |
| **Phoenix Contact 1399933** UNO2-PS/1AC/24DC/60W/PT (PS1), 24 VDC, 2.5 A | 1 per station | 1 [DigiKey 277-1399933-ND](https://www.digikey.com/en/products/detail/phoenix-contact/1399933/26744587) at $44.55. [Shipment matched by subtotal](#digikey-monitor-order) December 22, 2026. Receipt unconfirmed. | [Verify protection, startup, temperature and automatic recovery](docs/engineering/hardware-bring-up.md#monitor-supply-and-breaker-qualification). |
| **Omron H3DT-N1 AC/DC24-240** (K1), monitor reset timer | 1 per station | 1 [DigiKey Z5813-ND](https://www.digikey.com/en/products/detail/omron-automation-and-safety/H3DT-N1-AC-DC24-240/6047260) at $99.73. [Shipment matched by subtotal](#digikey-monitor-order) December 22, 2026. Receipt unconfirmed. | [Verify trigger, contacts and full restart](docs/engineering/hardware-bring-up.md#monitor-power-cycle-and-firmware-reboot) before enabling power cycling. |
| ↳ Lakeside dedicated monitor breaker CB5 | 1 | [Eaton FAZ-C4/1-NA-SP](../docs/field-guides/well-pump-interlock.md#purchasing-bom-installation-pending) on hand. Retain the 4 A C-curve provisionally. | **Hold monitor connection.** Below the supply maker’s 6 A recommendation. Install breaker only during interlock work and leave OFF. |
| ↳ Sand Filter dedicated monitor breaker | 1 | Hardwired 120 VAC supply. Keep the existing receptacle for other uses. | Confirm location, rating, compatibility and protection separately from the panel control breaker. |
| **Alpha Wire 74001 GR002** shielded monitor-to-DAX cable, DigiKey A74001G-10-ND | 1 × 10 ft | Selected Oct. 31; final suitability on hold. Order and receipt unconfirmed. | Verify reference conductor, routing, shield treatment and signal quality. |
| ↳ Phoenix Contact 1694318 socket and 1694266 plug for the interconnect | 1 each | Specified in the review BOM. Order status unconfirmed. | Verify cable fit and contact numbering. |
| **Monitor enclosure** and mounting hardware | 1 set | Selection and order status unconfirmed. | Confirm fit, protection and heat dissipation. |
| ↳ DIN rail, glands, caps, and required distribution and bonding hardware for the enclosure | TBD | Specification and order status unconfirmed. | Retain only the terminals needed for distribution and bonding. |

See the [common monitor electrical schematic](docs/engineering/monitor-schematic/common-monitor.kicad_sch)
and [local Wi-Fi commissioning](docs/deployment.md#local-wi-fi-at-either-station).

### Cellular Plan Estimate — November 22, 2026

Not a quote or a purchase. Expected traffic per monitor is about 450–500 SMS sent
and as many received each month. This is about 15 a day each way, mostly the
two-hourly partner check; homeowner texts add a few dozen. The rate comes from the
simulator's long-run STATUS DETAILS totals. Data is limited to NTP, a few KB a month
(see the Network Isolation decision). A consumer prepaid plan on T-Mobile's
network with unlimited texting and a minimal data allowance fits: for example,
Tello at about $5–10 a month per line (2026 published pricing). For both monitors
that is about $12–20 a month. The homeowner Preview uses the first-phase estimate
of $5–10 per month and the combined estimate of about $15–20 per month. It is
unconfirmed whether such a plan activates in the selected router
and permits machine-generated texting. Fallback: a T-Mobile IoT SIM from a
reseller, which bills per message (about 2¢ each), roughly $20 a month per monitor
at this volume. Verify activation and SMS with no IP traffic before buying either.

The Altech 2AS2-3, S2 and S3 contacts (previously in a cart, order unconfirmed), GCX3320-22 selector, Belden 28601A cable and AS1-NOU-SP current sensors
are outside this parts list. The current design omits the VP-EC-RDU-DIN
display and backup supply.

## Existing Station Equipment

Installed equipment below is already in service. No replacement order is reported.

| Station / enclosure | Identified equipment |
| --- | --- |
| Lakeside pump equipment | Two identical Orenco PF303012 pumps, 3 hp, 230 VAC single-phase, 16.8 A max. Photo identifies the PFL3030 liquid end separately. Two Franklin Electric 2823028110 motor control boxes. |
| Lakeside modified Orenco DAX-2 | Two Schneider Electric DPE38 contactors, two Siemens 5SX22 D32 pump breakers, four Gems Sensors / Warrick 27A1E0 float interface modules, ARP43S alternating relay, TR-6512U repeat-cycle timer and Sand Filter Relay Bypass relay. Logic relays are Carlo Gavazzi RCI002A120V or equivalent 8-pin plug-in (ice cube) relays with a 120 VAC coil, DPDT contacts and matching pinout. Each pump switch reads AUTO / OFF / MAN, top to bottom. The alternating selector is labelled ALTERNATING RELAY. |
| Lakeside separate meter/alarm enclosure | Two hour/start meters, two blue pilot lights and three red alarm indicators with RESET buttons. |
| Sand Filter pump equipment | Two Orenco PF20152 pumps. Exact installed motor nameplate ratings and control-box models remain to be verified. |
| Sand Filter control panel | Two Schneider Electric DPE18 contactors reported; KiCad shows AB A18 (field identification pending). Two Allen-Bradley 140-MN-1600 Series C motor protectors, two Allen-Bradley 700-FSM timers, repeat-cycle timer, Releco relay and ARP43S alternating relay. Logic relays are Siemens 3TX7112-1LF13, Carlo Gavazzi RCI002A120V or equivalent 8-pin ice cube relays with a 120 VAC coil, DPDT contacts and matching pinout. Verify full suffixes where unavailable. |
| Sand Filter separate alarm enclosure | Two Siemens relays marked 3TX71 for low-level and high-level alarms. Full ordering codes and coil ratings remain unverified. |

The installed control fuse is 5 A. Verify protection coordination and
actual wiring in the field. See the Lakeside and Sand Filter photo evidence
under docs/engineering/references.

The Lift Station uses SJE Rhombus MilliAmpMaster control float switches. Pump Off (stop), Lead, Lag and High Water
Alarm are normally open. Redundant Off (backup low-level cutoff) is normally
closed. All five switches have 20-foot cords. Part **1018838** is used for the
four normally open switches and **1018839** for Redundant Off. No replacement
order is reported.

The installed Lift Station discharge has one check valve and one gate valve
per pump. Two more gate valves serve the combined discharge: one under a
separate cover beyond the pumps and one on Lakeshore Road near the private
drive. The connecting pipe has no additional check valves. No replacement
valve order is reported. Gate valve operation is reserved for qualified plumbers.

The Sand Filter uses five SJE Rhombus 1002193 Sensor Float Mini control switches. The manufacturer's designation is
20MPCNO, with a 20-foot cable and pipe clamp. Contacts close on rise.
No replacement order is reported.
[SJE Rhombus data sheet](https://www.sjerhombus.com/wp-content/uploads/2023/04/9500120I-SFM.pdf)

## DAX Input Module — Verified Published Specifications

[ICP DAS product page](https://www.icpdas.com/en/product/M-7058D-16-G) and
[manufacturer datasheet](https://www.icpdas.com/web/product/download/io_and_unit/rs-485/document/data_sheet/M-7058%28D%29-16_M-7059%28D%29-16_en.pdf),
reviewed October 28, 2026, specify 16 wet digital inputs, two digital outputs,
RS-485 Modbus RTU/DCON, 80–250 VAC ON, 30 VAC maximum OFF, 150 kΩ input impedance
and +10–30 VDC supply for this model family. The digital outputs are not needed
and must not be used to control the station. The delivered unit is labeled M-7058D-16-G CR. ICP DAS lists it as the gray-cover, RoHS-compliant variant.
Product ratings do not establish existing wire voltages or field compatibility.

## DigiKey monitor order

DigiKey’s December 21, 2026 acknowledgement listed one PS1 supply on
backorder and one K1 timer available. Two FedEx Ground shipment notices
on December 22 (Pacific time) account for the entire order. The second
merchandise subtotal matches the $44.55 supply exactly, placing the
$99.73 timer in the first package by elimination. The notices do not
itemize the contents. Verify both parts against the packing slips on receipt.

## Pump Current Switches

AutomationDirect's December 18, 2026 confirmation covers two ACSN100-AE-F
switches at $42 each. A $4.20 discount reduced the subtotal to $79.80.
Shipping was free. With $8.42 estimated sales tax, the order total was
**$88.22**. AutomationDirect confirmed shipment of both switches on
December 23, superseding the December 30 backorder estimate. The owner confirmed
receipt of both switches on December 24, 2026. The order does not specify a station. AutomationDirect
asks for notice of shortages or discrepancies within 48 hours of receipt.

The [AutomationDirect specifications](https://cdn.automationdirect.com/static/specs/acuampacsn100.pdf)
and [installation instructions](https://cdn.automationdirect.com/static/manuals/acuampinserts/acsn100_installation.pdf)
describe a self-powered 0–100 A AC switch, 0.5 A fixed threshold, 0.30 inch
aperture and two 24 inch leads. The isolated normally open output is solid state,
nonpolar and rated 150 mA at 120 VAC/DC. The monitored conductor rating does
not apply to this output. The output switches a local protected control feed
into a wet input. No new input bank, interposing relay or motor-circuit tap is
specified. Allow for approved insulated terminations, lead identification and
strain relief. Confirm fit, protection and lead reach before buying accessories.
The [panel interface](docs/engineering/panel-monitor-interconnect.md#pump-current-interface)
and [bench checks](docs/engineering/hardware-bring-up.md#pump-current-switches)
remain on hold for field use.

## Current DAX Input Channels

One M-7058D-16 per controller covers that station’s planned channels,
including S1/S2. Neither needs a second input bank. The router input stays
unused. See the [channel schedules](docs/engineering/monitor-schematic/README.md)
and [Electrical Guide](../guides/electrical_controller_reference_guide.pdf).
The proposed [Lakeside IN9](docs/engineering/fieldwork/lakeside-monitor-wiring-worklist.md#pickoff-schedule)
uses a wet AC input for K3 switched voltage. Field checks and native release
configuration remain pending. Verify source voltage, loading, protection,
reference, terminals, register mapping and polarity before commissioning.

## DAX Field Connection

The input module is inside its controller. The proposed detachable M12 interface carries RS-485 and 24 V; monitor mains is separate. The previously selected four-core cable is on hold pending serial-reference and shield qualification; local AC sense leads remain in the controller.
No monitor connection may touch a Lakeside intrinsically safe circuit. IR3 supplies
held demand rather than independent Lead/Stop; Sand Filter retains its conditional
Lag observation in addition to S1/S2. See the
[interconnection reference](docs/engineering/panel-monitor-interconnect.md).

See [hardware bring-up](docs/engineering/hardware-bring-up.md) for pending clock
checks and [flash research](docs/engineering/advantech-flash-endurance.md) for
internal eMMC capacity and endurance limits. A 25-year service life remains unverified.
Cable conditions: [panel interconnect](docs/engineering/panel-monitor-interconnect.md#cable-and-disconnect).

## Sand Filter Monitor Hardware

Sand Filter calls for its own M-7058D-16 (eleven inputs, five spare).
The receipt above covers the Lakeside module. A second module’s order
and receipt remain unconfirmed. See the [Sand Filter worklist](docs/engineering/fieldwork/mountainside-monitor-wiring-worklist.md)
for assignments and checks.

## Unverified Procurement References

The owner-supplied October 28, 2026 intake named CB-3-230-60-S as an alternate
designation for Franklin Electric 2823028110. The intake also cited
two purchase records held privately by the HOA. Neither the alternate name
nor the purchase references establish model equivalence or receipt.
