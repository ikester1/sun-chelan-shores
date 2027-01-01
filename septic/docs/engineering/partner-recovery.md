# Partner Communication Recovery

Paired monitors use the common core. Every two hours, even during idle
weeks, Lakeside normally starts a status exchange. Sand Filter takes over
if Lakeside is overdue. The three bounded attempts provide outage detection
without a separate poller.

A scheduled status transfer that exhausts its attempts marks the partner
unresponsive and queues one direct notice to all subscribers. Sand Filter uses
its durable replicated phone list directly, without attempting to route this
warning through Lakeside. Additional failures in that observation session do
not repeat it. A verified two-way exchange queues one recovery notice and ends
the episode. A user PING can establish recovery, but its timeout alone does not
start an unsolicited warning. Administratively disabled/absent partners stay
quiet. Reconfiguration clears episode notification state. A reboot begins a new
observation session; notification state is not persisted.

The notice identifies the monitor that cannot be reached and gives its telephone
number. It asks the recipient to text `STATUS` directly to that monitor.

The reporting monitor also checks its own texting capability automatically.
If the outage continues, it sends one follow-up explaining the result and
whether someone nearby should check the equipment.

When communication returns, the recovery notice distinguishes between restored
monitoring and readings that remain unavailable. Restored communication alone
cannot establish that the septic system is operating normally.

If both monitors lose power, neither can report until powered again. No UPS or
power-loss sensor has been added.

## Self-Text Diagnostic

[SelfText](../../core/self_text.py) queues one 30-character uppercase single-word
`SCHECK` token to the configured station number through the existing outgoing
transport. The receive hook consumes a matching own-number/token echo. Old or
duplicate own-number tokens are consumed silently, without command replies or
unexpected-message counts. Other senders cannot complete a probe. Only one
pending probe and its most recent human-readable result are kept in RAM.

The five-minute monotonic deadline includes queue wait; send failure or expiry
ends the probe. Submission is not proof of receipt. The ordinary messaging
progress routine evaluates the deadline independently of SMS submission. The simulator scheduler stops quiet
jumps at the same deadline. Simulation uses the selected operational clock;
real transport/stall watchdogs continue using real time.

Automatic probing starts once when an outage notice is admitted. Its result
never delays or suppresses the notice. Cellular Test → Test Loopback uses the
same probe, with a 30-second minimum interval and no subscriber notification.
Public local-Wi-Fi POST `/api/self-text` starts it; `/api/visitor` reports progress
and result. Native origin/LAN restrictions remain the same as the public partner
link test. `STATUS DETAILS` and the Cellular Test page show the latest self-text
result. No protocol revision or new human SMS command is required; normal
inter-monitor packets are unchanged.

The simulator routes own-number SMS through its normal incoming path. This is
a deliberate carrier assumption, not hardware acceptance. Shop verification
must establish ICR-3241W/pduSMS/SIM self-delivery, sender representation, receive
hook fidelity and latency. Test delayed/duplicate reception and prove no reply
loop. Do not infer common-tower service or the partner's power state from a
successful self-test. No new dependencies, threads, disk writes, retry framework
or modem inbox consumer are introduced.
