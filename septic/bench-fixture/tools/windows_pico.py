"""Guide a Windows builder through one USB transfer without typing any commands."""

from pathlib import Path
import subprocess
import sys

from tools.install_pico import install


def pico_port(ports) -> str:
    """Accept exactly one RP2 MicroPython device. The installer then checks the board model."""
    matches = [p.device for p in ports if (p.vid, p.pid) == (0x2E8A, 0x0005)]
    if len(matches) != 1:
        raise ValueError(
            "Connect just one Pico 2 WH with a USB data cable. Wait for MicroPython to start."
        )
    return matches[0]


def load(ports) -> None:
    """Require confirmation for both a new fixture and an in-place software update."""
    port = pico_port(ports)
    print("Use a loose, new Pico 2 WH for first installation.")
    print("For an update, keep the rear power adapter and input module unplugged.")
    print("Updates keep the saved mode. Standby signals can resume on restart.")
    if input(f"Install Fixture on {port}? Type YES and press Enter: ").strip() != "YES":
        raise ValueError("Cancelled before installation.")
    print("Copying files. Keep USB connected until installation finishes.")
    package = Path(sys.executable).with_name("fixture-k9.zip")
    install(port, False, package, k9=True, windows_kit=True)
    print("Fixture installed.")
    print("New Pico - keep USB connected. Join fixture-build to set up Wi-Fi.")
    print("Update - unplug computer USB and follow 'Update the fixture software from Windows'.")


if __name__ == "__main__":
    from serial.tools.list_ports import comports

    try:
        load(comports())
    except subprocess.CalledProcessError:
        sys.exit("USB transfer failed. Read the device message above and check the connection.")
    except (ValueError, OSError) as error:
        sys.exit(str(error))
