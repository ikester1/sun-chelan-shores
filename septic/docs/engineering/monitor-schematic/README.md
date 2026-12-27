# Septic Monitor Schematic and Controller Pickoffs

The common monitor schematic and the controller pickoffs show the proposed monitor connections. The Lakeside controller drawing also serves as the as-wired reference. The project-local `Septic:Monitor_Pickoff` symbol is a shaded circle with one passive pin; it marks an observation without joining nets. Its visible KiCad reference is the acquisition terminal identifier (`IN0`, `IN1`, etc.; `IN.COM1` for each station’s shared sensing return). Use the same identifier on both ends of the proposed sensing wire. The hidden Value describes the signal, and software retains its descriptive input keys. Both controller title blocks explain the notation. These are proposed connections, not installed monitor wiring.

CS1 and CS2 show the proposed current switches in each controller. Blue rings
identify the coupled motor conductors. Each matching normally open output is
separate from the motor net. See [interface and lead aliases](../panel-monitor-interconnect.md#pump-current-interface).
The other inputs and IN.COM1 stay on the original controller nodes.

KiCad may show a gray circuit-simulation exclusion badge beside the marker in the editor. Keep the exclusion; hide the badge with **View → Mark items which are excluded from simulation** if desired. The badge is not part of the drawing or printed guide.

| Drawing | Editable KiCad | PDF |
| --- | --- | --- |
| Common monitor electrical design and equipment arrangement (HOLD) | [KiCad project](common-monitor.kicad_pro), [schematic](common-monitor.kicad_sch) | [Monitor Installation & Service Guide, A1](../../../../guides/monitor_service_guide.pdf) |
| Lakeside DAX-2 controller and pickoffs | [KiCad](../lakeside-schematic/lakeside-controller.kicad_sch) | [Electrical Guide, A1](../../../../guides/electrical_controller_reference_guide.pdf) |
| Sand Filter controller and proposed monitor taps | [Installed KiCad](../sandfilter-schematic/sandfilter-controller.kicad_sch) | [Pickoff schedule](../fieldwork/mountainside-monitor-wiring-worklist.md#pickoff-schedule) |

The single native schematic owns the proposed terminal connections and logical equipment arrangement. Both controller drawings show IN.COM1 on their local control-neutral networks. Lakeside IN0–IN9 and the shared return need non-IS interface and field checks. Sand Filter IN0–IN10 and return require field verification. IN.COM1 groups IN0–IN11; IN.COM2 groups IN12–IN15 and is unused. The common is not a sampled channel or a monitor power ground.

Open [common-monitor.kicad_pro](common-monitor.kicad_pro) in KiCad. Visible native wires connect the device terminals, including both halves of the mated M12 connector; each net has one identifying label. Color distinguishes circuit functions, not actual field insulation colors. Enclosure outlines and terminal positions are logical rather than physical layout or dimensional evidence. The guide exports this native sheet directly, with no separate pictorial source or presentation renderer.

See [CAD portability](../kicad-portability.md) for the reusable library, known ERC issues and independent connectivity validation. The design remains proposed.

## Lakeside Label Key

| Label | Signal |
| --- | --- |
| IN0, IN1, IN2, IN3 | Non-IS High Water, untimed S2/Lag, IR3 latched demand and measured S1. No float-side taps. |
| IN6, IN8 | R4:8 fused control L1 and IR4 NC common pumping permission. |
| IN4, IN5 | CS1 and CS2 motor current for Pump 1 and Pump 2 |
| IN7 | Live AL1 common-alarm feed before horn silence; separate from the individually latched indicator lamps |
| IN9 | K3 terminal 5, switched shunt-trip voltage. Verify breaker operation separately. |
| IN.COM1 | Shared non-IS control and shunt-trip neutral; verify termination in the field |
| MON_L, MON_N | Hardwired 120 VAC feed and neutral from each dedicated monitor circuit |

Use the [shared breaker color and monitor sense-wire convention](../panel-monitor-interconnect.md#proposed-identification-and-wire-convention-both-panels) for eventual installation.

Sand Filter uses IN0–IN10 and IN.COM1, including IN6 and IN7 for CS1 and CS2, IN9 for S1 and IN10 for S2. Channel identifiers are local to the station; the signal assignments differ between stations.

## Bill of Materials

Quantities are per station unless indicated. Items marked **hold** require resolution before installation.

| Ref. | Qty. | Part or specification |
| --- | --- | --- |
| U1 | 1 | Advantech ICR-3241W with integrated Wi-Fi, DIN clip and supplied power and serial/I/O plugs |
| U1 antennas | 2 pairs | Cellular and Wi-Fi pairs per [PARTS](../../../PARTS.md#current-dax-monitor-hardware). **Hold** cellular matching, fit and closed-door reception. |
| U2 | 1 | ICP DAS M-7058D-16, mounted in the controller enclosure. Use discrete inputs only. |
| CS1, CS2 | 2 | AcuAMP ACSN100-AE-F fixed-core AC current switches in the controller, one per pump. **Hold** pending [interface and fit checks](../hardware-bring-up.md#pump-current-switches). |
| PS1 | 1 | Phoenix Contact **1399933** UNO2-PS/1AC/24DC/60W/PT, 24 VDC, 60 W, UL 1310 Class 2. [Supply sizing and limits](../dc-power-supply-comparison.md). **Hold** for protection, enclosure and 120 VAC recovery tests. |
| K1 | 1 | Omron H3DT-N1 AC/DC24-240 DIN-rail timer. E3 signal-off interval, 10 s. Direct sinking trigger and DC return reference remain on hold pending qualification. |
| J1 | 1 | Phoenix Contact 1694318 shielded A-coded 5-position M12 socket, on the monitor side supplying 24 V. |
| J2 | 1 | Phoenix Contact 1694266 shielded A-coded 5-position M12 plug, on the controller side. |
| Cable | 1 run | Previously selected Alpha Wire 74001 GR002 (four cores plus shield); order unconfirmed. **Hold** final cable selection pending decision on separate insulated reference; confirm gland fit and signal quality. |
| Enclosure | 1 set | Monitor enclosure, DIN rail, cable glands, terminal blocks, bonding hardware and unmated connector caps. Verify fit and environment ratings before ordering. |
| CB5 | 1 Lakeside | Retain the [Eaton 4 A C-curve](../../../../docs/field-guides/well-pump-interlock.md) provisionally. Breaker only during interlock work. Leave OFF with outgoing terminal protected and disconnected. **Hold** for [breaker review](../hardware-bring-up.md#monitor-supply-and-breaker-qualification). |
| Monitor breaker | 1 Sand Filter | Dedicated hardwired feed. Confirm rating, location and compatibility independently of panel control protection. |
| X1 | 1 Lakeside | **Hold** for approved sensing interface. All intrinsically safe Lakeside circuits are excluded from monitor connections. Use only non-IS relay outputs; IR3 supplies latched demand, not independent Lead and Stop states. Confirm the isolation and loading requirements and verify which run/alarm pickoffs are compatible. |
| X2 | 1 Sand Filter | Local signal termination for IN0–IN10 and IN.COM1. **Hold** for point-to-point field verification, voltage and common compatibility. |

[M12 socket data](https://www.phoenixcontact.com/us/products/1694318) · [M12 plug data](https://www.phoenixcontact.com/us/products/1694266) · [Router hardware manual](https://icr.advantech.com/docs/manuals/6.6.2/icr-3200/hardware.html)

J1/J2 use pins 1 and 3 for 24 V and return, pins 2 and 4 for the RS-485 pair. Pin 5 is reserved for a candidate separate serial-reference conductor: the router exposes a serial GND terminal, but the input module side is deliberately open pending qualification. No mains supply travels through this connector. The prior four-conductor cable cannot carry a fifth insulated conductor. Compare the vendor-supported two-wire arrangement with any separately referenced alternative; qualify the cable, shield, chassis and DC bonding before selecting or connecting. Check the listed connectors with the actual cable and cap the halves when separated.

K1 stays on during the commanded interruption; its normally closed contact switches only the monitor equipment, not the supply or pump controls. U1 uses the two-pin PWR and ten-pin SER blocks. The proposed DO0 trigger relies on a common reference. The manufacturer identifies the case and supply negative as internally connected. The external wiring graph shows the case earth and DC return separately. Verify the internal paths, terminal polarity, load, off-state leakage and backfeed before connecting K1. Keep the timer disabled until qualified. See the [Omron timer data sheet](https://assets.omron.eu/downloads/latest/datasheet/en/m090_h3dt_solid-state_timers_datasheet_en.pdf) (input wiring and E3 timing) and [bench checks](../hardware-bring-up.md#monitor-power-cycle-and-firmware-reboot).

PS1 uses the UNO2 manufacturer's terminal identifiers in the [native drawing](common-monitor.kicad_sch). Its two AC terminals accept line and neutral. Keep protective bonding to the router case and applicable metalwork separate from these terminals. Verify all connections against the delivered units.

The enclosure has no selector or local power switch. The proposed feed supplies PS1 directly. Verify the independent upstream supply, protective device, service disconnect and labeling at each site. Check L1 and neutral polarity at both stations. Leave the existing Sand Filter receptacle in place and unused by the monitor.

## Sand Filter Inputs

The [pickoff schedule](../fieldwork/mountainside-monitor-wiring-worklist.md#pickoff-schedule) gives the panel terminal and reader input for every tap. IN8 senses automatic permission before Stop. IN3 senses supply after Stop. Use positive supply evidence and cleared held Lead for Stop-based recovery. Keep IN5 for untimed Lag and IN9/IN10 for the actual S1/S2 requests. Field verification remains open.

The [Lakeside float wiring record](../lakeside-float-wiring.md) identifies the
float terminals. All proposed Lakeside monitor taps are on the non-IS side.

Manufacturer terminal references: [ICP DAS DIO manual §1.6.18](https://www.icpdas.com/web/product/download/io_and_unit/rs-485/document/manual/7000/I-7000_M-7000_DIO_en.pdf); [Phoenix Contact 1399933 terminal data](https://www.phoenixcontact.com/en-us/products/power-supply-unit-uno2-ps-1ac-24dc-60w-pt-1399933). The [Lakeside pickoff schedule](../fieldwork/lakeside-monitor-wiring-worklist.md#pickoff-schedule) is generated from the controller just as the Sand Filter schedule is.
