#!/bin/sh
# Prepare a private Pico USB installation kit. Never open a port or flash a board.
set -eu
cd "$(dirname "$0")/.."
option="${1:-}"
case "$option" in
    ""|--windows-kit) ;;
    *) echo "Usage: $0 [--windows-kit]" >&2; exit 1 ;;
esac
kit="$PWD/.venv"
if [ ! -x "$kit/bin/python" ]; then
    python3 -m venv "$kit"
fi
"$kit/bin/python" -m pip install --disable-pip-version-check --only-binary=:all: \
    mpremote==1.29.0 pyserial==3.5 platformdirs==4.12.4

# Verify both fresh and cached files before use.
fetch_usb_file() {
    if [ ! -f "$1" ]; then
        curl --fail --location --silent --show-error "$2" -o "$1.part"
        printf '%s  %s\n' "$3" "$1.part" | sha256sum -c -
        mv "$1.part" "$1"
    else
        printf '%s  %s\n' "$3" "$1" | sha256sum -c -
    fi
}

uf2=RPI_PICO2_W-20260824-v1.29.0.uf2
fetch_usb_file "$kit/$uf2" "https://micropython.org/resources/firmware/$uf2" \
    c49c7ed93eb7eeaaa78436b17bd4329e5d4ccbaebc1e79503ad75e0a29c4530e

# Under WSL, use the Windows serial port directly, including after a Pico reset.
# The three dependencies above are pure Python. The application still builds on Linux.
mkdir -p "$kit/usb"
if grep -qi microsoft /proc/sys/kernel/osrelease || [ "$option" = --windows-kit ]; then
    archive=python-3.12.10-embed-amd64.zip
    fetch_usb_file "$kit/$archive" "https://www.python.org/ftp/python/3.12.10/$archive" \
        4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3
    packages=$("$kit/bin/python" -c 'import sysconfig; print(sysconfig.get_path("purelib"))')
    if [ "$option" = --windows-kit ]; then
        exec "$kit/bin/python" -B tools/build_windows_kit.py "$kit/$archive" "$kit/$uf2" "$packages"
    fi
    [ "$(uname -m)" = x86_64 ] || { echo 'Windows USB setup requires x64 WSL.' >&2; exit 1; }
    python3 -m zipfile -e "$kit/$archive" "$kit/win"
    printf 'python312.zip\n.\n../%s\n' "${packages#"$kit"/}" > "$kit/win/python312._pth"
    chmod +x "$kit/win/python.exe"
    cat > "$kit/usb/mpremote.new" <<'END'
#!/bin/sh
exec "$(dirname "$0")/../win/python.exe" -m mpremote "$@"
END
    chmod +x "$kit/usb/mpremote.new"
    mv "$kit/usb/mpremote.new" "$kit/usb/mpremote"
else
    ln -sf ../bin/mpremote "$kit/usb/mpremote"
fi
"$kit/usb/mpremote" --version
echo 'From septic/ in each new shell, run:'
echo 'export PATH="$PWD/bench-fixture/.venv/usb:$PATH"'
