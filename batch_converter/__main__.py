# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""Start the converter: ``python -m batch_converter``.

Finds the IngeTrazo checkout (see :mod:`.host`); when there is none, asks
for its folder once and remembers it.
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from . import NAME, VERSION, host
from .texts import t


def choose_checkout(settings: QSettings) -> Path | None:
    """The IngeTrazo checkout: found, or picked by the user (remembered)."""
    root = host.find_checkout(str(settings.value("ingetrazo_root", "") or ""))
    while root is None:
        answer = QMessageBox.question(
            None, NAME,
            t("The converter uses IngeTrazo's own importers, from an IngeTrazo "
              "source folder (the one holding main.py, core and formats). "
              "Choose it now?"))
        if answer != QMessageBox.Yes:
            return None
        folder = QFileDialog.getExistingDirectory(
            None, t("Choose the IngeTrazo source folder"), str(Path.home()))
        if folder and host.is_checkout(folder):
            root = Path(folder).resolve()
        elif folder:
            QMessageBox.warning(None, NAME, t("This folder is not an IngeTrazo "
                                              "source folder."))
    settings.setValue("ingetrazo_root", str(root))
    version = host.version_of(root)
    if host.version_tuple(version) < host.MIN_VERSION:
        QMessageBox.warning(
            None, NAME,
            t("IngeTrazo {found} found; the converter was tested with {min}. "
              "Some formats may fail.", found=version or "?",
              min=".".join(map(str, host.MIN_VERSION))))
    return root


def main(argv=None) -> int:
    logging.basicConfig(level=logging.INFO)
    app = QApplication(sys.argv if argv is None else argv)
    app.setOrganizationName("batch_converter")
    app.setApplicationName("batch_converter")
    app.setApplicationDisplayName(f"{NAME} {VERSION}")
    settings = QSettings()
    root = choose_checkout(settings)
    if root is None:
        return 1
    from .ui import ConverterWindow
    window = ConverterWindow(root, settings)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
