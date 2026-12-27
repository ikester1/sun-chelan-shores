# Commercial Monitoring Design Basis and Dated Evidence

Research retained from October 30, 2026. Product descriptions, prices and service
terms below are dated observations, not current quotations or adopted changes.
[PARTS](../../PARTS.md) and the [current architecture](../architecture.md) own this
project's selected equipment and behavior.

## Decision Basis

Retain the working controller and add an independent observer for this installation.
Compare that incremental work separately from replacing the whole control panel.
An integrated panel includes switching/protection/controller hardware absent from
a monitor subtotal; neither price nor parts count alone establishes reliability.

The project values shared local software, named text subscriptions and no mandatory
cloud service. A commercial portal does not prove equivalent SMS commands, recipient
limits, authorization or installation compatibility. Contactor/current indications
also do not prove water flow. New construction or replacement of failed controls
would justify a fresh matched comparison rather than extending this dated analysis.

No vendor was contacted and no purchase or control-panel replacement was authorized
by this research. Any future quotation must match verified pump/starter ratings,
existing float/timer behavior, cellular-only service, power-loss behavior, metering,
recipient needs and complete commissioning cost.

## Retained Product Comparisons

These manufacturer/distributor observations retain their original date and caveats.
Independent installer reports and vendor case studies are supporting experience,
not controlled reliability evidence. Revalidate product generations, prices and
service terms before making a new purchasing recommendation.

| Product | Design and relevant capability | Published cost | Fit to our station |
| --- | --- | --- | --- |
| PumpAlarm Cellular Sump Pump Alarm | Standalone indoor alarm transmitter; four sensor inputs; high/low water, power and temperature messages. Manufacturer FAQ says it does not monitor pump motor operation and documents three recipient slots. | $219.99 without sensors; $256.98 sewage-float kit; standard service $59.99/year. | Economical alarm notification, not a substitute for our independent two-pump meters and sequence observer. |
| PumpAlarm TextLight 120V | Cellular alarm beacon; two inputs; indoor/outdoor; battery backup advertised for 12+ hours. | $378.99; $85/year standard service. | Closer to a simple retrofit for an existing alarm signal; input count must be compared with the current station pickoff schedule. |
| SeptiSense by Sump Alarm / Level Sense | DIN-mounted retrofit board for an existing alarm circuit; accepts a dry-contact or 120V alarm signal; cellular-only or Wi-Fi/cellular; cloud/app/email/text messages. Advertises supercapacitor backup for approximately 15 minutes. | $389.99 for the displayed Wi-Fi+cellular board configuration; cellular service $70.99/year. | Strong alternative if remote high-water/power alarm messaging is sufficient. Published material does not establish independent two-pump meters or our float-sequence rules. |
| Septilink SL-5 | Integrated retrofit enclosure; current and air-pressure monitoring, pump cycles/runtime, power/system alarms, app/portal and historical data. | Installer example: Cyclone Septic & Plumbing advertises $649 installation/activation plus $25/month. This is a regional installed/service offer, not a manufacturer bare-unit price. | A close functional competitor. Its published 120V pass-through supply arrangement is not automatically a match to our 230V duplex motor circuits. Independent per-pump and float-channel compatibility needs confirmation. |
| OmniSite XR50 / current XR50 PLUS family | Dedicated cellular pump monitor. Published XR50 wiring: ten digital inputs, comprising seven alarm inputs and three pump-run inputs; cloud history, pump runtime/cycles, text/voice/email and battery backup. | January 15, 2026 public quote: two XR50 units at $6,298 total, or $3,149 each; six stations' three-year cellular service $6,804, equivalent to $378/station/year. Obtain a fresh quote for PLUS generation/configuration. | Closest established purpose-built monitor for our duplex station. More commercial support, cloud history and alarm-management infrastructure; substantially more equipment cost. |
| OmniSite Crystal Ball / current PLUS family | Monitor plus optional backup controller; fourteen digital and four analog inputs, four relay outputs; optional current probes/level sensor; battery and cloud history. | Same quote: four units at $19,330 total, or $4,832.50 each. Service equivalent above. Installed quote totals $49,800 for six stations and includes additional installation/startup/freight; that is not a per-unit hardware price. | More capability than our monitoring-only requirement; appropriate if current, continuous level, flow analysis or backup control is wanted. |
| Orenco VeriComm VCOM | Telemetry-enabled replacement control panels with event data, diagnostic logic, test/normal modes and remote monitoring/control; provider-oriented web service. Simplex and duplex models exist. | A retailer lists VCOM-S1ROIP simplex panel at $2,173.47. This is not a price for the duplex replacement our station would require. Monitoring fees are provider-dependent. | Relevant because our existing panel is Orenco-family, but it changes the control panel rather than merely adding an independent observer. |

| Design | Known added assemblies / interfaces | What is not established |
| --- | --- | --- |
| PumpAlarm | One transmitter with power connection and sensors/accessory leads; four available inputs. | Exact complete installed-part count depends on sensors/adapters; no internal BOM. |
| TextLight | One integrated beacon/transmitter with backup battery; two inputs. | Field sensor/interface accessories depend on installation. |
| SeptiSense | One retrofit DIN monitoring board assembly, antennas and field wiring, using the existing enclosure and alarm signal; supercapacitor backup. | Complete internal component count and exact accessory bundle are not disclosed. |
| Septilink SL-5 | One finished 8 × 6 × 4 inch monitor enclosure; integrated current/pressure/status functions and field terminals. | Number of independent current channels in the offered variant and suitability for our two 230V motors require confirmation. |
| OmniSite XR50 | One packaged monitoring assembly with cellular radio, display, input interface and battery; antenna and field wiring. Ten digital channels in published XR50 data. | Internal board/component count varies with generation and is not established. |
| OmniSite Crystal Ball | One packaged monitor/controller with antenna and battery; fourteen digital and four analog inputs. Manufacturer's instrumented kit adds two current probes and one level transducer. | Kit sensors are additional devices, not features produced by software alone; revision-specific board counts unknown. |
| Orenco VCOM | One replacement control-panel assembly containing pump control and telemetry; floats ordered separately; IP communication option where specified. | Complete contactor/relay/communications-module count is model-specific and is not established for a duplex quotation. |

| Integrated product | What the integrated panel supplies | Wireless arrangement | Price / recurring service | Relevance to our duplex station |
| --- | --- | --- | --- | --- |
| Orenco VeriComm VCOM-DAX | Two-pump alternation/control, monitoring, diagnostics, logs and fault-response logic in a replacement control panel. | Published standard family supports phone/IP communications; do not assume cellular is included. The complete cellular/bridge arrangement requires a specific quote. | No confirmed current price for our configured duplex/cellular package. Earlier $2,173.47 simplex example must not be used as its price. | Closest Orenco family comparison to our existing DAX control functions. Need actual pump/starter, timing and float-circuit match. |
| Orenco TCOM / STCOM | Integrated treatment/pump control, logging, remote access and alarms; configurable/custom process functions. | STCOM manufacturer page explicitly describes a provided cellular modem; TCOM can have a cellular router. | Configured quotation required; communications/remote-service costs not confirmed. | An actual cellular-integrated Orenco alternative, but the published STCOM is a larger treatment-system panel, not necessarily appropriate for our two-pump lift station. |
| SJE-Rhombus IFS duplex plus Panel Link Puck | Duplex demand/timed control with elapsed-time/cycle/alarm/override counters; cellular option in a compatible panel. | Self-connecting cellular Puck, configured as a panel option; app/service subscription. | September 2026 list: $1,588.26 duplex base + $395 Puck = $1,983.26 before options. 15–20 FLA range adds $139.05. $120/year after included first six months. | Credible integrated cellular alternative; complete configured cost and float/timer correspondence need verification. No evidence found that Puck supports our direct text subscription commands or 100-member arrangement. |
| Septilink SL-7 | Complete replacement panel combining process/pump control and connected monitoring. | Cellular-based Septilink ecosystem with app/portal. | No verified public hardware/service price; do not transfer SL-5's installer offer to SL-7. | Published version is 120V, with a 20A distribution-pump output, 10A aerator output and two-float operation. It does not establish a match to two 230V motors and the installed controller profiles. |
| G&G Telemetrix dual-pump panel (UK reference) | Duplex control, pump-trip/high-level/offline messages, built-in router; dashboard history optional. | 4G SIM, Ethernet or Wi-Fi. | £1,798 + VAT for DOL up to 18A; texts 10p each; optional supplied SIM £6/month; optional dashboard from £6 + VAT/month. | Demonstrates commercially integrated cellular architecture without mandatory monthly alert subscription. UK product/currency/approvals are not a US installation quotation or suitability determination. |

## Source Evidence

- [PumpAlarm shop](https://www.pumpalarm.com/shop).
- [service plans and testimonials](https://www.pumpalarm.com/).
- [FAQ](https://www.pumpalarm.com/faqs).
- [four-input adapter explanation](https://www.pumpalarm.com/shop/asm-pa-acc-input-3-4-pumpalarm-adapter-cable-input-3-and-4-doubler-1075).
- [SeptiSense manufacturer specifications, price and service](https://www.sumpalarm.com/products/septisense-the-premier-septic-grinder-pump-alarm-system).
- [SL-5 product](https://www.septilink.com/products/sl-5).
- [SL-5 specification sheet](https://www.septilink.com/products/sl-5/SL-5%20Spec%20Sheet%201.3.pdf).
- [Cyclone installed/service offer](https://www.cycloneseptics.com/septic/septilink-monitoring/).
- [OmniSite XR50 published input specifications](https://www.omnisite.com/documents/content/LBRTsb5RQPqQleH_oXlrRwo7).
- [current Crystal Ball](https://www.omnisite.com/crystal-ball).
- [current manufacturer product/service overview](https://www.omnisite.com/).
- [Willistown public agenda containing Envirep quotation](https://www.willistown.pa.us/AgendaCenter/ViewFile/Agenda/_01292026-452).
- [Orenco current simplex panel](https://orencocontrols.com/products/product/vcom-simplex-control-panels).
- [Orenco duplex catalog](https://odl.orenco.com/documents/Controls_MonitoringProduct_Catalog_Orenco_NCT-CAP-OOO-1.pdf).
- [retailer simplex price](https://southernwaterservice.com/product/orenco-systems-vcom-s1roip-vericomm-s1ro-control-panel-w-internet-protocol/).
- [Manufacturer family brochure](https://csicontrols.com/wp-content/uploads/2020/06/9500418B-SJE-Panel-Link.pdf).
- [manufacturer Puck announcement](https://www.linkedin.com/company/sje-rhombus).
- [ICP DAS USA](https://icpdas-usa.com/m_7058d_16.html).
- [Thread](https://www.reddit.com/r/Wastewater/comments/1hgpfqg/omnisite_remote_monitor/).
- [Thread](https://www.reddit.com/r/PLC/comments/nvz3a2).
- [Thread](https://www.reddit.com/r/septictanks/comments/1r9mtas/control_panel_issue/).
- [App listing](https://apps.apple.com/us/app/septilink/id6467284420).
- [Council record](https://listview.kenora.ca/Files/Meeting%20Documents/2019/Committee%20of%20the%20Whole%20%28including%20Special%29/December%2010%20Committee%20of%20the%20Whole%20Agenda.pdf).
- [Orenco VCOM duplex product](https://www.orenco.com/products/gravity-pump-products/product/vcom-duplex-control-panels).
- [VCOM diagnostic/test-mode data](https://odl.orenco.com/documents/ntd-cp-vcom-4.pdf).
- [VCOM connectivity FAQ](https://odl.orenco.com/documents/AHO-FAQ-VCOM-1.pdf).
- [Orenco STCOM](https://www.orenco.com/products/gravity-pump-products/product/stcom-control-panels).
- [TCOM custom panels](https://www.orenco.com/products/gravity-pump-products/product/tcom-custom-control-panels).
- [STCOM component schedule](https://odl.orenco.com/documents/StandardTCOMTelemetryControlPanels_TDS_Orenco_NTD-CP-TCOM-3.pdf).
- [SJE-authored September 2026 price book, mirrored PDF](https://manuals.plus/m/24fa10b7791c808833bd43157a2e0c3510a408615a79a0ff6cb685dd08505832.pdf).
- [SL-7 manufacturer specifications](https://www.septilink.com/products/sl-7/SL-7%20Spec%20Sheet%201.2.pdf).
- [G&G Telemetrix manufacturer configuration and pricing](https://gandgcontrols.co.uk/telemetrix).
- [Installer interview](https://www.onsiteinstaller.com/editorial/2022/08/father-son-team-mike-and-steve-barry-concentrate-on-service-after-the-sale).
- [Orenco Silverhorn case study](https://www.orenco.com/case-studies/silverhorn-calgary-alberta-canada).
