# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""Every format through IngeTrazo's importers, and the worker protocol."""
from __future__ import annotations

import json
import subprocess  # nosec B404 — runs this app's own worker in the test
import sys
from pathlib import Path

import pytest

from conftest import APP_DIR, ROOT, needs_ezdxf, needs_ingetrazo, write_source

pytestmark = needs_ingetrazo

CLEANING = APP_DIR


def _reload(path):
    from core.purge import iter_meshes
    from core.scene import Scene
    from formats.igz import load_into
    scene = Scene()
    load_into(scene, Path(path))
    meshes = list(iter_meshes(scene))
    return scene, sum(len(m.faces) for m in meshes)


def _bounds_size(scene):
    lo, hi = scene.bounds()
    return (hi.x() - lo.x(), hi.y() - lo.y(), hi.z() - lo.z())


@pytest.mark.parametrize("fmt,unit", [("obj", "m"), ("stl", "mm"),
                                      ("dae", "m"), ("glb", "m")])
def test_each_mesh_format_round_trips(fmt, unit, tmp_path, qapp):
    from batch_converter.convert import convert
    src = write_source(fmt, tmp_path / f"box.{fmt}")
    dst = tmp_path / "out" / "box.igz"
    stats = convert(src, dst, fmt, unit)
    assert dst.is_file() and stats["out_bytes"] == dst.stat().st_size
    scene, faces = _reload(dst)
    assert faces >= 6
    assert _bounds_size(scene) == pytest.approx((2.0, 1.0, 0.5), abs=1e-3)
    assert scene.camera_home is not None           # opens framed


@needs_ezdxf
def test_dxf_unit_is_measured_from_the_drawing(tmp_path, qapp):
    from batch_converter.convert import convert
    src = write_source("dxf", tmp_path / "box.dxf")   # drawn in millimetres
    dst = tmp_path / "box.igz"
    convert(src, dst, "dxf", unit="m")                # the fallback is unused
    scene, _faces = _reload(dst)
    size = _bounds_size(scene)
    assert max(size) == pytest.approx(2.0, abs=1e-3)


def test_wrong_unit_scales_obj(tmp_path, qapp):
    from batch_converter.convert import convert
    src = write_source("obj", tmp_path / "box.obj")
    convert(src, tmp_path / "box.igz", "obj", unit="cm")
    scene, _ = _reload(tmp_path / "box.igz")
    assert _bounds_size(scene)[0] == pytest.approx(0.02, abs=1e-5)


def test_a_broken_file_writes_nothing(tmp_path, qapp):
    from batch_converter.convert import convert
    bad = tmp_path / "bad.glb"
    bad.write_bytes(b"not a glb at all")
    with pytest.raises(Exception):
        convert(bad, tmp_path / "bad.igz", "glb")
    assert not (tmp_path / "bad.igz").exists()


def test_an_empty_file_is_no_geometry(tmp_path, qapp):
    from batch_converter.convert import NoGeometry, convert
    empty = tmp_path / "empty.obj"
    empty.write_text("# nothing\n")
    with pytest.raises(NoGeometry):
        convert(empty, tmp_path / "empty.igz", "obj")
    assert not (tmp_path / "empty.igz").exists()


@pytest.mark.skipif(not (CLEANING / "cleaning" / "__init__.py").is_file(),
                    reason="Cleaning extension not found")
def test_cleaning_runs_when_asked(tmp_path, qapp):
    from batch_converter.convert import convert
    # Two squares side by side, painted the same: the OBJ importer makes
    # them one face but leaves the two points of their shared side on its
    # outline; the Cleaning extension removes those split points.
    (tmp_path / "sq.mtl").write_text("newmtl A\nKd 1 0 0\nnewmtl B\nKd 1 0 0\n")
    src = tmp_path / "sq.obj"
    src.write_text("mtllib sq.mtl\nv 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\n"
                   "v 2 0 0\nv 2 1 0\nusemtl A\nf 1 2 3 4\nusemtl B\nf 2 5 6 3\n")
    plain = convert(src, tmp_path / "plain.igz", "obj", "m")
    cleaned = convert(src, tmp_path / "clean.igz", "obj", "m",
                      clean_with=CLEANING)
    assert plain["cleaned"] == 0
    assert cleaned["cleaned"] >= 2
    assert cleaned["faces"] == plain["faces"]
    assert cleaned["out_bytes"] < plain["out_bytes"]


def _worker(*lines, cleaning=None):
    args = [sys.executable, "-m", "batch_converter.worker", "--ingetrazo",
            str(ROOT)]
    if cleaning:
        args += ["--cleaning", str(cleaning)]
    run = subprocess.run(  # nosec B603 — fixed arguments, our own module
        args, input="".join(json.dumps(m) + "\n" for m in lines),
        capture_output=True, text=True, cwd=APP_DIR, timeout=300)
    return [json.loads(x) for x in run.stdout.splitlines() if x.strip()]


def test_worker_protocol(tmp_path):
    src = write_source("obj", tmp_path / "in" / "box.obj")
    answers = _worker(
        {"op": "hello"},
        {"op": "convert", "id": 0, "src": str(src),
         "dst": str(tmp_path / "out" / "box.igz"), "format": "obj", "unit": "m"},
        {"op": "convert", "id": 1, "src": str(tmp_path / "missing.obj"),
         "dst": str(tmp_path / "out" / "missing.igz"), "format": "obj"},
        {"op": "quit"})
    hello, ok, bad = answers
    assert hello["op"] == "hello" and hello["ingetrazo"]
    assert hello["formats"]["obj"] is None
    assert ok["ok"] and ok["id"] == 0 and ok["faces"] >= 6
    assert not bad["ok"] and bad["kind"] == "error" and "exist" in bad["error"]


# ---- the import options of IngeTrazo 0.6.4 ---------------------------------------

def _obj_box(path, size):
    """A box ``size`` units across, written by hand (no unit recorded)."""
    s = size
    path.write_text(
        f"v 0 0 0\nv {s} 0 0\nv {s} {s} 0\nv 0 {s} 0\n"
        f"v 0 0 {s}\nv {s} 0 {s}\nv {s} {s} {s}\nv 0 {s} {s}\n"
        "f 1 4 3 2\nf 5 6 7 8\nf 1 2 6 5\nf 2 3 7 6\nf 3 4 8 7\nf 4 1 5 8\n")
    return path


def test_obj_unit_is_guessed_from_its_size(tmp_path, qapp):
    from batch_converter.convert import convert
    big = _obj_box(tmp_path / "chair.obj", 300)       # 300 m is no chair: cm
    stats = convert(big, tmp_path / "chair.igz", "obj", "auto")
    assert stats["unit"] == "cm"
    scene, _ = _reload(tmp_path / "chair.igz")
    assert _bounds_size(scene)[0] == pytest.approx(3.0, abs=1e-4)
    small = _obj_box(tmp_path / "tower.obj", 115)     # ambiguous: metres
    assert convert(small, tmp_path / "tower.igz", "obj", "auto")["unit"] == "m"
    forced = convert(big, tmp_path / "forced.igz", "obj", "m")
    assert forced["unit"] == "m"


def _tilted_stl(path):
    """A 2 × 1 × 0.5 m box (in mm) turned 30° about Z, as 12 triangles:
    only its top and bottom lie on a principal plane."""
    import math
    c, s = math.cos(math.radians(30)), math.sin(math.radians(30))
    pts = [(x * c - y * s, x * s + y * c, z) for z in (0, 500)
           for (x, y) in ((0, 0), (2000, 0), (2000, 1000), (0, 1000))]
    lines = ["solid tilted"]
    for q in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5),
              (2, 3, 7, 6), (3, 0, 4, 7)):
        for tri in ((q[0], q[1], q[2]), (q[0], q[2], q[3])):
            lines += ["facet normal 0 0 0", "outer loop"]
            lines += [f"vertex {pts[i][0]} {pts[i][1]} {pts[i][2]}" for i in tri]
            lines += ["endloop", "endfacet"]
    path.write_text("\n".join(lines + ["endsolid tilted"]) + "\n")
    return path


def test_stl_simplification_is_the_batchs_choice(tmp_path, qapp):
    from batch_converter.convert import convert
    src = _tilted_stl(tmp_path / "tilted.stl")
    principal = convert(src, tmp_path / "p.igz", "stl", "mm")   # the default
    every = convert(src, tmp_path / "a.igz", "stl", "mm", simplify="all")
    assert every["faces"] == 6                     # every side merged
    assert principal["faces"] > every["faces"]     # the turned sides stay split


def _dxf(path, build):
    import ezdxf
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 6                        # metres
    build(doc.modelspace())
    doc.saveas(path)
    return path


@needs_ezdxf
def test_dxf_faces_from_outlines_only_when_asked(tmp_path, qapp):
    from batch_converter.convert import convert
    src = _dxf(tmp_path / "plan.dxf", lambda msp: msp.add_lwpolyline(
        [(0, 0), (4, 0), (4, 3), (0, 3)], close=True))
    lines = convert(src, tmp_path / "lines.igz", "dxf", "m")
    faces = convert(src, tmp_path / "faces.igz", "dxf", "m", faces=True)
    assert lines["faces"] == 0 and faces["faces"] == 1


@needs_ezdxf
def test_a_dxf_with_nothing_importable_is_no_geometry(tmp_path, qapp):
    from batch_converter.convert import NoGeometry, convert
    src = _dxf(tmp_path / "notes.dxf", lambda msp: msp.add_text("only a note"))
    with pytest.raises(NoGeometry):
        convert(src, tmp_path / "notes.igz", "dxf", "m")
    assert not (tmp_path / "notes.igz").exists()


def test_the_document_carries_a_picture(tmp_path, qapp):
    from PySide6.QtGui import QImage

    from batch_converter.convert import convert
    from formats.igz import read_thumbnail
    src = write_source("obj", tmp_path / "box.obj")
    stats = convert(src, tmp_path / "box.igz", "obj", "m")
    png = read_thumbnail(tmp_path / "box.igz")
    assert stats["picture"] and png and png.startswith(b"\x89PNG")
    image = QImage.fromData(png)
    assert not image.isNull() and image.width() == image.height() == 256
    convert(src, tmp_path / "bare.igz", "obj", "m", thumbnail=False)
    assert read_thumbnail(tmp_path / "bare.igz") is None


def test_worker_passes_the_options(tmp_path):
    src = _tilted_stl(tmp_path / "tilted.stl")
    answers = _worker(
        *({"op": "convert", "id": i, "src": str(src), "format": "stl",
           "dst": str(tmp_path / f"{mode}.igz"), "unit": "mm",
           "simplify": mode, "thumbnail": mode == "all"}
          for i, mode in enumerate(("principal", "all"))),
        {"op": "quit"})
    principal, every = answers
    assert principal["ok"] and every["ok"]
    assert principal["faces"] > every["faces"] == 6
    assert principal["picture"] is False and every["picture"] is True


def test_run_in_thread_returns_or_raises(qapp):
    from batch_converter.engine import run_in_thread
    seen = []
    assert run_in_thread(lambda p: p(0.5, "half") or 42,
                         lambda f, t: seen.append((f, t))) == 42
    assert seen == [(0.5, "half")]
    with pytest.raises(ZeroDivisionError):
        run_in_thread(lambda p: 1 / 0)
