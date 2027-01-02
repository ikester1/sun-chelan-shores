# Project Documentation

For a household or service visit, start with the
[complete notebook](../../notebook/sun-chelan-notebook.pdf). For a change
to the project, identify the evidence first. [Current Status](status.md)
summarizes what works today, [Architecture](architecture.md) traces software
decisions and [Project Principles](../../docs/project-principles.md) explains
the maintenance goals. Use [Documentation Authority](../../docs/authority.md)
when two sources disagree.

| Need | Start here |
| --- | --- |
| Approved behavior | [Requirements](requirements/requirements.md) |
| Controller exhibits and fault analysis | [Electrical instruction and failure analysis](requirements/electrical-instruction-and-failure-analysis.md) |
| Printed controller field procedures | [Field troubleshooting sources and preview](guides/README.md#septic-controller-field-troubleshooting) |
| Rationale for the present design | [Design Decisions](decisions/decisions.md) |
| Installed and proposed wiring | [Hardware Configuration Register](../hardware/README.md) |
| Build, test and package | [Development](development.md) |
| Install, maintain and recover | [Deployment](deployment.md) |
| Wire format and compatibility | [Inter-Monitor Protocol Reference](engineering/inter-monitor-protocol.md) |
| Paired installation, enrollment and removal | [Pairing Lifecycle](engineering/pairing-lifecycle.md) and [Internal Storage Repair and Monitor Replacement](engineering/configuration-backup.md) |
| Observable controller signals | [Panel sensing review](engineering/panel-sensing-capability-review.md) |
| Current implementation and limits | [Current Status](status.md) |
| Unfinished work and open decisions | [Active Backlog](../../TODO.md) |
| Checks to do on real hardware and at installation | [Hardware and installation checklist](engineering/hardware-bring-up.md) |
| Reader background and needs | [Target Audience Profile](../../docs/audience-profile.md) |
| Writing and visual conventions | [Writing Style Guide](../../style_guide.md) |

## Reader Guides

The [guide source index](guides/README.md) pairs each publication with its
editable original. Household instructions and the guest handout assume the
existing controls. The trade guides supply hydraulic and electrical details.
The [optional monitoring section](../../guides/README.md#optional-septic-monitoring)
covers the first Lift Station monitor, service and later Sand Filter expansion.
The Software Maintainer Reference explains how a station reading becomes
a message and which tests protect that behavior.

From the septic project directory, run `make system-docs` for the HOA and trade
guides or `make docs` for all six septic guides in [guides/](../../guides/README.md).
