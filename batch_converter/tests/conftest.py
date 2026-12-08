# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""Test helpers. The pure modules (scan, estimate, report, host) need
nothing; the conversion tests need IngeTrazo — set ``INGETRAZO_ROOT`` or
keep a checkout at ``../Sources/ingetrazo-<version>`` — and are skipped
without it.

Source files of every format are made with IngeTrazo's own exporters
(DXF with ezdxf), so no test depends on a user's files.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

#: The Plugin repository: the folder holding the batch_converter package.
APP_DIR = Path(__file__).resolve().parent.parent.parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from batch_converter import host  # noqa: E402

ROOT = host.find_checkout()
if ROOT is not None and str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _importable(name: str) -> bool:
    try:
        __import__(name)
    except ImportError:
        return False
    return True


needs_ingetrazo = pytest.mark.skipif(
    ROOT is None or not _importable("core.scene"),
    reason="IngeTrazo checkout not found (set INGETRAZO_ROOT)")
needs_ezdxf = pytest.mark.skipif(not _importable("ezdxf"),
                                 reason="ezdxf not installed")


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def settings(tmp_path, qapp):
    """A throw-away settings store."""
    from PySide6.QtCore import QSettings
    return QSettings(str(tmp_path / "settings.ini"), QSettings.IniFormat)


def box_scene():
    """A 2 × 1 × 0.5 m box painted red: six faces."""
    from PySide6.QtGui import QVector3D as V

    from core.materials import Material
    from core.scene import Scene
    scene = Scene()
    x, y, z = 2.0, 1.0, 0.5
    quads = [
        [V(0, 0, 0), V(0, y, 0), V(x, y, 0), V(x, 0, 0)],
        [V(0, 0, z), V(x, 0, z), V(x, y, z), V(0, y, z)],
        [V(0, 0, 0), V(x, 0, 0), V(x, 0, z), V(0, 0, z)],
        [V(0, y, 0), V(0, y, z), V(x, y, z), V(x, y, 0)],
        [V(0, 0, 0), V(0, 0, z), V(0, y, z), V(0, y, 0)],
        [V(x, 0, 0), V(x, y, 0), V(x, y, z), V(x, 0, z)],
    ]
    red = Material("Red", color=(1.0, 0.0, 0.0))
    scene.materials["Red"] = red
    for q in quads:
        scene.mesh.add_face(q).attrs.update(red.face_attrs())
    return scene


def write_source(fmt: str, path: Path) -> Path:
    """Write the box as a ``fmt`` file at ``path`` (IngeTrazo's exporters;
    DXF as 3D faces with ezdxf, in millimetres)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    scene = box_scene()
    if fmt == "obj":
        from formats.obj import save_obj
        save_obj(scene, path)
    elif fmt == "stl":
        from formats.stl import save_stl
        save_stl(scene, path, unit="mm")
    elif fmt == "dae":
        from formats.dae import save_dae
        save_dae(scene, path)
    elif fmt == "glb":
        from formats.gltf import save_glb
        save_glb(scene, path)
    elif fmt == "dxf":
        import ezdxf
        doc = ezdxf.new("R2010")
        doc.header["$INSUNITS"] = 4                 # millimetres
        msp = doc.modelspace()
        for f in scene.mesh.faces:
            pts = [(p.x() * 1000, p.y() * 1000, p.z() * 1000) for p in f.vertices]
            msp.add_3dface(pts)
        doc.saveas(path)
    else:
        raise ValueError(fmt)
    return path
