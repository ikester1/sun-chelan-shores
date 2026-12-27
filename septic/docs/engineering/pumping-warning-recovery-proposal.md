# Deferred Pump Identification Method

The [monitor requirements](../requirements/requirements.md) govern measured
request, motor current and water-recovery behavior. The following alternative is
open only if field evidence shows that the current observations cannot
distinguish pump response reliably.

## Deferred Alternative: Anchored S1 Parity

If simpler current/water evidence proves inadequate, an anchored failed S1-only
interval can be cycle 0; intervals 2, 4 and so on select the same pump under correct,
uninterrupted alternation. Exclusive genuine falling-water evidence on those turns
would support that path. Unknown identity, missed edges, gaps, manual/locked modes,
setting changes and restart invalidate the anchor. Lakeside concurrent S2 defeats
exclusive attribution; Sand Filter S2 is not a fixed physical pump identity.

This adds tracking and uncertainty rules. It is deliberately not implemented and
requires further owner authorization; the observer uses measured S1/S2 directly.
