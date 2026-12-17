# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""Raw controller data to PadState, per platform."""
from __future__ import annotations

import pytest

from conftest import submodule

b = submodule("backends")


def test_xinput_buttons_sticks_and_triggers():
    s = b.from_xinput(0x0200 | 0x1000 | 0x0008, 0, 255,
                      32767, -32768, 0, 16384)
    assert s.buttons == {"r1", "cross", "dpad_right", "r2"}
    assert s.lx == pytest.approx(1.0)
    assert s.ly == pytest.approx(-1.0)          # XInput Y is up-positive
    assert s.ry == pytest.approx(0.5, abs=1e-3)
    assert s.l2 == 0.0 and s.r2 == 1.0


def test_xinput_guide_is_ps():
    assert b.from_xinput(0x0400, 0, 0, 0, 0, 0, 0).buttons == {"ps"}


def test_js_playstation_layout():
    layout = b.js_layout("Sony Interactive Entertainment Wireless "
                         "Controller")
    s = b.from_js({0: 0, 1: -32767, 2: 32767, 3: 32767, 4: 0, 5: -32767,
                   6: -32767, 7: 0},
                  {5: True, 2: True, 11: True}, layout)
    assert s.ly == pytest.approx(1.0)           # stick pushed up
    assert s.rx == pytest.approx(1.0)
    assert s.l2 == pytest.approx(1.0) and s.r2 == pytest.approx(0.0)
    assert s.buttons == {"r1", "triangle", "l3", "dpad_left", "l2"}


def test_js_xbox_layout():
    layout = b.js_layout("Microsoft X-Box 360 pad")
    s = b.from_js({}, {2: True, 7: True}, layout)
    assert s.buttons == {"square", "options"}


def test_js_triggers_unknown_until_moved_read_released():
    s = b.from_js({}, {}, b.JS_BUTTONS_PLAYSTATION)
    assert s.l2 == 0.0 and s.r2 == 0.0


def test_ds4_usb_report():
    report = bytes([0x01, 255, 0, 128, 128,
                    0x08 | 0x20,        # hat neutral + cross
                    0x02 | 0x40,        # R1 + L3
                    0x01,               # PS
                    0, 255]) + bytes(54)
    s = b.from_ds4_report(report)
    assert s.lx == pytest.approx(1.0)
    assert s.ly == pytest.approx(1.0)           # byte 0 = pushed up
    assert s.buttons == {"cross", "r1", "l3", "ps"}
    assert s.r2 == 1.0 and s.l2 == 0.0


def test_ds4_bluetooth_full_report_and_hat():
    report = bytes([0x11, 0xC0, 0x00, 128, 128, 128, 128,
                    0x06, 0x00, 0x00, 0, 0]) + bytes(66)
    s = b.from_ds4_report(report)
    assert s.buttons == {"dpad_left"}
    assert s.lx == pytest.approx(0.0, abs=0.01)


def test_ds4_other_reports_are_ignored():
    assert b.from_ds4_report(bytes([0x05, 0, 0])) is None
    assert b.from_ds4_report(b"") is None


def test_flatpak_sandbox_without_dev_input_is_reported(monkeypatch):
    monkeypatch.setattr(b, "in_flatpak", lambda: True)
    real_isdir = b.os.path.isdir
    monkeypatch.setattr(b.os.path, "isdir",
                        lambda p: False if p == "/dev/input"
                        else real_isdir(p))

    def missing(path, flags):
        raise FileNotFoundError(path)
    monkeypatch.setattr(b.os, "open", missing)
    be = b.LinuxJoystickBackend()
    assert be.open() is False
    assert be.problem == "flatpak"


def test_no_sandbox_problem_outside_flatpak(monkeypatch):
    monkeypatch.setattr(b, "in_flatpak", lambda: False)

    def missing(path, flags):
        raise FileNotFoundError(path)
    monkeypatch.setattr(b.os, "open", missing)
    be = b.LinuxJoystickBackend()
    assert be.open() is False
    assert be.problem == ""
