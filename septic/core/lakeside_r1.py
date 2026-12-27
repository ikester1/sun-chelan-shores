"""Behavior of the passive plug installed in the Lakeside R1 socket.

Shared by the simulator and the KiCad-derived electrical model, so neither
depends on the other.
"""

from enum import Enum


class R1Plug(str, Enum):
    INSTALLED = "installed"
    REMOVED = "module-missing"
    OPEN_13 = "bridge-1-3-open"
    OPEN_68 = "bridge-6-8-open"

    def closes(self, pair):
        if pair not in ((1, 3), (6, 8)):
            raise ValueError(f"Unknown R1 bridge: {pair}")
        return self != self.REMOVED and (self, pair) not in (
            (self.OPEN_13, (1, 3)),
            (self.OPEN_68, (6, 8)),
        )
