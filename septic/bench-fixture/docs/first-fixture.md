# First DAS fixture • Supervised monitor test, parts and equipment

## 01  Readiness for a supervised monitor test

**K.9**   Board ____________    Station ____________________

Use the [assembly procedure](../pcb/assembly-and-test.md) and sheet 12 for readings. **Stop at any failed or uncertain check.** Correct the problem and repeat the affected checks.

> **Bench only.** No station wiring or household recipients. J1 alone can restart the booster. Have a qualified person handle high voltage behind guards with rated equipment. Follow step 01 to isolate all power and prove zero before touching, adjusting or moving anything.

### 1   Prove the board before fitting the booster • Steps 02–08

- [ ] Inspect and assemble in stages. Check polarity, isolation, the 5 V supplies and reference. Test the bare Pico on USB before fitting it. Leave it at the console for step 08.
- [ ] Prove both cutoffs and the actual current limit. The timed load must shut off independently. Require clean cutoff, retry and recovery. A pushbutton alone cannot prove current limiting.
- [ ] With J1 unplugged, check all twelve relays at 9 V using the same guarded resistor bank you will use in step 10. Each selected output must turn on alone and clear. Remove temporary feeds.

### 2   Prove the booster before connecting the DAS • Steps 09–10

- [ ] Use the rated battery DVM. Set J7 to **125 V DC** with outputs off. Isolate and prove zero before each adjustment or meter move. Check again with all dummy loads on and after release. Stop for a reading above 130 V, cycling or abnormal heating.
- [ ] Check each loaded output to COM. Expect about **114 V on** and near zero off. These are steady readings. The DVM can miss brief spikes.
- [ ] Cut power. Confirm the booster and J7 both discharge and stay at zero. Remove the load bank. Keep the harness and terminals guarded.

### 3   Prove what the monitor receives • Step 11

- [ ] Check the separate DAS supply, harness, common and RS-485 link. Use one Modbus master at a time. Verify the router port on hardware and use the monitor build with that port confirmed. Use the offline reader for test patterns so they do not trigger warnings.
- [ ] Check all off, each alone and all on. Use the DVM from each input to IN.COM1. Require **≤30 V off and ≥100 V on** with J7 near 125 V. Match all twelve LEDs and fresh DAS bits. Check the assigned inputs, IN0–8 at Lakeside or IN0–10 at Sand Filter. Unused inputs must change no assigned reading.
- [ ] After isolation and discharge, install the [supervised K.9 image](experiments.md#supervised-k9-image) over USB alone. Restore the guarded setup. Confirm standby at the DAS before starting the monitor. With inflow off, both must show only **IN6 and IN8** at Lakeside or **IN1, IN2 and IN8** at Sand Filter.

> **Start supervised testing** with a normal pump cycle once all checks pass. Stop for missing or stale readings, unexpected signals or an unstable supply. Leave unattended operation and fault endurance for separate review.

## 02  Parts for the first fixture

**Lakeside first**   •   Board ____________

Label one board **Fixture 1** and use that ID on the sheets. Check parts against the [source list](../PARTS.md) and [board parts list](../pcb/BOM.csv).

Print this checklist, the [assembly and test procedure](../pcb/output/pdf/das-fixture-assembly-and-test.pdf) and both [color drawings](../pcb/output/pdf/das-fixture-color.pdf) on Letter paper, one-sided in color at 100% (actual size). Check each 100 mm scale with a ruler. Keep the [schematic](../pcb/output/pdf/das-fixture.pdf) open on screen.

### Parts for one board

- [ ] **JLCPCB** · Inspect one K.9 board against step 02 of the [assembly procedure](../pcb/assembly-and-test.md). Check the twelve slots, antenna opening and mounting holes before soldering.
- [ ] **DigiKey** · Match all 21 fixture lines and 62 units against the [DigiKey list](../pcb/DigiKey-order-candidate.csv). Expect 60 fitted parts including the headered Pico 2 WH and twelve relays, one dedicated 5 V, 2 A Phihong adapter for J1 and one spare capacitor.
- [ ] **C11** · Set out the 1 µF part for assembly. Bag the 2.2 µF spare separately.
- [ ] **Omnixie** · Locate the NCH6300HV booster and its terminals. Keep it separate through step 08.

### Seven parts expected from stock

| Quantity | Part | Board locations |
| ---- | ----------- | ------------ |
| 1 | 1N5819 diode, axial | D2 |
| 3 | 10 kΩ, ¼ W, 1% | R15, R37, R49 |
| 2 | 470 kΩ, ¼ W, 1% | R14, R17 |
| 1 | 100 kΩ, ¼ W, 1% | R16 |

- [ ] Check markings, ratings, counts and measured values. Reserve the two DigiKey 100 kΩ parts for R29 and R30.

### Check stock or obtain separately

- [ ] One Micro USB **data** cable for the Pico. One separate isolated 5 V DC charger rated at least 1 A with a suitable lead for J8. The J1 adapter serves the booster.
- [ ] Insulated 22 AWG stranded wire rated at least 300 V for the booster leads and DAS harness. Allow for two booster pairs, the SHDN link, twelve labeled inputs and one common. Include sleeving, terminations, strain relief and insulated protection for unused connections.
- [ ] Vented insulating enclosure, barriers and terminal guards. Allow for a 150 × 110 mm board, four compact nylon M3 mounting sets, separate insulated booster supports, wire clearance, airflow, antenna space and USB access. Dry-fit before choosing final dimensions.

Still needed __________________________________________________________________

______________________________________________________________________________

## 03  First day with the bare Pico

**USB alone, before soldering**   •   Station __________________   Port __________

Use [USB setup](experiments.md#usb-setup-for-a-disconnected-board). Leave the K.9 board, supplies, booster and DAS disconnected. Use the disconnected image. For first assembly check the connection, restart and leave the console ready. The experiment and storage exercises can wait.

### Check the connection

- [ ] Install Pico 2 W ARM firmware and the fixture with outputs disconnected. Join **Fixture-####** on the iPad. Open **http://192.168.4.1/**, choose the station and enter lab Wi-Fi. Rejoin lab Wi-Fi.
- [ ] In landscape Safari, open the Pico’s own address. Confirm the station, **Pico 2 W · Real time**, **Outputs disconnected**, **Inflow OFF**, no failures and no running plan. Elapsed time should advance with both pumps stopped.
- [ ] Compare weekday, date, time and zone with the iPad. Confirm **Internet clock**. Check **History** for the standby command, 0x140 at Lakeside or 0x106 at Sand Filter.

### Optional before assembly • Run without a browser

- [ ] In **Experiment**, add one **Station power** failure. Set it to **OFF**, starting **After** 15 seconds for 30 seconds. Choose Normal inflow and start. Check green **Experiment running** and **Inflow ON**.
- [ ] Close Safari and let the iPad sleep for a minute. Reconnect. Check completion and both failure and recovery in **History**. Download history. Check for command zero during the outage and a return to the healthy command. The Pico itself must have kept running.
- [ ] Choose Accelerated inflow. Watch a healthy pump start, draw the water down and stop. Allow for Sand Filter transport delay. Check progress across another disconnect.
- [ ] Load the built-in 14-day trial without starting it. Scroll all 32 Lakeside or 22 Sand Filter rows. Save and reopen a copy. Check that loading alone leaves the station running as before.

- [ ] Download again. In **History**, check for zero missed readings, storage OK and no unexplained reset. Record the largest delay and minimum free memory. Check the download for gaps or damaged records.

Largest delay ________ ms    Minimum free ________ KiB    Clock offset ________ s

### Restart and leave the console ready

- [ ] Restart the bare Pico. Check Wi-Fi, inflow off and no active plan. If you ran an experiment, download again to find the previous run. The recent events on the screen cover only this boot.
- [ ] Run **--prepare-bench** per [USB instructions](experiments.md#leave-the-pico-ready-for-assembly). Confirm **No main.py**, record free flash __________ KiB and verify the console prompt after reset. Unplug before fitting the Pico at step 08.

> **Hold for investigation** if any check fails. Passing this sheet leaves the electrical tests and long-run qualification open. Continue with list 01.

## 04  Equipment for qualification

Gather each group when you reach it in the [bench procedure](../pcb/assembly-and-test.md). Reuse one set of equipment for both boards. Use the OWON and Joulescope only with the booster physically absent.

### Start here • Steps 01–04

- [ ] Insulating work surface, eye protection, magnifier, soldering and ESD tools, cutters, stripper, guarded leads and clips, and an accessible power disconnect.
- [ ] **DVM** · Check for battery operation, resistance, continuity and diode modes, millivolt resolution, sufficient accuracy and at least 10 MΩ input. Disconnect data and charging cables.
- [ ] One 220 Ω resistor, ¼ W or larger. Test the bare Pico separately on list 03.

### Continue at low voltage • Steps 05–08

- [ ] **[OWON VDS1022I](https://akizukidenshi.com/goodsaffix/VDS%20Series%20Oscilloscopes%20QUICK_GUIDE%26SPECIFICATIONS_V1.2.6%2820170831%29.pdf#page=14)** · Check compensation and set both original probes and software to 10×. Verify ≥10 MΩ on TIMER and FLAG_N. The channels share a ground. See sheets 06–07.
- [ ] One each of 1 kΩ, 2.2 kΩ and **10 Ω, ≥5 W**. One 9 V battery and clip, 10 kΩ linear potentiometer with insulated knob and insulated normally open pushbutton.
- [ ] **Step 07** · Borrow a floating load that switches to 3.30 Ω at low voltage for a single 20 ms or 0.4 s pulse. Or use a 3.3 Ω, 1%, noninductive resistor rated ≥15 W as mounted and an independently powered, isolated one-shot switch rated ≥2 A at 5 V DC.
- [ ] **Check the load separately.** Use a loose, isolated, fixed 5 V, ≥2 A adapter. The J1 adapter can serve before soldering. Use insulated connections and verify polarity. Confirm Joulescope model ________. For a [JS110](https://docs.joulescope.com/en/products/js110/guide/quick_start.html), adapter to IN, load to OUT. Record both pulses in waveform view. Stay within [ratings](https://docs.joulescope.com/en/products/js110/datasheet.html), including ±48 V to USB ground. Leave digital pins free. An equivalent floating recorder can substitute.
- [ ] **Steps 08 and 10** · Twelve **150 kΩ, 1 W, ≥350 V DC** resistors. Use one guarded, removable bank for both tests. Keep it separate from the board’s 15 kΩ parts. See [example parts](../PARTS.md#temporary-loads-for-one-bench).

### Booster and DAS • Steps 09–11

- [ ] **Use the same DVM.** Have a qualified person inspect the meter, leads and insulated clips. Verify their [ratings](https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.334) for the [full 230 V DC output](https://docs.omnixie.com/assets/products/nch6300hv/nch6300hv_datasheet_en_v1.0-final.pdf#page=2), common mode, environment and transients. Provide guarded test access and a known voltage source to check the meter. Stop if ratings are unknown.
- [ ] **Step 11** · Locate the [ICP DAS M-7058D-16-G CR](https://www.icpdas.com/en/product/M-7058D-16-G), separate 10–30 V DC supply, RS-485 cable and bench monitor. Keep field wiring out.

> **Troubleshooting only.** If steady readings leave a fault unexplained, stop and isolate. Arrange rated high-voltage diagnostic equipment only as needed. Keep protective earth intact. Follow step 01 before every change.

Still to arrange ________________________________________________________________
