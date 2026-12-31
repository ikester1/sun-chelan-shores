# Optional On-Request Tests

Show this menu on request. Keep the IDs stable.
Use isolated data. The scenarios require explicit authorization, even when
routine tests cover part of a scenario. Ask before adding missing scripts or
changing product code. Report the actual coverage. Run commands from `septic/`.

T1 — Busy arrivals after long idle: occupancy surge with partially drained pipe.
T2 — Weak pump: partial hydraulic performance loss and increasing lag dependence. The [outlet blockage matrix](../development.md#pump-maintenance-regression) uses the same physical model as the popup and the production maintenance observer.
T3 — Pump OFF: deliberate single-pump operation, warnings and return to service.
T4 — Communications outage/recovery: physical changes during absent, one-way and
corrupt link conditions, then recovery without losing warning awareness.
T5 — Power interruptions: during pumping and scheduled plumber visits, restart/counter/message behavior.
T6 — Float faults: stuck/inconsistent float signals and recovery.
T7 — Combined extended run: combinations of T1–T6 over a longer run.
T8 — Multi-year run: explicit current authorization required; combine seasonal use
and relevant failures/recovery. Never infer multi-year permission from T7 alone.
See the [authorized long-run procedures](#accelerated-long-run-simulation).
T9 — Resource endurance: private multi-day power/reset run, file sizes, traced
RAM retention and retired runtime collection (tools/check_recovery_resources.py).
T10 — Stall safeguards: real-clock deadline, bounded command/descendant and real
external supervisor recovery tests (tests/test_stall_watch.py).

## Accelerated Long-Run Simulation

Run multi-year simulations only on explicit request. They are
never routine verification. When requested, run the Lift Station with no Sand
Filter configured through ten years of random active and idle days with:

```sh
python3 tools/long_run_simulation.py --years 10 --seed 42 --output /tmp/septic-ten-year-run
```

The output directory must not already exist. Open its `report.html` in a browser.
It includes annual totals, a daily activity calendar, final STATUS text, message
examples and links to a daily CSV, all simulated messages, detailed JSON results
and the two final counter snapshots. This runs separately from the web simulator.
It never changes the live simulator's inputs, phone list, counters or messages.

Defaults: January 1, 2026 start; each day has a 50% chance of pumping; active days
have 1–10 cycles; pump identities alternate; cycles last 60–240 seconds. This
averages roughly 1,000 starts per year across both pumps. These are synthetic
patterns, not a prediction of this station's water usage. Seed 42 reproduces the
same workload. Clean restarts occur every 365 days. One simulated phone receives
routine status messages, and another receives warnings only. No real SMS is sent.

Options include `--days 30`, `--seed 123`, `--active-probability 0.25`,
`--max-cycles 5` and `--restart-days 0` (no restarts).

### Normal Test Suite

`python3 run_tests.py` and ordinary unittest discovery exclude multi-year
scenarios. The normal suite includes Lift Station-only and delayed-installation
coverage. Include the optional two-year scenarios after an explicit request.

```sh
python3 run_tests.py --include-multi-year
```

- **Lift Station only, normal operation.** Seed 42 covers active and idle days
  in 2027–2028, including leap day and the Pacific daylight-saving transitions.
  Checks include Wednesday updates, counters, annual clean restarts and zero peer
  traffic.
- **Lift Station only, warnings and recovery.** Two one-second polls establish
  local readings before each of 104 Wednesday check-ins. At each High Water
  episode, the first reading must stay unconfirmed and the second must send
  STOP to both subscribers. The test checks the first eligible all-clear
  after five minutes of confirmed clearance and one minute of settling.
  It also checks subscriber settings and pump totals through repeated
  restarts. Sand Filter stays unconfigured.
- **Paired stations.** The [paired communications scenario](#paired-scenario-with-communications-faults)
  exercises interruptions and recovery after both monitors are installed.

The ten-year report is separately runnable. Test files are isolated from the
live simulator, and the scenarios run without a report server or browser.

### What Is Checked

The runner independently computes expected pump counts and observed running time.
It checks every Wednesday 10 AM update against the local-time schedule, routing
to the correct subscriber, startup messages, restoration of counters and history
origin, fixed-size valid snapshots and bounded in-memory message/event buffers.
Normal cycles must not generate warnings. A failed check makes the command exit
with an error and identifies the issue in the report.

### Acceleration and Limits

The runner injects a virtual wall and monotonic clock. It runs every one-second
poll during pumping. Only unchanged, known-idle samples with no pending warning
or grace period can be compressed. It still visits the daily 10 AM decision and
12-hour snapshot deadline. A test compares compressed and full one-second polling
through a daylight-saving transition, including byte-for-byte message, status
and snapshot outputs.

Work files live in an isolated temporary RAM directory. The actual storage code
writes and restores snapshots. Per-poll status-file rewrites are omitted for
speed; the real publisher runs at the end. Final files are copied to the report.
The temporary working directory is removed when the run ends.

This exercises normal-operation software over calendar time. It does not test
physical flash wear, motor performance, real Modbus/cellular service, delivery,
fault scenarios, unexpected power loss, or ten years of operating-system uptime.
Buffer limits are checked; this is not a proof that memory cannot leak. Use the
existing fault tests and future hardware tests for those separate concerns.

### Paired Scenario With Communications Faults

[tools/paired_long_run_simulation.py](../../tools/paired_long_run_simulation.py) adds a two-monitor scenario. It uses the production engine, input rules, queues, receive validation, inter-monitor protocol, meters, subscription replication and counter snapshots. Only the clock, generated panel observations and transport boundary are substituted. It rotates through each one-way outage, both directions blocked, corrupted messages in either direction, and restored service. Active pump observations use one-second steps; unchanged idle periods visit service/message deadlines, calendar decisions and snapshot saves explicitly. Both stations restart at configured intervals and restored meters are checked.

After the last fault window has been scored, the test subscriber sends
`STATUS` to Lift Station. Both monitors must refresh their partner readings.
The test checks for one healthy reply covering both stations within 30 seconds
and checks both published station reports. The summary records the reply
delay in `final_status_seconds`. An hourly exchange alone can leave the
partner readings too old for reassurance.

After explicit permission for this multi-year run, use `python3 tools/paired_long_run_simulation.py --days 3652 --output /tmp/septic-paired-ten-years` from `septic/`. The new output directory contains summary.json, daily.json and final status text for each station. The normal suite includes a seven-day version of this paired fault scenario.

This is a software endurance scenario, not evidence of actual SMS delivery, serial/electrical behavior, flash lifetime or operating-system uptime. Existing focused tests cover pairing interruption, storage errors, corrupted multipart messages and retry exhaustion. The long scenario uses clean restarts; it does not claim to simulate arbitrary power cuts.
