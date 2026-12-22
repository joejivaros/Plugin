# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""A hinge on the object's own axes, made with IngeTrazo's hinge code.

The pivot of a turn is the origin of the object's axes and its axis one of
red, green or blue; a slide runs along one of them. The user places the
axes first with IngeTrazo's Change Axes (right-click ▸ Change Axes: the
first click is the new origin), so the pivot can be anywhere: on the door
leaf's edge, not on the plane of its handle.

Everything else is IngeTrazo's: the record (``core.hinges.make_hinge``), the
undo step (``set_hinge_command``), opening and closing (``toggle_command``,
``views.swing.Swing``) and the Hinge menu's «How far it opens…» and «Open
to the other side», which work on this hinge as on any other.
"""
from __future__ import annotations

import math

#: The three axes, as the host colours them.
AXES = ("red", "green", "blue")
KINDS = ("turn", "slide")
#: How far a turn opens unless changed (IngeTrazo's door default).
TURN_DEGREES = 90.0
#: How far a slide travels: this part of the object's length along it.
SLIDE_PART = 0.8


class HingeError(ValueError):
    """Why no hinge could be made for a piece (an English message, shown
    translated)."""


def own_axes(group):
    """``(origin, (red, green, blue))`` of the piece's own axes in the world
    (unit, square to each other), or None when it has none of its own and
    so uses the model's."""
    from core.group import frame_axes, group_frame
    frame = group_frame(group)
    if frame is None:
        return None
    origin, x, y, z = frame_axes(frame)
    return origin, (x, y, z)


def length_along(group, direction) -> float:
    """How long the piece is along the unit ``direction``: the spread of
    its points (handles included), in metres."""
    import numpy as np
    from core.group import placement_points
    pts = placement_points(group)
    if pts is None or len(pts) < 2:
        return 0.0
    d = np.array([direction.x(), direction.y(), direction.z()])
    along = np.asarray(pts, dtype=np.float64) @ d
    return float(along.max() - along.min())


def hinge_record(group, kind: str, axis: str) -> dict:
    """The hinge record that turns the piece about, or slides it along, its
    own ``axis`` (one of :data:`AXES`). Raises :class:`HingeError`."""
    from core.hinges import make_hinge
    if kind not in KINDS or axis not in AXES:
        raise ValueError((kind, axis))
    got = own_axes(group)
    if got is None:
        raise HingeError(
            "This object has no axes of its own. Place them first: "
            "right-click ▸ Change Axes, and click the pivot first.")
    origin, frame = got
    direction = frame[AXES.index(axis)]
    if kind == "turn":
        amount = TURN_DEGREES
    else:
        amount = SLIDE_PART * length_along(group, direction)
        if not math.isfinite(amount) or amount < 1e-6:
            raise HingeError("This object has no length along that axis.")
    try:
        return make_hinge(group, kind, (origin.x(), origin.y(), origin.z()),
                          (direction.x(), direction.y(), direction.z()),
                          amount)
    except ValueError as exc:            # flat axes: the host says why
        raise HingeError("The object's axes are flat.") from exc


def can_take_hinge(group) -> bool:
    """A group or component that is not locked and does not stand open (an
    open piece has no closed position to measure from: the Hinge menu says
    the same)."""
    from core.hinges import hinge_of
    if not (hasattr(group, "mesh") and hasattr(group, "ext")):
        return False
    if getattr(group, "locked", False) or getattr(group, "billboard", False):
        return False
    h = hinge_of(group)
    return h is None or not h["open"]


class Giver:
    """Gives hinges in the view in front, one undo step each time, and
    shows what a single piece will do by opening it once (as the Hinge
    menu's presets do)."""

    def __init__(self, app) -> None:
        self.app = app
        self.swing = None

    def _run(self, command) -> bool:
        vp = self.app.viewport
        if command is None or not vp.history.execute(command):
            return False
        vp.notify_scene_changed()
        vp.update()
        return True

    def give(self, groups, kind: str, axis: str) -> list[str]:
        """Give each piece the hinge; the English messages of the pieces
        that could not take it (each listed once)."""
        from core.hinges import set_hinge_command
        out, problems = [], []
        for g in groups:
            try:
                out.append((g, hinge_record(g, kind, axis)))
            except HingeError as exc:
                if str(exc) not in problems:
                    problems.append(str(exc))
        if out and self._run(set_hinge_command(out)) and len(out) == 1:
            self.show(out[0][0])
        return problems

    def show(self, group) -> None:
        """Open the piece once, animated where the view can."""
        from core.hinges import toggle_command
        if self.swing is not None and not self.swing.over:
            self.swing.finish()

        def commit(gs):
            self._run(toggle_command(gs))
        vp = self.app.viewport
        try:
            from views.swing import Swing
        except ImportError:
            Swing = None
        if Swing is not None and getattr(vp, "_gl", None) is not None:
            self.swing = Swing(vp, group, commit)
        else:
            commit([group])
