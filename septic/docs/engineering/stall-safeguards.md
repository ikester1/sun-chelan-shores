# Progress Deadlines and Recovery

The application has nine fixed scalar deadline slots: monitoring loop, input
reader, text sending, incoming requests, diagnostics, administration requests and
the incoming text hook, plus communication progress and counter checkpointing. Worker entry arms a slot; handled success **or failure**
completes it. Continuously running workers also renew their idle heartbeat. The
two local listeners arm their slots only while handling a request, so a request
blocked behind the engine is reported like any other stall. An isolated checkpoint-worker expiry is a degraded-persistence finding; it does not
request a reboot or mask an essential worker stall. Idle and handled failed
checkpoint operations count as progress. Ordinary cellular/read errors are not stalls;
the sustained DAS-loss policy below can request a bounded power cycle. There are no locks, Events, conditions or dynamically growing
registries in the deadline inspector. Each slot belongs to one worker; nested
calls from that worker use the same deadline. Installed runtime requires CPython
with the GIL enabled; preflight reports this prerequisite. Immutable scalar
assignments and fresh list reads do not require C/C++ volatile declarations.

The inspector uses Linux CLOCK_MONOTONIC directly, independent of station/virtual
clocks. Pausing or accelerating the simulator cannot advance these deadlines.
Default operation/progress limit is five real minutes, startup grace three real
minutes, inspector period five real seconds. The standard reader runs directly
in the monitor's one-second poll loop. Its native Modbus transaction has a
three-second I/O deadline including all response fragments. Explicit alternate reader commands retain their
fifteen-second default process limit. SMS submission accepts a finite positive
timeout of at most 90 seconds. Invalid older values recover to 90 without
resetting the rest of the installation. Validate again before launch.
Diagnostics default to 15 seconds. Vendor commands cap captured output, kill
the process group on timeout and allow two seconds to reap the leader. Failed
cleanup blocks new commands and stops the worker process. The supervisor
retains ownership until it has reaped the remaining children. A blocked driver or
interpreter is a genuine stall, not an ordinary failed sample; the deadline
inspector and external recovery cover it. Ordinary failures still pass through
the normal input quality, queue retry and diagnostic rules.

A true stall causes abrupt monitor exit 86 with a small RAM recovery request.
The supervisor also watches both application and inspector progress, covering a
stuck interpreter/GIL which cannot run the inspector. It uses the firmware
application watchdog (`xbus write watchdog/proc/septic_monitor Timeout:360`) when
the utility is available. It arms at supervisor startup and refreshes no more often than every fifteen real
seconds, only on new progress from both markers. The six-minute firmware timeout
leaves margin for ordinary five-minute software recovery. A stale or missing marker cannot
feed it. A missed read preserves the last verified progress time without extending its deadline.
The independent firmware timer can reboot if the monitor or supervisor
becomes unresponsive. Handled Modbus and cellular errors still count as progress.
The ordinary supervisor remains available if the firmware facility is absent or
the command fails; qualification on the actual firmware is still pending.

The supervisor keeps the watchdog armed through application exits, stalled
cleanup, restart backoff and reset requests. Only intentional supervisor shutdown
(including STOP and uninstall) disarms it. An unconfirmed disarm fails the stop.
A boot-local marker allows a later explicit STOP to retry after supervisor loss.
Linux binds each supervised monitor to its launching thread and checks for
reparenting at startup. A busy monitor lease blocks replacement and a successful
stop even if no supervisor PID can be verified.

On a stall the supervisor kills the monitor and reaps its descendants before
replacement. If shutdown or reaping exceeds a deadline, it retains ownership,
reports pending cleanup and retries in bounded waits. Persistent cleanup failure
can request a software reset while the service is intended to run. A delayed
cleanup can still finish and allow supervision to resume. A responsive supervisor
uses the qualified Omron timer for permitted resets and otherwise uses the
supported router reboot command. An acknowledged
manual reboot exits 85 after orderly shutdown and uses the same target reset action.
If the reset is refused, fails or does not take effect, capped supervision retries
the application. The timer request is not repeated at once: a functioning timer
removes the supervisor's power and independently restores power to the router and DAS ten
seconds later. The one-second trigger and 15-second wait to detect a failed power cut are
independent of the external timer setting. Software cannot prove contact
operation merely from the output command.

The common acquisition classifies terminal setup errors as DAS I/O failures.
Alternate-reader errors remain separate. After five continuous minutes of DAS failure, the common
planner requests the qualified timer. An annual exercise uses the same planner
during the station-local 4–5 a.m. window on December 3 (Lakeside) or December 10
(Sand Filter). Require healthy normal input, no active warning, demand, pumping,
inspection, pairing operation or known peer outage. A native clock must be qualified.
No later catch-up is scheduled. The supervisor receives the request in the existing
RAM heartbeat with both progress markers and an identifier for the current
uninterrupted request. It requires both markers to be at most ten seconds old
and the same request to remain eligible immediately before and after durable
reservation. A withdrawn or replaced request cannot use old permission.
Recheck the last publication after child cleanup and the commissioned settings
before dispatch. A late cancellation suppresses dispatch but retains an already
recorded attempt. A denial before shutdown leaves the application running. Record the
annual attempt year in the existing durable budget, not as proof of success;
maintenance diagnostics expose that year. No separate schedule process or SMS.

The software limit is one automatic reset attempt per hour and three per rolling
24 hours. Checked copies of `recovery.json` beside subscriptions retain attempt times
across power loss. Older watchdog lease fields have no effect on that allowance.
Firmware arming and refresh use neither flash nor the wall clock. Firmware expiry
can reset the router even when software attempts are exhausted or disabled.
Consequently the quota cannot cap total physical resets. A persistent fault can
cause repeated firmware restarts. This favors unattended recovery over a permanent
lockout and requires a bench test under persistent fault.

An implausible clock, a reboot timestamp
ahead of the current time, an unreadable record, or a wall-clock step greater
than two minutes relative to the running supervisor's monotonic clock defers
automatic software reset. Monitor-only restart and firmware protection continue. Deferred clock
and record errors are available in the service diagnostics and RAM recovery report.
A plausible clock at supervisor startup still needs RTC/NTP commissioning.
Repeated identical blocked requests do not rewrite flash.
There is no other scheduled prophylactic reboot and no direct system hardware-watchdog
ownership; the router firmware controls that device. Firmware expiry remains a
router-only reset, whether or not the timer is qualified. See the vendor's [watchdog
concept](https://icr.advantech.com/docs/application-guides/watchdog-concept.html)
and [application watchdog command](https://icr.advantech.com/docs/application-guides/command-line-interface-6.6.2.html#xbus).

Orderly stop uses nested budgets defined in [core/shutdown.py](../../core/shutdown.py):
the monitor's closes and joins share one budget from the first observed stop.
The supervisor allows time for acquisition to return and for final writes before
SIGKILL. The `stop` command waits longer than the supervisor. The inspector and
orderly shutdown arbitrate which one owns the exit before final writes. SIGINT and SIGTERM
handlers only set a flag, because setting an Event inside a handler can deadlock
on the lock its own thread holds. The Local Wi-Fi listener runs as a supervised
monitor worker, so an unexpected exit restarts the monitor instead of silently
removing the visitor page.

The simulator runs the same deadline inspector, planner and durable automatic
reset eligibility on real time. By default a permitted reset simulates ten
virtual seconds of interrupted 24 V load followed by sixty seconds of boot.
The simulator fixture setting `simulator_power_off_seconds` accepts 1–3600 whole
seconds for independent timing checks, including a one-minute interruption.
It has no effect on the physical relay. A quota-deferred stall
restarts the monitor only, without resetting virtual device counters. Scheduled
and sustained DAS requests deferred by quota leave the running monitor intact.
Stall recovery is applied at the next simulator scheduler boundary, without
saving/checkpointing, ending TEST or publishing a final message. Current-watch identity prevents late old
runtime callbacks from affecting its replacement. Forced reset/power-off discards
engine, queues, transfers, tests, caches and observations; startup reloads saved
configuration, phones, pairing and meter snapshots only. The transport's external
inspection history and the physical station are simulator fixtures, not restored
monitor memory. Unsaved meter activity can be lost. Simulated manual hold/release reboot delay is sixty
**virtual** seconds after releasing Reset. Resetting one monitor does not stop the
other monitor, clock or physical water model. Panel power-off stops that panel's
pumps. The [modeled outage](virtual-physical-system.md#compact-simulator-controls)
also stops the Lakeside monitor. Household inflow, gravity and leakage continue.

The interactive [monitor fault fixture](virtual-physical-system.md#compact-simulator-controls)
offers a one-shot Software Stall (Watchdog) action. It expires the active runtime's
main-loop deadline and invokes the existing inspector, then displays the shared
recovery policy's decision. It does not hang the host or emulate a physical xbus
timer. The reboot budget still uses real time; only the wait for virtual boot is
controlled by the simulated clock.

Limit: the shared-process simulator cannot literally kill an arbitrary blocked
Python thread independently. It services resets at scheduler boundaries. Real-child
and supervisor tests separately exercise forced process termination. Linux kernel,
flash, router firmware and actual reboot effectiveness remain hardware acceptance
items; software cannot promise recovery from every kernel/power/hardware fault.
The generous limits need observation on actual hardware before unattended use.

Vendor reboot reference:
https://icr.advantech.com/docs/application-guides/command-line-interface-6.6.2.html

Tests: [tests/test_stall_watch.py](../../tests/test_stall_watch.py),
[tests/test_router_units.py](../../tests/test_router_units.py) (in-process reader,
firmware lease and failure cases),
[tests/test_shutdown.py](../../tests/test_shutdown.py), the real multi-threaded
service stopped during a blocked send in
[tests/test_threading_stop.py](../../tests/test_threading_stop.py), lifecycle tests in
[tests/test_interactive_pair.py](../../tests/test_interactive_pair.py), private
browser acceptance (`tools/check_browser.py --watchdog-only`) and the optional
`tools/check_recovery_resources.py --days 7 --output <report.json>`.
