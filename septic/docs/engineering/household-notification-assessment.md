# Household Notification Design

The [household requirements](../requirements/requirements.md#household-notification-timing)
apply to both stations. See the [scope decision](../decisions/decisions.md#scope-of-household-notifications)
for design priorities and the [architecture](../architecture.md#runtime-ownership-and-synchronization)
for locking, delivery and checkpoint ownership.

## Where to make a change

| Question | Owner | What to check |
| --- | --- | --- |
| What happened at this station? | [Monitoring engine](../../core/monitoring_engine.py) | A powered sample can start or interrupt the two independent water checks. Raw contacts and the open incident remain visible. |
| What may a household do? | [Homeowner status](../../core/homeowner_status.py) | Check all participating stations. The same decision applies to requested replies, reminders, delayed warnings and the heading. The [formatter](../../core/sms_text.py) supplies the words. |
| When is an automatic change due? | [Household notifications](../../core/household_notifications.py) | A change can expire, combine with another change or give way to a stronger warning. The [reminder policy](../../core/alarm_reminders.py) keeps its own cadence. |
| Did a warning go out? | [Outgoing sender](../../core/sms_queues.py) and [station link](../../core/station_link.py) | The first successful local submission or acknowledged handoff qualifies a follow-up. The [episode record](../../core/alert_episodes.py) retains confirmed progress across restarts. |

## Follow one missed start

Start with [the pump update test](../../tests/test_pump_update.py),
`test_progress_once_then_only_exclusive_drops_end_warning`. Both pumps
are available. The monitor sees a request for one pump and no motor
current. It cannot tell which pump missed the start.

1. In the [engine](../../core/monitoring_engine.py), `evaluate_panel`
   checks the response after the start allowance. `alarm` opens
   `pump_response_mismatch`. In [HouseholdNotifications](../../core/household_notifications.py),
   `raised` sets the warning deadline and `_warnings` calls `Engine.notice`
   if the warning is still due.
2. For a delayed pump warning, follow `warning_action` in
   [homeowner status](../../core/homeowner_status.py). The [body and heading](../../core/sms_text.py)
   use it in `_observed_alarm` and `warning_context`. Sand Filter also uses
   it in `relay_claim`. [Lift Station checks the claim](inter-monitor-protocol.md#notification-delivery)
   before forwarding Sand Filter's words.
3. In this example both pumps later respond. `Engine._pump_update` can
   report that progress once. The warning stays open until
   [PumpConcern.observe](../../core/pumping_watch.py) has evidence of a
   level drop with each suspect pump running alone. Then follow
   `HouseholdNotifications.clear` and `_recoveries` to the delayed follow-up.

**Did the warning go out?** `Engine.notice` sets the live alarm's
`notified` flag before submission. To understand why a recovery is due,
check `HouseholdNotifications.ended`, the [submission result](../../core/sms_queues.py)
and the [episode receipt](../../core/alert_episodes.py). If the warning
ends during a modem call, [the result still matters](#a-warning-still-in-progress).

## What one text may say

For a text that is due, separate **what changed**, **what households may
do** and **who needs to act**. A known STOP takes precedence over every
less restrictive example below. These examples apply
the [water-level rules](../requirements/requirements.md#water-level-warnings-and-recovery)
and [warning rules](../requirements/requirements.md#household-warning-and-recovery-messages).

| Evidence and purpose of the text | Water instruction | Other information |
| --- | --- | --- |
| One station recovers while the other still requires STOP | Stop | Name the station whose warning remains. |
| Power returns but automatic pumping is still blocked | Keep limiting | Explain why the pumps still cannot start automatically. |
| The falling-water update qualifies before full recovery | Essentials only | Postpone showers, laundry and dishwashing. |
| STATUS or a reminder qualifies for gradual use | Ease back gradually | Space out showers and laundry. Wait for the all-clear before normal use. |
| A pump reminder concerns service alone | No change | Arrange a pump check. |
| Full tank recovery permits normal use, with a local maintenance advisory remaining | Resume normal use | Arrange a pump check. |

The [pump reminder](../../tests/test_measured_controller_flow.py) and
[tank recovery](../../tests/test_homeowner_experience.py) can both say
**SERVICE NEEDED**. Only the recovery grants permission to resume normal
use. “No change” means send the useful information and leave earlier
instructions in place. An obsolete text is dropped altogether. Missing
readings cannot cancel a known STOP or establish a new emergency by themselves.

## Pump service at the other station

Suppose both stations report normal levels. One pump missed a start, and
the other pump brought the water down. The [pump warning](../requirements/requirements.md#qualified-pump-concerns-and-notification-relay)
can remain open because the suspect pump has yet to prove it can pump
the tank down. Assume no other problems or well warning.

| Where the pump warning remains when a tank recovery qualifies | Current decision |
| --- | --- |
| At the recovering station | `recovery_advice` can return `service`. Allow normal use and arrange a pump check. |
| At the other station | `_partner_recovery` can return `peer_pump`. Keep limiting use and arrange a pump check there. |

These are possible outcomes from reading the decision rules. A current
reading from the other station alone cannot prove its earlier level history.
The [comparison is deferred](../../../TODO.md#conditional-and-deferred-work).

## Two changes that can arrive together

The engine runs `_qualify_relief` and `qualify_normal_level` in parallel.
Start the relief check when both High Water and untimed Lag are off. At 299 seconds
STATUS must still say STOP. At 300 seconds the readings can support a less
restrictive answer. At 360 seconds the automatic update can go out. If the
stricter normal-level check began at the same time, send only the final
recovery. If a reminder is due with the intermediate update, keep that
update and advance the reminder schedule once.

For a full all-clear, follow the confirmed readings through the additional
minute. In the [paired Lag test](../../bench-fixture/tests/test_paired_trial.py),
Lakeside has 316 clear seconds before another Lead request. The first 300
qualify the level. The confirmed request ends that interval before the text
is due. The [notification deadline](../../core/household_notifications.py)
then needs a fresh five minutes and one minute to settle. A single contrary
reading holds the text while confirmation is pending. It leaves the original
deadline intact. The [sender](../../core/homeowner_status.py) checks that a
queued all-clear still belongs to the same uninterrupted interval.

A renewed High Water indication requires another immediate warning even
if the previous instruction was already STOP. A gap, power
loss or reboot breaks continuity. The observing station must qualify fresh
evidence before either member of a pair can relax STOP. Check the
[relay claim](inter-monitor-protocol.md#notification-delivery) again before
submission. The receiving station cannot infer five minutes of continuous
clearance from two snapshots.

A station can reach either Lag stage or finish its own recovery while
the other still requires STOP. Use [household advice](../../core/homeowner_status.py)
for the heading and the action in the body. Describe the local level
and name the station whose High Water warning remains. Keep pump and
control details without adding a weaker water-use instruction. Check
[both warning directions](../../tests/test_paired_water_warnings.py)
and [both recovery orders](../../tests/test_paired_water_recovery.py)
through direct delivery, relay and retry.

Lift Station sends its own household warnings directly. Sand Filter
can therefore still have a normal report from before Lift Station’s
High Water alarm. Before sending a less restrictive Lag notice, use
the existing [partner check](../../core/station_link.py) for a missing
or stale report. A known STOP takes priority immediately. A timeout
must leave the local warning eligible. Test without a manual STATUS
request, which would otherwise refresh the report and hide the gap.

## A warning already at Lift Station

Sand Filter can correctly prepare LIMIT just before Lift Station detects
High Water. At that point only Lift Station can stop an accepted message.
[Check the action](inter-monitor-protocol.md#notification-delivery) before
each subscriber attempt. Keep the source wording intact. Test a change
[after admission, between recipients and before retry](../../tests/test_paired_water_warnings.py).
A submitted text can still arrive out of order.

## A warning still in progress

If power returns during the first modem call, the recovery timer starts
on the observation. Cancel the remaining warning submissions and wait for
the outstanding result. Zero successes mean silence. A success permits one
ordinary subscriber follow-up after the wait, even if only one household
received the warning. This avoids per-household tracking. Each batch keeps
its own result so a late callback cannot reopen a closed fault.

The final callback still owns the normal checkpoint. A crash before that
checkpoint can lose recent progress. A lost handoff acknowledgment can
produce a duplicate. Neither monitor can verify what a subscriber read.

## Verification

Keep [submission races](../../tests/test_household_notifications.py),
[renewed warnings and relay](../../tests/test_high_water_return.py) and
[normal recovery](../../tests/test_normal_level_recovery.py) separate.
Vary recipient order, simultaneous deadlines and observation gaps. Judge
the permitted action against the input sequence before checking wording.
Message count alone cannot establish correctness.
