"""Let fixture checks use the simulator's private test pair without copying its setup."""

from pathlib import Path

__path__.append(str(Path(__file__).resolve().parents[2] / "tests"))
