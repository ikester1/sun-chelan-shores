"""Test-only consumer of DAS bits. No fixture imports, device access or SMS sender."""

from pathlib import Path

from core import modbus
from core.configuration import materialize, release_reader
from core.monitoring_engine import Engine


class BenchClock:
    """Keep the monitor's elapsed and calendar clocks in step during fast replay."""

    def __init__(self, epoch: int) -> None:
        """Give each run its own simulated calendar origin."""
        self.epoch = epoch
        self.second = 0

    def time(self) -> int:
        """Return UTC seconds for the production engine."""
        return self.epoch + self.second

    def monotonic(self) -> int:
        """Return the same elapsed second used by the fixture."""
        return self.second


class OfflineEngine(Engine):
    """Run production observation and notification rules without a service process."""

    def publish(self) -> None:
        """Tests read memory directly. Skip per-poll status file publication."""


def decode_word(reader: dict, word: int) -> dict:
    """Represent the DAS response as function 02, byte count, then low byte first."""
    if not 0 <= word < 4096:
        raise ValueError("Only the twelve physical outputs may be driven")
    return modbus.decode(reader, bytes((2, 2, word & 255, word >> 8)))


def monitor(directory: Path, clock: BenchClock, profile: str = "lakeside") -> OfflineEngine:
    """Bind every file to this run, with no live installation, peer or subscriber."""
    config = materialize(
        dict(
            target="simulator",
            station_role="standalone",
            panel_profile=profile,
            system_name="Lift Station" if profile == "lakeside" else "Sand Filter",
            volatile_directory=str(directory),
            counter_snapshot_directory=str(directory / "counters"),
            subscriptions_file=str(directory / "subscribers"),
            reader={"input_file": str(directory / "unused")},
            recipients=["TEST_RECIPIENT"],
        )
    )
    engine = OfflineEngine(config, clock=clock)
    if engine.transport.SMS_MODE != "TEST_ONLY":
        raise RuntimeError("Offline replay requires a test-only transport")
    return engine


class Receiver:
    """Consume one complete poll at a time. Never reuse the fixture's output map."""

    def __init__(self, directory: Path, epoch: int, profile: str = "lakeside") -> None:
        """Get the release reader independently of the test-only engine transport."""
        self.reader = release_reader({"target": "advantech", "panel_profile": profile})
        modbus.validate(self.reader)
        if (self.reader["address"], self.reader["function"], self.reader["count"]) != (0, 2, 16):
            raise ValueError("Review the virtual DAS against the changed release read")
        self.clock = BenchClock(epoch)
        self.engine = monitor(directory, self.clock, profile)
        self.texts = []
        self.engine.messages.maintenance_send = self._capture

    def attach(self, session) -> None:
        """Observe a test station from its initial word without changing what it generates."""
        self.poll(session.station.second, session.station.panel.word)
        publish = session.emit

        def observe(second, word):
            """Preserve the station’s output path while independently decoding a copy."""
            publish(second, word)
            self.poll(second, word)

        session.emit = observe

    def _capture(self, recipient, message, timestamp):
        """Capture the final, submission-time text only for the current poll."""
        self.texts.append(message)
        return "TEST_ONLY"

    def poll(self, second: int, word: int) -> None:
        """Decode raw bits and drain test messages synchronously into the local sink."""
        sample = decode_word(self.reader, word)
        self.clock.second = second
        self.texts.clear()
        self.engine.step(sample)
        while self.engine.messages.send_one(self._capture, self.engine.lock):
            pass
