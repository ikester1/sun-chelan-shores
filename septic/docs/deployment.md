# Deployment and Recovery

A package can pass its local tests before a particular router is ready
for service. Follow the [Advantech target instructions](../targets/advantech/README.md)
and the [hardware checklist](engineering/hardware-bring-up.md).
The procedure for a factory-new ICR-3241W still needs a bench test.

Download `septic_monitor.v3.tgz` under **Assets** in the
[monitor prerelease](https://github.com/ikester1/sun-chelan-shores/releases/tag/monitor-1.13-bench) or build
it with `make package` in `septic/`. **Bench testing only.** The package leaves
the RS-485 device path blank, so monitoring cannot start.

1. Match the ICR-3241W label to the
   [carrier firmware table](https://icr.advantech.com/docs/firmware/by-model/download.html)
   and install the [v3 full Python 3 and pduSMS Router Apps](https://icr.advantech.com/products/software/router-apps/category/v3).
2. Upload `septic_monitor.v3.tgz` intact through **Customization → Router Apps**.
   The application installs under `/opt/septic_monitor`. Installation settings
   and persistent data normally reside under `/var/data/septic-monitor`.
3. Run `/opt/septic_monitor/etc/check`. Verify the runtime, SMS utility, serial
   device and authentication before enabling monitoring. On a commissioned
   router use `/module/septic_monitor/index.cgi` at the configured HTTPS address.

Use the [Monitor Installation & Service Guide](../../guides/monitor_service_guide.pdf)
for installation worksheets and service checks. New-router preparation
still needs [hardware qualification](engineering/hardware-bring-up.md) and
[complete instructions](../../TODO.md#documentation). Verify the serial device
on the bench before assigning it.

Firmware calls `etc/install`, `etc/init defaults` and `etc/init start`.
Installation seeds an empty data directory. Defaults leaves site records alone.
Firmware's `etc/settings` update backup does not cover the monitor's data.
See the [v3 integration details](../targets/advantech/README.md#v3-sdk-and-reference-applications).

Before updating, retain the current package and back up installation data outside
the application directory. Record both versions and the hardware and firmware
revision. Check service status, acquisition and two-way
texting after update. If rollback is necessary, reinstall the prior package
without replacing compatible installation files. Repeat those checks.
This rollback sequence is a proposed procedure pending a drill on hardware.
Never record real credentials, subscriber data or access codes in Git.

## Installation Data Backup and Restore

Keep site state separate from source and development data. Simulator templates
are under `targets/simulator/`; state normally lives under
`~/.local/share/septic-monitor`. The native configuration is normally
`/var/data/septic-monitor/config.json`; volatile files default to
`/tmp/septic-monitor`. Confirm configured paths before restoring. Stop the
correct service, restore only to the intended station, preserve ownership and
permissions and verify station identity and pairing before restarting. Keep
carrier credentials in private site records, not Git. Use the hardware checklist
for physical inputs, time, SMS and storage after replacement or rollback.

## Service Readiness

Use `/opt/septic_monitor/etc/check` for all prerequisite failures and fixes,
`/opt/septic_monitor/etc/init start|stop|restart|status` for the monitor only,
and `/opt/septic_monitor/etc/tests` for its selected isolated unit suite.
Use `/opt/septic_monitor/etc/run` for native Python diagnostics so they inherit
the app's interpreter, UTF-8 and timezone search path. Keep the supervisor in
charge of the installed service. For development use `python3 -m core.monitor_service --config FILE`.
For simulation use the [simulator launch instructions](../README.md#ubuntuwsl-simulator).
The RAM `service.log` is bounded by truncation, not an enduring event log. A deliberate
stop disarms the watchdog; recovery policy belongs to [stall safeguards](engineering/stall-safeguards.md).

`etc/init status` exits successfully once the verified supervisor has fresh monitor
progress. Starting, recovery, stale health and a stopped monitor return nonzero.
Start and restart wait for the new supervisor to register. Check status before
treating the service as ready. Stop reports an error when firmware watchdog
disarm cannot be confirmed. Use the RAM service log and recovery report when
readiness does not return.

The installed SMS hook, status, stop and uninstall commands use the fixed
`/tmp/septic-monitor` runtime even during settings writes. Start, restart and
prerequisite checks require readable, consistent settings. Retry after a busy
writer finishes. A busy or unverifiable web configuration returns HTTP 503.
Reload before retrying. Router authentication, the configured user list and
the request token still apply. A private configuration must prove its own
runtime and cannot install or remove the firmware SMS hook.

## Local Wi-Fi at Either Station

Use the ICR-3241W [built-in access point](https://icr.advantech.com/docs/manuals/6.6.2/icr-3200/configuration.html).
Set the country for the installation. Bridge the open **`Septic Monitor`**
SSID to ETH0 and assign **192.168.1.1/24** to that LAN. Use only the router's
DHCP server. Keep the station LANs separate. When testing both stations on
one bench, disable the other station's AP and check the station name before
changing settings. ETH0 is available for temporary local service.
Keep router administration authenticated and deny Wi-Fi clients Internet transit.

After commissioning the LAN address, open **Service tools** in the authenticated
Router App. Choose **Enable visitor page**, then restart under **Monitoring service**.
Check the saved setting and **Listening** separately. Open the sticker URL on a
phone. If startup failed, check ETH0 and port availability before restarting.
**Disable visitor page** also takes effect on restart. This changes only
`local_wifi_enabled`, which defaults to off. The listener binds the
address and port of the fixed URL in [core/local_access.py](../core/local_access.py),
so it always matches the sticker; an older `local_wifi_address` setting is
converted on load and refused if it names a different address. The visitor
listener uses TCP 8080 with a /24 local-source restriction. The universal address
is **http://192.168.1.1:8080/**, resolved directly with no Internet, public DNS or
cloud redirect. Do not forward the visitor port from cellular service or provide
Internet transit to clients. Wi-Fi association is open; changes and restoration
remain protected by the authenticated HTTPS Router App. Verify iPhone behavior for the router's certificate.

The [universal sticker](labels/README.md) has a Join Wi-Fi QR and an Open Monitor
QR. Joining and opening are separate phone actions. Stay connected if the phone
reports no Internet; use the second QR if no landing page appears. Optional
Hotspot landing-page behavior may be evaluated during commissioning, but must
not be required for offline access. Verify fresh join, rejoin, both QR payloads,
coverage with the enclosure closed, site/role identification and operation with
cellular service disabled. Final printing and network acceptance remain held
until tested on the actual router and iPhone. No firmware configuration
or portal behavior is claimed verified by simulator tests.


## Cellular Configuration (SMS Only)

The station has no outside Ethernet connection. Configure the modem so the
cellular side carries SMS only:

- Firewall: deny all inbound and outbound IP traffic on the Mobile WAN
  interface, except outbound UDP 123 to the configured NTP servers and stateful replies.
  Cover IPv4 and IPv6. Prefer configured server addresses; if DNS is required,
  explicitly review its exception rather than assuming it works through a deny rule.
- Disable remote web/SSH access on the cellular side, remote/cloud management,
  dynamic DNS and automatic update checks.
- Disable the Mobile WAN connection check (ping to an outside host). With
  traffic blocked, it would restart the modem repeatedly.
- If the firmware has a monthly data limit, set it low as a backstop.
- Firmware, Router App and monitor package updates are installed locally over
  the maintenance Wi-Fi; there is no remote update path.
- Enable firmware SMS processing with the [restricted hook settings](engineering/advantech-sms-integration.md#authorization).
  Confirm an ordinary monitor text reaches the hook without granting router
  control to its sender. Never authorize all numbers.

Verify with the [hardware bring-up clock and SMS checks](engineering/hardware-bring-up.md)
before putting the monitor in service.
The data-volume estimate must be measured. Disabling WAN IP-ping restart does not
disable the monitor’s SMS PING command.

## One Package, Two Station Roles

The common package starts uninitialized. Open the monitor’s Wi-Fi page and
choose **Set Up This Monitor**. The protected router application also offers
**Set up or replace this monitor**. Sign in, supply this unit’s text number if
asked and confirm the connected panel. Follow the question about the other station.
For a first monitor, enter the administrator and optional site. For a second,
enter the running monitor’s number and choose **Connect**. **Prepare Approval
Text** opens a draft. A registered administrator of the running monitor sends
it from their phone. Wait for the list to synchronize.
See [guided setup](engineering/local-service-access.md#guided-setup).

Successful first setup or enrollment starts monitoring when runtime prerequisites
are available. The native serial-device path must be verified in the release.
Run the [hardware checks](engineering/hardware-bring-up.md) on site and repeat
them after input assignments change. Leave the
timer output disabled until qualified. The
[station identity reference](engineering/configuration-backup.md#station-identity) covers repurposing.
Keep the common SSID, local address and sticker unchanged.

## Replacement

Keep the retired unit disconnected. Install the common package on its
replacement, configure SIM and network access, then complete guided setup
and commissioning. When a paired station survives, enroll the replacement
with it to recover the complete subscriber list, preferences and permissions. See [internal storage repair and replacement](engineering/configuration-backup.md).
Do not configure acquisition parameters in the field. Confirm the RS-485 device
path on hardware and deliver that value in the release.
