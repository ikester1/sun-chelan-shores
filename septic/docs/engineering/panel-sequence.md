# Lakeside Panel Sequence

The [current controller drawing](lakeside-schematic/lakeside-controller.kicad_sch) shows the panel and separate meter and alarm enclosure. R1 is a passive jumper plug. The monitor observes the panel and has no pump-control output.

## Circuit Evidence

KiCad 10 exports and netlists are checked against the current connectivity baseline. These are drawing-based conclusions, not an installed wiring inspection. See the [current panel review](panel-fidelity-review.md) for authority, assumptions and acceptance holds.

| Circuit | Drawn wiring and meaning |
|---|---|
| High water, IR1 | H/L jumpered: single-level sensing. NO feeds R3 high-level alarm; NC supplies Fresh Water OK. High Water drives the alarm path. See the [planned well breaker interlock](../../../docs/field-guides/well-pump-interlock.md) for the proposed DT1 interlock and RO common-alarm change; the sequence here describes the installed drawing. |
| Lag, IR2 | H/L jumpered: single-level sensing. NO feeds ARP43S S2 directly, without the dosing timer. It drops when the lag float drops. |
| Lead / Pumps Off, IR3 | Lead float to H, Pumps Off to L. Differential drain service: set at lead, retain while stop remains wet, reset below stop. NO powers Lead Request and the timer. |
| Timer, TR-6512U | Coil 2/7, contact 3/1 in the S1 path. ON-first repeat cycle. Use the timer annotation on the drawing or the [generated timing reference](service-drawings/README.md). |
| Alternator, ARP43S | S1 receives timed lead; S2 receives lag. LA/LB feed respective Auto switch positions. Both requests can operate both pumps. Opening S1 alternates selection in alternate mode; selection can also be locked A/B. |
| Redundant off / low level, IR4 | H/L jumpered; this is the NC-on-rise float. At low water the closed float energizes IR4, opens its NC contact feeding motor controls, and NO feeds R4 low-level alarm. |
| Common motor supply | The R1 plug’s 6–8 bridge and IR4 NC feed both the Auto request circuits and the MAN switch feed. MAN bypasses ordinary float/timer requests, but not this common feed. |
| Motor observation | The blue lights and hour meters follow the contactors. The proposed monitor uses motor current. Neither proves flow. |

The expected physical installation order from lowest to highest is **redundant-off, Pumps Off, Lead, Lag, High Water**. Functional labels support that intended order, but the drawing does not dimension the actual float elevations or travel bands. Confirm those and contact polarity on site before treating brief overlaps as faults.

## Normal automatic sequence

1. Above redundant-off but below Pumps Off: IR4 allows motor supply; lead latch reset; no automatic request. Both pumps stopped is normal.
2. Water passes Pumps Off: the lower latch contact closes; this alone does not start a pump.
3. Water reaches Lead: IR3 energizes and powers the timer. ON-first dosing supplies S1 and one selected pump runs in Auto.
4. Water falls below Lead: IR3 remains energized while Pumps Off remains wet. Stopping solely because the lead float dropped would be the wrong model.
5. At the end of the ON interval, the timer removes S1 even if the tank has not reached Pumps Off. A timed rest follows while demand is latched. S1 removal may change the next physical lead motor.
6. When water falls below Pumps Off, IR3 releases and timer power resets. The ordinary lead cycle ends. Allow contactor/sensing response time before diagnosing continued running.
7. If water instead reaches Lag, IR2 supplies S2 independently of the dose timer while the Stop sensing return is closed. During S1 ON, both requests can run both pumps; during S1 OFF, the separate lag path can still run a pump. Therefore do not require two pumps continuously whenever lag is high. Lag request ends when that float falls; it is not latched until Pumps Off.
8. High Water independently generates the immediate critical alert. It does not replace lower-level alarm checks or command the monitor to stop motors.
9. Below Redundant Off: IR4 interrupts the common feed for MAN and AUTO and generates low-level alarm. Continued motor feedback after grace is abnormal.

The hardware high-level/low-level indicator/reset relay circuits can remain latched after their initiating float recovers. The monitor's condition alarms clear on recovery; it does not claim to mirror those physical latched indicators. Additional indicator/reset inputs would be needed for that.

## Current Monitor Implementation

The monitor uses measured request, latch, supply and motor-current inputs. See
[Panel Sensing](panel-sensing-capability-review.md) for observable signals and
the [requirements](../requirements/requirements.md) for warning and recovery rules.
