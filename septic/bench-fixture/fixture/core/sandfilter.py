"""Independent Sand Filter contact paths and local filter loading. See cases S01–S13."""

from fixture.core.lakeside import FAULTS, GALLON, HEAVY_GPM, Panel, Station

OPTIONS = {k: v for k, v in FAULTS.items() if k not in ("ir3", "ir4")}
OPTIONS.update(
    r1=("open68",),
    r2=("open68",),
    r3=("open",),
    tr1=("open",),
    tr2=("open",),
    timer=("open",),
    contactor1=("open",),
    contactor2=("open",),
)


class SandPanel(Panel):
    """F1 bypasses F5. The resting primary contact feeds the delayed Lag shot."""

    def __init__(self, params: dict, selected: int = 0) -> None:
        """Start both auxiliary timers without supply."""
        super().__init__(params["bits"], params["on"], params["period"], selected)
        self.delay, self.shot = params["delay"], params["shot"]
        self.delay_start = self.shot_start = None
        self.lag = False

    def _lag_path(self, now, resting, faults):
        """TR1 must stay powered. TR2 fires once per uninterrupted TR1 output."""
        if not self.lag or not resting:
            self.delay_start = None
        elif self.delay_start is None:
            self.delay_start = now
        if self.delay_start is None or now - self.delay_start < self.delay or "tr1" in faults:
            self.shot_start = None
        elif self.shot_start is None:
            self.shot_start = now
        return (
            self.shot_start is not None
            and now - self.shot_start < self.shot
            and "tr2" not in faults
        )

    def _branch(self, power, automatic, faults, number):
        """MAN takes L1 upstream of permission. The meter follows the contactor."""
        switch = faults.get("switch" + number)
        coil = (
            power
            and "contactor" + number not in faults
            and (switch == "man" or (not switch and automatic))
        )
        running = coil and faults.get("pump" + number) != "no_start"
        sensed = power and self._indication(running, faults.get("cs" + number))
        return coil, running, sensed

    def evaluate(self, now: int, wet: dict, faults: dict) -> int:
        """Resolve the actual terminals in drawing order, separately from motor flow."""
        power = "power" not in faults
        ro = power and wet["ro"]
        high = power and wet["high"]
        self.alarm = high
        self.permission = ("r2" not in faults) if high else (ro and "r1" not in faults)
        stop = self.permission and wet["stop"]
        self.held = stop and (wet["lead"] or (self.held and "r3" not in faults))
        self.lag = stop and wet["lag"]
        dosing = self._timer(now, self.held, None)
        self.s2 = self._lag_path(now, not dosing, faults)
        requests = self._route(power, dosing and "timer" not in faults, faults)
        a = self._branch(power, requests[0], faults, "1")
        b = self._branch(power, requests[1], faults, "2")
        self.coils = (a[0], b[0])
        self.running = (a[1], b[1])
        contacts = (
            high,
            ro,
            power,
            stop,
            self.held,
            self.lag,
            a[2],
            b[2],
            self.permission,
            self.s1,
            self.s2,
        )
        self.word = sum(bit for bit, live in zip(self.bits, contacts) if live)
        return self.word


class Filter:
    """Local pipe and four cells. Account for water already committed during a pause."""

    def __init__(self, params: dict) -> None:
        """Begin with a full pipe and empty filter cells."""
        self.transit = params["transit"]
        self.drain = params["drain"]
        self.capacity = params["cell_capacity"]
        self.cells = [0] * 4
        self.index = self.deficit = self.refill = self.spill = 0
        self.pending = []
        self.in_transit = 0

    def deliver(self, now: int, volume: int) -> None:
        """Only water beyond the pipe deficit can reach a cell."""
        refill = min(volume, self.deficit)
        self.deficit -= refill
        self.refill += refill
        if volume > refill:
            self.pending.append((now + self.transit, volume - refill))
            self.in_transit += volume - refill

    def tick(self, now: int) -> int:
        """Release batches in rotation, then drain each cell with fixed-point decay."""
        while self.pending and self.pending[0][0] <= now:
            _, volume = self.pending.pop(0)
            self.in_transit -= volume
            total = self.cells[self.index] + volume
            self.spill += max(0, total - self.capacity)
            self.cells[self.index] = min(total, self.capacity)
            self.index = (self.index + 1) % 4
        incoming = 0
        for i, stored in enumerate(self.cells):
            if stored:
                drained = max(1, (stored * self.drain + 500000000) // 1000000000)
                incoming += drained
                self.cells[i] -= drained
        return incoming


class SandStation(Station):
    """Feed Sand Filter from its own four homes, never from another station."""

    name = "sandfilter"
    plan_format = "sandfilter-plan-v1"
    fault_options = OPTIONS
    batch = 100 * GALLON

    def _make_panel(self, params, selected):
        """Use the reviewed Sand Filter drawing for this station only."""
        return SandPanel(params, selected)

    def __init__(self, params: dict, selected: int = 0) -> None:
        """Collect the local household stream into approximate upstream pump deliveries."""
        self.filter = Filter(params)
        self.collected = self.supplied = 0
        super().__init__(params, selected)

    def _boost(self, household):
        """Limit additional deliveries by water already on the way to the tank."""
        if self.recovering or self.panel.held or self.panel.lag or not self.panel.permission:
            return household
        committed = self.volume + self.collected + self.filter.in_transit + sum(self.filter.cells)
        if committed + self.batch < self.rise["lag"]:
            return max(household, HEAVY_GPM * GALLON // 60)
        return household

    def _incoming(self, household):
        """Inflow controls affect new household water. The cells always drain."""
        if self.mode != "standby" and self.inflow_until is None:
            if self.mode == "heavy":
                household = HEAVY_GPM * GALLON // 60
            elif self.mode == "exercise":
                household = self._boost(household)
            self.supplied += household
            self.collected += household
            while self.collected >= self.batch:
                self.filter.deliver(self.second + 1, self.batch)
                self.collected -= self.batch
        return self.filter.tick(self.second)
