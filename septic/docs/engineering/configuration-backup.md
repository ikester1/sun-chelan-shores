# Internal Storage Repair and Monitor Replacement

## Station Identity

The [requirements](../requirements/requirements.md#station-identity-and-replacement)
own the one-time station choice. The same release serves both stations. A new
monitor starts uninitialized. Authenticated setup records the panel role, which sets
the station label. The installation site name remains editable. A pending
setup flag in the existing configuration lets a newly assigned unit resume
after restart. First administrator registration or accepting the enrolled site
clears this flag. Existing installations without the flag keep their identity.
Completing the first administrator or enrollment starts monitoring when runtime prerequisites allow.
`core.configuration.configure_station` selects the release input assignment and
panel defaults, disables unqualified timer output and writes settings in two atomic
checksummed copies with a minimal independent recovery anchor. Only the current
authenticated peer can supply a missing identity mirror; activation state
remains local. Existing assigned stations cannot change role through settings.
Repurposing requires taking the monitor out of service and reinitializing it.
The authenticated removal protocol erases installation state and leaves the septic
controllers independent. A replacement enrolls with the remaining monitor. The
simulator retains physical panel identity and requires the matching role.
Actual storage, power-cut and hardware behavior remain acceptance checks.

## Replacement and Internal Repair

No monitor backup is downloadable or uploadable. The common package is installed
on a replacement, which is initialized for its station, checked against the release
wiring and enrolled with the surviving monitor. The replacement Lift Station
receives the Sand Filter's retained subscriber list; the replacement Sand Filter
receives the Lift Station list. SUB-05 governs a choice between differing valid
whole lists. Never merge lists or invent recipients. See the
[subscription policy](../requirements/requirements.md#two-stations-and-protocol).

Internal storage repair is separate. A corrupt subscriber list repairs from a
known-good RAM copy, an established trusted peer's complete validated list, or a
SHA-256-validated local `.bak`. Retain the last valid local copy. On cold start give
the peer 30 seconds, then try local repair on the next minute diagnostic check.
Successful recovery is quiet. No valid copy means degraded delivery, but local
monitoring continues. Late trusted peer replies may repair it. Configuration and pairing use bounded checksummed atomic copies. When both
configuration copies fail, an independent local anchor retains role and handover
evidence; a currently authenticated peer can return the exact identity mirror.
Finalized pairing can be repaired only with the surviving current key and peer
context. If those are missing, require service confirmation; never revive old
endpoints or transactions. Pump switch positions are local observations, not
peer data. If lost, record them again. See the [recovery inventory](../requirements/requirements.md#startup-and-runtime-storage-recovery).

Alternating checksummed counter snapshots retain the latest valid totals.
Actual flash, interrupted writes and equipment replacement remain hardware
acceptance checks. Router credentials, firmware and network setup are separate.
