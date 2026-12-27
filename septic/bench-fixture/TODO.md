# DAS bench fixture open work

[Fixture overview](README.md) · [Parts and orders](PARTS.md)

- [ ] Before installing Lakeside, reserve time with both physical monitors
  together. Check normal operation, overlapping warnings and clearances,
  relay failure and direct fallback. Preserve both histories and recorder
  messages. After installation, repeat software checks with the paired workstation.
- [ ] Reconcile the [commissioned Lakeside K3 case](docs/lakeside-reference-cases.md#commissioned-workstation-input)
  with the physical DAS and released reader before enabling IN9 on the Pico.
- [ ] Check stock for the [first supervised test](pcb/output/pdf/first-fixture.pdf),
  charger, wiring, temporary loads and guards. Verify the DVM, leads,
  clips and guarded test access before fitting the booster. Review the
  [second set](PARTS.md#first-fixture-and-second-set) against first-board
  findings and delivery times before ordering.
- [ ] Before qualifying Sand Filter hardware, compare its installed fixture
  package with the [independent cases](docs/sandfilter-reference-cases.md).
  Verify the second board separately, then check both station identities,
  independent operation and paired monitor behavior.
- [ ] Verify the [Test Recorder](docs/experiments.md#test-recorder) with
  both physical monitors before a long run. Compare warnings, reminders
  and recoveries with fixture history and measure forwarding delay.
- [ ] On the landscape iPad, try the [real-time Pico trial](README.md#real-time-pico-trial)
  for each station in Safari. Check taps, scrolling, sleep and reconnect,
  then transfer each plan between the trial and its accelerated fixture.
- [ ] Confirm UPS pickup and receipt of all [five K.9 boards](PARTS.md#bare-board).
  Check the twelve relay slots, antenna opening and four mounting holes
  against the [layout](pcb/README.md#layout-review).
  Verify insulation, component fit, antenna clearance, enclosure and cable restraints before soldering.
- [ ] Verify receipt of the [DigiKey parts](PARTS.md#digikey-order) against
  the packing slip and purchase CSV. Check the [seven kit parts](pcb/README.md#preliminary-cost).
  Reconcile the settled charges with the [two invoice totals](PARTS.md#shipping-notices).
- [ ] On receipt, complete the [bare Pico checklist](docs/first-fixture.md#03--first-day-with-the-bare-pico).
  Verify the USB transfer and [handoff to the console](docs/experiments.md#leave-the-pico-ready-for-assembly)
  before soldering. Record the real board's timing, memory and free space.
- [ ] [Check timing and memory under load](docs/feasibility.md#recommended-sequence-after-implementation-approval)
  on each disconnected appliance before long trials.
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
  the station's assigned signals and standby. Record the supervised decision.
- [ ] Before long runs, check supply ramps, brief outages, thermal limits
  and [fault survival](pcb/README.md#load-and-fault-limits) under supervision.
  A supervised pass leaves unattended operation open.
- [ ] After the bench checks, verify the [supervised K.9 image](docs/experiments.md#supervised-k9-image)
  on each board. Check USB updates, startup, browser loss, watchdog resets
  and independent supply cycling with USB present. Compare commanded channels
  with actual DAS readings, including transition timing.
