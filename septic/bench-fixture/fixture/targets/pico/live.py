"""Pack changing panel readings separately from the experiment definition."""

# Send field names once with the full station view. Both roles use the same order.
FIELDS = (
    "revision second mode inflow inflow_until level contacts running calls faults expiry "
    "word selected s1 s2 alarm well latched timer flow base_flow rises starts seconds "
    "history date clock zone synchronized last_sync pending setup_pending last_plan "
    "lag delay shot transit retained"
).split()
HEALTH = "busy_pct free_min flash_free_kib missed worst_ms storage_error".split()


def readings(state: dict) -> dict:
    """Keep real activation and clearance times, including calls and early restores."""
    plan = state["plan"]
    log = state["log"]
    changes = []
    for i, row in enumerate(plan["rows"]):
        ended = row.get("ended")
        due = row["due"]
        # A call has no scheduled time. Other deadlines are already in the definition.
        expected = due + row["duration"] if due is not None and row["duration"] else None
        if (row["when"] == "call" and due is not None) or (ended is not None and ended != expected):
            changes.append((i, due, ended))
    return dict(
        run=state["run"],
        definition=state["definition"],
        values=[state.get(k) for k in FIELDS],
        health=[state["health"][k] for k in HEALTH],
        log=[log.get(k) for k in ("bytes", "records", "damaged")],
        plan=[plan["state"], plan["flow"], plan["end"]],
        steps="".join(row["state"][0] for row in plan["rows"]),
        times=changes,
    )
