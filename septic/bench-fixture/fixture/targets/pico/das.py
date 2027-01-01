"""DAS input checks advance only on the operator's observations, never monitor feedback."""

STANDBY = {"lakeside": 0x140, "sandfilter": 0x106}
ALL = 4095
GUIDE = ("begin", "send", "matches", "dark", "repeat", "mismatch", "finish")


class Guide:
    """Track one pass in RAM. An interrupted reading must be repeated."""

    def __init__(self, role: str | None) -> None:
        """Require an all-dark check before issuing the first signal."""
        self.role = role
        self.step = 0
        self.phase = "dark"

    def target(self) -> int:
        """Steps 1–12 are individual inputs, followed by all inputs and optional standby."""
        if self.step == 13:
            return ALL
        if self.step == 14:
            return STANDBY[self.role]
        return 1 << (self.step - 1) if self.step else 0

    def observe(self, action: str) -> None:
        """Require a separate check for release before allowing the next signal."""
        if action == "dark" and self.phase == "dark":
            if self.step == (14 if self.role else 13):
                self.phase = "complete"
            else:
                self.step += 1
                self.phase = "ready"
        elif action == "repeat" and self.phase in ("retry", "dark", "mismatch"):
            self.phase = "ready" if self.step else "dark"
        else:
            raise ValueError()

    def apply(self, app, action: str) -> None:
        """Accept a match only while the selected signal is still on."""
        if action == "send" and self.phase == "ready":
            app.signal(self.target(), "guide", 0)
            self.phase = "on"
        elif action == "matches" and self.phase == "on":
            app.stop()
            self.phase = "dark"
        elif action == "mismatch":
            app.stop()
            self.phase = "mismatch"
        else:
            self.observe(action)
            app.revision += 1
