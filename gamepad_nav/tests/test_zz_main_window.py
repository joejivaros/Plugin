# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""The plugin inside IngeTrazo: loaded by its own discovery, set up in its
real main window (offscreen), menu entries, settings dialog, scenes and
the pivot marker. Runs last: the window re-imports the plugin package."""
from __future__ import annotations

import importlib
import shutil
import sys

import pytest

from conftest import PLUGIN_DIR, needs_ingetrazo

pytestmark = needs_ingetrazo

KEY = "gamepad_nav"


@pytest.fixture(scope="module")
def qapp(tmp_path_factory):
    from PySide6.QtCore import QCoreApplication, QSettings
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    QCoreApplication.setOrganizationName("gamepad_nav_tests")
    QCoreApplication.setApplicationName("gamepad_nav_tests")
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope,
                      str(tmp_path_factory.mktemp("settings")))
    return app


@pytest.fixture(scope="module")
def plugin(qapp, tmp_path_factory):
    """The plugin loaded by IngeTrazo's own discovery, from a copy."""
    from core.extensions import discover_plugins
    root = tmp_path_factory.mktemp("plugins")
    shutil.copytree(PLUGIN_DIR, root / KEY,
                    ignore=shutil.ignore_patterns("tests", "__pycache__"))
    plugins, errors = discover_plugins([root])
    assert not errors, [e.message for e in errors]
    assert [p.stem for p in plugins] == [KEY]
    pkg = f"ingetrazo_plugin_{KEY}"
    for name in ("controller", "ui", "navigation", "backends",
                 "fullscreen"):
        importlib.import_module(f"{pkg}.{name}")
    return {"loaded": plugins[0], "pkg": sys.modules[pkg]}


def test_header_matches_constants(plugin):
    pkg = plugin["pkg"]
    assert plugin["loaded"].setup is not None
    assert f"Plugin-ID:      {pkg.PLUGIN_ID}" in pkg.__doc__
    assert f"Version:        {pkg.VERSION}" in pkg.__doc__
    assert f"Name:           {pkg.NAME}" in pkg.__doc__


@pytest.fixture
def window(qapp, monkeypatch, tmp_path):
    import core.extensions
    from core.saved_views import SavedView
    from views.main_window import MainWindow
    empty = tmp_path / "no_user_plugins"
    empty.mkdir()
    monkeypatch.setattr(core.extensions, "user_plugins_dir", lambda: empty)
    win = MainWindow()
    scene, cam = win.viewport.scene, win.viewport.camera
    cam.yaw, cam.pitch, cam.distance = 0.3, 0.4, 30.0
    scene.saved_views.append(SavedView.capture("A", scene, cam))
    cam.yaw, cam.pitch, cam.distance = 1.2, 0.9, 12.0
    scene.saved_views.append(SavedView.capture("B", scene, cam))
    win.tray.scenes.refresh()
    yield win
    win._saved_content = getattr(scene, "content_version", None)
    win._saved_version = scene.version
    win.close()


def _all_actions(menu):
    for a in menu.actions():
        yield a
        if a.menu() is not None:
            yield from _all_actions(a.menu())


class Backend:
    device_name = "Test pad"

    def __init__(self):
        self.next = None

    def open(self):
        return True

    def read(self):
        return self.next

    def close(self):
        pass


def test_real_window(plugin, window):
    from PySide6.QtGui import QAction, QImage, QPainter
    from views.extension_api import ExtensionApp
    pkg = plugin["pkg"]
    pad = sys.modules[f"ingetrazo_plugin_{KEY}.pad"]
    app = ExtensionApp(window, KEY)
    pkg.setup(app)
    texts = {a.text() for a in _all_actions(window._ext_menu)}
    assert {"Game controller navigation",
            "Game controller settings…", "Full screen"} <= texts

    # Full screen, without really switching the offscreen window.
    state = {"full": False, "shown": []}
    window.isFullScreen = lambda: state["full"]
    window.isMaximized = lambda: True

    def show(kind, full):
        state["shown"].append(kind)
        state["full"] = full
    window.showFullScreen = lambda: show("full", True)
    window.showMaximized = lambda: show("maximized", False)
    window.showNormal = lambda: show("normal", False)
    full_action = window.findChild(QAction, f"{KEY}_full_screen")
    clean = window._act_clean_screen
    assert not clean.isChecked()
    pkg.toggle_full_screen()
    assert full_action.isChecked()
    assert clean.isChecked()                    # only the model shows
    assert window.menuBar().isHidden()
    pkg.toggle_full_screen()
    assert state["shown"] == ["full", "maximized"]
    assert not full_action.isChecked()
    assert not clean.isChecked()                # workspace back
    assert not window.menuBar().isHidden()

    # Leaving clean screen (Ctrl+0 / its exit button) leaves full screen.
    pkg.toggle_full_screen()
    clean.setChecked(False)
    assert state["full"] is False
    assert not full_action.isChecked()

    # Clean screen already on before: full screen leaves it on.
    clean.setChecked(True)
    pkg.toggle_full_screen()
    pkg.toggle_full_screen()
    assert clean.isChecked()
    clean.setChecked(False)

    controller = pkg._STATE["controller"]
    controller.stop()
    backend = Backend()
    controller.backend = backend
    controller.connected = True
    window.isActiveWindow = lambda: True       # offscreen: never active

    # D-pad right: the host's own Next Scene.
    steps = []
    window.step_scene = steps.append
    backend.next = pad.PadState(buttons=frozenset({"dpad_right"}))
    controller._tick_inner()
    assert steps == [1]

    # R1 held: a pivot, drawn by the overlay without error.
    backend.next = pad.PadState(rx=1.0, buttons=frozenset({"r1"}))
    controller._tick_inner()
    controller._tick_inner()
    assert controller.navigator.pivot is not None
    image = QImage(200, 200, QImage.Format_ARGB32)
    painter = QPainter(image)
    try:
        pkg._draw_pivot(window.viewport, painter)
    finally:
        painter.end()

    # The settings dialog opens and saves.
    pkg.show_settings(app)
    dlg = pkg._STATE["dialog"]
    assert dlg.isVisible()
    assert "Test pad" in dlg.status.text()
    dlg.enabled.setChecked(False)
    dlg.accept()
    assert controller.settings.enabled is False
    assert not pkg._STATE["toggle"].isChecked()
