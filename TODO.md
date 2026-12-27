# Active Backlog

Unfinished work only. An entry is not authorization to implement. Keep completed
software work in Git and current behavior in the system references. Hardware test
procedures/results stay in the linked checklist or register; this page indexes them.

## Project handoff

- [ ] Test [recovery](docs/maintenance.md#recover-the-whole-project) from an
  independent copy with a second HOA representative. Verify that a new
  maintainer can rebuild the paper and software from the files alone.
- [ ] Retain both predecessor repositories privately until recovery includes the
  unredacted evidence and any needed history. Check for unique issues,
  attachments, release files and settings before considering retirement.
- [ ] Designate a second HOA custodian and an independent backup location.
  Record access and recovery details on the private handoff sheet.
- [ ] Obtain the owner’s approval before making the repository public.
  Review the exact revision to be shared against the
  [source policy](docs/authority.md#sources-for-sharing). Retirement of
  either predecessor repository is a separate decision.

## Fieldwork and Hardware Acceptance

- [ ] **Owner decision pending:** agree on the replacement monitor wiring test procedure using the installed panel controls, DAS indicators and volt-ohm meter. Record results in hardware acceptance outside the software.

- [ ] Confirm credit for the [returned Mouser order](septic/PARTS.md#current-dax-monitor-hardware)
  and track shipment of the replacement.
- [ ] **ICR-3241W bench acceptance:** Check the [replacement router and two Wi-Fi antennas](septic/PARTS.md#current-dax-monitor-hardware) on receipt.
  [Verify the delivered revision, T-Mobile firmware and antennas](septic/docs/engineering/hardware-bring-up.md#router-and-antennas). Complete [v3 Router App acceptance](septic/docs/engineering/hardware-bring-up.md#v3-router-app-acceptance), built-in Wi-Fi, service authentication and both sticker codes before printing or installing.
- [ ] **Release input prerequisite:** determine the RS-485 serial device on the selected hardware and fix that path in the native release. Until then the native prerequisite fails. Do not configure it in the field.

- [ ] **Field confirmation required:** install/verify the planned well interlock and
  RO alarm change, the Lakeside monitor breaker only, and the Sand Filter control
  breaker. Defer monitor equipment and sensing leads as the plan requires; reconcile
  as-built sources only after field confirmation and explicit authorization.
  [Field plan](docs/field-guides/well-pump-interlock.md),
  [register](septic/hardware/README.md),
  [acceptance checklist](septic/docs/engineering/hardware-bring-up.md#shared-well-interlock-and-ro-alarm-change--pending).
- [ ] **Monitor supply qualification:** resolve the Lakeside 4 A CB5 discrepancy
  against the UNO2 breaker recommendation before connecting PS1. Verify 120 VAC
  brownout recovery, startup, enclosure temperature and load margins at both
  stations. [Acceptance checks](septic/docs/engineering/hardware-bring-up.md#monitor-supply-and-breaker-qualification).
- [ ] Confirm the Sand Filter monitor breaker designation, rating and fit. At monitor
  installation, verify both dedicated hardwired supplies using the
  [Lakeside](docs/field-guides/lakeside-monitor-installation-worksheet.pdf) and
  [Sand Filter](docs/field-guides/sandfilter-monitor-installation-worksheet.pdf) worksheets.
- [ ] **Current-switch acceptance:** qualify the ACSN100-AE-F with the actual wet
  input, motor conductors and protected sensing supply at both stations before installation.
  [Hardware checks](septic/docs/engineering/hardware-bring-up.md#pump-current-switches).
- [ ] **Evidence conflict:** confirm Sand Filter contactor identity before relying
  on coil-load calculations or correcting the drawing/records.
  [Open drawing and equipment checks](septic/docs/engineering/hardware-bring-up.md#open-drawing-and-equipment-checks).
- [ ] **Bench/field acceptance required:** verify all pickoffs, monitor breaker restoration,
  provisional Lakeside Stop-priority/abnormal Lag behavior, alternator state after
  power loss, and effective-pumping/recovery evidence. Keep hydraulic/model
  uncertainties explicit. [Checklist](septic/docs/engineering/hardware-bring-up.md),
  [panel review](septic/docs/engineering/panel-fidelity-review.md),
  [tank limits](septic/docs/engineering/lakeside-tank-layout.md).
- [ ] **Hardware acceptance required:** qualify native SMS hooks/pduSMS, carrier
  self-texting/Unicode/latency, clock/DST/NTP/RTC behavior, local Wi-Fi/firewalls,
  service authentication, storage/power-cut/replacement and runtime resource use.
  Compare [individual and multi-recipient sends](septic/docs/engineering/hardware-bring-up.md#pending-multi-recipient-pdusms-qualification)
  and verify paired fallback and TEXTS OFF/ON on the bench.
  [Checklist](septic/docs/engineering/hardware-bring-up.md).
- [ ] **Hardware acceptance required:** measure in-process one-second acquisition,
  firmware watchdog and CGI/resource behavior; verify watchdog expiry, reboot
  limits and deliberate stop on the selected router.
  [Checklist](septic/docs/engineering/hardware-bring-up.md),
  [Language decision](septic/docs/decisions/decisions.md#implementation-language--november-17-2026).
- [ ] **Hardware acceptance required:** qualify the selected Omron full-monitor timer, output polarity, grounding, load inrush, cold reboot and staggered annual exercise before enabling native power cycling. [Checklist](septic/docs/engineering/hardware-bring-up.md#monitor-power-cycle-and-firmware-reboot).
- [ ] **Hardware acceptance required:** confirm relay suffixes/LED legends for
  troubleshooting limits, Sand Filter GUI save/reopen, and native diagnostic/count
  sources. [Checklist](septic/docs/engineering/hardware-bring-up.md#open-drawing-and-equipment-checks).
- [ ] Verify receipt of the [monitor supply and timer](septic/PARTS.md#digikey-monitor-order)
  against the packing slips. Inspect the [two current switches](septic/PARTS.md#pump-current-switches)
  on arrival and report any discrepancy within 48 hours.
  Reconcile remaining procurement records and the intake's
  purchasing identifiers. Verify enclosure and cable fit,
  protection and combined supply load before installation.
  [PARTS](septic/PARTS.md),
  [intake provenance](septic/PARTS.md#unverified-procurement-references).

## Documentation

- [ ] Review the [complete notebook](notebook/sun-chelan-notebook.pdf) with an owner.
  Check the index, well overview and replacement instructions against the
  [notebook requirements](docs/project-principles.md#make-the-homeowner-notebook-self-contained)
  and [freshwater records](#freshwater-records). Fill in the source and backup
  locations on the private handoff sheet once confirmed.
- [ ] Before assembling household copies, confirm the
  [well shutoff status](septic/docs/status.md#reader-guides-and-fieldwork),
  check the plumber guide’s draft designation and confirm that the handoff
  and Contacts sheets stay behind the pages an owner can lend.
- [ ] Try a loose-leaf proof with an owner and a visiting trade. Check that
  they can find the right material without online help and read the drawings
  on Letter paper after printing and punching. Include the guest handout and check
  optional monitoring material separately.
- [ ] Qualify and complete the new-router commissioning instructions in
  [Deployment](septic/docs/deployment.md) and the service guide using actual hardware
  evidence from the [bench installation checks](septic/docs/engineering/hardware-bring-up.md#bench-tests-before-installation--pending-hardware).

## Software and Design — Approved

- [ ] Commission the [Lakeside shunt-trip voltage input](docs/field-guides/well-pump-interlock.md#monitor-the-shunt-trip-voltage).
  Verify the shared control-neutral termination and the K3 response using the
  [commissioning checks](septic/docs/engineering/hardware-bring-up.md#shared-well-interlock-and-ro-alarm-change--pending).
  Enable IN9 in the native release after field verification.

## Software and Design — Awaiting Approval

- [ ] **Check the handoff with a new maintainer.** Have them use the
  [retry walkthrough](septic/docs/architecture.md#follow-a-lost-acknowledgment)
  to explain why a lost acknowledgment produces only one household notice in
  the test. Ask them to locate the tests and explain which locks protect each
  step. Use any stumbling points to choose further work.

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
- [ ] Resolve duplicate/blank controller references and pins with the authorized
  as-built revision; do not silently reannotate current drawings or change baselines.
  [Drawing checks](septic/docs/engineering/hardware-bring-up.md#open-drawing-and-equipment-checks).

## Conditional and Deferred Work

- [ ] **Deferred — [two-station pump advice](septic/docs/engineering/household-notification-assessment.md#pump-service-at-the-other-station).**
  Leave the existing advice in place when a tank recovers and a pump at
  the other station still needs service. No comparison or change is scheduled.
- [ ] Revisit [anchored S1 parity](septic/docs/engineering/pumping-warning-recovery-proposal.md)
  only if field evidence shows the simpler measured-request/contact/water evidence
  cannot identify pump response reliably. It is not implemented or authorized.
- [ ] If hardware cannot establish trustworthy time, obtain implementation approval
  for the required STATUS clock warning before accepting calendar-based updates.
  [Clock acceptance](septic/docs/engineering/hardware-bring-up.md#pending-clock-maintenance).
- [ ] Confirm interactive consumer Windows 10/11 installation in a fresh desktop
  VM, signing and physical reboot; existing workstation/CI checks do not cover
  these manual acceptance steps. [Windows setup](septic/targets/simulator/windows/README.md).

## DAS Bench Fixture

[Fixture backlog](septic/bench-fixture/TODO.md)

## Freshwater Records

- [ ] Fill unknown equipment values from dated field evidence, and incorporate
  verified operating/service information as it becomes available.
  [Freshwater entry](freshwater/README.md). The shared interlock work is tracked above.
