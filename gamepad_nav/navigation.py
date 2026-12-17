# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""What the sticks do to the camera, one tick at a time.

* **Walk** (left stick): forward/back and sideways at eye height, the way
  IngeTrazo's First Person tool walks: walls stop you, stairs are climbed,
  the eye keeps its height above the floor (the Walk tool's own helpers,
  ``tools.walkthrough``). The triggers fly: R2 up, L2 down. Run and
  "through walls" are buttons.
* **Look** (right stick): the head turns, the eye stays put, as Look Around.
* **Orbit** (orbit button held): about the model point at the centre of the
  view when the button went down (the camera's target when the centre
  shows only sky).

  - Mode A, right stick: round the pivot on both axes (over the top and
    round the sides); the triggers come closer (R2) and back off (L2).
  - Mode B, left stick: round the pivot on the horizontal plane, at the
    same height; up/down comes closer and backs off.

Stick right/up moves YOU right/up round the pivot (the model seems to turn
the other way); the settings invert either axis.

Only the camera changes; the model is never touched.
"""
from __future__ import annotations

import math

from PySide6.QtGui import QVector3D

from .pad import PadState, stick, trigger
from .settings import Settings

_UP = QVector3D(0.0, 0.0, 1.0)
RUN_FACTOR = 3.0
MIN_DISTANCE = 0.05          # metres: the closest an orbit comes to its pivot


def _walk_helpers():
    """IngeTrazo's walking rules (internals of ``tools.walkthrough``), or
    None on a host without them: then the walk is a free flight."""
    try:
        from tools import walkthrough as w
        return (w.eye_height, w._blocked, w._follow_floor,
                w.WalkTool.CLEARANCE, w.WalkTool.KNEE, w.WalkTool.STEP_UP)
    except (ImportError, AttributeError):
        return None


def level_heading(camera) -> QVector3D:
    f = camera.forward()
    h = QVector3D(f.x(), f.y(), 0.0)
    return h.normalized() if h.length() > 1e-6 else QVector3D(0.0, 1.0, 0.0)


def find_pivot(viewport) -> QVector3D:
    """The model point at the centre of the view: the first visible face
    along the line of sight, or the camera's target when there is none."""
    cam = viewport.camera
    dist = getattr(viewport, "ray_distance", None)
    if dist is not None:
        eye, f = cam.eye(), cam.forward()
        try:
            t = dist(eye, f)
        except Exception:  # noqa: BLE001 — a failed pick must not stop orbit
            t = None
        if t is not None and math.isfinite(t) and t > 1e-6:
            return eye + f * t
    return QVector3D(cam.target)


def _locked(camera, part: str) -> bool:
    check = getattr(camera, "part_locked", None)
    return bool(check(part)) if callable(check) else False


class Navigator:
    """Turns controller readings into camera moves. Holds what lasts
    between ticks: the orbit pivot and the "through walls" switch."""

    def __init__(self) -> None:
        self.pivot: QVector3D | None = None
        self.through_walls = False
        self._walk = _walk_helpers()

    @property
    def orbiting(self) -> bool:
        return self.pivot is not None

    def step(self, viewport, pad: PadState, s: Settings, dt: float) -> bool:
        """One tick of ``dt`` seconds; whether the camera moved."""
        dt = min(max(dt, 0.0), 0.1)       # a stall must not become a jump
        lx, ly = stick(pad.lx, pad.ly, s.dead_zone)
        rx, ry = stick(pad.rx, pad.ry, s.dead_zone)
        lift = trigger(pad.r2, s.dead_zone) - trigger(pad.l2, s.dead_zone)
        orbit_button = s.button_for("orbit")
        if orbit_button and pad.pressed(orbit_button):
            if self.pivot is None:
                self.pivot = find_pivot(viewport)
            moved = self.orbit_free(viewport, rx, ry, s, dt)
            moved |= self.orbit_level(viewport, lx, ly, s, dt)
            moved |= self.zoom(viewport, lift, s, dt)
            return moved
        self.pivot = None
        run_button = s.button_for("run")
        running = bool(run_button) and pad.pressed(run_button)
        moved = self.look(viewport, rx, ry, s, dt)
        moved |= self.walk(viewport, ly, lx, lift, s, dt, running)
        return moved

    # ---- First person --------------------------------------------------------
    def look(self, viewport, x: float, y: float, s: Settings,
             dt: float) -> bool:
        if not (x or y):
            return False
        if s.invert_look_y:
            y = -y
        rate = s.look_speed * dt
        viewport.camera.turn(x * rate, y * rate)
        return True

    def walk(self, viewport, fwd: float, side: float, up: float,
             s: Settings, dt: float, running: bool = False) -> bool:
        if not (fwd or side or up):
            return False
        cam = viewport.camera
        forward = level_heading(cam)
        right = QVector3D.crossProduct(forward, _UP).normalized()
        speed = s.walk_speed * (RUN_FACTOR if running else 1.0)
        delta = (forward * fwd + right * side + _UP * up) * (speed * dt)
        if delta.lengthSquared() < 1e-18:
            return False
        helpers = None if self.through_walls else self._walk
        if helpers is not None:
            eye_height, blocked, follow_floor, clearance, knee, step_up = \
                helpers
            h = eye_height()
            if blocked(viewport, cam.eye(), delta, h, clearance, knee):
                return False
            cam.move_eye(delta)
            if not up:                    # flying leaves the floor alone
                follow_floor(viewport, h, step_up)
            return True
        cam.move_eye(delta)
        return True

    # ---- Orbit ---------------------------------------------------------------
    def orbit_free(self, viewport, x: float, y: float, s: Settings,
                   dt: float) -> bool:
        """Mode A: round the pivot, over and round, horizon kept level."""
        if not (x or y) or self.pivot is None:
            return False
        if s.invert_orbit_x:
            x = -x
        if s.invert_orbit_y:
            y = -y
        h = max(1, viewport.height())
        # orbit_about reads pixels, at pi / height radians each; a drag to
        # the right swings the MODEL right, so "you go right" is minus.
        px = math.radians(s.orbit_speed * dt) * h / math.pi
        viewport.camera.orbit_about(QVector3D(self.pivot), -x * px, y * px, h)
        return True

    def orbit_level(self, viewport, x: float, y: float, s: Settings,
                    dt: float) -> bool:
        """Mode B: round the pivot at the same height (x), closer or
        farther (y), still looking at the pivot."""
        if not (x or y) or self.pivot is None:
            return False
        cam = viewport.camera
        if _locked(cam, "orbit"):
            return False
        if s.invert_orbit_x:
            x = -x
        p = self.pivot
        eye = cam.eye()
        ox, oy = eye.x() - p.x(), eye.y() - p.y()
        r = math.hypot(ox, oy)
        if r < 1e-6:
            return False                  # right above the pivot: no circle
        angle = math.radians(s.orbit_speed * dt) * x   # anticlockwise = right
        new_r = max(r * math.exp(-s.zoom_speed * y * dt), MIN_DISTANCE)
        c, sn = math.cos(angle), math.sin(angle)
        k = new_r / r
        nx, ny = (ox * c - oy * sn) * k, (ox * sn + oy * c) * k
        new_eye = QVector3D(p.x() + nx, p.y() + ny, eye.z())
        cam.look_from(new_eye, p - new_eye)
        return True

    def zoom(self, viewport, amount: float, s: Settings, dt: float) -> bool:
        """Closer to the pivot (amount > 0) or farther, along the sight
        line, never nearer than MIN_DISTANCE."""
        if not amount or self.pivot is None:
            return False
        cam = viewport.camera
        if _locked(cam, "zoom"):
            return False
        eye = cam.eye()
        to_pivot = self.pivot - eye
        dist = to_pivot.length()
        if dist < 1e-9:
            return False
        new = max(dist * math.exp(-s.zoom_speed * amount * dt), MIN_DISTANCE)
        if abs(new - dist) < 1e-12:
            return False
        cam.move_eye(to_pivot / dist * (dist - new))
        return True
