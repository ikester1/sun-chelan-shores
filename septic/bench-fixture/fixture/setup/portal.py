"""Short-lived, open setup radio with its own HTTP and DNS handlers."""

import binascii
import os
import socket
import time

from fixture.setup.boot import BENCH_HOSTNAME, SERVICE, forget, hostname, setup_name, switch
from fixture.setup.page import ENTRY_SCRIPT, SHELL, render
from fixture.targets.pico.server import Client, Server
from fixture.targets.pico.storage import read, replace

IP = "192.168.4.1"


def dns_answer(query: bytes) -> bytes:
    """Answer one ordinary IPv4 question locally. Ignore malformed or compressed names."""
    if len(query) < 17 or query[2] & 248 or query[4:6] != b"\0\1":
        return b""
    i = 12
    while i < len(query) and 0 < query[i] <= 63:
        i += query[i] + 1
    if i > 266 or i + 5 > len(query) or query[i] or query[i + 3 : i + 5] != b"\0\1":
        return b""
    answer = b""
    if query[i + 1 : i + 3] == b"\0\1":
        answer = b"\xc0\x0c\0\1\0\1\0\0\0\0\0\4" + bytes(int(x) for x in IP.split("."))
    count = b"\0\1" if answer else b"\0\0"
    return query[:2] + b"\x81\x80\0\1" + count + bytes(4) + query[12 : i + 5] + answer


def _decode(raw):
    """Decode one URL-encoded form field without changing spaces in credentials."""
    pieces = raw.replace(b"+", b" ").split(b"%")
    value = bytearray(pieces[0])
    for piece in pieces[1:]:
        value.extend(binascii.unhexlify(piece[:2]))
        value.extend(piece[2:])
    return bytes(value).decode()


def _fields(raw):
    """Reject duplicate fields, including repeated actions or confirmations."""
    fields = {}
    for pair in bytes(raw).split(b"&"):
        key, value = pair.split(b"=", 1)
        if key in fields:
            raise ValueError()
        fields[key] = _decode(value)
    return fields


def _headers(raw, hosts):
    """Show captive probes the local link. Accept forms only at the setup address."""
    lines = raw.decode().split("\r\n")
    method, path, _ = lines[0].split(" ")
    fields = {}
    for line in lines[1:]:
        key, value = line.split(":", 1)
        key = key.lower()
        if key in fields:
            raise ValueError()
        fields[key] = value.strip()
    host = fields.get("host", "")
    if method == "GET":
        if host in hosts and path == "/entry.js":
            return 200, path, 0
        return 200, "/" if host in hosts else "/probe", 0
    if method != "POST" or path != "/apply" or host not in hosts:
        return 403, None, 0
    if fields.get("origin", "http://" + host) != "http://" + host:
        return 403, None, 0
    if (
        fields.get("content-type") != "application/x-www-form-urlencoded"
        or "transfer-encoding" in fields
    ):
        return 400, None, 0
    length = int(fields.get("content-length", "0"))
    return (200, path, length) if 0 < length <= 768 else (413, None, 0)


def _response(portal, path, data):
    """Keep captive probes away from credentials and the normal fixture API."""
    if path == "/entry.js":
        return 200, "text/javascript", ENTRY_SCRIPT
    if path == "/probe":
        url = "http://" + IP + "/"
        html = (
            '<meta http-equiv="refresh" content="0;url='
            + url
            + '"><a href="'
            + url
            + '">Open fixture setup</a>'
        )
    else:
        html = portal.page(_fields(data) if path == "/apply" else None)
    return 200, "text/html", iter((html.encode(),))


class _SetupClient(Client):
    """Reuse bounded socket I/O with a separate allowlist and form handler."""

    _headers = staticmethod(_headers)
    _response = staticmethod(_response)


class SetupServer(Server):
    """No station operations or arbitrary files are exposed on the setup radio."""

    client_type = _SetupClient


class Portal:
    """One serial owner admits a single setup action before issuing a fresh token."""

    def __init__(self, role: str | None, names: list, k9: bool, notice: str = "") -> None:
        """Start without any stored password in the page model."""
        self.role = role
        self.names = names
        self.k9 = k9
        self.notice = notice
        self.token = binascii.hexlify(os.urandom(16)).decode()
        self.pending = None
        self.progress = ""
        self.address = ""
        self.activity = False

    def _apply(self, fields):
        """Require a valid local form and explicit consent for destructive operations."""
        action = fields.get(b"action")
        if fields.get(b"token") != self.token or self.pending is not None:
            raise ValueError()
        if action != "join" and (self.role is None or self.role.startswith(SERVICE)):
            raise ValueError()
        if action == "join":
            manual = fields.get(b"manual")
            selected = fields.get(b"network")
            if not (manual or selected) or (manual and selected):
                self.notice = (
                    "Choose one network from the list or type its name. Use only one field."
                )
                return
            ssid = manual or selected
            password = fields.get(b"access", "")
            if not 1 <= len(ssid.encode()) <= 32 or not 8 <= len(password.encode()) <= 63:
                self.notice = (
                    "Check the network name (1–32 bytes) and existing password (8–63 bytes)."
                )
                return
            if "\n" in password or "\r" in password:
                self.notice = "Remove the line break from the Wi-Fi password."
                return
            if "\0" in ssid or "\0" in password:
                raise ValueError()
            self.pending = dict(ssid=ssid, password=password)
            self.progress = "Checking Wi-Fi…"
        elif action == "exit" and read("wifi.json", {}).get("ssid"):
            self.pending = {}
        elif action in ("forget", "switch") and fields.get(b"confirm") == "yes":
            self._change(action)
        else:
            raise ValueError()

    def _change(self, action):
        """Invalidate every other open form before modifying persistent settings."""
        self.token = binascii.hexlify(os.urandom(16)).decode()
        if action == "forget":
            forget()
            self.notice = "Wi-Fi forgotten. Power off for handoff or enter a new network."
        else:
            self.role = switch("sandfilter" if self.role == "lakeside" else "lakeside")
            self.notice = "Simulation changed. History and saved experiment cleared. Restart to use the new simulation."

    def page(self, fields: dict | None = None) -> str:
        """Never echo submitted fields, even on validation errors."""
        if fields is not None:
            try:
                self._apply(fields)
                self.activity = True
            except ValueError:
                self.notice = "This form expired or was incomplete. Try again on this page."
        if self.pending:
            return (
                SHELL.replace("<title>", '<meta http-equiv="refresh" content="1;url=/"><title>')
                + "<section><h2>"
                + self.progress
                + "</h2>Stay on the setup network while we check.</section>"
            )
        if self.pending is not None:
            message = (
                "Wi-Fi verified. Settings saved."
                if self.address
                else "Restarting with saved Wi-Fi."
            )
            if self.role is None:
                name = BENCH_HOSTNAME
            else:
                name = hostname(self.role) if self.k9 else self.role
            link = name + ".local"
            return (
                SHELL
                + "<section><h2>"
                + message
                + "</h2>Rejoin your Wi-Fi. After restart, open "
                + f'<a href="http://{link}/">{link}</a>.'
                + "<p>If the fixture doesn’t open, type <b>http://</b> before the address.</p>"
                + (f"You can also try <b>{self.address}</b>." if self.address else "")
                + "</section>"
            )
        saved = bool(read("wifi.json", {}).get("ssid"))
        return render(self.role, self.names, self.token, self.notice, self.k9, saved)


def _scan(sta):
    """Limit nearby names and support manual entry for hidden networks."""
    names = []
    sta.active(True)
    try:
        for item in sta.scan():
            try:
                name = item[0].decode()
            except UnicodeError:
                continue
            if name and name not in names and len(names) < 20:
                names.append(name)
    except OSError:
        pass
    finally:
        sta.active(False)
    return sorted(names)


def _service(dns, server, portal):
    """Keep answering local DNS and HTTP even while the other interface joins."""
    try:
        data, peer = dns.recvfrom(512)
        packet = dns_answer(data)
        if packet:
            dns.sendto(packet, peer)
    except OSError:
        pass
    server.service(portal)


def _serve(portal, sta):
    """Keep the setup network available through validation, retry and feedback."""
    dns = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    server = None

    def service():
        """Give the browser a turn without starting another join."""
        _service(dns, server, portal)
        time.sleep_ms(10)

    try:
        dns.bind((IP, 53))
        dns.setblocking(False)
        server = SetupServer(IP, 80, (IP, IP + ":80"))
        start = time.ticks_ms()
        while time.ticks_diff(time.ticks_ms(), start) < 300000:
            service()
            if portal.activity:
                start = time.ticks_ms()
                portal.activity = False
            if portal.pending:
                _join(sta, portal, service)
            if portal.pending is not None:
                # A refreshed progress page must have time to show the address.
                _wait(service, 12000 if portal.address else 1500)
                break
    finally:
        dns.close()
        if server:
            server.close()


def _wait(service, milliseconds):
    """Continue serving progress and DNS without delaying station radio work."""
    start = time.ticks_ms()
    while time.ticks_diff(time.ticks_ms(), start) < milliseconds:
        service()


def _attempt(sta, portal, service):
    """Distinguish a rejected key from association without a DHCP lease."""
    import network

    linked = False
    try:
        sta.active(True)
        sta.connect(portal.pending["ssid"], portal.pending["password"])
        start = time.ticks_ms()
        while time.ticks_diff(time.ticks_ms(), start) < 20000:
            _wait(service, 100)
            status = sta.status()
            if sta.isconnected():
                address = sta.ifconfig()[0]
                if address != "0.0.0.0":
                    portal.address = address
                    return ""
            if status == network.STAT_WRONG_PASSWORD:
                return "Wi-Fi authentication failed. Check the network name and password."
            if status == network.STAT_NO_AP_FOUND:
                return "Network not found. Check the name and 2.4 GHz coverage."
            if status == 2:  # CYW43_LINK_NOIP
                linked = True
                portal.progress = "Wi-Fi connected. Waiting for an address…"
        if linked:
            return "Wi-Fi connected, but the router did not assign an address."
        return "Could not connect. Check the network name, Wi-Fi password and signal."
    except (OSError, ValueError):
        return "Could not check Wi-Fi. Try again."
    finally:
        sta.active(False)


def _join(sta, portal, service):
    """Save only a verified network. Return to the form on the same AP after failure."""
    for attempt in range(2):
        portal.progress = "Retrying Wi-Fi…" if attempt else "Checking Wi-Fi…"
        _wait(service, 1000)
        error = _attempt(sta, portal, service)
        if not error:
            try:
                replace("wifi.json", portal.pending)
            except OSError:
                portal.address = ""
                error = "Connected, but could not save Wi-Fi settings. Check free storage."
                break
            portal.pending = {}
            return
    portal.pending = None
    portal.token = binascii.hexlify(os.urandom(16)).decode()
    portal.notice = error + " Saved settings unchanged."


def _timeout(machine):
    """Avoid repeatedly advertising an unattended blank fixture."""
    if not read("wifi.json", {}).get("ssid"):
        from fixture.setup.button import SetupButton

        button = SetupButton(machine)
        while not button.requested():
            time.sleep_ms(50)
    machine.reset()


def run(role: str | None, k9: bool) -> None:
    """Keep the portal bound to the AP while the station checks new settings."""
    import machine
    from network import WLAN

    sta, ap = WLAN(WLAN.IF_STA), WLAN(WLAN.IF_AP)
    portal = Portal(role, _scan(sta), k9)
    try:
        name = BENCH_HOSTNAME if role is None else setup_name()
        ap.config(ssid=name, security=WLAN.SEC_OPEN)
        ap.active(True)
        if ap.ifconfig()[0] != IP:
            raise OSError("Unexpected setup address")
        _serve(portal, sta)
    finally:
        ap.active(False)
    if portal.pending is None:
        _timeout(machine)
    else:
        machine.reset()
