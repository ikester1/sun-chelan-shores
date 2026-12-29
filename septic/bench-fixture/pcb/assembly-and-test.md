# DAS fixture Rev K.9 • Assembly and test

## 01  Assembly and test plan

**Rev K.9**   Board ____________

> **Danger • Automatic restart**   J1 alone can start the Omnixie. A Pico command, a blown fuse or an automatic cutoff cannot prove the board safe to touch. Keep the booster and DAS physically disconnected through step 08. Never use station wiring.

### Supervised test sequence

**Read sheets 01–04 before soldering.** Prepare the bench copies per [First fixture checklist 02](../docs/first-fixture.md). Follow checklist 01 in order. Record channels on sheet 12. Stop on failure, correct and retest.

| Steps | What to do | When to stop |
| --- | -------------- | --------- |
| 02–04 | Inspect and solder in stages. Check empty pads while accessible. Apply 5 V and check the reference, then fit both ICs and check the small load. | **First power-up ends here.** Neither cutoff has been tested. |
| 05–08 | Test the cutoffs, current limit and relays at low voltage. Use sheet 12. | Pass all before fitting the booster. |
| 09–10 | Guard the booster. Check startup and dummy loads. | Pass before connecting the DAS. |
| 11 | Prove every input at the bench DAS and monitor. | Supervised use only. |

### Before every wiring, probe or trimmer change

- [ ] **Switch off J1 first** from outside the guard. Unplug both supplies, USB, battery, DAS power and any other sources. Prevent reconnection. Leave the discharge path and internal clips in place.
- [ ] **Verify zero.** After high voltage (HV), wait at least one minute. Keep guards closed. Use touch-safe test access to check J7, the module output, supply rails and every conductor to be handled. Prove the DVM on a known source before and after. Wait for zero and recheck for rebound before access.
- [ ] **Stop if uncertain.** A detached booster can retain charge. Keep it covered and have a qualified person discharge and verify it. Never bridge the terminals. Use resistance or diode mode only after proving zero.

### Set up once

Use an insulating surface, eye protection and a reachable mains disconnect. Cut power for heat, odor, smoke, fuse failure, cycling or unexplained readings. Correct and retest.

**Steps 05–07**   Set the OWON VDS1022I and compensated probes to 10×. Its [two channels share ground](https://akizukidenshi.com/goodsaffix/VDS%20Series%20Oscilloscopes%20QUICK_GUIDE%26SPECIFICATIONS_V1.2.6%2820170831%29.pdf#page=14) despite USB isolation. On the board put both ground clips only at TP2. Never bridge RET to earth, DGND or USB ground.

**Steps 09–11**   Remove the OWON and Joulescope. A qualified person reads one battery DVM from outside the guards. Check meter, leads, clips and test access for the full 230 V DC, common mode, environment and transients. Keep protective earth intact. Use DC volts, V and COM jacks, no USB.

See [isolation](https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.333), [meter and lead ratings](https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.334) and [voltage verification](https://www.fluke.com/en-us/learn/blog/electrical/absence-of-voltage-testing). All results are pending.

## 02  Inspect and fit the passive parts

**Unpowered • Component side up • Pico separate**   Keep J8 and J1 at the top. Square wire pads mark pin 1. J5.1 means J5 pin 1. Compare with the [color drawings](output/pdf/das-fixture-color.pdf), [schematic](output/pdf/das-fixture.pdf) and [BOM](BOM.csv).

![KiCad component view of Rev K.9 with the USB port on the left](output/das-fixture-top.png)

- [ ] Check the 150 × 110 mm outline, four mounting holes, antenna opening and all twelve milled slots. Reject missing slots, damaged plating, copper debris or shorts. Dry-fit nylon M3 hardware and check USB clearance. Remove hardware for soldering.
- [ ] **Leave R51 and R52 out until step 03.** Separate 620 Ω from 10 kΩ and 47.5 kΩ from 470 kΩ. Meter each group. Fit low parts first. Keep slots clear. Tack, center, solder both ends and trim. Inspect both sides and tick each row.

| Fit now | Values and checks |
| --------- | --------------------- |
| [ ] R10, R14, R16, R17 | 620 Ω, 470 kΩ, 100 kΩ, 470 kΩ respectively. All four affect timing. |
| [ ] R15, R37, R49, R50 | First three 10 kΩ each. R50 is 243 Ω, 1%. Fit R49 before U11. |
| [ ] R29, R30, R31 | Two 100 kΩ, then 1.82 kΩ, all specified 1% parts. |
| [ ] R59–R70, R71–R82 | Twelve 390 Ω, then twelve 15 kΩ, 2 W. Leave air around the larger bodies. |
| [ ] F1 | 1 A fast axial fuse. Check continuity. Never bridge or upsize it. |

> **Pause before step 03.** Photograph both sides. Review placement and solder joints before continuing. Set aside 1 µF for C11. Bag the 2.2 µF spare separately. Earlier lists can also say K.9.

## 03  Check the power paths before the ICs

**Unpowered • No module, DAS or cables**   Short the meter leads together and note their resistance. Expect that reading across a copper connection. Allow for component tolerance and meter error. Resolve borderline readings before proceeding.

### Check individual paths before installing the ICs

- [ ] With R51 and R52 still out, measure **J7.1 to TP5** through R29 and R30. Expect 198–202 kΩ. Check TP5 to TP2 through R31 for 1.802–1.838 kΩ. Record __________ kΩ and __________ kΩ.
- [ ] Measure R51 and R52 separately for 47.5 kΩ each, 1%, 0.6 W. Fit both. J7.1 to J7.2 should now read about **64.6 kΩ** (64.0–65.2 kΩ rounded). The 95 kΩ discharge chain now parallels the 201.82 kΩ divider. Record __________ kΩ.
- [ ] Before fitting U11 measure pads 4 to 3 for **243 Ω** (240.57–245.43 Ω). Confirm U11 pads 5 and 7 both reach TP1, pads 6 and 8 both reach TP3 and pad 1 reaches TP7. Check U8 pads 1 and 7 to TP7, 2 to TP5, 3 and 6 to TP4. Record R50 __________ Ω.
- [ ] TP2 must reach J1.2, J5.2, J7.2, J4.1 and J6.2. J8.2 must reach U2.3. Check for open circuit from each J8 pad to each J1 pad, TP2 and J7.1. Verify no supply short. A meter finds gross bridges only. Inspect the insulation and slots separately.
- [ ] From J7.1 to each empty relay pad 4 (lower right) check **14.25–15.75 kΩ**. Pad 3 (lower left) must reach only the intended output on sheet 12. This catches a bypassed ballast or swapped channel before fitting a relay.

### Fit the capacitors, diode, reference and input protection

| Location | With J1 at the top and the components facing you |
| ------ | ------------------------ |
| C2, C6, C20, C24 | Fit four 100 nF ceramics, either orientation. Fit C2 before U11. |
| C18 | Fit **1 nF, 50 V** in the C18 holes, either orientation. Leave TP5 free. |
| C11 | Fit 1 µF FG28X5R1H105KRT00. Either orientation. |
| D2 | 1N5819. Band to the left, toward U2 pin 39 (VSYS). |
| C1, C3, C5 | 22 µF, 25 V each. Positive on the left. Negative stripe to the right. |
| U10 | TI LM385BZ-1.2/NOPB. Form leads to 2.54 mm. **Flat toward J1**, curve toward J7. Left to right, RET, REF, unused. |
| Q5 | SUP70101EL-GE3. Tab toward top edge. Left to right, gate to RET, drain and tab to F1, source to TP1. Leave lead shoulders above holes. |

- [ ] Before soldering Q5, use ESD precautions and hold its gate at source with a temporary link on the loose part. In diode mode expect conduction with red on drain and black on source, open reversed. Remove the temporary link before fitting Q5. Check all three paths above and insulate the live tab from hardware. Never test by reversing J1.

> **Leave U8 and U11 out for the first reference test.** Verify [U10 pin numbering](https://www.ti.com/lit/ds/symlink/lm385-1.2-n.pdf#page=1) and [Q5 connections](https://www.vishay.com/docs/77632/sup70101el.pdf) before applying power.

## 04  Establish the 5 V baseline

**J1 only • No Omnixie or DAS**   Use TP2 (RET) as the meter reference through step 07. Follow step 01 before moving any connection. This first test needs no scope or timed load.

### First power with U8 and U11 absent

- [ ] Identify the dedicated floating Phihong 5 V, 2 A adapter for J1. Verify the loose cable reads 4.75–5.25 V. Use insulated clips. Mark polarity, unplug and verify zero. Never rely on wire colors. **No adjustable supply at J1 or J8.** Q5 cannot stop excess voltage.
- [ ] Solder J1.1 positive and J1.2 RET. Restrain the cable. Check J1.1 through F1 to Q5 drain and inspect for bridges. Leave J8 and USB disconnected.
- [ ] Clip black to TP2 and red to TP4. Apply J1. Expect about **1.235 V**. Check TP1 separately for about 5 V. Near 25 °C the [B-grade reference](https://www.ti.com/lit/ds/symlink/lm385-1.2-n.pdf#page=3) specifies 1.223–1.247 V. Resolve measurement uncertainty. If low, high or near 5 V, unplug and check U10, its pin order and R37. Do not fit the ICs until this passes.

### Complete the switching circuit

- [ ] Isolate. Fit U8 LM393P and U11 **MIC2545A-1YN**. Both notches face left, pin 1 lower left. Check all 16 joints and inspect the close gap between C2, R49 and U11. Verify the active-high **-1** part. Fit a 220 Ω, ¼ W or larger temporary load across J5.1 and J5.2 to show whether VIN really switches off.
- [ ] Apply J1 again. Wait at least 2 s. Record the settled readings below. Repeat power cycles with clips repositioned only while isolated. Use 10 MΩ or higher input resistance on TP6.

| Point | Expected with the 220 Ω load | Measured V |
| ------- | ------------------ | ----- |
| TP1 • P5 | Near J1 input. Use 4.75–5.25 V as a bench screen. | |
| TP2 • RET | Floating return for all seven test points | 0 |
| TP3 • VIN | J5.1, within 0.10 V of TP1 at this light load | |
| TP4 • REF | Still about 1.235 V, within the range above | |
| TP5 • VSENSE | Close to 0 V while J7 is open | |
| TP6 • TIMER | Rises toward P5 after startup | |
| TP7 • EN | Near P5. ON requires ≥2.4 V, OFF requires ≤0.8 V. | |

> **End of smoke test.** Cut power. If VIN stays low, pulses or sags, check P5, REF, U11 type and orientation, R50 and EN. A normal reading proves only that the board starts with a light load. Keep the booster and DAS off the bench through step 08.

## 05  Prove the voltage cutoff

**Low voltage only • U8A**   Keep the 220 Ω load on J5. Disconnect J8 and USB. No Omnixie or DAS. Leave the fault pin alone. Wire each setup with all power removed. Never raise J1 to simulate a fault.

### A   Test the actual divider from J7

- [ ] Clip a floating 9 V battery negative to J7.2 and positive through **1 kΩ** to J7.1. Insulate the connections. Apply J1 and measure J7. Isolate. Move the same meter to TP5 and TP2, restore both supplies and measure millivolts. Recheck J7 for battery drift.
- [ ] Divide TP5 in mV by J7 in V. Expect **9.02 mV per volt**, about 80 mV for 8.9 V at J7. The resistor-only range is 8.84–9.20 mV/V. Allow for meter and comparator input errors. Investigate a mismatch. EN and VIN must stay on.
- [ ] Isolate and **remove both battery leads and the 1 kΩ resistor**. Keep J7 empty for B. Never leave this source connected for a booster test.

J7 __________ V      TP5 __________ mV      Ratio __________ mV/V      Battery removed __________

### B   Make U8A switch without generating high voltage

- [ ] Connect the outer ends of a 10 kΩ linear potentiometer to TP1 and TP2. Connect the wiper through a **fixed 2.2 kΩ resistor** to TP5. Start with the wiper at TP2. Use an insulated knob outside the guard. Use the DVM on TP5 for precision and watch TP3 and TP7 on the OWON. Keep R31 installed.
- [ ] Apply J1. With TP5 near zero verify EN high and VIN on. Slowly raise TP5. At **1.15 V** VIN should still be on. At **1.30 V** hold the setting and check TP7 ≤0.8 V and TP3 below 0.10 V after 0.1 s. Confirm borderline readings with the DVM. On separate passes check TP1 and TP4 stay normal and TIMER remains above its restart threshold.
- [ ] Approach the transition again from each side. Record TP5 as VIN cuts out and returns. Both transitions should be close to measured REF. Investigate a difference over 20 mV or unstable operation away from the crossing. Return to zero and confirm VIN returns. Repeat with TP5 set for 1.30 V at normal P5. Cycle J1 and verify no VIN pulse on the scope. Isolate and remove the entire potentiometer circuit.

Trip __________ V      Release __________ V      REF __________ V      VIN while inhibited __________ V

**Estimate the trip** by dividing trip volts by the ratio from A expressed in V/V. For 1.235 V and 0.009018 the inferred rail trip is about **137 V**. Stop if the estimate is ≤130 V or far from 137 V. This checks trip margin only. The comparator can release as soon as the sensed voltage falls.

> **Stop unless both A and B pass.** A failed voltage cutoff can leave a misadjusted booster running above the intended setting. Injection alone bypasses R29 and R30. A correct divider alone cannot prove U8A shuts off U11. Never test by turning up the booster.

## 06  Prove the timer and restart

**Low voltage only • U8B**   Keep J7 empty, TP5 near zero and the 220 Ω load across J5. Only J1 supplies power. No Omnixie, DAS, J8 or USB. Restore the baseline before each test.

### A   Simulate a sustained fault with a switch

- [ ] With power removed verify continuity from **the right lead of R10** to U11 pin 2 (FLAG_N). The left lead goes to TP6. Verify the 620 Ω path. Connect an insulated normally open pushbutton between **R10 right and TP2**. Never drive this pin high, short TP6 directly or ground a pin by counting alone.
- [ ] Apply J1. After 2 s expect TP6 near P5, TP7 ≥2.4 V and TP3 near P5. Hold the button for 1 s. TP6 should approach zero, TP7 ≤0.8 V and TP3 <0.10 V. Keep TP1 and REF steady and TP5 near zero. Release. Check all three return to their starting values within 2 s. Isolate between measurements.

### B   Use two channels at a time

Use TP7 (EN) on channel 2 throughout. Put channel 1 at the point below. Isolate before moving clips. Use ≥10 MΩ on TIMER and FLAG_N. Repeat only a clean, repeatable event. Measure each interval on a single trace.

| Channel 1 | Check against EN on channel 2 |
| ------ | ----------------------- |
| TP1 • P5 | Cold start with TP6 near zero. Trigger on rising P5 at 50 ms/div. Check the delay and look for an early EN pulse. |
| TP6 • TIMER | Repeat cold start. Expect EN high near 1.47 V rising. After 2 s, press the button. Expect EN low near 0.45 V falling. |
| TP3 • VIN | Check VIN rises only after EN and decays after cutoff as C3 discharges. |
| R10 right • FLAG_N | After 2 s, capture a sustained press at 0.5 ms/div. Time from the stable falling edge to EN low. Capture release after a 1 s hold at 50 ms/div. |

- [ ] Isolate. Remove the switch leads. For odd timings check probe loading, bounce, R10, R14, R16, R17 and C11. Stop if results vary or need more channels to explain.

| Measure on the scope | Nominal | Actual |
| ------------------ | ----- | ------ |
| Cold P5 rise to EN high | 191 ms | |
| Sustained flag to EN low after full charge | 1.51 ms | |
| Release after a long hold to EN high | 191 ms | |

> **Keep the Omnixie disconnected.** A faulty timer can leave U11 carrying an overload. The switch has its own [current limit and thermal shutdown](https://ww1.microchip.com/downloads/aemDocuments/documents/OTH/ProductDocuments/DataSheets/mic2545a.pdf#page=13). Pressing the button proves neither the limit nor the real fault signal. Continue to step 07.

## 07  Verify U11 under a real load

**J1 only • Load J5, never J7**   Remove the button, injection leads and 220 Ω resistor. No booster or DAS. Check TP5 near zero. Use short leads. Follow step 01 before each change.

### Check the pulse source away from the board

- [ ] Use the stand-alone 5 V setup on equipment list 04. Prove a single fast step to about 1.5 A for **20 ms**, then **0.4 s**. Each must end even with the trigger held and stay off until rearmed. Check effective resistance including leads and switch. Reset to 20 ms. No hand timing, shorts or meter current jack.

### Start below the limit

- [ ] Connect 10 Ω, ≥5 W across J5. Apply J1 for a few seconds. Expect about 0.5 A. Check steady P5, VIN close to P5, EN high and no sustained flag. Capture startup. Isolate, cool and remove the resistor.
- [ ] Fit the tested 3.30 Ω pulsed load across J5. Use a cutoff independent of the fixture and computer. If using the JS110, connect J5 to IN and load to OUT for a continuous record of voltage and current. Leave its digital pins unused. Keep the booster physically absent.

### Verify cutoff before testing automatic retry

The OWON holds 5,000 samples. At 1 MS/s that covers only 5 ms. Use a fast record for each edge pair and a slower one for the whole sequence. Use pretrigger. Wait 2 s unloaded before each single pulse. Both grounds go to TP2.

- [ ] **One 20 ms pulse • TP1 and TP3.** Trigger on falling VIN at ≥1 MS/s. P5 must stay at 4.75–5.25 V including ringing. VIN must limit and fall near zero well before the pulse ends. Confirm stable recovery after the delay on the Joulescope or a slower repeat after clean cutoff.
- [ ] **Measure the limit.** Divide the flat VIN after C3 initially discharges and before cutoff by the measured load resistance including leads and switch. At 5 V input and 1–4 V output the [MIC2545A](https://ww1.microchip.com/downloads/aemDocuments/documents/OTH/ProductDocuments/DataSheets/mic2545a.pdf#page=4) with 243 Ω ±1% predicts **0.750–1.147 A**. Expect about 3.12 V at 0.947 A into 3.30 Ω. A spike, foldback or supply collapse cannot establish the limit.
- [ ] **20 ms again only after a clean cutoff and recovery • R10 right and TP7.** At ≥1 MS/s, trigger on falling FLAG_N. Confirm it falls before EN switches off, then releases. Expect about 1.51 ms to cutoff from full charge. Check TP6 against TP7 if timing differs.
- [ ] **One 0.4 s pulse only after both short tests pass.** Watch FLAG_N and EN at 50 ms/div. Check release, automatic retry against the load and stable recovery. Expect about 146 ms to retry and as little as 0.745 ms to cut off again. Check VIN drops between attempts. Verify TIMER recharge against EN on a clean repeat. Isolate and remove the load.

Load ______ Ω    Plateau ______ V    Limit ______ A    Flag to OFF ______ ms    Retry ______ ms

> **Stop on failure or doubt.** Never extend a pulse to resolve a missing or unclear trace. Borrow more capture channels or an isolated current probe if needed. Do not bypass U11 or change C11. F1 may stay intact.

## 08  Exercise all twelve relays at low voltage

**J1 unplugged • No Omnixie or DAS**   Isolate per step 01. Use the map on sheet 12.

- [ ] Fit U3 and U4 (ULN2003AN) notches left. Fit K1–K12 (AQY284EH) across the slots, **pin 1 upper right**. Inspect pins 3 and 4 for bridges. Fit U2 (tested Pico 2 WH) last, USB left, GP0 lower left, antenna over the opening. Check both rows and clear slots of debris.
- [ ] Verify isolated 5 V, ≥1 A charger polarity and 4.75–5.25 V. Unplug and prove zero. Wire J8.1 positive, J8.2 DGND. Solder IN0–11 per sheet 12 and COM to J4.1. Leave J6.2 unused. Restrain both ends. Repeat step 03 isolation checks. J8 alone should give 4.75–5.25 V at J8 and slightly less at U2.39 relative to J8.2. Check inrush during qualification. With USB alone ISO5 and emitters must stay off.

### Use a temporary, supervised command

Use the bare Pico checklist first. With no startup program, paste into the logic-side USB console (Ctrl-E, paste, Ctrl-D). Keep J1 unplugged. Repeat after a reset. Never save this as a startup program or use the old ARM prototype.

```python
from machine import Pin
from time import sleep
pins = [Pin(n, Pin.OUT, value=0) for n in range(12)]

def show(*masks, seconds=5):
    # Hold each pattern in turn, then clear all channels.
    try:
        for mask in masks:
            for n, pin in enumerate(pins):
                pin.value((mask >> n) & 1)
            sleep(seconds)
    finally:
        for pin in pins:
            pin.off()

def check(n):
    # Test the selected output alone, then with only the other eleven on.
    show(1 << n, 0xFFF ^ (1 << n))
```

- [ ] Isolate. Fit the guarded bank at the harness end. Connect one **150 kΩ, 1 W, ≥350 V DC** resistor per output to J4.1. Add the 9 V battery through 1 kΩ as in step 05A. Use J8 and USB. Measure output 0 and run `check(0)`. Expect about 91% of measured J7 for 5 s, then near zero with the other eleven on and at rest. Repeat for 1–11. Isolate before moving clips.
- [ ] With the floating meter fixed across one 390 Ω resistor, run its solo pattern and `show(0xFFF, seconds=30)` for all twelve. After warmup, divide volts by measured ohms and multiply by 1000. Require **5–10 mA** per LED in both tests. Repeat for each row on sheet 12. Isolate between moves. Check J8 under load and watch for unintended pulses during reset and USB handoff.

> **Before fitting the booster**, isolate. Remove battery, bank, loads, test leads and jumpers. Verify steps 02–08 passed. Recheck the 220 Ω baseline and both cutoffs on the finished board. Repeat step 07 if work affected U11 or timing. Remove all temporary feeds and probes.

## 09  Connect and set the Omnixie

**DAS physically absent • First hazardous voltage**   Continue only after the low-voltage checks pass. Have a qualified person perform the HV tests. Maintain guarded measurement access at both the module and J7. Never make or break a lead under power.

### Wire with every source removed and zero verified

- [ ] Mount the board on four nylon M3 supports inside the vented insulating enclosure. Fit barriers and terminal guards. Check the [NCH6300HV manual](https://docs.omnixie.com/nch6300hv.html), labels and polarity. Mount the booster separately on nylon standoffs.
- [ ] Solder the J5 and J7 pairs to the board per the table below. Use short insulated 22 AWG stranded leads rated ≥300 V. Clear the antenna, isolation boundary, slots and hot parts. Sleeve, restrain and tug-test. Keep the module ends insulated and disconnected for the J5 test.
- [ ] Before landing any wire at the module, check the free J5 cable end with 220 Ω across its insulated terminals and J1 alone. Confirm about +5 V on the intended VIN conductor and near zero during step 05B inhibition. Isolate. Remove the load and all injection leads.
- [ ] With the module discharged, turn gently clockwise to minimum. Never force the stop. Connect both pairs. Check for swaps, shorts and open returns. Verify J7 reaches the divider and discharge chain.

| Board | At the booster | Critical check |
| ------ | -------- | --------------- |
| J5.1 • VIN | VIN and SHDN | Link SHDN to VIN at the module. Both must switch with TP3. Never feed from TP1. |
| J5.2 • RET | Input ground | Check against TP2. |
| J7.1 • HV+ | Positive HV output | This unballasted lead can reach the full output. |
| J7.2 • RET | Output return | Keep RET isolated from DGND and protective earth. |

### Set the output with the DVM

- [ ] Leave J8 and USB unplugged. With power removed, connect the rated DVM across J7, red to J7.1 and black to J7.2. Guard the underside, booster, trimmer, cables and outputs. Close guards. Apply J1 from outside.
- [ ] Expect a stable reading near the low end of the range. Cut J1 for cycling, instability, heating or a reading above 130 V. Leave the guard closed. Follow step 01 before any change.
- [ ] With all power removed and zero verified, increase in small counterclockwise steps. Close guards before each start. Aim for **125 V DC**. Repeat a cold start and confirm the setting holds. Never turn up the booster to test the cutoff.

First J7 ________ V    Final J7 ________ V    Cold restart ________ V    Discharge verified ________

> **Stop on doubt.** A DVM shows steady voltage and can miss brief spikes. The 130 V stop applies to observed readings. For unexplained behavior, isolate first. Use rated isolated or differential measurements only for troubleshooting. Never bypass protection.

## 10  Test the outputs on dummy loads

**Guarded Omnixie • DAS still disconnected**   Isolate and prove zero per step 01. Refit the tested bank of twelve 150 kΩ resistors to the **far end** of the output harness. One resistor per input to J4.1 COM. No battery or other test feed. Keep J6.2 insulated.

### Use one DVM in separate runs

- [ ] **Before every move** isolate and prove zero per step 01. Secure the DVM clips while deenergized. Restore J8 and the temporary USB commands from step 08. Check commands low, close guards and apply J1 last. Keep the bank connected for all readings.
- [ ] **J7.1 to J7.2.** Check the settled voltage with all outputs off, then run `show(0xFFF, seconds=30)` for all twelve and check again. Expect about **125 V DC** before, during and after the load. In a separate guarded cold start, select all twelve with the timed command just before applying J1. Confirm recovery to 125 V and clear the pattern.
- [ ] **J5.1 to J5.2.** Repeat the all-on test. Stop if the steady input falls below the booster’s 3.7 V minimum.
- [ ] **Each output to J4.1 COM.** Run `check(n)` for the selected output. Expect about **114 V** when selected alone and near zero with the other eleven on and at rest. Repeat the all-on pattern. Record warm OFF and all-on voltages on sheet 12. Check all twelve.

A 150 kΩ load and 15 kΩ ballast give about 91% of J7 voltage. Stop for an unexplained difference, cycling, unstable readings, J7 above 130 V or signs of overheating. Keep guards closed and watch for odor, smoke or discoloration. Never check heat by touch. This test leaves temperature limits, brief spikes and inrush unverified.

### Shut down and decide

- [ ] With the meter back on J7, clear commands and cut J1. Keep the harness intact. Follow step 01 and verify both J7 and the module discharge and stay at zero. R51 and R52 drain the module only while connected.
- [ ] **Before connecting the DAS**, require stable J7 readings, correct output levels and channel selection, default commands low, no unexpected retries or signs of overheating, and verified discharge. Stop and investigate any uncertainty before continuing.

J7 off-load ______ V    All on ______ V    After release ______ V    Loaded VIN ______ V

Cold start __________    Heating check __________    J7 and booster at zero __________

> **Separate fault qualification remains open.** A single downstream short can heat one 15 kΩ resistor at about 1.04 W without tripping U11. Normal loads do not establish 30-second or grouped fault survival. Use a separately reviewed, bounded dummy-load thermal test before claiming that tolerance. Never short J7, the booster or a DAS input.

## 11  Connect the bench DAS last

**All power removed and zero verified**   Remove the bank. Use the isolated [ICP DAS M-7058D-16-G CR](https://www.icpdas.com/web/product/download/io_and_unit/rs-485/document/data_sheet/M-7058%28D%29-16_M-7059%28D%29-16_en.pdf#page=2) on the bench. Keep all field wiring disconnected. Use only bench recipients. Leave monitoring stopped throughout the test patterns.

### Check the harness before plugging it in

- [ ] Trace every lead to the far end against sheet 12. Confirm the DAS model and terminal legends. Verify no adjacent shorts, loose strands or connection to the supply, chassis or RS-485. Recheck isolation with instrument leads and the monitor connection included. Check the DAS supply separately.
- [ ] Connect **J4.1 COM to IN.COM1** for IN0–IN11. Insulate J6.2, a duplicate RET. Leave IN.COM2, IN12–IN15 and digital outputs unused. Keep RET off DO.GND, the DAS power negative and logic DGND. Never apply HV to power, communication or Pico terminals.
- [ ] Connect each numbered lead to the matching IN terminal. The DAS uses its own correctly polarized 10–30 V DC supply at +Vs and GND. Never use that supply at J1 or J8. Guard both ends. With power removed, connect the rated DVM between the selected input and IN.COM1.

### Verify the physical readings before interpreting station behavior

- [ ] Power the DAS first. Verify RS-485 per the [router bench sequence](../../docs/engineering/hardware-bring-up.md#icr-3241w-bench-sequence). Use **one master at a time**. Confirm fresh zero bits. Power J8 and the Pico with commands low. Close guards. Apply J1 last. Confirm all inputs stay off.
- [ ] **Follow step 01 before each meter move.** Run `show(1 << n)` for n from 0 to 11. Allow a poll and a settled reading. Only that input, LED and bit should rise. Check release. Run `show(0xFFF, seconds=30)` for all on. Record warm readings on sheet 12. Expect about 114 V on and near zero off. Require **≥100 V DC ON and ≤30 V DC OFF**.
- [ ] In a separate run check J7 stays near 125 V DC with all inputs off and all on. Stop for instability, readings above 130 V or unexplained deviations.
- [ ] Stop any separate reader. With the assigned station and verified port in the release, use the [offline reader](../../core/panel_input_reader.py) on the router. Run `/opt/septic_monitor/etc/run -m core.panel_input_reader` for one fresh sample per held state. Require a successful read and the right signals on assertion and release. Lakeside uses IN0–8, Sand Filter IN0–10. Mark unused monitor cells N/A. They must change no assigned reading.
- [ ] Lakeside only, run `show(0x140, 0x141, 0x140, seconds=10)`. Expect IN6 and IN8, then add IN0, remove IN0 and finally clear all. Allow longer for slow polling. IN9 remains unassigned.

### End the run

Clear commands and confirm zero bits. Cut J1 first. Isolate and prove zero per step 01. Record faults and retests. Follow the [supervised K.9 image instructions](../docs/experiments.md#supervised-k9-image) for USB installation. Reconnect while isolated. Restore guarded operation with J1 last. Verify standby on list 01 before starting the monitor.

> **Keep the bench supervised.** These checks cover the test fixture. They do not establish deployment readiness, station behavior or survival under arbitrary wiring faults.

## 12  Channel worksheet

**Board** ____________   **Step 08**   Record solo and all-on current in mA.

GP0 commands IN0 and so on. Tick the last column only after the right output turns on alone and clears. The 390 Ω and 15 kΩ columns identify the LED resistor and output ballast.

| GP / IN | Relay | 390 Ω | 15 kΩ | Output | Solo mA | All mA | 9 V test |
| ---- | --- | ----- | ----- | ---- | ---- | ---- | ---- |
| 0 | K1 | R59 | R71 | J4.2 | | | |
| 1 | K2 | R60 | R72 | J4.3 | | | |
| 2 | K3 | R61 | R73 | J4.4 | | | |
| 3 | K4 | R62 | R74 | J3.1 | | | |
| 4 | K5 | R63 | R75 | J3.2 | | | |
| 5 | K6 | R64 | R76 | J3.3 | | | |
| 6 | K7 | R65 | R77 | J3.4 | | | |
| 7 | K8 | R66 | R78 | J2.1 | | | |
| 8 | K9 | R67 | R79 | J2.2 | | | |
| 9 | K10 | R68 | R80 | J2.3 | | | |
| 10 | K11 | R69 | R81 | J2.4 | | | |
| 11 | K12 | R70 | R82 | J6.1 | | | |

### Warm readings in volts • Steps 10 and 11

Measure OFF and all-on to J4.1 COM. Tick the last two columns for correct single-channel response and release.

| Input | Bank OFF | Bank ON | DAS OFF | DAS ON | LED / bit | Monitor |
| --- | ----- | ----- | ----- | ----- | ----- | ---- |
| IN0 | | | | | | |
| IN1 | | | | | | |
| IN2 | | | | | | |
| IN3 | | | | | | |
| IN4 | | | | | | |
| IN5 | | | | | | |
| IN6 | | | | | | |
| IN7 | | | | | | |
| IN8 | | | | | | |
| IN9 | | | | | | |
| IN10 | | | | | | |
| IN11 | | | | | | |

**Exceptions and retests** __________________________________________________________________
