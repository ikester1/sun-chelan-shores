"""Check the concrete adapters without importing desktop code on a router."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.interfaces import (
        DiagnosticProvider,
        ObservationReader,
        OperationalClock,
        RecoveryControl,
        SmsTransport,
        Storage,
    )
    from core import linux_storage
    from core.clocks import SystemClock
    from core.monitor_service import read_once
    from core.panel_input_reader import acquire
    from targets.advantech import adapter as native
    from targets.simulator import adapter as simulator
    from targets.simulator.interactive_pair import PairClock
    from targets.simulator.simulation_clock import SimulationClock
    from targets.simulator.windows import storage as windows_storage

    readers: tuple[ObservationReader, ...] = (
        acquire,
        read_once,
        native.read_inputs,
        simulator.read_inputs,
    )
    diagnostics: tuple[DiagnosticProvider, ...] = (
        native.system_observations,
        simulator.system_observations,
    )
    resets: tuple[RecoveryControl, ...] = (native.reboot_router, simulator.reboot_router)
    stores: tuple[Storage, ...] = (linux_storage, windows_storage)

    def check(
        clock: SystemClock,
        standalone: SimulationClock,
        paired: PairClock,
        router: native.Transport,
        simulated: simulator.Transport,
    ) -> tuple[tuple[OperationalClock, ...], tuple[SmsTransport, ...]]:
        """Verify instance methods without constructing devices or opening files."""
        return (clock, standalone, paired), (router, simulated)
