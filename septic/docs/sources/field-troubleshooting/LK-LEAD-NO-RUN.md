## Start at the closed panel

1. Record when the green LEAD lamp came on, which AUTO pump last ran, and whether both blue run lamps went out after a normal dose. Confirm the available pump is in AUTO and the alternator agrees with the available pump selection. If High Water or Low Level is active, address that condition before using this timing sequence.

2. Compare the elapsed time with the repeat timer. It starts with a **{{on_minutes}}-minute dose** in a **{{cycle_minutes}}-minute cycle**. If Stop still supports the request, LEAD can remain on throughout the **{{rest_minutes}}-minute rest** with both blue lamps off, even after the Lead float falls. An active Lag request can change which pumps run.

3. If both blue lamps went out after a dose and the next automatic dose starts on schedule, record a normal rest. If a known new demand never produces a dose or the established next dose is missed, record the timing and resume at step 4. Use a fresh commissioned S1 reading if available. A run lamp or monitor run indication does not establish delivery.

<!-- electrical-tests -->
## 4 · Qualified electrician · Follow the Lead request

- **VAC, timer installed.** With Lead demand present, put the black probe on Time_Delay_Relay socket **7** (neutral), red on **2** (timer supply). Expect nominal 120 VAC in dose and rest. If supply is absent and demand is corroborated, trace the connection from IR3 NO to Time_Delay_Relay 2 under isolation. Leave the Warrick sensing terminals untouched.
- Keep black on **7**, move red to **1** (S1 output). Expect nominal 120 VAC during the initial or scheduled dose and no line voltage in rest. A missed dose with proper supply points to timer settings, timer output or its socket. Isolate, verify ON-first and the ranges, and inspect seating and terminal integrity before using a verified configured spare.
- If S1 is present, check **ARP43S pin 8 (A) or 7 (B)** to its **pin 6 (neutral)** for the selected side in the expected dose. Expect nominal 120 VAC at the called output. If S1 is present and the selected output is absent, compare selector position and supply at **3 to 6** before substituting. If the output is present, keep black on ARP43S **6**. Check that pump's selector **1**, then **3**, in AUTO. Line voltage on 1 only points to the selector. With 3 live, check the selected DPE38 coil across its two coil terminals (drawing M? **2 to 1**), after matching physical terminal markings. Expect nominal 120 VAC when called. Normal voltage without pickup points to the coil or contactor. If a run lamp lights without delivery, investigate its motor and hydraulic path.

**Indications.** If accessible within the work boundary, record the timer's output indication only after matching its legend to the installed unit. The alternator's relay indication helps identify the selection. The S1 and output voltages distinguish timer contact transfer from alternator output.

**Return to service.** Restore the recorded selections and settings. Verify an automatic dose, a subsequent rest with retained demand when water allows, and actual delivery. Confirm the next selected pump when the system cycles normally.
