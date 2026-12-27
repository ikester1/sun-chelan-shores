"""Static-only checks against core/interfaces.pyi. Run with mypy from septic."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.interfaces import OperationalClock, SmsTransport
    from core.clocks import SystemClock
    from targets.advantech.adapter import Transport as Native
    from targets.simulator.adapter import Transport as Simulator

    # Check both adapters against the same contracts without constructing devices.
    def check(
        clock: SystemClock, router: Native, simulated: Simulator
    ) -> tuple[OperationalClock, SmsTransport, SmsTransport]:
        return clock, router, simulated
