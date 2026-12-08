# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""
Plugin-ID:      batch_converter
Name:           Batch Converter
Version:        0.2.0
Revision:       git tag batch_converter-v0.2.0
Release-Date:   2026-12-08T16:38:15Z
Author:         G. Andreotti
Contact:        https://github.com/joejivaros
IngeTrazo:      >=0.6.4 (tested 0.6.4.2)
AI-Assistance:  full
                - Claude Opus 5.5 (claude-opus-5-5): all code, tests,
                  translations and documentation of versions 0.1.0 and
                  0.2.0 (the extension, the IngeTrazo 0.6.4 update)
Dependencies:   none as an extension. Stand-alone: PySide6>=6.7,<6.12 and
                IngeTrazo's own: openskp (SKP), ezdxf (DXF, DWG), numpy
Permissions:    filesystem(the source folder the user picks, read; the
                destination folder the user picks, write);
                subprocess(LibreDWG dwg2dxf, through IngeTrazo, for DWG;
                stand-alone only: its own conversion worker)
Description:    Converts a folder of SketchUp, COLLADA, glTF, OBJ, STL, DXF
                or DWG files into .igz documents with IngeTrazo's own
                importers, keeping the folder structure. Runs as an
                extension (Extensions ▸ Batch Converter…) or as a
                stand-alone app (python -m batch_converter).
"""
from __future__ import annotations

# No Qt and no IngeTrazo import here: ``python -m batch_converter`` imports
# this file before it has found IngeTrazo, and the tests load it bare.

PLUGIN_ID = "batch_converter"
NAME = "Batch Converter"
VERSION = "0.2.0"


def setup(app) -> None:
    """Inside IngeTrazo: Extensions ▸ Batch Converter… (also in F3)."""
    from .plugin import install
    install(app)
