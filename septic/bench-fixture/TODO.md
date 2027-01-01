# DAS bench fixture open work

[Fixture overview](README.md) · [Parts and sources](PARTS.md)

## Assembly and supervised trials

- [ ] Before installing Lakeside, reserve time with both physical monitors
  together. Run the physical cases in the
  [short iPad checklist](experiments/README.md#short-ipad-checklist).
  Compare both fixture histories with the
  messages received by the separate Test Recorder. Keep
  those records private. After installation, repeat software checks with the paired workstation.
- [ ] Reconcile the [commissioned Lakeside K3 case](docs/lakeside-reference-cases.md#commissioned-workstation-input)
  with the physical DAS and released reader before enabling IN9 on the Pico.
- [ ] Check the [Pico charger and cable](PARTS.md#pico-charger-and-cable),
  wiring, resistors and test area for the
  [first supervised test](pcb/output/pdf/das-fixture-assembly-and-test.pdf).
  Check [overload shutdown and recovery](pcb/assembly-and-test.md#check-overload-shutdown-with-the-dvm).
  Arrange the load bank inside the [test barrier](pcb/assembly-and-test.md#where-high-voltage-appears). Verify the DVM, leads, clips
  and touch-safe test connections before powering the booster. Review the
  [second set](PARTS.md#first-fixture-and-second-set) against first-board
  findings before duplicating the assembly.
- [ ] Before qualifying Sand Filter hardware, compare the Sand Filter role with the [independent cases](docs/sandfilter-reference-cases.md).
  Verify the second board separately, then check both station identities,
  independent operation and paired monitor behavior.
- [ ] Verify the [Test Recorder](docs/experiments.md#test-recorder) with
  both physical monitors before a long run. Compare warnings, reminders
  and recoveries with fixture history and measure forwarding delay.
- [ ] After commissioning, check [fixture setup](docs/experiments.md#fixture-setup) on each
  unit with the J1 adapter and DAS supply unplugged. Verify the open Fixture-#### network,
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
  [six kit resistors and jumper wire](pcb/README.md#preliminary-cost) against the [BOM](pcb/BOM.csv).
- [ ] Use the [Windows kit](docs/experiments.md#windows-kit-for-assembly)
  on the second, unused Pico 2 WH. Check the BOOTSEL drive, Bench Test installation and
  Wi-Fi setup. After the electrical checks, [commission the fixture](pcb/assembly-and-test.md#confirm-readiness-for-a-monitor-test).
- [ ] Repeat the [USB and browser checks](pcb/assembly-and-test.md#prepare-the-pico-at-the-computer)
  before fitting the second Pico. See the [first Pico result](docs/feasibility.md#bench-test-sequence).
- [ ] Check [the jumper and USB supply](pcb/README.md#isolated-supply) on both K.9 boards.
  Verify the J8 labels, absence of C5 and D2, C6 fit, jumper clearance,
  strain relief and isolation. Record startup current, voltage during Wi-Fi
  activity, all-off and full-load readings and plug temperature over time.
  Verify the programming port can supply the load through reset.
- [ ] On each assembled fixture, verify [Bench Test](docs/experiments.md#leave-the-pico-ready-for-assembly)
  at low voltage. Check all-off startup, manual advance, repeat, STOP,
  loss of Wi-Fi and the 30-second cutoff with the page closed.
- [ ] Check [service in the case](pcb/assembly-and-test.md#check-the-numbered-lights)
  for each station. Observe PWR, each IN0–IN11 light and release, all twelve,
  standby and the sequential pass. Verify IN12–IN15 stay off. Test STOP,
  mismatch, restart with signals off and return at the same bookmark.
  Check the retained plan and history and verify the actual standby lights.
- [ ] Check the [experiment LED](docs/experiments.md#plan-a-trial) during Wi-Fi
  reconnection and a history download. Repeat the full indicator check on
  the Sand Filter Pico.
- [ ] Investigate the earlier restart on the disconnected Lakeside Pico.
  Repeat the [two-viewer download check](docs/experiments.md#browser-traffic-during-a-trial)
  on the iPad with History open during active step changes. Record the USB
  console and compare run IDs, missed readings and available memory.
  Check for a reset during Wi-Fi reconnection before relying on long trials.
- [ ] Extend the [bare Pico measurements](docs/feasibility.md#single-load-comparison)
  to both assembled fixtures before long trials. Check [experiment transfer and replay](docs/experiments.md)
  on the board. Extend the [workstation checks](README.md#what-the-workstation-checks)
  to the Pico. Verify local Wi-Fi, automatic internet clock and time-zone
  setup and rolling flash history. Check the Station toggles and scroll a
  full 32-step plan on a landscape iPad. Measure Pico memory and timing
  while editing a running plan and downloading history. Compare usable
  flash and rotation with the [two-week estimate](docs/feasibility.md#history-and-power-interruption).
- [ ] Follow the [Septic Monitor Test Fixture Guide](pcb/output/pdf/das-fixture-assembly-and-test.pdf).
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
