# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""One file in, one ``.igz`` out, with IngeTrazo's own importers.

Each format goes through the same calls IngeTrazo's File ▸ Import makes
(``views/main_window.py``), with the answers its import dialogs preselect
unless the batch says otherwise: an OBJ's unit guessed from its size, STL
"merge coplanar triangles on XY, XZ and YZ planes", a DXF/DWG in the unit
measured from the drawing and without faces made from outlines. The
document is saved with a camera that frames the model, so it opens showing
it, and with a picture of the model, as IngeTrazo's Save stores one.

Runs where IngeTrazo is importable: in the stand-alone app's worker
process, or inside IngeTrazo when it runs as an extension.

``progress(fraction, text)`` is passed to the importers, as IngeTrazo's
own progress dialog is. ``offload(job)`` runs ``job(progress)``, a parse
that touches no scene (the .skp and .stl readers, the two IngeTrazo itself
runs on a worker thread), and returns its result; the extension runs it on
a thread, the worker process calls it directly.
"""
from __future__ import annotations

import importlib
import importlib.util
import logging
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

from .sources import BY_KEY, GUESS, SIMPLIFY_MODES, UNITS

log = logging.getLogger("ingetrazo.plugins")

#: Side of the picture saved in each document, in pixels (IngeTrazo's own
#: is 512; file managers ask for up to 256).
THUMBNAIL_SIZE = 256
#: Faces drawn in that picture, at most: a bigger model is thinned evenly.
THUMBNAIL_FACES = 40_000


class ConversionError(Exception):
    """A file that could not be converted; the message says why."""


class NoGeometry(ConversionError):
    """The file holds nothing to convert (a template, an empty drawing)."""


@dataclass
class Options:
    """The import dialogs' answers, for the whole batch."""
    unit: str = "m"                      # a UNITS key, or GUESS (OBJ)
    simplify: str = "principal"          # STL
    faces: bool = False                  # DXF, DWG: faces from outlines


@dataclass
class _Context:
    progress: object
    offload: object


def _direct(progress):
    def run(job):
        return job(progress)
    return run


def _unit_of_scale(scale) -> str | None:
    for key, value in UNITS.items():
        if scale and abs(value - float(scale)) < 1e-12:
            return key
    return None


# ---- importers ------------------------------------------------------------------
# Each adds the file to ``scene`` and returns ``{"offset", "unit"}``: the
# survey offset the importer moved the model by (None when it did not) and
# the unit it was read in (None when the file records its own).

#: IngeTrazo's own advice when its .skp reader refuses a file.
SKP_UNREADABLE = ("IngeTrazo's .skp reader cannot read this file; open it in "
                  "SketchUp and export it as COLLADA (.dae) or OBJ, then "
                  "convert that file")


def _load_skp(scene, src: Path, opt: Options, ctx: _Context) -> dict:
    from formats import skp as skp_format
    if not skp_format.can_handle(src):
        raise ConversionError(SKP_UNREADABLE)
    try:
        payload = ctx.offload(lambda p: skp_format.parse_skp(src, progress=p))
    except skp_format.NeedsConverter as exc:
        raise ConversionError(SKP_UNREADABLE) from exc
    if payload.get("empty"):
        raise NoGeometry("the file has no geometry")
    skp_format.apply_payload(scene, payload, progress=ctx.progress)
    return {"offset": None, "unit": None}


def _load_dae(scene, src: Path, opt: Options, ctx: _Context) -> dict:
    from formats import dae
    return {"offset": dae.load_dae(scene, src, progress=ctx.progress),
            "unit": None}


def _load_glb(scene, src: Path, opt: Options, ctx: _Context) -> dict:
    from formats import glb
    return {"offset": glb.load_glb(scene, src, progress=ctx.progress),
            "unit": None}


def _load_obj(scene, src: Path, opt: Options, ctx: _Context) -> dict:
    from formats import obj
    unit = opt.unit
    if unit == GUESS:
        unit = obj.suggest_unit(src)
        if unit not in UNITS:
            unit = "m"
    offset = obj.load_obj(scene, src, progress=ctx.progress,
                          scale=UNITS[unit])
    return {"offset": offset, "unit": unit}


def _load_stl(scene, src: Path, opt: Options, ctx: _Context) -> dict:
    from formats import stl
    unit = opt.unit if opt.unit in UNITS else "mm"
    mode = opt.simplify if opt.simplify in SIMPLIFY_MODES else "principal"
    report: dict = {}
    target = ctx.offload(lambda p: stl.parse_stl(
        src, progress=p, scale=UNITS[unit], simplify_mode=mode,
        report=report))
    stl.add_stl_mesh(scene, src, target)
    return {"offset": report.get("offset"), "unit": unit}


def _load_dxf(scene, src: Path, opt: Options, ctx: _Context,
              name: str | None = None) -> dict:
    from formats.dxf_in import (NothingToImport, load_dxf, open_document,
                                suggest_unit_scale)
    doc = open_document(src)
    suggested, _code = suggest_unit_scale(doc)
    fallback = opt.unit if opt.unit in UNITS else "mm"
    scale = suggested if suggested else UNITS[fallback]
    try:
        stats = load_dxf(scene, src, progress=ctx.progress, scale=scale,
                         doc=doc, name=name or src.stem,
                         make_faces=bool(opt.faces))
    except NothingToImport as exc:
        raise NoGeometry(str(exc)) from exc
    return {"offset": (stats or {}).get("offset"),
            "unit": _unit_of_scale(scale) or f"{scale:g} m"}


def _dwg_to_dxf(src: Path) -> Path:
    """The DWG converted to a temporary DXF. Through ``DwgConverter`` (a
    QProcess under a local event loop: the window keeps painting) when
    the host has it, else the blocking ``dwg_to_dxf``."""
    from formats import dwg_bridge
    converter_class = getattr(dwg_bridge, "DwgConverter", None)
    if converter_class is None:
        return dwg_bridge.dwg_to_dxf(src)
    converter = converter_class()
    try:
        return converter.convert(src)
    finally:
        converter.deleteLater()


def _load_dwg(scene, src: Path, opt: Options, ctx: _Context) -> dict:
    from formats.dwg_bridge import DwgBridgeError, discard_temp_dxf
    try:
        dxf = _dwg_to_dxf(src)
    except DwgBridgeError as exc:
        raise ConversionError(str(exc)) from exc
    try:
        return _load_dxf(scene, dxf, opt, ctx, name=src.stem)
    finally:
        discard_temp_dxf(dxf)


LOADERS = {"skp": _load_skp, "dae": _load_dae, "glb": _load_glb,
           "obj": _load_obj, "stl": _load_stl, "dxf": _load_dxf,
           "dwg": _load_dwg}


# ---- after the import -------------------------------------------------------------

def _has_geometry(scene) -> bool:
    mesh = scene.loose_mesh
    if mesh.faces or mesh.edges:
        return True
    return bool(scene.groups)


def frame_camera(scene) -> None:
    """Store a camera that frames the model (IngeTrazo's default view,
    backed off to the model's size), as Save stores the one on screen."""
    from core.camera import OrbitCamera
    lo, hi = scene.bounds()
    if lo is None:
        return
    cam = OrbitCamera()
    cam.fit_to(lo, hi)
    t = cam.target
    home = {"target": [float(t.x()), float(t.y()), float(t.z())]}
    for k in ("distance", "yaw", "pitch", "fov_deg", "perspective",
              "two_point"):
        home[k] = getattr(cam, k)
    scene.camera_home = home


def thumbnail_png(scene, size: int = THUMBNAIL_SIZE) -> bytes | None:
    """A picture of the whole model as PNG bytes, or ``None``.

    IngeTrazo's Save renders the viewport (OpenGL), which a batch has no
    use for. This draws the model the way IngeTrazo's component list draws
    its icons (``views.component_thumbs``): every face seen from one fixed
    corner, painted far to near with a plain light. Anything that goes
    wrong gives no picture; the document is saved all the same."""
    try:
        from views import component_thumbs as thumbs
        from views.document_thumbnail import png_bytes
        draw = getattr(thumbs, "_draw", None)
        if draw is None:
            return None
        whole = SimpleNamespace(
            mesh=scene.loose_mesh, material=None,
            children=[g for g in scene.groups if not getattr(g, "hidden", False)])
        keep = getattr(thumbs, "MAX_FACES", None)
        thumbs.MAX_FACES = THUMBNAIL_FACES
        try:
            pixmap = draw(whole, size)
        finally:
            if keep is not None:
                thumbs.MAX_FACES = keep
        return png_bytes(pixmap.toImage())
    except Exception:  # noqa: BLE001 — a missing picture only
        log.warning("batch_converter: no picture for the document",
                    exc_info=True)
        return None


_CLEANING_MODULE = "ingetrazo_plugin_cleaning"
_cleaning: dict = {}


def load_cleaning(folder=None):
    """The Cleaning extension's ``command`` module.

    Inside IngeTrazo the extension is already loaded (under its private
    name) and is reused as it is. Otherwise it is loaded from ``folder``
    the way IngeTrazo loads a package plugin (by file path, under the same
    private name, relative imports allowed); only its ``command`` module
    is used, its ``setup`` never runs."""
    if "command" in _cleaning:
        return _cleaning["command"]
    module = sys.modules.get(_CLEANING_MODULE)
    if module is None:
        if folder is None:
            raise ConversionError("the Cleaning extension is not installed")
        pkg_dir = Path(folder) / "cleaning"
        spec = importlib.util.spec_from_file_location(
            _CLEANING_MODULE, pkg_dir / "__init__.py",
            submodule_search_locations=[str(pkg_dir)])
        if spec is None or spec.loader is None:
            raise ConversionError(f"cannot load the Cleaning extension from {pkg_dir}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[_CLEANING_MODULE] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop(_CLEANING_MODULE, None)
            raise
    _cleaning["command"] = importlib.import_module(f"{_CLEANING_MODULE}.command")
    _cleaning["version"] = getattr(module, "VERSION", "?")
    return _cleaning["command"]


def cleaning_version() -> str | None:
    """The version of the Cleaning extension loaded, or ``None``."""
    return _cleaning.get("version")


def clean_scene(scene, folder=None) -> int:
    """Clean the whole model with the Cleaning extension's defaults.
    Returns how many items it removed or repaired."""
    from core.history import CommandRejected
    command = load_cleaning(folder)
    cmd = command.CleanCommand(command.Options(scope="model"))
    try:
        cmd.do(scene)
    except CommandRejected:
        return 0                 # nothing to clean
    return cmd.total


# ---- the conversion -----------------------------------------------------------------

def convert(src, dst, fmt: str, unit: str = "m", clean_with=None, *,
            simplify: str = "principal", faces: bool = False,
            thumbnail: bool = True, progress=None, offload=None) -> dict:
    """Convert ``src`` to ``dst`` (``.igz``), creating its folder.

    ``unit`` is a :data:`.sources.UNITS` key, or :data:`.sources.GUESS`
    for an OBJ. ``clean_with``: ``None`` for no cleaning, else the folder
    holding the Cleaning extension, or ``True`` for the one already loaded.

    Returns ``{"in_bytes", "out_bytes", "seconds", "faces", "groups",
    "materials", "cleaned", "offset", "unit", "picture"}``. Raises
    :class:`ConversionError` (or the importer's own exception) when the
    file cannot be converted; nothing is written then (IngeTrazo's save
    writes to a temporary file and renames it)."""
    from core.purge import iter_meshes
    from core.scene import Scene
    from formats.igz import save_scene
    if fmt not in LOADERS:
        raise ConversionError(f"unknown source format {fmt!r}")
    spec = BY_KEY[fmt]
    if unit not in UNITS and not (unit == GUESS and spec.can_guess_unit):
        unit = spec.default_unit
    src, dst = Path(src), Path(dst)
    if not src.is_file():
        raise ConversionError("the file does not exist any more")
    started = time.perf_counter()

    def milestone(fraction: float, text: str) -> None:
        # Between stages too: a small model's importer may say nothing,
        # and the extension's window only gets a turn when someone does.
        if progress is not None:
            progress(fraction, text)

    def saving(fraction, text="") -> None:
        milestone(0.9 + 0.1 * max(0.0, min(1.0, float(fraction))), text)

    ctx = _Context(progress, offload or _direct(progress))
    scene = Scene()
    milestone(0.0, "Reading")
    info = LOADERS[fmt](scene, src, Options(unit, simplify, faces), ctx)
    if not _has_geometry(scene):
        raise NoGeometry("the file has no geometry")
    cleaned = 0
    if clean_with:
        milestone(0.8, "Cleaning")
        cleaned = clean_scene(scene, None if clean_with is True else Path(clean_with))
    milestone(0.85, "Picture")
    frame_camera(scene)
    picture = thumbnail_png(scene) if thumbnail else None
    milestone(0.9, "Saving")
    dst.parent.mkdir(parents=True, exist_ok=True)
    save_scene(scene, dst, thumbnail=picture,
               progress=saving if progress is not None else None)
    milestone(1.0, "Done")
    meshes = list(iter_meshes(scene))
    offset = info.get("offset")
    return {"in_bytes": src.stat().st_size, "out_bytes": dst.stat().st_size,
            "seconds": time.perf_counter() - started,
            "faces": sum(len(m.faces) for m in meshes),
            "groups": len(scene.groups), "materials": len(scene.materials),
            "cleaned": cleaned,
            "offset": [float(x) for x in offset] if offset else None,
            "unit": info.get("unit"), "picture": picture is not None}


# ---- what both runners share --------------------------------------------------------
# The worker process (stand-alone app) and the in-process engine (extension)
# answer the window with the same dictionaries.

def host_info(cleaning=None) -> dict:
    """``{"ingetrazo": version, "formats": {key: why not | None},
    "cleaning": version | None}``. ``cleaning``: the folder holding the
    Cleaning extension, ``True`` for the one already loaded, or ``None``."""
    from core.version import __version__

    from .sources import FORMATS, missing_requirement
    formats = {}
    for f in FORMATS:
        try:
            formats[f.key] = missing_requirement(f.key)
        except Exception as exc:  # noqa: BLE001 — reported, not fatal
            formats[f.key] = str(exc)
    version = None
    if cleaning:
        try:
            load_cleaning(None if cleaning is True else Path(cleaning))
            version = cleaning_version()
        except Exception:  # noqa: BLE001 — the box is disabled instead
            log.warning("batch_converter: the Cleaning extension cannot be "
                        "used", exc_info=True)
    return {"ingetrazo": __version__, "formats": formats, "cleaning": version}


def attempt(src, dst, options: dict, *, progress=None, offload=None,
            on_error=None) -> dict:
    """:func:`convert` with ``options`` as the window sends them
    (``format``, ``unit``, ``simplify``, ``faces``, ``thumbnail``,
    ``clean``), every failure turned into a result:
    ``{"ok": True, **stats}`` or ``{"ok": False, "kind": "no_geometry" |
    "error", "error": message}``. ``on_error(src, traceback_text)`` hears
    the unexpected failures."""
    import traceback
    try:
        stats = convert(src, dst, str(options.get("format")),
                        str(options.get("unit") or "m"), options.get("clean"),
                        simplify=str(options.get("simplify") or "principal"),
                        faces=bool(options.get("faces")),
                        thumbnail=bool(options.get("thumbnail", True)),
                        progress=progress, offload=offload)
    except NoGeometry as exc:
        return {"ok": False, "kind": "no_geometry", "error": str(exc)}
    except Exception as exc:  # noqa: BLE001 — every failure is reported
        if on_error is not None:
            on_error(src, traceback.format_exc())
        return {"ok": False, "kind": "error",
                "error": f"{type(exc).__name__}: {exc}"}
    return {"ok": True, **stats}
