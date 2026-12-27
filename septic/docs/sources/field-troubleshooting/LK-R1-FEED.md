## Start at the closed panel

1. Confirm that Stop and Lead are calling, Redundant Off is up, High Water is inactive and the available pump is in AUTO. Record LEAD, Low Level and both blue run lamps. A current, commissioned monitor reports control power (IN6) and automatic supply (IN8) independently. If IN6 and IN8 are both absent, resume at step 4 and check socket pin 6 first.

2. If IN6 is present and IN8 is absent, record whether Low Level is active. Low water alone can remove IN8 even with a sound plug. Ask the qualified person to identify R1, isolate all feeds, prove dead and remove it. It is the clear plug marked Sand Filter Relay Bypass to the left of the timer. Mark its orientation and inspect for a bent, loose or heat-damaged pin. Record visible damage on the plug or socket separately.

3. **Bench · Continuity, plug removed.** Using the plug's keyed, numbered base, measure **6 to 8**, then **1 to 3**, directly at its pins. Both pairs should conduct. With good probe contact, an open 6–8 locates the interruption in the plug. Open 1–3 also calls for a matching plug, but it does not account for lost IN8. If both pass, keep the plug and resume at step 4. An ordinary relay is not a substitute for the passive assembly.

<!-- electrical-tests -->
## 4 · Qualified electrician · Distinguish plug, socket and permissive

**VAC, verified plug installed.** Keep the black probe on **Time_Delay_Relay socket 7** (neutral). Use molded terminal numbering. If worn markings prevent positive identification, isolate and establish the wiring endpoints before testing.

| Red probe | Expected in the test condition | If absent |
|---|---|---|
| R1 socket 6 | Nominal 120 VAC with fused control power on | Isolate and trace the fused IN6 feed to 6. |
| R1 socket 8 | Nominal 120 VAC with pin 6 live and bridge installed | Isolate and inspect the 6/8 socket grips and terminations. Recheck the removed bridge. |
| IR4 NC (line side) | Nominal 120 VAC with 8 live and Redundant Off float up | Compare IR4 C to the same neutral. C absent points to the feed from 8. C present points to IR4 state or its contact path. |

If **IR4 C** is live and **NC** is absent, confirm actual liquid level and the low-level indication before isolating IR4 output wiring or replacing IR4. Keep the meter off the intrinsically safe float side. An illuminated alarm can be held after recovery. If NC is live and IN8 still reads off, verify monitor acquisition or follow the downstream circuit for the actual symptom.

**Return to service.** Reinstall an electrically identical keyed plug with both bridges. Restore AUTO and verify a normal automatic dose, delivery and normal Low Level indication. If commissioning permits, verify low-level cutoff through an approved functional test without defeating the float.
