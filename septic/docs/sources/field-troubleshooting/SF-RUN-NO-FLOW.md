## Observe the pump and delivery separately

1. Identify the pump selected by the controls. Confirm that the observation fell within a scheduled run or an actual extra pumping interval. The nominal Lead dose is **{{on_minutes}} minutes** in a **{{cycle_minutes}}-minute** cycle while demand persists. The Sand Filter has no documented installed run lamps. Use commissioned IN6/IN7 motor-current readings if available, or have the electrician verify contactor behavior.

2. Compare the water-level trend with flow at the normal, safely accessible delivery point. Note pump sound or vibration from a safe position. Confirm the downstream valve lineup and any known restriction or frozen line. If delivery occurs and the monitor alone is wrong, check the matching current switch, its protected sensing feed and monitor input under the appropriate isolation and commissioning procedure.

3. If there is no delivery, record which pump drew current and any motor protector trip visible with covers in place. A qualified person can check the identified protector under isolation. Record any trip before resetting and investigate the cause before restart. If there is no obvious hydraulic cause or the motor remains silent, resume at step 4.

<!-- electrical-tests -->
## 4 · Qualified electrician · Find where motor supply disappears

**VAC, installed parts, expected run interval.** For the called pump, measure across the two named terminals. Expect the site's verified motor line-to-line voltage at each checkpoint.

| Checkpoint | Red and black probes | If voltage is absent |
|---|---|---|
| Contactor input | Contactor1 or 2 **1L1 to 3L2** | Isolate and trace both motor supply legs and protection. |
| Contactor output | Same contactor **2T1 to 4T2** | If input is good, confirm closure. Then isolate and check main contacts and connections. |
| Protector output | Matching MS1 or 2 **T1 (2) to T3 (6)** | If contactor output is good, isolate and check the protector, its trip cause and feed wiring. |

If voltage reaches the protector output, check downstream wiring and the motor. Isolate and separate the cable for manufacturer-approved winding and insulation tests. If needed, measure operating voltage and current at the motor against its nameplate. A running motor without delivery directs the investigation to the pump and hydraulic path. Verify suspicious readings on floating legs before replacing parts.

**Return to service.** Verify sustained automatic run, actual delivery, falling level and Stop shutoff. Check the monitor reports the right pump if commissioned.
