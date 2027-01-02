# Optional septic monitoring

A homeowner away from the lake can’t hear the Lakeside horn. The uphill
Sand Filter station has no horn of its own. The proposed monitors would
report conditions at either station by text, giving the households a way
to coordinate a service call even when everyone is away.

Each station’s panel still controls its pumps. A monitor can compare a
pump request with motor current, but only a separate check can confirm
water delivery. The [well shutoff](../docs/field-guides/well-pump-interlock.md)
is a separate electrical project. Both await installation and testing.

![A sample weekly update on a virtual phone](../docs/introduction/weekly-update.png)

## Where to start

- **Homeowners** can [download the Windows simulator](https://github.com/ikester1/sun-chelan-shores/releases/tag/distribution-9)
  and compare a routine weekly update with a high-water warning. It uses
  virtual phones and sends no real texts. The
  [Monitor User Guide](../guides/monitor_guide.pdf) explains subscriptions,
  status requests and responses to warnings.
- **Installers** can identify the components in the [parts list](../septic/PARTS.md)
  and compare the [installation guide](../guides/monitor_service_guide.pdf)
  with the [hardware register](../septic/hardware/README.md) to distinguish
  proposed connections from verified equipment. The [router software](https://github.com/ikester1/sun-chelan-shores/releases/tag/monitor-1.13-bench)
  is for bench testing only. Monitoring cannot start with this build.
- **Developers** can test the shared rules in the simulator. The
  [bench fixture](../septic/bench-fixture/README.md) is designed to present
  equivalent station signals to a physical monitor. Qualification is pending.

## Where the Python lives

| Part | Responsibility |
| --- | --- |
| [Shared code](../septic/core/) | Interpret inputs, decide what to report, handle messages and preserve state |
| [Cellular router](../septic/targets/advantech/README.md) | Read real inputs and integrate with router services |
| [Simulator](../septic/targets/simulator/) | Model water, floats, panels, time and virtual phones |
| [Bench fixture](../septic/bench-fixture/README.md) | Exercise a monitor independently against recorded expectations |

Before changing software, check the [current limits](../septic/docs/status.md),
[maintenance walkthrough](../docs/maintenance.md) and [septic instructions](../septic/AGENTS.md).

[Project overview](../README.md) · [Homeowner notebook](../notebook/README.md) · [Septic records](../septic/README.md)
