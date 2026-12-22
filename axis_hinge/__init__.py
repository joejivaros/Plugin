# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""
Plugin-ID:      axis_hinge
Name:           Hinge on Axes
Version:        0.1.0
Revision:       git tag axis_hinge-v0.1.0
Release-Date:   2026-12-22T18:24:46Z
Author:         G. Andreotti
Contact:        https://github.com/joejivaros
IngeTrazo:      >=0.6.6 (tested 0.6.6)
AI-Assistance:  full
                - Claude Opus 5.5 (claude-opus-5-5): all code, tests,
                  translations (es, fr) and documentation of version
                  0.1.0, from the author's specification
Dependencies:   none
Permissions:    none
Description:    Gives a door, lid, drawer or tray a hinge that turns about,
                or slides along, the red, green or blue axis of the
                object's own axes, so the pivot is exactly where Change
                Axes put the origin, not on the edge of a box that
                includes the handle.
"""
from __future__ import annotations

import logging

from .texts import t

PLUGIN_ID = "axis_hinge"
NAME = "Hinge on Axes"
VERSION = "0.1.0"

log = logging.getLogger("ingetrazo.plugins")

_STATE: dict = {"giver": None}


def entries():
    """``(kind, axis, label)`` of the submenu, in its order."""
    return (
        ("turn", "red", t("Turn about the red axis")),
        ("turn", "green", t("Turn about the green axis")),
        ("turn", "blue", t("Turn about the blue axis")),
        None,
        ("slide", "red", t("Slide along the red axis")),
        ("slide", "green", t("Slide along the green axis")),
        ("slide", "blue", t("Slide along the blue axis")),
    )


def _say(app, text: str) -> None:
    bar = getattr(app.window, "statusBar", None)
    if callable(bar):
        bar().showMessage(text, 8000)


def give(app, groups, kind: str, axis: str) -> None:
    """Give the pieces the hinge (one undo step); report the ones that
    could not take it in the status bar."""
    try:
        problems = _STATE["giver"].give(groups, kind, axis)
    except Exception:  # noqa: BLE001 — report, never crash the app
        log.exception("%s: giving the hinge failed", PLUGIN_ID)
        _say(app, t("The hinge could not be made. Details are in the log."))
        return
    if problems:
        _say(app, " ".join(t(p) for p in problems))


def context_menu(app, menu, selection) -> None:
    """Right-click on groups or components ▸ Hinge on axes ▸ …"""
    from PySide6.QtCore import QTimer
    from .ops import can_take_hinge
    groups = list(selection)
    if not groups or not all(can_take_hinge(g) for g in groups):
        return
    sub = menu.addMenu(t("Hinge on axes"))
    sub.setObjectName(f"{PLUGIN_ID}_menu")
    sub.setToolTipsVisible(True)
    tip = t("About or along the object's own axes: place them first with "
            "Change Axes, its first click on the pivot.")
    for item in entries():
        if item is None:
            sub.addSeparator()
            continue
        kind, axis, label = item
        act = sub.addAction(label)
        act.setToolTip(tip)
        act.triggered.connect(
            lambda _c=False, k=kind, a=axis:
            QTimer.singleShot(0, lambda: give(app, groups, k, a)))


def setup(app) -> None:
    """Adds the right-click submenu; nothing else is registered."""
    from .ops import Giver
    _STATE["giver"] = Giver(app)
    app.add_context_menu(lambda menu, selection:
                         context_menu(app, menu, selection))
