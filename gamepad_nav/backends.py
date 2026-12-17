# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""Reading the controller on each platform, with no driver bundled.

* **Windows — XInput.** The system's ``xinput1_4.dll`` (or an older
  XInput), through ``ctypes``. A PS4 controller appears there when
  DS4Windows emulates an Xbox 360 controller (its default); an Xbox
  controller appears there by itself.
* **Linux — joystick device.** ``/dev/input/js*``, read as a file with no
  library: the kernel drives a PS4 controller itself (``hid-playstation``
  or ``hid-sony``), over USB or Bluetooth. The Flatpak build of IngeTrazo
  needs ``flatpak override --user --device=input com.ingetrazo.IngeTrazo``
  (``--device=all`` before Flatpak 1.15.6) once, or ``/dev/input`` does
  not exist inside its sandbox.
* **macOS — HID.** The ``hid`` module IngeTrazo's macOS build ships for
  3D mice reads a DualShock 4 directly.

Each backend has ``open() -> bool``, ``read() -> PadState | None`` (None:
the controller went away) and ``close()``. The ``from_*`` functions turn
raw numbers into a :class:`PadState` and are pure, so tests cover them.
"""
from __future__ import annotations

import logging
import os
import struct
import sys

from .pad import PadState

log = logging.getLogger("ingetrazo.plugins")


def _axis(v: int) -> float:
    """A signed 16-bit axis to -1..1."""
    return max(-1.0, min(1.0, v / 32767.0))


# ---- Windows: XInput ---------------------------------------------------------

XINPUT_BITS = {
    0x0001: "dpad_up", 0x0002: "dpad_down", 0x0004: "dpad_left",
    0x0008: "dpad_right", 0x0010: "options", 0x0020: "share",
    0x0040: "l3", 0x0080: "r3", 0x0100: "l1", 0x0200: "r1",
    0x0400: "ps", 0x1000: "cross", 0x2000: "circle", 0x4000: "square",
    0x8000: "triangle",
}
_ERROR_DEVICE_NOT_CONNECTED = 1167


def from_xinput(buttons: int, lt: int, rt: int, lx: int, ly: int,
                rx: int, ry: int) -> PadState:
    """An ``XINPUT_GAMEPAD`` to a PadState (XInput's thumb Y is already
    up-positive; the triggers run 0..255)."""
    held = {name for bit, name in XINPUT_BITS.items() if buttons & bit}
    l2, r2 = lt / 255.0, rt / 255.0
    if l2 > 0.5:
        held.add("l2")
    if r2 > 0.5:
        held.add("r2")
    return PadState(_axis(lx), _axis(ly), _axis(rx), _axis(ry), l2, r2,
                    frozenset(held))


class XInputBackend:
    name = "XInput"

    def __init__(self) -> None:
        self._get = None
        self._state = None
        self._index = -1
        self.device_name = ""

    def _load(self) -> bool:
        import ctypes

        class Gamepad(ctypes.Structure):
            _fields_ = [("wButtons", ctypes.c_ushort),
                        ("bLeftTrigger", ctypes.c_ubyte),
                        ("bRightTrigger", ctypes.c_ubyte),
                        ("sThumbLX", ctypes.c_short),
                        ("sThumbLY", ctypes.c_short),
                        ("sThumbRX", ctypes.c_short),
                        ("sThumbRY", ctypes.c_short)]

        class State(ctypes.Structure):
            _fields_ = [("dwPacketNumber", ctypes.c_ulong),
                        ("Gamepad", Gamepad)]

        for dll in ("xinput1_4", "xinput1_3", "xinput9_1_0"):
            try:
                lib = ctypes.WinDLL(dll)
            except OSError:
                continue
            # Ordinal 100 is XInputGetStateEx, which also reports the
            # Guide (PS) button; xinput9_1_0 lacks it.
            try:
                get = lib[100]
            except (AttributeError, OSError):
                get = lib.XInputGetState
            get.argtypes = [ctypes.c_ulong, ctypes.POINTER(State)]
            get.restype = ctypes.c_ulong
            self._get = get
            self._state = State()
            self.device_name = f"XInput ({dll})"
            return True
        return False

    def _poll(self, index: int) -> bool:
        import ctypes
        return self._get(index, ctypes.byref(self._state)) == 0

    def open(self) -> bool:
        if self._get is None and not self._load():
            return False
        for index in range(4):
            if self._poll(index):
                self._index = index
                return True
        return False

    def read(self):
        if self._index < 0 or not self._poll(self._index):
            self._index = -1
            return None
        g = self._state.Gamepad
        return from_xinput(g.wButtons, g.bLeftTrigger, g.bRightTrigger,
                           g.sThumbLX, g.sThumbLY, g.sThumbRX, g.sThumbRY)

    def close(self) -> None:
        self._index = -1


# ---- Linux: /dev/input/js* -------------------------------------------------

_JS_EVENT = struct.Struct("=IhBB")      # time (ms), value, type, number
_JS_BUTTON, _JS_AXIS, _JS_INIT = 0x01, 0x02, 0x80

#: Button numbers of the kernel's PlayStation drivers (hid-playstation,
#: hid-sony since Linux 4.10) and of xpad (Xbox-type controllers).
JS_BUTTONS_PLAYSTATION = ("cross", "circle", "triangle", "square", "l1",
                          "r1", "l2", "r2", "share", "options", "ps", "l3",
                          "r3")
JS_BUTTONS_XBOX = ("cross", "circle", "square", "triangle", "l1", "r1",
                   "share", "options", "ps", "l3", "r3")
#: Both lay the axes out the same: LX LY L2 RX RY R2 hatX hatY, sticks
#: down-positive, triggers -32767 (released) .. 32767.


def js_layout(device_name: str) -> tuple:
    n = device_name.lower()
    if any(k in n for k in ("sony", "playstation", "wireless controller",
                            "dualshock", "dualsense")):
        return JS_BUTTONS_PLAYSTATION
    return JS_BUTTONS_XBOX


def from_js(axes: dict, buttons: dict, layout: tuple) -> PadState:
    """Joystick-device axes and buttons (by number) to a PadState."""
    def a(i):
        return _axis(axes.get(i, 0))

    def trig(i):
        # Before the first move the kernel reports nothing for a trigger:
        # treat a missing one as released, not half pressed.
        return 0.0 if i not in axes else (a(i) + 1.0) / 2.0

    held = {layout[i] for i, down in buttons.items()
            if down and 0 <= i < len(layout)}
    hat_x, hat_y = axes.get(6, 0), axes.get(7, 0)
    if hat_x < -16384:
        held.add("dpad_left")
    elif hat_x > 16384:
        held.add("dpad_right")
    if hat_y < -16384:
        held.add("dpad_up")
    elif hat_y > 16384:
        held.add("dpad_down")
    l2, r2 = trig(2), trig(5)
    if l2 > 0.5:
        held.add("l2")
    if r2 > 0.5:
        held.add("r2")
    return PadState(a(0), -a(1), a(3), -a(4), l2, r2, frozenset(held))


def in_flatpak() -> bool:
    """Running inside a Flatpak sandbox."""
    return os.path.exists("/.flatpak-info")


def js_device_name(index: int) -> str:
    try:
        with open(f"/sys/class/input/js{index}/device/name",
                  encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return ""


class LinuxJoystickBackend:
    name = "Linux joystick"

    def __init__(self) -> None:
        self._fd = -1
        self._axes: dict = {}
        self._buttons: dict = {}
        self._layout = JS_BUTTONS_XBOX
        self.device_name = ""
        #: Why nothing opened: ``"permission"`` when a device exists but
        #: is not readable, ``"flatpak"`` when the Flatpak sandbox hides
        #: ``/dev/input`` altogether.
        self.problem = ""

    def open(self) -> bool:
        self.problem = ""
        for index in range(16):
            path = f"/dev/input/js{index}"
            name = js_device_name(index)
            # The motion sensors and touchpad of a PS4/PS5 controller are
            # separate input devices; only the gamepad itself is wanted.
            if any(k in name for k in ("Motion Sensors", "Touchpad")):
                continue
            try:
                fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
            except FileNotFoundError:
                continue
            except PermissionError:
                self.problem = "permission"
                continue
            except OSError:
                continue
            self._fd = fd
            self._axes.clear()
            self._buttons.clear()
            self._layout = js_layout(name)
            self.device_name = name or path
            return True
        if not self.problem and in_flatpak() \
                and not os.path.isdir("/dev/input"):
            self.problem = "flatpak"
        return False

    def read(self):
        if self._fd < 0:
            return None
        while True:
            try:
                data = os.read(self._fd, _JS_EVENT.size * 64)
            except BlockingIOError:
                break
            except OSError:              # unplugged (ENODEV)
                self.close()
                return None
            if not data:
                break
            for off in range(0, len(data) - _JS_EVENT.size + 1,
                             _JS_EVENT.size):
                _t, value, kind, number = _JS_EVENT.unpack_from(data, off)
                kind &= ~_JS_INIT
                if kind == _JS_AXIS:
                    self._axes[number] = value
                elif kind == _JS_BUTTON:
                    self._buttons[number] = bool(value)
        return from_js(self._axes, self._buttons, self._layout)

    def close(self) -> None:
        if self._fd >= 0:
            try:
                os.close(self._fd)
            except OSError:
                pass
        self._fd = -1


# ---- macOS: DualShock 4 over HID -------------------------------------------

DS4_VENDOR = 0x054C
DS4_PRODUCTS = (0x05C4, 0x09CC, 0x0BA0)     # v1, v2, USB wireless adaptor
_DS4_HAT = {0: {"dpad_up"}, 1: {"dpad_up", "dpad_right"}, 2: {"dpad_right"},
            3: {"dpad_down", "dpad_right"}, 4: {"dpad_down"},
            5: {"dpad_down", "dpad_left"}, 6: {"dpad_left"},
            7: {"dpad_up", "dpad_left"}}
_DS4_B1 = {0x10: "square", 0x20: "cross", 0x40: "circle", 0x80: "triangle"}
_DS4_B2 = {0x01: "l1", 0x02: "r1", 0x04: "l2", 0x08: "r2", 0x10: "share",
           0x20: "options", 0x40: "l3", 0x80: "r3"}


def from_ds4_report(report) -> PadState | None:
    """A DualShock 4 input report (with its report ID first) to a
    PadState, or None for a report that is not an input state.

    Report 0x01 (USB, and Bluetooth before the full mode) has the sticks
    at bytes 1..4; report 0x11 (Bluetooth full mode) has them two bytes
    later. Stick bytes run 0..255 with 128 centred and Y down."""
    if not report:
        return None
    if report[0] == 0x01 and len(report) >= 10:
        o = 1
    elif report[0] == 0x11 and len(report) >= 12:
        o = 3
    else:
        return None

    def byte_axis(b):
        return max(-1.0, min(1.0, (b - 128) / 127.0))

    b1, b2, b3 = report[o + 4], report[o + 5], report[o + 6]
    held = set(_DS4_HAT.get(b1 & 0x0F, ()))
    held |= {n for bit, n in _DS4_B1.items() if b1 & bit}
    held |= {n for bit, n in _DS4_B2.items() if b2 & bit}
    if b3 & 0x01:
        held.add("ps")
    return PadState(byte_axis(report[o]), -byte_axis(report[o + 1]),
                    byte_axis(report[o + 2]), -byte_axis(report[o + 3]),
                    report[o + 7] / 255.0, report[o + 8] / 255.0,
                    frozenset(held))


class MacHidBackend:
    name = "HID"

    def __init__(self) -> None:
        self._dev = None
        self._last = PadState()
        self.device_name = ""

    def open(self) -> bool:
        try:
            import hid
        except ImportError:
            return False
        for info in hid.enumerate(DS4_VENDOR, 0):
            if info.get("product_id") not in DS4_PRODUCTS:
                continue
            dev = hid.device()
            try:
                dev.open_path(info["path"])
                dev.set_nonblocking(True)
            except (OSError, IOError, ValueError):
                dev.close()
                continue
            self._dev = dev
            self._last = PadState()
            self.device_name = info.get("product_string") or "DualShock 4"
            return True
        return False

    def read(self):
        if self._dev is None:
            return None
        try:
            for _ in range(64):
                data = self._dev.read(78)
                if not data:
                    break
                state = from_ds4_report(data)
                if state is not None:
                    self._last = state
        except (OSError, IOError, ValueError):
            self.close()
            return None
        return self._last

    def close(self) -> None:
        if self._dev is not None:
            dev, self._dev = self._dev, None
            try:
                dev.close()
            except (OSError, IOError, ValueError):
                pass


def platform_backend():
    """The backend for this platform, or None where there is none."""
    if sys.platform == "win32":
        return XInputBackend()
    if sys.platform.startswith("linux"):
        return LinuxJoystickBackend()
    if sys.platform == "darwin":
        return MacHidBackend()
    return None
