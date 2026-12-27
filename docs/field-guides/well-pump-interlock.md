# Planned Lakeside High Water and Shared Well Interlock

**Installation and field acceptance are pending.** [Print the two-page field worksheet](lakeside-well-interlock-field-worksheet.pdf)
before the visit. Page 1 overlays the proposed changes on an excerpt of
the installed controller drawing. Page 2 lists the parts to check on site.
Retain the installed drawing as the reference until field confirmation.

The planned interlock uses a Lakeside dosing-chamber high-water condition to
send a 120 VAC shunt-trip signal to the shared well panel. The intended result
is to open the well pump breaker. The proposed reset is manual, after the trip
signal de-energizes.

The identified breaker is a Square D QO2401021, 40 A, two pole, at the top left
of the panel on the end concrete wall at yard level by the second turnaround.
Received November 27, 2026 (owner report); installation and field acceptance remain pending.

The owner confirmed December 4, 2026 that the separate 20 A WELL PUMP CONTROL
breaker has no effect on the septic system, which has its own breaker. The
proposed restart first switches off the well control breaker, resets the 40 A
WELL PUMP breaker fully OFF and then ON, and restores control power only if
the main breaker remains on. Before adopting this sequence, qualify the actual
control and motor response and verify the independent shunt-trip path remains
operative with well control power off. Reset only following a confirmed septic
trip, resolution of the underlying problem and cleared high water and alarm.
Notify the other homes before restarting; HOA members coordinate restoration
without a separate formal approval authority. Follow any continuing service
instructions. If either breaker trips on restart, leave it off and arrange service. Do not reset against an active trip or unknown fault.

The [Lakeside 1H schematic](../../septic/docs/engineering/lakeside-schematic/lakeside-controller.kicad_sch)
shows the Fresh Water OK signal and the installed alarm circuit. The proposal below defines the intended changes; confirm the final trip feed, isolation, protection, field terminations and functional checks on site.

## Proposed installation (not yet as built)

- Retain R3 as the high-water alarm isolation relay. Use DT1, the common-alarm screw terminal at monitor pickoff IN7 upstream
  of horn silence, as the trip signal.
- Remove the R4 pin 3 feed only. Preserve R4 pins 8/6, AR3/AL3 and IR4's
  independent AUTO/MAN motor cutoff. Redundant Off should light AL3 without
  sounding the common horn or tripping the well breaker.
- Preserve R3's AR2/AL2 path and the Fresh Water OK signal. R2 remains a
  potential common-alarm source but is inactive in normal operation with the R1 plug.
- Replace the existing 5 A glass fuse with **CB3**, a single-pole 5 A
  C-curve breaker (Eaton **FAZ-C5/1-NA**, catalog 102083). Add **CB4**, a
  single-pole 1 A C-curve breaker (Eaton **FAZ-C1/1-NA**, catalog 102078).
  Both are provisional UL 489 selections pending verification of the actual
  load, inrush, equipment protection, available fault current and mounting.
  Feed CB3 and CB4 in parallel from incoming `L1 120VAC`, upstream of the
  present fuse. CB3 feeds the existing protected `L1` net; CB4 protects only
  the new shunt-trip power circuit. Use the [shared breaker color and label convention](../../septic/docs/engineering/panel-monitor-interconnect.md#proposed-identification-and-wire-convention-both-panels).
- Install **CB5**, the dedicated breaker for the hardwired monitor supply, during the same visit.
  Provisional selection is Eaton **FAZ-C4/1-NA-SP**, 4 A C-curve, single pole,
  UL 489. Keep this breaker provisionally. It is below the 6 A minimum
  recommended for the Phoenix Contact 1399933. **Hold the monitor connection**
  until the [supply and protection checks](../../septic/docs/engineering/hardware-bring-up.md#monitor-supply-and-breaker-qualification)
  pass. No breaker change is approved.
  Feed CB5 independently from the incoming `L1 120VAC` supply, subject to field
  verification of supply, fault current and protection. Leave CB5 OFF and its
  load terminal unconnected and protected from contact until monitor installation.
  Do not install the monitor, its outgoing power cable, or any pickoff wires at
  this visit. Confirm CB5 isolation from CB3 and CB4; record installed model.
- Add **K3**, AutomationDirect **781-1C-120A** with its matching
  **781-1C-SKT** socket, a 120 VAC SPDT plug-in relay with a 15 A resistive
  contact rating, B300 pilot-duty rating, LED, mechanical indicator and
  lockable manual contact check button. Use the matching socket with included
  retaining clip; do not assume interchangeability with the installed SR relay.
  Label it WELL SHUTDOWN - TEST.
  DT1 drives its coil (14/13); the normally open
  contact (9/5) switches CB4's supply to the shunt trip. Leave NC pin 1 unused.
  Verify actual socket pinout, contact inductive switching/inrush rating,
  coil load, field conductor protection and the correct neutral return.
  See [AutomationDirect relay specifications and pin diagram](https://cdn.automationdirect.com/static/specs/78relays.pdf),
  [socket specifications](https://cdn.automationdirect.com/static/specs/78relaysockets.pdf),
  [Schneider shunt-trip burden](https://productinfo.se.com/nadigest/5c51d645347bdf0001f1f280/Master/17701_MAIN%20%28bookmap%29_0000056628.xml/%24/QO-QOB-Factory-Installed-Accessories) (72 VA at 120 VAC),
  [CB3](https://www.eaton.com/us/en-us/skuPage.102083.html) and
  [CB4](https://www.eaton.com/us/en-us/skuPage.102078.html).
- A fault on the external shunt-trip branch bypasses CB3, avoiding dependence
  on selective coordination between the 1 A and 5 A breakers. Common upstream
  supply protection can still operate; a K3 coil fault can affect CB3. An open
  CB4 or loss of control power leaves the well interlock unavailable; it is
  not a fail-safe undervoltage release. Verify isolation at both panels.
  The QO breaker has internal coil-clearing contacts and supports maintained
  trip demand; reset remains manual once demand clears.
- On site, verify RO indication and motor cutoff without a well trip; verify
  high water trips the well even with the horn silenced, and verify manual
  reset after recovery. Open CB4 to verify the Lakeside controls remain powered;
  restore it and confirm interlock operation. At the well pump breaker, attach
  a conspicuous label: **CAN TRIP ON LAKESIDE HIGH WATER ALARM**. Record actual
  wiring, ratings and test results.

## Wire colors and breaker labels

For the new internal 120 VAC wiring, use the following identification.

| Wire color | Use in this fieldwork |
| --- | --- |
| Black | Incoming L1 power feeds to CB3, CB4 and CB5 |
| Red | AC control wiring and the switched shunt-trip circuit |
| White | AC neutral |
| Green or green/yellow | Protective earth, where needed |
| Red with black tracer | Reserved for future monitor sensing; do not install during this visit |

Use stranded copper, 600 V MTW or a suitable approved equivalent for internal
panel wiring. Confirm conductor size and insulation suitability for the actual
protection, terminals and installation. Verify existing field cable identification
and suitability rather than assuming its function from color.

The breaker labels are separate from conductor colors: yellow for CB3 (PANEL
LOGIC), blue for CB4 (FRESHWATER INTERLOCK) and purple for CB5 (MONITOR POWER).
See the [shared identification convention](../../septic/docs/engineering/panel-monitor-interconnect.md#proposed-identification-and-wire-convention-both-panels).

## Purchasing BOM (installation pending)

The primary equipment selections above govern the proposal. Eaton's `-SP`
suffix denotes single-unit packaging. The AutomationDirect order confirmation
dated November 27, 2026 confirms the part numbers, quantities and unit prices
below. The owner reports CB5 on hand. Receipt of the other items and final
electrical suitability remain unconfirmed.

| Qty | Reference | Manufacturer part number | Recommended supplier and order number | Unit price | Order status |
| ---: | --- | --- | --- | ---: | --- |
| 1 | CB3 | Eaton FAZ-C5/1-NA-SP | [AutomationDirect FAZ-C5-1-NA-SP](https://www.automationdirect.com/adc/shopping/catalog/circuit_protection_-z-_fuses_-z-_disconnects/circuit_breakers_-a-_circuit_protectors/miniature_circuit_breakers_(mcb)/faz-c5-1-na-sp) | $40.00 | Supplier confirmed November 27, 2026; receipt unconfirmed |
| 1 | CB4 | Eaton FAZ-C1/1-NA-SP | [AutomationDirect FAZ-C1-1-NA-SP](https://www.automationdirect.com/adc/shopping/catalog/circuit_protection_-z-_fuses_-z-_disconnects/circuit_breakers_-a-_circuit_protectors/miniature_circuit_breakers_(mcb)/faz-c1-1-na-sp) | $40.00 | Supplier confirmed November 27, 2026; receipt unconfirmed |
| 1 | CB5 | Eaton FAZ-C4/1-NA-SP | [AutomationDirect FAZ-C4-1-NA-SP](https://www.automationdirect.com/adc/shopping/catalog/circuit_protection_-z-_fuses_-z-_disconnects/circuit_breakers_-a-_circuit_protectors/miniature_circuit_breakers_(mcb)/faz-c4-1-na-sp) | $40.00 | Owner reports on hand. Installation and monitor use pending |
| 2 (1 needed) | K3 | AutomationDirect 781-1C-120A | [781-1C-120A](https://www.automationdirect.com/pn/781-1C-120A) | $6.00 | Supplier confirmed two; one spare; receipt unconfirmed |
| 1 | K3 socket | AutomationDirect 781-1C-SKT | [781-1C-SKT](https://www.automationdirect.com/pn/781-1C-SKT) | $5.00 | Supplier confirmed November 27, 2026; receipt unconfirmed |

**Primary components still to buy: none.** Supplier confirmation covers six
units across five part numbers, including one spare relay. The confirmed order
subtotal is $130.15 after a $6.85 discount, with $0.00 shipping, $13.73 estimated
tax and a $143.88 order total. Two-day delivery was requested; shipment and
receipt are not yet confirmed.
Alternate purchasing sources for the breakers include
[DigiKey CB3](https://www.digikey.com/en/products/detail/eaton-electrical/FAZ-C5-1-NA-SP/25844534),
[DigiKey CB4](https://www.digikey.com/en/products/detail/eaton-electrical/FAZ-C1-1-NA-SP/25845103),
[RS CB3 (70275975)](https://us.rs-online.com/product/eaton-cutler-hammer/faz-c5-1-na-sp/70275975/)
and [RS CB4 (70275971)](https://us.rs-online.com/product/eaton-cutler-hammer/faz-c1-1-na-sp/70275971/).

Installation supplies (verify existing inventory and fit on site):

- 35 mm DIN rail and two end stops: on hand (owner report, November 27, 2026). Verify usable length, mounting clearance and fit; bring suitable rail mounting fasteners.
- No separate relay retaining clip is needed; the K3 socket includes one. Ensure access to the test button.
- Appropriately rated hookup wire, ferrules/terminals, field terminal blocks,
  and an insulated termination for the removed R4 pin 3 conductor as needed. Bring suitable feed-distribution hardware and verify the existing shunt-trip field cable and terminations. Use existing stock or obtain from an electrical supply; price depends on fit and quantity.
- Five durable labels as specified in the proposal and field worksheet (three breakers, K3 and well breaker).
- Two separate exterior signs explaining the interconnect: one for the Lakeside DAX panel and one for the freshwater breaker box. SafetySign.com confirmed the November 27, 2026 order for two custom signs (C0020-B3C, two separate line items), 5 × 7 in., 0.040 in. rust-free aluminum, unlaminated with four 7/32 in. mounting holes, $14.10 each. Subtotal $28.20, shipping $5.59, sales tax $3.56, total $37.35. Order status at confirmation: processing, USPS no-rush shipping, estimated delivery December 9, 2026. Shipment, receipt and exact printed wording unconfirmed. The [ordered Lakeside artwork](https://www.safetysign.com/user-uploads/builder/designs/2026/11/6b0a107d1d0d2.png?m=1795821694) and [ordered well-panel artwork](https://www.safetysign.com/user-uploads/builder/designs/2026/11/6b0a106e75b0f.png?m=1795821679) were verified from the order email. These are separate from the equipment labels and monitor Wi-Fi signs.

### Revised exterior sign artwork

The owner selected safety-instruction signs, with safety-green header panels,
white lettering, white background and black body text, based on
[ANSI Z535.2-2023](https://blog.ansi.org/ansi/ansi-z535-2-2023-environment-safety-signs/)
and [29 CFR 1910.145(c)(3), (d)(6) and (e)(2)](https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.145).
These communicate the stop-water-use and recovery procedure, not an electrical
hazard rating. The Lakeside sign refers to the well-panel reset sequence;
both require resolution of the septic problem and a cleared alarm.
The immediate instruction, STOP ALL WATER USE, uses a heavy black outline
and large bold lettering on white to stand out within the safety-instruction
color scheme.

The owner intends to order two new 5 × 7 in. vertical, 0.040 in. rust-free
aluminum signs from [SafetySign.com](https://www.safetysign.com/products/555/blank-white-sign).
Use **White Background → Upload Full Design**, one vector PDF per sign.
The vendor lists PDF among its preferred upload formats; embedded fonts and
the exact page size preserve the artwork without rasterization. Confirm
the finished proof's scale, four corner-hole clearances, rounded/blunt corners,
legibility and supplier-matched ANSI safety green; the PDF's RGB green is
only a visual approximation. The vendor's final color tolerance and placement
have not been certified.

| Location | Editable wording | 5 × 7 in. upload PDF |
| --- | --- | --- |
| Lakeside septic panel | [Markdown](lakeside-interlock-sign.md) | [PDF](../../labels/lakeside-interlock-sign.pdf) |
| Well breaker panel | [Markdown](well-pump-interlock-sign.md) | [PDF](../../labels/well-pump-interlock-sign.pdf) |

Edit the Markdown wording, not the PDF or layout code. Keep the first heading,
section headings, standalone bold paragraphs and numbered steps. A trailing
backslash forces a line break; indent a continuation of a numbered step.
[interlock_signs.py](interlock_signs.py) produces the PDFs, rejecting
copy too long to remain readable. From the repository root, use the document
environment to run
`python3 docs/field-guides/interlock_signs.py labels`.
The artwork does not change the confirmed November 27 order or establish
installation acceptance. Verify actual breaker labels, independent trip
operation and restart response before using the signs on site.

No additional fuses or fuse holders are part of this design.

## Annual well-shutdown test (after installation)

Include this check in the annual service procedure after field acceptance.
Coordinate the intentional temporary well shutdown with the responsible service
personnel. With normal water level, CB3 and CB4 on, K3 not energized and the
well breaker reset, use K3's built-in contact check button according to the
manufacturer's instructions; do not bypass or expose live terminals. Confirm
the well breaker trips and the well pump is inhibited while the Lakeside controls
remain powered. Release the button, ensure it is not locked in the test
position, and verify K3 returns to normal. Once no trip
demand remains, manually reset the well breaker and confirm normal well service.
Record the date and result; investigate any failure before relying on the interlock.

This checks the independent trip supply, K3 contacts, field wiring, shunt trip
and reset. It does not prove the DT1/K3 coil circuit, IR1, R3 or the high-water
float. Separately perform an end-to-end high-water functional test and confirm
horn silence does not inhibit the trip. The K3 indicator indicates coil demand;
it is not breaker-position feedback or proof of contact operation.

## Monitor the Shunt-Trip Voltage

The [Lakeside pickoff schedule](../../septic/docs/engineering/fieldwork/lakeside-monitor-wiring-worklist.md#pickoff-schedule)
assigns IN9 to the switched voltage leaving K3 toward the shunt trip.
An asserted input indicates that CB4 supplied trip voltage through K3's contact.
Verify the direct wet AC pickoff, shared neutral termination and interlock
operation using the [commissioning checklist](../../septic/docs/engineering/hardware-bring-up.md)
before enabling the channel in a native release.

Send the high-water alert immediately on high-water detection and tell households
to stop all water use. Send a separate subscriber text when trip voltage becomes
active. Explain that the septic system has signaled the well pump to shut off.
Tap water may continue briefly. Keep the pump off until the monitor confirms
qualified recovery and an ended signal. If the problem is resolved and no
restrictions remain, notify the other homes before restarting and follow the
instructions at the well breaker box. Follow the
[high-water reminder policy](../../septic/docs/requirements/requirements.md#water-level-warnings-and-recovery)
while trip voltage is observed; with CB4 open, urgent reminders remain in effect.
A tripped breaker
requires a manual reset after the trip voltage ends. Announcing fresh water
restoration requires separate evidence.

### Simulator coverage

Model CB4, K3's switched output and the well breaker's trip and manual reset in
the Lakeside simulator. Give the monitor the modeled trip-voltage input. Exercise
high water with CB4 closed and open, followed by the end of the trip request and
manual reset. Verify immediate high-water alerts in both cases and verify that
the fresh water shutoff alert follows an asserted trip-voltage input. Keep the
modeled breaker position separate from the observed trip voltage.

## Field maintenance and troubleshooting guidance (after installation)

Once the installed wiring is confirmed, distinguish the shutdown request at
Lakeside from the breaker response at the well. Use both observations during
annual service and troubleshooting.

| Observation | Meaning and action |
| --- | --- |
| K3 operation indicator illuminated | The energized K3 coil indicates a shutdown request, normally from Lakeside high water. Investigate the septic condition. Verify the well breaker’s response separately. |
| K3 indicator dark | A dark indicator leaves CB4 power, indicator operation and shunt-trip availability unconfirmed. Manual operation of the K3 contact can trip the breaker without lighting the indicator. |
| Well breaker trips again immediately when reset | Do not keep resetting against an active demand. Check for Lakeside high water and a K3 indication. A sustained request can trip the breaker again immediately. If retripping continues after demand ends, have the well and trip circuits checked for a stuck K3 contact, unintended trip voltage, overcurrent or a well circuit fault. |
| Well breaker remains on during the annual K3 check | The protective interlock failed to operate. Report and investigate the fault. Do not rely on automatic shutdown until operation is verified. |

K3 switches the independently protected shunt-trip supply. It does not control
the dosing pumps. Keep CB4 on for normal operation; never defeat the interlock
to restore water service. Do not interpret a tripped well breaker or its handle
position alone as proof of the trip cause. Inspect the source of the demand and
restore service only after the underlying condition has been resolved.

**As-built hold:** The installed schematic and all schematic-derived code,
netlists and guides remain unchanged until the work is complete and the author
explicitly authorizes the as-built revision.

## After field confirmation: project-wide as-built reconciliation

Once installation and functional testing are confirmed and the schematic update
is explicitly authorized, complete a repository-wide audit of **both** the
well interlock and the retired RO audible/common-alarm function. Do not treat
the worksheet as evidence of completed work.

- Record installed wiring and actual protection/interface ratings. Update the
  authoritative Lakeside KiCad drawing, refresh its baseline, and verify the
  native netlist and unchanged unrelated circuits (including Sand Filter).
- Trace every use of DT1/IN7, R3, R4, IR4, AL3, Fresh Water OK, control
  power protection, CB3/CB4/CB5 and K3, and the
  high-water and RO alarm semantics. Review monitor pickoffs, firmware/core,
  simulator and physical model, alarm/advisory messages, failure analysis,
  scenarios, regression fixtures and tests. Retain RO pump cutoff, indication
  and independent monitoring; remove only the retired audible/common-alarm
  behavior. Model the actual well trip and manual reset where relevant.
- Reconcile all project documentation and source material, including published
  guides, field troubleshooting, operating instructions, hardware register,
  commissioning records and generated electrical illustrations/wiring sheets.
  Incorporate the annual trip and end-to-end high-water tests, K3 indicator
  meaning and repeated-reset troubleshooting above into the applicable Site
  Orientation and Field Guide, Plumber & Hydraulic Service Guide, Electrical
  & Controller Reference Guide and Lakeside field troubleshooting guide. Add a
  homeowner-appropriate annual service instruction to the HOA operating manual
  without duplicating the trade-level electrical diagnosis.
  Regenerate from the authoritative schematic or applicable source of truth;
  do not maintain parallel copies of circuit facts.
- Run all affected tools, tests, netlist checks and guide freshness checks;
  rebuild and review the affected guides and release packages. Retire or clearly
  supersede this proposed worksheet after the as-built revision is accepted.
