# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""The user's choices: speeds, dead zone, inversions and which button does
what. Kept in IngeTrazo's own per-user settings store (``QSettings``) under
``plugins/gamepad_nav/``.

Plain Python except :func:`load` and :func:`save`, which take any object
with QSettings' ``value``/``setValue`` (tests pass a dict wrapper).
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field, fields, replace

from .pad import BUTTONS

PREFIX = "plugins/gamepad_nav/"

#: The actions a button can be assigned to, in the order the settings
#: dialog lists them, with their default buttons.
#: ``orbit`` is held; ``run`` is held; the others act on the press.
#: ``full_screen`` comes last so that, in settings saved by 0.1.0, a
#: button the user already gave to another action stays there.
ACTIONS = ("orbit", "run", "toggle_walls", "prev_scene", "next_scene",
           "settings", "full_screen")
DEFAULT_BUTTONS = {
    "orbit": "r1",
    "run": "l1",
    "toggle_walls": "l3",
    "prev_scene": "dpad_left",
    "next_scene": "dpad_right",
    "settings": "options",
    "full_screen": "share",
}

#: (minimum, maximum) of each number, for loading and for the dialog.
RANGES = {
    "walk_speed": (0.2, 20.0),       # m/s
    "look_speed": (10.0, 360.0),     # degrees per second at full stick
    "orbit_speed": (10.0, 360.0),    # degrees per second at full stick
    "zoom_speed": (0.1, 5.0),        # e-folds of distance per second
    "dead_zone": (0.0, 0.5),         # fraction of full travel
}


@dataclass
class Settings:
    enabled: bool = True
    walk_speed: float = 1.5
    look_speed: float = 90.0
    orbit_speed: float = 60.0
    zoom_speed: float = 1.0
    dead_zone: float = 0.15
    invert_look_y: bool = False
    invert_orbit_x: bool = False
    invert_orbit_y: bool = False
    #: action -> button name, or "" for none
    buttons: dict = field(default_factory=lambda: dict(DEFAULT_BUTTONS))

    def button_for(self, action: str) -> str:
        return self.buttons.get(action, "")

    def with_button(self, action: str, button: str) -> "Settings":
        """A copy where ``action`` uses ``button``; an action that had that
        button before loses it, so one press never does two things."""
        out = dict(self.buttons)
        if button:
            for other, b in out.items():
                if b == button and other != action:
                    out[other] = ""
        out[action] = button
        return replace(self, buttons=out)


def clean_buttons(raw) -> dict:
    """A button map read from storage: known actions and buttons only,
    missing actions at their defaults, no button used twice."""
    out = dict(DEFAULT_BUTTONS)
    if isinstance(raw, dict):
        for action in ACTIONS:
            b = raw.get(action)
            if isinstance(b, str) and (b in BUTTONS or b == ""):
                out[action] = b
    seen = set()
    for action in ACTIONS:
        if out[action] in seen:
            out[action] = ""
        elif out[action]:
            seen.add(out[action])
    return out


def _as_bool(v, default: bool) -> bool:
    if isinstance(v, bool):
        return v
    if isinstance(v, str):
        if v.lower() in ("true", "1", "yes"):
            return True
        if v.lower() in ("false", "0", "no"):
            return False
    if isinstance(v, (int, float)):
        return bool(v)
    return default


def _as_number(name: str, v, default: float) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return default
    lo, hi = RANGES[name]
    if not math.isfinite(x):
        return default
    return min(max(x, lo), hi)


def load(store) -> Settings:
    """Settings from ``store`` (QSettings-like); anything missing or out of
    range falls back to the default."""
    base = Settings()
    values = {}
    for f in fields(Settings):
        if f.name == "buttons":
            continue
        raw = store.value(PREFIX + f.name, None)
        default = getattr(base, f.name)
        if raw is None:
            values[f.name] = default
        elif isinstance(default, bool):
            values[f.name] = _as_bool(raw, default)
        else:
            values[f.name] = _as_number(f.name, raw, default)
    raw = store.value(PREFIX + "buttons", None)
    try:
        parsed = json.loads(raw) if isinstance(raw, str) else None
    except ValueError:
        parsed = None
    values["buttons"] = clean_buttons(parsed)
    return Settings(**values)


def save(store, s: Settings) -> None:
    for f in fields(Settings):
        if f.name == "buttons":
            store.setValue(PREFIX + "buttons", json.dumps(s.buttons))
        else:
            store.setValue(PREFIX + f.name, getattr(s, f.name))


def qsettings():
    """IngeTrazo's per-user settings store."""
    from PySide6.QtCore import QSettings
    return QSettings()
