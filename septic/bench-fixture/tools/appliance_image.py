"""Keep the USB installer and image builder in agreement on station and output mode."""

from hashlib import sha256
from pathlib import Path


def image_path(station: str, k9: bool) -> Path:
    """A supervised build must never replace a disconnected trial."""
    folder = Path(__file__).resolve().parents[2] / "build/bench-fixture"
    return folder / (station + ("-k9.zip" if k9 else "-appliance.zip"))


def startup(station: str, k9: bool) -> bytes:
    """Select GPIO only in the USB-installed boot file, outside all browser settings."""
    return (f'from fixture.targets.pico.runtime import main\nmain("{station}", k9={k9})\n').encode()


def revision(files: dict) -> bytes:
    """Identify the exact program, drawings, data, web assets and boot mode."""
    digest = sha256()
    for name, content in sorted(files.items()):
        if name != "revision.txt":
            digest.update(name.encode() + b"\0" + content)
    return digest.hexdigest().encode()
