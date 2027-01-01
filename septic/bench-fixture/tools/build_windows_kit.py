"""Pack the checked K.9 program with the local USB kit for an offline Windows x64 bench."""

from io import BytesIO
from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZipFile

if __name__ == "__main__":
    sys.path[:0] = [str(Path(__file__).resolve().parents[n]) for n in (1, 2)]

from tools.appliance_image import BOARD, LAKESIDE, ROOT, SANDFILTER, image_path
from tools.build_appliance import bundle
from tools.build_pico import save

OUTPUT = ROOT.parent / "build/bench-fixture/K9-Pico-Windows.zip"


def add_runtime(kit: ZipFile, runtime: Path, packages: Path) -> None:
    """Take only the embedded runtime, USB dependencies and license files, never local settings."""
    with ZipFile(runtime) as embedded:
        for name in embedded.namelist():
            if name != "python312._pth":
                kit.writestr("support/" + name, embedded.read(name))
    kit.writestr("support/python312._pth", "python312.zip\n.\nbench-fixture\n")
    for module, dist in (
        ("mpremote", "mpremote"),
        ("serial", "pyserial"),
        ("platformdirs", "platformdirs"),
    ):
        (metadata,) = packages.glob(dist + "-*.dist-info")
        for folder in (packages / module, metadata):
            for path in sorted(folder.rglob("*")):
                if path.is_file() and (
                    path.suffix == ".py" or path.name == "METADATA" or "LICENSE" in path.name
                ):
                    kit.write(path, "support/" + path.relative_to(packages).as_posix())


def add_fixture(kit: ZipFile) -> None:
    """One verified load serves the entire lifetime of the K.9 fixture."""
    program = image_path(True)
    save(bundle(k9=True), program)
    kit.write(program, "support/fixture-k9.zip")
    command = (
        "@echo off\r\n"
        "title Install Test Fixture\r\n"
        '"%~dp0support\\python.exe" -B -m tools.windows_pico\r\n'
        "if errorlevel 1 echo Installation stopped. Keep the rear power adapter unplugged. See the message above.\r\n"
        "pause\r\n"
    )
    kit.writestr("Install Fixture.cmd", command)


def build(runtime: Path, firmware: Path, packages: Path) -> None:
    """Build the fixture from the reviewed drawings and include their installation checks."""
    data = BytesIO()
    with ZipFile(data, "w", compression=ZIP_DEFLATED) as kit:
        kit.write(firmware, firmware.name)
        add_runtime(kit, runtime, packages)
        for path in (
            BOARD,
            LAKESIDE,
            SANDFILTER,
            ROOT / "tools/appliance_image.py",
            ROOT / "tools/install_pico.py",
            ROOT / "tools/windows_pico.py",
            ROOT / "fixture/setup/boot.py",
            ROOT / "fixture/targets/pico/storage.py",
        ):
            kit.write(path, "support/" + path.relative_to(ROOT.parent).as_posix())
        add_fixture(kit)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_bytes(data.getvalue())
    print("Windows x64 USB kit:", OUTPUT)


if __name__ == "__main__":
    build(*map(Path, sys.argv[1:]))
