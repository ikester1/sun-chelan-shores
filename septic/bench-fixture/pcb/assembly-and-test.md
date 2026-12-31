# DAS fixture Rev K.9 • Assembly and test

## 1  Fixture assembly and test

**If a reading is wrong or unclear, stop and switch off.** Follow the isolation steps below. For troubleshooting, give the page, test point or channel, and what you saw.

> **J1 can start the booster automatically.** Keep the booster and DAS physically disconnected through page 14. Use only on an isolated bench. Keep station wiring disconnected.

### Where to start

| Pages | Work | Before continuing |
| ----- | ------------- | ---------------- |
| 2–3 | Check parts and tools. | Set out the resistors on page 3. |
| 4–6 | Assemble and check 5 V. | Check empty pads before fitting ICs. |
| 7–8 | Check both shutdown paths. | Leave the 220 Ω load on J5. |
| 9 | Check overload shutdown and recovery. | Use the DVM before fitting the Pico. |
| 10–14 | Install Bench Test, fit the Pico and test each relay. | Test IN0 through IN11. |
| 15–16 | Set the booster. Test the outputs. | Qualified personnel only. |
| 17–18 | Check the DAS and monitor. | Verify standby before starting the monitor. |

Read pages 1–6 before soldering. The channel map is on page 12. The full-size board drawings are on pages 19–20.

### Before moving any wire, clip or trimmer

1. **Switch off J1 first** from outside the guard. Unplug J1, J8, USB, DAS power and any other source. Prevent reconnection. Leave internal clips and discharge paths intact.
2. **After high voltage**, keep guards closed. Wait at least one minute. Use touch-safe test points to check J7, the booster output, supply rails and every conductor you will handle.
3. **Verify zero before access.** Prove the meter on a known source before and after checking. Recheck for returning voltage. A detached booster can retain charge. Keep it covered and have a qualified person discharge it. Never bridge its terminals.

### At the bench

Use eye protection, an insulating surface and a reachable disconnect. Cut power for heat, odor, smoke, unexpected cycling, fuse failure or unexpected readings.

**Pages 15–17**   For high voltage use one rated battery DVM outside the guards. Use DC volts and the V and COM jacks. Keep protective earth intact.

See [isolation](https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.333), [meter ratings](https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.334) and [voltage verification](https://www.fluke.com/en-us/learn/blog/electrical/absence-of-voltage-testing).

## 2  Parts for the first fixture

Check the [parts list](BOM.csv). Print one-sided at 100% on Letter paper. Verify the 100 mm scales on pages 19–20.

### Parts for one board

- **Board** • Check slots, antenna opening and mounting holes against page 19.
- **DigiKey** • Check the [order list](DigiKey-order-candidate.csv). It covers 60 fitted parts, the J1 adapter and one spare capacitor.
- **C11** · Set out the 1 µF part for assembly. Bag the 2.2 µF spare separately.
- **Omnixie** · Locate the NCH6300HV booster and its terminals. Keep it separate through page 14.

### Supply these seven board parts from stock

| Quantity | Part | Board locations |
| ---- | ----------- | ------------ |
| 1 | 1N5819 diode, axial | D2 |
| 3 | 10 kΩ, ¼ W, 1% | R15, R37, R49 |
| 2 | 470 kΩ, ¼ W, 1% | R14, R17 |
| 1 | 100 kΩ, ¼ W, 1% | R16 |

- Check markings, ratings, counts and measured values. Reserve the two DigiKey 100 kΩ parts for R29 and R30.

### Wiring and enclosure

- One Micro USB **data** cable for the Pico. One separate isolated 5 V DC charger rated at least 1 A with a suitable lead for J8. The J1 adapter serves the booster.
- Insulated 22 AWG stranded wire rated at least 300 V for the booster leads and DAS harness. Allow for two booster pairs, the SHDN link, twelve labeled inputs and one common. Include sleeving, terminations, strain relief and insulated protection for unused connections.
- Vented insulating enclosure, barriers and terminal guards. Allow for a 150 × 110 mm board, four compact nylon M3 mounting sets, separate insulated booster supports, wire clearance, airflow, antenna space and USB access. Dry-fit before choosing final dimensions.

## 3  What to bring to the bench

### For assembly and low-voltage checks

- Soldering and ESD tools, magnifier, cutters, wire stripper, insulated jumpers and secure clips.
- Battery DVM with DC volts, millivolts, resistance and diode ranges. Use ≥10 MΩ input resistance for DC volts. Disconnect charging and data cables.
- Computer and Micro USB data cable for installation. iPad on the same private Wi-Fi for testing.

### Loose resistors from your assortment

Measure each loose resistor before use. Use ¼ W or larger. Keep fitted board parts in place.

| Value | Expected range | Where to use it |
| ----- | ------- | ------------------ |
| 220 Ω | 209–231 Ω | J5 load on pages 6–9 and 15 |
| 3 × 10 Ω, 1% | About 10 Ω each | Temporary 3.33 Ω load on pages 8–9 |
| 1 kΩ | 950–1,050 Ω | 5 V feed on pages 7 and 14 |
| 4.7 kΩ | 4.6–4.8 kΩ | Voltage cutoff on pages 7 and 15 |
| 10 kΩ | 9.5–10.5 kΩ | Below-trip check on page 7, then one harness wire at a time on page 14 |

- **Page 9** • Set out a nonflammable insulating surface, a protective shield and eye protection. Keep the power switch within reach.

### Before connecting the booster

- **Pages 15–17** • A qualified person verifies the DVM, clips, leads and guarded test access for [230 V DC](https://docs.omnixie.com/assets/products/nch6300hv/nch6300hv_datasheet_en_v1.0-final.pdf#page=2), common mode, environment and transients. Provide a known voltage source for meter checks.
- **Page 16** • Arrange a guarded twelve-channel 150 kΩ load bank. See page 16 for ratings. Keep the loose test resistors away from high voltage.
- **Page 17** • Bench [ICP DAS M-7058D-16-G CR](https://www.icpdas.com/en/product/M-7058D-16-G), separate 10–30 V DC supply, RS-485 cable, router access and monitor.

> **Stop before connecting the booster** until the protection tests pass and the guarded equipment is ready.

## 4  Inspect and fit the passive parts

**Unpowered • Component side up • Pico separate**   Keep J8 and J1 at the top. Square wire pads mark pin 1. J5.1 means J5 pin 1. Compare with the drawings on pages 19–20, [schematic](output/pdf/das-fixture.pdf) and [BOM](BOM.csv).

![KiCad component view of Rev K.9 with the USB port on the left](output/das-fixture-top.png)

1. Check 150 × 110 mm outline, four holes, antenna opening and twelve slots. Reject damaged plating, debris, missing slots or shorts. Check USB clearance and dry-fit nylon supports. Remove hardware.
2. **Leave R51 and R52 out until page 5.** Meter each group. Fit low parts first. Center, solder and trim. Keep slots clear. Inspect both sides.

| Fit now | Values and checks |
| --------- | --------------------- |
| R10, R14, R16, R17 | 620 Ω, 470 kΩ, 100 kΩ, 470 kΩ respectively. All four affect timing. |
| R15, R37, R49, R50 | First three 10 kΩ each. R50 is 243 Ω, 1%. Fit R49 before U11. |
| R29, R30, R31 | Two 100 kΩ, then 1.82 kΩ, all specified 1% parts. |
| R59–R70, R71–R82 | Twelve 390 Ω, then twelve 15 kΩ, 2 W. Leave air around the larger bodies. |
| F1 | 1 A fast axial fuse. Check continuity. Never bridge or upsize it. |

> **Pause before page 5.** Inspect both sides for misplaced parts and poor solder joints. Set aside 1 µF for C11. Bag the 2.2 µF spare separately.

## 5  Check the power paths before the ICs

**Unpowered • No module, DAS or cables**   Short the meter leads together and check the resistance. Expect the same reading across a copper connection. Allow for component tolerance and meter error. Resolve borderline readings before proceeding.

### Check individual paths before installing the ICs

1. With R51 and R52 still out, measure **J7.1 to TP5** through R29 and R30. Expect 198–202 kΩ. Check TP5 to TP2 through R31 for 1.802–1.838 kΩ.
2. Measure R51 and R52 separately for 47.5 kΩ each, 1%, 0.6 W. Fit both. J7.1 to J7.2 should now read about **64.6 kΩ** (64.0–65.2 kΩ rounded). The 95 kΩ discharge chain now parallels the 201.82 kΩ divider.
3. Before fitting U11 measure pads 4 to 3 for **243 Ω** (240.57–245.43 Ω). Confirm U11 pads 5 and 7 both reach TP1, pads 6 and 8 both reach TP3 and pad 1 reaches TP7. Check U8 pads 1 and 7 to TP7, 2 to TP5, 3 and 6 to TP4.
4. TP2 must reach J1.2, J5.2, J7.2, J4.1 and J6.2. J8.2 must reach U2.3. Check for open circuit from each J8 pad to each J1 pad, TP2 and J7.1. Verify no supply short. A meter finds gross bridges only. Inspect the insulation and slots separately.
5. From J7.1 to each empty relay pad 4 (lower right) check **14.25–15.75 kΩ**. Pad 3 (lower left) must reach only the pad shown for that relay on page 12. This catches a bypassed ballast or swapped channel before fitting a relay.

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

1. Before soldering Q5, use ESD precautions and hold its gate at source with a temporary link on the loose part. In diode mode expect conduction with red on drain and black on source, open reversed. Remove the temporary link before fitting Q5. Check all three paths above and insulate the live tab from hardware. Never test by reversing J1.

> **Leave U8 and U11 out for the first reference test.** Verify [U10 pin numbering](https://www.ti.com/lit/ds/symlink/lm385-1.2-n.pdf#page=1) and [Q5 connections](https://www.vishay.com/docs/77632/sup70101el.pdf) before applying power.

## 6  Establish the 5 V baseline

**J1 only • No Omnixie or DAS**   Leave J8, USB and J7 disconnected. Follow page 1 before moving clips. Set the DVM to **DC volts**. For TP6, confirm the DVM manual specifies at least **10 MΩ input resistance** on this range.

### A   First two board readings • Leave U8 and U11 out

1. Use the floating Phihong 5 V, 2 A adapter. Check the loose cable with insulated clips for 4.75–5.25 V. Mark polarity. Unplug and verify zero. Never rely on wire colors. No adjustable supply at J1 or J8. Q5 cannot stop excess voltage.
2. Solder J1.1 (+) and J1.2 (RET). Restrain cable. Check J1.1 via F1 to Q5 drain and look for bridges.
3. Clip **black to TP2** and **red to TP4**. Plug in J1. Expect about 1.235 V. The [B-grade reference](https://www.ti.com/lit/ds/symlink/lm385-1.2-n.pdf#page=3) specifies 1.223–1.247 V near 25 °C. Unplug J1 and verify zero.
4. Move red to **TP1**. Plug in J1. Expect 4.75–5.25 V. Unplug J1 and verify zero. Stop if either reading is suspect. For TP4, check U10, its pin order and R37.

### B   With power off, fit both ICs and the test load

1. Check the U11 marking for **MIC2545A-1YN**. Do not use the -2 version.
2. Fit U8 LM393P and U11. Notches left, pin 1 lower left. Inspect 16 joints and C2–R49–U11 gap.
3. Fit **220 Ω, ¼ W or larger** across J5.1 and J5.2. Leave it in place until page 9, section B.

### C   Six new readings • Both ICs and the 220 Ω resistor installed

**Black (COM) stays on TP2.** Repeat for each row.

1. With J1 unplugged and zero verified, clip red (V) to the point in the first column.
2. **Plug in J1. Wait at least 2 seconds.** Compare the steady reading with the table.
3. **Unplug J1 and verify zero** before moving red. Do this after the last reading too.

| Red clip | Expected DC voltage relative to TP2 |
| ------- | ------------------------- |
| TP1 • P5 | Near J1 input, 4.75–5.25 V |
| TP3 • VIN | Within 0.10 V of TP1 |
| TP4 • REF | About 1.235 V, within the range in A |
| TP5 • VSENSE | Close to 0 V with J7 open |
| TP6 • TIMER | Rises toward the TP1 voltage after startup |
| TP7 • EN | Near TP1. ON ≥2.4 V, OFF ≤0.8 V. |

> **Stop if any reading fails.** If VIN stays low, pulses or sags, check P5, REF, U11 type and orientation, R50 and EN. This checks light-load startup.

## 7  Check the voltage cutoff at 5 V

**5 V adapter at J1 • Booster and DAS physically absent**   Keep 220 Ω across J5. Leave J8 and USB unplugged. Black DVM lead on TP2. Use the V jack for red.

### For each reading

1. Unplug J1 and verify zero before fitting a resistor, moving red or changing ranges.
2. Fit the connection shown. Clip red to one test point. Power J1, wait 2 seconds and compare the steady reading with the expected value.
3. Unplug J1 and verify zero. Repeat for the next point.

### A   Check the divider

1. Connect **TP1 through 1 kΩ to J7.1**. Use insulated leads. J7.2 already connects to TP2.
2. Read J7.1 in DC volts, then TP5 in DC millivolts on a second run.

| Red clip | Expected |
| ------ | -------------------- |
| J7.1 | Just below TP1, about 4.92 V for a 5 V supply |
| TP5 | About 9.02 mV per volt at J7.1, about 44 mV at 4.92 V |

Divide TP5 in mV by J7.1 in V. Expect 8.84–9.20 mV/V. If outside this range, stop and check the resistors and meter accuracy.

3. **Remove the entire 1 kΩ feed.** Leave J7 empty.

### B   Make the cutoff switch

Connect one resistor at a time between **TP1 and TP5**. Keep R31 fitted. Use DC volts. Check TP5, TP7 and TP3 on separate runs.

| TP1 to TP5 | TP5 sense | TP7 enable | TP3 output |
| --------- | ------- | ------- | --------- |
| 10 kΩ | About 0.77 V | ≥2.4 V | Within 0.10 V of TP1 |
| 4.7 kΩ | About 1.39 V | ≤0.8 V | Below 0.10 V |
| Remove resistor | Near zero | ≥2.4 V | Within 0.10 V of TP1 |

1. Check that TP5 is below the 1.235 V reference with 10 kΩ and above it with 4.7 kΩ. Remove all temporary leads except the J5 load.

> **Stop if TP3 fails to turn off or recover.** Never raise the booster voltage to test the cutoff.

## 8  Check the fault shutdown at 5 V

**J1 only • Booster and DAS physically absent**   Keep 220 Ω across J5. Leave J7, J8 and USB unplugged.

### A   Identify the fault signal

1. Unplug J1 and verify zero. Face the component side with J1 at the top.
2. Locate R10. Verify continuity from its **right lead** to U11 pin 2 (FLAG_N) and from its left lead to TP6. Check for about 620 Ω across R10.
3. Return the meter to DC volts. Keep black on TP2.

### B   Check shutdown and recovery

Unplug J1 and verify zero before each clip or jumper change. Wait 2 seconds after each power-up.

1. **Normal** • Leave the jumper out. Clip red to TP3. Apply J1. Expect about 5 V. Unplug J1 and verify zero.
2. **Fault** • Connect **R10 right to TP2**. With red on TP3, reapply J1. Expect less than 0.10 V. Unplug J1 and verify zero. Keep the jumper fitted and repeat for TP6 and TP7.
3. **Recovery** • Unplug J1, verify zero and remove the jumper. Repeat the readings for TP3, TP6 and TP7 with a fresh start each time.

| Red clip | Fault jumper fitted | After jumper removal |
| ------- | ------------- | ----------------- |
| TP3 • VIN | Below 0.10 V | Within 0.10 V of TP1 |
| TP6 • TIMER | Near zero | Near TP1 |
| TP7 • EN | ≤0.8 V | ≥2.4 V |

4. Unplug J1 and verify zero. Remove the meter clips. Keep 220 Ω across J5.

> **Ground only FLAG_N at R10.** Never ground TP6 or drive FLAG_N high. Page 9 checks a real overload.

### C   Make the brief overload for page 9

Connect **three 10 Ω, ¼ W resistors in parallel**. Solder all left ends to one short 22 AWG lead and all right ends to the other. Leave air between the bodies.

1. Measure across the leads. Subtract meter lead resistance. Expect **3.33 Ω**. Set aside for page 9.

> **Use this load only at J5 on page 9.** A failed cutoff can burn the resistors. Keep them clear of wires and flammable material. Never connect them directly to the 5 V adapter.

## 9  Check overload shutdown with the DVM

**J1 only • Pico, booster and DAS separate**   Use the fixed 5 V adapter. Leave J7, J8 and USB unplugged. Check that the page 8 jumper is out. Use DC volts, red in V and black in COM. Select a fixed range covering 5 V if available.

> **Before moving clips or changing loads**, unplug J1 and verify zero. Wear eye protection. Place the three resistors behind a shield on a nonflammable surface. Be ready to cut power. Cut power immediately for heat, odor, smoke or an unexpected reading.

### A   Check normal operation

1. Keep **220 Ω** across J5.1 and J5.2. Measure across U11 with **red on TP1 and black on TP3**.
2. Apply J1. A brief 5 V reading at startup is normal. After 2 seconds expect **less than 0.10 V**. Unplug J1 and verify zero.

### B   Check shutdown under load

1. Replace the 220 Ω resistor with the **3.33 Ω** load from page 8. Keep red on TP1 and black on TP3.
2. Apply J1 for **one second at most**. Look for **nearly 5 V** through the end of that second. Switch off and unplug J1.

> **Stop if the reading is unclear.** Ignore the initial flash of 5 V. Never extend the test to wait for the meter. A failed cutoff can burn the resistors.

### C   Look for signs of automatic retry

1. Proceed only if B passed. Verify zero. Let the load cool. Remove it and check for about 3.33 Ω. Stop if damaged or the resistance has changed. Refit it across J5.
2. Return to **DC volts**. Clip **red to TP6 and black to TP2**. Apply J1 for **one second at most**, then switch off. Expect roughly **1 V**, possibly fluctuating, as the timer charges and discharges.

### D   Confirm recovery

1. Unplug J1 and verify zero. Remove the overload and refit **220 Ω**. Clip **red to TP3 and black to TP2**. Apply J1 for 2 seconds. Expect about **5 V**.
2. Unplug J1, verify zero and remove the load and leads. Continue on page 10 only if all four checks agree.

The TP6 reading suggests repeated restart attempts. Exact current and timing require waveform measurements.

## 10  Prepare the Pico at the computer

**USB alone • Before fitting the Pico**   Leave the fixture board and both supplies disconnected. Use a Micro USB data cable. Installing software stops any running experiment. Save any history you need first.

### A   Choose your starting point

- **Working fixture with outputs disconnected** • Go to page 11.
- **New Pico** • In a WSL terminal open the project's septic directory. Run `bench-fixture/tools/setup_usb.sh` once to prepare the kit. Hold BOOTSEL while connecting USB. Release it and copy `RPI_PICO2_W-20260824-v1.29.0.uf2` from bench-fixture/.venv/ to the Pico drive. Wait for it to restart. Unplug it.

### B   Identify the USB port for any installation

In the septic directory use the commands below. Run `mpremote devs` before and after plugging in the Pico. Replace COM5 throughout this guide with the port that appeared. Stop if unsure.

```sh
export PATH="$PWD/bench-fixture/.venv/usb:$PATH"
mpremote devs
```

If you came from page 11 or page 18, return there now.

### C   First installation only

1. On USB alone, install the disconnected fixture. Use the port you just identified.

```sh
python3 -B bench-fixture/tools/build_appliance.py
python3 -B bench-fixture/tools/install_pico.py COM5
```

### D   Check the connection

1. Join **Fixture-####** on the iPad. Open **http://192.168.4.1/**, choose the station and enter lab Wi-Fi. Rejoin lab Wi-Fi.
2. Open the displayed address in Safari. Verify the station, **Outputs disconnected**, inflow off and no active plan. Check date, time and zone.
3. In History, check standby. Expect 0x140 at Lakeside or 0x106 at Sand Filter.

4. Restart the bare Pico. Check Wi-Fi, inflow off and no active plan.

> **Stop on a failed check.** Otherwise continue to page 11. Do not solder the Pico yet.

## 11  Install Bench Test before soldering

**At the computer**   Connect only the Pico by USB. A working fixture can go straight to installation. Save any history you need.

### Install

1. Check the port on page 10, section B. In the septic directory run both commands. Replace COM5 with the verified port.

```sh
python3 -B bench-fixture/tools/build_appliance.py --bench-test
python3 -B bench-fixture/tools/install_pico.py COM5 --bench-test
```

2. Wait for the installer to display the address to open on the iPad.

### Verify on the iPad

1. Join the same private Wi-Fi as the Pico. Anyone who can reach this page can start a relay test.
2. In Safari open the address from the installer. Bookmark it for the bench. If necessary, find the Pico’s IP address in the router’s device list.
3. Confirm **Bench Test** and **All commands off**. If you see the station page, check the installation.
4. Unplug USB. Take the Pico to the bench.

### What to keep at the bench

- iPad, DVM, 1 kΩ and 10 kΩ resistors, insulated jumpers and clips.
- J8 charger, USB power adapter for the USB-only check, and J1 adapter.
- iPad controls and channel map on page 12.

> **Before fitting U2**, confirm Bench Test opens on the iPad. Follow page 13 for orientation and power checks.

## 12  Operate Bench Test on the iPad

**One operator • Private Wi-Fi**   Keep the disconnect within reach. After each power cycle, wait for **All commands off** and check the selected channel.

### Take one reading

1. With power removed and zero verified, secure the clips as shown on the test page.
2. Follow that page’s power sequence. Select **Check** and **Channel**. IN3 means K4 and R62.
3. Tap **Run** and read the meter. Tap **STOP** when ready. Each command expires after 30 seconds.
4. **Repeat** runs it again. **Next** and **Back** select a pattern. Tap **Run** when ready.
5. Follow page 1 to isolate and verify zero before moving clips.

### Choose the check

| Check | Page | What to run |
| ----------- | ----- | -------------------- |
| Harness | 14 | Solo, then Other 11 |
| LED current | 14 | Solo, then All 12 |
| Supply | 14, 16, 17 | All 12 while measuring J8, J7 or J5 |
| Dummy loads | 16 | Solo, Other 11, then All 12 |
| DAS | 17 | Solo, then All 12 |
| Monitor | 17 | Solo for each offline reading |
| Lakeside sequence | 17 | IN6 + IN8, Add IN0, Remove IN0, STOP |

**Lakeside sequence** • Tap each change while the previous pattern is active. Restart the sequence if a hold expires.

### Channel map

| GP / IN | Relay | 390 Ω | 15 kΩ | Pad | GP / IN | Relay | 390 Ω | 15 kΩ | Pad |
| ------ | ----- | ----- | ----- | ----- | ------ | ----- | ----- | ----- | ----- |
| 0 | K1 | R59 | R71 | J4.2 | 6 | K7 | R65 | R77 | J3.4 |
| 1 | K2 | R60 | R72 | J4.3 | 7 | K8 | R66 | R78 | J2.1 |
| 2 | K3 | R61 | R73 | J4.4 | 8 | K9 | R67 | R79 | J2.2 |
| 3 | K4 | R62 | R74 | J3.1 | 9 | K10 | R68 | R80 | J2.3 |
| 4 | K5 | R63 | R75 | J3.2 | 10 | K11 | R69 | R81 | J2.4 |
| 5 | K6 | R64 | R76 | J3.3 | 11 | K12 | R70 | R82 | J6.1 |

> **STOP cannot disconnect J1.** If connection is lost during a test, cut J1 first. Follow page 1 and verify zero. The display shows relay commands. The DVM shows actual voltage.

## 13  Fit the relays and Pico

**Assembly and power checks**   Keep J1 unplugged on this page. Leave the booster and DAS physically disconnected. Start with J8 and USB unplugged.

### A   Before soldering

1. Confirm Bench Test opened on the iPad (page 11). Leave USB unplugged until the USB-only check in C below. An isolated USB power adapter can supply that check.

### B   Fit the remaining parts with all power removed

With the component side facing you and J8 and J1 at the top, verify zero per page 1.

1. Fit **U3 and U4** (ULN2003AN) with both notches left.
2. Fit **K1–K12** (AQY284EH) across the slots, pin 1 upper right. Inspect pins 3 and 4 for solder bridges. Clear debris from the slots.
3. Fit **U2** (Pico 2 WH) last. USB faces left, GP0 is lower left and the antenna sits over the opening. Inspect both rows of joints.
4. Label the harness wires IN0 through IN11. Solder each to its pad on the page 12 channel map. For example, IN0 goes to J4.2. Connect COM to J4.1. Leave J6.2 unused. Restrain both ends.
5. Check the separate isolated 5 V charger (at least 1 A) before connecting it to the board. Verify polarity and 4.75–5.25 V DC at its insulated leads. Unplug and verify zero. Wire positive to J8.1 and negative to J8.2. Repeat the supply and return isolation checks on page 5.

### C   Check each supply separately

Set the DVM to DC volts. Black stays on **J8.2** (logic ground). Never join J8.2 to the harness COM or TP2. U2.39 means Pico physical pin 39 (VSYS), next to pin 40 at the USB end.

1. With power removed and zero verified, clip red to the point in the table.
2. Connect only the source shown. Compare the steady reading with the table.
3. Disconnect the source and verify zero before the next row and after the last reading.

| Power source | Red clip | Expected DC voltage |
| ------ | ----- | --------------- |
| J8 charger only | J8.1 | 4.75–5.25 V |
| J8 charger only | U2.39 | Slightly below J8.1 because of D2 |
| USB only | J8.1 (ISO5) | Near zero. USB must leave relay emitters off. |

> **Stop if a reading is wrong.** Check polarity, D2 orientation and solder joints with power removed. Continue to page 14 only after all three checks pass.

## 14  Test all twelve relays at 5 V

**Booster and DAS physically absent • USB unplugged**   Use DC volts. Match each IN number to its relay and resistor on page 12. Keep J8.2 separate from harness COM.

### A   Harness • One 10 kΩ load for all twelve tests

1. Unplug J1 and J8 and verify zero. Connect **TP1 through 1 kΩ to J7.1**. This supplies 5 V through the resistor. J7.2 already connects to TP2.
2. At the far end, connect **10 kΩ from IN0 to COM** (J4.1). Clip red to IN0 and black to COM. Insulate the other eleven wires separately.
3. Power J8. Wait for All commands off. Confirm **Harness** and **IN0**. Apply J1 last.

| Tap | Meter across the 10 kΩ resistor |
| -------------- | ------------------ |
| Before Run | Near zero |
| Run · Solo | About 1.9 V (typically 1.7–2.1 V) |
| STOP, Next, Run · Other 11 | Near zero |
| STOP | Near zero |

4. Cut J1 first. Unplug both supplies and verify zero. Move the 10 kΩ resistor and red clip to the next IN wire. Select the matching channel and repeat through IN11.
5. **Remove both test resistors and all temporary wiring.** Verify the TP1 to J7.1 feed is gone. Leave J1 unplugged.

### B   LED current • J8 alone

1. With power removed and zero verified, clip the floating DVM across the selected 390 Ω resistor, one clip per end. Start with R59 for IN0. Use DC volts. Neither clip goes to ground.
2. Power J8. Choose **LED current** and the matching IN number. Run Solo. Read the voltage. STOP, Next, Run All 12. Check again just before release.
3. Expect about **2.7 V** both times. Ignore the minus sign. **2.0–3.8 V** passes with the specified 1% resistors. Outside that range, stop and check for **5–10 mA** using volts × 1000 ÷ actual ohms.
4. Unplug J8 and verify zero before moving clips. Repeat through R70.
5. With J8 unplugged, clip red to J8.1 and black to J8.2. Power J8. Choose **Supply** and run **All 12**. Expect 4.75–5.25 V. Unplug J8 and verify zero.

> **Stop here before connecting the booster.** Continue only if all twelve channels and the shutdown checks on pages 7–9 passed. Remove every temporary feed, load and probe.

## 15  Connect and set the Omnixie

**Qualified personnel only • DAS disconnected**   Check pages 7–14 first. Provide guarded test access at the booster and J7. Never change wiring under power.

### Wire with every source removed and zero verified

1. Mount the board on four nylon M3 supports in the vented insulating enclosure. Fit barriers and guards. Check the [NCH6300HV manual](https://docs.omnixie.com/nch6300hv.html) and labels. Mount the booster on separate nylon supports.
2. Solder short J5 and J7 pairs to the board. Use insulated 22 AWG stranded wire rated ≥300 V. Clear the antenna, isolation boundary, slots and hot parts. Sleeve, restrain and tug-test. Insulate the free ends. Leave the booster disconnected.
3. Fit 220 Ω across the free J5 ends. Clip DVM red to J5.1, black to J5.2. Apply J1 alone. Expect +5 V DC. Isolate. Fit 4.7 kΩ from TP1 to TP5. Reapply J1. Expect below 0.10 V. Isolate and remove both resistors and test clips.
4. **Verify no test feed remains between TP1 and J7.1.** Check the divider and discharge chain before attaching the module.
5. With zero verified, gently turn the module trimmer clockwise to minimum. Never force it. Connect per table. Check polarity, shorts and returns.

| Board | At the booster | Critical check |
| ------ | -------- | --------------- |
| J5.1 • VIN | VIN and SHDN | Link SHDN to VIN at the module. Both must switch with TP3. Never feed from TP1. |
| J5.2 • RET | Input ground | Check against TP2. |
| J7.1 • HV+ | Positive HV output | This unballasted lead can reach the full output. |
| J7.2 • RET | Output return | Keep RET isolated from DGND and protective earth. |

### Set the output with the DVM

1. Leave J8 and USB unplugged. With power removed, connect the rated DVM across J7, red to J7.1 and black to J7.2. Guard the underside, booster, trimmer, cables and outputs. Close guards. Apply J1 from outside.
2. Expect a stable reading near the low end of the range. Cut J1 for cycling, instability, heating or a reading above 130 V. Leave the guard closed. Follow page 1 before any change.
3. **One adjustment per shutdown.** Cut J1 and complete page 1. Only at verified zero turn the trimmer a small step counterclockwise. Close guards, apply J1 and read J7. Repeat to **125 V DC**. Isolate per page 1. Restart cold, confirm J7 is still about 125 V and isolate again. Never raise HV to test the cutoff.

> **Isolate before troubleshooting.** A DVM can miss spikes. Use rated isolated or differential measurements to investigate. Never bypass protection.

## 16  Test the outputs on dummy loads

**Guarded Omnixie • DAS still disconnected**   Use a guarded bank with twelve independent **150 kΩ, 1 W, ≥350 V DC** loads. With power removed and zero verified, connect one per harness wire to J4.1 COM at the far end. Insulate J6.2. Keep the bank intact through all readings.

### For each run

1. Remove all power and verify zero per page 1. Set the battery DVM to DC volts. Secure the red and black clips as shown below. Close guards.
2. Power J8. Leave USB unplugged. Confirm **All commands off** on the iPad. Apply J1 last. For the loaded start, tap Run just before applying J1.
3. **End each run by cutting J1 first.** Follow page 1 before moving either clip.

### Check the supplies • Choose Supply on the iPad

| Red to black | When to check | Expect |
| ----- | ------------ | ------ |
| J7.1 to J7.2 | At rest, during **All 12** and after release | About 125 V each time |
| Same clips | Separate cold start with **All 12** on | Return to 125 V under load, relays clear after 30 s |
| J5.1 to J5.2 | Run **All 12** after applying J1 | At least 3.7 V under steady load |

### Check each wire • Red to the selected IN wire, black to J4.1 COM

Choose **Dummy loads** and the matching channel. Repeat the following for IN0 through IN11.

1. Run **Solo**. Expect about **114 V**. Tap STOP.
2. Tap Next and run **Other 11**. Expect near zero. Tap STOP and check for near zero again.
3. Tap Next and run **All 12**. Expect about **114 V** just before release and near zero afterward. Cut J1 and follow page 1 before moving to the next wire.

### Shut down

Stop for cycling, unstable readings, J7 above 130 V, smoke, odor or excess heat. Keep guards closed. Never check heat by touch.

For the last run, return the clips to J7.1 and J7.2 while isolated. Start with all commands off. Cut J1. Keep the harness intact and follow page 1. Verify J7 and the booster stay at zero. R51 and R52 drain the booster only while connected.

> **Never short J7, the booster or an input.** A single output short can heat its ballast without tripping U11. Fault endurance requires separate qualification.

## 17  Connect the bench DAS last

**All power removed and zero verified**   Remove the bank. Use the isolated [ICP DAS M-7058D-16-G CR](https://www.icpdas.com/web/product/download/io_and_unit/rs-485/document/data_sheet/M-7058%28D%29-16_M-7059%28D%29-16_en.pdf#page=2) on the bench. Keep all field wiring disconnected. Use only bench recipients. Leave monitoring stopped throughout the test patterns.

### Check the harness before plugging it in

1. Trace each wire from the pad on page 12 to the matching IN lead at the far end. Confirm the DAS model and terminal legends. Verify no adjacent shorts, loose strands or connection to the supply, chassis or RS-485. Recheck isolation with instrument leads and the monitor connection included. Check the DAS supply separately.
2. Connect **J4.1 COM to IN.COM1** for IN0–IN11. Insulate J6.2, a duplicate RET. Leave IN.COM2, IN12–IN15 and digital outputs unused. Keep RET off DO.GND, the DAS power negative and logic DGND. Never apply HV to power, communication or Pico terminals.
3. Match each lead to its IN number. Power DAS only from its own 10–30 V DC supply at +Vs and GND. Never feed J1 or J8 from it. With zero verified, clip DVM red to the selected DAS input, black to IN.COM1. Guard both ends.

### Check every input, then the monitor mapping

1. **Each run** • Close guards. Power DAS first. Check [RS-485](../../docs/engineering/hardware-bring-up.md#icr-3241w-bench-sequence) with **one master**. Verify fresh zero bits. Power J8 only on the fixture. Check **All commands off** on the iPad (page 12). Apply J1 last. Check all bits still off. Cut J1 first and complete page 1 before every clip move.
2. **DAS** • Test IN0 through IN11 in turn. Run Solo. Wait for a fresh poll and a steady reading. Only that input, LED and bit should rise. STOP and check release. Next, Run All 12. Expect about 114 V just before the 30 s hold ends and near zero after release. Require **≥100 V DC ON and ≤30 V DC OFF**.
3. **Supply** • Separate run, red J7.1, black J7.2. Expect about 125 V DC at rest and during All 12. Stop for instability, J7 above 130 V or unexplained readings.
4. **Monitor** • Stop the other master. Verify station and port. Use separate router access for the [offline reader](../../core/panel_input_reader.py) with `/opt/septic_monitor/etc/run -m core.panel_input_reader` once during each Solo and again after STOP. Require fresh correct signals for Lakeside IN0–8 or Sand Filter IN0–10. Unused inputs must change no assigned reading.
5. **Lakeside only** • Follow the sequence on page 12. Verify each state and release.

### End the run

Tap STOP and confirm zero bits. Cut J1 first. Isolate and prove zero per page 1. Resolve any failed check before continuing to page 18. Leave the monitor stopped.

> **Keep the bench supervised.** These checks cover the test fixture. They do not establish deployment readiness, station behavior or survival under arbitrary wiring faults.

## 18  Confirm readiness for a monitor test

Continue only after every check through page 17 passes. Correct any problem and repeat the affected checks first.

> **Bench only.** No station wiring or household recipients. J1 alone can restart the booster. Have a qualified person handle high voltage behind guards with rated equipment. Follow page 1 to isolate all power and prove zero before touching, adjusting or moving anything.

### Before changing software

1. Unplug J1, J8 and DAS power. Verify zero per page 1. Disconnect the booster and DAS. Remove all test leads. Keep the monitor stopped.
2. Confirm the intended station. Lakeside uses IN0–8 and Sand Filter uses IN0–10. All twelve physical inputs must have responded correctly on page 17.

### Install station software

1. Use USB alone at the computer. Follow page 10, section B for the port. Replace COM5 below. These commands enable automatic standby at startup.

```sh
python3 -B bench-fixture/tools/build_appliance.py --k9-outputs
python3 -B bench-fixture/tools/install_pico.py COM5 --k9-outputs
```

2. Disconnect USB and verify zero. Reconnect the booster and DAS per pages 15 and 17. Check polarity and restore all guards.
3. Power the DAS, then J8. Verify the correct station and Standby on the iPad. Apply J1 last.

### Check standby before starting the monitor

With inflow off, compare the DAS inputs with the selected station.

| Station | Only these inputs should be on |
| ------ | --------------- |
| Lakeside | IN6 and IN8 |
| Sand Filter | IN1, IN2 and IN8 |

> **Start supervised testing** with a normal pump cycle once all checks pass. Stop for missing or stale readings, unexpected signals or an unstable supply. Leave unattended operation and fault endurance for separate review.
