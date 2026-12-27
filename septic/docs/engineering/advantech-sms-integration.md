# Advantech Text-Message Integration

Executable revisions are defined in [software_version.py](../../core/software_version.py).
Hardware behavior remains unverified; open work is indexed in [TODO](../../../TODO.md).
Version 1 requires demonstrated operation on the delivered ICR-3241W and service.

## Sending

Install the firmware-compatible v3
[pduSMS Router App](https://icr.advantech.com/docs/router-apps/pdu-sms.html).
The release uses `[/opt/pduSMS/bin/pduSMS]`. Each queue entry invokes it
for one recipient and the complete text, using an argument array with bounded
execution. The vendor utility owns long-message concatenation; the core does not
split homeowner replies into numbered texts. One sender worker prevents concurrent
utility calls and leaves input monitoring independent.

Missing dependencies are reported together by `etc/check`, naming the failed
requirement and concrete resolution. Check the [native prerequisites](../deployment.md#service-readiness)
and verify utility compatibility and encoding on the bench.

Successful completion is SUBMITTED, not phone delivery. Core queue retries use
30/120/600-second backoff with expiry; a failed vendor invocation may have already
submitted some segments. Whole-message retry can duplicate them. Do not claim
vendor-internal progress/resumption or handset receipt without evidence.

## Receiving

Use the documented `/var/scripts/sms` hook. After prerequisite checks, the
service start installs it without overwriting another application's hook. Resolve ownership
explicitly if one already exists. The hook forwards every supplied message argument
to a dedicated private socket and the existing bounded incoming queue. Slow
administration requests use a separate socket. Hook exit success confirms queue
admission. A full queue, unavailable socket, or unconfirmed admission produces
a nonzero hook exit. Firmware retry after such a failure still needs bench
verification. The hook forwards all words provided by firmware.

The [current vendor guide](https://icr.advantech.com/docs/application-guides/extending-router-functionality-shell-scripting.html#handling-incoming-sms-with-a-custom-script)
specifies six message words, uppercase, split at spaces and equals signs. Design
and simulation follow that one model. Verify actual firmware fidelity during
commissioning; do not add speculative reception profiles or an inbox competitor.

Inter-monitor frames fit one GSM SMS and one hook word. Core protocol assembly is
still needed for full lists and other large transfers. No incoming concatenated
SMS behavior is assumed. The simulator composer permits long original text, but
applies hook transformation at the target receive boundary; this is not a model
of all carrier behavior.

## Authorization

Enable the restricted Mobile WAN and **Configuration → Services → SMS →
Enable remote control via SMS**. The [ICR-3200 manual](https://icr.advantech.com/docs/manuals/6.6.2/icr-3200/configuration.html)
identifies this as the master switch for the custom hook as well. The
[scripting guide](https://icr.advantech.com/docs/application-guides/extending-router-functionality-shell-scripting.html#handling-incoming-sms-with-a-custom-script)
says the hook can run without entries in **Authorized Number(s)**. The manual
calls for a number to activate built-in control. Verify an empty list on the
delivered firmware and stop commissioning if a safe separation cannot be shown.

Router-control authorization and monitor membership are separate. Native built-in
commands can take precedence for router-authorized senders. Verify that valid
public monitor commands reach the hook without granting public router control.
Never use a wildcard or grant router control to monitor subscribers, administrators
or the partner monitor as part of enrollment. Keep router automatic notification features disabled
unless deliberately required to avoid bypassing monitor preferences.

## Commissioning Evidence

Record firmware and pduSMS versions; verify every wire-alphabet symbol and exact
hook arguments/casing with synthetic inputs. Confirm actual receipt of long/short
messages, error/timeout/partial-send behavior, non-router-admin commands, TEST
round trips, no-signal recovery, boot hook recreation and subscriber-scale latency.
Clock/SMS-only time-zone and temperature checks remain open hardware milestones.
See [the protocol reference](inter-monitor-protocol.md) for shared wire rules and
[hardware bring-up](hardware-bring-up.md) for acceptance. No offline test proves
cellular delivery or physical non-interference.
