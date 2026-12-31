# DAS bench fixture open work

[Fixture overview](README.md) · [Parts and sources](PARTS.md)

- [ ] Before installing Lakeside, reserve time with both physical monitors
  together. Check normal operation, overlapping warnings and clearances,
  relay failure and direct fallback. Preserve both histories and recorder
  messages. After installation, repeat software checks with the paired workstation.
- [ ] Reconcile the [commissioned Lakeside K3 case](docs/lakeside-reference-cases.md#commissioned-workstation-input)
  with the physical DAS and released reader before enabling IN9 on the Pico.
- [ ] Check the charger, wiring, resistors and guards for the
  [first supervised test](pcb/output/pdf/das-fixture-assembly-and-test.pdf).
  Check [overload shutdown and recovery on page 9](pcb/assembly-and-test.md#9--check-overload-shutdown-with-the-dvm).
  Arrange the guarded bank on page 16. Verify the DVM, leads, clips
  and guarded access before fitting the booster. Review the
  [second set](PARTS.md#first-fixture-and-second-set) against first-board
  findings before duplicating the assembly.
- [ ] Before qualifying Sand Filter hardware, compare the Sand Filter role with the [independent cases](docs/sandfilter-reference-cases.md).
  Verify the second board separately, then check both station identities,
  independent operation and paired monitor behavior.
- [ ] Verify the [Test Recorder](docs/experiments.md#test-recorder) with
  both physical monitors before a long run. Compare warnings, reminders
  and recoveries with fixture history and measure forwarding delay.
- [ ] Check [fixture setup](docs/experiments.md#fixture-setup) on each
  unit with J1 and the DAS disconnected. Verify the open Fixture-#### network,
  the external 15-second hold with the old router absent,
  ignored presses during runs,
  captive detection and manual fallback on iPad, DHCP, failed join, timeout,
  reconnection and forgetting Wi-Fi. Check both fresh starts with disposable
  history. Measure memory, timing and flash. Before supervised use verify
  every command stays low in setup and check both standby patterns separately.
- [ ] On the landscape iPad, try the [real-time Pico trial](README.md#real-time-pico-trial)
  for each station in Safari. Check taps, scrolling, sleep and reconnect,
  then transfer each plan between the trial and its accelerated fixture.
- [ ] Count and inspect the [K.9 boards](PARTS.md#bare-board). Expect five.
  Check the twelve relay slots, antenna opening and four mounting holes
  against the [layout](pcb/README.md#layout-review).
  Check the [cooled base and blind standoffs](enclosure/README.md#check-the-mounting-pattern)
  against the bare board. Verify insulation, component fit, antenna clearance,
  enclosure and cable restraints before soldering.
- [ ] Check [DigiKey components](PARTS.md#digikey-parts) and the
  [seven kit parts](pcb/README.md#preliminary-cost) against the [BOM](pcb/BOM.csv).
- [ ] Before fitting each Pico, complete the [Pico checks on pages 10–11](pcb/assembly-and-test.md#10--prepare-the-pico-at-the-computer)
  and verify [Bench Test](docs/experiments.md#leave-the-pico-ready-for-assembly)
  on the iPad. Check all-off startup, manual advance, repeat, STOP, loss
  of Wi-Fi and the 30-second cutoff with the page closed at low voltage.
- [ ] Check the [experiment LED](docs/experiments.md#plan-a-trial) during Wi-Fi
  reconnection and a history download. Repeat the full indicator check on
  the Sand Filter Pico.
- [ ] [Check timing and memory under load](docs/feasibility.md#bench-test-sequence)
  in both roles before long trials. Investigate the restart with History
  open during a 32-step run on a disconnected Lakeside Pico. Run the
  [two-viewer download check](docs/experiments.md#browser-traffic-during-a-trial)
  with the USB console recording. Check for resets, missed readings and
  memory pressure.
  Check [experiment transfer and replay](docs/experiments.md)
  on the board. Extend the [workstation checks](README.md#what-the-workstation-checks)
  to the Pico. Verify local Wi-Fi, automatic internet clock and time-zone
  setup and rolling flash history. Check the Station toggles and scroll a
  full 32-step plan on a landscape iPad. Measure Pico memory and timing
  while editing a running plan and downloading history. Compare usable
  flash and rotation with the [two-week estimate](docs/feasibility.md#history-and-power-interruption).
- [ ] Follow the [assembly and test procedure](pcb/assembly-and-test.md).
  Confirm [router serial assignment](../docs/engineering/hardware-bring-up.md#icr-3241w-bench-sequence)
  before relying on monitor readings. Verify all twelve physical inputs,
  the station's assigned signals and standby.
- [ ] Before long runs, check supply ramps, brief outages, thermal limits
  and [fault survival](pcb/README.md#load-and-fault-limits) under supervision.
  Verify [current limiting, shutdown timing and repeated retry](pcb/README.md#protection-limits)
  with a rated load before unattended operation.
- [ ] After the bench checks, verify the [supervised K.9 image](docs/experiments.md#supervised-k9-image)
  on each board. Check USB updates, startup, browser loss, watchdog resets
  and independent supply cycling with USB present. Compare commanded channels
  with actual DAS readings, including transition timing.
