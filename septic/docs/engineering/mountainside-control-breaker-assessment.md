# Mountainside Control Breaker — Preliminary Assessment

**Installation pending.** The installed 15 A standard panel breaker in a
separate box supplies the Sand Filter control circuit. There is no glass fuse
at this station. U1 is shown as the Relays Breaker on the
[installed Sand Filter controller](sandfilter-schematic/sandfilter-controller.kicad_sch).
Neither the schematic nor installed wiring has been changed.

## Recommendation

Replace the existing 15 A control breaker with a **2 A single-pole breaker**
compatible with the existing breaker enclosure/listing. Source locally; exact
manufacturer, part number and order status are unconfirmed. A C-curve is a
plausible candidate where compatible, but the installed standard breaker
family and its approved substitutions govern. Verify actual device loads,
inrush, smallest conductor/device protection, available fault current and
interrupting capacity; confirm that simultaneous contactor pickup does not
cause nuisance trips. Provide a dedicated hardwired monitor circuit and leave the
30 A motor breakers and motor starter settings unchanged.

Label the replacement according to the [shared panel identification convention](panel-monitor-interconnect.md#proposed-identification-and-wire-convention-both-panels).
Do not substitute a DIN-rail breaker in a standard breaker enclosure unless
that assembly is designed and approved for it. Record the actual model, rating,
installation and tests before updating the schematic.

## Load basis

The drawing marks contactors only as AB A18, without full coil/model suffixes.
Assuming these are Bulletin 100-A18 AC contactors with 120 VAC coils (the
drawing places the coils on the 120 VAC control circuit but gives no coil
rating), the original Allen-Bradley catalog gives 60 Hz nominal coil burdens of 6.5 VA
sealed and 84 VA inrush each (coil consumption tolerance ±10%). Check the actual
installed catalog numbers before relying on those figures.

| Control load | Budget | Evidence |
| --- | --- | --- |
| Two 100-A18 coils held | 13 VA total | Manufacturer catalog, conditional identification |
| Same two coils picking up together | 168 VA total briefly | Manufacturer catalog; Hand permits both, so do not size using only one |
| Macromatic TR-6512U | 3 VA maximum | Manufacturer product data |
| DPDT Lead-Latch | 2.5 VA assumed | Representative general-control relay, exact installed suffix and burden pending |
| Two unspecified octal general-control relays | 5 VA combined | the owner directs use of Carlo Gavazzi RCP8002115/120VAC as the representative consumption model: 2.5 VA AC each |
| Alternator, two delay relays and two pump meters | 20 VA combined provisional allowance | Engineering allowance, not verified individual burdens |

The allowance is deliberately separate from verified manufacturer figures. Exact
installed part numbers for the two octal relays are not established; their
consumption uses the owner’s representative model. Burdens for the two timers,
alternator input and meters remain unresolved. The alternator model ARP43S is
definitive from the schematics, as the owner confirms; do not substitute ARP435. Littelfuse's consulted ARP datasheet
does not publish input burden; its 10 A output-contact rating is not consumption.
Rockwell documents 5 VA at 240 VAC for some older 700-FS timers, but the installed
timer models are not identified, so that cannot be asserted as their rating.

Conservative estimated steady budget: 13 + 3 + 2.5 + 5 + 20 = **43.5 VA**, or about
**0.36 A at 120 VAC**. With the nominal two-coil pickup replacing their sealed
burden, the same rough budget is 198.5 VA / 120 V = **1.65 A briefly**. These are
VA/current estimates, not real-watt calculations or guaranteed upper bounds.
Actual first-cycle peaks and other simultaneous start-up loads still require
checking against the chosen breaker's curve. A breaker is not a fast 2.00 A limiter.

A 2 A device has substantial running margin over the estimated control load and
is a reasonable starting rating without the unnecessary overload capacity of 15 A.
This is not proof that the existing 15 A protection is noncompliant: wire sizes,
manufacturer-required protection, branch topology and available fault current
are not verified. A current total alone cannot certify short-circuit protection
for every contact, float cable or component. Check the smallest protected conductors
and device-specific backup-protection requirements.

The pump motor current/heater settings belong to the separate motor-power circuit
and are not added to the control-breaker load. The old interstation signal powered
a lakeside relay coil, not the lakeside motors. Cable length alone does not create
a need for a 15 A control load. The reason for the original 15 A selection is unknown;
standard breaker availability/branch wiring may have influenced it.

## Primary sources

- [Allen-Bradley Bulletin 100 catalog, PDF page 51 / printed 3-54](https://www.artisantg.com/info/Rockwell_Allen_Bradley_100_IEC_Contactors_Datasheet_2019819121434.pdf): original manufacturer material hosted by a distributor; 100-A18 coil figures.
- [Macromatic TR-6512U](https://old.macromatic.com/product/tr-6512u): maximum 3 VA input burden.
- [Littelfuse ARP datasheet](https://www.littelfuse.com/assetdocs/arp-datasheet?assetguid=c4804f32-80ae-46a7-8981-a82ca7a8f053): output-contact ratings and operating information, no input VA published.
- [Rockwell 700-FS technical information](https://support.rockwellautomation.com/cc/okcsFattachCustom/get/38116_22): examples of older timer burden, not identification of the installed timers.
- [Eaton breaker characteristics](https://www.eaton.com/content/dam/eaton/products/electrical-circuit-protection/circuit-breakers/industrial-miniature-circuit-breakers/qc-cable-in-cable-out/cable-in-cable-out-miniature-circuit-breakers-and-supplementary-protectors-pg01101008e.pdf): C characteristic and time-current behavior.
- [ABB supplementary protection distinction](https://electrification.us.abb.com/products/circuit-breakers/ul1077-miniature-circuit-breakers): UL 1077 protection supplements upstream branch protection.

Reddit control-panel discussions were also searched; no anecdotal recommendation
is used as evidence for installed component ratings or electrical compliance.

## General-control relay calculation convention

The owner specifies Carlo Gavazzi RCP8002115/120VAC as the representative consumption
model for unspecified general-control logic relays in both panels. The manufacturer
lists 2.5 VA AC nominal coil burden, approximately 20.8 mA at 120 VAC. This is a
load-calculation assumption, not a claim that this exact part is installed and
not a replacement/purchase selection. Exact installed model markings and ratings take precedence.

Source: [Carlo Gavazzi manufacturer catalog, RCP8/RCP11 consumption](https://www.gavazziautomation.com/fileadmin/docs/download_area/OurProducts_20-02_Rev27_ENG.pdf).

## Dedicated monitor protection

Keep the existing receptacle for other uses. The monitor has its own hardwired
120 VAC branch. Exclude its supply from the control-breaker load above. Confirm
the Sand Filter monitor breaker's rating, compatibility, available fault current
and disconnect independently. The provisional 4 A CB5 belongs to Lakeside only.

Use the [monitor supply design basis](dc-power-supply-comparison.md) and
[protection checks](hardware-bring-up.md#monitor-supply-and-breaker-qualification)
before connecting a load. A monitor fault must leave the pump controls independent.
