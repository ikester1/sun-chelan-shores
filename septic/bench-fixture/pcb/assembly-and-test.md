# Septic Monitor Test Fixture Guide

## Septic Monitor Test Fixture Guide

The test fixture lets you simulate either of the two pumping stations in our septic system.

- **Lift Station (Lakeside)** • These pumps send wastewater uphill from our homes to the sand filter.
- **Sand Filter** • These pumps send filtered water farther uphill to the drainfield.

Use your browser to watch a tank fill and empty, run the pumps or simulate a stuck float switch.

A connected monitor responds just as it would if it were connected to the real septic system.

![Test fixture with a SETUP button above the Micro-USB socket on the left, a power adapter at the back and a cable to the input module at the front.](output/fixture-exterior.png)

| Pages | What you want to do |
| ----- | ---------------------------------------- |
| [Connections](#connections-and-controls) | Identify the cables, power supplies and lights |
| [Start and stop](#starting-and-stopping-the-test-fixture) | Start or shut down the test fixture |
| [Simulation](#using-the-fixture-to-simulate-the-septic-system) | Watch a pumping cycle or simulate a problem |
| [Experiments](#running-prepared-experiments) | Choose and run a prepared experiment |
| [Results](#saving-and-evaluating-results) | Save the results and check the monitor’s texts |
| [LLM help](#using-an-llm-to-test-a-monitor) | Ask an AI assistant to help plan, run or evaluate a test |
| [Checklist](#fixture-assembly-and-test)–[Final checks](#confirm-readiness-for-a-monitor-test) | Build and test a fixture, starting with the checklist |
| [High voltage](#where-high-voltage-appears) | Find where high voltage appears and how to disconnect power |
| [Lights](#check-the-numbered-lights) | Check the numbered lights |
| [Settings](#change-wi-fi-simulation-or-software) | Change Wi-Fi, switch simulations or update the software |
| [Case](#assembly-reference-and-case-fit)–[Board](#assembled-pcb) | Print the case, identify connections or use the actual-size drawings |

## Connections and controls

Face the fixture with the thick cable toward you. Use a browser on your phone, tablet or computer to control the fixture over Wi-Fi.

### Two power connections

- **Left side** • A USB wall charger plugs into the Micro-USB socket. It powers the fixture’s computer.
- **Back** • The rear adapter powers the circuit that sends signals through the front cable. **Plug it in last and unplug it first.**

### Follow the front cable

> **High voltage** • Wires in the front cable can carry **125 V DC** whenever the rear power adapter is plugged in, even with USB power off.

The cable goes to the monitor’s **input module**. Its numbered lights show the simulated pump and float signals. The monitor reads these signals and sends texts to the test phone.

![The browser controls the test fixture over Wi-Fi. The front cable carries signals to the unit with numbered lights. The monitor can send alerts to the same phone.](output/fixture-path.png)

| Browser page | What you can do |
| --------------- | ----------------------------------------------------------- |
| Controls | Watch the simulation and introduce problems manually. |
| Experiment | Set up a sequence of steps and run them automatically. |
| History | Review what happened and download the results. |

### What is the SETUP button for?

Use it if the fixture can no longer join your Wi-Fi. For everyday use, open the fixture’s bookmark. To switch between Lift Station and Sand Filter, see [settings](#change-wi-fi-simulation-or-software).

To simulate both at once, use two fixtures, each with its own input module and monitor.

## Starting and stopping the test fixture

Use the [tested connections](#confirm-readiness-for-a-monitor-test). Set the monitor to send texts only to your test phones.

> **If the connection drops or unexpected lights come on**, unplug the rear power adapter first and shut down. The front cable can carry **125 V DC** while that adapter is plugged in.

### Start with the rear adapter unplugged and the monitor stopped

1. Connect the USB wall charger to the socket on the left. Plug in the charger. On the same private Wi-Fi, open the fixture’s bookmark or enter the matching address in your browser.

| Simulation | Address | Standby lights |
| ---------- | ------------------- | ------------- |
| Lift Station (Lakeside) | [fixture-liftstation.local](http://fixture-liftstation.local/) | IN6 and IN8 |
| Sand Filter | [fixture-sandfilter.local](http://fixture-sandfilter.local/) | IN1, IN2 and IN8 |

If the fixture doesn’t open, type `http://` before the address.

2. Check that **Lift Station** or **Sand Filter** matches your monitor. Check the clock and look for **Fixture online**, **Fixture outputs enabled** and **Inflow OFF**. For connection problems or to change simulations, see [settings](#change-wi-fi-simulation-or-software).
3. Turn on the input module. Its power light (**PWR**) should be on and all numbered lights off. **Plug in the rear adapter last.** Only the numbered lights in the table should come on.

![Lift Station standby. IN6 and IN8 lit, all other numbered lights off.](output/das-standby.png)

*Lift Station ready to start. Look for the numbers printed beside the lights.*

4. Start the monitor. In your browser, [watch a pumping cycle](#using-the-fixture-to-simulate-the-septic-system) or [run an automatic test](#running-prepared-experiments). Stay with the fixture during the test.

### Shut down

1. If an automatic test is running, open **Experiment**, tap **Cancel experiment** and confirm. To keep a record, [save the results](#saving-and-evaluating-results). Clear any failures you added and turn inflow off.
2. Stop the monitor. **Unplug the rear adapter first**, then the USB charger and remaining power supplies. Before changing wiring, follow the [discharge procedure](#where-high-voltage-appears).

## Using the fixture to simulate the septic system

Open **Controls**. **Normal** follows the four homes’ daily water use. **Heavy usage** simulates sustained demand. Use **Accelerated** to see a pump cycle sooner.

![Lift Station display beside the inflow switch and Fail now controls. Clear removes the selected failure.](output/fixture-controls.png)

*Lift Station at 35 in (88.9 cm). The panel at right shows how to clear a simulated failure.*

### Watch a normal cycle

1. Start with both pumps in **AUTO**, the red pump selector in **ALTERNATE** and no active failures. Choose **Accelerated** and tap **Inflow OFF** to start filling.
2. Watch the water rise. When a pump starts, look under **In the tank** to see which one is running. The level should fall. Pump timers run in real time.

### Introduce a problem

Tap **Fail now**, choose the equipment and failure, then tap **Apply failure**. You can set a duration or tap **Clear** when you’re done. Watch the tank on screen, the numbered lights and any texts on the test phone.

To run several steps automatically, open **Experiment**. See [prepared experiments](#running-prepared-experiments) or [ask an AI assistant](#using-an-llm-to-test-a-monitor) to help you design a test.

Tap **Inflow ON** to stop adding water. Closing the browser leaves the fixture running. Follow the [shutdown steps](#starting-and-stopping-the-test-fixture) when you finish.

## Running prepared experiments

A **plan** lists the steps and their timing. Running the plan is an **experiment**. The fixture can, for example, simulate a pump failure for ten minutes and then restore the pump automatically.

In **Experiment**, tap **Add failure** to create a plan or **Built-in plans** to choose one below.

| Simulation | Plan | What happens |
| -------------- | ---------------- | ----------------------------------------- |
| Lift Station | High Water test | Both pumps run without moving water. The High Water signal drops out for 90 seconds, then returns. Allow 8½ hours. |
| Lift Station | 14-day trial | One day without failures, then pump, float switch and power failures followed by recovery. |
| Sand Filter | 14-day trial | After 36 hours of normal operation, the plan tests pumps, the backup pump timer, float switches and power. |

The fixture runs in real time. **Accelerated** speeds up filling only. For a faster trial, use a virtual fixture and phone in the [development simulator](#using-an-llm-to-test-a-monitor). The standalone Windows simulator has no fixture controls.

### Run the High Water test

1. Follow the [startup steps](#starting-and-stopping-the-test-fixture) for **Lift Station** with only test phones subscribed. Start with **Inflow OFF**, water at 35 in (88.9 cm), both pumps in **AUTO** and the selector in **ALTERNATE**.
2. In **Built-in plans**, tap **Load High Water test**. Check for four steps and **Heavy usage**.
3. Tap **Start experiment & inflow**. If inflow is already on, the button reads **Start experiment**. Look for **Experiment running** and note the start time.
4. Watch the numbered lights and test phone. The [High Water checks](#saving-and-evaluating-results) start after 63 minutes. Stay with the fixture while it runs.

The fixture keeps running after an experiment ends. Save results before [shutting down](#starting-and-stopping-the-test-fixture).

### Open a plan from a file

In **Experiment**, tap **Open file**. Choose a `.json` plan for your simulation and review the steps. In filenames, `lakeside` means Lift Station.

For four short tests with the development simulator, see `septic\bench-fixture\experiments`.

| File | What to check |
| ------------------------------------- | ----------------------------------------- |
| `lakeside-input-confirmation.json` | Does a brief High Water signal trigger a warning? |
| `sandfilter-alarm-confirmation.json` | Which power and low water alarms last long enough to report? |
| `lakeside-recovery-deadline.json` and `sandfilter-recovery-deadline.json` | What happens if High Water returns just as the all-clear text is due? |

## Saving and evaluating results

The fixture records the signals it tried to send. Your test phone shows which texts arrived and when.

### Save the files

Download the results before starting another experiment or unplugging the fixture. Look for the `.json` files in your browser’s downloads.

| Where | Tap | What you get |
| ------------ | ---------------------- | -------------------------------------------- |
| Experiment | **Save plan** | The steps and inflow setting. Save these before starting so you can repeat the test with **Open file**. |
| History | **Download current experiment** | The latest run since power-up, including manual changes. Download during a run for events so far, or after it ends for events through completion or cancellation. |
| History | **Download history** | All retained events, including earlier runs, manual tests and events after the plan ended. |

Keep the files and texts together by date and simulation. Note the start time and time zone. For long runs, download history periodically before older events drop out.

### Collect the monitor’s texts

Save copies or screenshots showing the sender and arrival time. Keep replies to **STATUS** separate from automatic warnings.

For [automated review](#using-an-llm-to-test-a-monitor), you can register a Google Voice number with the test monitor. Set Google Voice to forward texts to Gmail. If that option is unavailable, use another service that forwards or exports each text with its sender and arrival time.

Before a long run, check that you can retrieve a test alert. Forwarding can add a delay, so use the original text to check arrival time.

### Check the High Water test

Count from the start of the [Lift Station example](#running-prepared-experiments). Focus on these three changes even if you receive other texts. Allow time for the monitor to confirm a change and the text to arrive.

| Elapsed time | What the fixture does | What to look for on the test phone |
| --------------- | --------------------------- | --------------------------------- |
| 63 minutes | Signals High Water. | **STOP WATER USE** |
| 64 min 30 sec | Drops the High Water signal for 90 seconds. The tank is still full. | STOP stays in effect. Even permission for essential use would be premature. |
| 66 minutes | Signals High Water again. | A fresh **STOP WATER USE** warning once the monitor confirms the return. |

Compare the history with what you saw on the numbered lights or with the monitor’s input record. If you can’t establish that the signal reached the monitor, mark that check **inconclusive**.

## Using an LLM to test a monitor

An AI assistant based on a large language model (LLM) can help you plan a test, run it and check the monitor’s response.

### Start with the project

At [github.com/ikester1/sun-chelan-shores](https://github.com/ikester1/sun-chelan-shores), choose **Code**, then **Download ZIP**. In Windows, right-click the ZIP and choose **Extract All**. Open the extracted folder in the assistant.

“Read the fixture guide, experiment plans and monitor requirements.”

### Before the test

| What you want | What to ask |
| ------------------ | ------------------------------------------------- |
| Choose a plan | “Which test checks for an early all-clear?” |
| Know what to expect | “For the High Water test, what texts should arrive and when?” |
| Make a new plan | “Make a Lift Station plan file. On the next call for Pump 1, keep it from starting for five minutes.” |

Save a new plan on your phone, tablet or computer and use [Open file](#running-prepared-experiments) to review it. Decide what to check before starting. Let the plan run as written, even if a text arrives late.

### Start a test

For the development simulator on Linux or Windows Subsystem for Linux, see **Workstation session** in `septic\bench-fixture\README.md`. For a physical fixture, follow the [startup steps](#starting-and-stopping-the-test-fixture) first.

| Assistant can | What to ask |
| ------------------ | ------------------------------------------------- |
| Read the project | “Walk me through the High Water test.” |
| Run project software | “Run the Lift Station input confirmation test in the development simulator. What did the simulated phone receive?” |
| Use your browser | “Load the High Water test on my fixture. Wait for my OK before starting.” |

### Review the results

Give the assistant the [saved results](#saving-and-evaluating-results) and your observations of the numbered lights. If you share copies of texts, keep the times and replace names and phone numbers with labels.

“Compare this run with the monitor requirements. Which checks passed? What’s inconclusive?”

### Automate the end-to-end check

With the fixture history and permission to read the forwarded test messages, the assistant can compare the texts you received with those the monitor should have sent.

“Compare yesterday’s fixture history with the monitor texts in Gmail. Were any alerts or all-clears missing, early or late? Flag any uncertain times.”

## Fixture assembly and test

Build one fixture at a time. Use a separate bench with no connection to field wiring. For a finished fixture, see [startup and shutdown](#starting-and-stopping-the-test-fixture).

### Find your place

Check off each stage as you finish. To resume, start at the first unchecked row.

| Pages | Where you start | What to finish |
| ----- | ----------------- | --------------------------- |
| [Parts for the first fixture](#parts-for-the-first-fixture)–[What to bring to the bench](#what-to-bring-to-the-bench) | Parts on the desk | [  ] Sort board parts, tools and test loads. |
| [Inspect and fit the passive parts](#inspect-and-fit-the-passive-parts)–[Establish the 5 V baseline](#establish-the-5-v-baseline) | Bare board | [  ] Fit the first parts and verify 5 V. |
| [Check the voltage cutoff at 5 V](#check-the-voltage-cutoff-at-5-v)–[Check overload shutdown with the DVM](#check-overload-shutdown-with-the-dvm) | 5 V supply tested | [  ] Check shutdown, overload and recovery. |
| [Prepare the Pico at the computer](#prepare-the-pico-at-the-computer)–[Practice using the Bench Test controls](#practice-using-the-bench-test-controls) | Desk • Loose Pico | [  ] Install the fixture, try the controls and unplug USB. |
| [Fit the relays and Pico](#fit-the-relays-and-pico) | Bench • Ready to solder | [  ] Fit the Pico, wire the harness and test power. |
| [Test all twelve relays at 5 V](#test-all-twelve-relays-at-5-v)–[Check relay current and USB power](#check-relay-current-and-usb-power) | Board and harness fitted | [  ] Test each wire and relay at 5 V. Remove test leads. |
| [Where high voltage appears](#where-high-voltage-appears)–[Test the outputs on dummy loads](#test-the-outputs-on-dummy-loads) | Relay checks passed | [  ] Set the booster and test the outputs on dummy loads. |
| [Connect the bench DAS last](#connect-the-bench-das-last)–[Check the monitor’s input names](#check-the-monitors-input-names) | Bench DAS | [  ] Check bits, [lights](#check-the-numbered-lights) and the offline reader. |
| [Confirm readiness for a monitor test](#confirm-readiness-for-a-monitor-test) | All physical checks passed | [  ] Choose the simulation and verify standby. |

See [case and SETUP button](#assembly-reference-and-case-fit) and the actual-size drawings of the [bare board](#bare-pcb) and [assembled board](#assembled-pcb).

### At the bench

Use an insulating surface, eye protection and a power switch within reach. Cut power for an unexpected reading, heat, odor, smoke, cycling or a blown fuse. Resolve the cause before continuing.

### Before moving any wire, clip or trimmer

1. **Switch off J1 first.** [Unplug all connected sources](https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.333), including USB and DAS power. Prevent reconnection.
2. **If the booster is fitted**, follow the [discharge procedure](#where-high-voltage-appears). It can hold voltage after you unplug it.
3. [Check for zero volts](https://www.fluke.com/en-us/learn/blog/electrical/absence-of-voltage-testing) at every point you’ll handle. Check the meter on a known source before and after.

## Parts for the first fixture

One K.9 board uses 59 ordered parts, six resistors from stock and insulated wire. In `septic\bench-fixture\pcb`, use the parts list [BOM.csv](BOM.csv).

### If you’re printing this guide

Use Letter paper, 100% scale and long-edge duplex. Check the 100 mm or 4 in ruler on the last two pages.

### Parts for one board

- **Board** • One K.9 PCB, 150 × 110 mm (5.91 × 4.33 in).
- **DigiKey** • Match [DigiKey-order-candidate.csv](DigiKey-order-candidate.csv) to the parts list. Set aside the J1 adapter and any spare 22 µF capacitor or 1N5819 diode.
- **C11** • Use the 1 µF part for assembly. Bag the 2.2 µF spare separately.
- **Omnixie** • Set aside the NCH6300HV booster and its terminals for the high-voltage tests.

### Six resistors from stock

| Quantity | Part | Board locations |
| ---- | ----------- | ------------ |
| 3 | 10 kΩ, ¼ W, 1% | R15, R37, R49 |
| 2 | 470 kΩ, ¼ W, 1% | R14, R17 |
| 1 | 100 kΩ, ¼ W, 1% | R16 |

Reserve the two DigiKey 100 kΩ resistors for R29 and R30.

### Wiring and enclosure

- **Pico power** • Use an isolated USB-A or USB-C wall charger (regulated 5 V DC, ≥1 A) and a matching Micro-USB cable. Use a separate adapter for J1. Ports on one charger may share a return.
- **3D-printable case** • The case measures 170 × 130 × 59 mm (6.69 × 5.12 × 2.32 in). Find the base, booster carrier and lid in `septic\bench-fixture\enclosure\k9.scad`. See [printing and SETUP](#assembly-reference-and-case-fit). Use it for unpowered fit checks.
- **Wire** • Allow **10 m (33 ft)** of 22 AWG stranded wire rated ≥300 V for a 50 cm (20 in) run from the case to the DAS. Measure before cutting. The estimates allow for bends. Inch lengths round up.

| Where the wire goes | Pieces | Metric per piece | US per piece |
| ------------------ | ------ | ------------- | ------------- |
| DAS inputs and COM | 13 | 65 cm (15 cm inside) | 26 in (6 in inside) |
| Booster J5 and J7 | 4 | 20 cm | 8 in |
| [Power jumper](#fit-the-relays-and-pico) and SHDN | 1 each | 5 cm | 2 in |
| SETUP button | 2 | 15 cm | 6 in |

For a longer DAS run, add 13 times the extra distance. Include labels, sleeving, strain relief, four nylon M3 board supports, separate booster supports and a normally open momentary SETUP button.

## What to bring to the bench

### For assembly and low-voltage checks

- Soldering and ESD tools, magnifier, cutters, wire stripper, insulated jumpers, clips and two **NO INPUT** labels.
- Battery digital voltmeter (DVM) with DC volts (≥10 MΩ input), millivolts, resistance and diode ranges. Use it on battery alone.
- Windows x64 computer, Micro-USB **data** cable, private 2.4 GHz Wi-Fi and a browser. The charger cable works if it carries data and fits the computer.

### Get the software

On the Windows computer, go to [github.com/ikester1/sun-chelan-shores/releases](https://github.com/ikester1/sun-chelan-shores/releases).

**Pico** • Find **K.9 Test Fixture for Windows (Kit 1)**. Under **Assets**, click **K9-Pico-Windows.zip**. It includes MicroPython, the installer and both simulations. The **Source code** downloads omit the installer. Leave the ZIP in **Downloads** until you [prepare the Pico](#prepare-the-pico-at-the-computer).

**Router** • **Septic Monitor 1.13 (bench testing only)** cannot read the input module. When a release supports your router’s RS-485 port, download `septic_monitor.v3.tgz` under **Assets**. Keep it compressed. For installation, see **Install the Monitor Package** in `monitor_service_guide.pdf` on the same release.

### Loose resistors from your assortment

Measure each resistor before use. Use parts rated at least ¼ W.

| Value | Expected range | Where to use it |
| ----- | ------- | ------------------ |
| 220 Ω | 209–231 Ω | J5 load for [baseline](#establish-the-5-v-baseline) through [overload](#check-overload-shutdown-with-the-dvm) and [booster setup](#connect-and-set-the-omnixie) |
| 3 × 10 Ω, 1% | About 10 Ω each | 3.33 Ω for [fault](#check-the-fault-shutdown-at-5-v) and [overload](#check-overload-shutdown-with-the-dvm) tests |
| 1 kΩ | 950–1,050 Ω | 5 V feed for [cutoff](#check-the-voltage-cutoff-at-5-v) and [relays](#test-all-twelve-relays-at-5-v) |
| 4.7 kΩ | 4.6–4.8 kΩ | [Voltage cutoff](#check-the-voltage-cutoff-at-5-v) and [booster setup](#connect-and-set-the-omnixie) |
| 10 kΩ | 9.5–10.5 kΩ | [Below-trip check](#check-the-voltage-cutoff-at-5-v) and [harness test](#test-all-twelve-relays-at-5-v) |

### Equipment for the booster and DAS tests

- Cardboard and tape for the bench barrier, plus insulating guards for [exposed live parts](#where-high-voltage-appears).
- Meter, leads, clips and touch-safe test connections rated for [230 V DC](https://docs.omnixie.com/assets/products/nch6300hv/nch6300hv_datasheet_en_v1.0-final.pdf#page=2) and the expected transients. Bring a known voltage source to check the meter.
- Twelve 150 kΩ, 1 W resistors rated ≥350 V DC for the load bank.
- Bench [ICP DAS M-7058D-16-G CR](https://www.icpdas.com/en/product/M-7058D-16-G), its 10–30 V DC supply, RS-485 cable, Modbus reader that displays individual input bits and the router with monitor software.

## Inspect and fit the passive parts

**Unpowered • Component side up**   Use the finished board below to locate the parts in the table.

Orient the board with J8 and J1 at the top. The square pad marks pin 1. J5.1 means J5 pin 1. In the pcb folder, see [output/pdf/das-fixture.pdf](output/pdf/das-fixture.pdf) and [BOM.csv](BOM.csv).

![KiCad component view of Rev K.9 with the USB port on the left](output/das-fixture-top.png)

1. Check the 150 × 110 mm (5.91 × 4.33 in) outline, four holes, antenna opening and twelve slots. Stop for damaged plating, debris, missing slots or shorts. Check USB clearance. Try the nylon supports, then remove them.
2. Measure each group. Fit the shortest parts first. Center each part, solder it and trim the leads. Keep the slots clear.

| Fit now | Values and checks |
| --------- | --------------------- |
| R10, R14, R16, R17 | 620 Ω, 470 kΩ, 100 kΩ, 470 kΩ respectively. All four affect timing. |
| R15, R37, R49, R50 | First three 10 kΩ each. R50 is 243 Ω, 1%. |
| R29, R30, R31 | Two 100 kΩ, then 1.82 kΩ, all specified 1% parts. |
| R59–R70, R71–R82 | Twelve 390 Ω, then twelve 15 kΩ, 2 W. Leave air around the larger bodies. |
| F1 | 1 A fast axial fuse. Check continuity. |

3. Inspect both sides for misplaced parts, solder bridges and poor joints.

## Check the power paths before the ICs

**Unpowered • Meter set to ohms**   Touch the probes together to see what a good copper connection reads. Allow for part tolerance and meter error.

### Check resistance and continuity at the empty pads

1. Measure **J7.1 to TP5** through R29 and R30. Expect 198–202 kΩ. Check TP5 to TP2 through R31 for 1.802–1.838 kΩ.
2. Measure and fit R51 and R52 (47.5 kΩ each, 1%, 0.6 W). J7.1 to J7.2 should now read about **64.6 kΩ** (64.0–65.2 kΩ rounded). The 95 kΩ discharge chain now parallels the 201.82 kΩ divider.
3. On U11, measure between pads 4 and 3. Expect **243 Ω** (240.57–245.43 Ω). Check continuity from pads 5 and 7 to TP1, pads 6 and 8 to TP3, and pad 1 to TP7. On U8, check pads 1 and 7 to TP7, pad 2 to TP5, and pads 3 and 6 to TP4.
4. TP2 must reach J1.2, J5.2, J7.2, J4.1 and J6.2. J8.2 must reach U2.3. Check for open circuit from each J8 pad to each J1 pad, TP2 and J7.1. Check that U2.40 reads open to U2.39 and J8.1. Check for supply shorts and solder across the slots.
5. From J7.1 to pad 4 (lower right) of each relay, expect **14.25–15.75 kΩ**. Each pad 3 (lower left) should connect to just one harness pad. In order from K1 to K12, these are J4.2, J4.3, J4.4, J3.1, J3.2, J3.3, J3.4, J2.1, J2.2, J2.3, J2.4 and J6.1.

### Fit the capacitors and reference

| Location | With J1 at the top and the components facing you |
| ------ | ------------------------ |
| C2, C6, C20, C24 | Fit four 100 nF ceramics, either orientation. |
| C18 | **1 nF, 50 V**, either orientation. |
| C11 | Fit 1 µF FG28X5R1H105KRT00. Either orientation. |
| C1, C3 | 22 µF, 25 V each. Positive on the left. Negative stripe to the right. |
| U10 | [TI LM385BZ-1.2/NOPB](https://www.ti.com/lit/ds/symlink/lm385-1.2-n.pdf#page=1). Space leads 2.54 mm (0.100 in) apart. **Flat toward J1**, curve toward J7. Check pins left to right, RET, REF, unused. |

### Test and fit Q5

1. Hold the [SUP70101EL-GE3](https://www.vishay.com/docs/77632/sup70101el.pdf) with the marking facing you and leads down. From left to right the leads are gate, drain and source. The tab connects to the drain.
2. Use ESD precautions. Temporarily link gate to source. In diode mode, expect conduction with red on drain and black on source, then an open circuit with the probes reversed.
3. Remove the link. Fit Q5 with the tab toward the top edge and the lead shoulders above the holes. Check gate to RET, drain to F1 and source to TP1. Insulate the tab from the mounting hardware.

## Establish the 5 V baseline

**J1 only • Meter on DC volts**   Check the supply and reference, then test U11 under a light load. Use ≥10 MΩ input for TP6. Unplug J1 and verify zero before moving clips.

### A   Check the supply and reference

1. Clip the meter to the loose leads of the floating Phihong 5 V, 2 A adapter. Power it, check for 4.75–5.25 V and mark polarity. Unplug and verify zero. Q5 cannot limit excess voltage.
2. Solder the positive lead to J1.1 and the return to J1.2. Restrain the cable. Check continuity from J1.1 through F1 to the Q5 drain. Inspect for solder bridges.
3. Clip **black to TP2** and **red to TP4**. Plug in J1. Expect **1.235 V** ([1.223–1.247 V near 25 °C](https://www.ti.com/lit/ds/symlink/lm385-1.2-n.pdf#page=3)). Unplug J1 and verify zero. If TP4 is out of range, check U10 orientation and R37.
4. Move red to **TP1**. Plug in J1. Expect 4.75–5.25 V. Unplug J1 and verify zero.

### B   With power off, fit both ICs and the test load

1. Verify that U11 is marked **MIC2545A-1YN**. The **-1** identifies the required enable polarity.
2. Fit U8 (LM393P) and U11, notches left, pin 1 lower left. Check all 16 joints and the C2–R49–U11 gaps.
3. Connect **220 Ω, ¼ W or larger** across J5.1 and J5.2.

### C   Check the six test points

Clip **black (COM) to TP2**. Use this sequence for each row.

1. With J1 unplugged and zero verified, clip red (V) to the point in the first column.
2. **Plug in J1. Wait at least 2 seconds.** Compare the steady reading with the table.
3. **Unplug J1 and verify zero** after each reading.

| Red clip | Expected DC voltage relative to TP2 |
| ------- | ------------------------- |
| TP1 • P5 | Near J1 input, 4.75–5.25 V |
| TP3 • VIN | Within 0.10 V of TP1 |
| TP4 • REF | About 1.235 V, within the range in A |
| TP5 • VSENSE | Close to 0 V with J7 open |
| TP6 • TIMER | Rises toward the TP1 voltage after startup |
| TP7 • EN | Near TP1. ON ≥2.4 V, OFF ≤0.8 V. |

> If VIN stays low, pulses or sags, check P5, REF, U11 type and orientation, R50 and EN.

## Check the voltage cutoff at 5 V

**J1 only • 220 Ω across J5**   Check the divider at 5 V, then simulate an overvoltage at TP5 to check shutdown and recovery.

### One power cycle per reading

With J1 unplugged and zero verified, clip black to TP2. Fit the test resistor, set the range and clip red to the measurement point. Apply J1, wait 2 seconds and read. **Unplug J1 and verify zero** before changing a resistor, clip or range.

### A   Check the divider

1. Connect **TP1 through 1 kΩ to J7.1**. Use insulated leads. J7.2 already connects to TP2.
2. Clip red to J7.1 and take the first reading in DC volts. For the second run move red to TP5 and use DC millivolts. Keep the 1 kΩ resistor in place for both readings.

| Red clip | Expected |
| ------ | -------------------- |
| J7.1 | Just below TP1, about 4.92 V for a 5 V supply |
| TP5 | About 9.02 mV per volt at J7.1, about 44 mV at 4.92 V |

Divide TP5 in mV by J7.1 in V. Expect 8.84–9.20 mV/V. If outside this range, stop and check the resistors and meter accuracy.

3. Remove the 1 kΩ feed.

### B   Simulate a high voltage and check recovery

Return to DC volts. Connect the indicated resistor between **TP1 and TP5**, then measure TP5, TP7 and TP3 on separate power cycles. For the last row remove the test resistor and repeat the three measurements.

| TP1 to TP5 | TP5 sense | TP7 enable | TP3 output |
| --------- | ------- | ------- | --------- |
| 10 kΩ | About 0.77 V | ≥2.4 V | Within 0.10 V of TP1 |
| 4.7 kΩ | About 1.39 V | ≤0.8 V | Below 0.10 V |
| Remove the 4.7 kΩ | Near zero | ≥2.4 V | Within 0.10 V of TP1 |

U11 switches off when TP5 rises above the 1.235 V reference. With J1 unplugged and zero verified, remove the test leads. Keep the J5 load fitted.

> **Stop if TP3 fails to turn off or recover.**

## Check the fault shutdown at 5 V

**J1 only • 220 Ω across J5**   A jumper simulates the low fault signal from U11. Check that the timer shuts off J5 and resets when the jumper is removed.

### A   Identify the fault signal

1. Unplug J1 and verify zero. Face the component side with J1 at the top.
2. Locate R10. Verify continuity from its **right lead** to U11 pin 2 (FLAG_N) and from its left lead to TP6. Check for about 620 Ω across R10.
3. Set the meter to DC volts. Clip black to TP2.

### B   Check shutdown and recovery

Use a separate power cycle for each reading. Wait 2 seconds after applying J1. Unplug J1 and verify zero before moving a clip or jumper.

1. **Normal** • Clip red to TP3. Expect about 5 V.
2. **Fault** • Jumper the **right lead of R10 to TP2**. Grounding the other end would bypass R10. Measure TP3, TP6 and TP7 using the middle column.
3. **Recovery** • Remove the jumper and repeat the three readings.

| Red clip | Fault jumper fitted | After jumper removal |
| ------- | ------------- | ----------------- |
| TP3 • VIN | Below 0.10 V | Within 0.10 V of TP1 |
| TP6 • TIMER | Near zero | Near TP1 |
| TP7 • EN | ≤0.8 V | ≥2.4 V |

4. Unplug J1, verify zero and remove the meter clips.

### C   Prepare the overload resistor for the next test

1. On the bench, connect **three 10 Ω, ¼ W resistors in parallel**. Solder all left ends to one short 22 AWG lead and all right ends to another. Leave air between the bodies.
2. Measure across the leads and subtract the meter lead resistance. Expect **3.33 Ω**. Set the assembly aside.

## Check overload shutdown with the DVM

**J1 only • DC volts • Red in V and black in COM**   Measure the voltage drop across U11. Near zero means it’s passing power. Nearly 5 V means it has switched off. Use a fixed range covering 5 V if available.

### A   Check normal operation

1. Unplug J1 and verify zero. With **220 Ω** across J5, clip **red to TP1 and black to TP3**.
2. Apply J1. A brief 5 V reading at startup is normal. After 2 seconds expect **less than 0.10 V**. Unplug J1 and verify zero.

### B   Check shutdown under load

> **The resistors can burn if the cutoff fails.** Put them on a nonflammable insulating surface behind a heat-resistant bench shield. Wear eye protection. Keep the switch within reach and cut power at once for heat, odor or smoke.

1. At J5, replace the 220 Ω resistor with the [**3.33 Ω** load](#check-the-fault-shutdown-at-5-v).
2. Apply J1 for **one second at most**. Look for **nearly 5 V** through the end of that second. Switch off, unplug J1 and verify zero.

Ignore the initial flash of 5 V. If the reading is unclear, stop. **Do not extend the test to wait for the meter.**

### C   Look for signs of automatic retry

1. After verifying zero, let the load cool. Remove it and check for about 3.33 Ω. Stop if damaged or the resistance has changed. Refit it across J5.
2. Return to **DC volts**. Clip **red to TP6 and black to TP2**. Apply J1 for **one second at most**, then switch off. Expect roughly **1 V**, possibly fluctuating, as the timer charges and discharges.

### D   Measure the output at J5 after removing the overload

1. Unplug J1 and verify zero. Remove the overload and refit **220 Ω**. Clip **red to TP3 and black to TP2**. Apply J1 for 2 seconds. Expect about **5 V**.
2. Unplug J1, verify zero and remove the load and leads.

A fluctuating TP6 reading can indicate that U11 is trying to restart. Exact current and timing require waveform measurements.

## Prepare the Pico at the computer

**Windows x64 • Loose Pico 2 WH • Pins bare**   Start with the Pico unplugged. If Bench Test already works on your Wi-Fi, go to [Bench Test practice](#practice-using-the-bench-test-controls).

### A   Open the Windows kit

1. Disconnect other Picos. Close Thonny or any program using the USB port. Have your Wi-Fi name and password handy.
2. In File Explorer, open **Downloads** and find **K9-Pico-Windows.zip**. If you need the kit, follow the [download steps](#what-to-bring-to-the-bench).
3. Right-click the ZIP. Choose **Extract All**, then **Extract**. Open the new folder. Windows may hide the endings **.zip**, **.uf2** and **.cmd**.

### B   Plug the Pico into the computer and copy MicroPython

1. Plug the Micro-USB end of a **data cable** into the loose Pico.
2. Press and hold **BOOTSEL** beside the Pico’s USB socket.
3. **While holding BOOTSEL, plug the other end into a USB port on the computer.**
4. In File Explorer, look under **This PC**. Release **BOOTSEL** when the **RP2350** drive appears.
5. In the extracted folder, right-click **RPI_PICO2_W-20260824-v1.29.0.uf2** and choose **Copy**. Open **RP2350** and press **Ctrl+V**.
6. Keep the cable connected. The drive disappears as the Pico restarts.

### C   Load the fixture software

1. Go back to the extracted folder. Double-click **Install Fixture.cmd**.
2. The window asks **Install Fixture on COM8?** The number can vary. Type **YES** and press **Enter**.
3. When **Fixture installed** appears, press a key to close the window. Keep USB connected and join **fixture-build** within five minutes. Continue with [Wi-Fi setup](#connect-the-pico-to-your-wi-fi).

### If installation stops

| What you see | What to do |
| ------- | ------------------ |
| No RP2350 drive | Unplug the cable at the computer. Check that it carries data. Repeat B from step 2. |
| No installer window | Open the extracted folder. Keep the **support** folder beside the installer. |
| Connect just one Pico | Wait a few seconds after the drive disappears. Check that only this Pico is connected. Repeat C without pressing BOOTSEL. |
| Unexpected board or program | Check that the connected board is the intended Pico 2 WH before retrying. |

## Connect the Pico to your Wi-Fi

Leave the Pico plugged into the computer for power. Use a phone, tablet or computer with Wi-Fi and a web browser for the rest of setup.

### A   Join the Pico’s temporary network

1. Open your device’s Wi-Fi settings. On an iPhone or iPad, open **Settings** and tap **Wi-Fi**. Join **fixture-build**. No password is needed. Stay connected even if your device reports no internet.
2. If **Bench Test Wi-Fi setup** doesn’t open automatically, enter **http://192.168.4.1/** in your browser.

### B   Give the Pico your private Wi-Fi details

The temporary network is open. Work in a private location because anyone nearby could read the password you enter.

3. Under **2.4 GHz network**, choose your private Wi-Fi. If it’s missing, type its name instead. Enter the password under **Wi-Fi Password** and select **Connect and restart**.
4. Stay on **fixture-build** while the Pico checks the connection. If the form shows an error, correct it and try again. Look for **Wi-Fi verified. Settings saved.** The Pico restarts and the temporary network disappears.

### C   Open the controls on your private Wi-Fi

5. Check that your device has rejoined the private network you chose for the Pico. If needed, select it in Wi-Fi settings.
6. Open **[fixture-build.local](http://fixture-build.local/)** in your browser. Check that **Bench Test** and **All test signals off** stay on screen.
7. Use your browser’s bookmarks or favorites menu to save this page as **Bench Test**. Keep the Pico plugged in for [Bench Test practice](#practice-using-the-bench-test-controls).

### If you get stuck

- **Setup timed out before you saved Wi-Fi.** Unplug the Pico and plug it back in without pressing BOOTSEL. Join **fixture-build** again.
- **The controls don’t appear.** On your private Wi-Fi, try typing `http://` before the address. If needed, use the Pico’s IP address from your router’s device list.
- **A command is already on at startup.** Unplug USB. Resolve the problem before soldering.

## Practice using the Bench Test controls

**Loose Pico • USB only • Pins bare**   Practice selecting a channel and check that the Pico turns the signal off when the timer runs out.

### Choose a wire to test

If resuming, plug in the loose Pico without pressing BOOTSEL. Join the same private Wi-Fi and open **[fixture-build.local](http://fixture-build.local/)**. Start with **All test signals off**.

Set **Check** to **Harness** and **Monitor input** to **IN3**. Look for **K4** and **R62**, the relay and its LED resistor. Selecting a channel leaves all test signals off.

### Try the controls

| What you do | What you should see |
| ----------------- | ------------------------- |
| 1. Tap **Run · Solo**. | **Sending test signals** appears with a countdown. Only **IN3** is listed. |
| 2. Tap **Stop all test signals** before the timer expires. | **All test signals off** returns immediately. The start button now reads **Repeat · Solo**. |
| 3. Tap **Repeat · Solo**. Let the countdown finish. | IN3 comes on again. After 30 seconds the Pico clears the command on its own. |
| 4. Tap **Next**. | The pattern changes to **Other 11**. IN3 stays selected. All commands are still off. |
| 5. Tap **Run · Other 11**. | The list shows every channel except IN3. |
| 6. Tap **Stop all test signals**, then **Back**. | The pattern returns to **Solo**. Check for **All test signals off**. |

### Finish at the computer

With **All test signals off**, unplug USB. The Pico keeps its Wi-Fi settings. Resolve any differences before soldering. From here on, **STOP** means **Stop all test signals**.

### Take these to the bench

- Pico, drivers, relays, 5 cm (2 in) of insulated wire, labeled harness wire, soldering tools and cable restraints.
- USB wall charger, matching Micro-USB cable, Wi-Fi device and J1 adapter.
- Battery DVM, insulated clips and jumpers, 1 kΩ and 10 kΩ resistors.

## Fit the relays and Pico

**J1 and USB unplugged • Verify zero**   If updating an older assembly, follow the [isolation steps](#fixture-assembly-and-test). Remove the old J8 cable and any fitted D2 and C5.

### A   Fit the parts • Component side up, J8 at the top

1. Fit U3 and U4 with notches left. Fit K1–K12 across the slots, pin 1 upper right. Check pins 3 and 4 for bridges. Clear the slots.
2. Fit U2 last. Face USB left, GP0 lower left and the antenna over the opening. Inspect both rows.

### B   Solder the permanent power jumper

![K.9 with USB at left. Leave D2 and C5 empty and fit C6. Flip left to right. Wire the rightmost upper Pico pin 40 to square J8.1. Avoid pin 39 and round J8.2.](output/usb-power.png)

1. Cover the old J8 power ratings on both sides with **NO INPUT**. Once the wire is in place, power applied at J8 would feed back into the USB port.
2. Flip the board as shown. Trim the 5 cm (2 in) wire to fit and strip just the ends. Solder it from **Pico pin 40 (VBUS)** to **square pad J8.1**. Keep it flat and clear of the screw and standoff. Check for bridges to pin 39 or J8.2.
3. Check continuity from U2.40 to J8.1 and U2.3 to J8.2. Reject a short from VBUS to ground or pin 39 (the Pico diode can conduct one way). Each J8 pad must read open to J1.1, J1.2, TP2 and J7.1.

### C   Attach the harness

Check the run to the DAS before cutting the [13 wires](#parts-for-the-first-fixture). Label both ends. Solder IN wires as shown and COM to **J4.1**. Restrain both ends.

| Wire | IN0 | IN1 | IN2 | IN3 | IN4 | IN5 | IN6 | IN7 | IN8 | IN9 | IN10 | IN11 |
| ---- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | ---- | ---- |
| Pad | J4.2 | J4.3 | J4.4 | J3.1 | J3.2 | J3.3 | J3.4 | J2.1 | J2.2 | J2.3 | J2.4 | J6.1 |

### D   Check USB power with J1 unplugged

Clip the battery DVM to J8.2 (black) and J8.1 (red). Connect the Pico to the wall charger. Restrain the cable. Power the charger. Expect **4.75–5.25 V DC**. Reopen **[fixture-build.local](http://fixture-build.local/)** on the same Wi-Fi and check **All test signals off**. Unplug the charger at the outlet and verify zero.

## Test all twelve relays at 5 V

**Start unpowered • No computer USB**   The temporary 5 V feed lets you check for crossed wires. Each relay should switch just its own wire.

> **STOP leaves J1 powered.** If Wi-Fi drops or a reading is wrong, cut J1 first. Unplug both supplies and verify zero before touching wiring.

### A   Connect the temporary feed with power off

1. Unplug J1 and the USB charger. Verify zero. Keep the power switch within reach.
2. Connect **TP1 through 1 kΩ to J7.1** with insulated leads. Leave this connection in place for all twelve wires. Set the battery DVM to DC volts.

### B   Test one wire • Begin with IN0

1. With power off and zero verified, connect **10 kΩ** between the selected wire and COM (J4.1) at the far end of the harness. Insulate the other eleven wires individually.
2. Clip red to that wire and black to harness COM. Leave both clips in place for all four rows.
3. Power the Pico from the USB charger alone. Wait for the Pico to rejoin the private lab Wi-Fi.
4. Join that network on your device. Open **[fixture-build.local](http://fixture-build.local/)** in your browser. Reload after each power cycle. Wait for **All test signals off**.
5. Set **Check** to **Harness** and **Monitor input** to the wire you’re measuring. For the first wire, choose **IN0**. With **Solo** selected, apply J1 last.

| In Bench Test | Meter across the 10 kΩ resistor |
| ------------------ | ---------------------- |
| Before Run | Near zero |
| Tap **Run · Solo** | About 1.9 V (typically 1.7–2.1 V) |
| Tap **STOP**, then **Next**, then **Run · Other 11** | Near zero while the other eleven are on |
| Tap **STOP** | Near zero |

Read the meter during the 30-second countdown. Tap **Repeat** if you need another reading.

### C   Move to the next wire

Cut J1 first. Unplug J1 and the USB charger and verify zero. Move the 10 kΩ resistor and red clip to the next wire. Leave black on COM. Repeat B for IN1 through IN11, changing **Monitor input** each time.

### D   Remove the temporary feed

After IN11, cut J1 first. Unplug both supplies and verify zero. Remove the **1 kΩ feed**, **10 kΩ load** and all test leads.

## Check relay current and USB power

**Pico on wall charger only • J1 unplugged**   Measure the voltage across each 390 Ω resistor to check the relay LED current. Use the battery DVM on DC volts.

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

1. Unplug the USB charger and verify zero. Clip red and black to opposite ends of the 390 Ω resistor. Start with R59 for IN0.
2. Power the USB charger. Join the same private Wi-Fi as the Pico. Open **[fixture-build.local](http://fixture-build.local/)** in your browser. Wait for **All test signals off**. Choose **LED current** and the matching IN number.

| In Bench Test | Voltage across the same resistor |
| -------------- | -------------------- |
| Tap **Run · Solo** | About 2.7 V |
| Tap **STOP**, **Next**, then **Run · All 12** | About 2.7 V. Check again just before the 30 s hold ends. |

3. Tap **STOP**. Use the magnitude of each reading. With 1% resistors, **2.0–3.8 V** passes. Outside that range, stop and calculate current in mA as volts × 1000 ÷ measured ohms. Expect **5–10 mA**.
4. Unplug the USB charger and verify zero before moving clips. Repeat for R60–R70, selecting the matching channel.

### B   Does the charger hold its voltage with all relays on?

At verified zero clip red to J8.1 and black to J8.2. Power the charger. Reload Bench Test. Check **4.75–5.25 V** with all test signals off and again during **Supply • All 12**. Watch for resets, lost Wi-Fi or heating at the Micro-USB plug. Tap STOP, unplug the charger and verify zero.

Remove the meter. If the voltage falls outside the range, check the cable, charger and jumper from Pico pin 40 to J8.1.

## Where high voltage appears

**All power off • Booster disconnected**   Proceed after the protection tests and all twelve relay checks pass. See the [checklist](#fixture-assembly-and-test).

![K.9 component side, USB left. The striped band across the bottom marks both faces from the relay row through the harness pads and J7. Include the separate booster and far end of the harness.](output/high-voltage.png)

### What stays live

J1 alone can restart the booster. J7 and the large resistors can carry **125 V DC** with the Pico off or **All test signals off**. A closed relay sends voltage to the far end of its wire. The stripes apply to both board faces.

### Guard the bench before applying power

Fold a strip along the bottom of the **cardboard barrier** to make a foot. Tape the foot to the insulated bench around the test area. Keep the cardboard clear of the boards, hot parts and vents. Leave the DAS lights visible.

Secure [insulating guards](https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.303) over exposed live parts on both boards, both harness ends and the load bank or DAS terminals so a hand or dropped tool cannot reach them.

Keep the switch, meter and shrouded test sockets outside. Keep protective earth intact. Check [meter and accessory ratings](https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.334) for 230 V DC, common-mode voltage and transients.

### How to isolate before reaching inside

1. **Cut J1 first.** Unplug all sources. Prevent reconnection. Keep J7 wired. Wait at least one minute.
2. Through the test points, verify zero at J7, the booster, supplies and every point you’ll touch. Prove the meter on a known source before and after. Recheck for returning voltage.
3. If voltage remains or returns, keep the guards in place. Never short the terminals to discharge.

## Connect and set the Omnixie

**DAS and Pico USB unplugged**   Check both wire pairs before connecting the booster. It takes 5 V from J5 and feeds 125 V DC to J7.

### A   Prepare the leads • Booster disconnected

1. Unplug all sources and verify zero. Check the Omnixie [NCH6300HV manual](https://docs.omnixie.com/nch6300hv.html) and labels. Mount the board on four nylon M3 supports and the booster on separate nylon supports.
2. Route the [J5 and J7 pairs](#parts-for-the-first-fixture) and trim to fit. Solder them to the board. Clear the antenna, isolation boundary, slots and hot parts. Sleeve, restrain and tug-test. Insulate free ends.
3. **J5 cutoff** • Fit 220 Ω across the free ends. Clip red to J5.1, black to J5.2. Apply J1 alone. Expect +5 V DC. Unplug J1 and verify zero. Fit 4.7 kΩ from TP1 to TP5 to trip the cutoff. Reapply J1. Expect below 0.10 V. Unplug J1 and verify zero. Remove resistors and clips.
4. **J7 wiring** • With only the new pair attached, measure across its free ends. Expect about **64.6 kΩ** through the divider and discharge resistors. Return to DC volts.

### B   Connect at verified zero • Check polarity, shorts and returns

Gently turn the trimmer clockwise to minimum. Wire as shown inside the [barrier](#where-high-voltage-appears).

| Board | At the booster | Critical check |
| ------ | -------- | --------------- |
| J5.1 • VIN | VIN and SHDN | Link SHDN to VIN at the module. Both must switch with TP3. Never feed from TP1. |
| J5.2 • RET | Input ground | Verify continuity to TP2. |
| J7.1 • HV+ | Positive HV output | This lead carries the full booster voltage. |
| J7.2 • RET | Output return | Keep RET isolated from DGND and protective earth. |

### C   Set J7 to 125 V DC

> **Before reaching inside** • Cut J1 first. Unplug all sources. Wait at least one minute and verify zero from outside. See [discharge steps](#where-high-voltage-appears).

1. With power off clip red to J7.1 and black to J7.2. Secure the guards. Apply J1 from outside. Expect a stable reading near the low end of the range.
2. **Cut J1 for cycling, heating, instability or above 130 V.** To raise J7, isolate first. At verified zero, turn the trimmer one small step counterclockwise. Secure the guards, apply J1 and read J7.
3. Repeat one adjustment per shutdown until J7 reads **125 V DC**. Isolate. Restart cold, confirm about 125 V and isolate again. Never raise the voltage to test the cutoff.

**Troubleshooting** • A DVM can miss spikes. Isolate before connecting rated isolated or differential test equipment.

## Test the outputs on dummy loads

**DAS and computer USB unplugged**

Resistors stand in for the DAS. Cut J1 for cycling, instability, excess heat or a reading above 130 V at J7.

> **Before reaching inside** • Cut J1 first. Unplug all sources. Wait at least one minute and verify zero from outside. See [discharge steps](#where-high-voltage-appears).

### A   Connect one load to each wire

Isolate. Inside the barrier, connect a **150 kΩ, 1 W, ≥350 V DC** resistor from each IN wire to COM (J4.1) at the harness end. Insulate J6.2. Leave all twelve connected through the discharge check.

### B   How to start and end each run in C, D and E

1. Isolate. Set the rated battery DVM to DC volts. For the first run, clip red to J7.1 and black to J7.2. For later runs use the points listed below. Secure the guards and power the USB charger.
2. Join the same Wi-Fi as the Pico. Open **[fixture-build.local](http://fixture-build.local/)** in your browser. Wait for **All test signals off**. Choose the check below. Apply J1 before tapping **Run**, except for the cold start in C.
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

At verified zero, clip red to J7.1 and black to J7.2. Power the USB charger, then J1 with all test signals off. Cut J1 and isolate. Verify J7 and the booster stay at zero.

> **Never short J7, the booster or an input.** The ballast can overheat without tripping U11.

## Connect the bench DAS last

**Monitor stopped • No computer USB**

The [ICP DAS M-7058D-16-G CR](https://www.icpdas.com/web/product/download/io_and_unit/rs-485/document/data_sheet/M-7058%28D%29-16_M-7059%28D%29-16_en.pdf#page=2) replaces the loads. Match each input LED and RS-485 bit to the meter. Use bench wiring and recipients only.

> **Before reaching inside** • Cut J1 first. Unplug all sources. Wait at least one minute and verify zero from outside. See [discharge steps](#where-high-voltage-appears).

### A   Wire with all power removed and zero verified

1. Isolate. Remove the loads. Check the DAS model and labels. Trace each pad to its wire and connect the matching IN terminal. Check for shorts, loose strands and contact with power, chassis or RS-485.

| Wire | IN0 | IN1 | IN2 | IN3 | IN4 | IN5 | IN6 | IN7 | IN8 | IN9 | IN10 | IN11 |
| ---- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | ---- | ---- |
| Pad | J4.2 | J4.3 | J4.4 | J3.1 | J3.2 | J3.3 | J3.4 | J2.1 | J2.2 | J2.3 | J2.4 | J6.1 |

2. Connect **J4.1 COM to IN.COM1**. Insulate J6.2 (duplicate RET). Leave IN.COM2, IN12–IN15 and digital outputs unused. Keep RET separate from DO.GND, DAS power negative and logic DGND. Keep HV off power, communications and Pico terminals.
3. Wire the verified 10–30 V DC supply to **+Vs and GND**. Connect the Modbus reader to the DAS over RS-485. Recheck isolation with the meter and monitor connected.

### B   Start each run with these steps

1. Isolate. On DC volts, clip the rated DVM red to IN0 and black to IN.COM1. For each later run move red to the next input. Guard both harness ends and the DAS terminals.
2. Power the DAS. Use one [Modbus reader](../../docs/engineering/hardware-bring-up.md#icr-3241w-bench-sequence) (RTU 9600 8N1, unit 1, function 02, address 0, 16 inputs). Verify all bits off. Power the USB charger. On private Wi-Fi open **[fixture-build.local](http://fixture-build.local/)**. Wait for **All test signals off**. Apply J1 last. Recheck all bits off.

### C   One run per input • IN0 through IN11

Choose **DAS** and the matching channel. Require **≥100 V DC ON and ≤30 V DC OFF**.

1. Run **Solo**. Poll once the voltage settles. Only this input, LED and bit should be on. Tap STOP. Verify all three turn off.
2. Tap **Next** and run **All 12**. Expect about 114 V just before the 30 s hold ends and near zero after release. **Cut J1 first and isolate** before moving clips. Repeat B and C for the next input.

### D   Separate supply run

Use B at J7.1 / J7.2. Choose **Supply**. Expect about 125 V DC at rest and during **All 12**. Tap STOP. Verify release. Cut J1 and isolate. Remove clips at zero. Next, tap **Check DAS wiring** in Bench Test and [check the numbered lights](#check-the-numbered-lights).

> **Cut J1 and isolate** on lost connection, instability, J7 above 130 V or unexplained readings. STOP cannot disconnect J1. Keep monitoring stopped.

## Check the monitor’s input names

**Bench DAS connected • Monitor stopped**

**With monitor 1.13, stop after the [light check](#check-the-numbered-lights).** Resume with compatible [router software](#what-to-bring-to-the-bench). Use your monitor’s column below. After switching simulations, use [individual tests](#change-wi-fi-simulation-or-software).

> **Before reaching inside** • Cut J1 first. Unplug all sources. Wait at least one minute and verify zero from outside. See [discharge steps](#where-high-voltage-appears).

### A   Give the router sole use of RS-485

1. Isolate. Remove meter clips. Stop the Modbus reader. Match the router to the simulation. Connect its RS-485 port to the DAS. Keep router access separate and the harness in place.
2. Secure the guards. Power the DAS, then the USB charger. Join the same Wi-Fi as the Pico. Open **[fixture-build.local](http://fixture-build.local/)** in your browser. Wait for **All test signals off**. Apply J1 last.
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

## Confirm readiness for a monitor test

**Bench wiring and recipients only • Monitor stopped**

Continue after the [monitor input checks](#check-the-monitors-input-names) pass. Monitor software 1.13 cannot start monitoring. The [fixture software](#prepare-the-pico-at-the-computer) supports both Lift Station and Sand Filter.

> **Before reaching inside** • Cut J1 first. Unplug all sources. Wait at least one minute and verify zero from outside. See [discharge steps](#where-high-voltage-appears).

### A   Choose the simulation

1. Isolate. Leave J7 wired for discharge. Keep J1 and DAS power unplugged. Secure the guards and power only the Pico from the wall charger.
2. On private Wi-Fi open **[fixture-build.local](http://fixture-build.local/)**. Check **All test signals off**. End any guided check. Tap **Complete qualification**.
3. Choose **Lift Station (Lakeside)** or **Sand Filter** to match the router. Tick the box and tap **Commission fixture**.
4. Wait for the Pico to restart. It keeps Wi-Fi and starts the simulation with inflow off. Standby sends signals even with the browser closed. Keep J1 unplugged.

### B   Save one bookmark for operation and service

| Simulation | Open after restart | Assigned | On in standby |
| ------ | -------------- | ----- | ------ |
| Lift Station | [fixture-liftstation.local](http://fixture-liftstation.local/) | IN0–IN8 | IN6 and IN8 |
| Sand Filter | [fixture-sandfilter.local](http://fixture-sandfilter.local/) | IN0–IN10 | IN1, IN2, IN8 |

1. Open the matching address. If the fixture doesn’t open, type `http://` before the address or use the Pico’s IP address from your router’s device list. Check the simulation name, **Fixture outputs enabled** and **Inflow OFF**. Replace your build bookmark.
2. Power the DAS. Check PWR and verify all input lights off. Apply **J1 last**. Only the standby inputs in the table should light. On a mismatch cut J1 and isolate.
3. Give the monitor sole use of RS-485. Start it and supervise a [normal pumping cycle](#using-the-fixture-to-simulate-the-septic-system). For stale or missing readings, unexpected signals or unstable power, cut J1 and isolate.

### C   For later tests

Use [**Test Fixture**](#check-the-numbered-lights) to check the lights. It keeps the current simulation and history. See [settings](#change-wi-fi-simulation-or-software) for Wi-Fi, simulation changes and updates. Stay at the bench during powered tests.

## Check the numbered lights

This test keeps your choice of Lift Station or Sand Filter and your history. You can also use it during assembly after [connecting the input module](#connect-the-bench-das-last).

### A   Start with the rear power adapter unplugged

1. If the simulation is running, follow the [shutdown steps](#starting-and-stopping-the-test-fixture). Turn on the input module and plug in the USB wall charger. Check **PWR**.
2. **Finished fixture** • Open the fixture’s bookmark. With inflow off, tap the mountain icon, then **Test Fixture**. Confirm the rear adapter is unplugged and tap **Enter Test Mode**. After restart, tap **Continue testing**. On **Check numbered lights**, check for **All test signals off**.
3. **During assembly** • Open **[fixture-build.local](http://fixture-build.local/)** and select the [wiring check](#connect-the-bench-das-last).
4. Verify all numbered lights are off. Plug in the rear adapter last. Tap **Start guided check**. If all 16 lights stay dark and **PWR** is on, tap **All off**.

### B   Match the lights to the screen

![Example with only the light labeled IN3 on.](output/das-inputs.png)

1. Tap **Send test signal**. Compare the lights with the picture on screen. The fixture can’t read the lights. If they match, tap **Matches**. When the lights go out, tap **All off**.
2. Check IN0–IN11 one at a time, then all twelve together. A finished fixture also shows the standby pattern. IN12–IN15 stay off. If time runs out, repeat that step. Tap **Done** at the end.
3. **Quick check** • Confirm **Sequential input test** for one pass. Each light comes on for 1.5 seconds with half a second between lights. Tap **Stop all test signals** to end the pass early.

> **Wrong light or lost connection** • Unplug the rear adapter first. Tap **Mismatch** if available. Follow the [discharge procedure](#where-high-voltage-appears) before inspection. Dark lights can’t tell you whether the wiring is safe to touch.

### C   Return to the simulation

Unplug the rear adapter first, then all other power. During assembly continue with [monitor inputs](#check-the-monitors-input-names). For a finished fixture, reconnect only the USB charger. Open the same bookmark, choose **Return to** Lift Station or Sand Filter and confirm **Return to operation**. Follow the [startup steps](#starting-and-stopping-the-test-fixture). A restart or lost Wi-Fi pauses the check with all signals off.

## Change Wi-Fi, simulation or software

Follow the [shutdown steps](#starting-and-stopping-the-test-fixture). Keep the rear power adapter and input module unplugged.

### Change Wi-Fi or switch between Lift Station and Sand Filter

1. Plug in only the USB wall charger. Open the fixture’s bookmark or use the [browser address](#starting-and-stopping-the-test-fixture). If needed, find its address in your Wi-Fi router’s device list.
2. Tap the mountain icon, **Wi-Fi and simulation**, then **Restart in setup**. If the old network is gone, wait for standby, hold **SETUP** above the USB socket for 15 seconds and release.
3. On your phone, tablet or computer, join **Fixture-####**. Match the four digits shown at restart or on the lid. This network has no password. Work in private and stay connected without internet. If needed, open **http://192.168.4.1/**. Setup closes after five idle minutes.
4. **To switch simulations**, open **Switch to** Lift Station or Sand Filter. Confirm deletion and tap **Erase and switch**. This keeps Wi-Fi and erases the saved experiment and all history on the fixture.
5. Choose **Restart with saved Wi-Fi** or select the new 2.4 GHz network, enter its password and tap **Restart with other Wi-Fi**. Rejoin your private Wi-Fi. Open the matching [address](#starting-and-stopping-the-test-fixture) and update your bookmark.
6. Check the name and look for **Fixture outputs enabled**. If you changed only Wi-Fi, follow the [startup steps](#starting-and-stopping-the-test-fixture).

### After switching simulations

1. Match the monitor to the new simulation. Follow the [monitor input checks](#check-the-monitors-input-names). At the browser step, open the new bookmark and enter [Test Fixture](#check-the-numbered-lights). Plug in the rear adapter last.
2. Under **Individual tests**, choose **Monitor inputs**. Use **Individual input** and **Send test signal** for each row in the [input table](#check-the-monitors-input-names). For the Lift Station, also run **Lakeside sequence**.
3. Finish the [light check](#check-the-numbered-lights) and verify the [standby lights](#starting-and-stopping-the-test-fixture).

### Update the fixture software from Windows

1. Follow the [download steps](#what-to-bring-to-the-bench) and choose the newest Windows kit for your fixture. Extract it into a new folder using [part A](#prepare-the-pico-at-the-computer).
2. With all power unplugged, connect the socket on the left to a computer USB port rated for the load using a data cable. Open the new folder, double-click **Install Fixture.cmd** and confirm the port. The installer keeps the saved mode. Skip the first-time firmware copy.
3. When **Fixture installed** appears, unplug computer USB. Reconnect the USB wall charger. Check the simulation name and [test the lights](#check-the-numbered-lights) before resuming operation.

## Assembly reference and case fit

![Open K.9 case model. The Pico sits at left, the booster above the right side of the board and the output switches along the front.](output/fixture-overview.png)

*Fit model without wiring or guards. Follow the [discharge procedure](#where-high-voltage-appears) before rewiring.*

| Connection | What it carries |
| -------------- | ---------------------------------- |
| Pico Micro-USB | Left side. Isolated USB-A or USB-C charger, 5 V DC, ≥1 A. |
| J1 | Rear adapter. Separate floating supply, 5 V DC, 2 A. |
| J5 and J7 | J5 feeds the booster. Leave J7 wired for discharge. |
| J8 | Test point only. See the [power jumper](#fit-the-relays-and-pico). |
| DAS inputs | Front cable. IN0–IN11 and IN.COM1. See [wiring](#connect-the-bench-das-last) and [input names](#check-the-monitors-input-names). |
| DAS power and data | 10–30 V DC to +Vs and GND. RS-485 to monitor. |

### Try the 3D-printed case with power removed

1. Open the project’s `septic\bench-fixture\enclosure\k9.scad` in OpenSCAD. Select each **part**, render it and export an STL. Print **screw-test** and **gauge** at 100% first. Check the fasteners and board holes after cooling.
2. Print **base**, **carrier** and **lid**. Check the actual USB plug, cables, supports and vents before opening the marked holes. See the enclosure folder’s **README.md** for hardware sizes and carrier details.
3. Fit a normally open momentary **SETUP** button above USB. Check that it closes only when pressed. Wire it between Pico pins **27 (GP21)** and **28 (DGND)** with no external voltage. Restrain the pair on the logic side. Mark the button **SETUP**. Print **setup.svg** from the enclosure folder for the lid. Add the four digits from **Fixture-####** during [Wi-Fi setup](#change-wi-fi-simulation-or-software).

Use [insulating guards](#where-high-voltage-appears) for powered checks. Print both board drawings at 100% on Letter paper.

## Bare PCB

[Component side at actual size](output/pdf/das-fixture-color.pdf#page=1)

## Assembled PCB

[Assembled board at actual size](output/pdf/das-fixture-color.pdf#page=2)
