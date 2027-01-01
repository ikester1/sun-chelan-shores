"""Keep the USB installer and image builder in agreement on fixture startup and output mode."""

from hashlib import sha256
from pathlib import Path


# The USB installer also runs on its own, without the simulator or a time zone database.
ROOT = Path(__file__).resolve().parents[1]
BOARD = ROOT / "pcb/das-fixture.kicad_sch"
LAKESIDE = ROOT.parent / "docs/engineering/lakeside-schematic/lakeside-controller.kicad_sch"
SANDFILTER = ROOT.parent / "docs/engineering/sandfilter-schematic/sandfilter-controller.kicad_sch"


def drawing_hashes(sand: bool) -> list[str]:
    """Bind a station to both its controller and the K.9 board for USB installation."""
    controller = SANDFILTER if sand else LAKESIDE
    return [sha256(path.read_bytes()).hexdigest() for path in (controller, BOARD)]


def image_path(k9: bool) -> Path:
    """A supervised build must never replace a disconnected trial."""
    folder = Path(__file__).resolve().parents[2] / "build/bench-fixture"
    return folder / ("fixture-k9.zip" if k9 else "fixture.zip")


def startup(k9: bool) -> bytes:
    """Select GPIO only in the USB-installed boot file, outside all browser settings."""
    return f"from fixture.setup.boot import boot\nboot(k9={k9})\n".encode()


def revision(files: dict) -> bytes:
    """Identify the exact program, drawings, data, web assets and boot mode."""
    digest = sha256()
    for name, content in sorted(files.items()):
        if name != "revision.txt":
            digest.update(name.encode() + b"\0" + content)
    return digest.hexdigest().encode()
