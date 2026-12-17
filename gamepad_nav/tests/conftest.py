# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""Test helpers: load the plugin package by file path (as IngeTrazo does),
and find IngeTrazo itself for the tests that use its camera.

The plain-Python modules (pad, settings, backends' parsers) are tested
without IngeTrazo. Set ``INGETRAZO_ROOT`` to an IngeTrazo checkout to run
the others; they are skipped when IngeTrazo cannot be imported.
"""
from __future__ import annotations

import importlib
import importlib.util
import math
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PLUGIN_DIR = Path(__file__).resolve().parent.parent
TEST_PKG = "_gamepad_nav_test"

_root = os.environ.get("INGETRAZO_ROOT")
if _root and _root not in sys.path:
    sys.path.insert(0, _root)


def load_package():
    """The plugin package under a private name; its ``__init__`` imports
    nothing from IngeTrazo or Qt, so this works without them."""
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
        import core.camera  # noqa: F401
        import tools.walkthrough  # noqa: F401
    except ImportError:
        return False
    return True


needs_ingetrazo = pytest.mark.skipif(
    not ingetrazo_available(),
    reason="IngeTrazo not importable (set INGETRAZO_ROOT)")


class DictStore:
    """QSettings' value/setValue over a dict."""

    def __init__(self, data=None) -> None:
        self.data = dict(data or {})

    def value(self, key, default=None):
        return self.data.get(key, default)

    def setValue(self, key, value) -> None:
        self.data[key] = value


class GroundViewport:
    """A viewport stand-in over IngeTrazo's real camera: the model is the
    ground plane z = 0, plus an optional wall x = ``wall_x`` (facing -x)."""

    def __init__(self, wall_x=None) -> None:
        from core.camera import OrbitCamera
        self.camera = OrbitCamera()
        self.wall_x = wall_x
        self.updates = 0

    def height(self) -> int:
        return 700

    def width(self) -> int:
        return 1000

    def update(self) -> None:
        self.updates += 1

    def ray_distance(self, origin, direction, reach=None):
        hits = []
        if direction.z() < -1e-12 and origin.z() > 0:
            hits.append(-origin.z() / direction.z())
        if (self.wall_x is not None and direction.x() > 1e-12
                and origin.x() < self.wall_x):
            hits.append((self.wall_x - origin.x()) / direction.x())
        hits = [h for h in hits if math.isfinite(h)
                and (reach is None or h <= reach)]
        return min(hits) if hits else None
