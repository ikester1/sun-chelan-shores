# DAS fixture Rev K.9 • Assembly and test

## 1  Fixture assembly and test

You’ll build a fixture that imitates septic station signals. The Pico switches relays, and the monitor reads them through the DAS input module. You’ll test the fixture in stages before starting the monitor.

**Use a phone, tablet or computer with Wi-Fi and a current browser.** The iPad and Safari are examples.

**If a reading is wrong or unclear, stop.** Switch off as described below. Note the test point and reading.

> **Through page 15** • The board tests use only 5 V. Leave the booster and DAS physically disconnected. Use an isolated bench. Keep station wiring disconnected.

### Find your place

Start with the first unfinished row. Read pages 1–6 before soldering. Mark each row as you finish it.

| Pages | Where you start | What to finish |
| ----- | ----------------- | --------------------------- |
| 2–3 | Parts on the desk | [  ] Sort board parts, tools and test loads. |
| 4–6 | Bare board | [  ] Fit the first parts and verify 5 V. |
| 7–9 | Pico still separate | [  ] Check shutdown, overload and recovery. |
| 10–12 | Desk • Loose Pico | [  ] Install Bench Test, try the controls and unplug USB. |
| 13 | Bench • Ready to solder | [  ] Fit the Pico, wire the harness and test power. |
| 14–15 | Board and harness fitted | [  ] Test each wire and relay at 5 V. Remove test leads. |
| 16–18 | Relay checks passed | [  ] Set the booster and test the outputs on dummy loads. |
| 19–20 | Bench DAS | [  ] Check input bits and the offline reader. |
| 21 | All physical checks passed | [  ] Install the chosen station and verify standby. |

**From page 16 • Qualified personnel only.** Power at J1 can start the booster even with the Pico off. Prevent accidental contact with a barrier. Keep protective earth intact.

### Before moving any wire, clip or trimmer

1. **Switch off J1 first.** Unplug J1 and J8 at the outlet, then USB, DAS power and other sources. Prevent reconnection. Leave wiring, clips and discharge paths intact.
2. **After booster use**, stay outside the test barrier. Wait at least one minute. Check J7, booster output, supplies and all points you will handle through touch-safe test connections.
3. **Verify zero before access.** Prove the meter on a known source before and after checking. Recheck for returning voltage. Once installed, leave the booster wired so it can discharge. Never bridge its terminals.

### At the bench

Use eye protection, an insulating surface and a reachable disconnect. Cut power for heat, odor, smoke, unexpected cycling, fuse failure or unexpected readings.

See [isolation](https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.333), [meter ratings](https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.334) and [voltage verification](https://www.fluke.com/en-us/learn/blog/electrical/absence-of-voltage-testing).

## 2  Parts for the first fixture

One board takes 67 parts. The DigiKey order supplies 60 of them. The table below lists the seven you’ll supply from stock. At this stage you’re sorting parts. Soldering starts after the bare board inspection.

### If you’re printing this guide

Use Letter paper at 100% and flip on the long edge for double-sided printing. The last two pages show the bare and assembled boards at actual size. Before using either drawing to check fit, measure its printed scale. It should be 100 mm long.

### Parts for one board

- **Board** • Look for twelve slots, the antenna opening and four mounting holes.
- **DigiKey** • Match the [order](DigiKey-order-candidate.csv) to the [board parts list](BOM.csv). Set aside the J1 adapter and spare capacitor. Keep the loose test resistors separate.
- **C11** • Use the 1 µF part for assembly. Bag the 2.2 µF spare separately.
- **Omnixie** • Set aside the NCH6300HV booster and its terminals for the high-voltage tests.

### Supply these seven board parts from stock

| Quantity | Part | Board locations |
| ---- | ----------- | ------------ |
| 1 | 1N5819 diode, axial | D2 |
| 3 | 10 kΩ, ¼ W, 1% | R15, R37, R49 |
| 2 | 470 kΩ, ¼ W, 1% | R14, R17 |
| 1 | 100 kΩ, ¼ W, 1% | R16 |

- Check markings, ratings, counts and measured values. Reserve the two DigiKey 100 kΩ parts for R29 and R30.

### Wiring and enclosure

- **J8 power** • Use a spare phone charger with a rectangular USB-A socket and an isolated, regulated **5 V DC output rated at least 1 A**. It powers the Pico and relay LEDs. Use the separate J1 adapter for the booster.
- **Two cables** • Choose a short spare USB-A cable rated for at least 1 A. The other plug can be any type. On page 13 you’ll cut it off and solder the power wires to J8. Keep a USB-A to Micro USB **data** cable intact for the Pico.
- Insulated 22 AWG stranded wire rated at least 300 V for the booster leads and DAS harness. Allow for two booster pairs, the SHDN link, twelve labeled inputs and one common. Include sleeving, terminations, strain relief and insulated protection for unused connections.
- **For powered booster tests** • A ventilated insulating test enclosure can surround the whole assembly. Allow for the 150 × 110 mm board, four nylon M3 mounting sets, separate insulated booster supports, wiring, airflow, antenna space and USB access. Dry-fit before choosing final dimensions.

## 3  What to bring to the bench

Gather a battery-powered digital voltmeter (DVM) and temporary loads for the 5 V checks. Leave the booster disconnected.

### For assembly and low-voltage checks

- Soldering and ESD tools, magnifier, cutters, wire stripper, insulated jumpers and secure clips.
- A DVM with DC volts (≥10 MΩ input), millivolts, resistance and diode ranges. Leave the meter’s charging and data cables unplugged.
- Computer, intact USB-A to Micro USB data cable, Wi-Fi and a browser.
- **J8** • Isolated USB-A charger (5 V DC, ≥1 A), spare USB-A cable to cut, heat-shrink and cable restraint.

### Loose resistors from your assortment

Measure each resistor before use. Use parts rated at least ¼ W.

| Value | Expected range | Where to use it |
| ----- | ------- | ------------------ |
| 220 Ω | 209–231 Ω | J5 load on pages 6–9 and 17 |
| 3 × 10 Ω, 1% | About 10 Ω each | Temporary 3.33 Ω load on pages 8–9 |
| 1 kΩ | 950–1,050 Ω | 5 V feed on pages 7 and 14 |
| 4.7 kΩ | 4.6–4.8 kΩ | Voltage cutoff on pages 7 and 17 |
| 10 kΩ | 9.5–10.5 kΩ | Below-trip check on page 7 and harness test on page 14 |

- **Page 9** • The three overload resistors can burn if the cutoff fails. Put them on a nonflammable insulating surface behind a bench shield. Wear eye protection. Keep the switch in reach.

### Equipment for later high-voltage tests • Qualified personnel only

The booster can produce [230 V DC](https://docs.omnixie.com/assets/products/nch6300hv/nch6300hv_datasheet_en_v1.0-final.pdf#page=2). You’ll need the following equipment before connecting it.

- A [physical barrier](https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.303) to prevent contact with the boards, harness ends and loads or DAS terminals. The printed case is for fit checks only.
- A reachable power switch and touch-safe test connections, such as shrouded test sockets, for checking voltage from outside the barrier.
- Check the DVM, clips, leads and test connections for 230 V DC, common mode, environment and transients. Use V and COM. Bring a known source to prove the meter.
- **Page 18** • Bring twelve separate 150 kΩ loads rated 1 W and ≥350 V DC for the load bank. Keep the loose 5 V test resistors away from high voltage.
- **DAS checks** • Bring the bench [ICP DAS M-7058D-16-G CR](https://www.icpdas.com/en/product/M-7058D-16-G), its 10–30 V DC supply, an RS-485 cable and a Modbus reader that displays individual input bits. You’ll also need access to the router with the monitor software installed.

> **Stop before connecting the booster** until the protection tests pass and the test area is ready.

## 4  Inspect and fit the passive parts

**Unpowered • Component side up • Pico separate**   The resistors and fuse go on first so you can measure the empty IC and relay pads. The picture shows the finished board for orientation. Only the parts in the table go on at this stage.

Orient the board with J8 and J1 at the top. The square pad marks pin 1. J5.1 means J5 pin 1. The [schematic](output/pdf/das-fixture.pdf) and [BOM](BOM.csv) identify the parts.

![KiCad component view of Rev K.9 with the USB port on the left](output/das-fixture-top.png)

1. Check the 150 × 110 mm outline, four holes, antenna opening and twelve slots. Stop for damaged plating, debris, missing slots or shorts. Check USB clearance. Try the nylon supports, then remove them.
2. **Leave R51 and R52 out for the first resistance check.** Measure each group. Fit the shortest parts first. Center each part, solder it and trim the leads. Keep the slots clear.

| Fit now | Values and checks |
| --------- | --------------------- |
| R10, R14, R16, R17 | 620 Ω, 470 kΩ, 100 kΩ, 470 kΩ respectively. All four affect timing. |
| R15, R37, R49, R50 | First three 10 kΩ each. R50 is 243 Ω, 1%. Fit R49 before U11. |
| R29, R30, R31 | Two 100 kΩ, then 1.82 kΩ, all specified 1% parts. |
| R59–R70, R71–R82 | Twelve 390 Ω, then twelve 15 kΩ, 2 W. Leave air around the larger bodies. |
| F1 | 1 A fast axial fuse. Check continuity. Never bridge or upsize it. |

> **Before continuing**, inspect both sides for misplaced parts, solder bridges and poor joints.

## 5  Check the power paths before the ICs

**Unpowered • No module, DAS or cables**   With the ICs and relays still out, you can check for solder bridges and wrong connections directly at their pads. Set the meter to ohms. Touch the probes together to see what a good copper connection reads. Allow for part tolerance and meter error. Resolve borderline readings before proceeding.

### Check resistance and continuity at the empty pads

1. With R51 and R52 still out, measure **J7.1 to TP5** through R29 and R30. Expect 198–202 kΩ. Check TP5 to TP2 through R31 for 1.802–1.838 kΩ.
2. Measure R51 and R52 separately for 47.5 kΩ each, 1%, 0.6 W. Fit both. J7.1 to J7.2 should now read about **64.6 kΩ** (64.0–65.2 kΩ rounded). The 95 kΩ discharge chain now parallels the 201.82 kΩ divider.
3. On U11, measure between pads 4 and 3. Expect **243 Ω** (240.57–245.43 Ω). Check continuity from pads 5 and 7 to TP1, pads 6 and 8 to TP3, and pad 1 to TP7. On U8, check pads 1 and 7 to TP7, pad 2 to TP5, and pads 3 and 6 to TP4.
4. TP2 must reach J1.2, J5.2, J7.2, J4.1 and J6.2. J8.2 must reach U2.3. Check for open circuit from each J8 pad to each J1 pad, TP2 and J7.1. Verify no supply short. Inspect the insulation and slots as well.
5. From J7.1 to pad 4 (lower right) of each relay, expect **14.25–15.75 kΩ**. Each pad 3 (lower left) should connect to just one harness pad. In order from K1 to K12, these are J4.2, J4.3, J4.4, J3.1, J3.2, J3.3, J3.4, J2.1, J2.2, J2.3, J2.4 and J6.1.

### After the readings pass, fit these parts • Test Q5 before soldering it

| Location | With J1 at the top and the components facing you |
| ------ | ------------------------ |
| C2, C6, C20, C24 | Fit four 100 nF ceramics, either orientation. Fit C2 before U11. |
| C18 | Fit **1 nF, 50 V** in the C18 holes, either orientation. Leave TP5 free. |
| C11 | Fit 1 µF FG28X5R1H105KRT00. Either orientation. |
| D2 | 1N5819. Band to the left, toward U2 pin 39 (VSYS). |
| C1, C3, C5 | 22 µF, 25 V each. Positive on the left. Negative stripe to the right. |
| U10 | TI LM385BZ-1.2/NOPB. Form leads to 2.54 mm. **Flat toward J1**, curve toward J7. Left to right, RET, REF, unused. |
| Q5 | SUP70101EL-GE3. Tab toward top edge. Left to right, gate to RET, drain and tab to F1, source to TP1. Leave lead shoulders above holes. |

**Q5 test** • Use ESD precautions. Temporarily link gate to source on the loose part. In diode mode, expect conduction with red on drain and black on source, then an open circuit with the probes reversed. Remove the link, fit Q5, check its three connections and insulate the tab from hardware. Never reverse J1.

> **Leave U8 and U11 out for the first reference test.** Verify [U10 pin numbering](https://www.ti.com/lit/ds/symlink/lm385-1.2-n.pdf#page=1) and [Q5 connections](https://www.vishay.com/docs/77632/sup70101el.pdf) before applying power.

## 6  Establish the 5 V baseline

**J1 only • Booster and DAS absent • J8 and USB unplugged**   U11 switches J1 power to J5. You’ll check the supply and reference first, then test U11 with a light load. Use DC volts (≥10 MΩ input for TP6). Unplug J1 and verify zero before moving clips.

### A   Check the supply and reference with U8 and U11 still out

1. Clip the meter to the loose leads of the floating Phihong 5 V, 2 A adapter. Power it, check for 4.75–5.25 V and mark polarity. Unplug and verify zero. Use fixed supplies. Q5 cannot limit excess voltage.
2. Solder the positive lead to J1.1 and the return to J1.2. Restrain the cable. Check continuity from J1.1 through F1 to the Q5 drain. Inspect for solder bridges.
3. On DC volts, clip **black to TP2** and **red to TP4**. Plug in J1. Expect **1.235 V** ([1.223–1.247 V near 25 °C](https://www.ti.com/lit/ds/symlink/lm385-1.2-n.pdf#page=3)). Unplug J1 and verify zero.
4. Move red to **TP1**. Plug in J1. Expect 4.75–5.25 V. Unplug J1 and verify zero. Stop on either failure. For a bad TP4 reading, check U10 orientation and R37.

### B   With power off, fit both ICs and the test load

1. Verify that U11 is marked **MIC2545A-1YN**. The **-1** identifies the required enable polarity.
2. Fit U8 (LM393P) and U11, notches left, pin 1 lower left. Check all 16 joints and the C2–R49–U11 gaps.
3. Connect **220 Ω, ¼ W or larger** across J5.1 and J5.2. Leave it there until the overload test.

### C   Six new readings • Both ICs and the 220 Ω resistor installed

Clip **black (COM) to TP2**. Use this sequence for each row.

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

> **Stop if any reading fails.** If VIN stays low, pulses or sags, check P5, REF, U11 type and orientation, R50 and EN.

## 7  Check the voltage cutoff at 5 V

**J1 only • Booster and DAS absent • J8 and USB unplugged**   The divider turns the booster voltage into a much smaller signal at TP5. You’ll check the divider at 5 V, then simulate an overvoltage at TP5. U11 should cut power to J5 and restore it when the signal falls.

Leave the 220 Ω load on J5. With J1 unplugged and zero verified, clip black to TP2. Use the V jack for red.

### Power sequence for the measurements below

Each reading takes one power cycle. With J1 unplugged and zero verified, fit the resistor for that test, set the range and clip red to the point you’ll measure. Plug in J1, wait 2 seconds and read the meter. **Unplug J1 and verify zero after each reading**, before changing a resistor, clip or range.

### A   Check the divider

1. Connect **TP1 through 1 kΩ to J7.1**. Use insulated leads. J7.2 already connects to TP2.
2. Clip red to J7.1 and take the first reading in DC volts. For the second run move red to TP5 and use DC millivolts. Keep the 1 kΩ resistor in place for both readings.

| Red clip | Expected |
| ------ | -------------------- |
| J7.1 | Just below TP1, about 4.92 V for a 5 V supply |
| TP5 | About 9.02 mV per volt at J7.1, about 44 mV at 4.92 V |

Divide TP5 in mV by J7.1 in V. Expect 8.84–9.20 mV/V. If outside this range, stop and check the resistors and meter accuracy.

3. **Remove the entire 1 kΩ feed.** Leave J7 empty.

### B   Simulate a high voltage and check recovery

Return to DC volts and leave R31 in place. Work down the table. Connect the indicated resistor between **TP1 and TP5**, then measure TP5, TP7 and TP3 on separate power cycles. For the last row remove the test resistor and repeat the three measurements.

| TP1 to TP5 | TP5 sense | TP7 enable | TP3 output |
| --------- | ------- | ------- | --------- |
| 10 kΩ | About 0.77 V | ≥2.4 V | Within 0.10 V of TP1 |
| 4.7 kΩ | About 1.39 V | ≤0.8 V | Below 0.10 V |
| Remove the 4.7 kΩ | Near zero | ≥2.4 V | Within 0.10 V of TP1 |

The 10 kΩ resistor should hold TP5 below the 1.235 V reference. The 4.7 kΩ resistor should push it above. With J1 unplugged and zero verified, remove the test leads. Keep the J5 load fitted.

> **Stop if TP3 fails to turn off or recover.** Never raise the booster voltage to test the cutoff.

## 8  Check the fault shutdown at 5 V

**J1 only • Booster and DAS physically absent**   U11 signals a fault by pulling its flag low. A jumper imitates that signal so you can check that the timer and switch shut off the feed to J5. Removing the jumper lets you check recovery. Page 9 tests whether a real overload triggers shutdown.

Keep 220 Ω across J5. Leave J7, J8 and USB unplugged.

### A   Identify the fault signal

1. Unplug J1 and verify zero. Face the component side with J1 at the top.
2. Locate R10. Verify continuity from its **right lead** to U11 pin 2 (FLAG_N) and from its left lead to TP6. Check for about 620 Ω across R10.
3. Set the meter to DC volts. Clip black to TP2.

### B   Check shutdown and recovery

Unplug J1 and verify zero before each clip or jumper change. Wait 2 seconds after each power-up.

> **Ground only FLAG_N at R10.** Never ground TP6 or drive FLAG_N high.

1. **Normal** • Leave the jumper out. Clip red to TP3. Apply J1. Expect about 5 V. Unplug J1 and verify zero.
2. **Fault** • Jumper the **right lead of R10 to TP2**. With red on TP3, reapply J1. Expect less than 0.10 V. Unplug J1 and verify zero. Keep the jumper in place. Measure TP6 and TP7 on separate runs.
3. **Recovery** • With J1 unplugged and zero verified, remove the jumper. Measure TP3, TP6 and TP7 again on separate runs.

| Red clip | Fault jumper fitted | After jumper removal |
| ------- | ------------- | ----------------- |
| TP3 • VIN | Below 0.10 V | Within 0.10 V of TP1 |
| TP6 • TIMER | Near zero | Near TP1 |
| TP7 • EN | ≤0.8 V | ≥2.4 V |

4. Unplug J1 and verify zero. Remove the meter clips. Keep 220 Ω across J5.

### C   Prepare the overload resistor for the next test

1. On the bench, connect **three 10 Ω, ¼ W resistors in parallel**. Solder all left ends to one short 22 AWG lead and all right ends to another. Leave air between the bodies.
2. Measure across the leads and subtract the meter lead resistance. Expect **3.33 Ω**. Set the assembly aside.

> **Use this load only at J5.** A failed cutoff can burn the resistors. Keep them clear of wires and flammable material. Never connect them directly to the 5 V adapter.

## 9  Check overload shutdown with the DVM

**J1 only • Pico, booster and DAS separate**   The jumper test simulated a fault signal. This test checks whether a real overload causes U11 to shut off. You’ll compare the voltage across U11 with a light load and a brief overload.

The meter reads the **voltage drop across the switch**. A small drop means U11 is passing power. Nearly 5 V means it has switched off.

> **Unplug J1 and verify zero before changing clips or loads.** The three resistors can burn. Put them on a nonflammable surface behind a bench shield. Wear eye protection. Cut power immediately for heat, odor, smoke or an unexpected reading.

Use the fixed 5 V adapter. Leave J7, J8 and USB unplugged. Verify that the R10 jumper is out. Use DC volts, red in V and black in COM. Use a fixed range covering 5 V if available.

### A   Check normal operation

1. Unplug J1 and verify zero. Leave **220 Ω** across J5.1 and J5.2. Clip **red to TP1 and black to TP3**.
2. Apply J1. A brief 5 V reading at startup is normal. After 2 seconds expect **less than 0.10 V**. Unplug J1 and verify zero.

### B   Check shutdown under load

1. Replace the 220 Ω resistor with the **3.33 Ω** load (three 10 Ω resistors in parallel). Keep red on TP1 and black on TP3.
2. Apply J1 for **one second at most**. Look for **nearly 5 V** through the end of that second. Switch off, unplug J1 and verify zero.

> **Stop if the reading is unclear.** Ignore the initial flash of 5 V. Never extend the test to wait for the meter. A failed cutoff can burn the resistors.

### C   Look for signs of automatic retry

1. Proceed only if B passed. Verify zero. Let the load cool. Remove it and check for about 3.33 Ω. Stop if damaged or the resistance has changed. Refit it across J5.
2. Return to **DC volts**. Clip **red to TP6 and black to TP2**. Apply J1 for **one second at most**, then switch off. Expect roughly **1 V**, possibly fluctuating, as the timer charges and discharges.

### D   Measure the output at J5 after removing the overload

1. Unplug J1 and verify zero. Remove the overload and refit **220 Ω**. Clip **red to TP3 and black to TP2**. Apply J1 for 2 seconds. Expect about **5 V**.
2. Unplug J1, verify zero and remove the load and leads. Continue on page 10 only if all four checks agree.

A fluctuating TP6 reading can indicate that U11 is trying to restart. Exact current and timing require waveform measurements.

## 10  Prepare the Pico at the computer

**At the desk • New Pico 2 WH • Leave the fixture board unpowered**   You’ve checked the board’s 5 V supply and protection circuits. Before soldering the Pico, you’ll install **Bench Test** and open its controls in your browser. It’s easier to fix a USB or Wi-Fi problem while the Pico is still loose.

### What you’re installing

Bench Test lets you switch the fixture’s relays from your browser. While the Pico is loose, you’ll practice starting, stopping and repeating a test. The commands change the voltage on the Pico’s output pins, but no relays are connected yet. After soldering, you’ll use the same controls and a meter to check which harness wires respond.

The same test works for either station. You’ll choose Lakeside or Sand Filter when you replace Bench Test with the station software after the electrical checks.

### Start with the Pico unplugged

1. Bring the new Pico and a Micro USB data cable to the computer. Leave the pins bare. Have the name and password for your private 2.4 GHz Wi-Fi handy.
2. Open the sun-chelan-shores project in a coding assistant that can run commands on this computer. Give it this prompt.

“Follow **Assembly assistant** in `septic/bench-fixture/docs/experiments.md` for pages 10–12. I have a new, unplugged Pico 2 WH with bare pins. Install Bench Test directly. Run the computer commands yourself. Guide me through Wi-Fi setup and the practice exercise one step at a time. I’ll operate the Bench Test controls. Wait for my observations and stop before soldering.”

### Connect the Pico when the assistant is ready

3. Hold down **BOOTSEL** on the Pico while you plug it into the computer with the data cable. Release the button. Tell the assistant you’ve connected it.
4. The assistant identifies the Pico and installs MicroPython, the software that runs the test program. It then installs Bench Test. Wait for the assistant to tell you the installation is complete. The Pico then creates a temporary Wi-Fi network named **fixture-build**.

> **Leave USB connected.** It powers the Pico. The temporary network closes after five minutes of inactivity. Keep this conversation open while you set up Wi-Fi.

## 11  Connect the Pico to your Wi-Fi

The Pico has never joined your Wi-Fi. First, connect your phone, tablet or computer directly to the Pico to give it your network details. Then join your private Wi-Fi again to open the Bench Test controls.

**Keep the loose Pico on USB alone.** The temporary network is open. Work in a private location and enter the password only on the Pico’s setup page. Keep it out of chat.

### A   Join the Pico’s temporary network

1. Open your Wi-Fi settings. On an iPad, for example, open **Settings** and tap **Wi-Fi**. Join **fixture-build** without a password. Stay connected even if you see a “No Internet” message.
2. If **Bench Test Wi-Fi setup** doesn’t appear automatically, go to **http://192.168.4.1/** in your browser.

### B   Give the Pico your private Wi-Fi details

3. Under **2.4 GHz network**, choose your private network. If it’s missing, type its name instead. Enter the password under **Wi-Fi Password**. Tap **Connect and restart**.
4. Stay on the temporary network while the Pico checks the connection. If the form returns with an error, correct the entry and try again. Once connected, the Pico saves the settings and restarts. The temporary network disappears.

### C   Open the controls on your private Wi-Fi

5. Return to Wi-Fi settings and join the private network you just chose for the Pico.
6. In your browser, open **http://fixture-build.local/**. Look for **Bench Test** and **All commands off**. That’s how the Pico starts each time. Tell the assistant what you see.
7. Bookmark **http://fixture-build.local/**. Name the bookmark **Bench Test**. Keep the page open and the Pico on USB. You’re ready to practice with **Run**, **STOP relays** and **Repeat**.

### If you get stuck

- **Setup timed out before you entered Wi-Fi.** Unplug and reconnect USB without pressing BOOTSEL. Join **fixture-build** again.
- **The controls don’t appear or a command is already on at startup.** Leave the Pico loose and tell the assistant what you see.

## 12  Practice using the Bench Test controls

**Loose Pico • USB only • Nothing connected to the pins**   Practice starting and stopping a test while the Pico is still loose. With no relays connected, you’ll see the result on the screen. Watch which channels turn on and how long they stay on. The voltage hints are for later, when you have the harness and a meter.

**If resuming in a new chat** • “Follow **Assembly assistant** in `septic/bench-fixture/docs/experiments.md` for page 12. My loose Pico is on USB alone with bare pins. Coach me through the practice exercise. I’ll operate the controls.”

### Choose a wire to test

Keep Bench Test open. If resuming, join your private Wi-Fi and open **http://fixture-build.local/**. Start with **All commands off**.

Set **Check** to **Harness** and **Channel** to **IN3**. Look for **K4** and **R62**, the relay and its LED resistor. Selecting a channel leaves all commands off.

### Try the controls

| What you do | What you should see |
| ----------------- | ------------------------- |
| 1. Tap **Run · Solo**. | **Commanded on** appears with a countdown. Only **IN 3** is listed. |
| 2. Tap **STOP relays** before the timer expires. | **All commands off** returns immediately. The start button now reads **Repeat · Solo**. |
| 3. Tap **Repeat · Solo**. Let the countdown finish. | IN3 comes on again. After 30 seconds the Pico clears the command on its own. |
| 4. Tap **Next**. | The pattern changes to **Other 11**. IN3 stays selected. All commands are still off. |
| 5. Tap **Run · Other 11**. | The list shows every channel except IN3. Later you’ll check that the IN3 wire stays off when its neighbors are on. |
| 6. Tap **STOP relays**, then **Back**. | The pattern returns to **Solo**. Check for **All commands off**. |

### Finish at the computer

Tell the assistant what you saw. If a result differs, describe it while the Pico is still loose. When the checks agree and all commands are off, **unplug USB**. The page goes offline. The Pico keeps Bench Test and its Wi-Fi settings.

### Take these to the bench

- For assembly • loose Pico, drivers, relays, harness wire, soldering tools, battery DVM and insulated clips.
- For power checks • isolated USB-A wall charger (5 V DC, ≥1 A), spare USB-A cable to cut, heat-shrink tubing, cable restraint and the intact Pico data cable.
- For the harness test • your Wi-Fi device, insulated jumpers, 1 kΩ and 10 kΩ resistors and J1 adapter.

**Your next task is soldering.** The board stays unpowered. For the harness test later, J8 will power the Pico so it can rejoin Wi-Fi.

## 13  Fit the relays and Pico

**J1, J8 and USB unplugged • Verify zero • Booster and DAS absent**   J8 should power the Pico and relay LEDs. The Pico’s USB port should power the Pico alone.

### A   Fit the parts with the component side up and J8 and J1 at the top

1. **U3 and U4** • Fit both ULN2003AN drivers with the notches left.
2. **K1–K12** • Fit the AQY284EH relays across the slots, pin 1 upper right. Inspect pins 3 and 4 for solder bridges. Clear debris from the slots.
3. **U2 last** • Fit the Pico 2 WH with USB facing left, GP0 lower left and the antenna over the opening. Inspect both rows of joints. Leave USB unplugged.

### B   Attach the harness

Label both ends. Solder IN wires as shown and COM to **J4.1**. Leave J6.2 unused. Restrain both ends.

| Wire | IN0 | IN1 | IN2 | IN3 | IN4 | IN5 | IN6 | IN7 | IN8 | IN9 | IN10 | IN11 |
| ---- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | ---- | ---- |
| Pad | J4.2 | J4.3 | J4.4 | J3.1 | J3.2 | J3.3 | J3.4 | J2.1 | J2.2 | J2.3 | J2.4 | J6.1 |

### C   Make the J8 cable for the isolated 5 V USB-A charger (1 A minimum)

1. **Unplug both ends of the spare cable.** Keep the rectangular USB-A plug. Cut off the device plug and strip the wires. Leave the Pico data cable intact.
2. Use the DVM on continuity to find the wires to the two outer contacts in the USB-A plug. Ignore wire colors. Insulate each unused wire and any shield separately with heat-shrink tubing.
3. Keep the wires apart. Clip the DVM across them on DC volts. Power the cable from the charger. Expect **4.75–5.25 V** in magnitude. A positive reading puts +5 V at the red clip, a negative one at black.
4. Unplug the charger at the outlet and verify zero. Mark the +5 V wire. Solder it to **J8.1 (square)** and the return to **J8.2**. Restrain the cable. Check for shorts and verify continuity from J8.2 to U2 pin 3.
5. Measure from each J8 pad to J1.1, J1.2, TP2 and J7.1 in turn. Each should read open.

### D   Check one power source at a time

Clip black to J8.2 and red as shown. Power the charger and read DC volts. **Unplug it at the outlet and verify zero after each row.** For the last row, unplug the J8 cable from the charger. Connect the charger to the Pico with the intact data cable before applying power.

| Source | Red clip | Expected DC voltage |
| ------ | -------------- | --------------- |
| J8 only | J8.1 | 4.75–5.25 V |
| J8 only | U2 pin 39 (VSYS), next to USB-end pin 40 | Slightly below J8.1 because of D2. |
| Pico USB only | J8.1 (ISO5) | Near zero. Relay emitters must stay off. |

> **Stop on a wrong reading.** Check polarity, D2 orientation and joints with power off. To finish, remove the meter and Pico USB cable. Plug the J8 cable back into the unpowered charger.

## 14  Test all twelve relays at 5 V

**Start unpowered • Booster and DAS physically absent • USB unplugged**   Each relay should switch just one wire in the harness. You’ll use a temporary 5 V feed to check the wiring before installing the booster.

For example, on **IN0** the meter should read about 1.9 V with its relay on (**Solo**) and near zero with just the other relays on (**Other 11**). Voltage in the second case suggests a crossed wire.

> The **STOP relays** button leaves J1 powered. If Wi-Fi drops or a reading is wrong, cut J1 first. Unplug J1 and J8 and verify zero before touching wiring.

### A   Connect the temporary feed with power off

1. Unplug J1 and J8. Verify zero. Keep the power switch within reach.
2. Connect **TP1 through 1 kΩ to J7.1** with insulated leads. Leave this connection in place for all twelve wires. Set the battery DVM to DC volts.

### B   Test one wire • Begin with IN0

1. With power off and zero verified, connect **10 kΩ** between the selected wire and COM (J4.1) at the far end of the harness. Insulate the other eleven wires individually.
2. Clip red to that wire and black to harness COM. Leave both clips in place for all four rows.
3. Power J8 alone. Wait for the Pico to rejoin the private lab Wi-Fi.
4. Join that network on your device. Open **http://fixture-build.local/** in your browser. Reload after each power cycle. Wait for **All commands off**.
5. Set **Check** to **Harness** and **Channel** to the wire you’re measuring. For the first wire, choose **IN0**. With **Solo** selected, apply J1 last.

| In Bench Test | Meter across the 10 kΩ resistor |
| ------------------ | ---------------------- |
| Before Run | Near zero |
| Tap **Run · Solo** | About 1.9 V (typically 1.7–2.1 V) |
| Tap **STOP**, then **Next**, then **Run · Other 11** | Near zero while the other eleven are on |
| Tap **STOP** | Near zero |

Read the meter during the 30-second countdown. Tap **Repeat** if you need another reading.

### C   Move to the next wire

Cut J1 first. Unplug J1 and J8 and verify zero. Move the 10 kΩ resistor and red clip to the next wire. Leave black on COM. Repeat B for IN1 through IN11, changing **Channel** each time.

### D   Remove the temporary feed

After IN11, cut J1 first. Unplug both supplies and verify zero. Remove the **1 kΩ feed**, **10 kΩ load** and all test leads. Leave both supplies unplugged.

## 15  Check relay current and the J8 supply

**J8 only • J1 and USB unplugged • Booster and DAS absent**   The harness test checked the relay outputs. Now you’ll check the current through the LED inside each relay. The voltage across its 390 Ω resistor tells you that current. You’ll compare one relay on (**Solo**) with all twelve on (**All 12**).

Use a floating battery DVM on DC volts and private Wi-Fi. Keep the power switch within reach.

### Channel map

Match the IN number in Bench Test to the **390 Ω** column. For example, IN3 uses relay K4 and resistor R62.

| GP / IN | Relay | 390 Ω | 15 kΩ | Pad | GP / IN | Relay | 390 Ω | 15 kΩ | Pad |
| ------ | ----- | ----- | ----- | ----- | ------ | ----- | ----- | ----- | ----- |
| 0 | K1 | R59 | R71 | J4.2 | 6 | K7 | R65 | R77 | J3.4 |
| 1 | K2 | R60 | R72 | J4.3 | 7 | K8 | R66 | R78 | J2.1 |
| 2 | K3 | R61 | R73 | J4.4 | 8 | K9 | R67 | R79 | J2.2 |
| 3 | K4 | R62 | R74 | J3.1 | 9 | K10 | R68 | R80 | J2.3 |
| 4 | K5 | R63 | R75 | J3.2 | 10 | K11 | R69 | R81 | J2.4 |
| 5 | K6 | R64 | R76 | J3.3 | 11 | K12 | R70 | R82 | J6.1 |

### A   Test each relay • Start with R59

1. Unplug J8 and verify zero. Clip red and black to opposite ends of the 390 Ω resistor. Start with R59 for IN0.
2. Power J8. Join the same private Wi-Fi as the Pico. Open **http://fixture-build.local/** in your browser. Wait for **All commands off**. Choose **LED current** and the matching IN number.

| In Bench Test | Voltage across the same resistor |
| -------------- | -------------------- |
| Tap **Run · Solo** | About 2.7 V |
| Tap **STOP**, **Next**, then **Run · All 12** | About 2.7 V. Check again just before the 30 s hold ends. |

3. Tap **STOP**. Use the magnitude of each reading. With 1% resistors, **2.0–3.8 V** passes. Outside that range, stop and calculate current in mA as volts × 1000 ÷ measured ohms. Expect **5–10 mA**.
4. Unplug J8 and verify zero before moving clips. Repeat for R60–R70, selecting the matching channel.

### B   Does the charger hold its voltage with all relays on?

At verified zero clip red to J8.1 and black to J8.2. Power J8. Reload Bench Test. Confirm all commands off. Choose **Supply**, run **All 12** and expect **4.75–5.25 V**. Tap STOP, unplug J8 and verify zero.

If J8 falls below 4.75 V under load, check the charger, cable and solder joints for voltage drop.

> **Stop before connecting the booster.** For a lost connection or failed check, unplug J8 and verify zero. Remove the meter clips. Continue only when all twelve channels and the voltage, fault and overload shutdown checks pass.

## 16  Where high voltage appears

**Qualified personnel only • All power off • Booster still disconnected**   You’ve finished the 5 V relay checks. Once wired, **the booster can produce 125 V DC when you power J1, even if the Pico is off.** The stripes mark the areas to avoid.

![K.9 component side, USB left. The striped band across the bottom marks both faces from the relay row through the harness pads and J7. Include the separate booster and far end of the harness.](output/high-voltage.png)

### How voltage reaches the harness

- **J7 at lower right** • The booster supplies about 125 V DC to J7. That voltage reaches the large resistors below the relays even when Bench Test says **All commands off**.
- **K1–K12 across the board** • Each closed relay passes voltage through to one harness wire. The far end of that wire can be live at the dummy load or the DAS input terminal.
- **Underside** • The solder joints and tracks below this row carry the same signals. The stripes show a broad area to avoid. Keep hands and tools off the whole assembly while powered.

### Arrange the bench before the first high-voltage run

The board can stay bare. Put the assembly and the far end of the harness behind a physical barrier that prevents accidental contact. For example, use a ventilated test enclosure with a clear lid.

Keep the switch, your Wi-Fi device and the meter outside. Arrange touch-safe test connections so you can verify discharge without reaching inside. Fit meter clips with power off and zero verified.

> **Before reaching in**, cut J1 first, unplug every source and prevent reconnection. Wait at least one minute after booster use. Verify zero from outside. Prove the meter before and after. Recheck for returning voltage.

## 17  Connect and set the Omnixie

**Qualified personnel only • DAS, J8 and USB unplugged**   The booster takes 5 V from J5 and feeds 125 V DC to J7. You’ll check both pairs of leads before connecting it. Once wired, the booster can produce high voltage when you power J1, even with the Pico off.

### A   Prepare the leads • Booster disconnected

1. Unplug all sources and verify zero. Check the [NCH6300HV manual](https://docs.omnixie.com/nch6300hv.html) and labels. Mount the board on four nylon M3 supports and the booster on separate nylon supports.
2. Solder short J5 and J7 pairs to the board. Use insulated 22 AWG stranded wire rated ≥300 V. Clear the antenna, isolation boundary, slots and hot parts. Sleeve, restrain and tug-test. Insulate free ends.
3. **J5 cutoff** • Fit 220 Ω across the free ends. Clip red to J5.1, black to J5.2. Apply J1 alone. Expect +5 V DC. Unplug J1 and verify zero. Fit 4.7 kΩ from TP1 to TP5 to trip the cutoff. Reapply J1. Expect below 0.10 V. Unplug J1 and verify zero. Remove resistors and clips.
4. **J7 wiring** • With only the new pair attached, measure across its free ends. Expect about **64.6 kΩ** through the divider and discharge resistors. Return to DC volts.

### B   Connect at verified zero • Check polarity, shorts and returns

Gently turn the trimmer clockwise to minimum. Never force it. Wire as shown. Enclose both boards and all exposed connections. Keep the switch, rated battery DVM and touch-safe test points outside.

| Board | At the booster | Critical check |
| ------ | -------- | --------------- |
| J5.1 • VIN | VIN and SHDN | Link SHDN to VIN at the module. Both must switch with TP3. Never feed from TP1. |
| J5.2 • RET | Input ground | Verify continuity to TP2. |
| J7.1 • HV+ | Positive HV output | This lead carries the full booster voltage. |
| J7.2 • RET | Output return | Keep RET isolated from DGND and protective earth. |

### C   Set J7 to 125 V DC

> **To isolate** • Cut J1 first. Unplug every source and prevent reconnection. Keep the barrier in place. Wait at least one minute. From outside, verify zero at J7, the booster, supplies and all points you’ll touch. Prove the meter before and after. Recheck for returning voltage.

1. With power off clip red to J7.1 and black to J7.2. Secure the barrier. Apply J1 from outside. Expect a stable reading near the low end of the range.
2. **Cut J1 for cycling, heating, instability or above 130 V.** To raise J7, isolate first. At verified zero, turn the trimmer one small step counterclockwise. Secure the barrier, apply J1 and read J7.
3. Repeat one adjustment per shutdown until J7 reads **125 V DC**. Isolate. Restart cold, confirm about 125 V and isolate again. Never raise the voltage to test the cutoff.

**Troubleshooting** • Isolate first. A DVM can miss spikes. Use rated isolated or differential measurements to investigate. Never bypass protection.

## 18  Test the outputs on dummy loads

**Qualified personnel only • DAS and USB unplugged**

Resistors stand in for the DAS while you test each output under load. Stop for cycling, instability, J7 above 130 V, smoke, odor or excess heat. Stay outside the barrier. Never check heat by touch.

> **To isolate** • Cut J1 first. Unplug every source and prevent reconnection. Keep the barrier in place. Wait at least one minute. From outside, verify zero at J7, the booster, supplies and all points you’ll touch. Prove the meter before and after. Recheck for returning voltage.

### A   Connect one load to each wire

Isolate. Inside the barrier, connect a **150 kΩ, 1 W, ≥350 V DC** resistor from each IN wire to COM (J4.1) at the harness end. Insulate J6.2. Leave all twelve connected through the discharge check.

### B   How to start and end each run in C, D and E

1. Isolate. Set the rated battery DVM to DC volts. For the first run, clip red to J7.1 and black to J7.2. For later runs use the points listed below. Secure the barrier and power J8.
2. Join the same Wi-Fi as the Pico. Open **http://fixture-build.local/** in your browser. Wait for **All commands off**. Choose the check below. Apply J1 before tapping **Run**, except for the cold start in C.
3. **Cut J1 first and isolate** after each row in C, after each wire in D and immediately if Wi-Fi drops. STOP cannot disconnect J1.

### C   Three supply runs • Choose Supply

| Red / black clips | What to do | Expected voltage |
| ----- | ------------ | ------ |
| J7.1 / J7.2 | Read at rest, during **Run · All 12** and after release. | About 125 V each time |
| J7.1 / J7.2 | Cold start. Tap **Run · All 12** just before applying J1. | About 125 V under load. Relays release after 30 s. |
| J5.1 / J5.2 | Apply J1, then tap **Run · All 12**. | At least 3.7 V under load |

### D   One run per wire • Choose Dummy loads

For each wire from IN0 to IN11, clip red to the wire and black to COM. Select the matching channel.

1. Run **Solo**. Expect about **114 V**. Tap STOP.
2. Tap **Next** and run **Other 11**. Expect near zero. Tap STOP and check for near zero again.
3. Tap **Next** and run **All 12**. Expect about **114 V** just before release, then near zero. Cut J1 and isolate.

### E   Check discharge

At verified zero, clip red to J7.1 and black to J7.2. Power J8, then J1 with all commands off. Cut J1 and isolate. Verify J7 and the booster stay at zero. Keep R51 and R52 connected for discharge.

> **Never short J7, the booster or an input.** The ballast can overheat without tripping U11.


## 19  Connect the bench DAS last

**Qualified personnel only • Monitor stopped • USB unplugged**

The [ICP DAS M-7058D-16-G CR](https://www.icpdas.com/web/product/download/io_and_unit/rs-485/document/data_sheet/M-7058%28D%29-16_M-7059%28D%29-16_en.pdf#page=2) now takes the place of the dummy loads. For each wire, the input LED and the bit read over RS-485 should agree with the meter. Use bench wiring and recipients only.

> **To isolate** • Cut J1 first. Unplug every source and prevent reconnection. Keep the barrier in place. Wait at least one minute. From outside, verify zero at J7, the booster, supplies and all points you’ll touch. Prove the meter before and after. Recheck for returning voltage.

### A   Wire with all power removed and zero verified

1. Isolate. Remove the loads. Check the DAS model and labels. Trace each pad to its wire and connect the matching IN terminal. Check for shorts, loose strands and contact with power, chassis or RS-485.

| Wire | IN0 | IN1 | IN2 | IN3 | IN4 | IN5 | IN6 | IN7 | IN8 | IN9 | IN10 | IN11 |
| ---- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | ---- | ---- |
| Pad | J4.2 | J4.3 | J4.4 | J3.1 | J3.2 | J3.3 | J3.4 | J2.1 | J2.2 | J2.3 | J2.4 | J6.1 |

2. Connect **J4.1 COM to IN.COM1**. Insulate J6.2 (duplicate RET). Leave IN.COM2, IN12–IN15 and digital outputs unused. Keep RET separate from DO.GND, DAS power negative and logic DGND. Keep HV off power, communications and Pico terminals.
3. Wire the verified 10–30 V DC supply to **+Vs and GND**. Connect the Modbus reader to the DAS over RS-485. Recheck isolation with the meter and monitor connected.

### B   Start each run with these steps

1. Isolate. On DC volts, clip the rated DVM red to IN0 and black to IN.COM1. For each later run move red to the next input. Enclose both harness ends and the DAS terminals inside the barrier.
2. Power the DAS. Use one [Modbus reader](../../docs/engineering/hardware-bring-up.md#icr-3241w-bench-sequence) (RTU 9600 8N1, unit 1, function 02, address 0, 16 inputs). Verify all bits off. Power J8. Join the same Wi-Fi as the Pico. Open **http://fixture-build.local/** in your browser. Wait for **All commands off**. Apply J1 last. Verify all bits still off.

### C   One run per input • IN0 through IN11

Choose **DAS** and the matching channel. Require **≥100 V DC ON and ≤30 V DC OFF**.

1. Run **Solo**. Poll once the voltage settles. Only this input, LED and bit should be on. Tap STOP. Verify all three turn off.
2. Tap **Next** and run **All 12**. Expect about 114 V just before the 30 s hold ends and near zero after release. **Cut J1 first and isolate** before moving clips. Repeat B and C for the next input.

### D   Separate supply run

Use B with red on J7.1 and black on J7.2. Choose **Supply**. Expect about 125 V DC at rest and during **All 12**. Tap STOP. Verify all inputs off. Cut J1 and isolate.

> **Cut J1 and isolate** on lost connection, instability, J7 above 130 V or unexplained readings. STOP cannot disconnect J1. Keep monitoring stopped.

## 20  Check the monitor’s input names

**Qualified personnel only • Bench DAS connected • Monitor stopped**

Use the router’s station column to check input names. Use bench wiring and recipients only.

> **To isolate** • Cut J1 first. Unplug every source and prevent reconnection. Keep the barrier in place. Wait at least one minute. From outside, verify zero at J7, the booster, supplies and all points you’ll touch. Prove the meter before and after. Recheck for returning voltage.

### A   Give the router sole use of RS-485

1. Isolate. Remove meter clips. Stop the Modbus reader. Check the router’s station and RS-485 port. Connect that port to the DAS. Keep router access separate. Leave the harness in place.
2. Secure the barrier. Power the DAS, then J8. Join the same Wi-Fi as the Pico. Open **http://fixture-build.local/** in your browser. Wait for **All commands off**. Apply J1 last.
3. For each reading, run this [command](../../core/panel_input_reader.py) on the router. Look for **"ok": true**. Before the first test, every value under **inputs** should read false.

```sh
/opt/septic_monitor/etc/run -m core.panel_input_reader
```

### B   Choose Monitor • Test IN0 through IN11

In Bench Test, select IN0 and tap **Run · Solo**. Read once during the 30 s hold. Only **high_water** should be true. Tap **STOP** and read again. All inputs should be false. Repeat for IN1–IN11. An unused channel leaves all inputs false.

| IN | Lakeside | Sand Filter | IN | Lakeside | Sand Filter |
| ---- | ------------ | --------------- | ---- | ------------ | --------------- |
| 0 | high_water | high_water | 6 | control_power_ok | pump1_running |
| 1 | s2_request | redundant_off_float | 7 | panel_alarm | pump2_running |
| 2 | lead_request | control_power_ok | 8 | auto_supply | auto_supply |
| 3 | s1_request | stop_supply | 9 | Unused | s1_request |
| 4 | pump1_running | lead_request | 10 | Unused | s2_request |
| 5 | pump2_running | lag_output | 11 | Unused | Unused |

The pump inputs indicate motor current. They cannot establish rotation or flow.

### C   Lakeside only • Choose Lakeside sequence

Read after each tap. Make each change before the current hold expires or restart the sequence.

1. **Run · IN6 + IN8** • Expect control_power_ok and auto_supply.
2. **Add IN0** • Expect high_water as well. **Remove IN0** • Only high_water should clear.

**Both stations** • Tap STOP, verify all inputs off, cut J1 and isolate. Keep the monitor stopped. On failure or lost connection, cut J1 immediately and isolate. STOP cannot disconnect J1.

## 21  Confirm readiness for a monitor test

**Qualified personnel only • Bench wiring and recipients only**

The station software replaces Bench Test and drives the relays automatically. Check its standby pattern at the DAS before starting the monitor.

> **To isolate** • Cut J1 first. Unplug every source and prevent reconnection. Keep the barrier in place. Wait at least one minute. From outside, verify zero at J7, the booster, supplies and all points you’ll touch. Prove the meter before and after. Recheck for returning voltage.

### A   Leave the fixture wired

**Leave the booster, Pico and DAS harness wired in place.** The J7 wires keep the discharge resistors across the booster. With isolation and zero verified, keep the barrier in place and the J1 adapter, J8 charger and DAS supply unplugged throughout installation.

### B   Choose the station and install over USB

1. With USB unplugged, list the ports from the project’s **septic** directory.

```sh
export PATH="$PWD/bench-fixture/.venv/usb:$PATH"
mpremote devs
```

2. Connect USB. Run **mpremote devs** again. Replace COM5 with the new port. Stop if unsure.
3. Match the router. For **Lakeside**, use the commands as shown. For **Sand Filter**, change **lakeside** to **sandfilter**. Wi-Fi settings stay on the Pico.

```sh
python3 -B bench-fixture/tools/build_appliance.py --k9-outputs
python3 -B bench-fixture/tools/install_pico.py COM5 --k9-outputs --station lakeside
```

4. When installation finishes, **unplug USB** and verify zero. Keep the barrier in place.

### C   Restore power and check standby

1. Power the DAS, then J8. Leave J1 unplugged. Join the same private Wi-Fi as the Pico.
2. Open **http://lakeside.local/** or **http://sandfilter.local/** in your browser. Verify the station name, **K.9 outputs enabled** and **Inflow OFF**.
3. Apply **J1 last**. Only the DAS input LEDs listed for that station should light.

| Station | Assigned | On in standby |
| --------- | -------- | --------------- |
| Lakeside | IN0–IN8 | IN6 and IN8 |
| Sand Filter | IN0–IN10 | IN1, IN2 and IN8 |

> **If all checks pass**, give the monitor sole use of RS-485. Start it and supervise one normal pump cycle. For stale or missing readings, unexpected signals or unstable power, cut J1 and isolate. Deployment, unattended use and fault endurance remain unverified.
