# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""The source formats the converter offers, and what each one needs.

Plain data: nothing here imports IngeTrazo, so the window can list the
formats before IngeTrazo is found. :func:`missing_requirement` is asked
where IngeTrazo is importable (the worker, or IngeTrazo itself).
"""
from __future__ import annotations

from dataclasses import dataclass

#: Units for formats that do not record one (IngeTrazo's import dialogs offer
#: the same five), metres per unit.
UNITS = {"m": 1.0, "cm": 0.01, "mm": 0.001, "in": 0.0254, "ft": 0.3048}

#: The unit choice that lets each OBJ file's own size pick it, as
#: IngeTrazo's Import OBJ dialog preselects it (``formats.obj.suggest_unit``).
GUESS = "auto"

#: STL mesh simplification, as IngeTrazo's Import STL dialog offers it;
#: ``"principal"`` is its default.
SIMPLIFY_MODES = ("none", "principal", "all")


@dataclass(frozen=True)
class SourceFormat:
    key: str
    label: str                  # as in the mockup: "SKP, Sketchup"
    extensions: tuple[str, ...]
    #: How the batch's unit is used: ``"always"`` (the file records none:
    #: OBJ, STL), ``"fallback"`` (each file's unit is measured, the batch's
    #: is used when the drawing gives no answer: DXF, DWG) or ``None``.
    unit_role: str | None = None
    #: What IngeTrazo's import dialog preselects.
    default_unit: str = "m"
    #: The unit can also be guessed from each file (:data:`GUESS`).
    can_guess_unit: bool = False
    #: The import dialog's other questions this format asks:
    #: ``"simplify"`` (STL) and ``"faces"`` (DXF, DWG).
    options: tuple[str, ...] = ()
    #: Expected size of the .igz against the source file, before any file
    #: of the batch has been converted. Measured on real files; the
    #: estimate replaces it with the batch's own ratio after one file.
    size_ratio: float = 1.0


FORMATS: tuple[SourceFormat, ...] = (
    SourceFormat("skp", "SKP, SketchUp", (".skp",), size_ratio=1.0),
    SourceFormat("dae", "DAE, COLLADA", (".dae",), size_ratio=0.6),
    SourceFormat("glb", "GLB / glTF", (".glb", ".gltf"), size_ratio=1.2),
    SourceFormat("obj", "OBJ, Wavefront", (".obj",), unit_role="always",
                 default_unit=GUESS, can_guess_unit=True, size_ratio=0.5),
    SourceFormat("stl", "STL", (".stl",), unit_role="always",
                 default_unit="mm", options=("simplify",), size_ratio=0.6),
    SourceFormat("dxf", "DXF, AutoCAD", (".dxf",), unit_role="fallback",
                 default_unit="mm", options=("faces",), size_ratio=0.4),
    SourceFormat("dwg", "DWG, AutoCAD", (".dwg",), unit_role="fallback",
                 default_unit="mm", options=("faces",), size_ratio=1.5),
)

BY_KEY = {f.key: f for f in FORMATS}


def missing_requirement(key: str) -> str | None:
    """Why IngeTrazo cannot import format ``key`` here, or ``None``.

    Must run where IngeTrazo is importable. The answer is a short English
    reason meant for the window's tooltip."""
    if key == "skp":
        try:
            import openskp  # noqa: F401
        except ImportError:
            return "the openskp package is not installed"
    if key in ("dxf", "dwg"):
        try:
            import ezdxf  # noqa: F401
        except ImportError:
            return "the ezdxf package is not installed"
    if key == "dwg":
        from formats.dwg_bridge import have_dwg_support
        if not have_dwg_support():
            return "LibreDWG's dwg2dxf converter was not found"
    return None
