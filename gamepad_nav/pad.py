# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""What one controller reports at one instant, in one vocabulary.

Every backend (XInput, Linux joystick device, macOS HID) turns its own
numbers into a :class:`PadState`: sticks from -1 to 1 with **up and right
positive**, triggers from 0 to 1, and the buttons held as names. The names
are the PlayStation ones; an Xbox-type controller's A, B, X, Y are cross,
circle, square and triangle, LB/RB are L1/R1, Back is share and Start is
options.

Plain Python: no Qt, no IngeTrazo.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

#: The logical buttons, in the order the settings dialog lists them.
BUTTONS = (
    "cross", "circle", "square", "triangle",
    "l1", "r1", "l2", "r2", "l3", "r3",
    "share", "options", "ps",
    "dpad_up", "dpad_down", "dpad_left", "dpad_right",
)


@dataclass
class PadState:
    """One reading of the controller."""
    lx: float = 0.0
    ly: float = 0.0
    rx: float = 0.0
    ry: float = 0.0
    l2: float = 0.0
    r2: float = 0.0
    buttons: frozenset = field(default_factory=frozenset)

    def pressed(self, name: str) -> bool:
        return name in self.buttons


def clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else hi if v > hi else v


def stick(x: float, y: float, dead_zone: float,
          exponent: float = 1.5) -> tuple[float, float]:
    """A stick reading with a round dead zone and a response curve.

    Inside ``dead_zone`` (0..0.9 of full travel) it reads (0, 0); beyond,
    the magnitude is rescaled to start at 0 at the dead zone's edge and
    reach 1 at full travel, then raised to ``exponent``: small pushes give
    fine control, a full push full speed. The direction is kept."""
    if not (math.isfinite(x) and math.isfinite(y)):
        return 0.0, 0.0
    dz = clamp(dead_zone, 0.0, 0.9)
    mag = math.hypot(x, y)
    if mag <= dz or mag < 1e-9:
        return 0.0, 0.0
    scaled = clamp((mag - dz) / (1.0 - dz), 0.0, 1.0) ** exponent
    return x / mag * scaled, y / mag * scaled


def trigger(v: float, dead_zone: float) -> float:
    """A trigger reading, 0 inside its dead zone, rescaled to 0..1."""
    if not math.isfinite(v):
        return 0.0
    dz = clamp(dead_zone, 0.0, 0.9)
    return 0.0 if v <= dz else clamp((v - dz) / (1.0 - dz), 0.0, 1.0)
