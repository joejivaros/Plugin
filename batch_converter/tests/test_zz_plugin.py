# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""The converter as an IngeTrazo extension: loaded by IngeTrazo's own
discovery, then in IngeTrazo's real main window: its menu entry, the
window it opens, and a batch converted inside IngeTrazo.

Named to run last: the main window loads the extension again under its
private module name.
"""
from __future__ import annotations

import shutil
import sys
import time

import pytest
from PySide6.QtGui import QAction

from conftest import APP_DIR, needs_ingetrazo, write_source

pytestmark = needs_ingetrazo

KEY = "batch_converter"
PACKAGE = APP_DIR / KEY


def _copy(folder):
    """The extension as a user installs it: the package folder alone."""
    shutil.copytree(PACKAGE, folder / KEY,
                    ignore=shutil.ignore_patterns("tests", "__pycache__"))
    return folder


def _wait(qapp, cond, secs=120):
    end = time.time() + secs
    while not cond() and time.time() < end:
        qapp.processEvents()
        time.sleep(0.01)
    assert cond(), "timed out"


def test_ingetrazo_loads_it(tmp_path, qapp):
    from core.extensions import discover_plugins
    plugins, errors = discover_plugins([_copy(tmp_path / "plugins")])
    assert not errors, [e.error for e in errors]
    assert [p.stem for p in plugins] == [KEY]
    module = sys.modules[f"ingetrazo_plugin_{KEY}"]
    assert module.PLUGIN_ID == KEY and callable(module.setup)
    header = module.__doc__
    assert f"Plugin-ID:      {KEY}" in header
    assert f"Version:        {module.VERSION}" in header


def test_in_the_real_window(tmp_path, qapp, monkeypatch):
    import core.extensions
    from PySide6.QtCore import QSettings
    from PySide6.QtGui import QDesktopServices
    from views.main_window import MainWindow
    user_dir = _copy(tmp_path / "plugins")
    monkeypatch.setattr(core.extensions, "user_plugins_dir", lambda: user_dir)
    monkeypatch.setattr(QDesktopServices, "openUrl",
                        staticmethod(lambda url: True))
    # IngeTrazo's own settings, kept out of the user's.
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(tmp_path / "ini"))
    QSettings.setDefaultFormat(QSettings.IniFormat)
    src, dst = tmp_path / "src", tmp_path / "dst"
    for rel in ("a.obj", "Kitchen/b.obj"):
        write_source("obj", src / rel)
    win = MainWindow()
    try:
        action = win.findChild(QAction, f"{KEY}_action")
        assert action is not None, "Extensions ▸ Batch Converter… is missing"
        assert action.text() == "Batch Converter…" and action.statusTip()
        action.trigger()
        pkg = sys.modules[f"ingetrazo_plugin_{KEY}"]
        conv = pkg.plugin._STATE["window"]
        assert conv is not None and conv.isVisible() and conv.embedded
        assert conv.parent() is win and conv.isWindow()
        assert conv.windowTitle() == f"Batch Converter {pkg.VERSION}"
        _wait(qapp, lambda: conv.runner.hello is not None)
        assert conv.runner.hello["ingetrazo"]
        conv.format.setCurrentIndex(conv.format.findData("obj"))
        conv.source.setText(str(src))
        conv.dest.setText(str(dst))
        conv.recursive.setChecked(True)
        conv.open_dest.setChecked(False)
        assert conv.run()
        _wait(qapp, lambda: not conv.runner.busy)
        assert (dst / "a.igz").is_file() and (dst / "Kitchen" / "b.igz").is_file()
        assert len(conv.outcome.converted) == 2 and conv.last_log.is_file()
        assert "(extension)" in conv.last_log.read_text(encoding="utf-8")
        # The open document was not touched.
        assert not win._is_dirty()
        assert not win.viewport.scene.loose_mesh.faces
        conv._summary_box = None
        conv.close()
        assert not conv.isVisible()
        action.trigger()                        # the same window comes back
        assert pkg.plugin._STATE["window"] is conv and conv.isVisible()
        settings = QSettings()
        assert settings.value(f"plugins/{KEY}/source") == str(src)
        conv.close()
    finally:
        win.close()


@pytest.mark.parametrize("lang,text", [("fr", "Convertisseur par lots…"),
                                       ("es", "Conversor por lotes…")])
def test_the_menu_follows_ingetrazos_language(lang, text, monkeypatch):
    import core.i18n
    from batch_converter import NAME
    from batch_converter.texts import t
    monkeypatch.setattr(core.i18n, "current_language", lambda: lang)
    assert t("{name}…", name=t(NAME)) == text
