# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""The plugin inside IngeTrazo: loaded by its own discovery, set up in its
real main window (offscreen), its submenu beside the host's Hinge menu.
Runs last: the window re-imports the plugin package."""
from __future__ import annotations

import shutil
import sys

import pytest

from conftest import (PLUGIN_DIR, door_with_handle, needs_ingetrazo,
                      set_axes)

pytestmark = needs_ingetrazo

KEY = "axis_hinge"


@pytest.fixture(scope="module")
def qapp(tmp_path_factory):
    from PySide6.QtCore import QCoreApplication, QSettings
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    QCoreApplication.setOrganizationName("axis_hinge_tests")
    QCoreApplication.setApplicationName("axis_hinge_tests")
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope,
                      str(tmp_path_factory.mktemp("settings")))
    return app


@pytest.fixture(scope="module")
def plugin(qapp, tmp_path_factory):
    from core.extensions import discover_plugins
    root = tmp_path_factory.mktemp("plugins")
    shutil.copytree(PLUGIN_DIR, root / KEY,
                    ignore=shutil.ignore_patterns("tests", "__pycache__"))
    plugins, errors = discover_plugins([root])
    assert not errors, [e.message for e in errors]
    assert [p.stem for p in plugins] == [KEY]
    return {"loaded": plugins[0], "pkg": sys.modules[f"ingetrazo_plugin_{KEY}"]}


def test_header_matches_constants(plugin):
    pkg = plugin["pkg"]
    assert plugin["loaded"].setup is not None
    assert f"Plugin-ID:      {pkg.PLUGIN_ID}" in pkg.__doc__
    assert f"Version:        {pkg.VERSION}" in pkg.__doc__
    assert f"Name:           {pkg.NAME}" in pkg.__doc__


@pytest.fixture
def window(qapp, monkeypatch, tmp_path):
    import core.extensions
    from views.main_window import MainWindow
    empty = tmp_path / "no_user_plugins"
    empty.mkdir()
    monkeypatch.setattr(core.extensions, "user_plugins_dir", lambda: empty)
    # 0.6.6 offers the user's own unsaved drawings back (a modal question)
    # from a timer: keep the real auto-save folder out of the test.
    import core.autosave
    monkeypatch.setattr(core.autosave, "pending_untitled", lambda: [])
    win = MainWindow()
    yield win
    scene = win.viewport.scene
    win._saved_content = getattr(scene, "content_version", None)
    win._saved_version = scene.version
    win.close()


def _context(win, sel):
    from PySide6.QtWidgets import QMenu
    menu = QMenu()
    win._add_extension_context_entries(menu, sel)
    return menu


def _sub(menu, title):
    for a in menu.actions():
        if a.menu() is not None and a.text() == title:
            return a.menu()
        if a.menu() is not None:
            found = _sub(a.menu(), title)
            if found is not None:
                return found
    return None


def test_real_window(plugin, window, qapp):
    from views.extension_api import ExtensionApp
    from core.hinges import hinge_of, world_hinge
    win = window
    pkg = plugin["pkg"]
    app = ExtensionApp(win, KEY)
    pkg.setup(app)

    door = door_with_handle()
    scene = win.viewport.scene
    scene.groups.append(door)
    set_axes(win.viewport.history, door, (0, 0, 0), (1, 0, 0), (0, 1, 0))

    menu = _context(win, [door])
    ours = _sub(menu, "Hinge on axes")
    assert ours is not None
    assert _sub(menu, "Hinge") is not None          # the host's, beside it
    turn = next(a for a in ours.actions() if a.text() ==
                "Turn about the blue axis")
    turn.trigger()
    for _ in range(5):
        qapp.processEvents()                        # the QTimer.singleShot
    rec = world_hinge(door)
    assert rec is not None and rec[0] == "turn"
    point = rec[1]
    assert (point.x(), point.y(), point.z()) == pytest.approx((0, 0, 0))

    # The host's Hinge menu now offers its own entries for this hinge.
    again = _context(win, [door])                   # kept: owns its submenus
    host = _sub(again, "Hinge")
    texts = {a.text() for a in host.actions()}
    assert {"How far it opens…", "Open to the other side"} <= texts

    # Undo takes it all back.
    while hinge_of(door) is not None:
        win.viewport.history.undo()
    assert hinge_of(door) is None
