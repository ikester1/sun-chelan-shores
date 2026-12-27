# Hardware and Installation Checklist

The one place for checks that need the real monitors, panels, carrier or site.
Software tests already passed in development; they do not replace these checks.
Tick items here as they are done and note the date and result beside each.

## Router and Antennas

Use an isolated bench supply, the actual DAS and controlled test numbers.
Record dated results with the equipment records. Keep SIM identifiers,
passwords, phone numbers, serial numbers and site backups out of Git.

* [ ] Match the carton and unit to the [ordered ICR-3241W](../../PARTS.md#current-dax-monitor-hardware).
  Check the label revision, installed firmware, DIN clip, both plugs and the
  four radio connectors in use. Fit approved antennas before enabling radios. Do not infer revision from a date code.
* [ ] Establish T-Mobile US support for the exact revision and firmware **before
  changing firmware**. The [carrier table](https://icr.advantech.com/docs/firmware/by-model/download.html)
  lists 6.6.1 for Rev. 2.0, while 6.6.2 appears under PTCRB. Do not assume
  the listing covers 1.1 or 2.1. Obtain confirmation for any unmatched revision
  or build and review the [6.6.2 security and reset changes](https://icr.advantech.com/docs/firmware/6.6.2/release-notes.html).
  Record the supported update and recovery path and any licensing or service costs. A successful SIM registration
  alone cannot establish carrier approval.
* [ ] Verify the Mini-SIM and plan allow automated two-way messages, self-text
  and partner traffic. Confirm registration, signal quality and delivery at both
  stations with the [cellular restrictions](../deployment.md#cellular-configuration-sms-only).
* \[ ] Verify the cellular pair on ANT and DIV. The [Delta 47 band tables](https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/6468/DELTA47-SMAM-36.pdf)
  report maximum VSWR of 2.13 on B4/B66 transmit and 2.48 on B71 receive.
  Resolve the difference from [Advantech's requirement below 2:1](https://icr.advantech.com/docs/manuals/6.6.2/icr-3200/parameters.html)
  with the manufacturer or select a compliant pair. Verify cellular reception and two-way SMS with the enclosure closed.
* [ ] Check Taoglas antenna clearance on WiFi1 and WiFi2, LTE lead bends,
  DIN orientation, grounding screw access, SIM access, strain relief, enclosure
  seals and temperature. Verify the [built-in access point](#local-wi-fi-and-monitor-sticker--pending-installation)
  before final enclosure selection or printing the sticker.

## ICR-3241W Bench Sequence

1. **Router alone.** Back up the factory configuration securely. Establish
   local ETH0 access and protected administration. Install full v3 Python 3
   and pduSMS from the [catalog](https://icr.advantech.com/products/software/router-apps/category/v3).
   Check the startup interpreter, GIL, Unicode, timezone data, ctypes, RAM paths,
   permissions, pduSMS path and ownership of the SMS hook across reboot.
   Upload `septic_monitor.v3.tgz`. Verify the archive installs under
   `/opt/septic_monitor`, its recorded version, preflight messages and
   authenticated CGI. Confirm an unassigned serial device prevents monitoring.
   Follow the [Router App checks](#v3-router-app-acceptance) below.
2. **Serial assignment.** Identify the physical RS-485 UART on the actual unit.
   Exclude the modem AT port, console and conflicting serial services. Verify
   B(+)/A(−), reference, bias, termination, turnaround and exclusive access
   with the M-7058D-16. Test the [release settings](../../targets/advantech/bindings.py)
   (9600 8N1, unit 1, function 02, address 0, 16 inputs). Exercise known
   input patterns, one-second polling, missing replies, disconnect and recovery.
   Confirm the same device and direction behavior after cold boot. Fix the proven path in the native
   release and rerun the package checks. No field-selected port or guessed path.
3. **Before unattended operation.** Complete the clock, internal temperature,
   SMS, local access, power-cycle, storage, replacement and 72-hour checks below.
   Verify normal startup and service stop, the six-minute xbus watchdog and
   router-only recovery first. Keep timed power cycling disabled until the
   [independent electrical checks](#monitor-power-cycle-and-firmware-reboot) pass.
   Record exceptions and repeat affected tests after firmware changes.

## v3 Router App Acceptance

Use the [SDK and reference applications](../../targets/advantech/README.md#v3-sdk-and-reference-applications)
to interpret these checks. Use disposable installation data until backup,
recovery and access control pass. Keep live identifiers out of the notes.

* [ ] Record the exact Python, pduSMS and monitor versions, hashes and firmware.
  Check that the ordinary v3 archive is accepted and the listed app name and
  revision match. Time upload, startup, stop and update against the firmware UI
  timeout. Check system logs for failed callbacks. If the missing port blocks
  startup, verify the app stays installed and the protected page remains available.
* [ ] From the installed app, run `etc/run -VV`, `etc/check` and `etc/tests`.
  Compare the interpreter and environment under boot, CGI, shell and SMS.
  Verify ARM extension loading, child subreaper and parent-death handling,
  processes, local sockets, private modes, UTF-8, both TZif files and actual
  winter/summer offsets. Confirm no bytecode writes under `/opt`. Check built-in
  [clock behavior](#pending-clock-maintenance) separately.
* [ ] Verify `www/.htpasswd` resolves to the firmware's `/etc/htpasswd`.
  Test actual CGI privileges, administrator identity, rejected anonymous and
  non-admin requests, POST token checks, expired sessions, scripts and styles.
  Repeat after update. Complete [browser session checks](#browser-service-session-acceptance).
* [ ] Record `status ports`, the UART device and driver, and any alternate
  device names. Confirm `/run/lock` is writable RAM and supports hard links.
  Resolve the programming note's `/var/lock` against it. If the paths differ,
  resolve ownership with Advantech before release. Disable the serial server,
  console and competing readers on the selected port. With an isolated fixture
  verify a second SDK client and the monitor respect each other's claim. Check
  cleanup after timeout, stop, worker death and reboot. Do not delete foreign locks.
* [ ] Observe request and response on the isolated bus. Check for clipped
  final bytes, local echo, contention and missed first response bytes. Determine
  whether the driver switches direction automatically or needs RS-485 mode or
  RTS control. If explicit switching is required, implement and retest it before
  release. An open device or successful transmit alone cannot qualify the port.
* [ ] With synthetic settings and totals, exercise add, repeated defaults,
  same-name upgrade, cold boot, rollback and removal/reinstall. Verify just one
  supervisor and monitor, correct exit status, watchdog disarm and rearm, hook
  ownership and retained configuration, subscriptions, pair identity, counters
  and history. Check update order when Python and pduSMS also change. Test
  [storage recovery](#storage-power-loss-and-replacement--pending-hardware)
  from a separate backup. Never use a destructive emergency reset as a restart.
* [ ] Compare `status mobile`, `status module` and `status sys` with the web UI
  under registered, searching and SIM-unavailable conditions. Check labels,
  units, encoding, utility search path, return codes and timeouts. Confirm
  unknown fields stay unknown. Verify whether any device-wide SMS counter exists.

## Pending: Clock Maintenance

**Reminder requested by the owner:** raise this when we approach testing or deploying
on actual router hardware, rather than during routine simulator development.

* \[ ] Verify the RTC battery and time retention across an unpowered interval.
* \[ ] Configure NTP through the restricted cellular data session (UDP 123
only) and verify synchronization after startup and after a modem restart.
* \[ ] Check whether the installed firmware/modem/carrier can supply cellular time,
and distinguish one-time clock setting from automatic synchronization.
* \[ ] Verify Pacific timezone and daylight-saving behavior.
* \[ ] Observe startup clock corrections and behavior without network access.
* \[ ] Decide how the monitor detects an untrustworthy clock before relying on
calendar-based snapshot schedules or snapshot-age/downtime estimates.
* \[ ] With the cellular-side firewall blocking all IP traffic except NTP,
confirm short and long SMS still send and arrive, including replies.
* \[ ] Confirm the Mobile WAN connection-check (ping) restart is disabled and
the modem does not cycle over a 24-hour run.
* \[ ] Record the cellular data counter over one week; expect only NTP-sized
usage (a few KB).
* \[ ] Determine whether SMS still works with the router's mobile data
connection disabled outright, and record the result; the deployment
does not depend on it.

This check remains pending. No hardware settings have been changed. Pump runtime
measurement uses a monotonic elapsed-time clock; it does not depend on calendar
clock corrections. Current snapshots still use elapsed-time scheduling.

## Shared Well Interlock and RO Alarm Change — Pending

* \[ ] Complete the [well interlock field worksheet and plan](../../../docs/field-guides/well-pump-interlock.md).
  Record the verified installed arrangement and functional test results, and
  obtain explicit authorization for the as-built reconciliation described there.
  Install the dedicated monitor breaker at the same visit, but defer monitor
  equipment, outgoing supply cable and pickup wires. No software or installed-drawing
  change is authorized before confirmation.
* \[ ] During monitor commissioning, verify the planned [shunt-trip voltage input](../../../docs/field-guides/well-pump-interlock.md#monitor-the-shunt-trip-voltage).
  Verify that IN.COM1 terminates on the shared non-IS neutral and that the K3
  pickoff preserves trip-circuit operation. IN9 must assert with powered K3 trip
  voltage, stay inactive when CB4 is open with K3 commanded, and return inactive
  when the command ends. Check the physical breaker trip and manual reset separately.
* \[ ] Confirm the [Sand Filter control-breaker replacement](mountainside-control-breaker-assessment.md)
  is compatible with the separate standard breaker box; verify controller operation
  and record actual part and rating. Apply the [shared labels and wiring convention](panel-monitor-interconnect.md#proposed-identification-and-wire-convention-both-panels) during the respective installation stages.

## Monitor supply and breaker qualification

Use the [PS1 design limits](dc-power-supply-comparison.md), [schematic](monitor-schematic/README.md)
and the station worksheets below. Record station, part and revision, date,
measurements, test conditions, result and remaining holds. Use an isolated,
suitably protected test assembly and qualified personnel for mains tests.
Keep testing independent of the live pump and interlock circuits.

- [ ] **Before connecting a monitor**, verify PS1 is Phoenix Contact 1399933,
  24 VDC, UL 1310 Class 2, and K1 is Omron H3DT-N1 AC/DC24-240. Check the
  delivered terminal markings against A1, conductor sizes, stripping, retention
  and polarity. Verify 24 V at PS1 and at each load with the actual cable.
- [ ] **Lakeside CB5 is on hold for monitor use.** Confirm the on-hand Eaton
  FAZ-C4/1-NA-SP. The retained 4 A C-curve is below Phoenix's recommended
  6 A minimum. Leave CB5 OFF with its outgoing terminal isolated at the
  interlock visit. Obtain and record Phoenix's disposition for one UNO2 on
  120 VAC with this C4 and the qualified installer's protection assessment.
  Keep the load disconnected unless the discrepancy is resolved. If a change
  is needed, obtain approval and update the drawing and parts list first.
- [ ] **Both sites.** Check the independent branch, service disconnect,
  conductor protection, available fault current, interrupting and equipment
  ratings, upstream coordination, bonding and surge exposure. Document
  Sand Filter's own breaker and enclosure compatibility. Confirm that opening
  either monitor branch leaves its controller, alarm and pump controls functional.
- [ ] **Startup and breaker.** Obtain worst-case 120 VAC inrush data or capture
  peak, pulse duration and current-squared time integral under controlled
  cold starts, warm restarts and rapid interruption/restoration. Compare with
  the actual breaker curve and fuse data. Require a supported coordination
  assessment and no nuisance trips. A successful start alone cannot resolve
  the breaker discrepancy.
- [ ] **Brownouts.** On a controlled 120 VAC, 60 Hz source, record actual dips,
  slow falls and recoveries, repeated interruptions and a prolonged outage.
  Include one cycle at zero, ten cycles at 40% remaining voltage, 25 cycles at
  70% and a five-second interruption. Test warm and cold, with the actual load.
  Capture mains, PS1 output, switched voltage and K1 state. At nominal voltage
  require stable operation or automatic restart of both devices without a
  breaker reset, manual AC cycle, timer chatter or boot loop. Verify acquisition,
  Wi-Fi, SMS, settings and saved totals after each recovery. Record downtime.
- [ ] **Enclosures.** Trial-fit the rail, wiring, glands, antennas, cover and
  service access. Preserve PS1 ventilation and Omron spacing. Log air at each
  device with the door closed under summer load and after winter power loss.
  Confirm dry operation, cold restart, temperature and derating limits for
  every device, including K1 and the separate controller's DAS and current
  switches. Resolve any excursion before unattended use.
- [ ] Complete [timer and restart qualification](#monitor-power-cycle-and-firmware-reboot)
  before enabling the external reset. Record any sustained dropout or latch-off
  separately from a firmware reboot.

## Field Signals and Interface — Pending

Start with the [hardware register](../../hardware/README.md) and
[monitor review set](monitor-schematic/README.md). The current proposal puts
the input module in the controller and uses a low-voltage cable for RS-485
and 24 VDC. Each monitor has its own supply breaker. Verify the actual feed,
protection, independent pump operation and recovery after power restoration.
The enclosure has no selector. Verify the dedicated hardwired 120 VAC supply,
L1 and neutral polarity, breaker rating and purple MONITOR POWER label at each station.
Check CB5 at Lakeside. Confirm the separate monitor breaker at Sand Filter and
leave the existing receptacle untouched. Record results on the
[Lakeside](../../../docs/field-guides/lakeside-monitor-installation-worksheet.pdf) and
[Sand Filter](../../../docs/field-guides/sandfilter-monitor-installation-worksheet.pdf) worksheets.

Confirm all taps, signal voltages, returns, protection, grounding and isolation.
The Lakeside IR3 latch cannot establish independent Lead and Stop states.
Use the [Lakeside](fieldwork/lakeside-monitor-wiring-worklist.md#pickoff-schedule) and [Sand Filter](fieldwork/mountainside-monitor-wiring-worklist.md#pickoff-schedule) schedules. Verify every tap on the panel, including local IN.COM1 return (Lakeside non-IS interface and return remain on hold). Verify breaker wiring and protection suitability. Both
Lakeside pump breakers are marked Siemens 5SX22 D32.

* \[ ] With Pump 2 selected as lead, remove and restore Lakeside control power,
  then call for a dose. Record which pump the alternator selects. The KiCad-derived
  analysis keeps the prior selection and marks it unverified; the simulator returns
  to Pump 1. Passing: the observed behavior is recorded and the model that
  disagrees is corrected.

## Float Switching Model Basis

Use the [shared tank reference](tank-reference.json) for the approved
modeling assumptions. Measuring installed switching elevations is optional.
The field signal checks above still verify the monitor inputs on the actual
panels.

## Pending: Router Temperature Reading and Warning Messages

**Milestone reminder requested by the owner, October 28, 2026:** when the components
arrive and software work proceeds on actual hardware, remind him to implement
temperature warning messages using the Advantech router's internal temperature
reading. Raise this alongside the clock-maintenance reminder. No date-based
notification or recurring polling is scheduled.

The owner considers that internal reading sufficient for the monitor's purposes;
no separate ambient sensor is required by this decision. The intended warnings
should occur before component temperature limits are approached, with suitable
margin. Hardware support, thresholds and margin remain to be verified/selected.

* \[ ] Remind the owner when components are available and actual-hardware work begins.
* \[ ] Verify that this ICR-3241W revision/firmware exposes a reliable temperature
reading, including units, unavailable/error behavior and access from Python.
Manufacturer CLI documentation suggests `status sys`, but the example is
for a different model; do not assume this model supports it.
* \[ ] Observe router self-heating and its relationship to the other components'
thermal exposure in the actual compact enclosure. Treat the reading as
router-internal temperature, not a calibrated enclosure-air measurement.
* \[ ] Review current component ratings and PSU derating; choose conservative
warning thresholds with suitable margin. Consider high and low temperature,
including the [supply and timer limits](dc-power-supply-comparison.md#selection-and-limits) and measured enclosure air.
Do not directly equate internal sensor values with component ambient limits.
* \[ ] Set sensible persistence/hysteresis and use the existing warning/reminder
machinery to avoid repeated messages from small temperature fluctuations.
* \[ ] Implement and test warning/recovery and unavailable-reading behavior;
update homeowner documentation when user-visible messaging changes.

Diagnostic temperature parsing and a high-temperature finding already exist.
Automatic warning/recovery messaging is not implemented. Keep this acceptance
open until the hardware reading and resulting notices have been verified; notification after startup
cannot establish safe operation while the supply was unpowered in extreme cold.

Sources reviewed: [Advantech CLI](https://icr.advantech.com/docs/application-guides/command-line-interface-6.6.2.html)
and [family temperature event](https://icr.advantech.com/docs/manuals/6.6.2/icr-3200/configuration.html).

## Pending multi-recipient pduSMS qualification

Keep one call per recipient in service. Use controlled bench numbers and the
[Advantech pduSMS reference](https://icr.advantech.com/docs/router-apps/pdu-sms.html)
to check the installed app, firmware, SIM and carrier before considering a change.

- [ ] Compare individual calls with a single call to 1, 5, 10 and 20 numbers.
  Record accepted syntax, recipient limits, elapsed time, exit status, diagnostics
  and arrival at each phone for short text and multipart Unicode with the clock icon.
- [ ] Introduce one failing middle number. Check earlier and later recipients,
  partial success reporting, duplicate risk on retry and whether an all-failed
  batch can be distinguished from partial acceptance.
- [ ] Interrupt cellular service mid-send, restore it and repeat at the send
  timeout. Record which parts arrive after termination and whether later sends
  proceed. Compare with the existing per-number timeout and retry policy.
- [ ] Check paired warning, reminder and recovery delivery including high water.
  Time the acceptance acknowledgment before the first subscriber send. Withhold
  the reply and check direct Sand Filter fallback at 60 seconds. Verify TEXTS OFF
  across restart, command access and resumption with TEXTS ON at each station.

## Pending: Verify Full SMS Hook Arguments

* [ ] With the restricted Mobile WAN active, test the
  [firmware SMS settings](advantech-sms-integration.md#authorization).
  Confirm processing is off with the switch disabled. Enable it with the
  router-control list empty if supported. Prove a controlled unlisted sender
  reaches the hook with flag 0, receives a normal reply and cannot issue a
  built-in command. Use a harmless query for precedence testing. Do not enable
  wildcard access. If the firmware requires a control number, stop and resolve
  the restricted configuration before deployment.
* [ ] Verify the RAM hook survives service restarts and is recreated on boot.
  Check its executable path, permissions, argument order, sender format, text
  alphabet, splitting on spaces and equals signs, case, multipart handling,
  service-down behavior, queue refusal, nonzero exits and any retries. Verify
  an upgrade preserves an unrelated hook and uninstall removes only ours.

Before choosing a more complex receiver, record firmware and test a temporary
handler that captures `"$#"` and ALL of `"$@"` for synthetic messages longer than
six/seven words. Current vendor web documentation says six words; older explicit
specifications say seven. Do not infer the installed router's behavior from a
forwarding example. See [receive-hook research](advantech-sms-receive-research.md).

## Self-Text Shop Acceptance

Verify the actual ICR-3241W/pduSMS/SIM can text its own configured number and
receive the exact SCHECK token through the normal hook within five minutes.
Record firmware, SIM/carrier, observed sender format, latency and delayed or
duplicate reception. Prove no response loop, and verify Cellular Test → Test Loopback
while partner power is removed. Simulator loopback is an assumption,
not acceptance. See [partner recovery](partner-recovery.md).

## Measured S1/S2 Commissioning Hold

Use the [current drawing set](monitor-schematic/README.md#lakeside-label-key).
Before enabling a physical installation, verify the nine Lakeside inputs
currently assigned (IN0–IN8) and all eleven Sand Filter inputs (IN0–IN10)
at the module and through the native reader. Check Lakeside IN9 separately
before enabling it in a release. Check
S1/S2 through timed run/rest and delayed Lag operation; distinguish Sand Filter
IN5 untimed Lag from IN10 timed S2. Verify R4:8 control L1 and IR4 NC permission
at Lakeside. Do not attach anything to its intrinsically safe side. Confirm
valid supplies and cleared demand really support below-Stop recovery, including
loss of supply and a monitor restart. Older mappings require new acceptance;
software migration and simulator results do not commission these connections.

## Pending: Runtime Measurements for the Language Decision

* \[ ] Install the Python 3 Router App on the target firmware and pass etc/check.
* \[ ] Run monitoring 72 hours on the bench; log monitor RSS (STATUS DETAILS "Monitor
      memory use") at least hourly and record any sustained growth.
* \[ ] Time local CGI page loads over built-in Wi-Fi (cold and repeated).
* \[ ] Compare the results with the reconsideration triggers in decisions.md
      "Implementation Language — November 17, 2026".

## Network and Runtime Acceptance — Pending Hardware

* Independently verify cellular firewall policy including IPv4/IPv6, NTP replies,
  server addressing/DNS and rejection of external web/SSH/cloud management.
* Send and receive short and multipart SMS through vendor pduSMS/native hooks with
  restrictions active. Test fully disabled cellular data as an experiment only;
  deployment may require an attached data context for firmware/carrier operation.
* Stop and restart the monitor through `etc/init` while a multipart pduSMS send is
  in progress. Passing: the stop completes without "Monitor did not stop", and the
  recipient gets either the whole message or a retry, never an unexplained fragment.
  Shutdown kills an in-flight pduSMS within about 0.2 s and marks the send failed.
* Confirm 24 hours without blocked-WAN-ping restart and measure a week's cellular
  IP usage. Do not present a few-KB estimate as a measured plan requirement.
* Verify OS wall time after full loss of power, NTP synchronization and supported
  cellular/RTC fallback, configured station timezone and DST. Native adapter clock
  trust remains unknown until evidence is recorded. If no trustworthy clock source
  can be established, add the approved STATUS clock warning before accepting
  calendar-based updates; do not invent a clock-trust measurement from wall time.
* Qualify the actual supported Python runtime/modules and run 72 hours with hourly
  external RSS observations. Distinguish steady main-process use from CGI/reader
  peaks. Fix a leak before reconsidering a language/component replacement.
* CGI already forwards over a Unix socket but starts an interpreter per request.
  Measure latency separately from persistent public Wi-Fi pages before optimizing.

## Monitor Power Cycle and Firmware Reboot

The proposed [common monitor schematic](monitor-schematic/README.md) uses a continuously powered Omron H3DT-N1 timer. Confirm the following on each assembled monitor, not on a live septic circuit:

- [ ] With K1 disconnected, verify that the firmware command controls DO0 and confirm output polarity and idle/boot state (`io set out0 0/1`), including firmware updates and watchdog restarts. Use a meter/load with the relay output isolated before connecting; verify the one-second command pulse and falling-edge trigger. Measure time to power loss separately from the external off interval and boot time. Confirm that remaining powered for 15 seconds after release reports failure without another pulse. Do not assume the logic value from the input polarity. Check for false pulses on boot and shutdown.
- [ ] Check the [Omron NPN input limits](https://www.ia.omron.com/data_pdf/cat/h3dt_m090-e1_4_7_csm1050135.pdf#page=6) with a protected representative load before direct connection. Require DO0 residual voltage ≤1 V ON and leakage ≤10 µA OFF. Verify the magnitude across B1 and A2 is at least 20.4 V when asserted and at most 2.4 V when released. With the timer energized, confirm no backfeed into an unpowered router. If any limit fails, leave direct triggering disabled pending interface review.
- [ ] Verify the [manufacturer’s case-to-supply-negative bond](https://icr.advantech.com/docs/manuals/6.6.2/icr-3200/hardware.html) and the proposed DO0 return path to K1. With power isolated, identify continuity between each serial ground, power negative and case. Check the reference, earth, cable shield and any parallel return before applying power. Do not jumper spare ground pins by assumption. Verify no effect on existing pickoff isolation or any pump-control circuit.
- [ ] Set E3 and ten seconds. Require the one-second trigger to finish before K1 opens 15–16. Measure the off interval. PS1 and K1 must stay powered while both U1 and U2 discharge, then K1 must restore both loads independently. Check the [load budget](dc-power-supply-comparison.md) at 24 V with Wi-Fi active and during cellular transmission. Measure contact make current and duration, overshoot, minimum voltage at the remote DAS and timer stability on AC startup and timed restoration. Verify the normally closed contact can switch the measured DC capacitive inrush without welding, chatter or a failed restart. A resistive rating alone is insufficient.
- [ ] After the electrical and manual cold-cycle checks pass, set the measured active logic value (`power_cycle_output_active`, 0 or 1) in the protected equipment settings for the following bench tests. Verify a confirmed administrator REBOOT submits its acknowledgment before interruption; both devices restart, input acquisition resumes, Wi-Fi and SMS return, and settings/checkpointed totals survive. Compare regular and extra counts and extra duration for today, month and year before and after a same-day restart. Check **Health** details for per-pump totals. Verify reset requests do not retrigger on boot or leave loads off; a stuck trigger, failed timer or software restart cannot be mistaken for proven cold-reset success.
- [ ] Exercise persistent DAS loss, responsive stall and firmware-watchdog recovery; confirm the software quota, watchdog operation with exhausted or unreadable history, supervisor loss, persistent-fault restart behavior, deliberate stop and router-only firmware reset.
- [ ] Verify the staggered annual window and attempted-year record using a controlled bench clock/fixture; verify skip during warnings, plumber visits, unavailable readings and deferred quota. Restore the actual clock and verify date/time before deployment.

If any reset test fails, clear the verification check and keep native cold cycling disabled. Before unattended use confirm that the spare output is not configured for any other router function. Until qualified, native manual/stall reboot uses the documented `reboot` firmware command only. The firmware watchdog may still reboot just the ICR-3241W independently. A supported remote module CPU-reset command is not confirmed; a communication-watchdog acknowledgment does not constitute CPU reset. See the [Advantech CLI reference](https://icr.advantech.com/docs/application-guides/command-line-interface-6.6.2.html#io) and [Omron data sheet](https://assets.omron.eu/downloads/latest/datasheet/en/m090_h3dt_solid-state_timers_datasheet_en.pdf).

Manufacturer references: [module specification](https://www.icpdas.com/en/product/M-7058D-16-G), [I-7000 DIO manual](https://www.icpdas-usa.com/documentation/manuals/7000dio.pdf), and [M-7000 address mapping](https://www.icpdas.com/web/product/download/io_and_unit/rs-485/document/manual/7000/M-7000_address_mapping_table.pdf). These document watchdog/reset-status facilities, not commissioned remote reset.

## Browser Service Session Acceptance

Verify the vendor server establishes `REMOTE_USER` for the monitor CGI and accepts
only configured service identities. On an iPhone, return to the port-8080 portal
using Return to Monitor, reopen protected settings, and record actual credential
retention/expiry. Test the read-only `access=check` probe with trusted/untrusted TLS,
signed-in and signed-out browsers, and a rejected origin. It must not open an
unexpected sign-in prompt; an unreadable response must remain unknown and must
never grant access. Confirm public guide routes download PDFs without service
credentials. Simulator cookies are navigation emulation, not this acceptance.

## Motor Start Observations

* [ ] At both stations compare observed current starts with independent records
  during normal and peak use, including Lag operation. Confirm that timer rests
  and brief transitions are counted correctly. Review nuisance warnings against
  the [inspection thresholds](../requirements/requirements.md#frequent-pump-starts).
  Use isolated test inputs for rapid sequences. Do not force real pumps to cycle.

## Subscriber LIST Symbols and Web Privacy

Before accepting native LIST presentation, submit the actual clock
character, blank Unicode slots and a long list with the Administrators group through the installed
pduSMS version/carrier to native iPhone Messages. Check glyphs, concatenation,
leading spacing and alignment. Python/Chromium/PDF tests are not evidence of modem
encoding or iPhone rendering. The [vendor pduSMS description](https://icr.advantech.com/docs/router-apps/pdu-sms.html)
documents long-message submission but does not specify these glyphs. Keep ordinary
Unicode output; no device-specific padding or alternative encoder is implemented.
Verify anonymous native Wi-Fi cannot retrieve subscriber numbers and that the
retired download routes are absent. Public PDF guides remain available.

## Local Wi-Fi and Monitor Sticker — Pending Installation

* \[ ] Confirm the ICR-3241W built-in access point serves only the local network: no route to
  the cellular side, management sign-in protected, firewall as designed, and the
  approved open association working.
* \[ ] Confirm the fixed monitor address `http://192.168.1.1:8080/` before printing
  the final sticker; until then the label is a proof only.
* \[ ] On an iPhone, scan both sticker QR codes (Join Wi-Fi, Open Monitor), with and
  without cellular service; note any captive-portal prompt.
* \[ ] Sign in to service pages in Safari over HTTPS and confirm the expected
  sign-in behavior. Test certificate handling and protected CGI identity.
  Confirm anonymous and non-admin clients cannot retrieve private data, change
  settings or reach privileged routes. Test IPv4 and IPv6 with the WAN active.
* \[ ] Check reception and reconnection with the enclosure closed after each type of restart.
  Repeat with both stations present, one AP at a time. Confirm station identity and DHCP.

## Panel Alarm and Supply Inputs — Pending Installation

* \[ ] Lakeside panel alarm (IN7): confirm it follows the live AL1 bus ahead of
  horn silence, not a latched lamp.
* \[ ] Sand Filter supply (IN8): confirm wire 7 Pink is taken before Stop and that a
  supply interruption and five minutes of restored supply behave as designed.
* \[ ] Confirm the monitor's connections do not load or change the polarity of any
  panel relay circuit.

## Storage, Power Loss and Replacement — Pending Hardware

* [ ] Record the [eMMC evidence](advantech-flash-endurance.md) and free space
  on `/opt` and `/var/data` before and after installing the full stack.
  Confirm normal operation, update and rollback without removable storage.
  Restore an off-device backup to a bench unit and verify it independently of
  the internal repair copies. Distinguish reboot from destructive emergency reset.

* \[ ] Remove power during normal operation and during a settings save; confirm the
  monitor restores valid settings and subscribers, retaining the previous valid
  state if the save was interrupted, and reports unreadable stored data rather
  than silently starting empty.
* \[ ] Interrupt power during a pump-total checkpoint; confirm restoration from the
  newest valid snapshot, including fallback to the other snapshot after an
  interrupted write. Activity since the last successful checkpoint may be lost;
  follow the [checkpoint policy](../requirements/requirements.md#architecture-storage-and-longevity).
* \[ ] Qualify the router's flash endurance for the expected bounded writes;
  verify both configuration/anchor copies and key/mirror recovery after power cuts.
* \[ ] Change the carrier or SIM and verify an actual person receives the self-text
  check outcome or actionable failure notice through the existing service path.
* \[ ] Verify the documented six-minute Advantech xbus application watchdog on the delivered
  firmware. With an isolated bench installation, confirm expiry after genuinely
  lost monitor/inspector progress (and stopped supervisor), boot and restoration;
  ensure handled missing DAS replies and ordinary SMS errors do not trigger it.
  Verify the one/hour and three/day reboot lease limits after abrupt power loss,
  ordinary service stop/restart, and a confirmed manual reboot: a planned stop
  must disarm the timer. Check the software fallback if xbus is unavailable or
  rejects a command. Do not infer physical acceptance from test doubles.
* \[ ] Replace each monitor through setup and enrollment; confirm the surviving peer’s
  complete subscriber list and permissions are recovered.

## Bench Tests Before Installation — Pending Hardware

* \[ ] Commission a factory-new ICR-3241W using the documented project prerequisites,
  settings and installation sequence in [Deployment](../deployment.md). Passing:
  a maintainer can prepare the firmware and router, install the package, and
  complete station setup and the required commissioning checks without needing
  undocumented settings or tools from the original development environment.
  Check the first Wi-Fi page, station number entry, role confirmation, restart,
  alternate installation order and one-time approval on a real phone. Verify that
  setup starts monitoring automatically after administrator creation or enrollment
  when runtime prerequisites pass. Verify a missing release port blocks monitoring,
  no hardware acceptance is inferred and the timer stays disabled by default.
  Capture missing instructions and firmware-specific findings before handover.
* [ ] Complete the first-administrator and joining paths. Check acquisition,
  local diagnostics and persistent enrollment after breaker restoration.
  Check the local clock, current channel assignments, indicators against actual
  inputs in both states, each pump current and actual delivery, pump selector
  positions, alarm paths, recovery and the independent well interlock where installed.
* [ ] Document real loopback, partner and subscriber delivery and TEST acknowledgment.
  Check both PLUMBER confirmations, 5 AM suspension, 9 AM notice, early cancellation
  and 8 PM resumption on the bench. Check that a restart preserves the schedule,
  skipped activity stays out of totals and a real fault still present is detected.
  Use test subscribers before handover. Record results with the equipment records.
* \[ ] RS-485 link to the input module over the planned cable, with the module's
  24 VDC supply. Qualify the router serial reference versus input-module supply GND, candidate M12 pin 5, shield and chassis/DC bonding; do not presume these nets are interchangeable. Determine final cable count and fit before installing.
* \[ ] Native SMS utilities (pduSMS send, receive hook) on the installed firmware.
* \[ ] Package install, update and rollback on the router, and replacement enrollment.
* \[ ] Sand Filter [pickoff schedule](fieldwork/mountainside-monitor-wiring-worklist.md#pickoff-schedule)
  (including IN8): protection, neutral and float order as drawn.

## Open Drawing and Equipment Checks

* \[ ] Confirm the Sand Filter contactor manufacturer/model/coil suffix. The current
  KiCad drawing labels both contactors AB A18; PARTS, panel photo records and the
  troubleshooting equipment list identify Schneider DPE18. The control-breaker
  assessment conditionally uses Allen-Bradley 100-A18 coil loads. Passing: field
  identification resolves the discrepancy and the authorized drawing/records/load
  basis agree. Do not silently choose one record before that evidence exists.
* \[ ] Confirm remaining relay suffixes and LED legends before using model-specific
  troubleshooting bench limits. Preserve unresolved endpoint identities.
* \[ ] Open the Sand Filter project in the actual KiCad GUI and save/reopen a
  disposable copy after the TR1/TR2 and P1/P2 edits. CLI export/ERC checks alone
  do not establish editability. Preserve the existing electrical baselines.
* \[ ] Verify provisional Lakeside Stop-priority with contradictory Lead/Stop
  conditions and abnormal Lag with Stop open. Record actual panel evidence and
  reconcile a differing model only through authorized changes.
* \[ ] Verify effective-pumping advisory thresholds and qualified recovery in
  field service. The [current evidence rule](../requirements/requirements.md#observable-conflicts-and-stop-anchored-maintenance)
  may qualify slowly or not at all under sparse demand; simulator trials do not prove field performance.
* \[ ] Record firmware-specific mobile/sys/module diagnostic fields, units,
  unavailable/error behavior and timing. Verify a device-wide SMS count source
  if one exists, including multipart/multi-recipient accounting. Passing: the
  reported value has a verified scope; otherwise it remains unavailable.
* \[ ] Measure the actual in-process one-second reader,
  watchdog refresh and CGI resource cost, subscriber-scale send latency and
  high-water monitoring during diagnostics. Feed measurements into the existing
  language/resource decision before proposing further optimizations.

Duplicate Lakeside references (including F?) and blank/shared contactor/pump pin
numbers still make standard netlist exports lossy. Geometry-based checks do not
remove that limitation. Reannotation and physical verification of the proposed monitor-side terminal mapping remain
approval-gated work in [TODO](../../../TODO.md); no drawing change is authorized here.

## Pump Current Switches

All four channels remain unqualified. See the [station drawings](monitor-schematic/README.md)
and [component ratings](../../PARTS.md#pump-current-switches). Record station,
pump, actual conductor, module revision, instrument readings and acceptance for each.

- [ ] Obtain manufacturer confirmation of the expected nominal 120 VAC service
  range including high line and reliable operation with a roughly 0.8 mA input.
  Verify protection for the output and leads. Check cabinet temperature against
  the switch's −20 to 50 °C range, condensation, conductor insulation, aperture,
  bend space, lead reach, inrush, minimum running current and standby current.
- [ ] Bench-test a sample and the M-7058D-16 under qualified supervision.
  Verify leakage, pickup, dropout, transition time and stable readings across
  the approved supply range. Require ≤30 VAC OFF and ≥80 VAC ON at the input
  within device ratings. Reject chatter, marginal levels or unexplained delay.
- [ ] Qualified personnel isolate every feed and verify de-energization before
  fitting a core. Pass only one insulated load conductor once through its matching
  core, downstream of the contactor and motor protection. At Lakeside verify the
  Franklin box supply path and its idle draw. At Sand Filter check the load side
  of the matching starter. Preserve auxiliaries, protection and all IS boundaries.
- [ ] With motor power isolated, prove a control-only call does not indicate
  current. During approved wet operation compare each current input with a
  clamp meter, S1/S2, the local meter and actual drawdown. Confirm the other
  input stays inactive on a single call. Check both-pump demand where applicable,
  manual operation, stopping, power loss and recovery. Do not dry-run or
  deliberately obstruct pumps. Exercise sensor faults and no-flow cases offline.
- [ ] Check the electrical starts and time totals against measured current.
  Record the changeover point if prior auxiliary-based totals exist. Repeat
  input verification before service and establish a fresh maintenance baseline.
