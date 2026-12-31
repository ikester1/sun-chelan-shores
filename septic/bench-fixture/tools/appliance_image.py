"""Keep the USB installer and image builder in agreement on fixture startup and output mode."""

from hashlib import sha256
from pathlib import Path


def image_path(k9: bool, bench: bool = False) -> Path:
    """A supervised build must never replace a disconnected trial."""
    folder = Path(__file__).resolve().parents[2] / "build/bench-fixture"
    if bench:
        return folder / "fixture-bench.zip"
    return folder / ("fixture-k9.zip" if k9 else "fixture.zip")


def startup(k9: bool, bench: bool = False) -> bytes:
    """Select GPIO only in the USB-installed boot file, outside all browser settings."""
    if bench:
        if k9:
            raise ValueError("Choose only one output mode")
        return b"from fixture.targets.pico.bench import main\nmain()\n"
    return f"from fixture.setup.boot import boot\nboot(k9={k9})\n".encode()


def revision(files: dict) -> bytes:
    """Identify the exact program, drawings, data, web assets and boot mode."""
    digest = sha256()
    for name, content in sorted(files.items()):
        if name != "revision.txt":
            digest.update(name.encode() + b"\0" + content)
    return digest.hexdigest().encode()
