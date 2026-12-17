# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""The loop: button presses, focus, disconnects — with a fake controller
and a fake window."""
from __future__ import annotations

import pytest

from conftest import DictStore, GroundViewport, needs_ingetrazo, submodule

pytestmark = needs_ingetrazo


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


class FakeBackend:
    def __init__(self, states):
        self.states = list(states)
        self.device_name = "Fake pad"
        self.opened = 0

    problem = ""

    def open(self):
        self.opened += 1
        return bool(self.states)

    def read(self):
        return self.states.pop(0) if self.states else None

    def close(self):
        pass


class FakeWindow:
    def __init__(self):
        self.active = True
        self.steps = []

    def isActiveWindow(self):
        return self.active

    def step_scene(self, step):
        self.steps.append(step)


class FakeScene:
    saved_views = ["a", "b"]


class FakeApp:
    def __init__(self):
        self.window = FakeWindow()
        self.viewport = GroundViewport()
        self.scene = FakeScene()


@pytest.fixture
def make(qapp, monkeypatch):
    settings = submodule("settings")
    store = DictStore()
    monkeypatch.setattr(settings, "qsettings", lambda: store)
    controller_mod = submodule("controller")
    clock = {"t": 0.0}

    class FakeTime:
        @staticmethod
        def perf_counter():
            clock["t"] += 0.02            # each tick 20 ms after the last
            return clock["t"]
    monkeypatch.setattr(controller_mod, "time", FakeTime)

    def build(states):
        app = FakeApp()
        c = controller_mod.Controller(app)
        c.backend = FakeBackend(states)
        c.flash = lambda text: None
        return c, app
    return build


def _run(c, ticks):
    for _ in range(ticks):
        c._tick_inner()


def test_dpad_steps_scenes_on_press_only(make):
    pad = submodule("pad")
    right = pad.PadState(buttons=frozenset({"dpad_right"}))
    left = pad.PadState(buttons=frozenset({"dpad_left"}))
    c, app = make([right, right, pad.PadState(), left])
    _run(c, 4)
    assert app.window.steps == [1, -1]


def test_toggle_walls(make):
    pad = submodule("pad")
    c, _app = make([pad.PadState(buttons=frozenset({"l3"})), pad.PadState()])
    _run(c, 2)
    assert c.navigator.through_walls is True


def test_nothing_happens_while_another_program_is_active(make):
    pad = submodule("pad")
    c, app = make([pad.PadState(buttons=frozenset({"dpad_right"})),
                   pad.PadState(ly=1.0), pad.PadState(ly=1.0)])
    app.window.active = False
    eye = app.viewport.camera.eye()
    _run(c, 3)
    assert app.window.steps == []
    assert (app.viewport.camera.eye() - eye).length() < 1e-9


def test_sticks_move_the_camera_and_repaint(make):
    pad = submodule("pad")
    c, app = make([pad.PadState(rx=1.0)] * 3)
    f = app.viewport.camera.forward()
    _run(c, 3)
    assert (app.viewport.camera.forward() - f).length() > 1e-4
    assert app.viewport.updates >= 1


def test_unplugging_is_noticed_and_searched_again(make):
    pad = submodule("pad")
    c, _app = make([pad.PadState()])
    _run(c, 1)
    assert c.connected
    _run(c, 1)                            # read() gives None: gone
    assert not c.connected
    _run(c, 1)
    assert c.backend.opened == 2          # looked for it again


def test_switching_off_saves_and_stops(make):
    c, _app = make([])
    c.set_enabled(False)
    assert c.settings.enabled is False
    settings = submodule("settings")
    assert settings.load(settings.qsettings()).enabled is False


def test_full_screen_button_calls_back(make, qapp):
    pad = submodule("pad")
    c, _app = make([pad.PadState(buttons=frozenset({"share"}))])
    calls = []
    c.on_full_screen = lambda: calls.append(1)
    _run(c, 1)
    qapp.processEvents()                  # it runs after the tick
    assert calls == [1]


def test_unreachable_controller_is_told_once(make):
    c, _app = make([])
    c.backend.problem = "flatpak"
    told = []
    c.flash = lambda text, ms=3000: told.append(text)
    _run(c, 3)
    assert len(told) == 1
    assert "flatpak override" in told[0]
