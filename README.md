# Sun Chelan Shores Shared Infrastructure

The four homes at Sun Chelan Shores share a well and a septic system. This project brings
the HOA’s records together in a **homeowner notebook** that each household
can use, maintain and lend to a plumber or electrician one section at a time.

Much of the original information was scattered among handwritten notes,
marked-up drawings and receipts. We’ve compared those records with equipment
labels, photographed the installations and traced the wiring in both septic
control panels. The result connects a location on a map to a particular
pump, a part number and the drawing a technician needs to service it.

## Print the homeowner notebook

**[Open the complete homeowner notebook (PDF)](notebook/sun-chelan-notebook.pdf)**

Download the PDF and print one review copy in color, **single-sided on
US Letter** (8½ × 11 inches). Choose **Fit to printable area**. The drawings
are already oriented for binding. Punch the left edge and file the sheets in
a one-inch three-ring binder. Seven numbered cover sheets mark the sections.
The clickable index on page 1 lists the ranges for the three tabs.
**Annual responsibilities** starts on page 2 with the work to complete
before our Memorial Day meeting.

| Binder tab | What’s inside |
| --- | --- |
| [Household](notebook/household.pdf) | Annual responsibilities, calendar (page 3), pencil-in contacts (page 4), updates, freshwater, septic care, guest handout and field guide |
| [Plumbing](guides/plumber_hydraulic_guide.pdf) | Tanks, pumps, pipe routes, valves and the drainfield |
| [Electrical](guides/electrical_controller_reference_guide.pdf) | Panel photos, wiring diagrams and operating states at both stations |

**Review edition.** Installation and testing of the well shutoff are pending.
The plumbing guide is a draft. Check pump switch descriptions and print one
proof before making copies for all four homes. See
[printing, replacement and service visits](notebook/README.md).

## Find your way around

The [Site Orientation and Field Guide](guides/site-orientation-and-field-guide.pdf)
fits the access routes, equipment locations and model numbers for both
systems on two pages. It’s a useful starting point for a service call.

![The four lakeside homes, the blue pipe route uphill to the sand beds and the purple route to the drainfield](septic/docs/images/septic-system-overview.png)

*From the lake, follow the blue line from our homes to the sand beds about
300 feet higher on the hillside. The purple line continues to the drainfield.*

## From the turnaround to the drainfield

The four covers between the middle homes mark the first stage of treatment.
Solids settle in three septic tanks. Liquid flows by gravity to a fourth
tank, nearest the lake. Its two pumps alternate, sending the liquid uphill
in batches so the sand beds have time to drain between applications.
After filtration, a second station lifts the water another 45 feet or so
to the drainfield.

The [septic system records](septic/README.md) follow that route from the
[Lakeside tanks](septic/docs/engineering/lakeside-tank-layout.md#confirmed-site-information)
to the Sand Filter station. They include the pipe sizes, the locations of
valves and the equipment at each end.

## One well supplies four homes

![A shared well and six tanks supply four homes and summer irrigation on the fifth lot](docs/introduction/freshwater.svg)

The fifth lot uses well water for lawn irrigation in summer. The six tanks
store water under pressure, allowing us to draw water between
pump cycles. A pressure switch starts the pump as demand draws down the
reserve. Open **Freshwater** in the [Household tab](notebook/household.pdf)
for the well cross-section, well service, drinking water tests and what to do
if the water may be unsafe. The [freshwater records](freshwater/README.md)
connect the approval and original well test to our equipment list.

## Using the records for a service call

**Which pumps are in the Lakeside tank?** A [photo of the Lakeside pump label](septic/docs/engineering/references/lakeside-panel/lakeside-orenco-pfl3030-liquid-end-nameplate.jpeg)
shows Orenco **PFL3030**. That number identifies the hydraulic
assembly, often called the liquid end. The [plumber's guide](guides/plumber_hydraulic_guide.pdf) also gives
the model of the complete pump, **PF303012**. That distinction matters when
asking for a quote.

**Which drawing applies?** At the Sand Filter station, floats operate
switches at different water levels. The 1996 sketch records the proposed
elevations. The photograph identifies the panel on site, and the schematic
traces its connections. An electrician can use all three without assuming
that a proposed dimension was verified in the field.

| 1996 float sketch | Sand Filter panel | Wiring schematic |
| --- | --- | --- |
| [![Handwritten Sand Filter float elevations](docs/introduction/sand-filter-sketch.png)](guides/plumber_hydraulic_guide.pdf) | [![Inside the Sand Filter pump control panel](docs/introduction/sand-filter-panel.png)](guides/electrical_controller_reference_guide.pdf) | [![Schematic traced from the Sand Filter controller](docs/introduction/sand-filter-wiring.png)](guides/electrical_controller_reference_guide.pdf) |

*Select a preview to open its guide. We keep the [historical records](septic/docs/engineering/references/historical-system/README.md)
alongside the [record of installed equipment](septic/hardware/README.md) so
we can tell what was proposed, what we found on site and what still needs checking.*

## Guides by audience

| For | What they'll find |
| --- | --- |
| [Homeowners and the HOA](guides/hoa-system-operating-manual.pdf) | Everyday care, panel lights and the annual inspection |
| [Guests](guides/guest-handout.pdf) | A one-page handout to leave in the house |
| [Visiting service crews](guides/site-orientation-and-field-guide.pdf) | Access, landmarks and equipment models for both systems |
| [Plumbers](guides/plumber_hydraulic_guide.pdf) | Tanks, pipe routes, pumps, valves and the drainfield |
| [Electricians](guides/electrical_controller_reference_guide.pdf) | Panel photographs, schematics and troubleshooting for both stations |

[Browse all seven guides (PDFs)](guides/README.md)

## Other work in this project

We're also developing [optional septic monitors](monitoring/README.md)
that could text us about conditions at either station. The illustrated
[Septic Monitor Guide](guides/monitor_guide.pdf) starts with the Lift Station.
The [optional binder section](guides/README.md#optional-septic-monitoring)
includes installation, service and testing. GitHub has three downloads.

- [Septic Simulator for Windows](https://github.com/ikester1/sun-chelan-shores/releases/tag/distribution-9) lets you try the messages on simulated phones.
- [Septic Monitor for the router](https://github.com/ikester1/sun-chelan-shores/releases/tag/monitor-1.13-bench) is for bench testing only. Monitoring cannot start until the serial connection is verified and configured.
- [Fixture kit for Windows](https://github.com/ikester1/sun-chelan-shores/releases/tag/fixture-k9-1) loads the Pico for the [Septic Monitor Test Fixture](septic/bench-fixture/pcb/output/pdf/das-fixture-assembly-and-test.pdf).

A separate [well shutoff](docs/field-guides/well-pump-interlock.md) would
stop the well pump if the water rose too high at Lakeside. The monitors
and shutoff both await installation and testing on site.

## Maintaining this project

The [maintainer walkthrough](docs/maintenance.md) follows two examples from
source to verification. One traces the model of a pressure tank into the
printed field guide. The other follows a message through the monitoring
software. A new maintainer can work through either example independently
or with an assistant.

- **Records and guides.** Start with the [working instructions](AGENTS.md),
  [project principles](docs/project-principles.md), [audience profile](docs/audience-profile.md)
  and [style guide](style_guide.md). Use the [guide editing instructions](guides/README.md#update-the-published-septic-guides)
  and [source policy](docs/authority.md) to keep the publications consistent.
- **Equipment and drawings.** The [hardware register](septic/hardware/README.md)
  distinguishes installed equipment from proposals. Follow the
  [electrical drawing and troubleshooting requirements](septic/docs/requirements/electrical-instruction-and-failure-analysis.md).
- **Software.** See [development and testing](septic/docs/development.md),
  [current status](septic/docs/status.md) and [unfinished work](TODO.md).

Fill in contacts and access details by hand on the household copy. Keep
completed forms, passwords and private records off GitHub.

See [copyright and source credits](NOTICE.md) for the HOA materials,
aerial photographs, drawings and software dependencies.
