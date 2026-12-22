# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""Hinges on the object's axes, with IngeTrazo's own hinge code."""
from __future__ import annotations

import numpy as np
import pytest

from conftest import (add_box, document, door_with_handle, needs_ingetrazo,
                      set_axes, submodule)

pytestmark = needs_ingetrazo

EYE = (0.45, -5.0, 1.6)                  # in front of the door, looking north


@pytest.fixture
def ops():
    return submodule("ops")


def _points(g):
    from core.group import placement_points
    return np.asarray(placement_points(g))


def _give(ops, history, group, kind, axis):
    from core.hinges import set_hinge_command
    record = ops.hinge_record(group, kind, axis)
    assert history.execute(set_hinge_command([(group, record)]))


def _open(history, group):
    from core.hinges import toggle_command
    assert history.execute(toggle_command([group]))


def test_the_preset_puts_the_hinge_on_the_handle_plane():
    """The problem this plugin is for, as IngeTrazo 0.6.6 has it."""
    from core.hinges import guess_hinge
    record = guess_hinge(door_with_handle(), "door_left", EYE)
    assert record["point"][1] == pytest.approx(-0.06, abs=1e-6)


def test_the_door_turns_about_the_leaf_edge_at_the_axes_origin(ops):
    from core.hinges import world_hinge
    g = door_with_handle()
    _s, h = document(g)
    set_axes(h, g, (0.0, 0.0, 0.0), (1, 0, 0), (0, 1, 0))
    _give(ops, h, g, "turn", "blue")
    kind, point, axis, amount, is_open = world_hinge(g)
    assert kind == "turn" and amount == pytest.approx(90.0)
    assert (point.x(), point.y(), point.z()) == pytest.approx((0, 0, 0))
    assert (axis.x(), axis.y(), axis.z()) == pytest.approx((0, 0, 1))
    _open(h, g)
    pts = _points(g)
    # The leaf's hinge edge (x = 0, y = 0, all heights) has not moved …
    edge = pts[(np.abs(pts[:, 0]) < 1e-6) & (np.abs(pts[:, 1]) < 1e-6)]
    assert len(edge) >= 2
    # … and the far edge swung a quarter turn round it: now along y.
    assert np.ptp(pts[:, 0]) < 0.2 and np.ptp(pts[:, 1]) > 0.85


def test_one_undo_shuts_it_and_one_more_takes_the_hinge_away(ops):
    from core.hinges import hinge_of
    g = door_with_handle()
    _s, h = document(g)
    set_axes(h, g, (0.0, 0.0, 0.0), (1, 0, 0), (0, 1, 0))
    before = _points(g)
    _give(ops, h, g, "turn", "blue")
    _open(h, g)
    h.undo()
    assert np.allclose(_points(g), before, atol=1e-5)
    h.undo()
    assert hinge_of(g) is None


def test_a_drawer_slides_four_fifths_of_its_length(ops):
    from core.group import Group
    from core.hinges import world_hinge
    g = Group(name="Drawer")
    add_box(g.mesh, (0.0, 0.0, 0.0), (0.5, 0.6, 0.15))      # 0.6 deep
    add_box(g.mesh, (0.2, -0.03, 0.06), (0.3, 0.0, 0.08))   # its handle
    _s, h = document(g)
    # Red pointing out of the front (towards -y), where it opens.
    set_axes(h, g, (0.0, 0.0, 0.0), (0, -1, 0), (1, 0, 0))
    _give(ops, h, g, "slide", "red")
    kind, _p, axis, amount, _o = world_hinge(g)
    assert kind == "slide"
    assert amount == pytest.approx(0.8 * 0.63, rel=1e-6)    # handle included
    assert axis.y() == pytest.approx(-1.0)
    y_before = _points(g)[:, 1].min()
    _open(h, g)
    assert _points(g)[:, 1].min() == pytest.approx(y_before - amount)


def test_a_component_instance_takes_its_own_axes(ops):
    """An instance's axes are its placement: no Change Axes needed."""
    from PySide6.QtGui import QMatrix4x4
    from core.hinges import world_hinge
    g = door_with_handle()
    m = QMatrix4x4()
    m.translate(3.0, 1.0, 0.0)
    m.rotate(90.0, 0, 0, 1)
    g.xform = m
    _s, h = document(g)
    _give(ops, h, g, "turn", "blue")
    _kind, point, axis, _a, _o = world_hinge(g)
    assert (point.x(), point.y(), point.z()) == pytest.approx((3, 1, 0),
                                                             abs=1e-5)
    assert axis.z() == pytest.approx(1.0)


def test_no_axes_of_its_own_is_refused_with_a_reason(ops):
    with pytest.raises(ops.HingeError, match="Change Axes"):
        ops.hinge_record(door_with_handle(), "turn", "blue")


def test_an_open_or_locked_piece_takes_no_new_hinge(ops):
    g = door_with_handle()
    _s, h = document(g)
    set_axes(h, g, (0.0, 0.0, 0.0), (1, 0, 0), (0, 1, 0))
    assert ops.can_take_hinge(g)
    _give(ops, h, g, "turn", "blue")
    _open(h, g)
    assert not ops.can_take_hinge(g)
    other = door_with_handle()
    other.locked = True
    assert not ops.can_take_hinge(other)


def test_the_host_menu_flips_and_resizes_this_hinge(ops):
    """«Open to the other side» and «How far it opens…» change ``amount``;
    the record is the host's own, so they apply."""
    from core.hinges import hinge_of, set_hinge_command, world_hinge
    g = door_with_handle()
    _s, h = document(g)
    set_axes(h, g, (0.0, 0.0, 0.0), (1, 0, 0), (0, 1, 0))
    _give(ops, h, g, "turn", "blue")
    flipped = {**hinge_of(g), "amount": -45.0}
    assert h.execute(set_hinge_command([(g, flipped)]))
    assert world_hinge(g)[3] == pytest.approx(-45.0)


def test_giver_gives_one_undo_step_and_reports_problems(ops):
    from core.hinges import hinge_of

    class Viewport:
        def __init__(self, history):
            self.history = history
            self.notified = 0

        def notify_scene_changed(self):
            self.notified += 1

        def update(self):
            pass

    class App:
        pass

    good, bad = door_with_handle(), door_with_handle()
    _s, h = document(good, bad)
    set_axes(h, good, (0.0, 0.0, 0.0), (1, 0, 0), (0, 1, 0))
    app = App()
    app.viewport = Viewport(h)
    steps = len(h.undo_stack)
    problems = ops.Giver(app).give([good, bad], "turn", "blue")
    assert hinge_of(good) is not None and hinge_of(bad) is None
    assert len(problems) == 1 and "Change Axes" in problems[0]
    # The hinge is one step; as with the Hinge menu's presets, a single
    # piece then opens once to show what it does (a second step).
    assert len(h.undo_stack) == steps + 2
    assert hinge_of(good)["open"] is True
