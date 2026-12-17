# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""Dead zones and the stored settings."""
from __future__ import annotations

import json
import math

import pytest

from conftest import DictStore, submodule

pad = submodule("pad")
settings = submodule("settings")


def test_stick_dead_zone_reads_zero():
    assert pad.stick(0.1, 0.05, 0.15) == (0.0, 0.0)


def test_stick_full_push_is_full_speed_and_keeps_direction():
    x, y = pad.stick(0.0, 1.0, 0.15)
    assert x == 0.0 and y == pytest.approx(1.0)
    x, y = pad.stick(-1.0, 0.0, 0.15)
    assert x == pytest.approx(-1.0) and y == 0.0


def test_stick_starts_from_zero_at_the_dead_zone_edge():
    x, _ = pad.stick(0.16, 0.0, 0.15)
    assert 0.0 < x < 0.01


def test_stick_ignores_nan():
    assert pad.stick(math.nan, 0.5, 0.1) == (0.0, 0.0)


def test_trigger():
    assert pad.trigger(0.1, 0.15) == 0.0
    assert pad.trigger(1.0, 0.15) == pytest.approx(1.0)
    assert pad.trigger(math.inf, 0.15) == 0.0


def test_defaults_when_nothing_is_stored():
    s = settings.load(DictStore())
    assert s == settings.Settings()
    assert s.button_for("orbit") == "r1"
    assert s.button_for("next_scene") == "dpad_right"


def test_save_and_load_round_trip():
    store = DictStore()
    s = settings.Settings(walk_speed=3.0, invert_look_y=True)
    s = s.with_button("orbit", "l2")
    settings.save(store, s)
    assert settings.load(store) == s


def test_qsettings_strings_are_read():
    """QSettings on Linux gives back strings for bools and numbers."""
    p = settings.PREFIX
    store = DictStore({p + "enabled": "false", p + "walk_speed": "2.5",
                       p + "invert_orbit_y": "true"})
    s = settings.load(store)
    assert s.enabled is False
    assert s.walk_speed == 2.5
    assert s.invert_orbit_y is True


def test_bad_values_fall_back_or_clamp():
    p = settings.PREFIX
    store = DictStore({p + "walk_speed": "nan", p + "look_speed": 99999,
                       p + "dead_zone": "x", p + "buttons": "{not json"})
    s = settings.load(store)
    assert s.walk_speed == settings.Settings().walk_speed
    assert s.look_speed == settings.RANGES["look_speed"][1]
    assert s.dead_zone == settings.Settings().dead_zone
    assert s.buttons == settings.DEFAULT_BUTTONS


def test_stored_buttons_are_cleaned():
    p = settings.PREFIX
    raw = {"orbit": "r1", "run": "r1", "prev_scene": "warp_drive",
           "unknown_action": "cross"}
    s = settings.load(DictStore({p + "buttons": json.dumps(raw)}))
    assert s.button_for("orbit") == "r1"
    assert s.button_for("run") == ""            # r1 already taken
    assert s.button_for("prev_scene") == "dpad_left"   # default kept
    assert "unknown_action" not in s.buttons


def test_assigning_a_used_button_frees_it_elsewhere():
    s = settings.Settings().with_button("run", "r1")
    assert s.button_for("run") == "r1"
    assert s.button_for("orbit") == ""


def test_full_screen_defaults_to_share():
    assert settings.Settings().button_for("full_screen") == "share"


def test_settings_from_0_1_0_keep_their_buttons():
    """0.1.0 had no full_screen action: a button the user gave to another
    action stays there, and full screen then has none."""
    p = settings.PREFIX
    old = dict(settings.DEFAULT_BUTTONS)
    del old["full_screen"]
    old["run"] = "share"
    s = settings.load(DictStore({p + "buttons": json.dumps(old)}))
    assert s.button_for("run") == "share"
    assert s.button_for("full_screen") == ""
