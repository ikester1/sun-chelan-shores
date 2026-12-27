"""AUTO snapshots for D1/D2, including the drawn motor and sensing circuits."""

from tools.electrical.lakeside import Contact, Inputs, LakePanel
from tools.electrical.sandfilter import SandPanel


def sensing_wires(drawing, panel, closed):
    """Trace closed Warrick inputs, excluding open branches of the shared Stop return."""
    paths = set()
    if panel.floats["high"].label in closed:
        paths.update(w for w, net in drawing.wire_nets.items() if net in panel.sensing["IR1"])
    for key, ref in (("stop", "IR3"), ("lead", "IR3"), ("lag", "IR2")):
        if panel.floats[key].label not in closed:
            continue
        high, ground = panel.sensing[ref]
        nets = {high, ground} if key != "stop" else {ground}
        paths.update(w for w, net in drawing.wire_nets.items() if net in nets)
        # Each closed switch has a separate leg back to the common IR3 L terminal.
        origin = drawing.pins[drawing.terminal("IR3", name="L")].position
        target = drawing.pins[
            drawing.terminal(
                "F?",
                value=panel.floats[key].label.split(":")[0],
                number="2" if key == "stop" else "1",
            )
        ].position
        pending = [(origin, [])]
        seen = set()
        while pending:
            point, path = pending.pop()
            if point == target:
                paths.update(path)
                break
            seen.add(point)
            for uid, wire in drawing.wires.items():
                if drawing.wire_nets[uid] == panel.lead_low_terminal and point in (
                    wire.start,
                    wire.end,
                ):
                    other = wire.end if point == wire.start else wire.start
                    if other not in seen:
                        pending.append((other, path + [uid]))
        else:
            raise ValueError(f"Cannot trace {key} float to IR3 L")
    return sorted(paths)


def supply_nets(drawing, lake, live, pumps, transferred):
    """Extend the control solver through healthy breakers, starters and motor poles."""
    contacts = []

    def join(ref, first, second, value=None):
        """Resolve both ends of a closed path on the native drawing."""
        ends = tuple(
            drawing.terminal_nets[drawing.terminal(ref, number=str(n), value=value)]
            for n in (first, second)
        )
        contacts.append(Contact(ref, ends))

    if lake:
        join("SR", 9, 1)  # Horn path before Silence.
        join("F?", 1, 2, "5 A glass fuse")
        for ref in ("CB1", "CB2"):
            join(ref, 1, 2)
            join(ref, 3, 4)
        for pin in drawing.pins.values():
            if pin.reference == "AS?" and pin.number == "1":
                join("AS?", 1, 2, pin.value)
        relays = ("R2", "R3", "R4", "AR1", "AR2", "AR3")
    else:
        for ref in ("U1", "U2", "U3"):
            join(ref, 1, 2)
        for ref in ("MS1", "MS2"):
            for n in (1, 3, 5, 13):
                join(ref, n, n + 1)
        relays = ("R1", "R2", "R3")
        for ref in ("TR1", "TR2"):
            join(ref, 15, 18 if ref in transferred else 16)
    # Include the complementary poles, even when they end at a spare terminal.
    for ref in (*relays, "Time_Delay_Relay"):
        join(ref, 1, 3 if ref in transferred else 4)
        join(ref, 8, 6 if ref in transferred else 5)
    for i in pumps:
        join(f"Contactor{i}", "1L1", "2T1")
        join(f"Contactor{i}", "3L2", "4T2")
    hot = LakePanel.walk(set(live) | {drawing.by_label(f"L{i} 120VAC") for i in (1, 2)}, contacts)
    if drawing.by_label("NEUT") in hot:
        raise ValueError("Control neutral reached from a supply")
    for i in (1, 2):
        motor = [
            drawing.terminal_nets[k] in hot
            for k, pin in drawing.pins.items()
            if pin.reference == f"P{i}"
        ]
        if motor != [i in pumps] * 2:
            raise ValueError(f"P{i} motor path disagrees with the automatic request")
    return sorted(hot)


def operating_states(drawing, timing):
    """Branch at Lead pickup to show normal drawdown and independent rising Lag demand."""
    on, period, *lag = timing
    lake = not lag
    model = LakePanel if lake else SandPanel
    rows = []

    def record(panel, event, second, level):
        """Save the native net identities and device states for a single illustration."""
        state = panel.step(Inputs(second, True, level >= 2, level >= 3, level >= 4, level >= 5))
        if lake:
            coils, closed = state.powered_coils, state.closed_contacts
            if state.local_alarms["high_lamp"]:
                coils += ("AR2",)
            live, phase = state.energized_nets, state.timer_phase
            signals, timer = state.inputs, None
        else:
            coils, closed = state["coils"], state["closed_contacts"]
            live, phase = state["energized_nets"], state["timed_lead"]
            signals, timer = state["pickoffs"], state["lag_timer"]
        pumps = [i for i in (1, 2) if (f"P{i} contactor" if lake else f"M{i}") in coils]
        if any(signals[f"IN{i + (3 if lake else 5)}"] != (i in pumps) for i in (1, 2)):
            raise ValueError("Healthy motor current and contactor disagree")
        transferred = {ref for ref in coils if ref.startswith(("IR", "R", "AR"))}
        if phase == "dose":
            transferred.add("Time_Delay_Relay")
        transferred.update(ref for ref in ("TR1", "TR2") if f"{ref}:15-18" in closed)
        rows.append(
            dict(
                event=event,
                level=level,
                second=second,
                pumps=pumps,
                coils=sorted(coils),
                contacts=sorted(closed),
                lead=phase,
                lag=timer,
                transferred=sorted(transferred),
                live=supply_nets(drawing, lake, live, pumps, transferred),
                sensing=sensing_wires(drawing, panel, closed) if lake else [],
            )
        )

    panel = model(drawing, *timing)
    # Begin with the end of a prior run. Each illustrated start assumes Pump 1 leads.
    panel.step(Inputs(0, True, True, True))
    panel.step(Inputs(on - 2, True, True, False))
    record(panel, "standby", on - 1, 1)
    panel = model(drawing, *timing)
    record(panel, "stop", 0, 2)
    record(panel, "lead", 1, 3)
    panel.step(Inputs(on, True, True, False))
    record(panel, "pause", on + 1, 2)
    panel = model(drawing, *timing)
    panel.step(Inputs(0, True, True, True))
    record(panel, "lag", 1, 4)
    if lag:
        delay, shot = lag
        if on + delay + shot >= period:
            raise ValueError("Lag shot no longer fits inside Lead rest")
        record(panel, "delay", on, 4)
        record(panel, "shot", on + delay, 4)
        # A separate rise during the delay, before the Lag shot.
        panel = model(drawing, *timing)
        panel.step(Inputs(0, True, True, True, True))
        panel.step(Inputs(on, True, True, True, True))
        record(panel, "high", on + 1, 5)
    else:
        record(panel, "high", 2, 5)
    return rows
