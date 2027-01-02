# Current Status

The [Windows simulator](https://github.com/ikester1/sun-chelan-shores/releases/tag/distribution-9) and
[monitor bench prerelease](https://github.com/ikester1/sun-chelan-shores/releases/tag/monitor-1.13-bench)
are available separately. A field release of protocol version 1 still requires
testing on real equipment. See [TODO](../../TODO.md) for open work and the
[hardware checklist](engineering/hardware-bring-up.md) for equipment/site checks.

## Versions

[software_version.py](../core/software_version.py) defines protocol and executable
revisions; [distribution.json](../targets/simulator/distribution.json) defines the
independent Windows distribution identity. Rebuilds and numeric labels do not
establish release or hardware acceptance.

## Current Implementation

- The [shared core](architecture.md) supports a single monitor or a pair in
  the simulator and the [ICR-3241W v3 Router App](../targets/advantech/README.md).
  **Native startup is blocked.** Identify the RS-485 device on the bench and
  include it in the release. The [replacement router and Wi-Fi antennas](../PARTS.md#current-dax-monitor-hardware)
  are on hand. [Revision, firmware and operating checks](engineering/hardware-bring-up.md#router-and-antennas)
  remain open.
- Guided setup, [pairing](engineering/pairing-lifecycle.md), protected service,
  [subscriber delivery](engineering/inter-monitor-protocol.md#notification-delivery)
  and [startup repair](requirements/requirements.md#startup-and-runtime-storage-recovery)
  are implemented. Both stations must confirm [scheduled plumber visits](requirements/requirements.md#scheduled-plumber-visits).
- Both stations [settle household notices](requirements/requirements.md#household-notification-timing)
  before delivery and send High Water stop instructions immediately on
  [input confirmation](requirements/requirements.md#panel-input-confirmation).
  Both apply the [five-minute check before easing STOP](requirements/requirements.md#water-level-warnings-and-recovery)
  to delayed warnings, reminders and requested advice. A pair requires
  [matching relief evidence](engineering/inter-monitor-protocol.md#notification-delivery)
  from the station that observed High Water. Delayed pump warnings and
  reminders use the same water-use decision as STATUS. A recovery can
  still call for a visit or a check with the other station.
- The first successful local warning submission qualifies a recovery even if
  power returns before the rest of the batch finishes. The follow-up goes to
  all subscribers. The monitor cannot verify handset delivery.
- [Monitoring](requirements/requirements.md#monitoring) includes activity
  totals, frequent starts and a separate one-pump advisory. That advisory
  alone imposes no water restriction. A missed-start warning can produce
  one [PUMP UPDATE](requirements/requirements.md#qualified-pump-concerns-and-notification-relay)
  before falling water confirms recovery. [STATUS CLEAR](requirements/requirements.md#administrator-review-of-pump-warnings)
  lets an administrator request a review at both stations from either monitor.
  The reply identifies any station that did not confirm. One-pump recovery can restore normal
  water use automatically. Field start rates and missed short
  transitions remain unverified. Text `HELP LOG` for history examples.
- The common one-second reader uses controller requests, demand and supply.
  Both stations [qualify panel alarms](requirements/requirements.md#panel-alarm-qualification)
  from confirmed observations.
  The [input schedules and current switches](../hardware/README.md) remain
  proposed. Motor current cannot establish flow.
- [Automatic restart](engineering/stall-safeguards.md) includes a firmware
  watchdog and a separate software reset limit. The proposed Omron timer,
  DAS-loss recovery, annual exercise, output polarity, intentional stop and
  boot recovery still need physical qualification. Firmware-only restart
  remains available.
- The [simulator](engineering/simulator-introduction.md) offers the two-story
  Preview and an optional equipment tour from Preview or Guides.
- Windows setup and isolated workstation/CI installation checks exist. Remaining
  consumer-desktop, signing and physical-reboot checks are in TODO.

## Reader Guides and Fieldwork

[Published Guides](../../guides/README.md) lists the individual PDFs.
The [complete homeowner notebook](../../notebook/sun-chelan-notebook.pdf)
combines the household and trade sections for print review. The
[source and build instructions](guides/README.md) identify the editable originals. The Electrical & Controller Reference Guide shows six Lakeside and
eight Sand Filter [modeled operating states](requirements/electrical-instruction-and-failure-analysis.md#normal-operation-in-d1-and-d2)
including High Water at both stations. The [installation worksheets](../../guides/README.md#monitor-installation-field-worksheets) carry the pickoff schedules. Troubleshooting field guides remain print candidates until their
model-specific equipment details are confirmed. The maintainer PDF is a local build.
New-router provisioning still needs hardware qualification and
[complete instructions](../../TODO.md#documentation).

The [HOA manual](sources/hoa-system-operating-manual.md#if-tap-water-stops-unexpectedly)
describes the Lakeside well interlock as it is intended to work after installation.
The [hardware register](../hardware/README.md) and [field checklist](engineering/hardware-bring-up.md#shared-well-interlock-and-ro-alarm-change--pending)
still show the interlock, RO alarm change and breaker work as pending. Do not
rely on automatic well shutoff until the installed interlock passes its tests.

The homeowner guide leaves pump selection to the plumber. The electrical guide covers
[manual control and the low-level cutoff](engineering/panel-sequence.md#circuit-evidence).
The optional monitors await field installation and testing. The separate
[monitor guides](../../guides/README.md#optional-septic-monitoring) hold
the Lift Station walkthrough, later Sand Filter setup and a private service record template.
For visits to the sand filters, see the [site access requirements](engineering/site-access-and-neighbor.md).

See [monitor parts and sources](../PARTS.md#current-dax-monitor-hardware).
Lakeside retains the
4 A CB5 provisionally, below the recommended 6 A minimum. [Protection and 120 VAC recovery](engineering/hardware-bring-up.md#monitor-supply-and-breaker-qualification)
remain unverified at both stations.

## Known Limits

- Lakeside shunt-trip alerts run in the simulator. The [Lakeside pickoff schedule](engineering/fieldwork/lakeside-monitor-wiring-worklist.md#pickoff-schedule) specifies direct sensing at K3 terminal 5 on IN9. Native acquisition awaits field verification and release configuration.
- Router sensing, carrier, clock, storage/power-loss and runtime acceptance require
  real equipment. Software tests and PDF checks are not physical acceptance.
- Lakeside's IR3 latch masks independent Lead/Stop states. Stop-priority and
  alternator behavior after control-power loss retain explicit field holds.
- The [plumbing draft](sources/notebook/plumber.txt) rounds the
  [estimated static pressure](engineering/virtual-physical-system.md#site-facts-and-assumptions)
  to about 130 psi. Operating pressure remains unmeasured. The
  [historical test near the well](engineering/references/site/historical-records.md)
  concerned a different section of pipe.
- The volume available before a spill remains unknown. Manifold elevations
  and the contribution of the upstream tanks are unverified. The
  [tank layout and hydraulic limits](engineering/lakeside-tank-layout.md#unresolved-hydraulic-information)
  distinguish the dosing tank estimate from actual storage.
- Sand Filter contactor identity and incomplete controller symbol references/pins
  remain unresolved. See [open drawing/equipment checks](engineering/hardware-bring-up.md#open-drawing-and-equipment-checks).
- Temperature diagnostics exist; qualified automatic temperature notices remain
  pending.
