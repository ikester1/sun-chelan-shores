# Septic Wastewater System

The septic system at Sun Chelan Shores extends about half a mile uphill from the lake
to the sand beds. Two pumping stations overcome the rise in elevation.
Between them, settling tanks and sand beds remove solids and treat the
wastewater before it reaches the drainfield.

![The blue route runs from the lakeside homes to the sand beds and the purple route continues to the drainfield](docs/images/septic-system-overview.png)

1. **Lakeside, in blue.** Each home discharges to one of three septic tanks.
   Liquid flows by gravity into a fourth tank. Two pumps alternate, lifting
   batches of liquid about 300 feet to the sand filter. An automatic valve
   distributes successive batches among four beds.
2. **Sand Filter, in purple.** Filtered water drains into a collection tank.
   A second pair of pumps lifts it about 45 feet to the drainfield, where
   treatment continues in the soil.

The [HOA Septic System Guide](../guides/hoa-system-operating-manual.pdf)
explains normal pumping cycles, the panel lights, alarm response and what
to cover at the annual inspection. Leave a copy of the
[Guest Handout](../guides/guest-handout.pdf) with both contacts filled in
for visitors.

## Service and drawings

The [plumber's guide](../guides/plumber_hydraulic_guide.pdf) follows the route
above. It includes the [tank layout](docs/engineering/lakeside-tank-layout.md#confirmed-site-information),
pump models, pipe sizes and sketches of the sand beds and drainfield.

The [electrical guide](../guides/electrical_controller_reference_guide.pdf)
pairs photographs of the panels with schematics traced from the equipment.
For example, the two views below show the Lakeside control panel and how
it connects to the separate alarm enclosure.

| Inside the Lakeside panel | Controller and alarm wiring |
| --- | --- |
| [![Lakeside control panel interior](../docs/introduction/lakeside-panel.png)](docs/engineering/references/lakeside-panel/README.md) | [![Lakeside controller and alarm schematic](../docs/introduction/lakeside.png)](../guides/electrical_controller_reference_guide.pdf) |

The [Lakeside photographs](docs/engineering/references/lakeside-panel/README.md)
include the markings on the pump and motor control box. The
[Sand Filter photographs](docs/engineering/references/sand-filter-panel/README.md)
identify the components visible in the uphill panel. The editable KiCad
drawings cover [Lakeside](docs/engineering/lakeside-schematic/lakeside-controller.kicad_sch)
and [Sand Filter](docs/engineering/sandfilter-schematic/sandfilter-controller.kicad_sch).

[Homeowner notebook](../notebook/README.md) · [All seven guides](../guides/README.md) · [Shared freshwater supply](../freshwater/README.md) · [Project overview](../README.md)

## Optional septic monitors

The existing control panels operate the pumps independently. Each proposed
monitor reads signals from one panel and reports conditions by text.
It can compare a request to run with evidence of motor current. Confirming
that water actually moved still requires a separate check.

The design combines [off-the-shelf components](PARTS.md#current-dax-monitor-hardware)
with [Python software](core/) running on a cellular router.

The [Septic Monitor Guide](../guides/monitor_guide.pdf) starts with Lift Station
texts and warnings, then shows the equipment and how to check a repair.
The [monitors](docs/status.md) and a
separate [well shutoff](../docs/field-guides/well-pump-interlock.md) both
await installation and testing on site.

### Explore the simulator

The [Windows simulator](targets/simulator/windows/README.md#for-the-recipient)
models both pumping stations and runs the same monitoring rules as the hardware
version. It sends no real texts and has no connection to the pumps.

<details>
<summary>See the virtual cellphone and both stations</summary>

![A weekly text on a fictional homeowner's phone](../docs/introduction/weekly-update.png)

After installation, choose **Sun Chelan Shores Septic Simulator** from Start.
Select **Next** for the phone demonstration or **Exit tour** to try the
controls yourself.

![The two virtual stations with tank levels, floats and control panels](../docs/introduction/simulator.png)

Start the clock and watch the water levels. Compare a quiet weekday with
one home occupied to a weekend with all four. The
[first-launch instructions](docs/sources/simulator/homeowner-invitation.md#first-launch)
explain how to change the speed and open a virtual cellphone.

</details>

## For maintainers

Start with [AGENTS](AGENTS.md), [status](docs/status.md),
[TODO](../TODO.md) and the [documentation index](docs/README.md).
The [hardware register](hardware/README.md) separates installed wiring and proposals.
Follow [Electrical instruction and failure analysis requirements](docs/requirements/electrical-instruction-and-failure-analysis.md)
for controller/troubleshooting exhibits and [Project Principles](../docs/project-principles.md)
for long-term maintenance.

## Monitor Bench Testing

The [Septic Monitor Test Fixture Guide](bench-fixture/pcb/output/pdf/das-fixture-assembly-and-test.pdf)
shows how to build the fixture, run prepared experiments and compare the
monitor’s texts with the fixture history. It includes example requests for
an AI assistant. Download [K9-Pico-Windows.zip](https://github.com/ikester1/sun-chelan-shores/releases/download/fixture-k9-1/K9-Pico-Windows.zip)
to load the Pico from Windows. The [fixture project](bench-fixture/README.md)
contains the hardware design, software and test cases.

## Windows Evaluation Setup

Under **Assets** in [Septic Simulator for Windows](https://github.com/ikester1/sun-chelan-shores/releases/tag/distribution-9),
download the file ending in `-setup.exe`. Run it and open **Sun Chelan Shores
Septic Simulator** from Start. [Windows setup](targets/simulator/windows/README.md)
covers the bundled guides, saved data and installation checks.

## Ubuntu/WSL Simulator

From `septic/`, run `./start_simulator` to start both station servers.
The launcher verifies both and asks before replacing a running simulator.
Use `./stop_simulator` when finished. It leaves browser windows open.
Codex follows the [non-interactive/restart policy](AGENTS.md#simulator-startstop-requests).

Open the [Septic System Simulator](http://localhost:8088/simulator).
Choose **New Cellphone** to open a compact phone if the browser allows
popups. The [old launcher](http://localhost:8088/phone-launch) directs
you to this button. The [Lift Station service page](http://localhost:8088/admin)
and [Sand Filter service page](http://localhost:8089/admin) provide practice access;
this is not native authentication acceptance.

Each simulated station runs its own copy of the shared rules and keeps its
own state. A fresh run resets water levels, statistics and time. Subscriptions,
pairing and site configuration normally persist under
`~/.local/share/septic-monitor/`. The installed target has a separate
policy for preserving meter readings.

The [simulator reference](docs/engineering/simulator-introduction.md) explains
the Preview, tour, phone and layout. The
[physical model](docs/engineering/virtual-physical-system.md) documents
the assumptions behind water levels, timing and flow. The simulator alone
provides a bounded view of current wire traffic.

## Native Installation and Recovery

The [router package](https://github.com/ikester1/sun-chelan-shores/releases/tag/monitor-1.13-bench) is for bench
testing only. Monitoring cannot start without a verified RS-485 device.

Follow [Deployment](docs/deployment.md), the [Advantech target](targets/advantech/README.md)
and [hardware acceptance](docs/engineering/hardware-bring-up.md). The ICR-3241W v3
package contains core, one native adapter, lifecycle/CGI integration and bundled
tests, with no simulator assets. Site data is separate from application files.
Commission firmware, mapping, clocks, SMS, breaker recovery and storage before acceptance.

## Development and References

[Development](docs/development.md) owns dependencies and build/test/package commands.
[Architecture](docs/architecture.md) maps code owners and persistence;
[requirements](docs/requirements/requirements.md) define approved behavior;
[decisions](docs/decisions/decisions.md) retain its rationale.
The [protocol](docs/engineering/inter-monitor-protocol.md) is the sole wire contract.

Find editable sources and preview commands in [guide maintenance](docs/guides/README.md).
Use [workspace reconstruction and packages](docs/development.md#workspace-reconstruction-and-packages)
for a full clone or septic-only archive and [deployment](docs/deployment.md#installation-data-backup-and-restore)
for separately backed-up site data.

Focused checks and the normal suite do not authorize multi-year runs. Optional
[T1–T10 scenarios](docs/engineering/on-request-testing.md) require a request;
physical equipment and real SMS receipt remain separate acceptance evidence.
