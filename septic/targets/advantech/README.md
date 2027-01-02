# Advantech ICR-3241W Target

Offline checks cover the ICR-3241W adapter. Acceptance on the router is
still pending. The adapter handles native SMS submission, forwards incoming
messages from the receive hook and serves authenticated CGI requests.
The simulator shares the monitoring rules, Modbus TCP/RTU decoding,
queues, plumber appointments, settings and supervision.

The [bench prerelease](https://github.com/ikester1/sun-chelan-shores/releases/tag/monitor-1.13-bench) includes
`septic_monitor.v3.tgz` and its SHA-256 checksum. Monitoring remains blocked
until a release supplies the verified RS-485 device path.

To build from source, install the [workstation and document tools](../../docs/development.md#development).
From `septic/`, run `make package`. It checks the published guides and
builds missing local schematic evidence and the maintainer reference.
The router upload is `dist/septic_monitor.v3.tgz`.

If those local builds and the published guides are already current, you
can build just the Router App from `septic/` with
`python3 tools/package.py --target advantech /tmp/septic_monitor.v3.tgz`.

Use the [v3 catalog](https://icr.advantech.com/products/software/router-apps/category/v3)
for full Python 3 and pduSMS. The [upload name](https://icr.advantech.com/docs/application-guides/extending-router-functionality-router-apps.html)
must match the archive root `septic_monitor`. Firmware installs it under
`/opt/septic_monitor`. The package omits the optional `etc/requires`
catalog field. Verify firmware compatibility separately using the
[commissioning checklist](../../docs/engineering/hardware-bring-up.md#router-and-antennas).
Runtime checks still enforce interpreter, module and device prerequisites.
The supported web entry is Customization → Router Apps → Septic System Monitor,
with `/module/septic_monitor/index.cgi` as the direct URL. A home-page tile is not
assumed or installed through undocumented modifications.

Use the [Monitor Installation & Service Guide](../../../guides/monitor_service_guide.pdf).
The Router App includes a copy at `/opt/septic_monitor/docs/guides/monitor_service_guide.pdf`.
Setup starts monitoring once enrollment or first administrator creation
succeeds and runtime prerequisites including the release serial device are met.

The current native Lakeside map is IN0 High Water,
IN1 S2 additional-pumping request, IN2 latched Lead demand, IN3 S1 timed-pumping
request, IN4/IN5 Pump 1/2 motor current, IN6 control power, IN7 common
panel alarm and IN8 automatic-control supply. These are controller-side signals;
they do not provide independent Lead/Stop float positions or prove motor operation.
The [proposed IN9 connection](../../docs/engineering/fieldwork/lakeside-monitor-wiring-worklist.md#pickoff-schedule)
for shunt-trip voltage is absent from the native map pending field verification
and release configuration. It cannot confirm that the well breaker opened.
Use the selected role's current wiring references and verify every channel against
the installed panel. Keep the installed channel assignments and any discrepancies with the equipment records.
[etc/check](etc/check) lists all detected missing prerequisites and fixes, including absent
Python. [etc/init](etc/init) manages one supervisor/monitor. An admitted start
publishes the RAM SMS hook before requesting the supervisor.
An existing hook owned by another application is never overwritten. `etc/check`
reports requirement, finding and resolution for detected failures; verify required modules on the installed runtime. Required prerequisites prevent
startup. Qualify actual text delivery, power recovery and panel indications on site.
Installer preservation of
site data is intended, with native update/boot/storage acceptance still pending.
See [stall recovery](../../docs/engineering/stall-safeguards.md) for bounded child
restarts, full-monitor reset qualification and the independent firmware watchdog.

The CGI uses the vendor server and router authentication; no separate protected HTTP
server is started. The commissioned visitor option uses its own limited LAN listener. `/etc/htpasswd` linkage and REMOTE_USER behavior require actual
firmware testing; lack of authentication fails closed. CSRF tokens guard changes.

Persistent installation data is outside /opt. A bounded alert-episodes.json beside the meter snapshots preserves notification episodes across reboots. It is saved on notification transitions by existing I/O workers, not input polling. Uncertain state favors another warning; physical power-cut/flash testing remains open. Clock maintenance, native SMS errors,
hook limits/authorization, serial direction/port ownership, temperature support,
power loss, flash guarantees, reboot/update behavior and end-to-end delivery still
need hardware verification. No real SMS or router configuration changes were made
while developing this target. Start with the [router and antenna checks](../../docs/engineering/hardware-bring-up.md#router-and-antennas)
before the bench sequence. The clock and temperature checks remain open.

## Replacement Configuration

The same package serves Lakeside and Sand Filter. See
[internal repair and replacement](../../docs/engineering/configuration-backup.md).
Internal repair copies remain in nonvolatile installation storage. No additional target package is used.

Service access uses the modem administrator credentials (Service Password), not
SMS Administrator permission. Pairing starts through Service Sign-In and requires one-time SMS administrator approval.
The public Wi-Fi listener cannot dispatch installation changes. See
[local service access and commissioning checks](../../docs/engineering/local-service-access.md).

## Native Diagnostics and Manufacturer Evidence

[Architecture](../../docs/architecture.md#stable-service-access) and
[Deployment](../../docs/deployment.md#local-wi-fi-at-either-station) own the
visitor page and vendor HTTPS service boundary; the fixed local URL comes from
[local_access.py](../../core/local_access.py). No alternate vendor home-page
patch or landing-page design is pending.

Native diagnostic values come from the adapter and
[system_information.py](../../core/system_information.py); unavailable values
stay unavailable. Temperature parsing and a high-temperature diagnostic finding
exist, but automatic temperature notices and actual sensor support remain open.
The [hardware checklist](../../docs/engineering/hardware-bring-up.md#open-drawing-and-equipment-checks)
owns device-wide SMS accounting, firmware authentication, diagnostic fields and
runtime qualification. See [TODO](../../../TODO.md) for remaining work.

## v3 SDK and Reference Applications

The engineering baseline is Advantech's [ModulesSDK at 106f7cd](https://bitbucket.org/bbsmartworx/modulessdk/src/106f7cdbec899e6074339afe8e043004976f2157/)
and [RouterApps at bfb4139](https://bitbucket.org/bbsmartworx/routerapps/src/bfb413933f0486b316f5a573d774a7d67478925e/).
The SDK identifies itself as 2.2.11. Its changelog lists further web-session
changes under “next”. Match the delivered firmware separately. This is an
interpreted application for conventional v3 ICR-OS. It ships no SDK binaries,
cross-compiled libraries, alternate web server or replacement firmware.

### Package and lifecycle

* SDK `modules/Rules.mk` selects examples 1–8 and the template for v3.
  Example 9 changes S1 branding. Examples 5 and 6 demonstrate network services
  that this monitor does not expose. Example 8 and the minicom and nano apps
  install command links. The monitor runs directly from its own directory.
* [Package layout and callbacks](https://icr.advantech.com/docs/application-guides/extending-router-functionality-router-apps.html),
  example 1, `scripts/maketgz` and `scripts/gen_metadata.py` govern the upload.
  Use one matching directory, root ownership, explicit permissions, normalized
  timestamps and gzip without a host filename. The builder generates
  `etc/version` from the project's protocol.target revision. The catalog uses
  `requires` for hardware features and `depends` for apps. Neither certifies a
  carrier firmware version or the presence of working Python extensions.
* On add or update, `etc/install` seeds only an empty data directory and
  links the authentication file. Firmware then calls `init defaults` and
  `init start`. Defaults succeeds without touching site data, including when
  invoked separately during a reset. Firmware may erase storage independently.
  Its update backup of `etc/settings` cannot restore this application's
  `/var/data/septic-monitor`. Stop precedes replacement or removal.
  Uninstall removes only our own SMS hook and retains installation records.
* Examples 2–4 and 7 illustrate vendor CGI integration. Example 7 bundles
  `um.py` and SDK shared libraries with its sample Python CGI. Our CGI needs
  neither. The wrapper requires the `www/.htpasswd` link to `/etc/htpasswd`.
  The adapter separately checks firmware `REMOTE_USER` against configured
  identities and the service checks tokens on JSON changes. Do not treat
  SDK development code or the [S1 web rules](https://icr.advantech.com/docs/application-guides/extending-router-functionality-constraints.html)
  as evidence of session behavior on this router.

### Interpreter and internal storage

The [full v3 Python 3.12.9 archive](https://icr.advantech.com/products/software/router-apps/download/1289/python3-3.12.9.v3.tgz)
contains the standard modules and ARM extensions used by the monitor, including
`_ctypes`, `fcntl`, `termios` and `_zoneinfo`. The files alone cannot establish
that the firmware loader resolves their dependencies. The vendor installer
may leave an existing system Python in place. [etc/run](etc/run) tries the
app interpreter first and sets UTF-8 and disables bytecode writes for its
children. Run maintenance commands through that launcher.

The archive includes the timezone reader without station TZif data.
The launcher puts the packaged Pacific and UTC files first on
[PYTHONTZPATH](https://docs.python.org/3.12/library/zoneinfo.html#environment-configuration).
The two unmodified files and license notices in `zoneinfo/` come from the
[tzdata 2026.6 wheel](https://pypi.org/project/tzdata/2026.6/). To refresh,
verify the wheel against the [dependency digest](../simulator/windows/dependencies.json),
copy `tzdata/zoneinfo/America/Los_Angeles`, `tzdata/zoneinfo/UTC` and both
license files, then test winter and summer offsets without system zone files.
Review this data when local time rules change. Timezone rules do not set the clock.

The [v3 pduSMS 1.3.1 archive](https://icr.advantech.com/products/software/router-apps/download/1269/pdusms-1.3.1.v3.tgz)
installs the [sender](../../docs/engineering/advantech-sms-integration.md)
at `/opt/pduSMS/bin/pduSMS`. Reference archive SHA-256 values identify the
files inspected, without restricting future firmware-compatible updates.

| Archive | SHA-256 |
| --- | --- |
| python3-3.12.9.v3.tgz | `bd30f3ff659696f122ca6603a38da4ad3ce7e1ddf64e5360696cf0235f0a5695` |
| pdusms-1.3.1.v3.tgz | `b545b1fce01cb2e88a6cfdcf6062284e6030db58104bc0d493bc9099f9e19881` |

### Serial port and firmware commands

Example 5 acquires `um_lock` before `um_com_open`. The current
[SDK lock implementation](https://bitbucket.org/bbsmartworx/modulessdk/src/106f7cdbec899e6074339afe8e043004976f2157/library/um_lock.c)
uses `/run/lock`. The [programming note, page 17](https://icr.advantech.com/support/router-models/download/294/programming-of-router-apps-20241115.pdf#page=17)
names `/var/lock`. Verify they lead to the same locks on the router.
[serial_port.py](serial_port.py) publishes a complete ten-column decimal PID
plus newline at `LCK..<device basename>` before each RTU open. The private
RAM file stays locked through descriptor close. A new worker can reclaim its
own abandoned hard link. A foreign claim blocks reading even if it appears
stale. Identify and stop its owner before investigating further. The shared
reader also takes a nonblocking lock on the device. Both conventions are
advisory. Disable competing serial services.

The [reference Modbus bridge](https://bitbucket.org/bbsmartworx/routerapps/src/bfb413933f0486b316f5a573d774a7d67478925e/modules/mbio2iec104/source/ctmodbus.c)
checks the port type and requests RS-485 mode. Example 5 is a serial server.
Neither identifies this unit's UART or proves automatic transmit direction.
Compare `status ports`, the [SER connector](https://icr.advantech.com/docs/manuals/6.6.2/icr-3200/hardware.html)
and measured bus turnaround before fixing the release device. The reader
does not yet request a driver-specific direction mode.

The [CLI reference](https://icr.advantech.com/docs/application-guides/command-line-interface-6.6.2.html)
documents `status mobile`, `status sys`, `status module`, the named xbus
process watchdog and `io set out0`. A successful command cannot establish
SIM delivery, watchdog expiry, physical polarity or power interruption.
The [bench sequence](../../docs/engineering/hardware-bring-up.md#icr-3241w-bench-sequence)
owns those checks.

### Forum evidence

The [ICR-3232 Node-RED discussion](https://discourse.nodered.org/t/data-fetch-persistency/85548)
describes constrained package installation and trouble retaining data during
outages. [Python users](https://discuss.python.org/t/have-no-timezone-keys-for-zoneinfo-on-windows-11-installation/43083)
report missing zone data despite an installed interpreter.
[Serial developers](https://stackoverflow.com/questions/30316722/what-is-the-best-practice-for-locking-serial-ports-and-other-devices-in-linux)
describe how lock files and descriptor locks can miss each other.
These reports suggest offline startup, contention and interruption tests.
They provide no ICR-3241W measurements. See also the
[SMS forum evidence](../../docs/engineering/advantech-sms-receive-research.md#supporting-source-evidence).
