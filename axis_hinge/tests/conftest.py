# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""Test helpers: load the plugin package by file path (as IngeTrazo does),
find IngeTrazo itself, and build doors and drawers.

Set ``INGETRAZO_ROOT`` to an IngeTrazo 0.6.6 checkout; the tests that need
it are skipped when it cannot be imported.
"""
from __future__ import annotations

import importlib
import importlib.util
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PLUGIN_DIR = Path(__file__).resolve().parent.parent
TEST_PKG = "_axis_hinge_test"

_root = os.environ.get("INGETRAZO_ROOT")
if _root and _root not in sys.path:
    sys.path.insert(0, _root)


def load_package():
    if TEST_PKG in sys.modules:
        return sys.modules[TEST_PKG]
    spec = importlib.util.spec_from_file_location(
        TEST_PKG, PLUGIN_DIR / "__init__.py",
        submodule_search_locations=[str(PLUGIN_DIR)])
    pkg = importlib.util.module_from_spec(spec)
    sys.modules[TEST_PKG] = pkg
    spec.loader.exec_module(pkg)
    return pkg


def submodule(name: str):
    load_package()
    return importlib.import_module(f"{TEST_PKG}.{name}")


def ingetrazo_available() -> bool:
    try:
        import core.hinges  # noqa: F401
        import core.history  # noqa: F401
    except ImportError:
        return False
    return True


needs_ingetrazo = pytest.mark.skipif(
    not ingetrazo_available(),
    reason="IngeTrazo 0.6.6 not importable (set INGETRAZO_ROOT)")

_FACES = ((0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
          (4, 5, 6, 7), (3, 2, 1, 0))


def add_box(mesh, lo, hi) -> None:
    from PySide6.QtGui import QVector3D as V
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    p = [V(x, y, z) for z in (z0, z1)
         for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    for f in _FACES:
        mesh.add_face([p[i] for i in f])


def door_with_handle():
    """A door leaf 0.9 × 0.04 × 2.1 m from the origin, its front face at
    y = 0, and a handle sticking out 6 cm in front of it near x = 0.8."""
    from core.group import Group
    g = Group(name="Door")
    add_box(g.mesh, (0.0, 0.0, 0.0), (0.9, 0.04, 2.1))
    add_box(g.mesh, (0.75, -0.06, 1.0), (0.85, 0.0, 1.03))
    return g


def document(*groups):
    from core.history import History
    from core.scene import Scene
    s = Scene()
    s.groups.extend(groups)
    return s, History(s)


def set_axes(history, group, origin, red, green):
    """Change Axes as the three clicks do: origin, red, green."""
    from PySide6.QtGui import QMatrix4x4, QVector3D as V, QVector4D
    from core.history import ChangeAxesCommand
    o, x, y = V(*origin), V(*red).normalized(), V(*green).normalized()
    z = V.crossProduct(x, y)
    m = QMatrix4x4()
    for col, v in enumerate((x, y, z)):
        m.setColumn(col, QVector4D(v.x(), v.y(), v.z(), 0.0))
    m.setColumn(3, QVector4D(o.x(), o.y(), o.z(), 1.0))
    assert history.execute(ChangeAxesCommand(group, m))
