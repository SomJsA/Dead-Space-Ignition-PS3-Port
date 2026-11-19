"""Hold a ViGEm virtual Xbox pad open and replay commands from a text file."""

from __future__ import annotations

import sys
import time
from pathlib import Path

import vgamepad as vg


BUTTONS = {
    "start": vg.XUSB_BUTTON.XUSB_GAMEPAD_START,
    "back": vg.XUSB_BUTTON.XUSB_GAMEPAD_BACK,
    "select": vg.XUSB_BUTTON.XUSB_GAMEPAD_BACK,
    "a": vg.XUSB_BUTTON.XUSB_GAMEPAD_A,
    "b": vg.XUSB_BUTTON.XUSB_GAMEPAD_B,
    "x": vg.XUSB_BUTTON.XUSB_GAMEPAD_X,
    "y": vg.XUSB_BUTTON.XUSB_GAMEPAD_Y,
    "cross": vg.XUSB_BUTTON.XUSB_GAMEPAD_A,
    "circle": vg.XUSB_BUTTON.XUSB_GAMEPAD_B,
    "square": vg.XUSB_BUTTON.XUSB_GAMEPAD_X,
    "triangle": vg.XUSB_BUTTON.XUSB_GAMEPAD_Y,
    "up": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_UP,
    "down": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_DOWN,
    "left": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_LEFT,
    "right": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_RIGHT,
    "lb": vg.XUSB_BUTTON.XUSB_GAMEPAD_LEFT_SHOULDER,
    "rb": vg.XUSB_BUTTON.XUSB_GAMEPAD_RIGHT_SHOULDER,
    "l1": vg.XUSB_BUTTON.XUSB_GAMEPAD_LEFT_SHOULDER,
    "r1": vg.XUSB_BUTTON.XUSB_GAMEPAD_RIGHT_SHOULDER,
    "l3": vg.XUSB_BUTTON.XUSB_GAMEPAD_LEFT_THUMB,
    "r3": vg.XUSB_BUTTON.XUSB_GAMEPAD_RIGHT_THUMB,
}


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: virtual_pad.py <command-file>")
        return 2

    command_file = Path(sys.argv[1])
    pad = vg.VX360Gamepad()
    held: set[str] = set()
    idle_since = time.monotonic()

    try:
        while True:
            if command_file.exists():
                command = command_file.read_text(encoding="utf-8").strip().lower()
                command_file.write_text("", encoding="utf-8")
            else:
                command = ""

            if command == "quit":
                break

            if command.startswith("press "):
                name = command[6:].strip()
                button = BUTTONS.get(name)
                if button is not None:
                    pad.press_button(button=button)
                    pad.update()
                    time.sleep(0.25)
                    pad.release_button(button=button)
                    pad.update()
                idle_since = time.monotonic()
            elif command.startswith("hold "):
                name = command[5:].strip()
                button = BUTTONS.get(name)
                if button is not None and name not in held:
                    pad.press_button(button=button)
                    pad.update()
                    held.add(name)
                idle_since = time.monotonic()
            elif command.startswith("release "):
                name = command[8:].strip()
                button = BUTTONS.get(name)
                if button is not None and name in held:
                    pad.release_button(button=button)
                    pad.update()
                    held.remove(name)
                idle_since = time.monotonic()

            if time.monotonic() - idle_since > 1800:
                break
            time.sleep(0.05)
    finally:
        pad.reset()
        pad.update()
        time.sleep(0.2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
