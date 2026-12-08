# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""The converter as an IngeTrazo extension: a menu entry that opens the
converter's window, which converts inside IngeTrazo (:mod:`.engine`).

The window is a window of its own, parented to IngeTrazo's main window and
modeless: the user keeps modelling while a batch runs. One instance is kept
and shown again. The choices are kept in IngeTrazo's own settings, under
``plugins/batch_converter/``. The open documents are never touched: each
file is converted into a scene of its own.
"""
from __future__ import annotations

import logging
import sys

from . import NAME, PLUGIN_ID, host
from .texts import t

log = logging.getLogger("ingetrazo.plugins")

#: The one window, made the first time it is asked for.
_STATE: dict = {"window": None}


def _cleaning_source():
    """The Cleaning extension to clean with: ``True`` when IngeTrazo has
    loaded it, else the folder holding it (installed but not loaded, e.g.
    from the development folder), else ``None``."""
    if "ingetrazo_plugin_cleaning" in sys.modules:
        return True
    try:
        from core.extensions import user_plugins_dir
        folders = [user_plugins_dir()]
    except ImportError:
        folders = []
    for folder in folders + host.cleaning_plugin_dirs(None):
        pkg = folder / "cleaning"
        if (pkg / "__init__.py").is_file() and not (pkg / ".disabled").exists():
            return folder
    return None


def _settings():
    """IngeTrazo's per-user settings, in this extension's own group."""
    from PySide6.QtCore import QSettings
    settings = QSettings()
    settings.beginGroup(f"plugins/{PLUGIN_ID}")
    return settings


def show_window(app=None):
    """Open (or bring forward) the converter's window; returns it."""
    from .engine import InProcessRunner
    from .ui import ConverterWindow
    win = _STATE["window"]
    if win is None:
        parent = getattr(app, "window", None) if app is not None else None
        cleaning = _cleaning_source()
        win = ConverterWindow(
            settings=_settings(), parent=parent, embedded=True,
            runner_factory=lambda w: InProcessRunner(cleaning, w))
        _STATE["window"] = win
    win.show()
    win.raise_()
    win.activateWindow()
    return win


def _open(app) -> None:
    try:
        show_window(app)
    except Exception:  # noqa: BLE001 — report, never crash the app
        log.exception("%s: cannot open the window", PLUGIN_ID)
        viewport = getattr(app, "viewport", None)
        flash = getattr(viewport, "flash_status", None)
        if flash:
            flash(t("The Batch Converter could not open. Details are in the log."),
                  5000)


def install(app) -> None:
    """Add Extensions ▸ Batch Converter… (found by F3 too)."""
    action = app.add_menu_action(
        t("{name}…", name=t(NAME)), lambda: _open(app),
        tip=t("Convert a folder of SketchUp, COLLADA, glTF, OBJ, STL, DXF or "
              "DWG files into .igz documents."))
    if action is not None:
        action.setObjectName(f"{PLUGIN_ID}_action")
