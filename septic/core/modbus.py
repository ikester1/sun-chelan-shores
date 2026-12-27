"""Read-only Modbus TCP/RTU acquisition shared by every installation target."""

import os
import select
import socket
import struct
import time
from core.stall_watch import real_time


# Validate the requested read and bit/register mapping before touching a device.
def validate(config):
    fc, count = config["function"], config["count"]
    if (
        fc not in (1, 2, 3, 4)
        or type(count) is not int
        or not 1 <= count <= (2000 if fc < 3 else 125)
    ):
        raise ValueError("Invalid Modbus read function/count; writes are prohibited")
    if (
        not 1 <= config["unit"] <= 247
        or not 0 <= config["address"] <= 65535
        or config["address"] + count > 65536
    ):
        raise ValueError("Invalid Modbus unit/address")
    for field in config["mapping"].values():
        if type(field.get("offset")) is not int or not 0 <= field["offset"] < count:
            raise ValueError("Every input needs a verified mapping offset")
        if "bit" in field and (type(field["bit"]) is not int or not 0 <= field["bit"] < 16):
            raise ValueError("Invalid register bit")
    if not 0 < config.get("timeout_seconds", 1) <= 30:
        raise ValueError("Invalid Modbus timeout")


# Decode a verified response using the same mapping for TCP and serial RTU.
def decode(config, pdu):
    fc, count = config["function"], config["count"]
    if len(pdu) >= 2 and pdu[0] == fc | 128:
        raise ValueError("Modbus exception %d" % pdu[1])
    expected = (count + 7) // 8 if fc < 3 else count * 2
    if len(pdu) != expected + 2 or pdu[0] != fc or pdu[1] != expected:
        raise ValueError("Invalid Modbus response payload")
    values = (
        [bool(pdu[2 + i // 8] & (1 << (i % 8))) for i in range(count)]
        if fc < 3
        else list(struct.unpack(">" + "H" * count, pdu[2:]))
    )
    result = {}
    for name, field in config["mapping"].items():
        value = values[field["offset"]]
        if fc >= 3:
            value = bool(value & (1 << field["bit"])) if "bit" in field else bool(value)
        result[name] = not value if field.get("invert", False) else bool(value)
    return {"ok": True, "inputs": result}


# Receive an exact byte count over a socket, rejecting incomplete responses.
def exact(sock, count, deadline):
    data = b""
    while len(data) < count:
        remaining = deadline - real_time()
        if remaining <= 0:
            raise TimeoutError("Modbus TCP response timeout")
        sock.settimeout(remaining)
        part = sock.recv(count - len(data))
        if not part:
            raise ValueError("Connection closed during Modbus response")
        data += part
    return data


# Query one read-only block through Modbus TCP.
def tcp_read(config):
    validate(config)
    socket.inet_pton(socket.AF_INET, config["host"])
    tid = time.monotonic_ns() & 65535
    timeout = config.get("timeout_seconds", 1)
    deadline = real_time() + timeout
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(timeout)
        sock.connect((config["host"], config.get("port", 502)))
        remaining = deadline - real_time()
        if remaining <= 0:
            raise TimeoutError("Modbus TCP request timeout")
        sock.settimeout(remaining)
        sock.sendall(
            struct.pack(
                ">HHHBBHH",
                tid,
                0,
                6,
                config["unit"],
                config["function"],
                config["address"],
                config["count"],
            )
        )
        tx, protocol, length, unit = struct.unpack(">HHHB", exact(sock, 7, deadline))
        if tx != tid or protocol != 0 or unit != config["unit"] or not 2 <= length <= 254:
            raise ValueError("Invalid Modbus TCP header")
        return decode(config, exact(sock, length - 1, deadline))


# Compute the standard Modbus CRC16, transmitted low byte first.
def crc16(payload):
    crc = 65535
    for byte in payload:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xA001 if crc & 1 else 0)
    return crc


# Read exactly count serial bytes before one overall monotonic deadline.
def serial_exact(fd, count, deadline):
    result = b""
    while len(result) < count:
        remaining = deadline - real_time()
        if remaining <= 0 or not select.select([fd], [], [], remaining)[0]:
            raise TimeoutError("Modbus RTU response timeout")
        part = os.read(fd, count - len(result))
        if not part:
            raise ValueError("Modbus serial port closed")
        result += part
    return result


# Query one serial RTU block without sending any output-control commands.
def rtu_read(config):
    import termios

    validate(config)
    baud = getattr(termios, "B" + str(config["baud"]), None)
    parity = config.get("parity", "N")
    parity_flags = {"N": 0, "E": termios.PARENB, "O": termios.PARENB | termios.PARODD}
    if baud is None or parity not in parity_flags or config.get("stop_bits", 1) not in (1, 2):
        raise ValueError("Unsupported serial baud/parity/stop bits")
    fd = os.open(config["device"], os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        import fcntl

        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        previous = termios.tcgetattr(fd)
        flags = termios.CS8 | termios.CLOCAL | termios.CREAD | parity_flags[parity]
        if config.get("stop_bits", 1) == 2:
            flags |= termios.CSTOPB
        attrs = [0, 0, flags, 0, baud, baud, list(previous[6])]
        attrs[6][termios.VMIN], attrs[6][termios.VTIME] = 0, 0
        termios.tcsetattr(fd, termios.TCSANOW, attrs)
        termios.tcflush(fd, termios.TCIOFLUSH)
        # Enforce the inter-frame silence, including low baud rates.
        time.sleep(max(0.004, 3.5 * 11 / config["baud"]))
        request = struct.pack(
            ">BBHH", config["unit"], config["function"], config["address"], config["count"]
        )
        request += struct.pack("<H", crc16(request))
        deadline = real_time() + config.get("timeout_seconds", 1)
        offset = 0
        while offset < len(request):
            remaining = deadline - real_time()
            if remaining <= 0 or not select.select([], [fd], [], remaining)[1]:
                raise TimeoutError("Modbus RTU write timeout")
            offset += os.write(fd, request[offset:])
        header = serial_exact(fd, 3, deadline)
        if header[0] != config["unit"]:
            raise ValueError("Wrong Modbus RTU unit")
        if header[1] == config["function"] | 128:
            frame = header + serial_exact(fd, 2, deadline)
        else:
            expected = (config["count"] + 7) // 8 if config["function"] < 3 else config["count"] * 2
            if header[1] != config["function"] or header[2] != expected:
                raise ValueError("Invalid Modbus RTU response header")
            frame = header + serial_exact(fd, expected + 2, deadline)
        if crc16(frame[:-2]) != struct.unpack("<H", frame[-2:])[0]:
            raise ValueError("Invalid Modbus RTU CRC")
        return decode(config, frame[1:-2])
    except termios.error as exc:
        # CPython terminal setup failures must reach the DAS I/O recovery path.
        raise OSError(*exc.args) from exc
    finally:
        os.close(fd)
