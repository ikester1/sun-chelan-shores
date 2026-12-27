# Hardware Configuration Register

| Assembly | Governing evidence | Proposed addition | Open before commissioning |
| --- | --- | --- | --- |
| Lakeside DAX-2 | [Controller and alarm wiring, rev. 1H](../docs/engineering/lakeside-schematic/lakeside-controller.kicad_sch). [Field photographs](../docs/engineering/references/lakeside-panel/) support equipment and light identifications. | [Pickoff schedule](../docs/engineering/fieldwork/lakeside-monitor-wiring-worklist.md#pickoff-schedule), IN0–IN9 and IN.COM1, including K3 switched voltage. | Verify non-IS sensing interface and common return, tap voltages, protection and field terminations. IR3 combines Lead and Stop into a latched request. |
| Sand Filter controller | [Installed controller](../docs/engineering/sandfilter-schematic/sandfilter-controller.kicad_sch). | [Pickoff schedule](../docs/engineering/fieldwork/mountainside-monitor-wiring-worklist.md#pickoff-schedule). | IN0–IN10 and IN.COM1 traced on the installed drawing. Verify actual IN8 terminations, protection, neutral and float order before commissioning. |
| Common monitor | [Proposed common monitor schematic](../docs/engineering/monitor-schematic/common-monitor.kicad_sch), [BOM and connector pinout](../docs/engineering/monitor-schematic/README.md). | Each station uses a dedicated hardwired feed, Phoenix Contact 1399933, Advantech ICR-3241W with built-in Wi-Fi and Omron H3DT-N1 reset timer. | [Qualify the supply and breaker](../docs/engineering/hardware-bring-up.md#monitor-supply-and-breaker-qualification) before connection. Check the M12 cable and fit, serial reference, shield and chassis/DC bonding, acquisition, closed-door reception, [reset circuit and cold boot](../docs/engineering/hardware-bring-up.md#monitor-power-cycle-and-firmware-reboot). Router firmware and physical acceptance remain open. |

The controllers govern pumping. Monitor additions observe signals. Apart from
the marked proposed monitor pickoffs, the owner traced both controller drawings
from the installed panels; they record the as-built controller wiring. No installation
approval is implied by a proposed schematic or an offline netlist comparison.
Electrical feed topology upstream of the stations remains unverified.

**Pump-current indication, selected for both stations.** CS1 and CS2 in each
controller drawing and their sensing leads are proposed additions. They are
excluded from the as-built controller record. Installation and electrical
acceptance remain open. Existing meter and lamp circuits stay in service.
See [switch order status](../PARTS.md#pump-current-switches) and the
[commissioning checks](../docs/engineering/hardware-bring-up.md#pump-current-switches).

The owner confirmed that one neutral from the panel containing the well shunt-trip
breaker feeds the septic controls and serves the shunt-trip circuit. The septic
L1 feed comes from a breaker in that same panel. Verify the local neutral terminal
for IN.COM1 during monitor commissioning.

For the pending shared well shunt trip and RO common-alarm change, see the
[well pump interlock record](../../docs/field-guides/well-pump-interlock.md), including the field worksheet, dedicated monitor breaker and as-built reconciliation plan. At Sand Filter the existing receptacle stays in place. The monitor will use a separate dedicated hardwired supply. Confirm breaker location and rating. For the Sand Filter replacement control breaker, see the
[assessment](../docs/engineering/mountainside-control-breaker-assessment.md).
For both panels, use the [proposed identification and sensing-wire convention](../docs/engineering/panel-monitor-interconnect.md#proposed-identification-and-wire-convention-both-panels).

For civil/hydraulic configuration, use the
[Lakeside tank layout](../docs/engineering/lakeside-tank-layout.md). Four
1,500-gallon tanks connect to a common 4-inch gravity manifold,
with effluent pumps only in Tank 4. Connection elevations and participating
storage at float levels remain unknown; this is not field hydraulic acceptance.
The Sand Filter dosing tank's field-approved working identification and
dimensions are in the [shared tank reference](../docs/engineering/tank-reference.json).

The Lakeside horn can sound on high water or redundant-off low level. The common alarm tap alone cannot identify which condition triggered it. The installed Sand Filter station has no audible alarm. These are distinct from the proposed monitoring signals. See the Lakeside controller drawing above and the [Sand Filter controller](../docs/engineering/sandfilter-schematic/sandfilter-controller.kicad_sch).

## Editable CAD Sources

[KiCad Drawings and Portability](../docs/engineering/kicad-portability.md) lists
the authoritative entry points, library resources and verification procedure.
The Lakeside drawing includes the controller, separate alarm enclosure and
proposed monitor inputs. R4:8 is fused control L1. IR4 NC supplies pumping
permission. Use only the non-IS side. Separate raw Lead/Stop taps are prohibited.

The proposed Lakeside schedule has ten inputs. The
[native reader](../targets/advantech/README.md) assigns nine (IN0–IN8).
IN9 awaits field verification and release configuration. It would sense K3
switched voltage, which cannot confirm that the well breaker opened.
IN.COM1 is the common return. Sand Filter uses IN9 and IN10 for S1 and S2.
Check source voltage, protection, terminals, reference and each channel on site.
A drawing or portability check cannot establish installation.

## Lakeside Float Wiring — Field Test

The Lakeside floats operated normally in the November 19, 2026 field test.
See the [wiring record](../docs/engineering/lakeside-float-wiring.md) for
terminations. Monitor commissioning is pending.

Lakeside socket R1 holds a passive octal plug. It bridges pins **1–3** and **6–8**. Pins **2, 4,
5 and 7** have no internal connection. Pin 8 feeds the downstream controls
through the 6–8 bridge. The proposed monitor wiring has no R1 socket tap.
