# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""
Plugin-ID:      gamepad_nav
Name:           Gamepad Navigation
Version:        0.2.0
Revision:       git tag gamepad_nav-v0.2.0
Release-Date:   2026-12-17T14:15:21Z
Author:         G. Andreotti
Contact:        https://github.com/joejivaros
IngeTrazo:      >=0.6.4.2 (tested 0.6.5.1)
AI-Assistance:  full
                - Claude Opus 5.5 (claude-opus-5-5): all code, tests,
                  translations (es, fr) and documentation of version
                  0.1.0, from the author's specification; in 0.2.0
                  the Flatpak diagnosis, the full screen entry and button,
                  their tests and translations
Dependencies:   none in Python. Windows: the system's XInput
                (xinput1_4.dll) and, for a PS4 controller, DS4Windows.
                macOS: the "hid" module IngeTrazo's macOS build ships.
Permissions:    filesystem(read-only: /dev/input/js*,
                /sys/class/input/js*/device/name and /.flatpak-info's
                existence, Linux) | ctypes(the
                system XInput DLL, Windows: reads the controller state
                only)
Description:    Walk, look around, orbit and step through the scenes with
                a game controller (PS4 DualShock 4 or Xbox-type) on
                Windows, Linux and macOS; switch the window to full screen.
"""
from __future__ import annotations

import logging

from .texts import t

PLUGIN_ID = "gamepad_nav"
NAME = "Gamepad Navigation"
VERSION = "0.2.0"

log = logging.getLogger("ingetrazo.plugins")

#: The controller loop and the reused settings dialog.
_STATE: dict = {"controller": None, "dialog": None, "toggle": None,
                "full_screen": None}


def show_settings(app) -> None:
    """Open (or bring forward) the settings dialog."""
    try:
        dlg = _STATE["dialog"]
        if dlg is None:
            from .ui import make_dialog
            dlg = make_dialog(_STATE["controller"], t(NAME), app.window)
            _STATE["dialog"] = dlg
        dlg.open_fresh()
    except Exception:  # noqa: BLE001 — report, never crash the app
        log.exception("%s: cannot open the settings", PLUGIN_ID)
        flash = getattr(app.viewport, "flash_status", None)
        if flash:
            flash(t("The game controller settings could not open. Details "
                    "are in the log."), 5000)


def toggle_full_screen() -> None:
    """The main window in or out of full screen."""
    full = _STATE["full_screen"]
    if full is None:
        return
    try:
        full.toggle()
    except Exception:  # noqa: BLE001 — report, never crash the app
        log.exception("%s: cannot switch full screen", PLUGIN_ID)


def _toggle(app) -> None:
    action = _STATE["toggle"]
    controller = _STATE["controller"]
    if action is not None and controller is not None:
        controller.set_enabled(action.isChecked())


def _sync_toggle() -> None:
    action, controller = _STATE["toggle"], _STATE["controller"]
    if action is not None and controller is not None:
        action.setChecked(controller.settings.enabled)


def _forget_pivot(*_args) -> None:
    """Another tab or document: an orbit pivot from the old one means
    nothing there."""
    controller = _STATE["controller"]
    if controller is not None:
        controller.navigator.pivot = None


def _draw_pivot(viewport, painter) -> None:
    """A small ring on the orbit pivot while the orbit button is held."""
    controller = _STATE["controller"]
    pivot = None if controller is None else controller.navigator.pivot
    if pivot is None:
        return
    import numpy as np
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QColor, QPen
    px, py, front = viewport.world_to_pixels(
        np.array([[pivot.x(), pivot.y(), pivot.z()]]))
    if not bool(front[0]):
        return
    at = QPointF(float(px[0]), float(py[0]))
    painter.setPen(QPen(QColor(30, 30, 30, 220), 3.0))
    painter.drawEllipse(at, 6.0, 6.0)
    painter.setPen(QPen(QColor(255, 255, 255, 230), 1.5))
    painter.drawEllipse(at, 6.0, 6.0)


def setup(app) -> None:
    """Extensions ▸ Game controller navigation (on/off), Game controller
    settings… and Full screen (all found with F3)."""
    from .controller import Controller

    controller = Controller(app, app.window)
    controller.on_settings_open = lambda: show_settings(app)
    _STATE["controller"] = controller

    toggle = app.add_menu_action(
        t("Game controller navigation"), lambda: _toggle(app),
        tip=t("Walk, look around and orbit with a game controller."))
    if toggle is not None:
        toggle.setCheckable(True)
        toggle.setObjectName(f"{PLUGIN_ID}_toggle")
        _STATE["toggle"] = toggle
        _sync_toggle()
        controller.status_changed.connect(_sync_toggle)
    app.add_menu_action(
        t("Game controller settings…"), lambda: show_settings(app),
        tip=t("Speeds, dead zone and buttons of the game controller."))
    full_action = app.add_menu_action(
        t("Full screen"), toggle_full_screen, shortcut="F11",
        tip=t("Only the model, over the whole screen; once more brings the workspace back."))
    if full_action is not None:
        full_action.setCheckable(True)
        full_action.setObjectName(f"{PLUGIN_ID}_full_screen")
    if app.window is not None:
        from .fullscreen import FullScreen
        _STATE["full_screen"] = FullScreen(app.window, full_action)
    controller.on_full_screen = toggle_full_screen
    app.add_overlay(_draw_pivot)
    app.on_document_changed(_forget_pivot)
    controller.start()
