# Active Backlog

See the [hardware checklist](septic/docs/engineering/hardware-bring-up.md)
for test procedures and the [register](septic/hardware/README.md) for installed equipment.

## Project backup

- [ ] [Test recovery](docs/maintenance.md#checking-a-restored-copy) from an
  independent backup. Check that the private records can also be restored.
  Put the backup location and how to request access on the private notebook page.

## Fieldwork and hardware checks

- [ ] Choose the monitor wiring test procedure using the installed panel
  controls, DAS indicators and volt-ohm meter.
- [ ] Confirm credit for the [returned Mouser order](septic/PARTS.md#current-dax-monitor-hardware)
  and track shipment of the replacement.
- [ ] Check the [replacement router and two Wi-Fi antennas](septic/PARTS.md#current-dax-monitor-hardware) on receipt.
  [Verify the delivered revision, T-Mobile firmware and antennas](septic/docs/engineering/hardware-bring-up.md#router-and-antennas). Complete [v3 Router App acceptance](septic/docs/engineering/hardware-bring-up.md#v3-router-app-acceptance), built-in Wi-Fi, service authentication and both sticker codes before printing or installing.
- [ ] Before release, determine the RS-485 serial device on the selected hardware and fix that path in the native release. Until then the native prerequisite fails. Do not configure it in the field.

- [ ] Install and test the planned well interlock and
  RO alarm change, the Lakeside monitor breaker only, and the Sand Filter control
  breaker. Defer monitor equipment and sensing leads as planned. Update
  the drawings and guides to match the tested installation.
  [Field plan](docs/field-guides/well-pump-interlock.md),
  [register](septic/hardware/README.md),
  [interlock checks](septic/docs/engineering/hardware-bring-up.md#shared-well-interlock-and-ro-alarm-change--pending).
- [ ] Resolve the Lakeside 4 A CB5 discrepancy
  against the UNO2 breaker recommendation before connecting PS1. Verify 120 VAC
  brownout recovery, startup, enclosure temperature and load margins at both
  stations. [Power supply checks](septic/docs/engineering/hardware-bring-up.md#monitor-supply-and-breaker-qualification).
- [ ] Confirm the Sand Filter monitor breaker designation, rating and fit. At monitor
  installation, verify both dedicated hardwired supplies using the
  [Lakeside](docs/field-guides/lakeside-monitor-installation-worksheet.pdf) and
  [Sand Filter](docs/field-guides/sandfilter-monitor-installation-worksheet.pdf) worksheets.
- [ ] Qualify the ACSN100-AE-F with the actual wet
  input, motor conductors and protected sensing supply at both stations before installation.
  [Hardware checks](septic/docs/engineering/hardware-bring-up.md#pump-current-switches).
- [ ] Confirm Sand Filter contactor identity before relying
  on coil-load calculations or correcting the drawing/records.
  [Open drawing and equipment checks](septic/docs/engineering/hardware-bring-up.md#open-drawing-and-equipment-checks).
- [ ] Verify all pickoffs, monitor breaker restoration,
  provisional Lakeside Stop-priority/abnormal Lag behavior, alternator state after
  power loss, and effective-pumping/recovery evidence. Keep hydraulic/model
  uncertainties explicit. [Checklist](septic/docs/engineering/hardware-bring-up.md),
  [panel review](septic/docs/engineering/panel-fidelity-review.md),
  [tank limits](septic/docs/engineering/lakeside-tank-layout.md).
- [ ] Test native SMS hooks/pduSMS, carrier
  self-texting/Unicode/latency, clock/DST/NTP/RTC behavior, local Wi-Fi/firewalls,
  service authentication, storage/power-cut/replacement and runtime resource use.
  Compare [individual and multi-recipient sends](septic/docs/engineering/hardware-bring-up.md#pending-multi-recipient-pdusms-qualification)
  and verify paired fallback and TEXTS OFF/ON on the bench.
  [Checklist](septic/docs/engineering/hardware-bring-up.md).
- [ ] Measure in-process one-second acquisition,
  firmware watchdog and CGI/resource behavior; verify watchdog expiry, reboot
  limits and deliberate stop on the selected router.
  [Checklist](septic/docs/engineering/hardware-bring-up.md),
  [Language decision](septic/docs/decisions/decisions.md#implementation-language--november-17-2026).
- [ ] Qualify the selected Omron full-monitor timer, output polarity, grounding, load inrush, cold reboot and staggered annual exercise before enabling native power cycling. [Checklist](septic/docs/engineering/hardware-bring-up.md#monitor-power-cycle-and-firmware-reboot).
- [ ] Confirm relay suffixes/LED legends for
  troubleshooting limits, Sand Filter GUI save/reopen, and native diagnostic/count
  sources. [Checklist](septic/docs/engineering/hardware-bring-up.md#open-drawing-and-equipment-checks).
- [ ] Verify receipt of the [monitor supply and timer](septic/PARTS.md#digikey-monitor-order)
  against the packing slips. Check the [two current switches](septic/PARTS.md#pump-current-switches)
  for discrepancies. The supplier asks for notice within 48 hours of receipt.
  Reconcile remaining procurement records and the intake's
  purchasing identifiers. Verify enclosure and cable fit,
  protection and combined supply load before installation.
  [PARTS](septic/PARTS.md),
  [intake provenance](septic/PARTS.md#unverified-procurement-references).

## Documentation

- [ ] Check the [well shutoff status](septic/docs/status.md#reader-guides-and-fieldwork),
  pump switch descriptions and plumbing draft before making household copies.
  Print and punch one [notebook](notebook/sun-chelan-notebook.pdf). Check the
  index, well details, diagram labels and guest handout on Letter paper.
  Check the cover markers and writing space for contacts and the gate combination.
- [ ] Qualify and complete the new-router commissioning instructions in
  [Deployment](septic/docs/deployment.md) and the service guide using actual hardware
  evidence from the [bench installation checks](septic/docs/engineering/hardware-bring-up.md#bench-tests-before-installation--pending-hardware).

## Next monitor work

- [ ] Commission the [Lakeside shunt-trip voltage input](docs/field-guides/well-pump-interlock.md#monitor-the-shunt-trip-voltage).
  Verify the shared control-neutral termination and the K3 response using the
  [commissioning checks](septic/docs/engineering/hardware-bring-up.md#shared-well-interlock-and-ro-alarm-change--pending).
  Enable IN9 in the native release after field verification.

## Open design decisions

- [ ] Add automatic temperature warning/recovery/unavailable-reading behavior only
  after actual sensor support, component margins and thresholds are qualified.
  Diagnostic temperature collection/high-temperature findings already exist;
  they do not implement this notification policy.
  [Temperature hold](septic/docs/engineering/hardware-bring-up.md#pending-router-temperature-reading-and-warning-messages).
- [ ] Define evidence/actions for Homeowner Preview Sand Filter power-loss and
  monitor-trouble scenarios before adding them.
  [Preview scope](septic/docs/engineering/simulator-introduction.md#homeowner-preview).
- [ ] Qualify the proposed monitor terminal-level design: non-IS Lakeside sensing
  and common return, serial reference/shield/cable, and
  chassis/DC bonding. [Drawing set](septic/docs/engineering/monitor-schematic/README.md),
  [hardware checks](septic/docs/engineering/hardware-bring-up.md#field-signals-and-interface--pending).
- [ ] Resolve duplicate/blank controller references and pins when revising
  the installed drawings. Preserve existing references and electrical baselines
  until the actual connections are known.
  [Drawing checks](septic/docs/engineering/hardware-bring-up.md#open-drawing-and-equipment-checks).

## Conditional and Deferred Work

- [ ] **[Two-station pump advice](septic/docs/engineering/household-notification-assessment.md#pump-service-at-the-other-station).**
  Leave the existing advice in place when a tank recovers and a pump at
  the other station still needs service.
- [ ] Revisit [anchored S1 parity](septic/docs/engineering/pumping-warning-recovery-proposal.md)
  only if field evidence shows the simpler measured-request/contact/water evidence
  cannot identify pump response reliably.
- [ ] If hardware cannot establish trustworthy time, add the required STATUS clock warning
  before relying on calendar-based updates.
  [Clock checks](septic/docs/engineering/hardware-bring-up.md#pending-clock-maintenance).
- [ ] Test [Windows setup](septic/targets/simulator/windows/README.md) interactively
  in a fresh Windows 10/11 desktop VM. Check signing and a physical reboot.

## DAS Bench Fixture

[Fixture backlog](septic/bench-fixture/TODO.md)

## Freshwater Records

- [ ] Reconcile the [approved service count](freshwater/records.md#how-we-identified-the-system)
  with the Health District. Confirm any system-specific testing, inspection and
  reporting conditions and the sanitary protection documents.
- [ ] Confirm the first season for HOA water testing, tentatively 2027.
  Use the [annual service calendar](notebook/inserts.md#annual-service-calendar)
  for the lab order and sampling schedule.
- [ ] Confirm the [equipment and installation](freshwater/records.md#current-equipment-and-field-checks)
  at the next well visit. Update the equipment record from verified findings.
  The shared interlock work is tracked above.
