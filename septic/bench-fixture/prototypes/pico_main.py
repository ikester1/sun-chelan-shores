"""USB serial control for a Raspberry Pi Pico in the DAS bench fixture."""

import select
import sys
import time

from machine import Pin


COMMAND_TIMEOUT_MS = 2000
ARM_GPIO = 12


def switch_off(arm, channels):
    """Disable the booster and clear all switched outputs."""
    arm.off()
    for channel in channels:
        channel.off()


def command(line, arm, channels, deadline):
    """Apply one command and return the updated arm deadline."""
    fields = line.split()
    if fields == ["OFF"]:
        switch_off(arm, channels)
        print("OK OFF")
        return None
    if fields == ["ARM"] and deadline is None:
        switch_off(arm, channels)
        deadline = time.ticks_add(time.ticks_ms(), COMMAND_TIMEOUT_MS)
        arm.on()
        print("OK ARM")
        return deadline
    if fields == ["KEEP"] and deadline is not None:
        deadline = time.ticks_add(time.ticks_ms(), COMMAND_TIMEOUT_MS)
        print("OK KEEP")
        return deadline
    if len(fields) == 3 and fields[0] == "SET" and deadline is not None:
        index, state = fields[1:]
        if index and all("0" <= digit <= "9" for digit in index) and state in ("0", "1"):
            index = int(index)
        else:
            index = len(channels)
        if index < len(channels):
            deadline = time.ticks_add(time.ticks_ms(), COMMAND_TIMEOUT_MS)
            channels[index].value(int(state))
            print(f"OK SET {index} {state}")
            return deadline
    print("ERR COMMAND")
    return deadline


def run():
    """Read one byte at a time so partial USB commands cannot hold outputs on."""
    arm = Pin(ARM_GPIO, Pin.OUT, value=0)
    channels = [Pin(number, Pin.OUT, value=0) for number in range(12)]
    poller = select.poll()
    poller.register(sys.stdin, select.POLLIN)
    deadline = None
    line = ""
    discarding = False
    try:
        while True:
            events = poller.poll(20)
            if deadline is not None and time.ticks_diff(time.ticks_ms(), deadline) >= 0:
                switch_off(arm, channels)
                deadline = None
                discarding = bool(line)
                line = ""
            if not events:
                continue
            char = sys.stdin.read(1) if events[0][1] & select.POLLIN else ""
            if not char:
                switch_off(arm, channels)
                deadline = None
                line = ""
                discarding = False
                time.sleep_ms(20)
                continue
            if char == "\n":
                if not discarding:
                    deadline = command(line, arm, channels, deadline)
                line = ""
                discarding = False
            elif char != "\r" and not discarding:
                line += char
                if len(line) > 32:
                    switch_off(arm, channels)
                    deadline = None
                    line = ""
                    discarding = True
    finally:
        switch_off(arm, channels)


if __name__ == "__main__":
    run()
