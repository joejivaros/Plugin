# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""The sticks on IngeTrazo's real camera, over a ground plane."""
from __future__ import annotations

import math

import pytest

from conftest import GroundViewport, needs_ingetrazo, submodule

pytestmark = needs_ingetrazo

DT = 0.05


@pytest.fixture
def nav():
    return submodule("navigation")


@pytest.fixture
def pad():
    return submodule("pad")


@pytest.fixture
def s():
    return submodule("settings").Settings()


def standing(eye=(0.0, 0.0, 1.68), look=(0.0, 1.0, 0.0)):
    """A viewport with the eye at ``eye`` looking along ``look``."""
    from PySide6.QtGui import QVector3D
    vp = GroundViewport()
    vp.camera.look_from(QVector3D(*eye), QVector3D(*look))
    return vp


def _xyz(v):
    return (v.x(), v.y(), v.z())


def test_left_stick_up_walks_forward_at_eye_height(nav, pad, s):
    vp = standing()
    n = nav.Navigator()
    for _ in range(20):
        n.step(vp, pad.PadState(ly=1.0), s, DT)
    eye = vp.camera.eye()
    assert eye.y() == pytest.approx(s.walk_speed * 20 * DT, rel=1e-3)
    assert eye.x() == pytest.approx(0.0, abs=1e-4)
    assert eye.z() == pytest.approx(1.68, abs=1e-3)


def test_left_stick_right_strafes_without_turning(nav, pad, s):
    vp = standing()
    before = _xyz(vp.camera.forward())
    nav.Navigator().step(vp, pad.PadState(lx=1.0), s, DT)
    assert vp.camera.eye().x() > 0.05
    assert _xyz(vp.camera.forward()) == pytest.approx(before, abs=1e-5)


def test_run_button_walks_faster(nav, pad, s):
    vp = standing()
    nav.Navigator().step(vp, pad.PadState(ly=1.0, buttons=frozenset({"l1"})),
                         s, DT)
    assert vp.camera.eye().y() == pytest.approx(
        s.walk_speed * nav.RUN_FACTOR * DT, rel=1e-3)


def test_wall_stops_the_walk_unless_through_walls(nav, pad, s):
    from PySide6.QtGui import QVector3D
    vp = GroundViewport(wall_x=0.3)
    vp.camera.look_from(QVector3D(0, 0, 1.68), QVector3D(1, 0, 0))
    n = nav.Navigator()
    n.step(vp, pad.PadState(ly=1.0), s, DT)
    assert vp.camera.eye().x() == pytest.approx(0.0, abs=1e-5)
    n.through_walls = True
    n.step(vp, pad.PadState(ly=1.0), s, DT)
    assert vp.camera.eye().x() > 0.05


def test_triggers_fly_up_and_down(nav, pad, s):
    vp = standing()
    n = nav.Navigator()
    n.step(vp, pad.PadState(r2=1.0), s, DT)
    assert vp.camera.eye().z() > 1.68 + 0.05


def test_right_stick_looks_right_and_up(nav, pad, s):
    vp = standing()
    eye = _xyz(vp.camera.eye())
    nav.Navigator().step(vp, pad.PadState(rx=1.0, ry=1.0), s, DT)
    f = vp.camera.forward()
    assert f.x() > 0.01                  # turned right (east of north)
    assert f.z() > 0.01                  # and up
    assert _xyz(vp.camera.eye()) == pytest.approx(eye, abs=1e-4)


def test_invert_look_y(nav, pad, s):
    vp = standing()
    s.invert_look_y = True
    nav.Navigator().step(vp, pad.PadState(ry=1.0), s, DT)
    assert vp.camera.forward().z() < -0.01


def _looking_down_at_ground():
    """Eye at (0, -10, 10) looking at the origin, which the ground ray
    hits: the pivot."""
    return standing(eye=(0.0, -10.0, 10.0), look=(0.0, 10.0, -10.0))


R1 = frozenset({"r1"})


def test_pivot_is_the_model_point_at_the_centre(nav, pad, s):
    vp = _looking_down_at_ground()
    n = nav.Navigator()
    n.step(vp, pad.PadState(buttons=R1), s, DT)
    assert _xyz(n.pivot) == pytest.approx((0.0, 0.0, 0.0), abs=1e-3)
    n.step(vp, pad.PadState(), s, DT)
    assert n.pivot is None               # released


def test_pivot_falls_back_to_the_target_in_the_sky(nav, pad, s):
    vp = standing(look=(0.0, 1.0, 0.5))  # looking up: no ground hit
    n = nav.Navigator()
    n.step(vp, pad.PadState(buttons=R1), s, DT)
    assert _xyz(n.pivot) == pytest.approx(_xyz(vp.camera.target), abs=1e-4)


def _aims_at(cam, p):
    to = (p - cam.eye()).normalized()
    from PySide6.QtGui import QVector3D
    return QVector3D.dotProduct(to, cam.forward()) > 0.9999


def test_mode_a_orbits_round_the_pivot_on_both_axes(nav, pad, s):
    vp = _looking_down_at_ground()
    n = nav.Navigator()
    n.step(vp, pad.PadState(buttons=R1), s, DT)
    pivot = n.pivot
    start = vp.camera.eye()
    dist = (start - pivot).length()
    for _ in range(5):
        n.step(vp, pad.PadState(rx=1.0, buttons=R1), s, DT)
    cam = vp.camera
    assert (cam.eye() - pivot).length() == pytest.approx(dist, rel=1e-4)
    assert _aims_at(cam, pivot)
    assert cam.eye().x() > 0.1           # stick right: I went right (east)
    z = cam.eye().z()
    for _ in range(5):
        n.step(vp, pad.PadState(ry=1.0, buttons=R1), s, DT)
    assert cam.eye().z() > z + 0.1       # stick up: I went up
    assert (cam.eye() - pivot).length() == pytest.approx(dist, rel=1e-4)


def test_mode_a_triggers_come_closer(nav, pad, s):
    vp = _looking_down_at_ground()
    n = nav.Navigator()
    n.step(vp, pad.PadState(buttons=R1), s, DT)
    dist = (vp.camera.eye() - n.pivot).length()
    n.step(vp, pad.PadState(r2=1.0, buttons=R1), s, DT)
    assert (vp.camera.eye() - n.pivot).length() < dist
    assert _aims_at(vp.camera, n.pivot)


def test_mode_b_circles_at_the_same_height(nav, pad, s):
    vp = _looking_down_at_ground()
    n = nav.Navigator()
    n.step(vp, pad.PadState(buttons=R1), s, DT)
    for _ in range(10):
        n.step(vp, pad.PadState(lx=1.0, buttons=R1), s, DT)
    cam = vp.camera
    eye = cam.eye()
    assert eye.z() == pytest.approx(10.0, abs=1e-3)
    assert math.hypot(eye.x(), eye.y()) == pytest.approx(10.0, rel=1e-4)
    assert eye.x() > 0.1                 # stick right: I went right
    assert _aims_at(cam, n.pivot)


def test_mode_b_up_comes_closer_at_the_same_height(nav, pad, s):
    vp = _looking_down_at_ground()
    n = nav.Navigator()
    n.step(vp, pad.PadState(buttons=R1), s, DT)
    n.step(vp, pad.PadState(ly=1.0, buttons=R1), s, DT)
    eye = vp.camera.eye()
    assert eye.z() == pytest.approx(10.0, abs=1e-3)
    assert math.hypot(eye.x(), eye.y()) < 10.0
    assert _aims_at(vp.camera, n.pivot)


def test_orbit_respects_a_locked_camera(nav, pad, s):
    vp = _looking_down_at_ground()
    vp.camera.set_lock_parts({"orbit", "zoom"})
    n = nav.Navigator()
    before = _xyz(vp.camera.eye())
    for state in (pad.PadState(buttons=R1),
                  pad.PadState(lx=1.0, rx=1.0, r2=1.0, buttons=R1)):
        n.step(vp, state, s, DT)
    assert _xyz(vp.camera.eye()) == pytest.approx(before, abs=1e-5)


def test_orbit_button_can_be_remapped(nav, pad, s):
    vp = _looking_down_at_ground()
    s = s.with_button("orbit", "triangle")
    n = nav.Navigator()
    n.step(vp, pad.PadState(buttons=R1), s, DT)
    assert n.pivot is None
    n.step(vp, pad.PadState(buttons=frozenset({"triangle"})), s, DT)
    assert n.pivot is not None
